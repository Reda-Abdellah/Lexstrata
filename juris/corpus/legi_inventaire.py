"""Inventaire mesuré du fonds LEGI entier, lu en flux, sans base (étude `docs/07`).

Question : que coûterait, et que contient, LEGI au-delà du Code du travail ?
Ce module ne l'argumente pas, il le compte, sur les archives du miroir
(instantané global et deltas), sans rien extraire sur disque ni écrire en
base. Forme du fonds (§4 bis de `docs/03`) :

    legi/global/<catégorie>/<sous-catégorie>/{LEGI,JORF}/TEXT/xx/xx/xx/xx/xx/<TEXTE>/
    ├── texte/version/LEGITEXT….xml       titre, nature, état, dates du texte
    ├── texte/struct/LEGITEXT….xml        subdivisions de premier niveau
    ├── section_ta/…/LEGISCTA….xml        une subdivision
    └── article/…/LEGIARTI….xml           une rédaction d'article

`<catégorie>` vaut `code_et_TNC_en_vigueur` ou `code_et_TNC_non_vigueur` ;
`<sous-catégorie>` dit si le texte est un code (`code_en_vigueur`,
`code_non_vigueur`) ou un texte non codifié (`TNC_…` : lois, décrets,
arrêtés…). Le texte se lit donc sur le chemin, comme dans `LegiParser`.

**Rejeu.** Un delta remplace un fichier de même chemin, et ses listes de
suppression (`liste_suppression_legi.dat`, `…_dossier.dat`) retirent des
fichiers ou des répertoires de texte. Pour ne garder en mémoire que ce que
les deltas touchent, on lit **d'abord les deltas**, dans l'ordre, en gardant
la fiche du dernier état de chaque chemin touché (ou sa suppression) ; puis
l'instantané, en sautant ce que les deltas ont remplacé ou supprimé ; puis on
agrège les fiches des deltas. Chaque fichier compte une fois, dans son
dernier état publié.

**Ce qui est compté** (par texte, et agrégé par code) : rédactions
d'articles, subdivisions, états, dates, chroniques (rédactions reliées par
`VERSIONS/LIEN_ART`), octets de texte, arêtes que l'étage 1 émettrait (mêmes
règles que `LegiParser`), liens vers d'autres codes, et des **marqueurs
lexicaux** d'applicabilité (outre-mer, Alsace-Moselle, compteur « Lifou »,
renvoi à un décret, entrée en vigueur ou disposition transitoire dans le
`NOTA`). Un marqueur est une borne lexicale, pas une qualification
juridique : il dit où chercher, pas ce qui s'applique.

**Taille de base estimée** : modèle linéaire (`ModeleTaille`) calibré sur
une base réelle par `calibrer()`, qui lit `dbstat` en lecture seule. Le
calibrage par défaut est celui de la base d'intégration du 2026-12-06 (KALI
complet et Code du travail) ; appliqué au Code du travail, il rend la taille
que ce code occupe dans cette base.

Usage ::

    python -m juris.corpus.legi_inventaire mesurer [--limite N] [--sortie inv.json]
    python -m juris.corpus.legi_inventaire rapport inv.json
    python -m juris.corpus.legi_inventaire calibrer [--db chemin.sqlite]

Résultats et lecture : `docs/07_generalisation.md`.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sqlite3
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterable, NamedTuple, Optional
from xml.etree import ElementTree as ET

from ..config import racine_donnees
from ..cookbook.stages.stage1_kali import flatten_text
from ..cookbook.stages.stage1_legi import LIEN_KIND
from ..schemas.common import EdgeKind, Fond
from .dila import Archive, Mirror

#: Date à laquelle « en vigueur » est compté : celle de l'étude.
DATE_REF = date(2026, 12, 6)

_SENTINELLE = "2999-01-01"
_ETATS_EN_VIGUEUR = {"VIGUEUR", "VIGUEUR_ETEN", "VIGUEUR_NON_ETEN"}

# ---------------------------------------------------------------------------
# Chemins
# ---------------------------------------------------------------------------

_CHEMIN_RE = re.compile(
    r"legi/global/(?P<cat>[^/]+)/(?P<sous>[^/]+)/(?P<orig>[A-Z]+)/TEXT/(?:\d\d/){5}"
    r"(?P<texte>[A-Z]{4}TEXT\d+)/(?P<reste>.+)$"
)


class Chemin(NamedTuple):
    """Ce que le chemin d'un fichier dit de lui, sans l'ouvrir."""

    cle: str                 # chemin depuis `legi/global/`, sans `.xml` : clé de rejeu
    categorie: str           # `code_et_TNC_en_vigueur`, …, ou le premier segment (`eli`…)
    sous_categorie: str      # `code_en_vigueur`, `TNC_non_vigueur`… ; '' hors texte
    texte: Optional[str]     # répertoire du texte (`LEGITEXT…`, `JORFTEXT…`)
    nature: str              # `article`, `section`, `version`, `struct`, `autre`, `hors_texte`

    @property
    def est_code(self) -> bool:
        return self.sous_categorie.startswith("code_")


def cle_rejeu(path: str) -> Optional[str]:
    """`20261201-…/legi/global/x/y.xml` → `legi/global/x/y` ; None hors du fonds."""
    i = path.find("legi/global/")
    if i < 0:
        return None
    cle = path[i:].strip()
    return cle[:-4] if cle.endswith(".xml") else cle


def classer(path: str) -> Optional[Chemin]:
    """Classe un fichier d'archive par son chemin. None hors de `legi/global/`."""
    cle = cle_rejeu(path)
    if cle is None:
        return None
    m = _CHEMIN_RE.search(cle)
    if not m:
        seg = cle.split("/")
        return Chemin(cle, seg[2] if len(seg) > 2 else "", "", None, "hors_texte")
    reste = m["reste"]
    if reste.startswith("texte/version/"):
        nature = "version"
    elif reste.startswith("texte/struct/"):
        nature = "struct"
    elif reste.startswith("section_ta/"):
        nature = "section"
    elif reste.startswith("article/"):
        nature = "article"
    else:
        nature = "autre"
    return Chemin(cle, m["cat"], m["sous"], m["texte"], nature)


def repertoire_texte(cle: str) -> Optional[str]:
    """Répertoire du texte d'une clé (`…/JORFTEXT000043247053`), pour les suppressions de dossier."""
    m = _CHEMIN_RE.search(cle + "/x")
    if not m:
        return None
    return cle[: m.start("reste") - 1]


# ---------------------------------------------------------------------------
# Marqueurs lexicaux d'applicabilité
# ---------------------------------------------------------------------------

_OM = (r"outre-mer|Guadeloupe|Martinique|Guyane|La Réunion|Mayotte|Nouvelle-Calédonie|"
       r"Polynésie française|Wallis|Saint-Pierre-et-Miquelon|Saint-Barthélemy|Saint-Martin|"
       r"Terres australes")
RE_OM = re.compile(_OM, re.I)
#: Alsace-Moselle : noms propres, casse respectée (« moselle » n'existe pas en minuscule utile).
RE_AM = re.compile(r"Alsace|Moselle|Bas-Rhin|Haut-Rhin")
RE_CORSE = re.compile(r"\bCorse\b")
#: Mention expresse d'applicabilité outre-mer (spécialité législative, art. 74 de la Constitution).
RE_APPLICABLE_OM = re.compile(
    r"(?:est|sont)\s+(?:également\s+)?applicables?\s+(?:en|à|aux?|dans)\s+(?:les?\s+|la\s+|l')?"
    r"(?:îles\s+)?(?:" + _OM + r")", re.I)
#: Compteur « Lifou » (Guide de légistique, fiche 3.6.1) : la rédaction applicable est figée.
RE_LIFOU = re.compile(r"dans\s+(?:sa|leur)\s+rédaction\s+(?:résultant|issue)\s+d", re.I)
RE_EEV = re.compile(r"\bentr(?:e|ent|era|eront|ée|ées)\s+en\s+vigueur|prend(?:ra|ront|re)?\s+effet", re.I)
RE_DECRET = re.compile(r"\bdécrets?\b", re.I)
RE_DATE_DECRET = re.compile(
    r"date\s+(?:fixée|prévue|déterminée)\s+par\s+(?:un\s+|le\s+|des\s+)?décret|"
    r"publication\s+(?:du|des)\s+décrets?|décrets?\s+d'application", re.I)
RE_TRANSITOIRE = re.compile(
    r"transitoire|demeur\w*\s+applicables?|rest\w*\s+applicables?|"
    r"continu\w*\s+(?:à\s+)?(?:s'appliquer|d'être\s+applicables?|être\s+applicables?)|"
    r"en\s+cours\s+à\s+la\s+date", re.I)
#: Renvoi du texte à un acte réglementaire qui le complète (décret, arrêté).
RE_RENVOI_DECRET = re.compile(
    r"(?:décret|arrêté)s?\s+(?:en\s+Conseil\s+d'[ÉE]tat\s+|simple\s+)?"
    r"(?:fixe|fixent|détermine|déterminent|précise|précisent|définit|définissent)\b|"
    r"(?:fixée?s?|déterminée?s?|précisée?s?|définie?s?)\s+par\s+(?:un\s+|des\s+)?(?:décret|arrêté)", re.I)
RE_UE = re.compile(
    r"\bdirective\s+(?:\(?(?:UE|CE|CEE)\)?\s+)?(?:n°\s*)?\d|règlement\s+\(?(?:UE|CE|CEE)\)?|"
    r"du\s+Parlement\s+européen", re.I)

#: Ordre de restitution des marqueurs.
MARQUEURS = (
    "nota", "nota_eev", "nota_decret", "nota_date_decret", "nota_transitoire", "nota_om", "nota_am",
    "texte_om", "texte_applicable_om", "texte_lifou", "texte_am", "texte_corse",
    "texte_renvoi_decret", "texte_ue", "tm_om", "tm_am", "tm_corse",
)


def marqueurs_article(texte: Optional[str], nota: Optional[str], intitules: Iterable[str]) -> set[str]:
    """Marqueurs lexicaux d'un article : son texte, son `NOTA`, les intitulés de ses subdivisions."""
    out: set[str] = set()
    if nota:
        out.add("nota")
        for nom, rx in (("nota_eev", RE_EEV), ("nota_decret", RE_DECRET),
                        ("nota_date_decret", RE_DATE_DECRET), ("nota_transitoire", RE_TRANSITOIRE),
                        ("nota_om", RE_OM), ("nota_am", RE_AM)):
            if rx.search(nota):
                out.add(nom)
    if texte:
        for nom, rx in (("texte_om", RE_OM), ("texte_applicable_om", RE_APPLICABLE_OM),
                        ("texte_lifou", RE_LIFOU), ("texte_am", RE_AM), ("texte_corse", RE_CORSE),
                        ("texte_renvoi_decret", RE_RENVOI_DECRET), ("texte_ue", RE_UE)):
            if rx.search(texte):
                out.add(nom)
    tm = " | ".join(intitules)
    if tm:
        for nom, rx in (("tm_om", RE_OM), ("tm_am", RE_AM), ("tm_corse", RE_CORSE)):
            if rx.search(tm):
                out.add(nom)
    return out


# ---------------------------------------------------------------------------
# Fiches : ce qu'on garde d'un fichier
# ---------------------------------------------------------------------------

_ARTICLE_RE = re.compile(r"^[A-Z]{4}ARTI\d+$")


def _txt(el: Optional[ET.Element]) -> Optional[str]:
    if el is None or el.text is None:
        return None
    v = " ".join(el.text.split())
    return v or None


def cle_chronique(ident: str, versions: Iterable[str]) -> Any:
    """Clé de chronique : le plus petit `LEGIARTI` de `VERSIONS`, à défaut l'article lui-même.

    Approximation de l'étage 3 (composantes connexes des liens de version) :
    les rédactions d'un article listent d'ordinaire le même bloc `VERSIONS`.
    L'écart à l'étage 3 se mesure sur le Code du travail (§1 de `docs/07`).
    """
    nums = [int(v[8:]) for v in versions if v.startswith("LEGIARTI") and v[8:].isdigit()]
    if nums:
        return min(nums)
    if ident.startswith("LEGIARTI") and ident[8:].isdigit():
        return int(ident[8:])
    return ident


def _en_vigueur(etat: str, debut: Optional[str], fin: Optional[str], at: date = DATE_REF) -> Optional[bool]:
    """Vigueur à `at`, lue comme `PointInTime` : None si la source ne date pas le début."""
    if not debut or debut >= _SENTINELLE:
        return None
    a = at.isoformat()
    f = fin if fin and fin < _SENTINELLE else None
    if f is not None and f < debut:
        if etat == "MODIFIE_MORT_NE":
            return False          # intervalle vide (décision 0008)
        f = None                  # fin neutralisée, comme `Validity.coerce`
    if debut > a:
        return False
    if f is not None:
        return f > a
    return etat in _ETATS_EN_VIGUEUR


def lire(chemin: Chemin, raw: bytes) -> Optional[dict[str, Any]]:
    """Fiche d'un fichier : ce que l'inventaire en agrège. None si illisible ou hors sujet."""
    if chemin.nature in ("hors_texte", "autre"):
        return {"k": chemin.nature, "o": len(raw)}
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return {"k": "illisible", "o": len(raw)}
    if chemin.nature == "article":
        return _lire_article(root, len(raw))
    if chemin.nature == "section":
        struct = root.find("./STRUCTURE_TA")
        n = 0 if struct is None else sum(
            1 for el in list(struct.findall("LIEN_SECTION_TA")) + list(struct.findall("LIEN_ART"))
            if (el.get("id") or "").strip())
        titres = [_txt(root.find("./TITRE_TA")) or ""]
        texte = root.find("./CONTEXTE/TEXTE")
        if texte is not None:
            titres += [t.text or "" for t in texte.iter("TITRE_TM")]
        return {"k": "section", "o": len(raw), "contient": n,
                "m": sorted(marqueurs_article(None, None, titres))}
    if chemin.nature == "struct":
        struct = root.find("./STRUCT")
        n = 0 if struct is None else sum(
            1 for el in list(struct.findall("LIEN_SECTION_TA")) + list(struct.findall("LIEN_ART"))
            if (el.get("id") or "").strip())
        return {"k": "struct", "o": len(raw), "contient": n}
    # texte/version
    ver = root.find("./META/META_SPEC/META_TEXTE_VERSION")
    chron = root.find("./META/META_SPEC/META_TEXTE_CHRONICLE")
    nota = flatten_text(root.find("./NOTA/CONTENU"))
    return {
        "k": "version", "o": len(raw),
        "id": _txt(root.find("./META/META_COMMUN/ID")),
        "nature": _txt(root.find("./META/META_COMMUN/NATURE")) or "absente",
        "ancien_id": _txt(root.find("./META/META_COMMUN/ANCIEN_ID")),
        "titre": (_txt(ver.find("TITREFULL")) or _txt(ver.find("TITRE"))) if ver is not None else None,
        "titre_court": _txt(ver.find("TITRE")) if ver is not None else None,
        "etat": (_txt(ver.find("ETAT")) if ver is not None else None) or "absent",
        "debut": _txt(ver.find("DATE_DEBUT")) if ver is not None else None,
        "fin": _txt(ver.find("DATE_FIN")) if ver is not None else None,
        "date_texte": _txt(chron.find("DATE_TEXTE")) if chron is not None else None,
        "a_venir": len(chron.findall("./VERSIONS_A_VENIR/VERSION_A_VENIR")) if chron is not None else 0,
        "nota": bool(nota),
    }


def _lire_article(root: ET.Element, octets_xml: int) -> dict[str, Any]:
    ident = _txt(root.find("./META/META_COMMUN/ID")) or ""
    meta = root.find("./META/META_SPEC/META_ARTICLE")
    etat = (_txt(meta.find("ETAT")) if meta is not None else None) or "absent"
    debut = _txt(meta.find("DATE_DEBUT")) if meta is not None else None
    fin = _txt(meta.find("DATE_FIN")) if meta is not None else None
    num = (_txt(meta.find("NUM")) if meta is not None else None) or ""
    versions = [(v.get("id") or "").strip() for v in root.findall("./VERSIONS/VERSION/LIEN_ART")]
    texte = flatten_text(root.find("./BLOC_TEXTUEL/CONTENU"))
    nota = flatten_text(root.find("./NOTA/CONTENU"))
    ctx = root.find("./CONTEXTE/TEXTE")
    intitules = [t.text or "" for t in ctx.iter("TITRE_TM")] if ctx is not None else []

    liens: collections.Counter[str] = collections.Counter()
    vers_codes: collections.Counter[str] = collections.Counter()
    vers_natures: collections.Counter[str] = collections.Counter()
    aretes = 0
    for lien in root.findall("./LIENS/LIEN"):
        typ = (lien.get("typelien") or "").strip().upper()
        sens = (lien.get("sens") or "").strip()
        liens[f"{typ}:{sens}"] += 1
        cid = (lien.get("cidtexte") or "").strip()
        nat = (lien.get("naturetexte") or "").strip().upper()
        # `sens="source"` : la rédaction courante exerce la relation (elle
        # cite) ; `cible` : elle la subit (elle est citée). Gardé dans la clé :
        # seule la première direction fait un renvoi à résoudre.
        if typ and sens in ("source", "cible"):
            vers_natures[f"{nat or 'absente'}:{typ}:{sens}"] += 1
            if nat == "CODE" and cid:
                vers_codes[f"{cid}|{typ}|{sens}"] += 1
        # Mêmes règles que `LegiParser._link_edges` : l'arête qu'émettrait l'étage 1.
        if typ in LIEN_KIND and sens in ("source", "cible"):
            kind, _ = LIEN_KIND[typ]
            cible = (lien.get("id") or "").strip() or cid
            if kind is EdgeKind.CONCORDE and not _ARTICLE_RE.match(cible):
                continue
            if cible and cible != ident:
                aretes += 1
    return {
        "k": "article", "o": octets_xml, "id": ident, "etat": etat, "debut": debut, "fin": fin,
        "partie": (num[:1].upper() if num[:1].upper() in "LRDA" else "autre") if num else "absent",
        "chron": cle_chronique(ident, versions), "nv": len(versions),
        "octets": len(texte.encode("utf-8")) if texte else 0,
        "m": sorted(marqueurs_article(texte, nota, intitules)),
        "liens": dict(liens), "vers_codes": dict(vers_codes), "vers_natures": dict(vers_natures),
        "aretes": aretes,
    }


# ---------------------------------------------------------------------------
# Agrégation
# ---------------------------------------------------------------------------

#: Compteurs entiers d'un texte, dans cet ordre.
_CHAMPS = ("articles", "sections", "versions", "octets_texte", "octets_xml", "aretes_liens",
           "aretes_contient", "en_vigueur", "vigueur_non_datee", "debut_futur")


class Inventaire:
    """Agrège des fiches. Détail par code ; par sous-catégorie pour les textes non codifiés."""

    def __init__(self) -> None:
        self.fichiers: collections.Counter[str] = collections.Counter()
        self.octets_xml: collections.Counter[str] = collections.Counter()
        #: texte → compteurs entiers (`_CHAMPS`)
        self.textes: dict[str, list[int]] = {}
        #: texte → (sous-catégorie, est un code)
        self.place: dict[str, tuple[str, bool]] = {}
        #: texte → ce que dit `texte/version`
        self.meta: dict[str, dict[str, Any]] = {}
        #: groupe (code, ou `tnc:<sous-catégorie>`) → compteurs de détail
        self.detail: dict[str, dict[str, collections.Counter]] = {}
        self.dates: dict[str, list[Optional[str]]] = {}
        #: clé de chronique → [index du texte, fichiers, rédactions listées au plus]
        self.chron: dict[Any, list[int]] = {}
        self._index: dict[str, int] = {}
        self._noms: list[str] = []

    def _groupe(self, ch: Chemin) -> str:
        return ch.texte if ch.est_code else f"tnc:{ch.sous_categorie}"

    def _det(self, g: str) -> dict[str, collections.Counter]:
        d = self.detail.get(g)
        if d is None:
            d = self.detail[g] = collections.defaultdict(collections.Counter)
        return d

    def ajouter(self, ch: Chemin, fiche: Optional[dict[str, Any]]) -> None:
        if fiche is None:
            return
        k = fiche["k"]
        self.fichiers[f"{ch.categorie}/{ch.sous_categorie}/{k}"] += 1
        self.octets_xml[f"{ch.categorie}/{ch.sous_categorie}"] += fiche.get("o", 0)
        if ch.texte is None or k in ("hors_texte", "autre", "illisible"):
            return
        t = ch.texte
        c = self.textes.get(t)
        if c is None:
            c = self.textes[t] = [0] * len(_CHAMPS)
            self.place[t] = (ch.sous_categorie, ch.est_code)
        c[4] += fiche.get("o", 0)
        g = self._groupe(ch)
        if k == "version":
            c[2] += 1
            self.meta[t] = {x: fiche[x] for x in ("id", "nature", "ancien_id", "titre", "titre_court",
                                                   "etat", "debut", "fin", "date_texte", "a_venir", "nota")}
            return
        if k == "struct":
            c[6] += fiche["contient"]
            return
        d = self._det(g)
        if k == "section":
            c[1] += 1
            c[6] += fiche["contient"]
            for m in fiche["m"]:
                d["marqueurs_sections"][m] += 1
            return
        # article
        c[0] += 1
        c[3] += fiche["octets"]
        c[5] += fiche["aretes"]
        v = _en_vigueur(fiche["etat"], fiche["debut"], fiche["fin"])
        if v is True:
            c[7] += 1
        elif v is None:
            c[8] += 1
        if fiche["debut"] and DATE_REF.isoformat() < fiche["debut"] < _SENTINELLE:
            c[9] += 1
            # 2222-02-22 : date d'entrée en vigueur que la source ne connaît pas
            # encore (`VERSIONS_A_VENIR` la porte aussi) ; compté à part.
            d["debuts_futurs"]["2222-02-22" if fiche["debut"] == "2222-02-22" else fiche["debut"][:4]] += 1
        d["etats"][fiche["etat"]] += 1
        d["parties"][fiche["partie"]] += 1
        for m in fiche["m"]:
            d["marqueurs"][m] += 1
            if v is True:
                d["marqueurs_en_vigueur"][m] += 1
        for x, n in fiche["liens"].items():
            d["liens"][x] += n
        for x, n in fiche["vers_codes"].items():
            d["vers_codes"][x] += n
        for x, n in fiche["vers_natures"].items():
            d["vers_natures"][x] += n
        deb = fiche["debut"]
        if deb and deb < "2100":
            bornes = self.dates.setdefault(g, [None, None])
            if bornes[0] is None or deb < bornes[0]:
                bornes[0] = deb
            if bornes[1] is None or deb > bornes[1]:
                bornes[1] = deb
        i = self._index.get(t)
        if i is None:
            i = self._index[t] = len(self._noms)
            self._noms.append(t)
        ent = self.chron.get(fiche["chron"])
        if ent is None:
            self.chron[fiche["chron"]] = [i, 1, min(fiche["nv"], 999)]
        else:
            ent[1] += 1
            ent[2] = max(ent[2], min(fiche["nv"], 999))

    # -- restitution ------------------------------------------------------

    def resultat(self) -> dict[str, Any]:
        """Tout l'inventaire, en types JSON."""
        chron_par_texte: dict[str, list[int]] = {}
        for i, fichiers, nv in self.chron.values():
            t = self._noms[i]
            e = chron_par_texte.setdefault(t, [0, 0, 0, 0])   # chroniques, multi, arêtes de version, plus longue
            e[0] += 1
            e[1] += fichiers > 1
            e[2] += max(nv - 1, 0)
            e[3] = max(e[3], fichiers)
        textes = {}
        for t, c in self.textes.items():
            sous, code = self.place[t]
            ch = chron_par_texte.get(t, [0, 0, 0, 0])
            textes[t] = {
                "sous_categorie": sous, "code": code,
                **dict(zip(_CHAMPS, c)),
                "chroniques": ch[0], "chroniques_multi": ch[1], "aretes_version": ch[2],
                "plus_longue_chronique": ch[3],
                **({"meta": self.meta[t]} if t in self.meta else {}),
            }
        return {
            "date_ref": DATE_REF.isoformat(),
            "fichiers": dict(self.fichiers.most_common()),
            "octets_xml": dict(self.octets_xml.most_common()),
            "textes": textes,
            "detail": {g: {k: dict(v.most_common()) for k, v in d.items()} for g, d in self.detail.items()},
            "dates": self.dates,
        }


# ---------------------------------------------------------------------------
# Lecture des archives, dans l'ordre de rejeu
# ---------------------------------------------------------------------------


def _suppressions(mirror: Mirror, arc: Archive) -> tuple[list[str], list[str]]:
    """Listes de suppression d'un delta : clés de fichiers, répertoires de texte."""
    fichiers: list[str] = []
    dossiers: list[str] = []
    for name, raw in mirror.iter_members(arc, suffix=".dat"):
        lignes = [l.split()[0] for l in raw.decode("utf-8", "replace").splitlines() if l.strip()]
        cles = [c for c in (cle_rejeu(l) for l in lignes) if c]
        (dossiers if name.endswith("_dossier.dat") else fichiers).extend(cles)
    return fichiers, dossiers


def _lire_lot(lot: list[tuple[Chemin, bytes]]) -> list[tuple[Chemin, Optional[dict]]]:
    return [(ch, lire(ch, raw)) for ch, raw in lot]


def _en_ordre(paires: Iterable[tuple[Chemin, bytes]], ex: Optional[ProcessPoolExecutor],
              taille_lot: int = 400, en_vol: int = 64) -> Iterable[tuple[Chemin, Optional[dict]]]:
    """Fiches des fichiers, **dans l'ordre de lecture**, lues par des processus si `ex`.

    Le nombre de lots en cours est borné : l'archive n'est pas lue plus vite
    que les fiches ne sont produites, et la mémoire reste bornée.
    """
    if ex is None:
        for ch, raw in paires:
            yield ch, lire(ch, raw)
        return
    file: collections.deque = collections.deque()
    lot: list[tuple[Chemin, bytes]] = []
    for p in paires:
        lot.append(p)
        if len(lot) >= taille_lot:
            file.append(ex.submit(_lire_lot, lot))
            lot = []
            while len(file) >= en_vol:
                yield from file.popleft().result()
    if lot:
        file.append(ex.submit(_lire_lot, lot))
    while file:
        yield from file.popleft().result()


def inventorier(
    mirror: Mirror,
    archives: Optional[Iterable[Archive]] = None,
    *,
    limite: Optional[int] = None,
    travailleurs: int = 1,
    verbeux: bool = False,
) -> dict[str, Any]:
    """Inventaire du fonds LEGI dans son dernier état publié, en flux.

    `archives` : par défaut celles du miroir (`ledger.json`). `limite` : nombre
    de fichiers lus dans l'instantané (échantillon ; les deltas sont lus
    entiers). `travailleurs` : processus qui lisent les XML ; l'archive est
    décompressée par un seul, et les fiches reviennent dans l'ordre. Mémoire :
    les fiches des fichiers touchés par les deltas, les clés de chronique et
    des compteurs par texte.
    """
    t0 = time.time()
    arcs = sorted(archives if archives is not None else mirror.archives(Fond.LEGI),
                  key=Archive.sort_key)
    globaux = [a for a in arcs if a.kind == "global"]
    deltas = [a for a in arcs if a.kind == "delta"]
    if len(globaux) > 1:
        raise ValueError("plusieurs instantanés : n'en garder qu'un (le rejeu part du dernier)")
    # Les processus sont créés avant que la mémoire ne grossisse (`fork`).
    ex = ProcessPoolExecutor(travailleurs) if travailleurs > 1 else None
    try:
        touches: dict[str, Optional[tuple[Chemin, Optional[dict]]]] = {}
        dossiers_supprimes: set[str] = set()
        rejeu: collections.Counter[str] = collections.Counter()
        for arc in deltas:
            fichiers, dossiers = _suppressions(mirror, arc)
            rejeu["suppressions_fichier"] += len(fichiers)
            rejeu["suppressions_dossier"] += len(dossiers)
            for d in dossiers:
                if repertoire_texte(d) != d:
                    # Seuls les répertoires de texte sont sautés dans l'instantané :
                    # un autre répertoire est compté ici, pour le savoir.
                    rejeu["dossiers_hors_texte"] += 1
                dossiers_supprimes.add(d)
                pref = d + "/"
                for k in [k for k in touches if k.startswith(pref)]:
                    touches[k] = None
            for f in fichiers:
                if touches.get(f) is not None:
                    rejeu["ajout_puis_suppression"] += 1
                touches[f] = None

            def paires_delta(arc=arc):
                for name, raw in mirror.iter_members(arc):
                    ch = classer(name)
                    if ch is None:
                        rejeu["delta_hors_fonds"] += 1
                        continue
                    rejeu["delta_fichiers"] += 1
                    yield ch, raw

            for ch, fiche in _en_ordre(paires_delta(), ex):
                touches[ch.cle] = (ch, fiche)
            if verbeux:
                print(f"  delta {arc.name} : {len(touches)} chemins touchés, "
                      f"{time.time() - t0:.0f} s", file=sys.stderr)

        inv = Inventaire()
        lus = 0

        def paires_global(arc: Archive):
            nonlocal lus
            for name, raw in mirror.iter_members(arc):
                if limite is not None and lus >= limite:
                    return
                lus += 1
                ch = classer(name)
                if ch is None:
                    rejeu["global_hors_fonds"] += 1
                    continue
                if ch.cle in touches:
                    rejeu["global_remplace_ou_supprime"] += 1
                    continue
                rep = repertoire_texte(ch.cle) if ch.texte else None
                if rep is not None and rep in dossiers_supprimes:
                    rejeu["global_dossier_supprime"] += 1
                    continue
                if verbeux and lus % 200_000 == 0:
                    print(f"  instantané : {lus} fichiers, {time.time() - t0:.0f} s", file=sys.stderr)
                yield ch, raw

        for arc in globaux:
            for ch, fiche in _en_ordre(paires_global(arc), ex):
                inv.ajouter(ch, fiche)
    finally:
        if ex is not None:
            ex.shutdown()
    rejeu["global_fichiers"] = lus
    for v in touches.values():
        if v is None:
            rejeu["touches_supprimes"] += 1
            continue
        ch, fiche = v
        inv.ajouter(ch, fiche)
        rejeu["touches_agreges"] += 1
    out = inv.resultat()
    out["rejeu"] = dict(rejeu)
    out["archives"] = [a.name for a in arcs]
    out["limite"] = limite
    out["duree_s"] = round(time.time() - t0, 1)
    return out


# ---------------------------------------------------------------------------
# Taille de base : modèle calibré sur une base réelle
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ModeleTaille:
    """Octets de base SQLite par unité, tables et index compris (schéma de `store.py`).

    Calibrage par défaut : `calibrer()` sur la base d'intégration du
    2026-12-06 (`derived/agents/integration.sqlite`, 2 413 568 000 octets :
    KALI complet, Code du travail, index plein texte, table `renvois`).
    """

    #: pages de la table `nodes` / octets des lignes (en-têtes, débordement)
    surcout_nodes: float = 1.2770
    #: octets de ligne d'une rédaction LEGI hors texte (provenance, chemin, parents…)
    article_hors_texte: float = 1229.1
    #: octets de ligne d'une subdivision LEGI
    section: float = 1187.5
    #: index de `nodes` + `changelog` et son index, par nœud
    par_noeud: float = 376.7
    #: table `edges` et ses trois index, par arête
    par_arete: float = 325.2
    #: index plein texte (`nodes_fts*`), par octet de texte d'article
    fts_par_octet: float = 0.5455

    def octets(self, *, articles: int, octets_texte: int, sections: int, textes: int,
               aretes: int) -> float:
        lignes = (octets_texte + articles * self.article_hors_texte
                  + sections * self.section + textes * self.section)
        return (self.surcout_nodes * lignes + (articles + sections + textes) * self.par_noeud
                + aretes * self.par_arete + octets_texte * self.fts_par_octet)


def calibrer(db_path: Path | str) -> dict[str, Any]:
    """Coefficients de `ModeleTaille` lus sur une base réelle, en lecture seule (`dbstat`).

    `immutable=1` : rien n'est écrit, pas même `-shm`. Les coefficients par
    nœud et par arête sont des moyennes sur la base entière (KALI et LEGI) ;
    ceux des lignes de nœuds sont lus sur les seuls nœuds LEGI.
    """
    db = sqlite3.connect(Path(db_path).resolve().as_uri() + "?immutable=1", uri=True)
    pages = dict(db.execute("SELECT name, SUM(pgsize) FROM dbstat GROUP BY name").fetchall())
    cols = [r[1] for r in db.execute("PRAGMA table_info(nodes)")]
    somme = "+".join(f"COALESCE(LENGTH(CAST({c} AS BLOB)),0)" for c in cols)
    lignes = {(f, k): (n, o, t) for f, k, n, o, t in db.execute(
        f"SELECT fond, kind, COUNT(*), SUM({somme}), SUM(COALESCE(LENGTH(CAST(text AS BLOB)),0)) "
        "FROM nodes GROUP BY fond, kind")}
    n_noeuds = sum(v[0] for v in lignes.values())
    o_noeuds = sum(v[1] for v in lignes.values())
    t_articles = sum(v[2] for (f, k), v in lignes.items() if k == "article")
    n_aretes = db.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
    idx_nodes = sum(v for k, v in pages.items() if k.startswith("idx_nodes_") or k == "sqlite_autoindex_nodes_1")
    changelog = pages.get("changelog", 0) + pages.get("idx_changelog_node", 0)
    edges = pages.get("edges", 0) + sum(v for k, v in pages.items()
                                        if k.startswith("idx_edges_") or k == "sqlite_autoindex_edges_1")
    fts = sum(v for k, v in pages.items() if k.startswith("nodes_fts") or k.startswith("sqlite_autoindex_nodes_fts"))
    la = lignes.get(("legi", "article"), (0, 0, 0))
    ls = lignes.get(("legi", "section"), (0, 0, 0))
    modele = ModeleTaille(
        surcout_nodes=round(pages.get("nodes", 0) / o_noeuds, 4) if o_noeuds else 0.0,
        article_hors_texte=round((la[1] - la[2]) / la[0], 1) if la[0] else 0.0,
        section=round(ls[1] / ls[0], 1) if ls[0] else 0.0,
        par_noeud=round((idx_nodes + changelog) / n_noeuds, 1) if n_noeuds else 0.0,
        par_arete=round(edges / n_aretes, 1) if n_aretes else 0.0,
        fts_par_octet=round(fts / t_articles, 4) if t_articles else 0.0,
    )
    db.close()
    return {"base": str(db_path), "octets_base": Path(db_path).stat().st_size,
            "pages": pages, "noeuds": n_noeuds, "aretes": n_aretes, "modele": asdict(modele)}


def taille_texte(t: dict[str, Any], modele: ModeleTaille = ModeleTaille()) -> float:
    """Octets de base estimés pour un texte de l'inventaire (`resultat()['textes'][…]`)."""
    return modele.octets(
        articles=t["articles"], octets_texte=t["octets_texte"], sections=t["sections"],
        textes=t["versions"],
        aretes=t["aretes_liens"] + t["aretes_contient"] + t["aretes_version"])


# ---------------------------------------------------------------------------
# Assemblages : des ensembles de codes
# ---------------------------------------------------------------------------

#: Identifiants `LEGITEXT` (stables) ; le titre de la source suit en
#: commentaire, tel que `texte/version` le donne (`TITRE`, point final
#: compris). Un titre exact est aussi accepté. `assemblages()` signale un
#: membre introuvable plutôt que de l'ignorer.
ASSEMBLAGES: dict[str, tuple[str, ...]] = {
    "social complet": (
        "LEGITEXT000006072050",   # Code du travail
        "LEGITEXT000006073189",   # Code de la sécurité sociale.
        "LEGITEXT000006074069",   # Code de l'action sociale et des familles
    ),
    "fiscal": (
        "LEGITEXT000006069577",   # Code général des impôts, CGI.
        "LEGITEXT000006069568",   # Code général des impôts, annexe I
        "LEGITEXT000006069569",   # Code général des impôts, annexe II, CGIANII.
        "LEGITEXT000006069574",   # Code général des impôts, annexe III, CGIANIII.
        "LEGITEXT000006069576",   # Code général des impôts, annexe IV, CGIANIV.
        "LEGITEXT000006069583",   # Livre des procédures fiscales
        "LEGITEXT000044595989",   # Code des impositions sur les biens et services
        "LEGITEXT000006071570",   # Code des douanes
    ),
    "commerce et sociétés": (
        "LEGITEXT000005634379",   # Code de commerce
        "LEGITEXT000006072026",   # Code monétaire et financier
    ),
    "consommation": ("LEGITEXT000006069565",),          # Code de la consommation
    "santé publique": ("LEGITEXT000006072665",),        # Code de la santé publique
    "environnement": ("LEGITEXT000006074220",),         # Code de l'environnement
    "urbanisme et construction": (
        "LEGITEXT000006074075",   # Code de l'urbanisme
        "LEGITEXT000006074096",   # Code de la construction et de l'habitation.
    ),
}


def codes(inv: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Les codes de l'inventaire (répertoires `code_*`), par identifiant."""
    return {t: v for t, v in inv["textes"].items() if v["code"]}


def _titre(v: dict[str, Any]) -> str:
    return (v.get("meta") or {}).get("titre_court") or (v.get("meta") or {}).get("titre") or "?"


def assemblages(inv: dict[str, Any], modele: ModeleTaille = ModeleTaille(),
                definitions: dict[str, tuple[str, ...]] = ASSEMBLAGES) -> dict[str, Any]:
    """Taille, contenu et fermeture des assemblages.

    Fermeture : part des liens de citation de l'assemblage vers un code qui
    restent dans l'assemblage. C'est la part des renvois vers des codes que
    l'assemblage pourrait résoudre lui-même.
    """
    cs = codes(inv)
    par_titre: dict[str, list[str]] = collections.defaultdict(list)
    for t, v in cs.items():
        par_titre[_titre(v)].append(t)
    out = {}
    for nom, membres in definitions.items():
        ids: list[str] = []
        manquants: list[str] = []
        for x in membres:
            trouves = [x] if x in cs else par_titre.get(x, [])
            if trouves:
                ids.extend(trouves)
            else:
                manquants.append(x)
        agg = collections.Counter()
        for t in ids:
            v = cs[t]
            for k in ("articles", "sections", "octets_texte", "en_vigueur", "chroniques",
                      "chroniques_multi", "aretes_liens", "aretes_contient", "aretes_version"):
                agg[k] += v[k]
        octets = sum(taille_texte(cs[t], modele) for t in ids)
        # Les citations d'un code vers lui-même sont comptées à part : la
        # fermeture ne porte que sur les citations vers un *autre* code, et
        # seulement celles que le code fait (`sens="source"`) : ce sont les
        # renvois à résoudre.
        interne = dedans = dehors = 0
        for t in ids:
            for cle, n in inv["detail"].get(t, {}).get("vers_codes", {}).items():
                cid, typ, sens = _cle_lien(cle)
                if typ != "CITATION" or sens not in ("source", None):
                    continue
                if cid == t:
                    interne += n
                elif cid in ids:
                    dedans += n
                else:
                    dehors += n
        out[nom] = {
            "codes": {t: _titre(cs[t]) for t in ids}, "titres_introuvables": manquants,
            **dict(agg), "octets_estimes": round(octets),
            "citations_internes": interne,
            "citations_vers_codes_dedans": dedans, "citations_vers_codes_dehors": dehors,
            "fermeture_pct": round(100 * dedans / (dedans + dehors), 1) if dedans + dehors else None,
        }
    return out


def synthese(inv: dict[str, Any], modele: ModeleTaille = ModeleTaille()) -> dict[str, Any]:
    """Totaux par famille : codes en vigueur, codes non en vigueur, textes non codifiés par nature."""
    fam: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for t, v in inv["textes"].items():
        if v["code"]:
            g = f"code:{v['sous_categorie']}"
        else:
            g = f"tnc:{(v.get('meta') or {}).get('nature', 'sans texte/version')}"
        f = fam[g]
        f["textes"] += 1
        for k in ("articles", "sections", "octets_texte", "octets_xml", "en_vigueur", "chroniques",
                  "chroniques_multi", "aretes_liens", "aretes_contient", "aretes_version"):
            f[k] += v[k]
        f["octets_estimes"] += round(taille_texte(v, modele))
        if (v.get("meta") or {}).get("etat") == "VIGUEUR":
            f["textes_etat_vigueur"] += 1
        if (v.get("meta") or {}).get("a_venir"):
            f["textes_avec_versions_a_venir"] += 1
    total = collections.Counter()
    for f in fam.values():
        total.update(f)
    return {"familles": {k: dict(v) for k, v in sorted(fam.items(), key=lambda kv: -kv[1]["articles"])},
            "total": dict(total)}


def _cle_lien(cle: str) -> tuple[str, str, Optional[str]]:
    """`cid|type|sens` → (cid, type, sens) ; un inventaire antérieur n'a pas le sens (None)."""
    parts = cle.split("|")
    return parts[0], parts[1], parts[2] if len(parts) > 2 else None


def matrice_codes(inv: dict[str, Any], typelien: str = "CITATION", seuil: int = 1,
                  sens: str = "source") -> list[dict[str, Any]]:
    """Liens d'un code vers un autre code (`naturetexte="CODE"`), par paire, décroissant.

    `sens="source"` : les citations que le code fait ; `"cible"` : celles qu'il reçoit.
    """
    cs = codes(inv)
    titres = {t: _titre(v) for t, v in cs.items()}
    rows = []
    for t in cs:
        for cle, n in inv["detail"].get(t, {}).get("vers_codes", {}).items():
            cid, typ, s = _cle_lien(cle)
            if typ != typelien or cid == t or n < seuil or s not in (sens, None):
                continue
            rows.append({"de": titres.get(t, t), "vers": titres.get(cid, cid), "liens": n})
    return sorted(rows, key=lambda r: -r["liens"])


def natures_citees(inv: dict[str, Any], groupes: Iterable[str], sens: str = "source") -> dict[str, int]:
    """Nature des textes que citent les rédactions des groupes donnés (codes, `tnc:…`)."""
    c: collections.Counter[str] = collections.Counter()
    for g in groupes:
        for k, n in inv["detail"].get(g, {}).get("vers_natures", {}).items():
            parts = k.split(":")
            if parts[1] == "CITATION" and (len(parts) < 3 or parts[2] == sens):
                c[parts[0]] += n
    return dict(c.most_common())


# ---------------------------------------------------------------------------
# Rapport lisible
# ---------------------------------------------------------------------------


def _mo(o: float) -> str:
    return f"{o / 1e6:,.0f}".replace(",", " ")


def _n(x: Any) -> str:
    return f"{x:,}".replace(",", " ") if isinstance(x, int) else str(x)


def rapport(inv: dict[str, Any], modele: ModeleTaille = ModeleTaille(), top: int = 40) -> str:
    """Tables Markdown de l'inventaire."""
    lignes: list[str] = []
    w = lignes.append
    w(f"Inventaire LEGI au {inv['date_ref']} ; archives : {len(inv['archives'])} ; "
      f"durée {inv['duree_s']} s ; limite : {inv['limite']}")
    w("")
    w("Rejeu : " + ", ".join(f"{k} {_n(v)}" for k, v in sorted(inv["rejeu"].items())))
    w("")
    w("| Fichiers (catégorie/sous-catégorie/nature) | Nombre |")
    w("|---|---:|")
    for k, v in inv["fichiers"].items():
        w(f"| {k} | {_n(v)} |")
    w("")
    syn = synthese(inv, modele)
    w("| Famille | Textes | Rédactions d'articles | En vigueur au " + inv["date_ref"] +
      " | Chroniques | …à plusieurs rédactions | Subdivisions | Texte (Mo) | Arêtes | Base estimée (Mo) |")
    w("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for g, f in list(syn["familles"].items()) + [("**total**", syn["total"])]:
        ar = f.get("aretes_liens", 0) + f.get("aretes_contient", 0) + f.get("aretes_version", 0)
        w(f"| {g} | {_n(f.get('textes', 0))} | {_n(f.get('articles', 0))} | {_n(f.get('en_vigueur', 0))} | "
          f"{_n(f.get('chroniques', 0))} | {_n(f.get('chroniques_multi', 0))} | {_n(f.get('sections', 0))} | "
          f"{_mo(f.get('octets_texte', 0))} | {_n(ar)} | {_mo(f.get('octets_estimes', 0))} |")
    w("")
    cs = codes(inv)
    w("| Code | Identifiant | Répertoire | Rédactions | En vigueur | Chroniques | % multi | "
      "Plus longue | Premier début | Dernier début | Subdiv. | Arêtes | Base (Mo) |")
    w("|---|---|---|---:|---:|---:|---:|---:|---|---|---:|---:|---:|")
    for t, v in sorted(cs.items(), key=lambda kv: -kv[1]["articles"])[:top]:
        d = inv["dates"].get(t, [None, None])
        ar = v["aretes_liens"] + v["aretes_contient"] + v["aretes_version"]
        pct = f"{100 * v['chroniques_multi'] / v['chroniques']:.1f}" if v["chroniques"] else "—"
        w(f"| {_titre(v)} | {t} | {v['sous_categorie']} | {_n(v['articles'])} | {_n(v['en_vigueur'])} | "
          f"{_n(v['chroniques'])} | {pct} | {v['plus_longue_chronique']} | {d[0] or '—'} | {d[1] or '—'} | "
          f"{_n(v['sections'])} | {_n(ar)} | {_mo(taille_texte(v, modele))} |")
    w("")
    w("| Code | " + " | ".join(MARQUEURS) + " |")
    w("|---|" + "---:|" * len(MARQUEURS))
    for t, v in sorted(cs.items(), key=lambda kv: -kv[1]["articles"])[:top]:
        m = inv["detail"].get(t, {}).get("marqueurs", {})
        w(f"| {_titre(v)} | " + " | ".join(_n(m.get(x, 0)) for x in MARQUEURS) + " |")
    w("")
    w("| Citations d'un code vers un autre | Liens |")
    w("|---|---:|")
    for r in matrice_codes(inv)[:top]:
        w(f"| {r['de']} → {r['vers']} | {_n(r['liens'])} |")
    w("")
    w("| Assemblage | Codes | Rédactions | En vigueur | Arêtes | Base estimée (Mo) | Fermeture des citations |")
    w("|---|---|---:|---:|---:|---:|---:|")
    for nom, a in assemblages(inv, modele).items():
        ar = a.get("aretes_liens", 0) + a.get("aretes_contient", 0) + a.get("aretes_version", 0)
        manq = f" (introuvables : {', '.join(a['titres_introuvables'])})" if a["titres_introuvables"] else ""
        w(f"| {nom} | {len(a['codes'])}{manq} | {_n(a.get('articles', 0))} | {_n(a.get('en_vigueur', 0))} | "
          f"{_n(ar)} | {_mo(a['octets_estimes'])} | {a['fermeture_pct']} % |")
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# Le NOTA : l'applicabilité dans le temps, écrite en texte libre
# ---------------------------------------------------------------------------

#: Ce qui rattache l'application d'une rédaction à un fait plutôt qu'à la
#: date : exercice, année d'imposition, opération, contrat en cours. Bornes
#: lexicales, comme `MARQUEURS`.
MOTIFS_NOTA: dict[str, re.Pattern] = {
    "entree_en_vigueur": RE_EEV,
    "date_fixee_par_decret": RE_DATE_DECRET,
    "transitoire": RE_TRANSITOIRE,
    "exercices": re.compile(r"exercices?\s+(?:clos|ouverts?)", re.I),
    "au_titre_de": re.compile(
        r"(?:impositions?|revenus?|années?|exercices?|droits?)\s+(?:dus?\s+|dues?\s+|établie?s?\s+|"
        r"perçus?\s+|réalisés?\s+)?au\s+titre\s+d", re.I),
    "fait_generateur": re.compile(
        r"faits?\s+générateurs?|opérations?\s+(?:réalisées|intervenues|pour\s+lesquelles)|"
        r"cessions?\s+(?:réalisées|intervenues)|successions?\s+ouvertes|donations?\s+consenties|"
        r"(?:livraisons|acquisitions)\s+(?:effectuées|intervenues)", re.I),
    "contrats_en_cours": re.compile(r"contrats?\s+(?:conclus|en\s+cours)|instances?\s+en\s+cours|"
                                    r"procédures?\s+en\s+cours", re.I),
}


def notas(mirror: Mirror, textes: Iterable[str], archive: Optional[Archive] = None,
          motifs: dict[str, re.Pattern] = MOTIFS_NOTA, exemples: int = 3) -> dict[str, Any]:
    """Motifs du `NOTA` des rédactions d'articles de quelques textes, dans l'instantané.

    Un passage en flux sur l'instantané (les deltas ne sont pas rejoués : c'est
    l'état du 8 novembre 2026). Par texte : rédactions, rédactions en vigueur à
    `DATE_REF`, rédactions à `NOTA`, et pour chaque motif, sur toutes et sur
    celles en vigueur, avec quelques exemples.
    """
    textes = tuple(textes)
    rep = tuple(f"/{t}/" for t in textes)
    if archive is None:
        archive = next(a for a in mirror.archives(Fond.LEGI) if a.kind == "global")
    out: dict[str, Any] = {t: {"redactions": 0, "en_vigueur": 0, "nota": 0, "nota_en_vigueur": 0,
                               "motifs": collections.Counter(), "motifs_en_vigueur": collections.Counter(),
                               "exemples": collections.defaultdict(list)} for t in textes}
    for name, raw in mirror.iter_members(archive, contains="/article/"):
        t = next((textes[i] for i, d in enumerate(rep) if d in name), None)
        if t is None:
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        meta = root.find("./META/META_SPEC/META_ARTICLE")
        if meta is None:
            continue
        v = _en_vigueur(_txt(meta.find("ETAT")) or "", _txt(meta.find("DATE_DEBUT")), _txt(meta.find("DATE_FIN")))
        o = out[t]
        o["redactions"] += 1
        o["en_vigueur"] += v is True
        nota = flatten_text(root.find("./NOTA/CONTENU"))
        if not nota:
            continue
        o["nota"] += 1
        o["nota_en_vigueur"] += v is True
        for nom, rx in motifs.items():
            m = rx.search(nota)
            if not m:
                continue
            o["motifs"][nom] += 1
            if v is True:
                o["motifs_en_vigueur"][nom] += 1
            if len(o["exemples"][nom]) < exemples:
                a, b = max(m.start() - 120, 0), min(m.end() + 120, len(nota))
                o["exemples"][nom].append({"article": _txt(root.find("./META/META_COMMUN/ID")),
                                           "num": _txt(meta.find("NUM")), "extrait": nota[a:b]})
    for o in out.values():
        o["motifs"] = dict(o["motifs"].most_common())
        o["motifs_en_vigueur"] = dict(o["motifs_en_vigueur"].most_common())
        o["exemples"] = dict(o["exemples"])
    return {"archive": archive.name, "date_ref": DATE_REF.isoformat(), "textes": out}


# ---------------------------------------------------------------------------
# Liens d'un type donné : `SPEC_APPLI` (champ d'application spécifique)
# ---------------------------------------------------------------------------

_LIEN_TYPE_RE = r'<LIEN\b[^>]*\btypelien="{typ}"[^>]*>([^<]*)</LIEN>'
_ANNOTATION_RE = re.compile(r"\*([^*]+)\*")


def liens_du_type(mirror: Mirror, typelien: str = "SPEC_APPLI", archive: Optional[Archive] = None,
                  exemples: int = 15) -> dict[str, Any]:
    """Liens `typelien` de l'instantané, lus sur les octets bruts, sans analyse XML.

    `SPEC_APPLI` porte un libellé comme « Ordonnance 98-774 1998-09-02 art. 15
    *champ d'application territoriale - TOM - Mayotte* » : l'annotation entre
    astérisques dit quel champ d'application le texte lié règle. On compte les
    liens par famille de fichiers (code, texte non codifié), les annotations et
    leurs marqueurs territoriaux (`RE_OM`, `RE_AM`).
    """
    if archive is None:
        archive = next(a for a in mirror.archives(Fond.LEGI) if a.kind == "global")
    rx = re.compile(_LIEN_TYPE_RE.format(typ=re.escape(typelien)).encode())
    c: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    ex: list[str] = []
    for name, raw in mirror.iter_members(archive):
        ch = classer(name)
        if ch is None or ch.nature not in ("article", "section", "version"):
            continue
        trouves = rx.findall(raw)
        if not trouves:
            continue
        fam = "code" if ch.est_code else "tnc"
        c["fichiers"][fam] += 1
        for b in trouves:
            libelle = " ".join(b.decode("utf-8", "replace").split())
            c["liens"][fam] += 1
            notes = _ANNOTATION_RE.findall(libelle)
            if not notes:
                c["annotation"]["absente"] += 1
                continue
            c["annotation"]["presente"] += 1
            note = " ".join(notes)
            if "application" in note.lower():
                c["annotation"]["champ_d_application"] += 1
            if "territorial" in note.lower():
                c["annotation"]["territorial"] += 1
            if RE_OM.search(note) or re.search(r"\bTOM\b|\bDOM\b", note):
                c["annotation"]["outre_mer"] += 1
            if RE_AM.search(note):
                c["annotation"]["alsace_moselle"] += 1
            c["notes"][note.lower()[:80]] += 1
            if len(ex) < exemples:
                ex.append(libelle[:200])
    return {"archive": archive.name, "typelien": typelien,
            **{k: dict(v.most_common(25 if k == "notes" else None)) for k, v in c.items()},
            "exemples": ex}


# ---------------------------------------------------------------------------
# Ce que les conventions citent de LEGI, code par code
# ---------------------------------------------------------------------------


def kali_vers_codes(mirror: Mirror, archives: Optional[Iterable[Archive]] = None) -> dict[str, Any]:
    """Liens `LIEN` des articles KALI vers chaque code LEGI (`naturetexte="CODE"`).

    Généralise `stage1_legi.citations_kali`, limité à un code : quels autres
    codes un assemblage « social » résoudrait-il ? Archives KALI rejouées dans
    l'ordre, la dernière version d'un fichier d'article l'emportant.
    """
    arcs = sorted(archives if archives is not None else mirror.archives(Fond.KALI), key=Archive.sort_key)
    par_article: dict[str, collections.Counter] = {}
    for arc in arcs:
        for name, raw in mirror.iter_members(arc, contains="/article/"):
            try:
                root = ET.fromstring(raw)
            except ET.ParseError:
                continue
            c: collections.Counter[str] = collections.Counter()
            for lien in root.findall("./LIENS/LIEN"):
                if (lien.get("naturetexte") or "").strip().upper() == "CODE":
                    c[(lien.get("cidtexte") or "").strip() or "sans_cid"] += 1
            par_article[name.rsplit("/", 1)[-1]] = c
    liens: collections.Counter[str] = collections.Counter()
    articles: collections.Counter[str] = collections.Counter()
    for c in par_article.values():
        liens.update(c)
        articles.update(c.keys())
    return {"articles_kali": len(par_article),
            "articles_citant_un_code": sum(1 for c in par_article.values() if c),
            "liens": dict(liens.most_common()), "articles": dict(articles.most_common())}


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m juris.corpus.legi_inventaire",
                                 description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mesurer", help="un passage en flux sur les archives LEGI du miroir")
    m.add_argument("--limite", type=int, default=None, help="fichiers lus dans l'instantané (échantillon)")
    m.add_argument("--sortie", type=Path, default=None, help="JSON de l'inventaire")
    m.add_argument("--travailleurs", type=int, default=6, help="processus de lecture des XML")
    r = sub.add_parser("rapport", help="tables Markdown d'un inventaire")
    r.add_argument("inventaire", type=Path)
    r.add_argument("--top", type=int, default=40)
    c = sub.add_parser("calibrer", help="coefficients du modèle de taille, lus sur une base (lecture seule)")
    c.add_argument("--db", type=Path,
                   default=racine_donnees() / "derived" / "agents" / "integration.sqlite")
    sub.add_parser("kali", help="liens des articles KALI vers chaque code LEGI (archives KALI du miroir)")
    n = sub.add_parser("nota", help="motifs du NOTA de quelques textes, dans l'instantané")
    n.add_argument("textes", nargs="+", help="identifiants LEGITEXT")
    lt = sub.add_parser("liens", help="liens d'un type (SPEC_APPLI par défaut), dans l'instantané")
    lt.add_argument("--type", default="SPEC_APPLI")
    a = ap.parse_args(argv)
    if a.cmd == "liens":
        print(json.dumps(liens_du_type(Mirror(), a.type), ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "nota":
        print(json.dumps(notas(Mirror(), a.textes), ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "kali":
        print(json.dumps(kali_vers_codes(Mirror()), ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "mesurer":
        inv = inventorier(Mirror(), limite=a.limite, travailleurs=a.travailleurs, verbeux=True)
        texte = json.dumps(inv, ensure_ascii=False)
        if a.sortie:
            a.sortie.write_text(texte, "utf-8")
            print(f"inventaire écrit : {a.sortie} ({inv['duree_s']} s)")
        else:
            print(texte)
        return 0
    if a.cmd == "rapport":
        print(rapport(json.loads(a.inventaire.read_text("utf-8")), top=a.top))
        return 0
    print(json.dumps(calibrer(a.db), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
