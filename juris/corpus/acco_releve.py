"""Relevé du fonds ACCO (accords d'entreprise), avant toute ingestion (DATA-09).

Mesure seule : rien n'est écrit en base. La base de référence n'est ouverte
qu'en lecture seule stricte, pour savoir si l'IDCC d'un accord existe dans
KALI. L'ingestion des métadonnées (DATA-12) est l'affaire de
`juris/cookbook/stages/stage1_acco.py`, qui lit les archives par
`archives_locales` et `membres_metadonnees`, ci-dessous, et réutilise
`lire_accord`, `siret_valide` et `rattacher`.

Forme du fonds, relevée sur les archives réelles :

* une archive ACCO contient, pour chaque accord, un **XML de métadonnées**
  (``acco/global/ACCO/TEXT/…/ACCOTEXT<12 chiffres>.xml``) et le **texte
  intégral en docx ou odt** (``acco/global/bureautique/AAAA/MM/JJ/…``) ;
* dans le tar, **tous les XML précèdent tous les fichiers bureautiques**.
  Les métadonnées de l'instantané global (59 Go) tiennent donc dans ses
  premières dizaines de mégaoctets : on en lit le préfixe en flux, et on
  s'arrête au premier fichier bureautique (`acquerir_prefixe`) ;
* aucun lien structuré entre un avenant et l'accord qu'il modifie : le titre
  seul le dit, quand il le dit (`rattacher_avenants`).

Usage::

    python -m juris.corpus.acco_releve lister
    python -m juris.corpus.acco_releve telecharger ACCO_20261109-064222.tar.gz
    python -m juris.corpus.acco_releve prefixe Freemium_acco_global_20261108-140000.tar.gz
    python -m juris.corpus.acco_releve structure <archive ou préfixe>
    python -m juris.corpus.acco_releve mesurer [--limit N] [--deltas-seuls]
    python -m juris.corpus.acco_releve texte [--limit N]
    python -m juris.corpus.acco_releve texte --stock 2000     # réseau, rien d'écrit
    python -m juris.corpus.acco_releve flux

Résultats et lecture : §7 de ``docs/03_sources_donnees.md``.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import io
import json
import re
import sqlite3
import sys
import tarfile
import time
import unicodedata
import urllib.request
import zipfile
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Iterator, Optional
from xml.etree import ElementTree as ET

from ..schemas.common import Fond
from .dila import DEFAULT_DATA_ROOT, Archive, Mirror, list_remote


#: Le fonds, connu du schéma depuis DATA-12 (`Fond.ACCO`). DATA-09, qui ne
#: modifiait pas le schéma, en avait un substitut local de même forme.
ACCO = Fond.ACCO

#: Borne ouverte de la DILA ; normalisée en `None` à l'entrée (CLAUDE.md).
SENTINELLE = "2999-01-01"
#: Notice DILA du 2017-12-12 : « la base contient les accords d'entreprise
#: conclus à partir du 1er septembre 2017 » (décret n° 2017-752).
DEBUT_FONDS = date(2017, 9, 1)

DEFAULT_DB = DEFAULT_DATA_ROOT / "derived" / "juris.sqlite"


# ---------------------------------------------------------------------------
# Lecture des archives, complètes ou réduites à leur préfixe XML
# ---------------------------------------------------------------------------


def _est_bureautique(nom: str) -> bool:
    return "/bureautique/" in nom


def iter_xml(chemin: Path | str) -> Iterator[tuple[str, bytes]]:
    """Itère les XML de métadonnées d'une archive ACCO, en flux.

    Fonctionne sur une archive complète comme sur un préfixe tronqué : la
    lecture s'arrête au premier fichier bureautique, avant la troncature.
    Un préfixe tronqué *avant* le premier fichier bureautique lève une
    erreur : il ne contient pas toutes les métadonnées.
    """
    with Path(chemin).open("rb") as fh, tarfile.open(fileobj=fh, mode="r|gz") as tf:
        for m in tf:
            if not m.isfile():
                continue
            if _est_bureautique(m.name):
                return
            if m.name.endswith(".xml"):
                f = tf.extractfile(m)
                if f is not None:
                    yield m.name, f.read()


def iter_bureautique(chemin: Path | str) -> Iterator[tuple[str, bytes]]:
    """Itère les fichiers bureautiques (texte intégral) d'une archive complète."""
    with tarfile.open(chemin, "r:gz") as tf:
        for m in tf:
            if m.isfile() and _est_bureautique(m.name):
                f = tf.extractfile(m)
                if f is not None:
                    yield m.name, f.read()


class _Tee:
    """Lit un flux réseau en recopiant chaque octet lu dans un fichier."""

    def __init__(self, src, dst, plafond: int) -> None:
        self.src, self.dst, self.plafond, self.n = src, dst, plafond, 0

    def read(self, k: int = -1) -> bytes:
        if self.n >= self.plafond:
            raise EOFError("plafond atteint")
        b = self.src.read(k)
        self.n += len(b)
        self.dst.write(b)
        return b


def chemin_prefixe(racine: Path, nom_archive: str) -> Path:
    return racine / "raw" / "acco" / f"{nom_archive}.prefixe-xml"


def registre_prefixes(racine: Path) -> dict[str, dict]:
    p = racine / "raw" / "acco" / "prefixes.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def acquerir_prefixe(arc: Archive, racine: Path = DEFAULT_DATA_ROOT, *,
                     plafond: int = 500_000_000, timeout: int = 120) -> dict:
    """Matérialise le préfixe XML d'une archive : octets exacts, jusqu'au
    premier fichier bureautique. Idempotent.

    Le fichier obtenu est le début, à l'octet près, de l'archive publiée :
    son SHA-256 et sa taille vont dans ``prefixes.json``, distinct de
    ``ledger.json`` pour que `Mirror` ne le prenne jamais pour l'archive
    entière.
    """
    dest = chemin_prefixe(racine, arc.name)
    reg = registre_prefixes(racine)
    if arc.name in reg and dest.exists():
        return reg[arc.name]
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    n_xml, premier_bureautique, t0 = 0, None, time.time()
    with urllib.request.urlopen(arc.url, timeout=timeout) as resp, tmp.open("wb") as out:  # noqa: S310
        total = resp.headers.get("Content-Length")
        tee = _Tee(resp, out, plafond)
        try:
            with tarfile.open(fileobj=tee, mode="r|gz") as tf:
                for m in tf:
                    if not m.isfile():
                        continue
                    if _est_bureautique(m.name):
                        premier_bureautique = m.name
                        break
                    if m.name.endswith(".xml"):
                        n_xml += 1
        except (EOFError, tarfile.ReadError, zlib.error):
            # plafond atteint avant le premier fichier bureautique : préfixe incomplet
            pass
    tmp.replace(dest)
    h = hashlib.sha256()
    with dest.open("rb") as fh:
        for bloc in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloc)
    rec = {
        "archive": arc.name,
        "url": arc.url,
        "octets_archive": int(total) if total else None,
        "octets_prefixe": dest.stat().st_size,
        "sha256_prefixe": h.hexdigest(),
        "xml": n_xml,
        "complet": premier_bureautique is not None,
        "premier_bureautique": premier_bureautique,
        "duree_s": round(time.time() - t0, 1),
        "acquis_le": datetime.now().isoformat(timespec="seconds"),
    }
    reg[arc.name] = rec
    p = racine / "raw" / "acco" / "prefixes.json"
    tmp_reg = p.with_suffix(".tmp")
    tmp_reg.write_text(json.dumps(reg, indent=2, sort_keys=True, ensure_ascii=False), "utf-8")
    tmp_reg.replace(p)
    return rec


# ---------------------------------------------------------------------------
# Métadonnées d'un accord
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Theme:
    code: str
    libelle: str
    groupe: str


@dataclass(slots=True)
class Accord:
    """Les métadonnées d'un accord, telles que la DILA les publie.

    Les codes non documentés (`unite`, `signataires`) sont gardés bruts.
    Une date de fin sentinelle devient `None` et `fin_sentinelle` le dit.
    """

    id: str
    nature: str
    titre: str
    numero: str
    siret: Optional[str]
    unite: Optional[str]
    signataires: tuple[str, ...]
    idcc_brut: Optional[str]
    ape: Optional[str]
    secteur: Optional[str]
    raison_sociale: Optional[str]
    date_texte: Optional[date]
    date_depot: Optional[date]
    date_effet: Optional[date]
    date_fin: Optional[date]
    fin_sentinelle: bool
    date_diffusion: Optional[date]
    date_maj: Optional[date]
    themes: tuple[Theme, ...]
    syndicats: tuple[str, ...]
    conforme: Optional[bool]
    document: Optional[str]
    ancien_id: Optional[str]
    n_adresses: int
    anomalies: list[str] = field(default_factory=list)

    @property
    def siren(self) -> Optional[str]:
        return self.siret[:9] if self.siret and len(self.siret) >= 9 else None

    @property
    def idcc(self) -> Optional[str]:
        return normaliser_idcc(self.idcc_brut)


def normaliser_idcc(brut: Optional[str]) -> Optional[str]:
    """`'0016'` et `'16'` désignent la même convention ; la base KALI stocke `'16'`."""
    if brut is None:
        return None
    s = brut.strip()
    if not s:
        return None
    return str(int(s)) if s.isdigit() else s


def _texte(el: Optional[ET.Element]) -> Optional[str]:
    if el is None or el.text is None:
        return None
    s = el.text.strip()
    return s or None


def _date(brut: Optional[str], champ: str, anomalies: list[str]) -> Optional[date]:
    """Date ISO ; la sentinelle hors de DATE_FIN (où elle est attendue) devient
    `None` et une anomalie, pas une date en l'an 2999."""
    if brut is None:
        return None
    if brut == SENTINELLE:
        anomalies.append(f"{champ} sentinelle")
        return None
    try:
        return date.fromisoformat(brut)
    except ValueError:
        anomalies.append(f"{champ} illisible : {brut!r}")
        return None


def lire_accord(xml: bytes) -> Accord:
    """Lit le XML de métadonnées d'un accord (`TEXTE_ACCO`)."""
    root = ET.fromstring(xml)
    meta = root.find("META/META_SPEC/META_ACCO")
    commun = root.find("META/META_COMMUN")
    if meta is None or commun is None:
        raise ValueError("pas un TEXTE_ACCO : META_ACCO ou META_COMMUN absent")
    g = lambda tag: _texte(meta.find(tag))  # noqa: E731
    anomalies: list[str] = []
    fin_brut = g("DATE_FIN")
    sentinelle = fin_brut == SENTINELLE
    conforme = g("CONFORME_VERSION_INTEGRALE")
    return Accord(
        id=_texte(commun.find("ID")) or "",
        nature=_texte(commun.find("NATURE")) or "",
        titre=g("TITRE_TXT") or "",
        numero=g("NUMERO") or "",
        siret=g("SIRET"),
        unite=g("CODE_UNITE_SIGNATAIRE"),
        signataires=tuple(s.text.strip() for s in meta.iter("SIGNATAIRE") if s.text and s.text.strip()),
        idcc_brut=g("CODE_IDCC"),
        ape=g("CODE_APE"),
        secteur=g("SECTEUR"),
        raison_sociale=g("RAISON_SOCIALE"),
        date_texte=_date(g("DATE_TEXTE"), "DATE_TEXTE", anomalies),
        date_depot=_date(g("DATE_DEPOT"), "DATE_DEPOT", anomalies),
        date_effet=_date(g("DATE_EFFET"), "DATE_EFFET", anomalies),
        date_fin=None if sentinelle else _date(fin_brut, "DATE_FIN", anomalies),
        fin_sentinelle=sentinelle,
        date_diffusion=_date(g("DATE_DIFFUSION"), "DATE_DIFFUSION", anomalies),
        date_maj=_date(g("DATE_MAJ"), "DATE_MAJ", anomalies),
        themes=tuple(
            Theme(_texte(t.find("CODE")) or "", _texte(t.find("LIBELLE")) or "", _texte(t.find("GROUPE")) or "")
            for t in meta.iter("THEME")
        ),
        syndicats=tuple(_texte(s.find("LIBELLE")) or "" for s in meta.iter("SYNDICAT")),
        conforme=None if conforme is None else conforme == "true",
        document=g("DOCUMENT_BUREAUTIQUE"),
        ancien_id=_texte(commun.find("ANCIEN_ID")),
        n_adresses=sum(1 for _ in meta.iter("ADRESSE_POSTALE")),
        anomalies=anomalies,
    )


def siret_valide(siret: Optional[str]) -> bool:
    """Clé de Luhn du SIRET ; La Poste (SIREN 356000000) suit la somme des chiffres modulo 5."""
    if not siret or len(siret) != 14 or not siret.isdigit():
        return False
    if siret.startswith("356000000"):
        return sum(int(c) for c in siret) % 5 == 0
    total = 0
    for i, c in enumerate(reversed(siret)):
        d = int(c)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


# ---------------------------------------------------------------------------
# Dates citées dans un titre : grammaire déterministe
# ---------------------------------------------------------------------------

_MOIS = {
    "janvier": 1, "janv": 1, "fevrier": 2, "fevr": 2, "fev": 2, "mars": 3, "avril": 4, "avr": 4,
    "mai": 5, "juin": 6, "juillet": 7, "juil": 7, "aout": 8, "septembre": 9, "sept": 9,
    "octobre": 10, "oct": 10, "novembre": 11, "nov": 11, "decembre": 12, "dec": 12,
}
_DATE_LETTRES = re.compile(
    r"\b(?P<j>1er|premier|\d{1,2})(?:er)?\s+(?P<m>" + "|".join(sorted(_MOIS, key=len, reverse=True))
    + r")\.?\s+(?P<a>(?:19|20)\d{2})\b"
)
_DATE_CHIFFRES = re.compile(r"\b(?P<j>\d{1,2})\s?[/.\-]\s?(?P<m>\d{1,2})\s?[/.\-]\s?(?P<a>(?:19|20)\d{2}|\d{2})\b")


def _sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def dates_citees(texte: str) -> list[date]:
    """Dates calendaires écrites dans un texte libre, dans l'ordre d'apparition.

    « 30 mai 2005 », « 1er JANVIER 2020 », « 12/03/2019 », « 12.03.19 ».
    Une date impossible (31 février) est ignorée.
    """
    s = _sans_accents(texte)
    trouvees: list[tuple[int, date]] = []
    for m in _DATE_LETTRES.finditer(s):
        j = 1 if m.group("j") in ("1er", "premier") else int(m.group("j"))
        try:
            trouvees.append((m.start(), date(int(m.group("a")), _MOIS[m.group("m")], j)))
        except ValueError:
            pass
    for m in _DATE_CHIFFRES.finditer(s):
        a = int(m.group("a"))
        if a < 100:
            a += 2000 if a <= 49 else 1900
        try:
            trouvees.append((m.start(), date(a, int(m.group("m")), int(m.group("j")))))
        except ValueError:
            pass
    return [d for _, d in sorted(trouvees)]


# ---------------------------------------------------------------------------
# Rattachement des avenants à leur accord de base
# ---------------------------------------------------------------------------


#: Mots qui ne distinguent pas un accord d'un autre de la même entreprise.
_MOTS_VIDES = frozenset(
    "accord accords avenant avenants relatif relative relatifs relatives portant entreprise collectif "
    "collective sein societe dans cadre pour avec date signe signee conclu numero revision revise "
    "modifiant modification initial initialement entre leur leurs cette celui".split()
) | frozenset(_MOIS)


def mots_titre(titre: str) -> frozenset[str]:
    """Mots porteurs d'un titre : sans accents, quatre lettres au moins, ni chiffres ni mois."""
    return frozenset(w for w in re.findall(r"[a-z]{4,}", _sans_accents(titre)) if w not in _MOTS_VIDES)


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


class Index:
    """Index des accords du fonds par (SIRET, date de signature) et (SIREN, date)."""

    def __init__(self, accords: dict[str, Accord]) -> None:
        self.accords = accords
        self.par_siret: dict[tuple[str, date], list[str]] = defaultdict(list)
        self.par_siren: dict[tuple[str, date], list[str]] = defaultdict(list)
        self.dates_accords_siren: dict[str, list[date]] = defaultdict(list)
        for a in accords.values():
            if a.date_texte is None:
                continue
            if a.siret:
                self.par_siret[(a.siret, a.date_texte)].append(a.id)
            if a.siren:
                self.par_siren[(a.siren, a.date_texte)].append(a.id)
                if a.nature == "ACCORD":
                    self.dates_accords_siren[a.siren].append(a.date_texte)
        for v in self.dates_accords_siren.values():
            v.sort()

    def accords_anterieurs(self, siren: str, avant: date) -> int:
        return bisect.bisect_left(self.dates_accords_siren.get(siren, []), avant)


#: Issues du rattachement, de la plus sûre à la plus pauvre.
ISSUES = (
    "date_citee_trouvee_meme_siret",
    "date_citee_trouvee_meme_siren",
    "date_citee_departagee_par_titre",
    "date_citee_plusieurs_candidats",
    "date_citee_anterieure_au_fonds",
    "date_citee_introuvable",
    "sans_date_aucun_accord_anterieur",
    "sans_date_un_accord_anterieur",
    "sans_date_plusieurs_accords_anterieurs",
)


def rattacher(av: Accord, index: Index, texte: Optional[str] = None) -> tuple[str, Optional[str]]:
    """Cherche l'accord de base d'un avenant, sans rien deviner.

    Les dates citées par le titre (ou, à défaut, par `texte`, le début du
    texte intégral) sont confrontées aux accords du même SIRET, puis du même
    SIREN, signés ce jour-là. Une date postérieure à la signature de l'avenant
    ou égale à elle ne désigne pas sa base : elle est écartée.

    Plusieurs accords signés le jour cité (une entreprise en signe souvent
    plusieurs à la même séance) : on retient celui dont le titre partage le
    plus de mots porteurs avec celui de l'avenant, s'il est seul en tête et
    en partage au moins un sur cinq ; sinon, on ne tranche pas.

    Sans date, on ne rattache pas ; on compte seulement les accords
    antérieurs de l'entreprise, ce qui borne ce qu'un appariement par titre
    pourrait espérer.
    """
    cand = [d for d in dates_citees(av.titre) if av.date_texte is None or d < av.date_texte]
    if not cand and texte:
        cand = [d for d in dates_citees(texte) if av.date_texte is None or d < av.date_texte]
    if cand:
        for cle, idx, issue in ((av.siret, index.par_siret, "date_citee_trouvee_meme_siret"),
                                (av.siren, index.par_siren, "date_citee_trouvee_meme_siren")):
            if not cle:
                continue
            ids = {i for d in cand for i in idx.get((cle, d), ()) if i != av.id}
            if len(ids) == 1:
                return issue, ids.pop()
            if len(ids) > 1:
                mots = mots_titre(av.titre)
                scores = sorted(((_jaccard(mots, mots_titre(index.accords[i].titre)), i) for i in ids), reverse=True)
                if scores[0][0] >= 0.2 and scores[0][0] > scores[1][0]:
                    return "date_citee_departagee_par_titre", scores[0][1]
                return "date_citee_plusieurs_candidats", None
        if all(d < DEBUT_FONDS for d in cand):
            return "date_citee_anterieure_au_fonds", None
        return "date_citee_introuvable", None
    n = index.accords_anterieurs(av.siren, av.date_texte) if av.siren and av.date_texte else 0
    if n == 0:
        return "sans_date_aucun_accord_anterieur", None
    return ("sans_date_un_accord_anterieur" if n == 1 else "sans_date_plusieurs_accords_anterieurs"), None


# ---------------------------------------------------------------------------
# Base KALI, lecture seule stricte
# ---------------------------------------------------------------------------


def idcc_kali(db: Path | str = DEFAULT_DB) -> dict[str, set[str]]:
    """IDCC des conteneurs KALI en base, avec leurs états. Lecture seule stricte."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        out: dict[str, set[str]] = defaultdict(set)
        for idcc, etat in con.execute(
            "SELECT idcc, state FROM nodes WHERE kind = 'conteneur' AND idcc IS NOT NULL"
        ):
            out[normaliser_idcc(idcc) or idcc].add(etat)
        return dict(out)
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Texte intégral : docx et odt, bibliothèque standard
# ---------------------------------------------------------------------------

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_ODT_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


_EXT_IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".emf", ".wmf", ".svg")
_ODT_PARAS = (_ODT_TEXT + "p", _ODT_TEXT + "h")
_ODT_BLANCS = (_ODT_TEXT + "s", _ODT_TEXT + "tab", _ODT_TEXT + "line-break")


def _texte_odt(para: ET.Element) -> str:
    """Texte d'un paragraphe odt. Les espaces y sont souvent des éléments
    (`text:s`, `text:tab`) que `itertext` ignorerait, collant les mots ; un
    paragraphe imbriqué (zone de texte) est lu pour lui-même, pas ici."""
    morceaux: list[str] = []

    def visite(el: ET.Element) -> None:
        if el.text:
            morceaux.append(el.text)
        for enfant in el:
            if enfant.tag in _ODT_BLANCS:
                n = enfant.get(_ODT_TEXT + "c", "1") if enfant.tag == _ODT_TEXT + "s" else "1"
                morceaux.append(" " * (int(n) if n.isdigit() else 1))
            elif enfant.tag not in _ODT_PARAS:
                visite(enfant)
            if enfant.tail:
                morceaux.append(enfant.tail)

    visite(para)
    return "".join(morceaux)


def texte_bureautique(nom: str, donnees: bytes) -> tuple[str, bool]:
    """Texte brut d'un docx ou d'un odt, un paragraphe par ligne, et la
    présence d'images incorporées (logo, signature scannée, ou scan entier
    glissé dans le document). Un odt produit par Word range ses images sous
    ``media/``, pas sous ``Pictures/`` : on les reconnaît à l'extension."""
    with zipfile.ZipFile(io.BytesIO(donnees)) as z:
        images = any(n.lower().endswith(_EXT_IMAGES) for n in z.namelist())
        if nom.lower().endswith(".odt"):
            root = ET.fromstring(z.read("content.xml"))
            paras = [_texte_odt(p) for p in root.iter() if p.tag in _ODT_PARAS]
        else:
            root = ET.fromstring(z.read("word/document.xml"))
            paras = []
            for p in root.iter(_W + "p"):
                morceaux = []
                for el in p.iter():
                    if el.tag == _W + "t" and el.text:
                        morceaux.append(el.text)
                    elif el.tag in (_W + "tab", _W + "br"):
                        morceaux.append(" ")
                paras.append("".join(morceaux))
    return "\n".join(p for p in paras if p.strip()), images


_DC = "{http://purl.org/dc/elements/1.1/}"
_CHAMPS_AUTEUR = (
    _DC + "creator",
    "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}lastModifiedBy",
    "{urn:oasis:names:tc:opendocument:xmlns:meta:1.0}initial-creator",
)


def auteur_renseigne(donnees: bytes) -> bool:
    """Les propriétés du fichier (``docProps/core.xml``, ``meta.xml``) nomment-elles
    un auteur ? L'anonymisation porte sur le texte, pas sur ces propriétés :
    une ingestion ne doit jamais les lire."""
    with zipfile.ZipFile(io.BytesIO(donnees)) as z:
        for part in ("docProps/core.xml", "meta.xml"):
            if part in z.namelist():
                root = ET.fromstring(z.read(part))
                return any((el.text or "").strip() for el in root.iter() if el.tag in _CHAMPS_AUTEUR)
    return False


_W_AUTEUR = re.compile(rb'w:author="[^"]+"')


def suivi_modifications(donnees: bytes) -> bool:
    """Un docx garde-t-il des modifications suivies ou des commentaires signés
    (attribut ``w:author``) ? Autre fuite de noms que l'anonymisation du texte
    ne couvre pas."""
    with zipfile.ZipFile(io.BytesIO(donnees)) as z:
        return any(_W_AUTEUR.search(z.read(n)) for n in ("word/document.xml", "word/comments.xml")
                   if n in z.namelist())


_ARTICLE = re.compile(r"^\s*(?:article|art\.)\s+(?:\d+|premier|1er|[ivxlc]+)\b", re.I | re.M)
#: Civilité suivie d'un mot à majuscule initiale qui n'est pas une occultation
#: (« M. XXX ») : borne haute du nombre de documents qui nomment une personne.
_CIVILITE_NOM = re.compile(r"\b(?:M\.|Mme|Mlle|Monsieur|Madame|Mademoiselle)\s+(?![Xx]+\b)[A-ZÀ-Ý][A-Za-zÀ-ÿ'\-]+")
_OCCULTATION = re.compile(r"X{3,}|\*{3,}|\[\s*\.\.\.\s*\]|\[…\]|anonymis", re.I)

#: Familles de mots qui décrivent qui a signé ou à quel périmètre. Elles ne
#: décodent pas les codes à elles seules : on mesure leur co-occurrence.
FAMILLES_SIGNATAIRES = {
    "delegue_syndical": re.compile(r"d[ée]l[ée]gu[ée]s?\s+syndica", re.I),
    "cse_elus": re.compile(r"comit[ée] social et [ée]conomique|\bCSE\b|membres? (?:titulaires? )?(?:élus?|de la délégation)", re.I),
    "salarie_mandate": re.compile(r"mandat[ée]", re.I),
    "ratification": re.compile(r"ratifi|deux[\s-]tiers|2/3|r[ée]f[ée]rendum|consultation (?:des|du) (?:salari|personnel)", re.I),
}
FAMILLES_UNITES = {
    "groupe": re.compile(r"\bgroupe\b", re.I),
    "ues": re.compile(r"\bU\.?E\.?S\b|unit[ée] [ée]conomique et sociale", re.I),
    "etablissement": re.compile(r"[ée]tablissement", re.I),
    "inter_entreprises": re.compile(r"inter[\s-]?entreprises?", re.I),
}


@dataclass(slots=True)
class MesureTexte:
    nom: str
    extension: str
    octets: int
    caracteres: int
    mots: int
    images: bool
    articles: int
    civilite_nom: int
    occultation: bool
    auteur: bool = False
    suivi: bool = False
    erreur: Optional[str] = None


def mesurer_texte(nom: str, donnees: bytes) -> tuple[MesureTexte, str]:
    ext = nom.rsplit(".", 1)[-1].lower()
    try:
        texte, images = texte_bureautique(nom, donnees)
        auteur = auteur_renseigne(donnees)
        suivi = suivi_modifications(donnees)
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        return MesureTexte(nom, ext, len(donnees), 0, 0, False, 0, 0, False,
                           erreur=f"{type(e).__name__}: {e}"), ""
    return MesureTexte(
        nom=nom, extension=ext, octets=len(donnees), caracteres=len(texte), mots=len(texte.split()),
        images=images, articles=len(_ARTICLE.findall(texte)),
        civilite_nom=len(_CIVILITE_NOM.findall(texte)), occultation=bool(_OCCULTATION.search(texte)),
        auteur=auteur, suivi=suivi,
    ), texte


# ---------------------------------------------------------------------------
# Sources locales et chargement
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Source:
    nom: str          # nom de l'archive publiée
    chemin: Path      # archive complète ou préfixe
    complete: bool    # True : texte intégral disponible
    stamp: str


def sources_locales(racine: Path = DEFAULT_DATA_ROOT) -> list[Source]:
    """Archives ACCO présentes : complètes (ledger) et préfixes XML, dans l'ordre
    de rejeu. Une archive complète l'emporte sur son préfixe."""
    mirror = Mirror(racine)
    out: dict[str, Source] = {}
    for nom, rec in registre_prefixes(racine).items():
        p = chemin_prefixe(racine, nom)
        if p.exists() and rec.get("complet"):
            out[nom] = Source(nom, p, False, nom.split("_")[-1].split(".")[0])
    for arc in mirror.archives(ACCO):  # type: ignore[arg-type]
        p = mirror.local_path(arc)
        if p.exists():
            out[arc.name] = Source(arc.name, p, True, arc.stamp.strftime("%Y%m%d-%H%M%S"))
    # un global précède les deltas du même jour
    return sorted(out.values(), key=lambda s: (s.stamp[:8], 0 if "global" in s.nom else 1, s.stamp))


def archives_locales(racine: Path = DEFAULT_DATA_ROOT) -> list[Archive]:
    """Les archives ACCO lisibles localement, dans l'ordre de rejeu de `build` (DATA-12).

    Une archive se lit entière (registre `ledger.json`) ou par son préfixe XML
    (`prefixes.json`, complet : il va jusqu'au premier fichier bureautique) ;
    l'archive entière l'emporte. L'`Archive` rendue est l'archive **publiée**
    (nom, horodatage, URL) : la provenance d'un accord désigne le fichier XML
    dans l'archive de la DILA, et son SHA-256 est le même quel que soit le
    support lu, le préfixe étant les premiers octets exacts de l'archive.
    """
    out: dict[str, Archive] = {}
    for nom, rec in registre_prefixes(racine).items():
        if rec.get("complet") and chemin_prefixe(racine, nom).exists():
            stamp = datetime.strptime(nom.rsplit("_", 1)[-1].split(".")[0], "%Y%m%d-%H%M%S")
            out[nom] = Archive(fond=ACCO, name=nom, kind="global" if "_global_" in nom else "delta",
                               stamp=stamp, url=rec["url"])
    mirror = Mirror(racine)
    for arc in mirror.archives(ACCO):
        if mirror.local_path(arc).exists():
            out[arc.name] = arc
    return sorted(out.values(), key=Archive.sort_key)


def membres_metadonnees(racine: Path, arc: Archive) -> Iterator[tuple[str, bytes]]:
    """Les XML de métadonnées d'une archive ACCO, et ses listes de suppression.

    Aucun fichier bureautique n'est jamais rendu, ni ouvert : ni le texte des
    accords, ni les propriétés des fichiers, qui nomment leurs auteurs. Une
    archive entière est parcourue jusqu'au bout, pour une liste de suppression
    (`.dat`) qui suivrait les documents (aucune dans les deltas lus en entier,
    §7.1 de `docs/03`) ; un préfixe s'arrête au premier fichier bureautique,
    où ses octets s'arrêtent aussi.
    """
    entiere = Mirror(racine).local_path(arc)
    complete = entiere.exists()
    chemin = entiere if complete else chemin_prefixe(racine, arc.name)
    if not chemin.exists():
        raise FileNotFoundError(f"archive ACCO absente, ni entière ni en préfixe : {arc.name}")
    with chemin.open("rb") as fh, tarfile.open(fileobj=fh, mode="r|gz") as tf:
        while (m := tf.next()) is not None:
            # Sans cette liste, `TarFile` garderait les 404 355 en-têtes de
            # l'instantané en mémoire (même précaution que `Mirror.iter_members`).
            tf.members = []
            if not m.isfile():
                continue
            if _est_bureautique(m.name):
                if complete:
                    continue
                return
            if m.name.endswith((".xml", ".dat")):
                f = tf.extractfile(m)
                if f is not None:
                    yield m.name, f.read()


def charger(sources: Iterable[Source], *, limit: Optional[int] = None) -> tuple[dict[str, Accord], dict]:
    """Lit les métadonnées de toutes les sources ; la dernière version d'un ID l'emporte."""
    accords: dict[str, Accord] = {}
    info: dict = {"par_source": {}, "erreurs": []}
    for s in sources:
        n = 0
        for nom, xml in iter_xml(s.chemin):
            try:
                a = lire_accord(xml)
            except (ET.ParseError, ValueError) as e:
                info["erreurs"].append((s.nom, nom, str(e)))
                continue
            accords[a.id] = a
            n += 1
            if limit is not None and n >= limit:
                break
        info["par_source"][s.nom] = n
    return accords, info


# ---------------------------------------------------------------------------
# Mesures de métadonnées
# ---------------------------------------------------------------------------


def _pct(n: int, d: int) -> str:
    return f"{100 * n / d:.1f} %" if d else "—"


def mesurer_metadonnees(accords: dict[str, Accord], kali: dict[str, set[str]]) -> dict:
    """Toutes les mesures de métadonnées, en un passage, plus le rattachement."""
    n = len(accords)
    c: dict[str, Counter] = defaultdict(Counter)
    idcc_hors_kali: Counter = Counter()
    durees: Counter = Counter()
    # Compteurs dont la valeur nulle est un résultat : on les affiche à zéro.
    c["incoherence"] = Counter({k: 0 for k in (
        "signature antérieure au 2017-09-01", "dépôt avant signature", "diffusion avant signature",
        "fin avant effet (intervalle inversé)", "fin égale à l'effet",
        "année aberrante (avant 1990 ou après 2100, hors sentinelle)", "DATE_EFFET sentinelle")})
    for a in accords.values():
        c["nature"][a.nature] += 1
        famille = ("aucun" if not a.signataires else "9x" if all(s.startswith("9") for s in a.signataires)
                   else "0x-1x" if not any(s.startswith("9") for s in a.signataires) else "mixte")
        c["nomenclature_signataires"][(a.date_diffusion.year if a.date_diffusion else None, famille)] += 1
        c["annee_signature"][a.date_texte.year if a.date_texte else None] += 1
        c["annee_depot"][a.date_depot.year if a.date_depot else None] += 1
        c["annee_diffusion"][a.date_diffusion.year if a.date_diffusion else None] += 1
        c["unite"][a.unite] += 1
        c["signataires"]["+".join(a.signataires) or None] += 1
        c["conforme"][a.conforme] += 1
        c["extension"][(a.document or "").rsplit(".", 1)[-1].lower() or None] += 1
        c["ancien_id"][a.ancien_id is not None] += 1
        c["adresse"][a.n_adresses > 0] += 1
        c["n_themes"][min(len(a.themes), 5)] += 1
        for t in a.themes:
            c["theme"][(t.code, t.libelle)] += 1
            c["theme_du_groupe_" + t.groupe][t.libelle] += 1
        for g in {t.groupe for t in a.themes}:
            c["groupe"][g] += 1
        for s in a.syndicats:
            c["syndicat"][s] += 1
        c["siret"]["absent" if not a.siret else ("valide" if siret_valide(a.siret) else "invalide")] += 1
        for an in a.anomalies:
            c["incoherence"][an.split(" :")[0]] += 1
        if any(d is not None and not 1990 <= d.year <= 2100 for d in (
                a.date_texte, a.date_depot, a.date_effet, a.date_fin, a.date_diffusion, a.date_maj)):
            c["incoherence"]["année aberrante (avant 1990 ou après 2100, hors sentinelle)"] += 1
        # IDCC
        idcc = a.idcc
        if idcc is None:
            c["idcc"]["absent"] += 1
        elif idcc in kali:
            c["idcc"]["dans_kali"] += 1
            if any(e.startswith("VIGUEUR") for e in kali[idcc]):
                c["idcc"]["dans_kali_en_vigueur"] += 1
        else:
            c["idcc"]["hors_kali"] += 1
            idcc_hors_kali[idcc] += 1
        # Dates : présence, sentinelle, incohérences
        for champ in ("date_texte", "date_depot", "date_effet", "date_diffusion", "date_maj"):
            c["date_presente"][champ] += getattr(a, champ) is not None
        c["date_presente"]["date_fin"] += a.date_fin is not None
        c["fin"]["sentinelle (durée indéterminée)" if a.fin_sentinelle
                 else ("datée" if a.date_fin else "absente")] += 1
        if a.date_texte and a.date_texte < DEBUT_FONDS:
            c["incoherence"]["signature antérieure au 2017-09-01"] += 1
        if a.date_texte and a.date_depot and a.date_depot < a.date_texte:
            c["incoherence"]["dépôt avant signature"] += 1
        if a.date_texte and a.date_effet:
            # Un effet antérieur à la signature est licite (rétroactivité) : ce
            # n'est pas une incohérence, mais une datation à ne pas confondre.
            c["effet_vs_signature"]["effet avant signature" if a.date_effet < a.date_texte
                                    else "effet le jour de la signature" if a.date_effet == a.date_texte
                                    else "effet après signature"] += 1
        if a.date_effet and a.date_fin and a.date_fin < a.date_effet:
            c["incoherence"]["fin avant effet (intervalle inversé)"] += 1
        if a.date_effet and a.date_fin and a.date_fin == a.date_effet:
            c["incoherence"]["fin égale à l'effet"] += 1
        if a.date_texte and a.date_diffusion and a.date_diffusion < a.date_texte:
            c["incoherence"]["diffusion avant signature"] += 1
        if a.date_effet and a.date_fin:
            ans = (a.date_fin - a.date_effet).days / 365.25
            durees["< 1 an" if ans < 1 else "1 à 3 ans" if ans <= 3 else "3 à 5 ans" if ans <= 5 else "> 5 ans"] += 1
        if a.date_texte and a.date_depot:
            j = (a.date_depot - a.date_texte).days
            c["delai_depot"]["≤ 30 j" if j <= 30 else "31 à 90 j" if j <= 90 else "91 à 365 j" if j <= 365 else "> 1 an"] += 1
        if a.date_depot and a.date_diffusion:
            j = (a.date_diffusion - a.date_depot).days
            c["delai_diffusion"]["≤ 30 j" if j <= 30 else "31 à 90 j" if j <= 90 else "91 à 365 j" if j <= 365 else "> 1 an"] += 1

    # Concentration : accords par entreprise
    par_siren = Counter(a.siren for a in accords.values() if a.siren)
    c["accords_par_siren"] = Counter(
        "1" if k == 1 else "2 à 5" if k <= 5 else "6 à 20" if k <= 20 else "> 20" for k in par_siren.values()
    )

    # Rattachement des avenants
    index = Index(accords)
    ratt: Counter = Counter({k: 0 for k in ISSUES})
    nat_base: Counter = Counter()
    for a in accords.values():
        if a.nature != "AVENANT":
            continue
        issue, base = rattacher(a, index)
        ratt[issue] += 1
        if base:
            b = accords[base]
            nat_base[b.nature] += 1
            # Ce que les paires disent de la datation : une base « finie » que
            # l'on modifie encore, ou qui a changé de branche entre-temps.
            c["paires"]["paires rattachées"] += 1
            c["paires"]["base à durée déterminée"] += b.date_fin is not None
            c["paires"]["avenant signé après la fin de sa base"] += bool(
                b.date_fin and a.date_texte and a.date_texte > b.date_fin)
            c["paires"]["IDCC différent de celui de la base"] += bool(a.idcc and b.idcc and a.idcc != b.idcc)

    return {
        "n": n,
        "compteurs": c,
        "idcc_hors_kali": idcc_hors_kali,
        "idcc_distincts": len({a.idcc for a in accords.values() if a.idcc}),
        "siren_distincts": len(par_siren),
        "siret_distincts": len({a.siret for a in accords.values() if a.siret}),
        "durees": durees,
        "rattachement": ratt,
        "nature_base": nat_base,
    }


def _table(titre: str, compteur: Counter, total: int, *, top: Optional[int] = None,
           trier_cle: bool = False, ordre: Optional[tuple] = None) -> str:
    if ordre is not None:
        items = [(k, compteur.get(k, 0)) for k in ordre]
    elif trier_cle:
        items = sorted(compteur.items(), key=lambda kv: str(kv[0]))
    else:
        items = compteur.most_common(top)
    lignes = [f"\n{titre}\n", "| valeur | n | part |", "|---|---:|---:|"]
    for k, v in items[: top or None]:
        lignes.append(f"| {k} | {v} | {_pct(v, total)} |")
    return "\n".join(lignes)


def rapport_metadonnees(m: dict, info: dict) -> str:
    n, c = m["n"], m["compteurs"]
    out = [f"# Relevé ACCO, métadonnées — {n} accords distincts"]
    out.append("\nSources : " + ", ".join(f"{k} ({v} XML)" for k, v in info["par_source"].items()))
    if info["erreurs"]:
        out.append(f"\nXML illisibles : {len(info['erreurs'])}")
    out.append(_table("Nature", c["nature"], n))
    out.append(_table("Année de signature (DATE_TEXTE)", c["annee_signature"], n, trier_cle=True))
    out.append(_table("Année de dépôt (DATE_DEPOT)", c["annee_depot"], n, trier_cle=True))
    out.append(_table("Année de diffusion (DATE_DIFFUSION)", c["annee_diffusion"], n, trier_cle=True))
    out.append(_table("Dates présentes", c["date_presente"], n))
    out.append(_table("Date de fin", c["fin"], n))
    datees = sum(m["durees"].values())
    out.append(_table(f"Durée des accords à durée déterminée ({datees})", m["durees"], datees))
    out.append(_table("Effet et signature", c["effet_vs_signature"], n))
    out.append(_table("Incohérences de dates (à consigner en anomalie, non corrigées)", c["incoherence"], n))
    out.append(_table("Délai signature → dépôt", c["delai_depot"], n))
    out.append(_table("Délai dépôt → diffusion", c["delai_diffusion"], n))
    out.append(_table("IDCC", c["idcc"], n))
    out.append(f"\nIDCC distincts : {m['idcc_distincts']} ; "
               f"hors KALI les plus fréquents : {m['idcc_hors_kali'].most_common(12)}")
    out.append(_table("SIRET", c["siret"], n))
    out.append(f"\nSIREN distincts : {m['siren_distincts']} ; SIRET distincts : {m['siret_distincts']}")
    out.append(_table("Accords par entreprise (SIREN)", c["accords_par_siren"], m["siren_distincts"]))
    out.append(_table("Unité signataire (CODE_UNITE_SIGNATAIRE, non documenté)", c["unite"], n))
    out.append(_table("Signataires (SIGNATAIRE, non documenté)", c["signataires"], n, top=12))
    out.append(_table("Nomenclature des codes signataires, par année de diffusion",
                      c["nomenclature_signataires"], n, trier_cle=True))
    out.append(_table("Version intégrale conforme (CONFORME_VERSION_INTEGRALE)", c["conforme"], n))
    out.append(_table("Format du texte intégral (DOCUMENT_BUREAUTIQUE)", c["extension"], n))
    out.append(_table("Nombre de thèmes (5 = 5 ou plus)", c["n_themes"], n, trier_cle=True))
    groupes = Counter({f"{g} ({c['theme_du_groupe_' + g].most_common(1)[0][0][:45]}…)": v
                       for g, v in c["groupe"].items()})
    out.append(_table("Groupes de thèmes (accords portant au moins un thème du groupe ; "
                      "entre parenthèses, son thème le plus fréquent)", groupes, n, trier_cle=True))
    out.append(_table("Thèmes les plus fréquents", c["theme"], n, top=20))
    out.append(_table("Syndicats signataires (occurrences)", c["syndicat"], n, top=10))
    out.append(_table("Adresse postale présente", c["adresse"], n))
    out.append(_table("ANCIEN_ID renseigné", c["ancien_id"], n))
    nav = c["nature"].get("AVENANT", 0)
    out.append(_table(f"Rattachement des avenants ({nav})", m["rattachement"], nav, ordre=ISSUES))
    out.append(f"\nNature de la base trouvée : {dict(m['nature_base'])}")
    out.append(_table("Paires avenant → base", c["paires"], c["paires"].get("paires rattachées", 0),
                      ordre=("paires rattachées", "base à durée déterminée",
                             "avenant signé après la fin de sa base", "IDCC différent de celui de la base")))
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Mesures de texte intégral (archives complètes seulement)
# ---------------------------------------------------------------------------


def documents_locaux(sources: list[Source], *, limit: Optional[int] = None) -> Iterator[tuple[str, bytes]]:
    """Fichiers bureautiques des archives complètes du miroir, `limit` au plus par archive."""
    for s in sources:
        if not s.complete:
            continue
        for k, doc in enumerate(iter_bureautique(s.chemin), 1):
            yield doc
            if limit is not None and k >= limit:
                break


def documents_distants(url: str, *, documents: int, timeout: int = 120) -> Iterator[tuple[str, bytes]]:
    """Les `documents` premiers fichiers bureautiques d'une archive distante,
    lus en flux, **sans rien écrire sur disque**.

    Dans l'instantané global, l'arborescence bureautique est rangée par date
    (`bureautique/AAAA/MM/JJ/`) : ces premiers documents sont les plus
    anciens du fonds (automne 2017). C'est un échantillon du stock ancien,
    pas du stock entier.
    """
    with urllib.request.urlopen(url, timeout=timeout) as resp, \
            tarfile.open(fileobj=resp, mode="r|gz") as tf:  # noqa: S310
        k = 0
        for m in tf:
            if not (m.isfile() and _est_bureautique(m.name)):
                continue
            f = tf.extractfile(m)
            if f is None:
                continue
            yield m.name, f.read()
            k += 1
            if k >= documents:
                return


def mesurer_textes(documents: Iterable[tuple[str, bytes]], accords: dict[str, Accord]) -> str:
    """Format du texte, décodage empirique des codes, rattachement par le texte."""
    par_doc = {a.document.lstrip("/"): a for a in accords.values() if a.document}
    index = Index(accords)
    mesures: list[MesureTexte] = []
    sig = defaultdict(Counter)   # code signataire -> familles trouvées
    uni = defaultdict(Counter)   # code unité -> familles trouvées (titre + raison sociale)
    uni_pre = defaultdict(Counter)  # code unité -> familles trouvées (1 500 premiers caractères)
    n_sig, n_uni = Counter(), Counter()
    ratt_titre, ratt_texte = Counter(), Counter()
    sans_meta = 0
    t0 = time.time()
    octets = 0
    chemins: list[str] = []
    for nom, donnees in documents:
        octets += len(donnees)
        mt, texte = mesurer_texte(nom, donnees)
        mesures.append(mt)
        cle = nom.split("/bureautique/", 1)[1]
        chemins.append(cle)
        a = par_doc.get(cle)
        if a is None:
            sans_meta += 1
            continue
        code = "+".join(a.signataires) or "—"
        n_sig[code] += 1
        for fam, rx in FAMILLES_SIGNATAIRES.items():
            sig[code][fam] += bool(rx.search(texte))
        u = a.unite or "—"
        n_uni[u] += 1
        for fam, rx in FAMILLES_UNITES.items():
            uni[u][fam] += bool(rx.search(f"{a.titre} {a.raison_sociale or ''}"))
            uni_pre[u][fam] += bool(rx.search(texte[:1500]))
        if a.nature == "AVENANT":
            ratt_titre[rattacher(a, index)[0]] += 1
            ratt_texte[rattacher(a, index, texte[:3000])[0]] += 1
    duree = max(time.time() - t0, 1e-6)
    n = len(mesures)
    ok = [m for m in mesures if m.erreur is None]

    def tranche(x: int) -> str:
        return ("< 200" if x < 200 else "200 à 2 000" if x < 2000 else "2 000 à 20 000" if x < 20000
                else "20 000 à 100 000" if x < 100000 else "≥ 100 000")

    out = [f"# Relevé ACCO, texte intégral — {n} documents ({octets / 1e6:.0f} Mo) en {duree:.0f} s"]
    out.append(f"\nDébit : {n / duree:.1f} documents/s ; documents sans XML correspondant : {sans_meta}")
    if chemins:
        out.append(f"\nChemins lus : du `{min(chemins)}` au `{max(chemins)}`")
    out.append(_table("Extension", Counter(m.extension for m in mesures), n))
    out.append(_table("Lecture", Counter("illisible" if m.erreur else "lu" for m in mesures), n))
    out.append(_table("Caractères de texte", Counter(tranche(m.caracteres) for m in ok), len(ok), trier_cle=True))
    car = sorted(m.caracteres for m in ok)
    if car:
        out.append(f"\nCaractères : médiane {car[len(car) // 2]}, 9e décile {car[9 * len(car) // 10]}, "
                   f"total {sum(car) / 1e6:.1f} M ; mots : total {sum(m.mots for m in ok) / 1e6:.2f} M")
    out.append(_table("Images incorporées", Counter(m.images for m in ok), len(ok)))
    out.append(_table("Moins de 200 caractères ET image (scan probable)",
                      Counter(m.caracteres < 200 and m.images for m in ok), len(ok)))
    out.append(_table("Intitulés « Article N » (segmentable par article si ≥ 2)",
                      Counter("0" if m.articles == 0 else "1" if m.articles == 1 else "≥ 2" for m in ok),
                      len(ok), trier_cle=True))
    out.append(_table("Civilité suivie d'un nom propre (indicateur de noms de personnes, borne haute)",
                      Counter(m.civilite_nom > 0 for m in ok), len(ok)))
    out.append(_table("Marque d'occultation ou d'anonymisation (XXX, ***, […], « anonymis »)",
                      Counter(m.occultation for m in ok), len(ok)))
    out.append(_table("Auteur nommé dans les propriétés du fichier (creator, lastModifiedBy, initial-creator)",
                      Counter(m.auteur for m in ok), len(ok)))
    out.append(_table("Modifications suivies ou commentaires signés (w:author, docx)",
                      Counter(m.suivi for m in ok), len(ok)))
    out.append("\n## Codes signataires et familles de mots dans le texte (part des documents)\n")
    fams = list(FAMILLES_SIGNATAIRES)
    out.append("| code | n | " + " | ".join(fams) + " |")
    out.append("|---|---:|" + "---:|" * len(fams))
    for code, k in n_sig.most_common():
        out.append(f"| {code} | {k} | " + " | ".join(_pct(sig[code][f], k) for f in fams) + " |")
    fams = list(FAMILLES_UNITES)
    for titre, compte in (("le titre et la raison sociale", uni), ("les 1 500 premiers caractères du texte", uni_pre)):
        out.append(f"\n## Codes d'unité et familles de mots dans {titre}\n")
        out.append("| code | n | " + " | ".join(fams) + " |")
        out.append("|---|---:|" + "---:|" * len(fams))
        for code, k in n_uni.most_common():
            out.append(f"| {code} | {k} | " + " | ".join(_pct(compte[code][f], k) for f in fams) + " |")
    nav = sum(ratt_titre.values())
    out.append(_table(f"Rattachement des avenants de ces archives, par le titre seul ({nav})",
                      ratt_titre, nav, ordre=ISSUES))
    out.append(_table(f"…puis par le titre, sinon les 3 000 premiers caractères du texte ({nav})",
                      ratt_texte, nav, ordre=ISSUES))
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Flux : ce qu'un delta apporte par rapport au stock
# ---------------------------------------------------------------------------

_CHAMPS_COMPARES = ("nature", "titre", "siret", "unite", "signataires", "idcc_brut", "date_texte", "date_depot",
                    "date_effet", "date_fin", "fin_sentinelle", "date_diffusion", "date_maj", "themes",
                    "syndicats", "conforme", "document", "raison_sociale", "ape")


def mesurer_flux(sources: list[Source]) -> str:
    """Pour chaque delta : accords nouveaux, republiés à l'identique, modifiés (et quels champs)."""
    vus: dict[str, Accord] = {}
    out = ["# Relevé ACCO, flux — ce que chaque archive apporte au stock qui la précède"]
    out.append("\n| archive | XML | nouveaux | déjà connus | dont identiques | dont modifiés | champs modifiés |")
    out.append("|---|---:|---:|---:|---:|---:|---|")
    for s in sources:
        nouveaux = connus = identiques = 0
        champs: Counter = Counter()
        k = 0
        for _, xml in iter_xml(s.chemin):
            a = lire_accord(xml)
            k += 1
            avant = vus.get(a.id)
            if avant is None:
                nouveaux += 1
            else:
                connus += 1
                diff = [ch for ch in _CHAMPS_COMPARES if getattr(avant, ch) != getattr(a, ch)]
                if diff:
                    champs.update(diff)
                else:
                    identiques += 1
            vus[a.id] = a
        out.append(f"| {s.nom} | {k} | {nouveaux} | {connus} | {identiques} | {connus - identiques} | "
                   f"{', '.join(f'{c} ({v})' for c, v in champs.most_common(6))} |")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Structure brute d'une archive
# ---------------------------------------------------------------------------


def structure(chemin: Path) -> str:
    """Arborescence et inventaire des éléments XML d'une archive ou d'un préfixe."""
    reps: Counter = Counter()
    exts: Counter = Counter()
    octets: Counter = Counter()
    balises: Counter = Counter()
    try:
        with chemin.open("rb") as fh, tarfile.open(fileobj=fh, mode="r|gz") as tf:
            for m in tf:
                if not m.isfile():
                    continue
                parties = m.name.split("/")
                i = parties.index("global") if "global" in parties else 0
                reps["/".join(parties[i + 1: i + 3])] += 1
                ext = parties[-1].rsplit(".", 1)[-1].lower()
                exts[ext] += 1
                octets[ext] += m.size
                if ext == "xml":
                    f = tf.extractfile(m)
                    if f is not None:
                        balises.update(el.tag for el in ET.fromstring(f.read()).iter())
    except (EOFError, tarfile.ReadError, zlib.error) as e:
        reps[f"(lecture interrompue : {type(e).__name__}, préfixe tronqué)"] += 1
    lignes = [f"# Structure de {chemin.name}", "\n| répertoire | fichiers |", "|---|---:|"]
    lignes += [f"| {k} | {v} |" for k, v in reps.most_common()]
    lignes += ["\n| extension | fichiers | Mo décompressés |", "|---|---:|---:|"]
    lignes += [f"| {k} | {v} | {octets[k] / 1e6:.1f} |" for k, v in exts.most_common()]
    lignes += ["\n| élément XML | occurrences |", "|---|---:|"]
    lignes += [f"| `{k}` | {v} |" for k, v in sorted(balises.items())]
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m juris.corpus.acco_releve", description=__doc__.split("\n")[0])
    ap.add_argument("--racine", type=Path, default=DEFAULT_DATA_ROOT)
    ap.add_argument("--db", type=Path, default=None, help="base KALI de référence, ouverte en lecture seule")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("lister", help="archives ACCO publiées par la DILA (réseau)")
    t = sub.add_parser("telecharger", help="télécharge des deltas complets (réseau, idempotent)")
    t.add_argument("noms", nargs="+")
    p = sub.add_parser("prefixe", help="préfixe XML d'une archive, global compris (réseau, idempotent)")
    p.add_argument("noms", nargs="+")
    p.add_argument("--plafond", type=int, default=500_000_000, help="octets lus au plus")
    st = sub.add_parser("structure", help="arborescence et éléments d'une archive locale")
    st.add_argument("chemin", type=Path)
    me = sub.add_parser("mesurer", help="mesures de métadonnées sur les sources locales")
    me.add_argument("--limit", type=int, default=None, help="XML lus au plus par source")
    me.add_argument("--deltas-seuls", action="store_true", help="ignorer l'instantané global")
    tx = sub.add_parser("texte", help="mesures de texte intégral sur les deltas complets")
    tx.add_argument("--limit", type=int, default=None, help="documents lus au plus par archive")
    tx.add_argument("--stock", type=int, default=None, metavar="N",
                    help="lire plutôt, en flux et sans rien écrire, les N premiers documents de "
                         "l'instantané global : les plus anciens du fonds (réseau)")
    sub.add_parser("flux", help="nouveaux et modifiés, archive par archive")
    args = ap.parse_args(argv)
    racine: Path = args.racine
    db = args.db or racine / "derived" / "juris.sqlite"

    if args.cmd == "lister":
        for a in list_remote(ACCO):  # type: ignore[arg-type]
            print(f"{a.kind:6} {a.stamp:%Y-%m-%d %H:%M}  {a.name}")
        return 0
    if args.cmd in ("telecharger", "prefixe"):
        distantes = {a.name: a for a in list_remote(ACCO)}  # type: ignore[arg-type]
        for nom in args.noms:
            arc = distantes[nom]
            if args.cmd == "telecharger":
                if arc.kind == "global":
                    print(f"refusé : {nom} est un instantané global (59 Go au 2026-11-08) ; "
                          f"utiliser `prefixe`", file=sys.stderr)
                    return 2
                print(Mirror(racine).fetch(arc))
            else:
                print(json.dumps(acquerir_prefixe(arc, racine, plafond=args.plafond), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "structure":
        print(structure(args.chemin))
        return 0

    sources = sources_locales(racine)
    if args.cmd == "flux":
        print(mesurer_flux(sources))
        return 0
    if args.cmd == "mesurer" and args.deltas_seuls:
        sources = [s for s in sources if "global" not in s.nom]
    accords, info = charger(sources, limit=args.limit if args.cmd == "mesurer" else None)
    if args.cmd == "mesurer":
        print(rapport_metadonnees(mesurer_metadonnees(accords, idcc_kali(db)), info))
        return 0
    if args.cmd == "texte":
        if args.stock:
            glob = [a for a in list_remote(ACCO) if a.kind == "global"][-1]  # type: ignore[arg-type]
            docs = documents_distants(glob.url, documents=args.stock)
        else:
            docs = documents_locaux(sources, limit=args.limit)
        print(mesurer_textes(docs, accords))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
