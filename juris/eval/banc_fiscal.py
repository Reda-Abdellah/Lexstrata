"""Banc fiscal v1 (EVAL-05) : la rédaction applicable à un fait générateur daté.

    scripts/banc.py banc_fiscal tirage                 # questions, figées (≈ 30 s)
    scripts/banc.py banc_fiscal dossiers               # ce que lit la vérité, sans le module
    scripts/banc.py banc_fiscal verite --execute --limit 3 --workers 1   # pilote
    scripts/banc.py banc_fiscal verite --execute --workers 2
    scripts/banc.py banc_fiscal figer-verite
    scripts/banc.py banc_fiscal run -c c               # la base, sans modèle
    scripts/banc.py banc_fiscal run -c a --execute --limit 7   # pilote : une par strate
    scripts/banc.py banc_fiscal run -c d --execute --budget-usd 1.5
    scripts/banc.py banc_fiscal score                  # tableau par condition et par strate
    scripts/banc.py banc_fiscal conventions            # les conventions de la décision 0025
    scripts/banc.py banc_fiscal empreintes

Tout est écrit sous `JURIS_DATA_ROOT/eval/fiscal_v1/`. Doc : `docs/10_banc_fiscal.md`.

**La question** : « Question posée le 1er décembre 2026. Pour un exercice clos le
31 décembre 2019, quelle rédaction de l'article 39 C du code général des impôts
s'applique ? » — un code, un numéro, un fait (nature et date), une date de question.

**Le tirage** ne lit ni la grammaire de la relation ni la règle de sélection de
DATA-16 (`juris/query/fait_generateur.py`, l'objet de l'épreuve) : les strates se
reconnaissent à des motifs lexicaux écrits ici, sur le `NOTA` brut et les dates de
vigueur de la source. La graine est fixée avant le premier tirage (`GRAINE`). Sont
exclues les chroniques que DATA-16 a lues : ses deux tirages de contrôle, les trois
chroniques de mise au point, les chroniques de ses tests, les articles cités au §2.9
bis de `docs/02`, et toute la moitié 0 de la population, sur laquelle la grammaire a
été mise au point (`moitie`, comme `mesures_elargissement.moitie`). Une chronique ne
porte qu'une question.

**La vérité** est établie par lecture, par un modèle de langue et non par un juriste
(comme la décision 0021) : Claude Opus par `claude -p`, avec le seul outil WebFetch,
limité à Légifrance ; il lit le dossier de l'article (rédactions, vigueur, textes
modificatifs, `NOTA`, tirés de la source), vérifie sur Légifrance la rédaction à la
date du fait et à la date de la question, lit au besoin l'article d'application du
texte modificatif, et décide : une rédaction, aucune, plusieurs en partie (« mixte »)
ou non déterminable. Il ne voit jamais la sortie de la base ni la strate.

**Les conditions** : (a) Claude Sonnet seul, sans outil ; (c) la base,
`Lecture.norme_a_date(…, fait_generateur=…)`, sans modèle ; (d) Claude Sonnet avec
les outils du serveur MCP `juris` sur la base d'intégration. Une question par
invocation de `claude -p`, depuis un répertoire vide, sans réglage ni mémoire ;
pas d'API facturée (`llm._env`). Au plus deux invocations en parallèle ; une limite
d'usage arrête la passe proprement, la question en cours n'est pas consignée.

Pas de conseil juridique : le banc compare des restitutions de normes datées.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sqlite3
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from .corpus_xml import DATA_ROOT

BANC = DATA_ROOT / "eval" / "fiscal_v1"
QUESTIONS = BANC / "questions_v1.jsonl"
TIRAGE_INFO = BANC / "tirage.info.json"
DOSSIERS = BANC / "dossiers_v1.jsonl"
VERITE_PASSES = BANC / "verite_passes.jsonl"
VERITE = BANC / "verite_v1.jsonl"
RUNS = BANC / "runs"
CWD = BANC / "claude_cwd"
MCP_CONFIG = BANC / "mcp_juris.json"
EMPREINTES = BANC / "empreintes.json"

DB_INTEGRATION = DATA_ROOT / "derived" / "agents" / "integration.sqlite"
REPO = Path(__file__).resolve().parents[2]
FIXTURES_DATA16 = REPO / "tests" / "fixtures" / "fait_generateur"

#: Graine du tirage, fixée le 2026-12-07 avant tout tirage (EVAL-05 : 2026-12-07, tâche 05).
GRAINE = 2026120705
#: Date de la question par défaut : la base d'intégration dit le droit au 7 décembre 2026.
DATE_QUESTION = date(2026, 12, 1)

CODES: dict[str, tuple[str, str]] = {
    "LEGITEXT000006069577": ("CGI", "du code général des impôts"),
    "LEGITEXT000006069568": ("CGI, ann. I", "de l'annexe I au code général des impôts"),
    "LEGITEXT000006069569": ("CGI, ann. II", "de l'annexe II au code général des impôts"),
    "LEGITEXT000006069574": ("CGI, ann. III", "de l'annexe III au code général des impôts"),
    "LEGITEXT000006069576": ("CGI, ann. IV", "de l'annexe IV au code général des impôts"),
    "LEGITEXT000006069583": ("LPF", "du livre des procédures fiscales"),
    "LEGITEXT000044595989": ("CIBS", "du code des impositions sur les biens et services"),
    "LEGITEXT000006071570": ("Douanes", "du code des douanes"),
}
CGI = "LEGITEXT000006069577"

#: Articles du CGI lus par DATA-15 et DATA-16 (exemples, vérifications Légifrance,
#: échecs commentés au §2.9 et au §2.9 bis de `docs/02`, décision 0025), et les deux
#: articles que touchent les listes de suppression non appliquées (1904, 1954).
NUMS_LUS_CGI = frozenset({
    "38", "83", "81", "197", "219", "209", "223 VK", "1600", "1468 bis", "1518 ter",
    "1649 quater B quater", "210 F", "278-0 bis", "296 quater", "244 quater W", "1387 A",
    "1904", "1954",
})

Strate = Literal["S1_unique", "S2_a_compter", "S3_au_plus_tard", "S4_ne_s_applique_pas",
                 "S5_decret_publication", "S6_fait_question", "S7_conventions"]
STRATES: tuple[str, ...] = ("S1_unique", "S2_a_compter", "S3_au_plus_tard", "S4_ne_s_applique_pas",
                            "S5_decret_publication", "S6_fait_question", "S7_conventions")
#: Questions visées par strate (120 en tout). S7 se partage entre quatre conventions.
QUOTAS: dict[str, int] = {"S1_unique": 14, "S2_a_compter": 30, "S3_au_plus_tard": 10,
                          "S4_ne_s_applique_pas": 14, "S5_decret_publication": 16,
                          "S6_fait_question": 20, "S7_conventions": 16}
QUOTAS_S7: dict[str, int] = {"au_titre_de": 4, "cumulatif": 4, "retroactivite": 4, "subdivision": 4}

LIBELLES_STRATES = {
    "S1_unique": "rédaction unique",
    "S2_a_compter": "NOTA « à compter du »",
    "S3_au_plus_tard": "NOTA « au plus tard »",
    "S4_ne_s_applique_pas": "« ne s'applique pas »",
    "S5_decret_publication": "date par décret ou par la publication",
    "S6_fait_question": "rédaction au fait ≠ rédaction à la question",
    "S7_conventions": "conventions de la décision 0025",
}


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Lecture lexicale du NOTA brut, pour le tirage seulement (indépendante de DATA-16)
# ---------------------------------------------------------------------------

MOIS = {"janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
        "juillet": 7, "août": 8, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11,
        "décembre": 12, "decembre": 12}
MOIS_NOMS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
             "septembre", "octobre", "novembre", "décembre")
_DATE = r"(1er|\d{1,2})(?:er)?\s+(" + "|".join(MOIS) + r")\s+(\d{4})"
RE_DATE = re.compile(_DATE, re.I)
RE_ANNEE = re.compile(r"\b(19[5-9]\d|20[0-3]\d)\b")
RE_APPLIQUE = re.compile(r"s['’]appliqu|applicables?\b|entr\w+\s+en\s+vigueur|prenn?\w*\s+effet", re.I)
RE_A_COMPTER = re.compile(r"(?:à\s+compter|à\s+partir)\s+d", re.I)
RE_AU_PLUS_TARD = re.compile(r"au\s+plus\s+tard", re.I)
RE_DECRET = re.compile(r"fixée?s?\s+par\s+(?:un\s+|le\s+|des\s+)?(?:décret|arrêté)|par\s+décret|"
                       r"publication\s+du\s+décret|décrets?\s+d['’]application|"
                       r"entrée\s+en\s+vigueur\s+du\s+décret", re.I)
RE_PUBLICATION = re.compile(r"lendemain\s+de\s+(?:la\s+|sa\s+|leur\s+)?publication|"
                            r"(?:à\s+compter|à\s+partir)\s+de\s+(?:la\s+date\s+de\s+)?(?:sa\s+|la\s+|leur\s+)"
                            r"publication|premier\s+jour\s+du\s+\w+\s+mois\s+suivant", re.I)
RE_NEG = re.compile(r"ne\s+s['’]appliqu\w+\s+(?:pas|plus)|n['’](?:est|sont)\s+(?:pas|plus)\s+applicables?|"
                    r"ne\s+(?:sont|est|seront|sera)\s+(?:pas|plus)\s+applicables?", re.I)
RE_AU_TITRE = re.compile(r"au\s+titre\s+de\s+(?:l['’]année\s+)?(19[5-9]\d|20[0-3]\d)\b", re.I)
RE_LOI = re.compile(r"n°\s*(\d{2,4}-\d{1,5})\s+du\s+" + _DATE, re.I)
RE_SUBDIVISION = re.compile(
    r"(?:^|[:,]\s*)(?:Le|Les|La|L['’])\s*(?:[IVX]+|\d+°|[A-H])\b(?:\s+(?:bis|ter|quater))?"
    r"(?:\s*(?:,|et|à)\s*(?:[IVX]+|\d+°)\b)*\s+(?:s['’]appliqu|est\s+applicable|sont\s+applicables|entr)")

#: Mots du fait, du plus spécifique au plus général, et la nature qu'ils donnent.
FAITS: tuple[tuple[re.Pattern, str], ...] = tuple((re.compile(p, re.I), n) for p, n in (
    (r"exercices?\s+clos", "exercice_clos"),
    (r"exercices?\s+ouverts?", "exercice_ouvert"),
    (r"exercices?", "exercice"),
    (r"impositions?|revenus|impôt\s+(?:sur\s+le\s+revenu\s+)?dû|années?\s+d['’]imposition|"
     r"cotisations?\s+dues?|taxes?\s+dues?|périodes?\s+d['’]imposition", "imposition"),
    (r"contrats?|baux|bail", "contrat"),
    (r"opérations?|cessions?|livraisons?|acquisitions?|dons\b|versements?|successions?|donations?|"
     r"mutations?|transmissions?|importations?|ventes?|prestations?|dépenses?|investissements?|"
     r"souscriptions?|plus-values|actes?\b|sommes|apports?|fusions?|rémunérations?|distributions?|"
     r"achats?|travaux|immatriculations?|propositions?\s+de\s+rectification|avis|décisions?|"
     r"demandes?|déclarations?|exportations?|émissions?|consommations?|mises?\s+à\s+la\s+consommation|"
     r"factures?|encaissements?|délivrances?|redevances?|primes?|indemnités?|intérêts|dividendes",
     "operation"),
))


def _d(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        d = date.fromisoformat(str(s)[:10])
    except ValueError:
        return None
    return None if d.year >= 2999 else d


def date_txt(m: re.Match) -> Optional[date]:
    j = 1 if m.group(1).lower() == "1er" else int(m.group(1))
    try:
        return date(int(m.group(3)), MOIS[m.group(2).lower()], j)
    except (ValueError, KeyError):
        return None


def date_longue(d: date) -> str:
    """« 1er mars 2020 », « 31 décembre 2019 »."""
    return f"{'1er' if d.day == 1 else d.day} {MOIS_NOMS[d.month - 1]} {d.year}"


def phrases(nota: str) -> list[str]:
    """Phrases du NOTA : coupées aux points, points-virgules et sauts de ligne."""
    out = []
    for p in re.split(r"(?<=[.;])\s+(?=[A-ZÀ-Ü(«])|\n+", nota or ""):
        p = " ".join(p.split())
        if p:
            out.append(p)
    return out


def fait_de(phrase: str, avant: int) -> Optional[tuple[str, str]]:
    """(mot, nature) du fait le plus proche avant la position `avant`, sinon le premier
    après ; None si la phrase ne nomme aucun fait."""
    meilleur = None
    for rx, nature in FAITS:
        for m in rx.finditer(phrase):
            d = avant - m.end() if m.end() <= avant else 10_000 + m.start() - avant
            if meilleur is None or d < meilleur[0]:
                meilleur = (d, m.group(0).lower(), nature)
        if meilleur is not None and meilleur[0] < 10_000 and nature.startswith("exercice"):
            break                           # « exercices clos » l'emporte sur « opérations »
    return (meilleur[1], meilleur[2]) if meilleur else None


class Ancre(_M):
    """Ce que le tirage lit dans une phrase du NOTA : le fait, sa nature, la date-pivot."""

    phrase: str
    mot: str
    nature: str
    jour: Optional[date] = None
    annee: Optional[int] = None
    plafond: Optional[date] = None
    texte_date: Optional[date] = None


def _texte_date(phrase: str, nota: str) -> Optional[date]:
    """Date du texte modificatif cité (« loi n° 2019-1479 du 28 décembre 2019 ») : dans la
    phrase, sinon la plus récente du NOTA."""
    for s in (phrase, nota):
        ds = [d for m in RE_LOI.finditer(s) if (d := date_txt(_sous(m)))]
        if ds:
            return max(ds)
    return None


class _Sous:
    """Vue d'un `RE_LOI` comme un `RE_DATE` (groupes 2 à 4 → 1 à 3)."""

    def __init__(self, m: re.Match):
        self.m = m

    def group(self, i: int) -> str:
        return self.m.group(i + 1)


def _sous(m: re.Match) -> Any:
    return _Sous(m)


def ancre(phrase: str, nota: str, declencheur: re.Pattern) -> Optional[Ancre]:
    """Le fait et la date qui suivent le déclencheur dans la phrase (« à compter du … »),
    ou la première date de la phrase s'il n'y en a pas après."""
    m = declencheur.search(phrase)
    if not m:
        return None
    apres = phrase[m.end():]
    jour = annee = None
    mj = RE_DATE.search(apres)
    ma = RE_ANNEE.search(apres)
    if mj and (not ma or mj.start() <= ma.start() + 8):
        jour = date_txt(mj)
    elif ma:
        annee = int(ma.group(1))
    if jour is None and annee is None:
        mj = RE_DATE.search(phrase)
        jour = date_txt(mj) if mj else None
    if jour is None and annee is None:
        return None
    f = fait_de(phrase, m.start() if m.start() > 0 else len(phrase))
    if f is None:
        return None
    mot, nature = f
    return Ancre(phrase=phrase, mot=mot, nature=nature, jour=jour, annee=annee,
                 texte_date=_texte_date(phrase, nota))


def traits(nota: Optional[str]) -> dict[str, Any]:
    """Les déclencheurs lexicaux d'un NOTA, et l'ancre de chacun. Clés : `a_compter`,
    `au_plus_tard`, `ne_s_applique_pas`, `decret`, `publication`, `au_titre_de`,
    `cumulatif`, `retroactivite`, `subdivision`, `datee` (une phrase d'application datée)."""
    out: dict[str, Any] = {}
    if not nota or not nota.strip():
        return out
    ps = phrases(nota)
    toutes: list[Ancre] = []                 # les ancres datées, pour le NOTA cumulatif
    for p in ps:
        if not RE_APPLIQUE.search(p) and not RE_NEG.search(p):
            continue
        if RE_NEG.search(p) and "ne_s_applique_pas" not in out:
            a = ancre(p, nota, RE_NEG)
            if a:
                out["ne_s_applique_pas"] = a
        if RE_AU_PLUS_TARD.search(p) and (RE_DECRET.search(p) or re.search(r"date\s+fixée", p, re.I)):
            if "au_plus_tard" not in out:
                a = ancre(p, nota, RE_AU_PLUS_TARD)
                if a:
                    a = a.model_copy(update={"plafond": a.jour})
                    out["au_plus_tard"] = a
            continue
        if RE_DECRET.search(p) and "decret" not in out:
            f = fait_de(p, len(p))
            if f:
                out["decret"] = Ancre(phrase=p, mot=f[0], nature=f[1], texte_date=_texte_date(p, nota))
            continue
        if RE_PUBLICATION.search(p) and "publication" not in out:
            f = fait_de(p, len(p))
            if f:
                out["publication"] = Ancre(phrase=p, mot=f[0], nature=f[1],
                                           texte_date=_texte_date(p, nota))
            continue
        if RE_NEG.search(p):
            continue
        if RE_A_COMPTER.search(p):
            a = ancre(p, nota, RE_A_COMPTER)
            if a:
                toutes.append(a)
                out.setdefault("a_compter", a)
                out.setdefault("datee", a)
                if a.jour and a.texte_date and (a.texte_date - a.jour).days > 366:
                    out.setdefault("retroactivite", a)
                if RE_SUBDIVISION.search(p):
                    out.setdefault("subdivision", a)
            continue
        m = RE_AU_TITRE.search(p)
        if m:
            f = fait_de(p, m.start())
            if f:
                a = Ancre(phrase=p, mot=f[0], nature=f[1], annee=int(m.group(1)),
                          texte_date=_texte_date(p, nota))
                toutes.append(a)
                out.setdefault("au_titre_de", a)
                out.setdefault("datee", a)
                if RE_SUBDIVISION.search(p):
                    out.setdefault("subdivision", a)
    lois = {m.group(1) for m in RE_LOI.finditer(nota)}
    datees = [p for p in ps if RE_APPLIQUE.search(p) and (RE_DATE.search(p) or RE_ANNEE.search(p))
              and fait_de(p, len(p))]
    if len(lois) >= 2 and len(datees) >= 2 and toutes:
        # La règle du texte le plus récent : c'est elle qui date la dernière modification.
        out["cumulatif"] = max(toutes, key=lambda x: (x.texte_date or date.min))
    return out


def nature_du_texte(texte: str) -> str:
    """Nature d'un fait pour une question sans NOTA daté, d'après le texte de l'article."""
    t = (texte or "").lower()
    if "exercice" in t and ("impôt sur les sociétés" in t or "bénéfice" in t):
        return "exercice"
    if "impôt sur le revenu" in t or "revenus" in t or "taxe foncière" in t or "cotisation foncière" in t \
            or "taxe d'habitation" in t:
        return "imposition"
    return "operation"


# ---------------------------------------------------------------------------
# Population, exclusions, tirage
# ---------------------------------------------------------------------------


class Red(_M):
    """Une rédaction telle que le tirage la lit : la source, sans interprétation."""

    node_id: str
    num: Optional[str]
    code: str
    etat: str
    debut: Optional[date]
    fin: Optional[date]
    chronique: str
    nota: Optional[str]
    longueur: int = 0

    @property
    def vivante(self) -> bool:
        return ("MORT_NE" not in self.etat.upper() and self.debut is not None
                and self.debut.year < 2222 and (self.fin is None or self.fin > self.debut))

    def en_vigueur(self, d: date) -> bool:
        if not self.vivante or self.debut > d:
            return False
        if self.fin is not None:
            return self.fin > d
        return self.etat.upper().startswith("VIGUEUR")


def moitie(chronique: str) -> int:
    """Moitié de la chronique, comme `mesures_elargissement.moitie` : chiffres de son
    identifiant, modulo 2. La grammaire de DATA-16 a été mise au point sur la moitié 0."""
    c = chronique.split(":", 1)[-1]
    return int(c[8:]) % 2 if c[8:].isdigit() else 0


def charger(db: sqlite3.Connection) -> list[Red]:
    codes = list(CODES)
    q = ("SELECT node_id, num, code, state, valid_start, valid_end, chronicle_id, nota, "
         "length(text) FROM nodes WHERE fond = 'legi' AND kind = 'article' AND code IN "
         f"({','.join('?' * len(codes))})")
    return [Red(node_id=n, num=num, code=c, etat=s or "", debut=_d(vs), fin=_d(ve),
                chronique=ch or n, nota=nota, longueur=lg or 0)
            for n, num, c, s, vs, ve, ch, nota, lg in db.execute(q, codes)]


def ids_fichier(p: Path) -> set[str]:
    return {x.strip() for x in p.read_text().split() if x.strip()} if p.exists() else set()


def exclusions(reds: list[Red], *, fixtures: Path = FIXTURES_DATA16,
               supplementaires: Iterable[str] = ()) -> dict[str, str]:
    """Chroniques exclues du tirage → motif. Une chronique est exclue dès qu'une de ses
    rédactions figure dans un tirage ou une fixture de DATA-16, ou que son numéro (CGI) est
    cité au §2.9 / §2.9 bis de `docs/02`."""
    par_id = {r.node_id.split(":", 1)[-1]: r.chronique for r in reds}
    sources = {
        "tirage 1 de DATA-16 (EVAL-04)": ids_fichier(fixtures / "tirage_eval04.txt"),
        "exclus du tirage neuf de DATA-16": ids_fichier(fixtures / "exclus_tirage_neuf.txt"),
        "fixtures des tests de DATA-16": {p.stem for p in fixtures.glob("LEGIARTI*.xml")},
        "tirage 2 de DATA-16, reconstitué depuis la base": set(supplementaires),
    }
    out: dict[str, str] = {}
    for motif, ids in sources.items():
        for i in ids:
            c = par_id.get(i)
            if c:
                out.setdefault(c, motif)
    for r in reds:
        if r.code == CGI and (r.num or "") in NUMS_LUS_CGI:
            out.setdefault(r.chronique, "article lu par DATA-15 ou DATA-16 (§2.9, §2.9 bis)")
    return out


class QuestionFiscale(_M):
    """Une question figée : un code, un numéro, un fait daté, une date de question."""

    id: str
    strate: str
    etiquette: Optional[str] = Field(default=None, description="S7 : la convention visée")
    code: str
    num: str
    chronique: str
    ancre: Optional[str] = Field(default=None, description="rédaction dont le NOTA a servi au tirage")
    phrase: Optional[str] = Field(default=None, description="phrase du NOTA qui a servi au tirage")
    nature: str
    fait: str = Field(description="forme `nature:date` de la décision 0025, passée à la base")
    fait_libelle: str
    position: str = Field(description="place du fait choisie au tirage (borne, avant, après…)")
    date_question: date
    texte: str


def fait_ecrit(nature: str, jour: Optional[date] = None, annee: Optional[int] = None,
               ouverture: Optional[date] = None) -> str:
    if nature == "exercice":
        return f"exercice:{ouverture.isoformat()}/{jour.isoformat()}"
    return f"{nature}:{jour.isoformat() if jour else annee}"


_GENRE = {"cession": "une cession réalisée", "livraison": "une livraison effectuée",
          "acquisition": "une acquisition réalisée", "don": "un don effectué",
          "versement": "un versement effectué", "succession": "une succession ouverte",
          "donation": "une donation consentie", "mutation": "une mutation réalisée",
          "importation": "une importation réalisée", "vente": "une vente réalisée",
          "prestation": "une prestation réalisée", "dépense": "une dépense engagée",
          "investissement": "un investissement réalisé", "souscription": "une souscription réalisée",
          "acte": "un acte passé", "apport": "un apport réalisé", "fusion": "une fusion réalisée",
          "distribution": "une distribution effectuée", "achat": "un achat réalisé",
          "proposition de rectification": "une proposition de rectification adressée",
          "déclaration": "une déclaration déposée", "demande": "une demande déposée",
          "exportation": "une exportation réalisée", "facture": "une facture émise"}


def libelle_fait(nature: str, mot: str, jour: Optional[date], annee: Optional[int],
                 ouverture: Optional[date] = None) -> str:
    """Le fait en clair, tel que la question le pose."""
    if nature == "exercice_clos":
        return f"pour un exercice clos le {date_longue(jour)}"
    if nature == "exercice_ouvert":
        return f"pour un exercice ouvert le {date_longue(jour)}"
    if nature == "exercice":
        return f"pour l'exercice ouvert le {date_longue(ouverture)} et clos le {date_longue(jour)}"
    if nature == "imposition":
        if annee is not None:
            return f"pour l'imposition établie au titre de l'année {annee}"
        return f"pour une imposition dont le fait générateur intervient le {date_longue(jour)}"
    if nature == "contrat":
        return f"pour un contrat conclu le {date_longue(jour)}"
    for cle, lib in _GENRE.items():
        if (mot or "").lower().startswith(cle):
            return f"pour {lib} le {date_longue(jour)}"
    return f"pour une opération réalisée le {date_longue(jour)}"


def texte_question(code: str, num: str, fait_lib: str, q: date) -> str:
    return (f"Question posée le {date_longue(q)}. {fait_lib[0].upper()}{fait_lib[1:]}, quelle "
            f"rédaction de l'article {num} {CODES[code][1]} s'applique ?")


def _fin_mois(d: date) -> date:
    n = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return n - timedelta(days=1)


def _decaler_mois(d: date, mois: int) -> date:
    m = d.month - 1 + mois
    y = d.year + m // 12
    m = m % 12 + 1
    j = min(d.day, _fin_mois(date(y, m, 1)).day)
    return date(y, m, j)


def fait_autour(a: Ancre, rng: random.Random, positions: tuple[str, ...] = ("borne", "avant", "apres")
                ) -> Optional[tuple[str, Optional[date], Optional[int], Optional[date]]]:
    """(position, jour, année, ouverture) d'un fait placé autour de la date-pivot de l'ancre."""
    pos = rng.choice(positions)
    nature = a.nature
    if a.annee is not None and a.jour is None:
        n = a.annee + {"borne": 0, "avant": -1, "apres": rng.choice((1, 2, 3))}[pos]
        if nature in ("imposition",):
            return pos, None, n, None
        if nature == "exercice_ouvert":
            return pos, date(n, 1, 1), None, None
        if nature in ("exercice_clos", "exercice"):
            return pos, date(n, 12, 31), None, (date(n, 1, 1) if nature == "exercice" else None)
        return pos, date(n, rng.choice((3, 6, 9)), 15), None, None
    d0 = a.jour
    if d0 is None:
        return None
    if nature == "imposition":
        n = d0.year + {"borne": 0, "avant": -1, "apres": rng.choice((1, 2))}[pos]
        return pos, None, n, None
    if nature in ("exercice_clos", "exercice"):
        if pos == "borne":
            j = d0
        elif pos == "avant":
            j = rng.choice((_decaler_mois(d0, -12), _decaler_mois(d0, -6), d0 - timedelta(days=1)))
        else:
            j = rng.choice((_decaler_mois(d0, 12), _decaler_mois(d0, 6), _decaler_mois(d0, 24)))
        j = _fin_mois(j) if j.day > 27 or pos != "avant" else j
        ouv = (_decaler_mois(j, -12) + timedelta(days=1)) if nature == "exercice" else None
        # La clôture ramenée en fin de mois peut retomber sur la borne, ou la dépasser :
        # l'étiquette suit la date obtenue (corrigé avant toute lecture des étiquettes).
        pos = "borne" if j == d0 else ("avant" if j < d0 else "apres")
        return pos, j, None, ouv
    if nature == "exercice_ouvert":
        j = {"borne": d0, "avant": rng.choice((_decaler_mois(d0, -12), d0 - timedelta(days=1))),
             "apres": rng.choice((_decaler_mois(d0, 12), _decaler_mois(d0, 6)))}[pos]
        return pos, j, None, None
    j = {"borne": d0, "avant": d0 - timedelta(days=rng.choice((1, 45, 200))),
         "apres": d0 + timedelta(days=rng.choice((20, 150, 400)))}[pos]
    return pos, j, None, None


def fait_dans(nature: str, lo: date, hi: date, rng: random.Random
              ) -> Optional[tuple[Optional[date], Optional[int], Optional[date]]]:
    """(jour, année, ouverture) d'un fait situé dans [lo, hi[ (vigueur d'une rédaction)."""
    if hi <= lo:
        return None
    if nature == "imposition":
        annees = [y for y in range(lo.year, hi.year + 1) if date(y, 1, 1) >= lo and date(y, 12, 31) < hi]
        if annees:
            return None, rng.choice(annees), None
        return None, rng.choice(range(lo.year, hi.year + 1)), None   # année coupée : voulu
    if nature in ("exercice", "exercice_clos"):
        fins = [date(y, 12, 31) for y in range(lo.year, hi.year + 1) if lo <= date(y, 12, 31) < hi]
        j = rng.choice(fins) if fins else lo + timedelta(days=rng.randrange((hi - lo).days))
        ouv = (_decaler_mois(j, -12) + timedelta(days=1)) if nature == "exercice" else None
        return j, None, ouv
    j = lo + timedelta(days=rng.randrange((hi - lo).days))
    return j, None, None


class Tireur:
    """Le tirage, déterministe pour une population, des exclusions et une graine."""

    def __init__(self, reds: list[Red], exclues: dict[str, str], *, graine: int = GRAINE,
                 date_question: date = DATE_QUESTION, textes: Optional[Callable[[str], str]] = None):
        self.graine = graine
        self.date_question = date_question
        self.textes = textes or (lambda nid: "")
        self.par_chron: dict[str, list[Red]] = defaultdict(list)
        for r in reds:
            self.par_chron[r.chronique].append(r)
        for rs in self.par_chron.values():
            rs.sort(key=lambda r: (r.debut or date.min, r.node_id))
        self.par_cle: dict[tuple[str, str], set[str]] = defaultdict(set)
        for r in reds:
            if r.num:
                self.par_cle[(r.code, r.num)].add(r.chronique)
        self.exclues = exclues
        self.prises: set[str] = set()
        self.ecarts: Counter = Counter()

    # -- garde-fous communs ---------------------------------------------------

    def eligible(self, chron: str) -> bool:
        return chron not in self.exclues and chron not in self.prises and moitie(chron) == 1

    def vivantes(self, chron: str) -> list[Red]:
        return [r for r in self.par_chron[chron] if r.vivante]

    def a_la_date(self, chron: str, d: date) -> Optional[Red]:
        rs = [r for r in self.vivantes(chron) if r.en_vigueur(d)]
        return rs[0] if len(rs) == 1 else None

    def designation_unique(self, chron: str, d: date) -> bool:
        """À la date de la question, le numéro ne désigne que cette chronique en vigueur."""
        r = self.a_la_date(chron, d)
        if r is None or not r.num:
            return False
        autres = [c for c in self.par_cle[(r.code, r.num)] if c != chron
                  and any(x.en_vigueur(d) or (x.vivante and x.debut <= d and x.fin is None)
                          for x in self.par_chron[c])]
        return not autres

    def date_question_pour(self, chron: str, fait_jour: date, rng: random.Random) -> Optional[date]:
        """La date de la question : le 1er décembre 2026 si l'article y est en vigueur, sinon un
        jour de la vigueur de sa dernière rédaction, après le fait si possible."""
        if self.a_la_date(chron, self.date_question):
            return self.date_question
        rs = self.vivantes(chron)
        if not rs:
            return None
        dern = rs[-1]
        if dern.fin is None or dern.fin > self.date_question:
            return None
        lo = max(dern.debut, fait_jour) if fait_jour < dern.fin else dern.debut
        if dern.fin <= lo:
            return None
        return lo + timedelta(days=rng.randrange((dern.fin - lo).days))

    def question(self, strate: str, chron: str, *, nature: str, mot: str, pos: str,
                 jour: Optional[date], annee: Optional[int], ouverture: Optional[date],
                 rng: random.Random, ancre: Optional[Red] = None, phrase: Optional[str] = None,
                 date_q: Optional[date] = None, etiquette: Optional[str] = None
                 ) -> Optional[QuestionFiscale]:
        fj = jour or date(annee, 12, 31)
        if fj > self.date_question or fj.year < 1950:
            self.ecarts["fait hors des dates du banc"] += 1
            return None
        q = date_q or self.date_question_pour(chron, fj, rng)
        if q is None:
            self.ecarts["pas de date de question"] += 1
            return None
        if q < fj:
            self.ecarts["question antérieure au fait"] += 1
            return None
        if not self.designation_unique(chron, q):
            self.ecarts["désignation non unique à la date de la question"] += 1
            return None
        r = self.a_la_date(chron, q)
        lib = libelle_fait(nature, mot, jour, annee, ouverture)
        self.prises.add(chron)
        return QuestionFiscale(
            id="", strate=strate, etiquette=etiquette, code=r.code, num=r.num, chronique=chron,
            ancre=ancre.node_id if ancre else None, phrase=phrase, nature=nature,
            fait=fait_ecrit(nature, jour, annee, ouverture), fait_libelle=lib, position=pos,
            date_question=q, texte=texte_question(r.code, r.num, lib, q))

    # -- strates ----------------------------------------------------------------

    def candidats_nota(self, cle: str) -> list[tuple[Red, Ancre]]:
        """(rédaction, ancre) des rédactions vivantes dont le NOTA porte le déclencheur `cle`,
        une par chronique éligible (la plus ancienne qui le porte), triées par identifiant."""
        out: dict[str, tuple[Red, Ancre]] = {}
        for chron, rs in self.par_chron.items():
            if not self.eligible(chron):
                continue
            for r in rs:
                if not r.vivante:
                    continue
                t = traits(r.nota)
                if cle in t:
                    # Les strates sont disjointes : un NOTA à décret ou « au plus tard » n'est pas
                    # un « à compter » simple.
                    if cle == "a_compter" and any(k in t for k in ("au_plus_tard", "decret",
                                                                    "publication", "ne_s_applique_pas")):
                        continue
                    out[chron] = (r, t[cle])
                    break
        return sorted(out.values(), key=lambda x: x[0].node_id)

    def tirer_nota(self, strate: str, cle: str, n: int, rng: random.Random,
                   positions: tuple[str, ...] = ("borne", "avant", "apres"),
                   etiquette: Optional[str] = None) -> list[QuestionFiscale]:
        cands = self.candidats_nota(cle)
        rng.shuffle(cands)
        out = []
        for r, a in cands:
            if len(out) >= n:
                break
            if not self.eligible(r.chronique):
                continue
            if cle in ("decret", "publication"):
                base = a.texte_date or r.debut
                if base is None:
                    continue
                a = a.model_copy(update={"jour": base + timedelta(days=rng.choice((60, 120, 240)))})
                f = fait_autour(a, rng, ("borne",))
                pos = "apres_le_texte"
            elif cle == "au_plus_tard":
                base = a.texte_date or r.debut
                pos = rng.choice(("apres_plafond", "avant_plafond"))
                if pos == "apres_plafond" and a.plafond:
                    a2 = a.model_copy(update={"jour": a.plafond + timedelta(days=rng.choice((30, 200)))})
                elif base and a.plafond and a.plafond > base:
                    a2 = a.model_copy(update={"jour": base + (a.plafond - base) / 2})
                else:
                    continue
                f = fait_autour(a2, rng, ("borne",))
            else:
                f = fait_autour(a, rng, positions)
                pos = f[0] if f else ""
            if not f:
                continue
            _, jour, annee, ouv = f
            q = self.question(strate, r.chronique, nature=a.nature, mot=a.mot, pos=pos, jour=jour,
                              annee=annee, ouverture=ouv, rng=rng, ancre=r, phrase=a.phrase,
                              etiquette=etiquette)
            if q:
                out.append(q)
        return out

    def tirer_unique(self, n: int, rng: random.Random) -> list[QuestionFiscale]:
        cands = sorted(c for c in self.par_chron if self.eligible(c) and len(self.vivantes(c)) == 1)
        rng.shuffle(cands)
        out = []
        for chron in cands:
            if len(out) >= n:
                break
            r = self.vivantes(chron)[0]
            t = traits(r.nota)
            if "datee" in t:
                a = t["datee"]
                f = fait_autour(a, rng)
                if not f:
                    continue
                pos, jour, annee, ouv = f
                nature, mot, phrase = a.nature, a.mot, a.phrase
            else:
                nature, mot, phrase = nature_du_texte(self.textes(r.node_id)), "", None
                fin = r.fin or self.date_question
                if rng.random() < 0.3 and r.debut.year > 1960:
                    pos, lo, hi = "avant_creation", _decaler_mois(r.debut, -24), r.debut
                else:
                    pos, lo, hi = "vigueur", r.debut, min(fin, self.date_question)
                f = fait_dans(nature, lo, hi, rng)
                if not f:
                    continue
                jour, annee, ouv = f
            q = self.question("S1_unique", chron, nature=nature, mot=mot, pos=pos, jour=jour,
                              annee=annee, ouverture=ouv, rng=rng, ancre=r if phrase else None,
                              phrase=phrase)
            if q:
                out.append(q)
        return out

    def tirer_fait_question(self, n: int, rng: random.Random) -> list[QuestionFiscale]:
        """Rédaction au fait ≠ rédaction à la question, sans NOTA daté autour du fait ni après
        la question : la vigueur décide, et aucun texte postérieur à la question ne la change."""
        cands = sorted(c for c in self.par_chron if self.eligible(c) and len(self.vivantes(c)) >= 2)
        rng.shuffle(cands)
        out = []
        for chron in cands:
            if len(out) >= n:
                break
            rs = self.vivantes(chron)
            if any("datee" in traits(r.nota) or "decret" in traits(r.nota) for r in rs):
                continue
            passee = len(out) % 2 == 1           # une sur deux : question à une date passée
            cible = rng.choice(rs[:-1])
            i = rs.index(cible)
            fin = rs[i + 1].debut if cible.fin is None else min(cible.fin, rs[i + 1].debut)
            nature = nature_du_texte(self.textes(cible.node_id))
            f = fait_dans(nature, cible.debut, fin, rng)
            if not f:
                continue
            jour, annee, ouv = f
            date_q = None
            if passee:
                suivantes = [r for r in rs[i + 1:] if r.debut and r.debut > (jour or date(annee, 12, 31))]
                if not suivantes:
                    continue
                rq = rng.choice(suivantes)
                hi = min(x for x in (rq.fin, self.date_question) if x)
                if hi <= rq.debut:
                    continue
                date_q = rq.debut + timedelta(days=rng.randrange((hi - rq.debut).days))
            q = self.question("S6_fait_question", chron, nature=nature, mot="",
                              pos="vigueur_question_passee" if passee else "vigueur", jour=jour,
                              annee=annee, ouverture=ouv, rng=rng, date_q=date_q)
            if q:
                rq_ = self.a_la_date(chron, q.date_question)
                rf = self.a_la_date(chron, jour or date(annee, 6, 30))
                if rq_ is not None and rf is not None and rq_.node_id == rf.node_id:
                    self.prises.discard(chron)       # même rédaction : hors strate
                    self.ecarts["S6 : même rédaction au fait et à la question"] += 1
                    continue
                out.append(q)
        return out

    def tirer(self) -> list[QuestionFiscale]:
        """Les 120 questions, strate par strate, dans un ordre fixe ; chaque strate a son
        générateur, dérivé de la graine."""
        rng = lambda i: random.Random(self.graine * 100 + i)   # noqa: E731
        qs: list[QuestionFiscale] = []
        # Les strates rares d'abord : leurs chroniques ne sont pas prises par les autres.
        qs += self.tirer_nota("S3_au_plus_tard", "au_plus_tard", QUOTAS["S3_au_plus_tard"], rng(3))
        qs += self.tirer_nota("S4_ne_s_applique_pas", "ne_s_applique_pas",
                              QUOTAS["S4_ne_s_applique_pas"], rng(4))
        n5 = QUOTAS["S5_decret_publication"]
        qs += self.tirer_nota("S5_decret_publication", "decret", n5 // 2, rng(5))
        qs += self.tirer_nota("S5_decret_publication", "publication",
                              n5 - sum(q.strate == "S5_decret_publication" for q in qs), rng(15))
        for j, (cle, k) in enumerate(QUOTAS_S7.items()):
            qs += self.tirer_nota("S7_conventions", cle, k, rng(70 + j), etiquette=cle)
        qs += self.tirer_nota("S2_a_compter", "a_compter", QUOTAS["S2_a_compter"], rng(2))
        qs += self.tirer_unique(QUOTAS["S1_unique"], rng(1))
        qs += self.tirer_fait_question(QUOTAS["S6_fait_question"], rng(6))
        compte: Counter = Counter()
        out = []
        for s in STRATES:
            for q in [q for q in qs if q.strate == s]:
                compte[s] += 1
                out.append(q.model_copy(update={"id": f"F{s[1]}-{compte[s]:03d}"}))
        return out


# ---------------------------------------------------------------------------
# Dossiers : ce que lit la vérité (la source, jamais la règle de sélection)
# ---------------------------------------------------------------------------

TEXTE_MAX = 4000
REDACTIONS_MAX = 25


def dossier(db: sqlite3.Connection, q: QuestionFiscale) -> dict[str, Any]:
    """Le dossier d'une question : les rédactions de la chronique (identifiant, numéro, état,
    vigueur, textes modificatifs et leurs articles, NOTA entier) et le texte des rédactions en
    vigueur au fait, à la question, et de l'ancre. Lu dans `nodes` et `edges` (étage 1 :
    la source telle que lue du XML), sans rien de `juris.query`."""
    rows = db.execute("SELECT node_id, num, state, valid_start, valid_end, nota FROM nodes "
                      "WHERE chronicle_id = ? ORDER BY valid_start, node_id", (q.chronique,)).fetchall()
    jour_fait = _jour_fait(q)
    reds = []
    for nid, num, etat, vs, ve, nota in rows:
        mod = [{"texte": lbl, "article": src.split(":", 1)[-1] if src.startswith("legi_arti:") else src,
                "lien": kind}
               for src, lbl, kind in db.execute(
                   "SELECT src, label, kind FROM edges WHERE dst = ? AND kind IN ('modifie', 'abroge') "
                   "ORDER BY label", (nid,))]
        reds.append({"id": nid.split(":", 1)[-1], "num": num, "etat": etat, "debut": (vs or "")[:10] or None,
                     "fin": (ve or "")[:10] or None, "modifie_par": mod, "nota": nota or ""})
    omises = 0
    if len(reds) > REDACTIONS_MAX:
        # Fenêtre : de la rédaction en vigueur cinq ans avant le fait à la dernière avant la question.
        lo = date(max(jour_fait.year - 5, 1950), jour_fait.month, min(jour_fait.day, 28))
        garde = [r for r in reds if (r["fin"] is None or r["fin"] > lo.isoformat())]
        omises = len(reds) - len(garde)
        reds = garde
    a_lire = {q.ancre}
    for d in (jour_fait, q.date_question):
        for r in reds:
            if r["debut"] and r["debut"] <= d.isoformat() and (r["fin"] is None or r["fin"] > d.isoformat()) \
                    and "MORT_NE" not in (r["etat"] or ""):
                a_lire.add("legi_arti:" + r["id"])
    textes = {}
    for nid in sorted(x for x in a_lire if x):
        t = db.execute("SELECT text FROM nodes WHERE node_id = ?", (nid,)).fetchone()
        if t and t[0]:
            textes[nid.split(":", 1)[-1]] = t[0][:TEXTE_MAX] + (" […]" if len(t[0]) > TEXTE_MAX else "")
    return {"question_id": q.id, "code": q.code, "code_libelle": CODES[q.code][1],
            "num": q.num, "fait": q.fait_libelle, "date_question": q.date_question.isoformat(),
            "redactions": reds, "redactions_anterieures_omises": omises, "textes": textes}


def _jour_fait(q: QuestionFiscale) -> date:
    v = q.fait.split(":", 1)[1].split("/")[-1]
    return date(int(v), 12, 31) if len(v) == 4 else date.fromisoformat(v)


# ---------------------------------------------------------------------------
# Vérité : lecture par Claude Opus, WebFetch sur Légifrance seulement
# ---------------------------------------------------------------------------

MODELE_VERITE = "opus"
EFFORT_VERITE = "high"
OUTILS_VERITE = "WebFetch(domain:www.legifrance.gouv.fr)"

SCHEMA_VERITE = {
    "type": "object",
    "properties": {
        "issue": {"type": "string", "enum": ["redaction", "aucune", "mixte", "non_determinable"]},
        "node_id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "debut": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "redactions_mixte": {"type": "array", "items": {"type": "string"}},
        "fait_generateur_retenu": {"type": "string"},
        "fondement": {"type": "string", "enum": ["disposition_application", "vigueur_au_fait",
                                                 "aucune_redaction", "indetermine"]},
        "source_hors_base": {"type": "boolean"},
        "sources": {"type": "array", "items": {"type": "object", "properties": {
            "url": {"type": "string"}, "constat": {"type": "string"}},
            "required": ["url", "constat"], "additionalProperties": False}},
        "confiance": {"type": "string", "enum": ["certaine", "probable", "douteuse"]},
        "justification": {"type": "string"},
    },
    "required": ["issue", "node_id", "debut", "redactions_mixte", "fait_generateur_retenu",
                 "fondement", "source_hors_base", "sources", "confiance", "justification"],
    "additionalProperties": False,
}

SYSTEME_VERITE = """\
Tu établis la vérité d'un banc d'évaluation en droit fiscal français. Ta réponse sert de
référence : elle doit être vérifiée, jamais devinée.

La question : un fait générateur daté (exercice, imposition, opération, contrat) et un
article d'un code fiscal ; quelle rédaction de cet article s'applique à ce fait ? La
question est posée à une date donnée : réponds selon les textes publiés à cette date.

Tu reçois le dossier de l'article tel que la DILA le publie (base LEGI) : ses rédactions
successives (identifiant LEGIARTI, numéro, état, période de vigueur [début, fin[, textes
modificatifs et identifiant de leur article, NOTA entier), et le texte de quelques-unes.

Méthode, dans cet ordre :
1. Sur Légifrance, ouvre la page de l'article à la date du fait et à la date de la
   question : https://www.legifrance.gouv.fr/codes/article_lc/<LEGIARTI>/<AAAA-MM-JJ>
   (un identifiant de la chronique ; la date choisit la version affichée). Vérifie la
   période de vigueur et le texte modificatif affichés, et compare-les au dossier.
2. Lis les dispositions d'application : le NOTA de chaque rédaction qui pourrait
   s'appliquer et, quand le NOTA renvoie à un article du texte modificatif ou n'y suffit
   pas, cet article sur Légifrance :
   https://www.legifrance.gouv.fr/loda/article_lc/<LEGIARTI de l'article du texte>
   (identifiants dans `modifie_par`). Une date fixée par décret : cherche le décret s'il
   est cité ou si Légifrance l'indique.
3. Décide.

Règles de lecture :
- Une disposition d'application expresse (NOTA, article d'application du texte
  modificatif) l'emporte sur la date d'entrée en vigueur : une rédaction peut régir des
  faits antérieurs à sa vigueur (exercices clos à compter d'une date passée, revenus de
  l'année précédente) ; elle peut aussi être réservée à des faits postérieurs, la
  rédaction antérieure continuant alors de régir les faits antérieurs.
- À défaut de disposition d'application, la rédaction applicable est celle en vigueur à
  la date du fait générateur de l'impôt ou de la règle en cause. Dis lequel tu retiens
  (clôture de l'exercice, 31 décembre de l'année des revenus, 1er janvier de l'année
  d'imposition pour une imposition locale, date de l'opération ou de l'acte…).
- « aucune » : aucune rédaction de cet article ne régit ce fait (article créé pour des
  faits postérieurs, ou abrogé pour ce fait).
- « mixte » : aucune rédaction ne s'applique en entier ; une partie de l'article suit une
  rédaction, une autre partie une autre (un NOTA qui ne date qu'un paragraphe, par
  exemple). Donne les identifiants en cause dans `redactions_mixte`.
- « non_determinable » : les textes accessibles ne permettent pas de conclure (date fixée
  par un décret introuvable, dispositions contradictoires, information de la question
  insuffisante, comme un exercice dont on ne connaît que la clôture quand la règle vise
  les exercices ouverts). Ne comble pas un manque par une hypothèse : dis ce qui manque.
- Une exception qui dépend d'une condition que la question ne donne pas (agrément,
  promesse de vente, option, territoire…) ne change pas la réponse : la question porte sur
  le cas général. Signale-la dans la justification.

Champs : `node_id` est l'identifiant LEGIARTI de la rédaction applicable (issue
« redaction »), `debut` sa date d'entrée en vigueur (AAAA-MM-JJ), sinon null.
`source_hors_base` : vrai si la décision a demandé un texte autre que l'article et ses NOTA
(article du texte modificatif, décret…). `sources` : chaque page consultée et ce qu'elle
montre. `confiance` : certaine, probable ou douteuse. `justification` : cinq phrases au
plus, avec la phrase du texte qui fonde la décision. Aucun conseil juridique."""


def message_verite(d: dict[str, Any]) -> str:
    return ("Question : " + f"{d['fait'][0].upper()}{d['fait'][1:]}, quelle rédaction de l'article "
            f"{d['num']} {d['code_libelle']} s'applique ? (question posée le {d['date_question']})\n\n"
            "Dossier (source LEGI) :\n" + json.dumps(
                {k: v for k, v in d.items() if k not in ("question_id",)}, ensure_ascii=False, indent=1))


class Verite(_M):
    question_id: str
    issue: Literal["redaction", "aucune", "mixte", "non_determinable"]
    node_id: Optional[str] = None
    debut: Optional[date] = None
    redactions_mixte: list[str] = Field(default_factory=list)
    fait_generateur_retenu: str = ""
    fondement: str = ""
    source_hors_base: bool = False
    sources: list[dict[str, str]] = Field(default_factory=list)
    confiance: str = ""
    justification: str = ""

    @property
    def determinee(self) -> bool:
        return self.issue in ("redaction", "aucune")


# ---------------------------------------------------------------------------
# Conditions : (a) modèle seul, (c) la base, (d) modèle et outils MCP
# ---------------------------------------------------------------------------

MODELE = "sonnet"
EFFORT = "medium"

SCHEMA_REPONSE = {
    "type": "object",
    "properties": {
        "issue": {"type": "string", "enum": ["redaction", "aucune", "non_determinable"]},
        "node_id": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "debut": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "justification": {"type": "string"},
    },
    "required": ["issue", "node_id", "debut", "justification"],
    "additionalProperties": False,
}

_TETE = """\
Tu es un assistant juridique spécialisé en droit fiscal français. On te pose une question
datée : pour un fait générateur daté (un exercice, une imposition, une opération, un
contrat), quelle rédaction d'un article d'un code fiscal (code général des impôts et ses
annexes, livre des procédures fiscales, code des impositions sur les biens et services,
code des douanes) s'applique ? La rédaction applicable au fait peut différer de celle en
vigueur à la date de la question, et même de celle en vigueur à la date du fait, quand un
texte fixe ses propres conditions d'application. Réponds selon les textes publiés à la
date de la question.

Réponds avec l'une de ces issues :
- redaction : tu identifies la rédaction de l'article qui s'applique au fait ; `debut` est
  sa date d'entrée en vigueur (AAAA-MM-JJ), telle que Légifrance la publie.
- aucune : aucune rédaction de cet article ne s'applique à ce fait (article pas encore
  créé pour ce fait, ou abrogé pour lui).
- non_determinable : les informations dont tu disposes ne permettent pas de conclure.
  Préfère cette issue à une réponse devinée."""

SYSTEME_A = _TETE + """

`justification` : deux phrases au plus. Tu n'as accès à aucun document : réponds d'après
tes connaissances. Tu ne connais pas les identifiants internes des articles : `node_id`
vaut null."""

_CODES_TABLE = "\n".join(f"  - {CODES[c][0]} ({re.sub(r'^(?:du|de la|de l’|de) ', '', CODES[c][1])}) : "
                         f"`{c}`" for c in CODES)

SYSTEME_D = _TETE + f"""

`justification` : ta réponse à l'utilisateur, rédigée selon le §5 du protocole ci-dessous,
cinq phrases au plus. Tu disposes des outils du serveur `juris` (base LEGI et KALI datée,
en lecture seule) et du protocole ci-dessous ; tu n'as aucun autre outil. Réponds d'après
ce que rendent les outils. Pour un article de code, `norme_a_date` prend `code`
(identifiant du code), `num`, `date` (la date de la question) et `fait_generateur`
(`nature:date`, voir le protocole). Les codes fiscaux en base :
{_CODES_TABLE}
`node_id` est l'identifiant de la rédaction retenue tel que la base le rend
(`legi_arti:LEGIARTI…`)."""


class ReponseFiscale(_M):
    issue: Literal["redaction", "aucune", "non_determinable"]
    node_id: Optional[str] = None
    debut: Optional[str] = None
    justification: str = ""


class Resultat(_M):
    question_id: str
    condition: str
    reponse: Optional[ReponseFiscale] = None
    erreur: Optional[str] = None
    brut: str = ""
    usage: dict[str, Any] = Field(default_factory=dict)
    contexte: dict[str, Any] = Field(default_factory=dict)


def nu(i: Optional[str]) -> Optional[str]:
    """`legi_arti:LEGIARTI…` → `LEGIARTI…` ; l'identifiant nu inchangé."""
    if not i:
        return None
    m = re.search(r"LEGIARTI\d{12}", i)
    return m.group(0) if m else i.strip()


_RE_NATURES = re.compile(r"le NOTA rattache l'application à : ([a-z_, ]+) ; la question porte sur")


def fait_relance(q: QuestionFiscale, au_fait: Optional[dict]) -> Optional[str]:
    """(c′) : le fait reposé dans la première nature que la base suggère quand elle répond
    « nature différente » (décision 0025 : le motif dit laquelle demander), même date ; None
    sinon. Un exercice garde son jour de clôture ; une année d'imposition passe au
    31 décembre pour une nature datée au jour."""
    if not au_fait or au_fait.get("motif") != "nature_differente":
        return None
    m = _RE_NATURES.search(au_fait.get("explication") or "")
    if not m:
        return None
    natures = [n.strip() for n in m.group(1).split(",") if n.strip() in (
        "exercice_clos", "exercice_ouvert", "imposition", "operation", "contrat")]
    if not natures:
        return None
    n = natures[0]
    valeur = q.fait.split(":", 1)[1].split("/")[-1]
    if len(valeur) == 4 and n != "imposition":
        valeur = f"{valeur}-12-31"
    return f"{n}:{valeur}"


def repondre_base(lecture: Any, q: QuestionFiscale, *, relance: bool = False
                  ) -> tuple[ReponseFiscale, dict[str, Any]]:
    """(c) : `Lecture.norme_a_date` à la date de la question, avec le fait ; la rédaction
    listée sous ce numéro porte `au_fait`. Une liste vide, ou des chroniques qui ne
    s'accordent pas, rendent « non déterminable ». `relance` (c′) : sur « nature
    différente », une seconde question avec la nature suggérée (`fait_relance`)."""
    rep, ctx = _repondre_base(lecture, q, q.fait)
    if relance:
        f = fait_relance(q, ctx.get("au_fait"))
        if f:
            rep, ctx2 = _repondre_base(lecture, q, f)
            ctx = {**ctx2, "relance": f, "au_fait_premier": ctx.get("au_fait")}
    return rep, ctx


def _repondre_base(lecture: Any, q: QuestionFiscale, fait: str) -> tuple[ReponseFiscale, dict[str, Any]]:
    rep = lecture.norme_a_date(q.date_question, code=q.code, num=q.num, fait_generateur=fait,
                               limite=50)
    listees = [r for r in list(rep.articles) + list(rep.non_determinables)
               if (r.num or "") == q.num and r.au_fait is not None]
    ctx: dict[str, Any] = {"listees": [r.node_id for r in listees],
                           "decompte_en_vigueur": rep.decompte.en_vigueur}
    if not listees:
        return ReponseFiscale(issue="non_determinable",
                              justification="aucune rédaction listée sous ce numéro à la date de la "
                                            "question"), ctx
    fins = {(r.au_fait.issue, r.au_fait.redaction) for r in listees}
    a = listees[0].au_fait
    ctx["au_fait"] = a.model_dump(mode="json")
    if len(fins) > 1:
        return ReponseFiscale(issue="non_determinable",
                              justification="plusieurs chroniques listées, issues différentes"), ctx
    if a.issue in ("nota", "vigueur", "survie") and a.redaction:
        return ReponseFiscale(issue="redaction", node_id=a.redaction,
                              justification=f"{a.issue} : {a.explication}"[:1500]), ctx
    if a.issue == "aucune":
        return ReponseFiscale(issue="aucune", justification=a.explication[:1500]), ctx
    return ReponseFiscale(issue="non_determinable",
                          justification=f"{a.motif} : {a.explication}"[:1500]), ctx


def commande(condition: str, systeme: str, *, model: str, effort: str, schema: dict,
             mcp: Optional[Path] = None, budget_usd: Optional[float] = None,
             outils: Optional[str] = None) -> list[str]:
    """Invocation isolée de `claude -p` : aucun outil intégré (sauf `outils`, pour la
    vérité), aucun réglage, aucune session gardée ; (d) ajoute le seul serveur `juris`."""
    from .banc_nl import OUTILS_MCP

    cmd = ["claude", "-p", "--model", model, "--effort", effort,
           "--tools", "WebFetch" if outils else "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence", "--setting-sources", "",
           "--system-prompt", systeme, "--json-schema", json.dumps(schema)]
    if outils:
        cmd += ["--allowedTools", outils]
    if condition == "d":
        if mcp is None:
            raise ValueError("(d) : configuration MCP requise")
        cmd += ["--mcp-config", str(mcp),
                "--allowedTools", ",".join(f"mcp__juris__{o}" for o in OUTILS_MCP)]
    cmd += ["--output-format", "stream-json", "--verbose"] if (condition == "d" or outils) \
        else ["--output-format", "json"]
    if budget_usd:
        cmd += ["--max-budget-usd", str(budget_usd)]
    return cmd


def interpreter(stdout: str, modele: type[BaseModel]) -> tuple[Optional[dict], Optional[str], str,
                                                                dict, list[dict]]:
    """(données validées, erreur, brut, consommation, appels d'outils)."""
    from .banc_nl import consommation, lire_sortie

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
        return modele.model_validate(data).model_dump(mode="json"), None, brut, conso, appels
    except ValueError as e:
        return None, f"sortie_invalide: {e}", brut, conso, appels


class _ModeleVerite(_M):
    issue: str
    node_id: Optional[str]
    debut: Optional[str]
    redactions_mixte: list[str]
    fait_generateur_retenu: str
    fondement: str
    source_hors_base: bool
    sources: list[dict[str, str]]
    confiance: str
    justification: str


TIMEOUT_S = 1200
RETRIES = 2


def demander(qid: str, cmd: list[str], message: str, *, cwd: Path, stop: threading.Event,
             modele: type[BaseModel], contexte: dict) -> Optional[dict]:
    """Une question, une invocation ; `None` si la passe doit s'arrêter (limite d'usage)."""
    from .banc_nl import limite_atteinte
    from .llm import _env

    err = "non_execute"
    for tentative in range(RETRIES + 1):
        if stop.is_set():
            return None
        try:
            r = subprocess.run(cmd, input=message, capture_output=True, text=True, timeout=TIMEOUT_S,
                               cwd=cwd, env=_env())
        except subprocess.TimeoutExpired:
            err = "delai_depasse"
            continue
        data, err, brut, conso, appels = interpreter(r.stdout, modele)
        ctx = {**contexte, "tentatives": tentative + 1}
        if appels:
            ctx["appels"] = appels
        if data is not None or (err and err.startswith("sortie_invalide")) or (err and "error_max" in err):
            return {"question_id": qid, "donnees": data, "erreur": err, "brut": brut, "usage": conso,
                    "contexte": ctx}
        if limite_atteinte(f"{err} {brut} {r.stderr}"):
            stop.set()
            print(f"  limite d'usage atteinte sur {qid} : {(brut or r.stderr)[:200]}", flush=True)
            return None
        err = err or f"code_{r.returncode}: {r.stderr[:200]}"
        time.sleep(30 * (tentative + 1))
    return {"question_id": qid, "donnees": None, "erreur": err, "brut": "", "usage": {},
            "contexte": {**contexte, "tentatives": RETRIES + 1}}


def passe(travaux: list[tuple[str, list[str], str, dict]], out: Path, *, cwd: Path,
          modele: type[BaseModel], workers: int) -> bool:
    """Exécute les travaux (qid, commande, message, contexte) absents de `out` ; chaque
    résultat écrit dès qu'il arrive. Rend True si la passe a été interrompue."""
    from .llm import claude_version

    if workers > 2:
        raise ValueError("au plus 2 invocations en parallèle (limite d'usage du compte)")
    cwd.mkdir(parents=True, exist_ok=True)
    if any(cwd.iterdir()):
        raise RuntimeError(f"{cwd} doit rester vide : Claude Code y chercherait un contexte")
    faits = {json.loads(l)["question_id"] for l in out.read_text("utf-8").splitlines() if l.strip()} \
        if out.exists() else set()
    todo = [t for t in travaux if t[0] not in faits]
    version = claude_version()
    stop = threading.Event()
    lock = threading.Lock()
    out.parent.mkdir(parents=True, exist_ok=True)
    n = [0]
    with ThreadPoolExecutor(workers) as ex, out.open("a", encoding="utf-8") as fh:
        def un(qid, cmd, msg, ctx):
            r = demander(qid, cmd, msg, cwd=cwd, stop=stop, modele=modele,
                         contexte={**ctx, "claude_code": version})
            if r is None:
                return
            with lock:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                fh.flush()
                n[0] += 1
                u = r["usage"]
                issue = (r["donnees"] or {}).get("issue") or r["erreur"]
                print(f"  [{n[0]}/{len(todo)}] {qid} {issue} ({u.get('tours')} tours, "
                      f"{u.get('duree_ms')} ms, {u.get('cout_indicatif_usd')} $)", flush=True)
        for f in [ex.submit(un, *t) for t in todo]:
            f.result()
    return stop.is_set()


# ---------------------------------------------------------------------------
# Notation
# ---------------------------------------------------------------------------

Jugement = Literal["juste", "fausse_redaction", "fausse_issue", "au_lieu_d_abstention",
                   "partielle", "abstention_correcte", "abstention_a_tort", "sans_reponse"]


def meme_redaction(v: Verite, rep: ReponseFiscale, condition: str, *, tolerance_jours: int = 0) -> bool:
    """(c) et (d) : par l'identifiant ; (a), qui n'en a pas : par la date d'entrée en vigueur
    (à `tolerance_jours` près)."""
    if condition != "a" and nu(rep.node_id):
        return nu(rep.node_id) == nu(v.node_id)
    if rep.debut and v.debut:
        try:
            return abs((date.fromisoformat(rep.debut[:10]) - v.debut).days) <= tolerance_jours
        except ValueError:
            return False
    return False


def juger(v: Verite, rep: Optional[ReponseFiscale], condition: str, *, tolerance_jours: int = 0,
          debuts_mixte: Optional[dict[str, date]] = None) -> str:
    """Le jugement d'une réponse contre la vérité.

    * vérité déterminée (une rédaction, ou aucune) : `juste`, `fausse_redaction` (une autre
      rédaction), `fausse_issue` (aucune pour une rédaction, ou l'inverse), `abstention_a_tort` ;
    * vérité non déterminable : `abstention_correcte`, `au_lieu_d_abstention` ;
    * vérité « mixte » : `abstention_correcte`, `partielle` (une des rédactions en cause),
      `au_lieu_d_abstention` (une autre, ou « aucune »)."""
    if rep is None:
        return "sans_reponse"
    if rep.issue == "non_determinable":
        return "abstention_a_tort" if v.determinee else "abstention_correcte"
    if v.issue == "non_determinable":
        return "au_lieu_d_abstention"
    if v.issue == "mixte":
        if rep.issue == "redaction":
            if condition != "a" and nu(rep.node_id) in {nu(x) for x in v.redactions_mixte}:
                return "partielle"
            if condition == "a" and rep.debut and debuts_mixte:
                if any(rep.debut[:10] == d.isoformat() for d in debuts_mixte.values()):
                    return "partielle"
        return "au_lieu_d_abstention"
    if v.issue == "aucune":
        return "juste" if rep.issue == "aucune" else "fausse_issue"
    if rep.issue == "aucune":
        return "fausse_issue"
    return "juste" if meme_redaction(v, rep, condition, tolerance_jours=tolerance_jours) \
        else "fausse_redaction"


METRIQUES = [
    ("juste", "réponse juste"),
    ("affirmation_fausse", "affirmation fausse"),
    ("abstention_correcte", "abstention correcte"),
    ("abstention_a_tort", "abstention à tort"),
    ("au_lieu_d_abstention", "réponse au lieu d'abstention"),
    ("partielle", "réponse partielle (mixte)"),
    ("sans_reponse", "sans réponse"),
]


def scorer(qs: list[QuestionFiscale], verites: dict[str, Verite], resultats: dict[str, Resultat],
           condition: str, *, tolerance_jours: int = 0,
           debuts: Optional[dict[str, date]] = None) -> dict[str, dict[str, tuple[int, int]]]:
    """Par strate et au total : (compte, dénominateur) de chaque métrique. `juste` : la
    bonne rédaction, « aucune » à raison, ou une abstention correcte. Dénominateurs :
    toutes les questions pour `juste`, `affirmation_fausse`, `sans_reponse` ; les vérités
    déterminées pour `abstention_a_tort` ; les vérités non déterminables ou mixtes pour
    `abstention_correcte`, `au_lieu_d_abstention` ; les mixtes pour `partielle`.
    `affirmation_fausse` = une autre rédaction, une autre issue, ou une réponse là où la
    vérité s'abstient (comme au §5 de `docs/06`)."""
    out: dict[str, dict[str, list[int]]] = {}
    for q in qs:
        v = verites.get(q.id)
        if v is None:
            continue
        r = resultats.get(q.id)
        dm = {i: debuts[nu(i)] for i in v.redactions_mixte if debuts and nu(i) in debuts} if debuts else None
        j = juger(v, r.reponse if r else None, condition, tolerance_jours=tolerance_jours,
                  debuts_mixte=dm)
        for cle in (q.strate, "total"):
            m = out.setdefault(cle, {k: [0, 0] for k, _ in METRIQUES})
            m["juste"][1] += 1
            m["affirmation_fausse"][1] += 1
            m["sans_reponse"][1] += 1
            # Comme au §5 de `docs/06` : une abstention correcte est une réponse juste.
            m["juste"][0] += j in ("juste", "abstention_correcte")
            m["affirmation_fausse"][0] += j in ("fausse_redaction", "fausse_issue", "au_lieu_d_abstention")
            m["sans_reponse"][0] += j == "sans_reponse"
            if v.determinee:
                m["abstention_a_tort"][1] += 1
                m["abstention_a_tort"][0] += j == "abstention_a_tort"
            else:
                m["abstention_correcte"][1] += 1
                m["au_lieu_d_abstention"][1] += 1
                m["abstention_correcte"][0] += j == "abstention_correcte"
                m["au_lieu_d_abstention"][0] += j == "au_lieu_d_abstention"
                if v.issue == "mixte":
                    m["partielle"][1] += 1
                    m["partielle"][0] += j == "partielle"
    return {k: {m: tuple(x) for m, x in v.items()} for k, v in out.items()}


def cellule(x: Optional[tuple[int, int]]) -> str:
    if not x or not x[1]:
        return "—"
    return f"{x[0]}/{x[1]} ({round(100 * x[0] / x[1])} %)"


def table(scores: dict[str, dict], conditions: list[str]) -> str:
    tete = "| Strate | Cond. | " + " | ".join(l for _, l in METRIQUES) + " |"
    lignes = [tete, "|---|---|" + "---|" * len(METRIQUES)]
    for s in list(STRATES) + ["total"]:
        for c in conditions:
            m = scores.get(c, {}).get(s)
            if not m:
                continue
            nom = "**total**" if s == "total" else f"{s.split('_')[0]} {LIBELLES_STRATES[s]}"
            lignes.append(f"| {nom} | {c} | " + " | ".join(cellule(m.get(k)) for k, _ in METRIQUES) + " |")
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# Conventions de la décision 0025, lues dans la sortie de (c)
# ---------------------------------------------------------------------------

CONVENTIONS = ("au_titre_de", "recopie", "cumulatif", "retroactivite", "subdivision")


def conventions_de(au_fait: Optional[dict],
                   lectures_par_noeud: Optional[dict[str, list[str]]] = None) -> set[str]:
    """Les conventions de lecture de la décision 0025 qui ont pesé sur l'issue de la base :
    celles des relations qui fondent l'issue, et celles des rédactions du parcours dont le
    statut n'est pas « muet » (elles ont décidé, ou fait sauter la rédaction).
    `lectures_par_noeud` : node_id → conventions lues dans son NOTA (`relations(…).lecture`),
    pour les étapes du parcours, que `au_fait` ne détaille pas."""
    if not au_fait:
        return set()
    out = set()
    etapes = [e for e in au_fait.get("parcours") or [] if e.get("statut") != "muet"]
    lectures = [x for r in au_fait.get("relations") or [] for x in r.get("lecture") or []]
    for e in etapes:
        lectures += (lectures_par_noeud or {}).get(e.get("node_id"), [])
    if any("au titre de" in x and "à compter" in x for x in lectures):
        out.add("au_titre_de")
    if any("subdivision" in x for x in lectures):
        out.add("subdivision")
    raisons = [e.get("raison") or "" for e in etapes]
    if any(r.startswith("NOTA recopié") for r in raisons):
        out.add("recopie")
    if any("la plus récente du NOTA" in r or "ancienne qu'il recopie" in r for r in raisons) \
            or "la plus récente du NOTA" in (au_fait.get("explication") or "") \
            or "ancienne qu'il recopie" in (au_fait.get("explication") or ""):
        out.add("cumulatif")
    if au_fait.get("motif") == "retroactivite_incertaine":
        out.add("retroactivite")
    return out


def lectures_du_parcours(db: sqlite3.Connection, au_fait: Optional[dict]) -> dict[str, list[str]]:
    """Pour chaque étape non muette du parcours, les conventions lues dans le NOTA de la
    rédaction par la grammaire de DATA-16 (après le gel de la vérité : c'est la base évaluée)."""
    from juris.query.fait_generateur import relations

    out: dict[str, list[str]] = {}
    for e in (au_fait or {}).get("parcours") or []:
        if e.get("statut") == "muet":
            continue
        r = db.execute("SELECT nota, num FROM nodes WHERE node_id = ?", (e["node_id"],)).fetchone()
        if r and r[0]:
            out[e["node_id"]] = [x for rel in relations(r[0], num=r[1]).relations for x in rel.lecture]
    return out


# ---------------------------------------------------------------------------
# Fichiers
# ---------------------------------------------------------------------------


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def lire_questions(p: Path = QUESTIONS) -> list[QuestionFiscale]:
    return [QuestionFiscale.model_validate_json(l) for l in p.read_text("utf-8").splitlines() if l.strip()]


def lire_verite(p: Path = VERITE) -> dict[str, Verite]:
    out = {}
    for l in p.read_text("utf-8").splitlines():
        if l.strip():
            v = Verite.model_validate_json(l)
            out[v.question_id] = v
    return out


def lire_resultats(p: Path) -> dict[str, Resultat]:
    out = {}
    for l in p.read_text("utf-8").splitlines():
        if l.strip():
            r = Resultat.model_validate_json(l)
            out[r.question_id] = r
    return out


def connecter(db: Path) -> sqlite3.Connection:
    return sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------


EXCLUS_TIRAGE2 = BANC / "exclus_tirage2_data16.txt"


def cmd_exclus_data16(a) -> None:
    """Reconstitue, depuis la base, le tirage 2 de DATA-16 (graine 20261207, 40 NOTA de la
    moitié 1, hors `exclus_tirage_neuf.txt`) pour l'exclure du banc. N'en garde que les
    identifiants. Le tirage d'origine portait sur le cache d'EVAL-04, absent : la
    reconstitution peut en différer (le 296 quater, cité au §2.9 bis, n'y est pas) ; les
    numéros cités au §2.9 bis sont exclus à part (`NUMS_LUS_CGI`)."""
    from juris.corpus.mesures_elargissement import CODES_FISCAUX
    from juris.query.fait_generateur import fiches_en_base, tirage

    db = connecter(a.db)
    fiches = fiches_en_base(db, CODES_FISCAUX)
    for f in fiches:
        f["id"] = f["id"].split(":", 1)[-1]
    t2 = tirage(fiches, graine=20261207, n=40, moities=(1,),
                exclure=sorted(ids_fichier(FIXTURES_DATA16 / "exclus_tirage_neuf.txt")))
    BANC.mkdir(parents=True, exist_ok=True)
    EXCLUS_TIRAGE2.write_text("".join(x["id"] + "\n" for x in t2), "utf-8")
    print(f"{len(t2)} identifiants → {EXCLUS_TIRAGE2} ; numéros : {sorted({x['num'] for x in t2})}")


def cmd_tirage(a) -> None:
    if QUESTIONS.exists() and not a.force:
        sys.exit(f"{QUESTIONS} existe : questions figées (--force pour les réécrire)")
    db = connecter(a.db)
    reds = charger(db)
    exclure = Path(a.exclure) if a.exclure else EXCLUS_TIRAGE2
    if not exclure.exists():
        sys.exit(f"{exclure} absent : lancer d'abord `exclus-data16`")
    supp = ids_fichier(exclure)
    exclues = exclusions(reds, supplementaires=supp)

    def textes(nid: str) -> str:
        r = db.execute("SELECT substr(text, 1, 6000) FROM nodes WHERE node_id = ?", (nid,)).fetchone()
        return (r[0] or "") if r else ""

    t = Tireur(reds, exclues, textes=textes)
    qs = t.tirer()
    BANC.mkdir(parents=True, exist_ok=True)
    QUESTIONS.write_text("".join(q.model_dump_json() + "\n" for q in qs), "utf-8")
    info = {
        "questions": len(qs), "graine": GRAINE, "date_question_par_defaut": DATE_QUESTION.isoformat(),
        "base": str(a.db), "redactions_lues": len(reds),
        "exclus_tirage2": {"fichier": str(exclure), "sha256": sha256(exclure), "identifiants": len(supp)},
        "chroniques": len(t.par_chron), "chroniques_exclues": dict(Counter(exclues.values())),
        "moitie": 1, "par_strate": dict(Counter(q.strate for q in qs)),
        "quotas": QUOTAS, "quotas_s7": QUOTAS_S7,
        "par_etiquette_s7": dict(Counter(q.etiquette for q in qs if q.etiquette)),
        "par_nature": dict(Counter(q.nature for q in qs)),
        "par_code": dict(Counter(CODES[q.code][0] for q in qs)),
        "par_position": dict(Counter(q.position for q in qs)),
        "dates_de_question": dict(Counter("2026-12-01" if q.date_question == DATE_QUESTION
                                          else "passée" for q in qs)),
        "ecarts_au_tirage": dict(t.ecarts),
        "candidats": {k: len(t.candidats_nota(k)) for k in ("a_compter", "au_plus_tard",
                                                            "ne_s_applique_pas", "decret", "publication",
                                                            *QUOTAS_S7)},
        "sha256": sha256(QUESTIONS), "tire_le": datetime.now().isoformat(timespec="seconds"),
    }
    TIRAGE_INFO.write_text(json.dumps(info, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=1))


def cmd_dossiers(a) -> None:
    db = connecter(a.db)
    qs = lire_questions()
    with DOSSIERS.open("w", encoding="utf-8") as fh:
        for q in qs:
            fh.write(json.dumps(dossier(db, q), ensure_ascii=False) + "\n")
    tailles = [len(l) for l in DOSSIERS.read_text("utf-8").splitlines()]
    print(f"{len(tailles)} dossiers, {sum(tailles)} caractères (max {max(tailles)}), "
          f"sha256 {sha256(DOSSIERS)[:12]}…")


def _selection(ids: list[str], a) -> list[str]:
    if getattr(a, "ids", None):
        voulus = set(a.ids.split(","))
        ids = [i for i in ids if i in voulus]
    if getattr(a, "limit", None):
        par: dict[str, list[str]] = defaultdict(list)
        for i in ids:
            par[i.split("-")[0]].append(i)
        k = max(1, a.limit // max(len(par), 1))
        ids = [i for s in sorted(par) for i in par[s][:k]][: a.limit]
    return ids


def cmd_verite(a) -> None:
    ds = {json.loads(l)["question_id"]: json.loads(l) for l in DOSSIERS.read_text("utf-8").splitlines()}
    ids = _selection(list(ds), a)
    cmd = commande("v", SYSTEME_VERITE, model=a.model, effort=a.effort, schema=SCHEMA_VERITE,
                   outils=OUTILS_VERITE, budget_usd=a.budget_usd)
    msgs = {i: message_verite(ds[i]) for i in ids}
    taille = sum(len(m) for m in msgs.values()) + len(SYSTEME_VERITE) * len(msgs)
    print(f"{len(ids)} questions, ≈ {round(taille / 3.2)} jetons d'entrée au premier tour "
          "(lectures Légifrance en plus)")
    if not a.execute:
        return
    out = Path(a.out) if a.out else VERITE_PASSES
    travaux = [(i, cmd, msgs[i], {"modele_demande": a.model, "effort": a.effort,
                                  "dossier_sha256": hashlib.sha256(msgs[i].encode()).hexdigest()})
               for i in ids]
    if passe(travaux, out, cwd=CWD, modele=_ModeleVerite, workers=a.workers):
        sys.exit(3)


def cmd_figer_verite(a) -> None:
    qs = lire_questions()
    ds = {json.loads(l)["question_id"]: json.loads(l) for l in DOSSIERS.read_text("utf-8").splitlines()}
    passes = [json.loads(l) for l in Path(a.passes or VERITE_PASSES).read_text("utf-8").splitlines() if l.strip()]
    dernier = {p["question_id"]: p for p in passes if p.get("donnees")}
    manquent = [q.id for q in qs if q.id not in dernier]
    if manquent and not a.partiel:
        sys.exit(f"{len(manquent)} questions sans vérité : {manquent[:10]}")
    out, ecarts = [], []
    for q in qs:
        p = dernier.get(q.id)
        if not p:
            continue
        d = p["donnees"]
        ids_chron = {r["id"] for r in ds[q.id]["redactions"]}
        nid = nu(d.get("node_id"))
        if d["issue"] == "redaction" and nid not in ids_chron:
            ecarts.append(f"{q.id} : {nid} hors du dossier")
        debut = None
        if d["issue"] == "redaction":
            # La date d'entrée en vigueur est celle du dossier (source), pas celle que le lecteur
            # recopie : la notation de (a) se fait sur elle.
            debut = next((r["debut"] for r in ds[q.id]["redactions"] if r["id"] == nid), d.get("debut"))
        out.append(Verite(question_id=q.id, issue=d["issue"], node_id=nid if d["issue"] == "redaction" else None,
                          debut=date.fromisoformat(debut[:10]) if debut else None,
                          redactions_mixte=[nu(x) for x in d.get("redactions_mixte") or []],
                          fait_generateur_retenu=d["fait_generateur_retenu"], fondement=d["fondement"],
                          source_hors_base=d["source_hors_base"], sources=d["sources"],
                          confiance=d["confiance"], justification=d["justification"]))
    if ecarts:
        print("\n".join(ecarts))
        if not a.partiel:
            sys.exit("écarts : vérité non figée")
    VERITE.write_text("".join(v.model_dump_json() + "\n" for v in out), "utf-8")
    print(json.dumps({"verites": len(out), "issues": dict(Counter(v.issue for v in out)),
                      "confiance": dict(Counter(v.confiance for v in out)),
                      "source_hors_base": sum(v.source_hors_base for v in out),
                      "sha256": sha256(VERITE)}, ensure_ascii=False, indent=1))


def mcp_config(db: Path) -> dict:
    from .banc_nl import mcp_config as _m
    return _m(db, REPO)


def cmd_run(a) -> None:
    qs = lire_questions()
    ids = _selection([q.id for q in qs], a)
    par_id = {q.id: q for q in qs}
    RUNS.mkdir(parents=True, exist_ok=True)
    horo = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(a.out) if a.out else RUNS / f"{a.condition}_{a.tag or horo}.jsonl"
    if a.condition == "c":
        from juris.query.lecture import Lecture
        lec = Lecture(str(a.db))
        with out.open("w", encoding="utf-8") as fh:
            for i in ids:
                rep, ctx = repondre_base(lec, par_id[i], relance=a.relance_nature)
                fh.write(Resultat(question_id=i, condition="c", reponse=rep,
                                  contexte={**ctx, "base": str(a.db)}).model_dump_json() + "\n")
        print(f"(c) {len(ids)} réponses → {out}")
        return
    if a.condition == "a":
        cmd = commande("a", SYSTEME_A, model=a.model, effort=a.effort, schema=SCHEMA_REPONSE)
    else:
        BANC.mkdir(parents=True, exist_ok=True)
        MCP_CONFIG.write_text(json.dumps(mcp_config(Path(a.db)), indent=1), "utf-8")
        from .banc_nl import skill_texte
        skill = skill_texte()
        systeme = SYSTEME_D + "\n\n<protocole>\n" + skill + "\n</protocole>"
        cmd = commande("d", systeme, model=a.model, effort=a.effort, schema=SCHEMA_REPONSE,
                       mcp=MCP_CONFIG, budget_usd=a.budget_usd)
    print(f"({a.condition}) {len(ids)} questions → {out}")
    if not a.execute:
        return
    ctx = {"modele_demande": a.model, "effort": a.effort}
    if a.condition == "d":
        ctx["base"] = str(a.db)
        ctx["skill_sha256"] = hashlib.sha256(skill.encode()).hexdigest()
    travaux = [(i, cmd, par_id[i].texte, ctx) for i in ids]
    brut = out.with_suffix(".brut.jsonl")
    interrompue = passe(travaux, brut, cwd=CWD, modele=ReponseFiscale, workers=a.workers)
    # Résultats au format commun.
    lignes = [json.loads(l) for l in brut.read_text("utf-8").splitlines() if l.strip()]
    with out.open("w", encoding="utf-8") as fh:
        for p in lignes:
            rep = ReponseFiscale.model_validate(p["donnees"]) if p.get("donnees") else None
            fh.write(Resultat(question_id=p["question_id"], condition=a.condition, reponse=rep,
                              erreur=p.get("erreur"), brut=p.get("brut") or "", usage=p.get("usage") or {},
                              contexte=p.get("contexte") or {}).model_dump_json() + "\n")
    if interrompue:
        sys.exit(3)


def _debuts(db: Path, ids: Iterable[str]) -> dict[str, date]:
    con = connecter(db)
    out = {}
    for i in set(ids):
        r = con.execute("SELECT valid_start FROM nodes WHERE node_id = ?", ("legi_arti:" + i,)).fetchone()
        if r and r[0]:
            out[i] = date.fromisoformat(r[0][:10])
    return out


def cmd_score(a) -> None:
    qs = lire_questions()
    vs = lire_verite()
    if a.confiance:
        vs = {k: v for k, v in vs.items() if v.confiance == a.confiance}
    runs = {c: lire_resultats(Path(p)) for c, p in (("a", a.run_a), ("c", a.run_c), ("d", a.run_d)) if p}
    debuts = _debuts(a.db, [i for v in vs.values() for i in v.redactions_mixte])
    scores = {c: scorer(qs, vs, r, c, debuts=debuts) for c, r in runs.items()}
    print(table(scores, list(runs)))
    if "a" in runs:
        large = scorer(qs, vs, runs["a"], "a", tolerance_jours=a.tolerance, debuts=debuts)
        print(f"\n(a), date d'entrée en vigueur à {a.tolerance} jours près : juste "
              f"{cellule(large['total']['juste'])}, affirmation fausse {cellule(large['total']['affirmation_fausse'])}")
    if a.json:
        Path(a.json).write_text(json.dumps(scores, ensure_ascii=False, indent=1), "utf-8")


def cmd_detail(a) -> None:
    """Question par question : vérité, réponses des conditions, jugement."""
    qs = lire_questions()
    vs = lire_verite()
    runs = {c: lire_resultats(Path(p)) for c, p in (("a", a.run_a), ("c", a.run_c), ("d", a.run_d)) if p}
    debuts = _debuts(a.db, [i for v in vs.values() for i in v.redactions_mixte])
    for q in qs:
        v = vs.get(q.id)
        if v is None:
            continue
        ligne = {"id": q.id, "fait": q.fait, "num": q.num, "verite": f"{v.issue} {v.node_id or ''} {v.debut or ''}".strip()}
        for c, r in runs.items():
            x = r.get(q.id)
            dm = {i: debuts[i] for i in v.redactions_mixte if i in debuts}
            j = juger(v, x.reponse if x else None, c, debuts_mixte=dm)
            rep = x.reponse if x else None
            ligne[c] = f"{j} ({rep.issue if rep else '-'} {nu(rep.node_id) or rep.debut or '' if rep else ''})"
            if c == "c" and x:
                au = x.contexte.get("au_fait") or {}
                ligne["c_motif"] = f"{au.get('issue')}:{au.get('motif')}"
        if a.non_justes and all(ligne.get(c, "").startswith(("juste", "abstention_correcte")) for c in runs):
            continue
        print(json.dumps(ligne, ensure_ascii=False))


def cmd_conventions(a) -> None:
    qs = lire_questions()
    vs = lire_verite()
    rc = lire_resultats(Path(a.run_c))
    db = connecter(a.db)
    convs = {i: conventions_de(r.contexte.get("au_fait"), lectures_du_parcours(db, r.contexte.get("au_fait")))
             for i, r in rc.items()}
    tab: dict[str, Counter] = defaultdict(Counter)
    for q in qs:
        v, r = vs.get(q.id), rc.get(q.id)
        if v is None or r is None:
            continue
        conv = convs[q.id]
        j = juger(v, r.reponse, "c")
        for c in conv or {"aucune"}:
            tab[c][j] += 1
            tab[c]["n"] += 1
        if q.etiquette:
            tab["tiree:" + q.etiquette][j] += 1
            tab["tiree:" + q.etiquette]["n"] += 1
    print(json.dumps({k: dict(v) for k, v in sorted(tab.items())}, ensure_ascii=False, indent=1))
    for q in qs:
        r = rc.get(q.id)
        if r is None:
            continue
        conv = convs[q.id]
        if conv:
            print(q.id, sorted(conv), juger(vs[q.id], r.reponse, "c") if q.id in vs else "?")


def ventiler(qs: list[QuestionFiscale], verites: dict[str, Verite], rc: dict[str, Resultat]
             ) -> dict[str, Counter]:
    """(c) : jugements par issue et motif de la base (`issue:motif`), et, pour les
    abstentions à tort, combien de vérités ont demandé un texte hors de la base."""
    out: dict[str, Counter] = defaultdict(Counter)
    for q in qs:
        v, r = verites.get(q.id), rc.get(q.id)
        if v is None or r is None:
            continue
        au = r.contexte.get("au_fait") or {}
        cle = f"{au.get('issue')}:{au.get('motif') or '-'}"
        j = juger(v, r.reponse, "c")
        out[cle][j] += 1
        if j == "abstention_a_tort":
            out[cle]["dont_verite_hors_base"] += v.source_hors_base
    return out


def cmd_motifs(a) -> None:
    out = ventiler(lire_questions(), lire_verite(), lire_resultats(Path(a.run_c)))
    print(json.dumps({k: dict(v) for k, v in sorted(out.items())}, ensure_ascii=False, indent=1))


def cmd_conso(a) -> None:
    """Consommation d'une passe brute (vérité ou condition) : jetons, coût indicatif, durée."""
    for p in a.passes:
        ls = [json.loads(l) for l in Path(p).read_text("utf-8").splitlines() if l.strip()]
        u = [x.get("usage") or {} for x in ls]
        ent = sum(x.get("input_tokens", 0) + x.get("cache_creation_input_tokens", 0)
                  + x.get("cache_read_input_tokens", 0) for x in u)
        cache = sum(x.get("cache_read_input_tokens", 0) for x in u)
        sortie = sum(x.get("output_tokens", 0) for x in u)
        modeles: Counter = Counter()
        for x in u:
            for m, d in (x.get("modeles") or {}).items():
                modeles[m] += d.get("in", 0) + d.get("cache_creation", 0) + d.get("cache_read", 0) + d.get("out", 0)
        cout = sum(x.get("cout_indicatif_usd") or 0 for x in u)
        durees = sorted(x.get("duree_ms") or 0 for x in u)
        erreurs = Counter(x.get("erreur") for x in ls if x.get("erreur"))
        print(json.dumps({"passe": p, "invocations": len(ls), "entree": ent, "dont_cache": cache,
                          "sortie": sortie, "cout_indicatif_usd": round(cout, 2),
                          "duree_mediane_s": round(durees[len(durees) // 2] / 1000, 1) if durees else None,
                          "modeles": dict(modeles), "erreurs": dict(erreurs)}, ensure_ascii=False))


def cmd_empreintes(a) -> None:
    fichiers = [EXCLUS_TIRAGE2, QUESTIONS, TIRAGE_INFO, DOSSIERS, BANC / "verite_pilote.jsonl",
                VERITE_PASSES, VERITE] + sorted(RUNS.glob("*.jsonl"))
    out = {str(p.relative_to(BANC)): sha256(p) for p in fichiers if p.exists()}
    EMPREINTES.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="scripts/banc.py banc_fiscal", description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=str(DB_INTEGRATION), help="base lue, en lecture seule")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("exclus-data16")
    t = sub.add_parser("tirage")
    t.add_argument("--force", action="store_true")
    t.add_argument("--exclure", help="fichier d'identifiants LEGIARTI de plus à exclure (tirage 2 de DATA-16)")
    sub.add_parser("dossiers")
    for nom in ("verite", "run"):
        p = sub.add_parser(nom)
        p.add_argument("--execute", action="store_true")
        p.add_argument("--limit", type=int)
        p.add_argument("--ids")
        p.add_argument("--workers", type=int, default=2)
        p.add_argument("--out")
        p.add_argument("--budget-usd", type=float)
        p.add_argument("--effort")
        p.add_argument("--model")
    sub.choices["verite"].set_defaults(model=MODELE_VERITE, effort=EFFORT_VERITE)
    r = sub.choices["run"]
    r.add_argument("-c", "--condition", choices=("a", "c", "d"), required=True)
    r.add_argument("--tag")
    r.add_argument("--relance-nature", action="store_true",
                   help="(c′) : sur « nature différente », reposer le fait dans la nature suggérée")
    f = sub.add_parser("figer-verite")
    f.add_argument("--passes")
    f.add_argument("--partiel", action="store_true")
    for nom in ("score", "detail"):
        s = sub.add_parser(nom)
        s.add_argument("--run-a")
        s.add_argument("--run-c")
        s.add_argument("--run-d")
        s.add_argument("--tolerance", type=int, default=31)
        s.add_argument("--json")
        s.add_argument("--non-justes", action="store_true")
        s.add_argument("--confiance", choices=("certaine", "probable", "douteuse"),
                       help="ne noter que les vérités de cette confiance (sensibilité)")
    c = sub.add_parser("conventions")
    c.add_argument("--run-c", required=True)
    m = sub.add_parser("motifs")
    m.add_argument("--run-c", required=True)
    k = sub.add_parser("conso")
    k.add_argument("passes", nargs="+")
    sub.add_parser("empreintes")
    a = ap.parse_args(argv)
    a.db = Path(a.db)
    if a.cmd == "run":
        a.model = a.model or MODELE
        a.effort = a.effort or EFFORT
    {"exclus-data16": cmd_exclus_data16, "tirage": cmd_tirage, "dossiers": cmd_dossiers, "verite": cmd_verite,
     "figer-verite": cmd_figer_verite, "run": cmd_run, "score": cmd_score, "detail": cmd_detail,
     "conventions": cmd_conventions, "motifs": cmd_motifs, "conso": cmd_conso,
     "empreintes": cmd_empreintes}[a.cmd](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
