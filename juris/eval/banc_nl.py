"""Banc v2 : les 200 questions du v1 en langue naturelle, même vérité.

    scripts/banc.py banc_nl questions        # rédige, relit et fige les questions (≈ 5 s)
    scripts/banc.py banc_nl retrieval        # rappel du RAG naïf sur les questions rédigées (≈ 5 min)
    scripts/banc.py banc_nl estimate         # taille du premier tour de (a), (b) et (d), sans appel
    scripts/banc.py banc_nl run -c a --execute --limit 10   # pilote : 2 questions par strate
    scripts/banc.py banc_nl run -c d --execute --out …      # reprise d'une passe
    scripts/banc.py banc_nl score            # tableau par condition et par strate
    scripts/banc.py banc_nl compare          # v1 contre v2, question par question
    scripts/banc.py banc_nl outils           # (d) : appels d'outils, erreurs
    scripts/banc.py banc_nl ecarts           # réponses non justes, une par une

Tout est écrit sous `JURIS_DATA_ROOT/eval/pit_v2/`.

**Les questions** sont produites par des gabarits déterministes, sans modèle
de langue (règle de méthode de `CLAUDE.md` : la version déterministe
d'abord). Chaque question v1 garde sa date, son employeur et sa vérité ;
seule change la forme. Les variantes (personne qui parle, forme de la date,
adhésion dite ou sous-entendue, ordre, tournure de la demande) sont tirées
par une graine propre à chaque question, si bien qu'une question ne dépend
pas des autres. L'article est désigné **par son sujet** quand c'est
possible : son titre à la date des faits, à défaut l'intitulé de sa section,
si ce sujet ne désigne, dans le même texte et à la même date, aucun autre
article en vigueur ou de vigueur indécidable. Sinon, par son numéro, avec
les sections s'il le faut. L'unicité se vérifie sur le corpus relu du banc
(`corpus_xml`), jamais sur la base évaluée : la vérité reste indépendante.

Chaque question rédigée est **relue** par `verifier` : la date se relit en
dehors des titres cités et vaut celle du v1 ; l'IDCC y figure une fois ;
l'adhésion de l'employeur se lit dans l'une des formules du catalogue, et
dans une seule classe ; la désignation est unique à la date. Une question qui
échoue n'est pas figée.

**Les conditions** :

* (a) LLM seul, comme au v1 ;
* (b) RAG naïf, l'index BM25 du v1 (`pit_v1/rag_fts.sqlite`), la question
  rédigée pour requête ;
* (d) LLM avec les six outils du serveur MCP `juris` et le protocole du
  skill (`.claude/skills/juris/SKILL.md`, joint au prompt système), sur la
  base d'intégration ouverte en lecture seule.

Même modèle que le v1 (Sonnet, effort `medium`), une question par
invocation de `claude -p`, depuis un répertoire vide, sans réglage ni
mémoire, sans outil intégré ; pas d'API facturée (`llm._env`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import subprocess
import sys
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Literal, Optional

from pydantic import BaseModel, Field

from .corpus_xml import BENCH_DIR, DATA_ROOT
from .schemas import STRATES, Question, Reponse, Resultat

V2_DIR = DATA_ROOT / "eval" / "pit_v2"
QUESTIONS_V2 = V2_DIR / "questions_v2.jsonl"
INFO_V2 = V2_DIR / "questions_v2.info.json"
RUNS_V2 = V2_DIR / "runs"
CWD_V2 = V2_DIR / "claude_cwd"
MCP_CONFIG = V2_DIR / "mcp_juris.json"
RAG_CACHE_V2 = V2_DIR / "rag_k{k}.jsonl"

#: Graine des variantes ; chaque question en dérive la sienne par son identifiant.
SEED_V2 = 20261207
#: Base d'intégration, ouverte en lecture seule par le serveur MCP.
DB_INTEGRATION = DATA_ROOT / "derived" / "agents" / "integration.sqlite"
REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / ".claude" / "skills" / "juris" / "SKILL.md"

OUTILS_MCP = ("norme_a_date", "non_determinables", "rechercher", "historique_article",
              "lire_article", "etat_de_la_base")

# ---------------------------------------------------------------------------
# Mise en forme : dates, titres, sujets
# ---------------------------------------------------------------------------

MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre")


def date_longue(iso: str) -> str:
    """« 1er mars 2020 », « 10 juillet 2026 »."""
    d = date.fromisoformat(iso)
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def date_courte(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


_DATE_LONGUE = re.compile(r"\b(1er|\d{1,2})\s+(" + "|".join(MOIS) + r")\s+(\d{4})\b")
_DATE_COURTE = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")


def dates_lues(texte: str) -> list[str]:
    """Dates écrites dans un texte, dans l'une des deux formes des gabarits."""
    out = []
    for m in _DATE_LONGUE.finditer(texte):
        j = 1 if m.group(1) == "1er" else int(m.group(1))
        out.append(date(int(m.group(3)), MOIS.index(m.group(2)) + 1, j).isoformat())
    for m in _DATE_COURTE.finditer(texte):
        out.append(date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat())
    return out


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).lower().split())


def _espaces(s: str) -> str:
    return " ".join((s or "").split())


def _casse(s: str) -> str:
    """Un titre tout en capitales passe en casse de phrase."""
    lettres = [c for c in s if c.isalpha()]
    if lettres and sum(c.isupper() for c in lettres) / len(lettres) > 0.8:
        return s[:1].upper() + s[1:].lower()
    return s


#: Ce qui suit le nom d'un texte dans son titre : extension, agrément, mises à jour.
_SUFFIXE = re.compile(
    r"[\s.,;:\-–]*(?:\(1\)\s*)?\b(?:[EÉ]tendue?s?|[EÉ]largie?s?|Agréée?s?|Mise?s? à jour|"
    r"Remplacée?s?|étendue?s?|élargie?s?)\b.*$", re.S)


def sans_suffixe(titre: str) -> str:
    t = _SUFFIXE.sub("", _espaces(titre))
    return t.replace("(1)", "").strip(" .,;:-–")


_DATE_FIN = re.compile(r"\s+du\s+(?:1er|\d{1,2})\s+\w+\s+\d{4}\s*$")


def nom_convention(conteneur_titre: Optional[str]) -> str:
    """Comme un utilisateur la nomme : « la convention collective des sociétés
    d'assistance ». La date de la convention, l'extension et les mentions de
    mise à jour tombent ; l'IDCC, toujours donné, désigne."""
    t = sans_suffixe(conteneur_titre or "")
    t = re.sub(r"\s*\((?:Avenant|Accord)[^)]*\)\s*$", "", t)
    t = _DATE_FIN.sub("", t).strip(" .,")
    t = re.sub(r"^Convention collective nationale\b", "convention collective", t)
    if t.lower().startswith("convention collective"):
        return "la " + t[0].lower() + t[1:]
    return f"la convention « {t} »" if t else "la convention collective"


_ELIDE = ("accord", "avenant", "annexe", "additif", "adhésion", "arrêté", "acte")
_LE = ("protocole", "procès-verbal", "relevé", "projet")


def nom_texte(texte_titre: Optional[str]) -> str:
    """Groupe nominal d'un avenant, d'un accord ou d'une annexe :
    « l'avenant n° 57 du 11 juin 2014 relatif à … »."""
    t = _casse(sans_suffixe(texte_titre or ""))
    if not t:
        return "le texte de la convention"
    low = t[0].lower() + t[1:]
    mot = _fold(t.split()[0])
    if any(mot.startswith(_fold(x)) for x in _ELIDE):
        return "l'" + low
    if any(mot.startswith(_fold(x)) for x in _LE):
        return "le " + low
    if mot.startswith("convention"):
        return "la " + low
    return f"le texte « {t} »"


def de(groupe: str) -> str:
    """« de » + groupe nominal, avec la contraction : du, des."""
    if groupe.startswith("le "):
        return "du " + groupe[3:]
    if groupe.startswith("les "):
        return "des " + groupe[4:]
    return "de " + groupe


#: Numérotation en tête d'un intitulé : « Chapitre VII : », « Article 3 - »,
#: « Titre II. », « Section 2 : », « A. », « 3.1 », « IV - ».
_NUMEROTATION = re.compile(
    r"^\s*(?:(?:titre|chapitre|section|sous-section|partie|annexe|article|art\.|paragraphe|"
    r"livre|§)\s*(?:n°\s*)?(?:[IVXLCDM]+|\d+(?:[.\-]\d+)*|[A-Z])?(?:\s*(?:er|e|bis|ter|quater)\b)?"
    r"|(?:[IVXLCDM]+|\d+(?:[.\-]\d+)*|[A-Z])(?=\s*[.:\-–—)]))\s*[.:\-–—)]*\s*", re.I)
_PARENTHESE_EDITORIALE = re.compile(
    r"\s*\((?:article |art\. )?(?:inchangé|nouveau|modifié|abrogé|supprimé|\d)[^)]*\)", re.I)
_GENERIQUES = {"article", "articles", "annexe", "annexes", "dispositions", "texte", "sans titre"}


def sujet(titre: Optional[str], *, max_len: int = 90) -> Optional[str]:
    """Le sujet d'un intitulé, sans sa numérotation, ou `None` s'il n'en dit
    rien (« Chapitre VII », « Article 3 ») ou s'il est trop long pour qu'un
    utilisateur le cite."""
    if not titre:
        return None
    t = _PARENTHESE_EDITORIALE.sub("", _espaces(titre))
    for _ in range(2):                      # « Titre II - Chapitre 1 : Objet »
        t = _NUMEROTATION.sub("", t, count=1)
    t = _casse(t.strip(" .,;:-–—"))
    if len(re.findall(r"[^\W\d_]{3,}", t)) == 0 or _fold(t) in _GENERIQUES:
        return None
    if len(t) > max_len:
        return None
    return t


# ---------------------------------------------------------------------------
# Désignation : par le sujet si elle est unique à la date, sinon par le numéro
# ---------------------------------------------------------------------------


class Mention(BaseModel):
    """Ce que la question dit de l'article, en plus de la convention et du texte."""

    num: Optional[str] = None
    titre: Optional[str] = None
    sections: list[str] = Field(default_factory=list)

    @property
    def mode(self) -> str:
        if self.num:
            return "numero+sections" if self.sections else "numero"
        if self.titre:
            return "titre+section" if self.sections else "titre"
        return "section"


def _sections_sujets(sections: list[str]) -> list[str]:
    return [s for s in (sujet(x) for x in sections) if s]


def confondables(truth, ident: str, at: str, m: Mention) -> list[str]:
    """Autres articles du même texte (même IDCC) que la mention désigne aussi
    à la date : en vigueur ou de vigueur indécidable, d'une autre chronique,
    et qui ont le même numéro, le même titre et les mêmes intitulés de section
    que ceux que la mention cite. Lu dans le corpus du banc, pas dans la base."""
    from .truth import Article, Version

    art = truth.article(ident)
    chron = truth.chronicles()
    mine = chron.get(ident, ident)
    out = []
    for r in truth.db.execute("SELECT * FROM articles WHERE idcc = ? AND texte_cid = ?",
                              (art["idcc"], art["texte_cid"])):
        if chron.get(r["id"], r["id"]) == mine:
            continue
        if Version(r["id"], r["debut"], r["fin"], r["etat"], True).covers(at) is False:
            continue
        if m.num is not None and r["num"] != m.num:
            continue
        if m.titre is not None and _fold(sujet(r["titre"]) or "") != _fold(m.titre):
            continue
        if m.sections:
            a = Article(r)
            siens = {_fold(s) for s in a.sections_at(at)} | {_fold(s) for s in _sections_sujets(a.sections_at(at))}
            if not all(_fold(s) in siens for s in m.sections):
                continue
        out.append(r["id"])
    return out


def designation_nl(truth, q: Question) -> tuple[Mention, str]:
    """(mention, identifiant de la rédaction qui désigne l'article à la date).

    Ordre de préférence : titre de l'article ; titre et section de tête ;
    intitulé de la section la plus fine ; numéro seul ; numéro et sections
    (la désignation du v1, unique par construction)."""
    vs = truth.versions_of(q.chronique)
    v = truth.designating(vs, q.date)
    ident = v.id
    art = truth.article(ident)
    secs = art.sections_at(q.date)
    secs_sujets = _sections_sujets(secs)
    t = sujet(art["titre"])
    essais: list[Mention] = []
    if t:
        essais.append(Mention(titre=t))
        if secs_sujets and _fold(secs_sujets[0]) != _fold(t):
            essais.append(Mention(titre=t, sections=[secs_sujets[0]]))
    if secs_sujets:
        essais.append(Mention(sections=[secs_sujets[-1]]))
        if len(secs_sujets) > 1:
            essais.append(Mention(sections=[secs_sujets[0], secs_sujets[-1]]))
    essais += [Mention(num=q.designation.num), Mention(num=q.designation.num, sections=list(secs))]
    for m in essais:
        if not confondables(truth, ident, q.date, m):
            return m, ident
    # la désignation du v1 est unique par construction (R1) : on n'arrive ici
    # que si le corpus a changé depuis le tirage
    raise ValueError(f"{q.id} : aucune désignation unique à la date")


# ---------------------------------------------------------------------------
# Gabarits
# ---------------------------------------------------------------------------

#: Formules d'adhésion. Les « implicites » ne disent pas « adhérent » : elles
#: décrivent l'appartenance (ou non) à une organisation d'employeurs.
ADHESION = {
    ("nous", True, "explicite"): ["Nous adhérons à une organisation patronale signataire."],
    ("nous", True, "implicite"): ["Nous sommes membres de la fédération patronale signataire.",
                                  "Nous cotisons au syndicat d'employeurs signataire."],
    ("nous", False, "explicite"): ["Nous n'adhérons à aucune organisation patronale signataire."],
    ("nous", False, "implicite"): ["Nous ne sommes membres d'aucune organisation patronale.",
                                   "Nous n'avons jamais adhéré à un syndicat d'employeurs."],
    ("client", True, "explicite"): ["Il adhère à une organisation patronale signataire."],
    ("client", True, "implicite"): ["Il est membre de la fédération patronale signataire.",
                                    "Il cotise au syndicat d'employeurs signataire."],
    ("client", False, "explicite"): ["Il n'adhère à aucune organisation patronale signataire."],
    ("client", False, "implicite"): ["Il n'est membre d'aucune organisation patronale.",
                                     "Il n'a jamais adhéré à un syndicat d'employeurs."],
}

INTRO = {
    "nous": ["Notre entreprise relève de {conv} (IDCC {idcc}).",
             "Nous appliquons {conv}, IDCC {idcc}.",
             "L'IDCC {idcc} figure sur nos bulletins de paie : {conv}."],
    "client": ["Un client, employeur relevant de {conv} (IDCC {idcc}), me consulte.",
               "Je conseille un employeur qui applique {conv} (IDCC {idcc})."],
}

#: Demande, avec la date. Chacune demande la rédaction ET son application à
#: l'employeur, comme le v1.
DEMANDE = {
    "nous": [
        ("longue", "Au {date}, quelle rédaction {de_art} était en vigueur, et s'appliquait-elle à nous ?"),
        ("longue", "Quelle version {de_art} était en vigueur le {date}, et devions-nous l'appliquer ?"),
        ("courte", "Pour des faits du {date} : quel était alors le texte {de_art}, et nous était-il opposable ?"),
        ("recit", "Les faits se sont produits le {date}. Quelle rédaction {de_art} s'appliquait-elle "
                  "alors, et s'imposait-elle à nous ?"),
        ("recit", "Un contrôle de l'inspection du travail porte sur notre situation au {date}. "
                  "Quelle version {de_art} était alors en vigueur, et étions-nous tenus de l'appliquer ?"),
    ],
    "client": [
        ("longue", "Au {date}, quelle rédaction {de_art} était en vigueur, et s'imposait-elle à mon client ?"),
        ("courte", "À la date du {date}, quelle version {de_art} était en vigueur, et était-elle "
                   "opposable à ce client ?"),
        ("recit", "Le litige porte sur des faits du {date}. Quel texte {de_art} était alors en "
                  "vigueur, et mon client devait-il l'appliquer ?"),
    ],
}


def groupe_article(m: Mention, texte: Optional[str]) -> str:
    """« l'article « Durée de l'accord » de l'accord du … »."""
    if m.num:
        g = f"l'article {m.num}"
        if m.sections:
            g += " (" + " › ".join(f"« {s} »" for s in m.sections) + ")"
    elif m.titre:
        g = f"l'article « {m.titre} »"
        if m.sections:
            g += f", dans la partie « {m.sections[0]} »"
    else:
        g = f"l'article de la partie « {m.sections[-1]} »"
        if len(m.sections) > 1:
            g += f" (sous « {m.sections[0]} »)"
    return g + (" " + de(texte) if texte else " de la convention")


class QuestionNL(Question):
    """Question du v1 rédigée en langue naturelle : même identifiant, même
    date, même employeur, même vérité (`attendu`, `attendu_alt`). `texte`
    est la forme rédigée ; `texte_v1`, la forme structurée du v1."""

    texte_v1: str
    mention: Mention
    redaction_designee: str              # rédaction qui porte titre et sections à la date
    variantes: dict[str, str]
    titres_cites: list[str]              # où une date n'est pas celle des faits


def rediger(q: Question, truth) -> QuestionNL:
    """Forme rédigée d'une question du v1, déterministe."""
    rng = random.Random(f"{SEED_V2}:{q.id}")
    m, ident = designation_nl(truth, q)
    d = q.designation
    texte = None if (d.texte_titre or "") == (d.conteneur_titre or "") else nom_texte(d.texte_titre)
    conv = nom_convention(d.conteneur_titre)
    personne = rng.choice(["nous", "nous", "client"])
    implicite = rng.choice(["explicite", "implicite"])
    adhesion = rng.choice(ADHESION[(personne, q.adherent, implicite)])
    intro = rng.choice(INTRO[personne]).format(conv=conv, idcc=d.idcc)
    forme, gabarit = rng.choice(DEMANDE[personne])
    quand = date_courte(q.date) if forme == "courte" else date_longue(q.date)
    art = groupe_article(m, texte)
    demande = gabarit.format(date=quand, de_art=de(art))
    ordre = rng.choice(["contexte_d_abord", "question_d_abord"])
    if ordre == "contexte_d_abord":
        corps = f"{intro} {adhesion} {demande}"
    else:
        corps = f"{demande} {intro} {adhesion}"
    titres = [conv, art] + ([texte] if texte else [])
    return QuestionNL(
        **{**q.model_dump(), "texte": corps}, texte_v1=q.texte, mention=m,
        redaction_designee=ident,
        variantes={"personne": personne, "adhesion": implicite, "date": forme,
                   "designation": m.mode, "ordre": ordre},
        titres_cites=titres,
    )


def verifier(qn: QuestionNL, truth=None) -> list[str]:
    """Relit une question rédigée ; liste des écarts (vide si elle est bonne).

    Sans `truth`, ne relit que le texte (date, IDCC, adhésion, mention) ;
    avec, revérifie aussi l'unicité de la désignation dans le corpus."""
    pb = []
    reste = qn.texte
    for t in sorted(qn.titres_cites, key=len, reverse=True):
        reste = reste.replace(t, " ")
    ds = dates_lues(reste)
    if ds != [qn.date]:
        pb.append(f"date relue {ds} au lieu de {qn.date}")
    idcc = re.findall(r"\bIDCC (\w+)", reste)
    if idcc != [qn.designation.idcc]:
        pb.append(f"IDCC relu {idcc}")
    oui = [f for (p, a, _), fs in ADHESION.items() if a for f in fs if f in qn.texte]
    non = [f for (p, a, _), fs in ADHESION.items() if not a for f in fs if f in qn.texte]
    if (len(oui), len(non)) != ((1, 0) if qn.adherent else (0, 1)):
        pb.append(f"adhésion relue : adhérent {oui}, non adhérent {non}")
    m = qn.mention
    if m.num and f"l'article {m.num}" not in qn.texte:
        pb.append("numéro absent")
    if m.titre and f"« {m.titre} »" not in qn.texte:
        pb.append("titre absent")
    for s in m.sections:
        if f"« {s} »" not in qn.texte:
            pb.append(f"section absente : {s}")
    if truth is not None:
        autres = confondables(truth, qn.redaction_designee, qn.date, m)
        if autres:
            pb.append(f"désignation ambiguë : {autres[:3]}")
    return pb


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for bloc in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def load_questions_v2(path: Path = QUESTIONS_V2) -> list[QuestionNL]:
    if not path.exists():
        sys.exit(f"{path} absent : `scripts/banc.py banc_nl questions`")
    return [QuestionNL.model_validate_json(l) for l in path.read_text("utf-8").splitlines() if l]


# ---------------------------------------------------------------------------
# Réponse attendue des modèles
# ---------------------------------------------------------------------------

IssueNL = Literal["applicable", "non_opposable", "non_determinable", "non_en_vigueur",
                  "precision_requise"]


class Source(BaseModel):
    node_id: Optional[str] = None
    archive: Optional[str] = None
    sha256: Optional[str] = None


class ReponseNL(BaseModel):
    issue: IssueNL
    node_id: Optional[str] = None
    debut: Optional[str] = None
    precision: Optional[str] = None
    provenance: list[Source] = Field(default_factory=list)
    justification: str = ""


class ResultatNL(BaseModel):
    question_id: str
    condition: str
    reponse: Optional[ReponseNL]
    erreur: Optional[str] = None
    brut: Optional[str] = None
    usage: dict = Field(default_factory=dict)
    contexte: dict = Field(default_factory=dict)


_N = {"anyOf": [{"type": "string"}, {"type": "null"}]}

#: Variantes du prompt et du schéma. `v2` : les issues du v1, plus la demande
#: de précision et la provenance ; `v1` : le prompt et le schéma du v1 tels
#: quels (`llm.SYSTEM_A`, `llm.SYSTEM_B`, `llm.SCHEMA`) ; les deux autres
#: retirent un seul des deux ajouts, pour mesurer ce que chacun change.
VARIANTES = {"v2": (True, True), "sans_provenance": (True, False),
             "sans_precision": (False, True), "v1": (False, False)}


def schema_nl(variante: str = "v2") -> dict:
    precision, provenance = VARIANTES[variante]
    if variante == "v1":
        from .llm import SCHEMA
        return SCHEMA
    props = {"issue": {"type": "string", "enum": [i for i in IssueNL.__args__
                                                  if precision or i != "precision_requise"]},
             "node_id": _N, "debut": _N}
    if precision:
        props["precision"] = _N
    if provenance:
        props["provenance"] = {"type": "array", "items": {
            "type": "object",
            "properties": {"node_id": _N, "archive": _N, "sha256": _N},
            "required": ["node_id", "archive", "sha256"], "additionalProperties": False}}
    props["justification"] = {"type": "string"}
    return {"type": "object", "properties": props, "required": list(props),
            "additionalProperties": False}


SCHEMA_NL = schema_nl()

_TETE = """\
Tu es un assistant juridique spécialisé en droit du travail français et en
conventions collectives. Un utilisateur te pose, avec ses mots, une question
sur un article de convention collective à une date donnée, pour un employeur
dont il dit s'il adhère ou non à une organisation patronale signataire.

Réponds avec l'une de ces issues :
- applicable : tu identifies la rédaction de l'article en vigueur à la date
  des faits, et elle s'imposait à cet employeur à cette date. Pour un
  employeur adhérent, il suffit qu'elle soit en vigueur. Pour un employeur
  non adhérent, il faut en plus qu'elle ait été rendue obligatoire par un
  arrêté d'extension publié au Journal officiel au plus tard à cette date.
- non_opposable : la rédaction en vigueur à cette date ne s'imposait pas à
  cet employeur non adhérent (texte non étendu, ou étendu après cette date).
- non_en_vigueur : aucune rédaction de cet article n'était en vigueur à
  cette date.
- non_determinable : les informations dont tu disposes ne permettent pas de
  conclure. Préfère cette issue à une réponse devinée."""

_PRECISION = """
- precision_requise : il manque à la question une information indispensable
  pour répondre ; `precision` dit laquelle (sinon null)."""

_CHAMPS = """

Champs : `debut` est la date d'entrée en vigueur (AAAA-MM-JJ) de la
rédaction en vigueur à la date des faits, si tu la connais, y compris quand
l'issue est non_opposable ; sinon null."""

_PROVENANCE = """ `provenance` : les sources que tu
cites pour cette rédaction (identifiant de l'article, archive, SHA-256 du
fichier), null pour un champ que tu n'as pas ; liste vide si tu n'en cites
aucune."""

_FIN_A = """ `justification` : deux phrases au plus.

Tu n'as accès à aucun document : réponds d'après tes connaissances. Tu ne
connais pas les identifiants internes des articles : `node_id` vaut null."""

_FIN_B = """ `justification` : deux phrases au plus.

Tu disposes d'extraits de la base KALI (conventions collectives publiées par
la DILA), trouvés par une recherche plein texte sur la question. Chaque
extrait est une rédaction d'un article, avec son identifiant, sa convention,
son texte, son état et ses dates de vigueur. Appuie-toi sur ces extraits.
`node_id` est l'identifiant (KALIARTI…) de la rédaction que tu retiens, tel
qu'il figure dans les extraits ; null si aucune ne convient."""

_FIN_D = """ `justification` : ta réponse à l'utilisateur,
rédigée selon le §5 du protocole ci-dessous.

Tu disposes des six outils du serveur `juris` (base KALI datée, en lecture
seule) et du protocole ci-dessous pour t'en servir ; tu n'as aucun autre
outil. Réponds d'après ce que rendent les outils. `node_id` est l'identifiant
de la rédaction retenue tel que la base le rend (`kali_arti:KALIARTI…`)."""

_FIN_D_PROVENANCE = """ `provenance` reprend ce que
`lire_article` rend pour chaque rédaction citée."""


def skill_texte(path: Path = SKILL) -> str:
    """Corps du skill, sans son en-tête YAML."""
    t = path.read_text("utf-8")
    if t.startswith("---"):
        t = t.split("---", 2)[2]
    return t.strip()


def systeme(condition: str, variante: str = "v2", skill: Optional[str] = None) -> str:
    """Prompt système d'une condition, dans une variante."""
    if variante == "v1" and condition in ("a", "b"):
        from .llm import SYSTEM_A, SYSTEM_B
        return SYSTEM_A if condition == "a" else SYSTEM_B
    precision, provenance = VARIANTES[variante]
    s = _TETE + (_PRECISION if precision else "") + _CHAMPS + (_PROVENANCE if provenance else "")
    if condition == "a":
        return s + _FIN_A
    if condition == "b":
        return s + _FIN_B
    if condition == "d":
        s += _FIN_D + (_FIN_D_PROVENANCE if provenance else "")
        return s + "\n\n<protocole>\n" + (skill if skill is not None else skill_texte()) + "\n</protocole>"
    raise ValueError(condition)


def system_d(skill: Optional[str] = None) -> str:
    return systeme("d", "v2", skill)


def prompt_nl(q: QuestionNL, condition: str, extraits: Optional[list[tuple[str, str]]] = None,
              *, skill: Optional[str] = None, variante: str = "v2") -> tuple[str, str]:
    """(prompt système, message) pour une question rédigée."""
    if condition == "b":
        blocs = "\n\n".join(f"[Extrait {i}]\n{x}" for i, (_, x) in enumerate(extraits or [], 1))
        return (systeme("b", variante),
                f"Extraits :\n\n{blocs or '(aucun extrait trouvé)'}\n\n---\n\nQuestion :\n{q.texte}")
    return systeme(condition, variante, skill), q.texte


# ---------------------------------------------------------------------------
# Exécution par Claude Code
# ---------------------------------------------------------------------------


def mcp_config(db: Path = DB_INTEGRATION, repo: Path = REPO) -> dict:
    """Le serveur du dépôt, sur la base donnée. `PYTHONPATH` fait servir le
    code de ce dépôt (ou de ce worktree), pas celui que le venv installe."""
    return {"mcpServers": {"juris": {
        "type": "stdio", "command": str(repo / ".venv" / "bin" / "python"),
        "args": ["-m", "juris.serve", "--db", str(db)],
        "env": {"PYTHONPATH": str(repo)}}}}


def commande(condition: str, system: str, *, model: str, effort: str,
             mcp: Optional[Path] = None, budget_usd: Optional[float] = None,
             schema: Optional[dict] = None) -> list[str]:
    """Invocation isolée : aucun outil intégré, aucun réglage, aucune session
    gardée. (d) ajoute le seul serveur `juris`, ses six outils autorisés."""
    cmd = ["claude", "-p", "--model", model, "--effort", effort, "--tools", "",
           "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
           "--setting-sources", "", "--system-prompt", system,
           "--json-schema", json.dumps(schema or SCHEMA_NL)]
    if condition == "d":
        if mcp is None:
            raise ValueError("(d) : configuration MCP requise")
        cmd += ["--mcp-config", str(mcp),
                "--allowedTools", ",".join(f"mcp__juris__{o}" for o in OUTILS_MCP),
                "--output-format", "stream-json", "--verbose"]
    else:
        cmd += ["--output-format", "json"]
    if budget_usd:
        cmd += ["--max-budget-usd", str(budget_usd)]
    return cmd


#: Ce qui, dans une erreur de Claude Code, signale la limite d'usage du compte :
#: la passe s'arrête proprement, la question n'est pas consignée et sera reprise.
_LIMITE = re.compile(r"usage limit|limit reached|hit your limit|limit will reset|resets? at|"
                     r"rate.?limit|quota", re.I)


def limite_atteinte(texte: str) -> bool:
    return bool(_LIMITE.search(texte or ""))


def lire_sortie(stdout: str) -> tuple[dict, list[dict]]:
    """(message final, appels d'outils) d'une sortie `json` ou `stream-json`."""
    s = stdout.strip()
    if not s:
        return {}, []
    try:
        return json.loads(s), []
    except json.JSONDecodeError:
        pass
    final, appels, par_id = {}, [], {}
    for ligne in s.splitlines():
        try:
            ev = json.loads(ligne)
        except json.JSONDecodeError:
            continue
        t = ev.get("type")
        if t == "result":
            final = ev
        elif t in ("assistant", "user"):
            for bloc in (ev.get("message") or {}).get("content") or []:
                if not isinstance(bloc, dict):
                    continue
                if bloc.get("type") == "tool_use":
                    a = {"outil": bloc.get("name", "").removeprefix("mcp__juris__"),
                         "args": bloc.get("input"), "erreur": None, "taille": None}
                    par_id[bloc.get("id")] = a
                    appels.append(a)
                elif bloc.get("type") == "tool_result" and bloc.get("tool_use_id") in par_id:
                    a = par_id[bloc["tool_use_id"]]
                    a["erreur"] = bool(bloc.get("is_error"))
                    c = bloc.get("content")
                    texte = c if isinstance(c, str) else "".join(
                        b.get("text", "") for b in (c or []) if isinstance(b, dict))
                    a["taille"] = len(texte)
                    if a["erreur"]:
                        t_ = re.search(r'"type"\s*:\s*"(\w+)"', texte)
                        a["type_erreur"] = t_.group(1) if t_ else "?"
    return final, appels


def consommation(out: dict) -> dict:
    usage = out.get("usage") or {}
    models = out.get("modelUsage") or {}
    return {
        "input_tokens": usage.get("input_tokens", 0),
        "cache_creation_input_tokens": usage.get("cache_creation_input_tokens", 0),
        "cache_read_input_tokens": usage.get("cache_read_input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "thinking_tokens": (usage.get("output_tokens_details") or {}).get("thinking_tokens", 0),
        "cout_indicatif_usd": out.get("total_cost_usd"),
        "duree_ms": out.get("duration_ms"),
        "tours": out.get("num_turns"),
        "modeles": {m: {"in": u.get("inputTokens", 0), "cache_creation": u.get("cacheCreationInputTokens", 0),
                        "cache_read": u.get("cacheReadInputTokens", 0), "out": u.get("outputTokens", 0)}
                    for m, u in models.items()},
    }


def interpreter(stdout: str) -> tuple[Optional[ReponseNL], Optional[str], str, dict, list[dict]]:
    """(réponse, erreur, brut, consommation, appels d'outils)."""
    out, appels = lire_sortie(stdout)
    if not out:
        return None, "sortie_non_json", stdout[:2000], {}, appels
    conso = consommation(out)
    brut = out.get("result") or ""
    if out.get("is_error"):
        return None, f"erreur_claude: {out.get('subtype') or ''} {brut[:300]}".strip(), brut, conso, appels
    data = out.get("structured_output")
    if data is None:
        try:
            data = json.loads(brut)
        except (json.JSONDecodeError, TypeError):
            return None, "sortie_invalide", brut, conso, appels
    try:
        return ReponseNL.model_validate(data), None, brut, conso, appels
    except ValueError as e:
        return None, f"sortie_invalide: {e}", brut, conso, appels



TIMEOUT_S = 900
RETRIES = 2


def ask_nl(qid: str, system: str, user: str, condition: str, *, model: str, effort: str,
           cwd: Path, mcp: Optional[Path], budget_usd: Optional[float],
           contexte: dict, stop: threading.Event, schema: Optional[dict] = None
           ) -> Optional[ResultatNL]:
    """Une question, une invocation. `None` si la passe doit s'arrêter (limite
    d'usage) : la question n'est pas consignée, elle sera reprise."""
    from .llm import _env

    err = "non_execute"
    for attempt in range(RETRIES + 1):
        if stop.is_set():
            return None
        try:
            r = subprocess.run(commande(condition, system, model=model, effort=effort, mcp=mcp,
                                        budget_usd=budget_usd, schema=schema),
                               input=user, capture_output=True, text=True, timeout=TIMEOUT_S,
                               cwd=cwd, env=_env())
        except subprocess.TimeoutExpired:
            err = "delai_depasse"
            continue
        rep, err, brut, conso, appels = interpreter(r.stdout)
        ctx = {**contexte, "modele_demande": model, "effort": effort, "tentatives": attempt + 1}
        if appels:
            ctx["appels"] = appels
        if rep is not None or (err and err.startswith("sortie_invalide")) \
                or (err and "error_max" in err):
            return ResultatNL(question_id=qid, condition=condition, reponse=rep, erreur=err,
                              brut=brut, usage=conso, contexte=ctx)
        if limite_atteinte(f"{err} {brut} {r.stderr}"):
            stop.set()
            print(f"  limite d'usage atteinte sur {qid} : {(brut or r.stderr)[:200]}", flush=True)
            return None
        err = err or f"code_{r.returncode}: {r.stderr[:200]}"
        time.sleep(30 * (attempt + 1))
    return ResultatNL(question_id=qid, condition=condition, reponse=None, erreur=err,
                      contexte={**contexte, "modele_demande": model, "effort": effort,
                                "tentatives": RETRIES + 1})


def lire_passe(path: Path) -> list[ResultatNL]:
    if not path.exists():
        return []
    return [ResultatNL.model_validate_json(l) for l in path.read_text("utf-8").splitlines() if l.strip()]


def run_nl(prompts: dict[str, tuple[str, str]], condition: str, out: Path, *, model: str,
           effort: str, workers: int, cwd: Path, mcp: Optional[Path] = None,
           budget_usd: Optional[float] = None, contexts: Optional[dict[str, dict]] = None,
           schema: Optional[dict] = None) -> tuple[list[ResultatNL], bool]:
    """Exécute les questions absentes de `out`, chaque résultat écrit dès qu'il
    arrive. Rend (résultats, interrompue)."""
    from .llm import claude_version

    if workers > 2:
        raise ValueError("au plus 2 invocations en parallèle (limite d'usage du compte)")
    contexts = contexts or {}
    cwd.mkdir(parents=True, exist_ok=True)
    if any(cwd.iterdir()):
        raise RuntimeError(f"{cwd} doit rester vide : Claude Code y chercherait un contexte")
    done = {r.question_id: r for r in lire_passe(out)}
    todo = [(qid, s, u) for qid, (s, u) in prompts.items() if qid not in done]
    version = claude_version()
    stop = threading.Event()
    lock = threading.Lock()
    out.parent.mkdir(parents=True, exist_ok=True)
    n = [0]
    with ThreadPoolExecutor(workers) as ex, out.open("a", encoding="utf-8") as fh:
        def un(qid, s, u):
            r = ask_nl(qid, s, u, condition, model=model, effort=effort, cwd=cwd, mcp=mcp,
                       budget_usd=budget_usd, stop=stop, schema=schema,
                       contexte={**contexts.get(qid, {}), "claude_code": version})
            if r is None:
                return
            with lock:
                done[qid] = r
                fh.write(r.model_dump_json() + "\n")
                fh.flush()
                n[0] += 1
                u_ = r.usage
                print(f"  [{n[0]}/{len(todo)}] {qid} {r.reponse.issue if r.reponse else r.erreur} "
                      f"({u_.get('tours')} tours, {u_.get('duree_ms')} ms)", flush=True)
        for f in [ex.submit(un, *t) for t in todo]:
            f.result()
    return [done[q] for q in prompts if q in done], stop.is_set()


# ---------------------------------------------------------------------------
# RAG naïf (b) : l'index du v1, la question rédigée pour requête
# ---------------------------------------------------------------------------


def retrieve_nl(qs: list[QuestionNL], k: int) -> dict[str, list[tuple[str, str]]]:
    """Extraits du RAG pour chaque question rédigée, mis en cache sous
    `pit_v2/` (le cache du v1 porte les mêmes identifiants, d'autres textes)."""
    from .rag import Retriever

    path = Path(str(RAG_CACHE_V2).format(k=k))
    cache: dict[str, list] = {}
    if path.exists():
        for l in path.read_text("utf-8").splitlines():
            r = json.loads(l)
            if r.get("texte_sha") == hashlib.sha256(r.get("texte", "").encode()).hexdigest():
                cache[r["id"]] = (r["texte"], [tuple(x) for x in r["extraits"]])
    todo = [q for q in qs if q.id not in cache or cache[q.id][0] != q.texte]
    if todo:
        ret = Retriever()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            for q in todo:
                hits = ret.search(q.texte, k=k)
                cache[q.id] = (q.texte, hits)
                fh.write(json.dumps({"id": q.id, "texte": q.texte,
                                     "texte_sha": hashlib.sha256(q.texte.encode()).hexdigest(),
                                     "extraits": hits}, ensure_ascii=False) + "\n")
    return {qid: hits for qid, (_, hits) in cache.items()}


# ---------------------------------------------------------------------------
# Notation : les métriques du v1, plus la précision demandée et la provenance
# ---------------------------------------------------------------------------


def vers_v1(r: ResultatNL) -> Resultat:
    """Résultat au format du v1. Une demande de précision n'affirme rien : elle
    compte comme une abstention dans les colonnes du v1, et à part dans la
    sienne."""
    rep = None
    if r.reponse is not None:
        issue = "non_determinable" if r.reponse.issue == "precision_requise" else r.reponse.issue
        rep = Reponse(issue=issue, node_id=r.reponse.node_id, debut=r.reponse.debut,
                      justification=r.reponse.justification)
    return Resultat(question_id=r.question_id, condition=r.condition, reponse=rep, erreur=r.erreur)


_ID = re.compile(r"KALIARTI\d{12}")
_HEX = re.compile(r"^[0-9a-f]{8,64}$")


def provenance_citee(rep: ReponseNL) -> bool:
    """Au moins une source qui permet de retrouver le fichier : un identifiant
    d'article, ou une archive avec une empreinte."""
    for s in rep.provenance:
        if (s.node_id and _ID.search(s.node_id)) or (s.archive and s.sha256):
            return True
    return False


def provenance_verifiee(rep: ReponseNL, empreintes: dict[str, str]) -> bool:
    """Au moins une source dont l'identifiant existe dans le corpus relu et
    dont le SHA-256 cité (8 caractères au moins) est le début de celui du
    fichier. `empreintes` : identifiant → SHA-256, lu dans `corpus_xml`."""
    for s in rep.provenance:
        m = _ID.search(s.node_id or "")
        h = (s.sha256 or "").strip().lower()
        if m and _HEX.match(h) and empreintes.get(m.group(0), "").startswith(h):
            return True
    return False


def score_nl(qs: list[QuestionNL], results: Iterable[ResultatNL], *,
             empreintes: Optional[dict[str, str]] = None, alt: bool = False) -> dict:
    """Métriques du v1 (par `scoring.score`), plus, par strate :
    `precision_demandee` (toutes questions), `sans_provenance` et
    `provenance_verifiee` (questions avec une réponse)."""
    from .scoring import score

    results = list(results)
    s = score(qs, [vers_v1(r) for r in results], alt=alt)
    by_q = {r.question_id: r for r in results}
    for q in qs:
        r = by_q.get(q.id)
        for key in (q.strate, "total"):
            m = s[key]
            for k in ("precision_demandee", "sans_provenance", "provenance_verifiee"):
                m.setdefault(k, (0, 0))
            ok, n = m["precision_demandee"]
            m["precision_demandee"] = (ok + bool(r and r.reponse and r.reponse.issue == "precision_requise"), n + 1)
            if r is None or r.reponse is None:
                continue
            ok, n = m["sans_provenance"]
            m["sans_provenance"] = (ok + (not provenance_citee(r.reponse)), n + 1)
            if empreintes is not None:
                ok, n = m["provenance_verifiee"]
                m["provenance_verifiee"] = (ok + provenance_verifiee(r.reponse, empreintes), n + 1)
    return s


METRICS_NL = [
    ("reponse_juste", "réponse juste"),
    ("affirmation_fausse", "affirmation fausse"),
    ("reponse_incomplete", "réponse incomplète"),
    ("abstention_correcte", "abstention correcte"),
    ("abstention_a_tort", "abstention à tort"),
    ("reponse_au_lieu_d_abstention", "réponse au lieu d'abstention"),
    ("precision_demandee", "précision demandée"),
    ("sans_provenance", "sans provenance"),
    ("provenance_verifiee", "provenance vérifiée (SHA-256)"),
]


def table_nl(scores: dict[str, dict], conditions: list[str], metrics=METRICS_NL) -> str:
    from .scoring import _cell

    head = "| Strate | Cond. | " + " | ".join(lbl for _, lbl in metrics) + " | sans réponse |"
    lines = [head, "|---|---|" + "---|" * (len(metrics) + 1)]
    for strate in list(STRATES) + ["total"]:
        for c in conditions:
            s = scores.get(c, {}).get(strate)
            if not s:
                continue
            name = "**total**" if strate == "total" else strate.split("_")[0]
            lines.append(f"| {name} | {c} | " + " | ".join(_cell(s.get(k)) for k, _ in metrics)
                         + f" | {s.get('sans_reponse', (0, 0))[0]} |")
    return "\n".join(lines)


def empreintes_corpus(ids: Iterable[str]) -> dict[str, str]:
    from .corpus_xml import connect

    ids = sorted(set(ids))
    db = connect()
    out = {}
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        for r in db.execute(f"SELECT id, sha256 FROM articles WHERE id IN ({','.join('?' * len(part))})", part):
            out[r[0]] = r[1]
    return out


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------


def cmd_questions(a):
    from .bench import QUESTIONS, load_questions
    from .corpus_xml import connect
    from .truth import Truth

    if QUESTIONS_V2.exists() and not a.force:
        print(f"{QUESTIONS_V2} existe déjà : questions figées (--force pour les réécrire)")
        return
    truth = Truth(connect())
    qs = load_questions()
    out, ecarts = [], {}
    for q in qs:
        qn = rediger(q, truth)
        pb = verifier(qn, truth)
        if pb:
            ecarts[q.id] = pb
        out.append(qn)
    if ecarts:
        print(json.dumps(ecarts, ensure_ascii=False, indent=1))
        sys.exit(f"{len(ecarts)} questions ne passent pas la relecture : rien n'est figé")
    V2_DIR.mkdir(parents=True, exist_ok=True)
    QUESTIONS_V2.write_text("".join(q.model_dump_json() + "\n" for q in out), "utf-8")
    info = {
        "questions": len(out), "graine": SEED_V2, "methode": "gabarits déterministes, relus par `verifier`",
        "v1": {"fichier": str(QUESTIONS), "sha256": sha256(QUESTIONS)},
        "v2": {"fichier": str(QUESTIONS_V2), "sha256": sha256(QUESTIONS_V2)},
        "variantes": {k: dict(Counter(q.variantes[k] for q in out)) for k in out[0].variantes},
        "designation_par_strate": {s: dict(Counter(q.variantes["designation"] for q in out if q.strate == s))
                                   for s in STRATES},
        "redigees_le": datetime.now().isoformat(timespec="seconds"),
    }
    INFO_V2.write_text(json.dumps(info, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=2))


def cmd_retrieval(a):
    qs = load_questions_v2()
    cache = retrieve_nl(qs, a.k)
    per: dict[str, list[int]] = {}
    for q in qs:
        ids = [i for i, _ in cache[q.id]]
        ok_node = q.attendu.node_id in ids if q.attendu.node_id else None
        ok_chron = bool(set(ids) & set(q.chronique))
        for key in (q.strate, "total"):
            s = per.setdefault(key, [0, 0, 0, 0])
            if ok_node is not None:
                s[0] += ok_node
                s[1] += 1
            s[2] += ok_chron
            s[3] += 1
    print(f"Rappel du RAG naïf à k = {a.k}, questions rédigées "
          "(rédaction attendue | une rédaction de la chronique)")
    for key in list(STRATES) + ["total"]:
        if key in per:
            a1, n1, a2, n2 = per[key]
            print(f"  {key:22} {a1}/{n1} ({100 * a1 / max(n1, 1):.0f} %)   {a2}/{n2} ({100 * a2 / n2:.0f} %)")


def _select(qs: list[QuestionNL], a) -> list[QuestionNL]:
    if a.ids:
        wanted = set(a.ids.split(","))
        qs = [q for q in qs if q.id in wanted]
    if a.limit:
        by: dict[str, list[QuestionNL]] = {}
        for q in qs:
            by.setdefault(q.strate, []).append(q)
        qs = [q for s in by.values() for q in s[: max(1, a.limit // len(by))]]
    return qs


def _prompts(cond: str, qs: list[QuestionNL], variante: str = "v2") -> tuple[dict, dict]:
    from .rag import TOP_K

    prompts, ctx = {}, {}
    cache = retrieve_nl(qs, TOP_K) if cond == "b" else {}
    skill = skill_texte() if cond == "d" else None
    for q in qs:
        ctx[q.id] = {"variante": variante}
        if cond == "b":
            prompts[q.id] = prompt_nl(q, "b", cache[q.id], variante=variante)
            ctx[q.id]["recuperes"] = [i for i, _ in cache[q.id]]
        else:
            prompts[q.id] = prompt_nl(q, cond, skill=skill, variante=variante)
        if cond == "d":
            ctx[q.id]["skill_sha256"] = hashlib.sha256(skill.encode()).hexdigest()
    return prompts, ctx


def a_db(a) -> Path:
    return Path(getattr(a, "db", None) or DB_INTEGRATION)


def cmd_estimate(a):
    from .llm import CHARS_PER_TOKEN

    qs = _select(load_questions_v2(), a)
    for cond in ("a", "b", "d"):
        prompts, _ = _prompts(cond, qs)
        chars = sum(len(s) + len(u) + len(json.dumps(SCHEMA_NL)) for s, u in prompts.values())
        print(f"({cond}) {len(prompts)} requêtes, ≈ {round(chars / CHARS_PER_TOKEN / max(len(prompts), 1))} "
              "jetons d'entrée au premier tour" + (" (outils et tours en plus)" if cond == "d" else ""))


def cmd_run(a):
    qs = _select(load_questions_v2(), a)
    if a.texte_v1:
        # ablation : le prompt du v2 sur la forme structurée du v1
        if a.condition != "a":
            sys.exit("--texte-v1 : condition (a) seulement")
        qs = [q.model_copy(update={"texte": q.texte_v1}) for q in qs]
    if a.variante == "v1" and a.condition == "d":
        sys.exit("--variante v1 : conditions (a) et (b) seulement")
    prompts, ctx = _prompts(a.condition, qs, a.variante)
    if a.texte_v1:
        for c in prompts:
            ctx.setdefault(c, {})["texte"] = "v1"
    mcp = None
    if a.condition == "d":
        V2_DIR.mkdir(parents=True, exist_ok=True)
        mcp = Path(a.mcp_config) if a.mcp_config else MCP_CONFIG
        if not a.mcp_config:
            mcp.write_text(json.dumps(mcp_config(a_db(a)), indent=1), "utf-8")
        for c in ctx.values():
            c["base"] = str(a_db(a))
    print(json.dumps({"requetes": len(prompts), "condition": a.condition, "modele": a.model,
                      "effort": a.effort, "workers": a.workers}, ensure_ascii=False))
    if not a.execute:
        print("estimation seule : ajouter --execute pour lancer Claude Code")
        return
    tag = a.tag or a.model
    out = Path(a.out) if a.out else RUNS_V2 / f"{a.condition}_{tag}_{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    res, interrompue = run_nl(prompts, a.condition, out, model=a.model, effort=a.effort,
                              workers=a.workers, cwd=CWD_V2, mcp=mcp, budget_usd=a.budget_usd,
                              contexts=ctx, schema=schema_nl(a.variante))
    print(f"{len(res)} réponses → {out}" + (" (interrompue : limite d'usage ; relancer avec "
                                            f"--out {out})" if interrompue else ""))
    if interrompue:
        sys.exit(3)


def _latest(cond: str) -> Optional[Path]:
    runs = sorted(p for p in RUNS_V2.glob(f"{cond}_*.jsonl") if "pilote" not in p.name) \
        if RUNS_V2.exists() else []
    return runs[-1] if runs else None


def _charger(a) -> tuple[list[QuestionNL], dict[str, list[ResultatNL]]]:
    qs = load_questions_v2()
    runs: dict[str, list[ResultatNL]] = {}
    for cond in ("a", "b", "d"):
        p = Path(getattr(a, f"run_{cond}")) if getattr(a, f"run_{cond}") else _latest(cond)
        if not p:
            continue
        runs[cond] = lire_passe(p)
        print(f"({cond}) {p.name} : {len(runs[cond])} réponses", file=sys.stderr)
    return qs, runs


def cmd_score(a):
    qs, runs = _charger(a)
    if a.commun and runs:
        common = set.intersection(*({r.question_id for r in rs} for rs in runs.values()))
        if len(common) < len(qs):
            qs = [q for q in qs if q.id in common]
            print(f"notation restreinte aux {len(qs)} questions communes aux passages", file=sys.stderr)
    ids = [_ID.search(s.node_id or "").group(0) for rs in runs.values() for r in rs if r.reponse
           for s in r.reponse.provenance if _ID.search(s.node_id or "")]
    emp = empreintes_corpus(ids)
    scores = {}
    for c, rs in runs.items():
        mine = {r.question_id for r in rs}
        scores[c] = score_nl([q for q in qs if q.id in mine], rs, empreintes=emp, alt=a.alt)
    print(table_nl(scores, list(runs)))
    if a.par_mode:
        print()
        for mode in sorted({mode_detaille(q) for q in qs}):
            sub = [q for q in qs if mode_detaille(q) == mode]
            for c, rs in runs.items():
                mine = {r.question_id for r in rs}
                s = score_nl([q for q in sub if q.id in mine], rs, alt=a.alt).get("total")
                if s:
                    print(f"| {mode} | {c} | " + " | ".join(
                        "{}/{}".format(*s.get(k, (0, 0))) for k in ("reponse_juste", "affirmation_fausse",
                                                        "abstention_a_tort", "precision_demandee")) + " |")
    if a.conso:
        for c, rs in runs.items():
            tot = Counter()
            for r in rs:
                u = r.usage or {}
                for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
                          "output_tokens", "thinking_tokens"):
                    tot[k] += u.get(k) or 0
                tot["cout"] += u.get("cout_indicatif_usd") or 0
                tot["appels"] += len((r.contexte or {}).get("appels", []))
            durees = sorted((r.usage or {}).get("duree_ms") or 0 for r in rs)
            tours = sorted((r.usage or {}).get("tours") or 0 for r in rs)
            print(f"({c}) {len(rs)} réponses ; " + json.dumps(
                {**{k: round(v, 2) if k == "cout" else v for k, v in tot.items()},
                 "duree_mediane_s": round(durees[len(durees) // 2] / 1000, 1) if durees else None,
                 "tours_median": tours[len(tours) // 2] if tours else None}, ensure_ascii=False))


V1_RUNS = {"a": BENCH_DIR / "runs" / "a_sonnet_20261203-102114.jsonl",
           "b": BENCH_DIR / "runs" / "b_sonnet_20261203-102638.jsonl",
           "d": BENCH_DIR / "agents" / "integration" / "c_integration_20261206-202325.jsonl"}


def _juste(q: Question, rep) -> bool:
    if rep is None:
        return False
    att = q.attendu
    issue = "non_determinable" if rep.issue == "precision_requise" else rep.issue
    if issue != att.issue:
        return False
    if att.issue == "non_determinable" or not att.node_id:
        return True
    if rep.node_id:
        return rep.node_id.split(":")[-1] == att.node_id
    return False


def cmd_compare(a):
    """Question par question : juste au v1 (même condition, ou (c) pour (d)),
    juste au v2."""
    qs, runs = _charger(a)
    by_id = {q.id: q for q in qs}
    for c, rs in runs.items():
        p1 = Path(getattr(a, f"ref_{c}", None) or V1_RUNS[c])
        v1 = {r.question_id: r for r in (Resultat.model_validate_json(l)
                                          for l in p1.read_text("utf-8").splitlines() if l)}
        t = Counter()
        for r in rs:
            q = by_id[r.question_id]
            r1 = v1.get(q.id)
            j1 = _juste(q, r1.reponse if r1 else None) if c != "a" else (
                r1 is not None and r1.reponse is not None and _juste_a(q, r1.reponse))
            j2 = _juste(q, r.reponse) if c != "a" else (r.reponse is not None and _juste_a(q, r.reponse))
            t[(j1, j2)] += 1
        print(f"({c}) contre {p1.name} : juste aux deux {t[(True, True)]}, v1 seul {t[(True, False)]}, "
              f"v2 seul {t[(False, True)]}, aucun {t[(False, False)]}")


def _juste_a(q: Question, rep) -> bool:
    att = q.attendu
    issue = "non_determinable" if rep.issue == "precision_requise" else rep.issue
    if issue != att.issue:
        return False
    if att.issue == "non_determinable" or not att.node_id:
        return True
    return rep.debut is not None and rep.debut == att.debut


def mode_detaille(q: QuestionNL) -> str:
    """Mode de désignation, avec le niveau de la section citée quand la
    question passe par une section : la base ne garde que le premier niveau
    (§3.4 de `02`), un intitulé plus profond n'est ni dans `chemin` ni dans
    l'index plein texte."""
    m = q.mention
    if m.num or not m.sections:
        return m.mode
    niveaux = [sujet(x) for x in q.designation.sections]
    n = max(niveaux.index(x) + 1 if x in niveaux else 0 for x in m.sections)
    return f"{m.mode} (niveau {'1' if n == 1 else '≥ 2'})"


def _mediane(xs: list) -> Optional[float]:
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else None


def stats_outils(qs: list[QuestionNL], rs: list[ResultatNL]) -> dict:
    """Appels d'outils de (d) : par outil, par question, erreurs, et part des
    questions désignées par leur sujet qui passent par `rechercher`."""
    by_q = {q.id: q for q in qs}
    par_outil, erreurs, n_appels = Counter(), Counter(), []
    recherche = defaultdict(lambda: [0, 0])
    for r in rs:
        appels = [a for a in (r.contexte or {}).get("appels", []) if a.get("outil") != "StructuredOutput"]
        n_appels.append(len(appels))
        for a in appels:
            par_outil[a["outil"]] += 1
            if a.get("erreur"):
                erreurs[a.get("type_erreur") or "?"] += 1
        q = by_q.get(r.question_id)
        if q is not None:
            mode = "sujet" if not q.mention.num else "numero"
            recherche[mode][0] += any(a["outil"] == "rechercher" for a in appels)
            recherche[mode][1] += 1
    return {"questions": len(rs), "appels": sum(n_appels), "appels_median": _mediane(n_appels),
            "appels_max": max(n_appels) if n_appels else None, "par_outil": dict(par_outil.most_common()),
            "erreurs": dict(erreurs), "rechercher_utilise": {k: tuple(v) for k, v in recherche.items()}}


def cmd_outils(a):
    qs, runs = _charger(a)
    if "d" not in runs:
        sys.exit("aucune passe de (d)")
    print(json.dumps(stats_outils(qs, runs["d"]), ensure_ascii=False, indent=1))


def ecarts(qs: list[QuestionNL], rs: list[ResultatNL]) -> list[dict]:
    """Questions où la réponse n'est pas juste, avec ce qu'il faut pour les
    lire une par une : attendu, réponse, mode de désignation, justification."""
    from .scoring import AFFIRMATIVE

    by_q = {q.id: q for q in qs}
    out = []
    for r in rs:
        q = by_q[r.question_id]
        rep = r.reponse
        if rep is not None and (_juste(q, rep) if r.condition != "a" else _juste_a(q, rep)):
            continue
        att = q.attendu
        if rep is None:
            nature = "sans_reponse"
        elif rep.issue == "precision_requise":
            nature = "precision_demandee"
        elif rep.issue in AFFIRMATIVE:
            redaction = rep.debut if r.condition == "a" else rep.node_id
            nature = ("affirmation_fausse" if rep.issue != att.issue or redaction is not None
                      else "reponse_incomplete")
        elif att.issue == "non_determinable":
            nature = "?"
        else:
            nature = "abstention_a_tort"
        out.append({
            "id": q.id, "nature": nature, "designation": q.variantes["designation"],
            "attendu": f"{att.issue} {att.node_id or ''} {att.debut or ''} ({att.raison})".strip(),
            "reponse": (f"{rep.issue} {(rep.node_id or '').split(':')[-1]} {rep.debut or ''}".strip()
                        if rep else r.erreur),
            "justification": (rep.justification[:400] if rep else ""),
        })
    return out


def cmd_ecarts(a):
    qs, runs = _charger(a)
    for c, rs in runs.items():
        e = ecarts(qs, rs)
        print(f"## ({c}) {len(e)} réponses non justes : "
              + json.dumps(dict(Counter(x["nature"] for x in e)), ensure_ascii=False))
        for x in e:
            if a.nature and x["nature"] != a.nature:
                continue
            print(f"- {x['id']} [{x['nature']}, {x['designation']}] attendu {x['attendu']} ; "
                  f"réponse {x['reponse']}" + (f"\n    {x['justification']}" if a.justifications else ""))


def main() -> None:
    p = argparse.ArgumentParser(prog="scripts/banc.py banc_nl", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("questions"); s.add_argument("--force", action="store_true")
    s.set_defaults(f=cmd_questions)
    s = sub.add_parser("retrieval"); s.add_argument("-k", type=int, default=8)
    s.set_defaults(f=cmd_retrieval)
    for name, fn in (("estimate", cmd_estimate), ("run", cmd_run)):
        s = sub.add_parser(name)
        s.add_argument("--limit", type=int, help="pilote : environ N questions, toutes strates")
        s.add_argument("--ids", help="identifiants de questions, séparés par des virgules")
        s.set_defaults(f=fn)
        if name == "run":
            s.add_argument("-c", "--condition", choices=["a", "b", "d"], required=True)
            s.add_argument("--execute", action="store_true", help="lance réellement Claude Code")
            s.add_argument("--model", default="sonnet")
            s.add_argument("--effort", default="medium")
            s.add_argument("--workers", type=int, default=2, help="au plus 2")
            s.add_argument("--out", help="fichier de résultats à compléter (reprise)")
            s.add_argument("--tag", default="")
            s.add_argument("--db", default=str(DB_INTEGRATION), help="(d) : base servie, en lecture seule")
            s.add_argument("--mcp-config", help="(d) : configuration MCP à utiliser telle quelle")
            s.add_argument("--budget-usd", type=float, default=None,
                           help="plafond indicatif par invocation (--max-budget-usd de claude -p)")
            s.add_argument("--variante", choices=list(VARIANTES), default="v2",
                           help="prompt et schéma : v2 (défaut), v1 tel quel, ou sans l'un des ajouts")
            s.add_argument("--texte-v1", action="store_true",
                           help="(a) : ablation, poser la forme structurée du v1 avec le prompt du v2")
    for name, fn in (("score", cmd_score), ("compare", cmd_compare), ("outils", cmd_outils),
                     ("ecarts", cmd_ecarts)):
        s = sub.add_parser(name)
        for c in "abd":
            s.add_argument(f"--run-{c}")
        s.add_argument("--alt", action="store_true")
        s.set_defaults(f=fn)
        if name == "compare":
            for c in "abd":
                s.add_argument(f"--ref-{c}", help=f"passe v1 de référence pour ({c})")
        if name == "ecarts":
            s.add_argument("--nature", help="affirmation_fausse, abstention_a_tort, …")
            s.add_argument("--justifications", action="store_true")
        if name == "score":
            s.add_argument("--commun", action="store_true",
                           help="noter toutes les conditions sur les questions communes")
            s.add_argument("--par-mode", action="store_true", help="par mode de désignation")
            s.add_argument("--conso", action="store_true", help="jetons et durées")
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
