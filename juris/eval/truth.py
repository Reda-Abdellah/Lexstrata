"""Vérité du banc point-in-time : des règles écrites, appliquées aux XML relus.

Chaque réponse attendue est dérivée de `corpus_xml.sqlite` (lecture directe
du miroir) par les règles ci-dessous, et jamais de la base ni de `pit`. Les
règles sont volontairement conservatrices : quand la source ne permet pas de
conclure, la vérité dit « non déterminable » et nomme la raison. Un banc qui
exigerait une réponse là où la source se tait récompenserait l'aplomb.

Règles, dans l'ordre où elles s'appliquent
------------------------------------------

**R1. Désignation.** Une question désigne un article par (IDCC, texte,
intitulés de section, numéro) **tels qu'ils étaient à la date** : les
articles sont renumérotés (« 1 » devient « 1er », l'article 20 devient 19)
et les sections renommées. La chronique de l'article est la composante
connexe des liens `VERSIONS/LIEN_ART`. Une désignation qui recouvre, à la
date, une autre chronique est mal posée : la question n'est pas tirée.

**R2. Vigueur à la date D.** Chaque rédaction est lue dans son propre fichier
(`DATE_DEBUT`, `DATE_FIN`, `ETAT`) ; à défaut, dans la liste `VERSIONS` d'un
autre membre. Une rédaction couvre D si début ≤ D < fin. Une fin absente
vaut « encore en vigueur » si l'état est `VIGUEUR*`. Sinon (sortie de
vigueur sans date), la rédaction est close par l'entrée en vigueur de la
suivante dans la chronique si celle-ci précède D, et indéterminée s'il n'y
en a pas. Exactement une rédaction couvre D : c'est
la rédaction applicable. Sinon : chevauchement, trou entre deux rédactions,
début absent, intervalle inversé → non déterminable.

**R3. Employeur adhérent** à une organisation signataire : la rédaction en
vigueur s'applique, étendue ou non.

**R4. Employeur non adhérent** : la rédaction ne lui est opposable qu'à
partir de la publication au JORF de l'arrêté qui étend le texte qui l'a
introduite.

* `VIGUEUR_NON_ETEN` → non opposable.
* `VIGUEUR_ETEN` → date d'extension du **texte introducteur** : le texte du
  lien `CREE` ou `MODIFIE` (sens `cible`) signé au plus tard au début de la
  rédaction, le plus récent s'il y en a plusieurs ; à défaut, et seulement
  pour la première rédaction de la chronique, le texte qui contient
  l'article. Un avenant qui modifie une convention étendue doit être étendu
  pour son compte : la date d'extension de la convention de base ne vaut pas
  pour la rédaction qu'il introduit.
  Date lue dans `LIBELLE_EXTENSION`, à défaut dans le titre complet
  (`TITREFULL`), à défaut dans le libellé du lien qui désigne ce texte
  depuis l'article (`CREATION` pour la première rédaction), par une
  grammaire propre à ce module (« JORF », « JO du », « JONC »). Publication
  ≤ D → opposable ; > D → non opposable (étendu après). Non déterminable :
  date absente, texte introducteur hors corpus, exclusion ou réserve
  signalée dans le libellé ou dans l'article lui-même (« NOTA. (1) Terme
  exclu de l'extension ») — la réponse serait partielle, pas binaire.
* `VIGUEUR` (pas de régime d'extension) → non déterminable.
* Rédaction historique (`REMPLACE`, `ABROGE`, `MODIFIE`…) → **non
  déterminable** : l'état de l'article ne dit plus s'il était étendu, et un
  arrêté peut exclure des articles du texte qu'il étend. C'est la question
  de DATA-01 ; pour la suivre, ces questions portent une réponse
  **alternative** obtenue en appliquant la règle du texte introducteur comme
  si l'article était étendu, à lire séparément.

Limite assumée : pour un non adhérent, quand la rédaction en vigueur n'est
pas encore étendue, la rédaction antérieure étendue a pu continuer de lui
être opposable. Le banc v1 ne pose pas cette question : il demande si la
rédaction *en vigueur* était opposable.
"""
from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from functools import cached_property
from typing import Iterable, Optional

IN_FORCE = {"VIGUEUR", "VIGUEUR_ETEN", "VIGUEUR_NON_ETEN"}
HISTORICAL = {"REMPLACE", "ABROGE", "ABROGE_DIFF", "MODIFIE", "PERIME", "DENONCE",
              "SUBSTITUTION", "TRANSFERE"}

# ---------------------------------------------------------------------------
# Grammaire des libellés d'extension (indépendante de l'étage 2)
# ---------------------------------------------------------------------------

_MOIS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
}


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


_D = r"(\d{1,2})(?:er)?\s+([a-z]+)\.?\s+(\d{4})"
# « étendu(e)(s) par arrêté(s) du <date> [… JORF|JO <date>] », sur le texte replié
_EXT_RE = re.compile(
    rf"etendu(?:e|s|es)?\s+(?:avec\s+[^,;.]*?\s+)?par\s+arretes?\s+(?:ministeriels?\s+)?du\s+{_D}"
    rf"(?:[^;]{{0,80}}?\b(?:jorf|jonc|jo|j\.o\.)\s+(?:du\s+)?{_D})?"
)
_RESERVE_RE = re.compile(r"exclu|reserve|exception")
#: Exclusion ou réserve d'extension signalée dans le texte de l'article
#: (« NOTA. (1) Terme exclu de l'extension », « étendu sous réserve… »).
_ART_RESERVE_RE = re.compile(
    r"exclu(?:e|s|es)?\s+(?:de\s+l\s?|du\s+champ\s+(?:d\s?application\s+)?de\s+l\s?)extension"
    r"|etendu(?:e|s|es)?\s+sous\s+reserve")


def article_reserve(text: Optional[str]) -> bool:
    if not text:
        return False
    return bool(_ART_RESERVE_RE.search(" ".join(re.sub(r"[^\w\s]", " ", _fold(text)).split())))


def _mk(j: str, m: str, a: str) -> Optional[str]:
    mois = _MOIS.get(m) or next((v for k, v in _MOIS.items() if k.startswith(m) and len(m) >= 3), None)
    if not mois:
        return None
    try:
        from datetime import date
        return date(int(a), mois, int(j)).isoformat()
    except ValueError:
        return None


@dataclass(frozen=True)
class Extension:
    """Première extension datée trouvée dans un libellé ou un titre."""

    arrete: str
    jorf: Optional[str]
    source: str            # "libelle" | "titre"
    reserves: bool         # le libellé mentionne exclusions, réserves ou exceptions
    brut: str


def parse_extension(libelle: Optional[str], titre: Optional[str],
                    lien: Optional[str] = None) -> Optional[Extension]:
    """Date d'extension d'un texte : libellé d'abord, titre complet ensuite,
    libellé du lien qui désigne le texte depuis l'article en dernier.

    Retient l'arrêté le plus ancien : c'est lui qui rend le texte opposable
    à la branche ; les suivants le complètent ou l'élargissent.
    """
    for src, raw in (("libelle", libelle), ("titre", titre), ("lien", lien)):
        if not raw:
            continue
        folded = " ".join(_fold(raw).split())
        found = []
        for m in _EXT_RE.finditer(folded):
            g = m.groups()
            arrete = _mk(g[0], g[1], g[2])
            jorf = _mk(g[3], g[4], g[5]) if g[3] else None
            if arrete:
                found.append((arrete, jorf, m.group(0)))
        if found:
            arrete, jorf, brut = min(found, key=lambda f: (f[0], f[1] or ""))
            return Extension(arrete=arrete, jorf=jorf, source=src,
                             reserves=bool(_RESERVE_RE.search(folded)), brut=brut)
    return None


# ---------------------------------------------------------------------------
# Rédactions et chroniques
# ---------------------------------------------------------------------------


@dataclass
class Version:
    id: str
    debut: Optional[str]
    fin: Optional[str]
    etat: Optional[str]
    present: bool                 # fichier de l'article présent dans le corpus

    def covers(self, at: str) -> Optional[bool]:
        """Vrai, faux, ou `None` si la source ne permet pas de conclure."""
        if self.debut and self.fin and self.fin < self.debut:      # intervalle inversé
            # Le doute ne porte que sur l'entre-deux : avant les deux bornes la
            # rédaction n'existait pas ; après les deux, si son état la dit
            # sortie de vigueur, elle l'était.
            if at < self.fin:
                return False
            if at >= self.debut and self.etat not in IN_FORCE:
                return False
            return None
        if self.debut is None:
            return False if (self.fin and self.fin <= at) else None
        if self.debut > at:
            return False
        if self.fin:
            return at < self.fin
        return True if self.etat in IN_FORCE else None


@dataclass
class Article:
    """Ligne de `articles`, décodée."""

    row: sqlite3.Row

    def __getitem__(self, k):
        return self.row[k]

    @cached_property
    def sections(self) -> list[list[dict]]:
        return json.loads(self.row["sections"] or "[]")

    @cached_property
    def versions(self) -> list[dict]:
        return json.loads(self.row["versions"] or "[]")

    @cached_property
    def liens(self) -> list[dict]:
        return json.loads(self.row["liens"] or "[]")

    def sections_at(self, at: str) -> list[str]:
        """Intitulé de chaque niveau de section à la date `at`.

        Une section peut être renommée : on prend l'intitulé en vigueur à la
        date, à défaut le plus récent déjà apparu, à défaut le premier.
        """
        out = []
        for level in self.sections:
            if not level:
                continue
            cover = [x for x in level if (x.get("debut") or "") <= at
                     and (x.get("fin") is None or at < x["fin"])]
            started = [x for x in level if (x.get("debut") or "") <= at]
            out.append(max(cover or started or level, key=lambda x: x.get("debut") or "")["titre"])
        return out

    def section_ids(self) -> list[list[str]]:
        return [[x["id"] for x in level if x.get("id")] for level in self.sections]


@dataclass
class Resolution:
    """Ce que la vérité conclut pour (chronique, date, employeur)."""

    issue: str                    # "applicable" | "non_opposable" | "non_determinable"
    node_id: Optional[str]
    debut: Optional[str]
    raison: str
    regle: str
    preuves: list[str] = field(default_factory=list)   # identifiants des fichiers lus
    alt: Optional["Resolution"] = None


class Truth:
    """Applique R1 à R4 sur le corpus relu."""

    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
        self.db.row_factory = sqlite3.Row
        self._chron: Optional[dict[str, str]] = None

    # -- accès ------------------------------------------------------------

    def article(self, ident: str) -> Optional[Article]:
        r = self.db.execute("SELECT * FROM articles WHERE id = ?", (ident,)).fetchone()
        return Article(r) if r else None

    def texte(self, cid: str) -> Optional[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM textes WHERE id = ? OR cid = ? ORDER BY (id = ?) DESC LIMIT 1",
            (cid, cid, cid),
        ).fetchone()

    # -- R1 : chroniques ----------------------------------------------------

    def chronicles(self) -> dict[str, str]:
        """identifiant d'article → identifiant de chronique (plus petit membre)."""
        if self._chron is not None:
            return self._chron
        parent: dict[str, str] = {}

        def find(x: str) -> str:
            parent.setdefault(x, x)
            root = x
            while parent[root] != root:
                root = parent[root]
            while parent[x] != root:
                parent[x], x = root, parent[x]
            return root

        for r in self.db.execute("SELECT id, versions FROM articles"):
            a = find(r["id"])
            for v in json.loads(r["versions"] or "[]"):
                if v.get("id"):
                    b = find(v["id"])
                    if a != b:
                        lo, hi = sorted((a, b))
                        parent[hi] = lo
                        a = lo
        self._chron = {x: find(x) for x in list(parent)}
        return self._chron

    def members(self, chron_id: str) -> list[str]:
        return sorted(k for k, v in self.chronicles().items() if v == chron_id)

    def versions_of(self, ids: Iterable[str]) -> list[Version]:
        """Rédactions d'une chronique, lues dans leur propre fichier si présent."""
        ids = list(ids)
        own = {r["id"]: r for r in self.db.execute(
            f"SELECT id, debut, fin, etat, versions FROM articles WHERE id IN ({','.join('?' * len(ids))})",
            ids,
        )}
        listed: dict[str, dict] = {}
        for r in own.values():
            for v in json.loads(r["versions"] or "[]"):
                listed.setdefault(v["id"], v)
        out = []
        for i in ids:
            if i in own:
                r = own[i]
                out.append(Version(i, r["debut"], r["fin"], r["etat"], True))
            elif i in listed:
                v = listed[i]
                fin = v.get("fin")
                out.append(Version(i, v.get("debut"), fin, v.get("etat"), False))
        return sorted(out, key=lambda v: (v.debut or "", v.id))

    # -- R2 : vigueur ---------------------------------------------------------

    @staticmethod
    def covers_in(v: Version, versions: list[Version], at: str) -> Optional[bool]:
        """`Version.covers`, borné par la chronique.

        Une rédaction sortie de vigueur sans date de fin (`REMPLACE`, `ABROGE`…)
        est close dès qu'une rédaction postérieure de la même chronique est
        entrée en vigueur, au plus tard à la date : « remplacé » plus un
        successeur en vigueur, c'est la source qui dit quand elle a pris fin.
        Sans successeur entré en vigueur, elle reste indécidable.
        """
        c = v.covers(at)
        if c is None and v.fin is None and v.debut and v.etat not in IN_FORCE:
            if any(w.debut and v.debut < w.debut <= at for w in versions):
                return False
        return c

    @staticmethod
    def in_force(versions: list[Version], at: str) -> tuple[Optional[Version], str]:
        cov = {v.id: Truth.covers_in(v, versions, at) for v in versions}
        yes = [v for v in versions if cov[v.id] is True]
        unknown = [v for v in versions if cov[v.id] is None]
        if len(yes) > 1:
            return None, "chevauchement_de_redactions"
        if unknown:
            v = unknown[0]
            if v.debut and v.fin and v.fin < v.debut:
                return None, "intervalle_inverse"
            if v.debut is None:
                return None, "debut_absent"
            return None, "sortie_de_vigueur_sans_date_de_fin"
        if len(yes) == 1:
            return yes[0], "en_vigueur"
        before = any(v.debut and v.debut <= at for v in versions)
        after = any(v.debut and v.debut > at for v in versions)
        if before and after:
            return None, "trou_dans_la_chronique"
        return None, "hors_vigueur"

    # -- R1 : désignation à la date ------------------------------------------

    @staticmethod
    def designating(versions: list[Version], at: str) -> Optional[Version]:
        """Rédaction qui désigne l'article à la date : celle en vigueur, à défaut
        la dernière entrée en vigueur avant la date, à défaut la première.

        Les articles sont renumérotés et leurs sections renommées : « l'article
        19 au 18 septembre 2006 » désigne l'article qui portait ce numéro à
        cette date, pas celui qui le porte aujourd'hui.
        """
        present = [v for v in versions if v.present]
        if not present:
            return None
        v, _ = Truth.in_force(versions, at)
        if v is not None and v.present:
            return v
        started = [x for x in present if x.debut and x.debut <= at]
        return max(started, key=lambda x: (x.debut, x.id)) if started else present[0]

    def ambiguous_at(self, art: Article, at: str) -> bool:
        """Une autre chronique porte-t-elle la même désignation à la date ?

        Même convention, même texte, même numéro, mêmes intitulés de section à
        la date, et une rédaction en vigueur (ou de vigueur indécidable) à la
        date. Si oui, la question serait mal posée (R1).
        """
        chron = self.chronicles()
        mine = chron.get(art["id"], art["id"])
        titles = art.sections_at(at)
        for r in self.db.execute(
            "SELECT * FROM articles WHERE idcc = ? AND num = ? AND texte_cid = ?",
            (art["idcc"], art["num"], art["texte_cid"]),
        ):
            if chron.get(r["id"], r["id"]) == mine:
                continue
            if Version(r["id"], r["debut"], r["fin"], r["etat"], True).covers(at) is False:
                continue
            if Article(r).sections_at(at) == titles:
                return True
        return False

    # -- R4 : texte introducteur et extension ----------------------------------

    @staticmethod
    def introducer_label(art: Article, how: str, cid: Optional[str]) -> Optional[str]:
        """Libellé du lien qui désigne le texte introducteur depuis l'article.

        Pour la première rédaction, le lien `CREATION` (sans identifiant)
        nomme souvent le texte avec son extension : « Accord national
        1982-02-12 étendu par arrêté du 5 avril 1982 JONC 29 avril 1982 ».
        """
        if how == "texte_contenant":
            labels = [l.get("label") for l in art.liens if l.get("type") == "CREATION"]
        else:
            labels = [l.get("label") for l in art.liens if l.get("cidtexte") == cid
                      and l.get("type") in ("CREE", "MODIFIE")]
        return " ; ".join(x for x in labels if x) or None

    def introducer(self, art: Article, first_version: bool) -> tuple[Optional[str], str]:
        """Texte qui a introduit la rédaction, et comment on l'a trouvé."""
        debut = art["debut"]
        cands = [
            l for l in art.liens
            if l.get("type") in ("CREE", "MODIFIE") and l.get("sens") == "cible"
            and (l.get("cidtexte") or "").startswith("KALITEXT")
        ]
        before = [l for l in cands if l.get("date") and debut and l["date"] <= debut]
        if before:
            best = max(before, key=lambda l: l["date"])
            return best["cidtexte"], "lien_" + best["type"].lower()
        if cands:
            return None, "lien_posterieur_au_debut"
        if first_version:
            return art["texte_cid"], "texte_contenant"
        return None, "introducteur_inconnu"

    def introducer_extension(self, art: Article, first_version: bool
                             ) -> tuple[Optional[str], str, Optional[sqlite3.Row], Optional[Extension]]:
        """(texte introducteur, comment trouvé, sa ligne, son extension datée)."""
        cid, how = self.introducer(art, first_version)
        if cid is None:
            return None, how, None, None
        t = self.texte(cid)
        if t is None:
            return cid, how, None, None
        ext = parse_extension(t["libelle_extension"], t["titrefull"],
                              self.introducer_label(art, how, cid))
        return cid, how, t, ext

    def opposability(self, art: Article, at: str, first_version: bool,
                     *, assume_extended: bool = False) -> tuple[str, str, list[str]]:
        """(issue, raison, preuves) pour un employeur non adhérent."""
        etat = art["etat"]
        if etat == "VIGUEUR_NON_ETEN" and not assume_extended:
            return "non_opposable", "non_etendu", []
        if etat == "VIGUEUR" and not assume_extended:
            return "non_determinable", "pas_de_regime_d_extension", []
        if etat in HISTORICAL and not assume_extended:
            return "non_determinable", "redaction_historique", []
        if etat not in IN_FORCE and etat not in HISTORICAL:
            return "non_determinable", f"etat_{etat}", []
        cid, how, t, ext = self.introducer_extension(art, first_version)
        if cid is None:
            return "non_determinable", how, []
        if t is None:
            return "non_determinable", "texte_introducteur_hors_corpus", [cid]
        proof = [t["id"]]
        if ext is None:
            return "non_determinable", f"extension_non_datee ({how})", proof
        if ext.reserves:
            return "non_determinable", f"extension_avec_reserves ({how})", proof
        if article_reserve(art["text"]):
            return "non_determinable", f"extension_avec_reserves (article, {how})", proof
        if ext.jorf:
            if ext.jorf <= at:
                return "applicable", f"etendu_jorf_{ext.jorf} ({how}, {ext.source})", proof
            return "non_opposable", f"etendu_apres_jorf_{ext.jorf} ({how}, {ext.source})", proof
        if at < ext.arrete:
            return "non_opposable", f"etendu_apres_arrete_{ext.arrete} ({how}, {ext.source})", proof
        return "non_determinable", f"jorf_absent_arrete_{ext.arrete} ({how})", proof

    # -- assemblage ----------------------------------------------------------

    def resolve(self, chron_ids: list[str], at: str, adherent: bool) -> Resolution:
        versions = self.versions_of(chron_ids)
        v, why = self.in_force(versions, at)
        if v is None:
            return Resolution("non_determinable", None, None, why, "R2")
        if not v.present:
            return Resolution("non_determinable", v.id, v.debut, "redaction_hors_corpus", "R2")
        art = self.article(v.id)
        first = versions[0].id == v.id
        proofs = [v.id]
        if adherent:
            return Resolution("applicable", v.id, v.debut, "adherent", "R3", proofs)
        issue, raison, p = self.opposability(art, at, first)
        res = Resolution(issue, v.id, v.debut, raison, "R4", proofs + p)
        if raison == "redaction_historique":
            i2, r2, p2 = self.opposability(art, at, first, assume_extended=True)
            res.alt = Resolution(i2, v.id, v.debut, r2, "R4-texte", proofs + p2)
        return res
