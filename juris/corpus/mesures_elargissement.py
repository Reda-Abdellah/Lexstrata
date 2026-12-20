"""Mesures d'élargissement (EVAL-04) : compteurs outre-mer et fait générateur fiscal.

Deux mesures **sans ingestion**, recommandées par l'étude `docs/07` (§6.3,
§6.4), chacune avec un indicateur fixé avant de mesurer :

1. **Compteurs « Lifou »** (Guide de légistique 2026, fiche 3.6.1,
   p. 472 à 476) : un article d'outre-mer rend un autre article applicable
   « dans sa rédaction résultant de la loi n° … du … ». Peut-on résoudre
   chaque entrée (article cité, texte cité) à **une seule rédaction** de
   l'article cité par les liens de modification de LEGI (`numtexte`, date
   de signature) ? Périmètre : Code monétaire et financier, Code général des
   collectivités territoriales. Indicateur : ≥ 90 % (sous 70 %, la dimension
   coûte plus qu'elle ne rapporte).
2. **Fait générateur fiscal** : dans les `NOTA` du CGI et de ses annexes qui
   portent un motif fiscal (les quatre bornes lexicales de `MOTIFS_NOTA`,
   fixées par l'étude : exercices, « au titre de », opérations et cessions,
   contrats), une grammaire déterministe tire-t-elle un fait (exercice,
   imposition, opération, contrat) et une date ? Indicateur : ≥ 95 %.

**Lecture.** Les archives LEGI du miroir sont lues en flux
(`Mirror.iter_members`), sans extraction ni base, dans l'ordre de rejeu de
`legi_inventaire` : les deltas d'abord (dernier état de chaque chemin, listes
de suppression), puis l'instantané en sautant ce qu'ils remplacent. Seules
les rédactions d'articles des codes sont lues : celles des codes mesurés
avec leur texte, leurs tableaux et leur `NOTA` ; celles des autres codes
réduites à leur numéro, leurs dates et leurs liens d'historique, pour
résoudre un compteur qui cite un autre code.

**Ce qui n'est pas fait.** Rien n'est écrit en base ; aucune règle juridique
n'est appliquée au-delà de la lecture des mentions. Une entrée non résolue
reçoit une cause ; elle n'est jamais « corrigée ».

Usage ::

    python -m juris.corpus.mesures_elargissement collecter --cache /tmp/redactions.jsonl.gz
    python -m juris.corpus.mesures_elargissement compteurs --cache /tmp/redactions.jsonl.gz
    python -m juris.corpus.mesures_elargissement fait-generateur --cache /tmp/redactions.jsonl.gz

Résultats et lecture : §10 de `docs/07_generalisation.md`.
"""
from __future__ import annotations

import argparse
import collections
import dataclasses
import gzip
import json
import random
import re
import sys
import time
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Optional
from xml.etree import ElementTree as ET

from ..cookbook.stages.stage2_extension import MOIS
from ..schemas.common import Fond
from .dila import Archive, Mirror
from .legi_inventaire import (
    DATE_REF,
    RE_DATE_DECRET,
    RE_OM,
    MOTIFS_NOTA,
    Chemin,
    _en_vigueur,
    _suppressions,
    classer,
    repertoire_texte,
)

#: Codes des deux mesures (identifiants `LEGITEXT`, lus dans `texte/version`).
CMF = "LEGITEXT000006072026"        # Code monétaire et financier
CGCT = "LEGITEXT000006070633"       # Code général des collectivités territoriales
CGI = "LEGITEXT000006069577"        # Code général des impôts, CGI.
CGI_ANNEXES = (
    "LEGITEXT000006069568",          # Code général des impôts, annexe I
    "LEGITEXT000006069569",          # Code général des impôts, annexe II
    "LEGITEXT000006069574",          # Code général des impôts, annexe III
    "LEGITEXT000006069576",          # Code général des impôts, annexe IV
)
CODES_COMPTEURS = (CMF, CGCT)
CODES_FISCAUX = (CGI, *CGI_ANNEXES)

_SENTINELLE = "2999-01-01"

# ---------------------------------------------------------------------------
# Lecture d'une rédaction d'article
# ---------------------------------------------------------------------------

#: Liens qui disent d'où vient une rédaction ou ce qui l'a fait sortir de
#: vigueur. Les citations, concordances et liens d'application n'en sont pas.
TYPES_HISTORIQUE = frozenset({
    "CREE", "CREATION", "MODIFIE", "MODIFICATION", "TXT_SOURCE", "ANNULATION", "ABROGE", "ABROGATION",
    "TRANSFERE", "TRANSFERT", "DEPLACE", "DISJOINT", "CODIFICATION", "RECTIFICATION", "ANNULE", "PEREMPTION",
    "RATIFIE",
})


def _txt(el: Optional[ET.Element]) -> Optional[str]:
    if el is None or el.text is None:
        return None
    v = " ".join(el.text.split())
    return v or None


_BLOCS = {"p", "div", "tr", "li", "br", "h1", "h2", "h3", "h4", "ul", "ol", "blockquote"}


def _plat(el: ET.Element, *, sans_tableaux: bool, cellules: bool = True) -> str:
    """Texte d'un bloc HTML-dans-XML, lignes gardées.

    `sans_tableaux` : les tableaux sont omis (ils sont lus par `grilles`) ;
    `cellules` : les cellules d'une ligne de tableau sont séparées par « ¦ ».
    """
    parts: list[str] = []

    def walk(node: ET.Element) -> None:
        tag = node.tag.lower()
        if sans_tableaux and tag == "table":
            parts.append("\n")
            return
        bloc = tag in _BLOCS
        if bloc:
            parts.append("\n")
        if node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
            if child.tail:
                parts.append(child.tail)
        if cellules and tag in ("td", "th"):
            parts.append(" ¦ ")
        if bloc:
            parts.append("\n")

    walk(el)
    # NFC : 13 rédactions du CGI écrivent « à » en deux caractères (a + accent combinant),
    # que les grammaires ne liraient pas.
    texte = unicodedata.normalize("NFC", "".join(parts))
    lignes = (" ".join(l.split()) for l in texte.splitlines())
    return "\n".join(l for l in lignes if l)


def grilles(el: Optional[ET.Element]) -> list[list[list[str]]]:
    """Tableaux d'un bloc, en grilles : `rowspan` et `colspan` dépliés.

    Un compteur en tableau (« dispositions applicables » / « dans leur
    rédaction résultant de ») fusionne souvent la cellule de droite sur
    plusieurs lignes : sans dépliage, ces lignes perdraient leur texte cité.
    """
    if el is None:
        return []
    out: list[list[list[str]]] = []
    for table in el.iter():
        if table.tag.lower() != "table":
            continue
        grille: list[list[str]] = []
        report: dict[tuple[int, int], str] = {}     # (ligne, colonne) → texte d'une cellule fusionnée
        r = 0
        for tr in table.iter():
            if tr.tag.lower() != "tr":
                continue
            ligne: list[str] = []
            c = 0
            for cell in tr:
                if cell.tag.lower() not in ("td", "th"):
                    continue
                while (r, c) in report:
                    ligne.append(report.pop((r, c)))
                    c += 1
                # Les paragraphes d'une cellule sont gardés : une ligne de
                # tableau peut apparier, paragraphe à paragraphe, plusieurs
                # articles à plusieurs textes cités.
                texte = _plat(cell, sans_tableaux=False, cellules=False)
                try:
                    rs = max(int(cell.get("rowspan") or 1), 1)
                    cs = max(int(cell.get("colspan") or 1), 1)
                except ValueError:
                    rs = cs = 1
                for dc in range(cs):
                    ligne.append(texte)
                    for dr in range(1, rs):
                        report[(r + dr, c + dc)] = texte
                c += cs
            while (r, c) in report:
                ligne.append(report.pop((r, c)))
                c += 1
            grille.append(ligne)
            r += 1
        if grille:
            out.append(grille)
    return out


def lire_redaction(raw: bytes, *, complet: bool) -> Optional[dict[str, Any]]:
    """Fiche d'une rédaction d'article. `complet` : avec texte, tableaux et `NOTA`.

    Les liens gardés sont ceux de `TYPES_HISTORIQUE`, sous la forme
    `[type, sens, numtexte, date de signature, nature, cidtexte, id, num]`.
    """
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return None
    meta = root.find("./META/META_SPEC/META_ARTICLE")
    if meta is None:
        return None
    ctx = root.find("./CONTEXTE/TEXTE")
    fin = _txt(meta.find("DATE_FIN"))
    fiche: dict[str, Any] = {
        "id": _txt(root.find("./META/META_COMMUN/ID")) or "",
        "code": (ctx.get("cid") or "").strip() if ctx is not None else "",
        "num": _txt(meta.find("NUM")) or "",
        "etat": _txt(meta.find("ETAT")) or "absent",
        "debut": _txt(meta.find("DATE_DEBUT")),
        "fin": None if not fin or fin >= _SENTINELLE else fin,
        "versions": sorted({(v.get("id") or "").strip()
                            for v in root.findall("./VERSIONS/VERSION/LIEN_ART")} - {""}),
        "liens": [],
    }
    for lien in root.findall("./LIENS/LIEN"):
        typ = (lien.get("typelien") or "").strip().upper()
        if typ not in TYPES_HISTORIQUE:
            continue
        fiche["liens"].append([
            typ, (lien.get("sens") or "").strip(), (lien.get("numtexte") or "").strip(),
            (lien.get("datesignatexte") or "").strip(), (lien.get("naturetexte") or "").strip().upper(),
            (lien.get("cidtexte") or "").strip(), (lien.get("id") or "").strip(),
            (lien.get("num") or "").strip(),
        ])
    if complet:
        contenu = root.find("./BLOC_TEXTUEL/CONTENU")
        nota = root.find("./NOTA/CONTENU")
        fiche["prose"] = _plat(contenu, sans_tableaux=True) if contenu is not None else ""
        fiche["tableaux"] = grilles(contenu)
        fiche["nota"] = _plat(nota, sans_tableaux=False, cellules=False) if nota is not None else ""
        fiche["tm"] = [" ".join((t.text or "").split()) for t in ctx.iter("TITRE_TM")] if ctx is not None else []
    return fiche


# ---------------------------------------------------------------------------
# Collecte en flux, dans l'ordre de rejeu
# ---------------------------------------------------------------------------


def _lire_lot(lot: list[tuple[str, bool, bytes]]) -> list[tuple[str, Optional[dict]]]:
    return [(cle, lire_redaction(raw, complet=complet)) for cle, complet, raw in lot]


def _en_ordre(items: Iterable[tuple[str, bool, bytes]], ex: Optional[ProcessPoolExecutor],
              taille_lot: int = 300, en_vol: int = 48) -> Iterator[tuple[str, Optional[dict]]]:
    """Fiches dans l'ordre de lecture ; lots bornés en vol, comme `legi_inventaire`."""
    if ex is None:
        for cle, complet, raw in items:
            yield cle, lire_redaction(raw, complet=complet)
        return
    file: collections.deque = collections.deque()
    lot: list[tuple[str, bool, bytes]] = []
    for it in items:
        lot.append(it)
        if len(lot) >= taille_lot:
            file.append(ex.submit(_lire_lot, lot))
            lot = []
            while len(file) >= en_vol:
                yield from file.popleft().result()
    if lot:
        file.append(ex.submit(_lire_lot, lot))
    while file:
        yield from file.popleft().result()


def collecter(
    mirror: Mirror,
    complets: Iterable[str],
    *,
    tous_les_codes: bool = True,
    archives: Optional[Iterable[Archive]] = None,
    travailleurs: int = 1,
    verbeux: bool = False,
) -> Iterator[dict[str, Any]]:
    """Rédactions d'articles des codes, dans leur dernier état publié, en flux.

    `complets` : codes lus avec texte, tableaux et `NOTA`. `tous_les_codes` :
    les autres codes aussi, réduits à leur fiche d'historique (pour résoudre
    les citations vers un autre code) ; sinon, seuls les codes `complets`.
    Rejeu de `legi_inventaire.inventorier` : deltas d'abord, puis
    l'instantané sans ce qu'ils remplacent ou suppriment.
    """
    complets = frozenset(complets)
    t0 = time.time()
    arcs = sorted(archives if archives is not None else mirror.archives(Fond.LEGI), key=Archive.sort_key)
    globaux = [a for a in arcs if a.kind == "global"]
    deltas = [a for a in arcs if a.kind == "delta"]
    if len(globaux) > 1:
        raise ValueError("plusieurs instantanés : n'en garder qu'un (le rejeu part du dernier)")

    def retenu(name: str) -> Optional[tuple[Chemin, bool]]:
        ch = classer(name)
        if ch is None or ch.nature != "article" or not ch.est_code:
            return None
        complet = ch.texte in complets
        if not complet and not tous_les_codes:
            return None
        return ch, complet

    ex = ProcessPoolExecutor(travailleurs) if travailleurs > 1 else None
    try:
        touches: dict[str, Optional[dict]] = {}
        dossiers: set[str] = set()
        for arc in deltas:
            fichiers, reps = _suppressions(mirror, arc)
            for d in reps:
                dossiers.add(d)
                pref = d + "/"
                for k in [k for k in touches if k.startswith(pref)]:
                    touches[k] = None
            for f in fichiers:
                touches[f] = None

            def items_delta(arc: Archive = arc) -> Iterator[tuple[str, bool, bytes]]:
                for name, raw in mirror.iter_members(arc):
                    ch = classer(name)
                    if ch is None:
                        continue
                    r = retenu(name)
                    if r is None:
                        # Un fichier hors périmètre remplace quand même celui de l'instantané.
                        touches[ch.cle] = None
                        continue
                    yield r[0].cle, r[1], raw

            for cle, fiche in _en_ordre(items_delta(), ex):
                touches[cle] = fiche
        if verbeux:
            print(f"  deltas : {len(touches)} chemins touchés, {time.time() - t0:.0f} s", file=sys.stderr)

        lus = 0

        def items_global(arc: Archive) -> Iterator[tuple[str, bool, bytes]]:
            nonlocal lus
            for name, raw in mirror.iter_members(arc):
                lus += 1
                if verbeux and lus % 250_000 == 0:
                    print(f"  instantané : {lus} fichiers, {time.time() - t0:.0f} s", file=sys.stderr)
                r = retenu(name)
                if r is None:
                    continue
                ch, complet = r
                if ch.cle in touches:
                    continue
                rep = repertoire_texte(ch.cle)
                if rep is not None and rep in dossiers:
                    continue
                yield ch.cle, complet, raw

        for arc in globaux:
            for _, fiche in _en_ordre(items_global(arc), ex):
                if fiche is not None:
                    yield fiche
    finally:
        if ex is not None:
            ex.shutdown()
    for fiche in touches.values():
        if fiche is not None:
            yield fiche
    if verbeux:
        print(f"  collecte terminée : {time.time() - t0:.0f} s", file=sys.stderr)


def ecrire_cache(fiches: Iterable[dict[str, Any]], chemin: Path) -> int:
    """Écrit les fiches en JSON Lines compressé (fichier temporaire, hors dépôt)."""
    n = 0
    with gzip.open(chemin, "wt", encoding="utf-8") as fh:
        for f in fiches:
            fh.write(json.dumps(f, ensure_ascii=False, separators=(",", ":")) + "\n")
            n += 1
    return n


def lire_cache(chemin: Path, codes: Optional[Iterable[str]] = None) -> Iterator[dict[str, Any]]:
    """Relit un cache de `ecrire_cache`, filtré sur quelques codes si demandé."""
    garder = frozenset(codes) if codes is not None else None
    with gzip.open(chemin, "rt", encoding="utf-8") as fh:
        for ligne in fh:
            f = json.loads(ligne)
            if garder is None or f["code"] in garder:
                yield f


# ---------------------------------------------------------------------------
# Références : dates, textes, articles de code
# ---------------------------------------------------------------------------

_MOIS_RE = "|".join(sorted({re.escape(m) for m in MOIS}, key=len, reverse=True))
#: « 1er janvier 2018 », « 31 décembre 2005 » ; trois groupes : jour, mois, année.
DATE_TXT = rf"(\d{{1,2}})\s*(?:er|°)?\s+({_MOIS_RE})\.?\s+(\d{{4}})"
RE_DATE = re.compile(DATE_TXT, re.I)


def date_iso(jour: str, mois: str, annee: str) -> Optional[str]:
    """Date ISO de trois groupes de `DATE_TXT`, None si elle n'existe pas."""
    m = MOIS.get(mois.lower().strip("."))
    try:
        return date(int(annee), m, int(jour)).isoformat() if m else None
    except ValueError:
        return None


_NATURE = r"loi\s+organique|loi|ordonnance|d[ée]cret(?:\s+en\s+Conseil\s+d['’][ÉE]tat)?|arr[êe]t[ée]"
#: Un texte cité : nature, numéro, date (l'un des deux au moins).
#: Numéro d'un texte : `2016-1691`, `84-46` ; après « n° », la source écrit parfois
#: `2008 1263` (espace pour tiret) ; sans « n° », le tiret est exigé.
#: Coquilles tolérées après « n° », chacune vue dans la source : « n° du 2021-1113 »,
#: « n° NOR ECOT1917860R. du 21 octobre 2019 » (numéro absent : la date seule identifie).
_NUM_TEXTE = (r"(?:(?:n\s?[°º]|no\b|numéro)\s*(?:du\s+)?(?:NOR\s+\S+\s+)?"
              r"(?P<num>\d{1,4}(?:\s*-\s*|\s)\d{1,5})?|(?P<num2>\d{1,4}\s*-\s*\d{1,5}))")
RE_TEXTE = re.compile(
    rf"(?P<nature>{_NATURE})(?:\s+{_NUM_TEXTE})?(?:\s*,?\s*du\s+{DATE_TXT})?", re.I)
#: Cellule de tableau réduite au numéro, la nature étant dans l'en-tête
#: (« Dans leur rédaction résultant du décret n° » / « 2014-373 du 27 mars 2014 »).
RE_TEXTE_SANS_NATURE = re.compile(rf"^\s*{_NUM_TEXTE}(?:\s+du\s+{DATE_TXT})?", re.I)
#: Texte désigné par renvoi, sans référence lisible.
RE_TEXTE_RENVOI = re.compile(
    r"\s*(?:(?:la|le|l['’])\s*)?(?:même|présente?|cette|ce|ladite|ledit)\s+(?:loi|ordonnance|décret)|"
    r"\s*(?:(?:la|le|l['’])\s*)?(?:loi|ordonnance|décret)\s+(?:précitée?|susmentionnée?|mentionnée?\s+ci-dessus)",
    re.I)


def nature_legi(nature: str) -> str:
    """Nature d'un texte cité, dans le vocabulaire de `naturetexte` (LOI, ORDONNANCE, DECRET…)."""
    n = " ".join(nature.lower().split())
    if n.startswith("loi organique"):
        return "LOI_ORGANIQUE"
    if n.startswith("loi"):
        return "LOI"
    if n.startswith("ordonnance"):
        return "ORDONNANCE"
    if n.startswith(("décret", "decret")):
        return "DECRET"
    if n.startswith("arr"):
        return "ARRETE"
    return n.upper()


@dataclass(frozen=True)
class TexteCite:
    """Un texte cité par une mention : nature, numéro (`AAAA-N`), date de signature."""

    nature: str
    num: Optional[str]
    date: Optional[str]
    brut: str

    def cle(self) -> str:
        return self.num or f"{self.nature}:{self.date}"


def lire_texte(m: re.Match, nature: Optional[str] = None) -> Optional[TexteCite]:
    """`TexteCite` d'une correspondance de `RE_TEXTE`, ou de `RE_TEXTE_SANS_NATURE` et sa nature."""
    gd = m.groupdict()
    nat = nature_legi(nature or gd.get("nature") or "")
    brut_num = gd.get("num") or gd.get("num2")
    num = re.sub(r"\s*-\s*|\s", "-", brut_num.strip()) if brut_num else None
    j, mo, a = m.groups()[-3:]
    d = date_iso(j, mo, a) if j else None
    if num is None and d is None:
        return None
    return TexteCite(nature=nat, num=num, date=d, brut=m.group(0))


#: Article de code : préfixe (L, R, D, A, LO, R*, D*), numéro à tirets, suffixe éventuel.
RE_ARTICLE = re.compile(
    r"(?<![\w.*])(?P<pre>L\.?\s*O\.?|LO|R\.?\s*\*|D\.?\s*\*|L|R|D|A)\.?\s*\*?\s*"
    r"(?P<num>\d+(?:\s?-\s?\d+)+)(?P<suf>(?:-[A-Z](?!\w))?(?:\s?[A-H](?=$|[\s,;.)]))?(?:\s+(?:bis|ter|quater)\b)?)")
#: Entre deux articles, ce qui fait une plage : « L. 1 à L. 5 », « L. 1 à l'article L. 5 ».
RE_A = re.compile(r"^\s*(?:à|au)\s+(?:l['’]article\s+)?$", re.I)


def num_norme(num: str) -> str:
    """`L. 112-1 A`, `L112-1-A` → `L112-1A` : même forme pour le `NUM` de LEGI et pour le texte.

    LEGI écrit la lettre finale des deux façons (`L213-1 A`, `L511-41-1-A`), les
    mentions aussi.
    """
    return re.sub(r"-([A-Z])$", r"\1", re.sub(r"[\s.]", "", num))


def cle_num(num: str) -> tuple:
    """Clé d'ordre d'un numéro normé : préfixe, entiers, suffixe (`L112-1-1` après `L112-1`)."""
    m = re.match(r"^([A-Z]+\*?)(\d+(?:-\d+)*)(.*)$", num)
    if not m:
        return (num, (), "")
    return (m.group(1), tuple(int(x) for x in m.group(2).split("-")), m.group(3))


def _num(m: re.Match) -> str:
    return num_norme(m.group("pre") + m.group("num") + (m.group("suf") or ""))


@dataclass
class Reference:
    """Article (`fin` None) ou plage d'articles cités, dans un code (`code`)."""

    debut: str
    fin: Optional[str] = None
    code: Optional[str] = None
    sauf: tuple[str, ...] = ()       # articles exclus de la plage (« à l'exception de l'article … »)


#: Code nommé après une référence (« L. 225-1 du code de commerce »).
RE_DU_CODE = re.compile(
    r"^(?:\s*,?\s*(?:à\s+l['’]exception|sauf)\b[^,;]*,)?\s*,?\s*(?:du|de\s+ce)\s+"
    r"(?P<code>(?:même|présent)\s+code|code\s|livre\s+des\s+procédures\s+fiscales)", re.I)

#: Codes nommés dans les mentions, par leur intitulé en minuscules (`TITRE` de `texte/version`).
CODES_NOMMES: dict[str, str] = {
    "code monétaire et financier": CMF,
    "code général des collectivités territoriales": CGCT,
    "code général des impôts": CGI,
    "code de commerce": "LEGITEXT000005634379",
    "code des assurances": "LEGITEXT000006073984",
    "code civil": "LEGITEXT000006070721",
    "code du travail": "LEGITEXT000006072050",
    "code de la sécurité sociale": "LEGITEXT000006073189",
    "code de la mutualité": "LEGITEXT000006074067",
    "code de la consommation": "LEGITEXT000006069565",
    "code de la construction et de l'habitation": "LEGITEXT000006074096",
    "code de l'environnement": "LEGITEXT000006074220",
    "code de la sécurité intérieure": "LEGITEXT000025503132",
    "code des douanes": "LEGITEXT000006071570",
    "code électoral": "LEGITEXT000006070239",
    "code de l'urbanisme": "LEGITEXT000006074075",
    "code de l'action sociale et des familles": "LEGITEXT000006074069",
    "code de la santé publique": "LEGITEXT000006072665",
    "code de la route": "LEGITEXT000006074228",
    "code pénal": "LEGITEXT000006070719",
    "code de procédure pénale": "LEGITEXT000006071154",
    "code de l'éducation": "LEGITEXT000006071191",
    "code de l'énergie": "LEGITEXT000023983208",
    "code des transports": "LEGITEXT000023086525",
    "code rural et de la pêche maritime": "LEGITEXT000006071367",
    "code de la défense": "LEGITEXT000006071307",
    "code de justice administrative": "LEGITEXT000006070933",
    "code de la propriété intellectuelle": "LEGITEXT000006069414",
    "livre des procédures fiscales": "LEGITEXT000006069583",
    "code des postes et des communications électroniques": "LEGITEXT000006070987",
    "code du patrimoine": "LEGITEXT000006074236",
    "code général de la propriété des personnes publiques": "LEGITEXT000006070299",
    "code des communes": "LEGITEXT000006070162",
    "code des juridictions financières": "LEGITEXT000006070249",
    "code de l'organisation judiciaire": "LEGITEXT000006071164",
    "code de procédure civile": "LEGITEXT000006070716",
    "code des procédures civiles d'exécution": "LEGITEXT000025024948",
    "code de la commande publique": "LEGITEXT000037701019",
    "code des relations entre le public et l'administration": "LEGITEXT000031366350",
    "code général de la fonction publique": "LEGITEXT000044416551",
}


def code_nomme(nom: str, courant: Optional[str]) -> str:
    """Identifiant du code nommé en tête de `nom` ; `courant` pour « présent code », « même code ».

    L'intitulé le plus long qui convient l'emporte (« code de la construction et
    de l'habitation », non « code de la construction ») ; un code que
    `CODES_NOMMES` ne connaît pas est rendu `inconnu:<intitulé lu>`.
    """
    nom = " ".join(nom.lower().replace("’", "'").split())
    if nom.startswith(("présent code", "même code")):
        return courant or "inconnu:" + nom[:20]
    for intitule in sorted(CODES_NOMMES, key=len, reverse=True):
        if nom.startswith(intitule):
            return CODES_NOMMES[intitule]
    return "inconnu:" + re.split(r"[,;.()]|\s(?:sont|est|dans|en|sous)\s", nom)[0][:60]


#: Clauses dont les articles ne sont pas rendus applicables par la mention.
RE_EXCLUSION = re.compile(
    r"à\s+l['’]exception\s+d|\bsauf\b|sous\s+réserve\s+d|\bhormis\b|exception\s+faite\s+d", re.I)


def _exclusions(texte: str, refs: list[re.Match]) -> list[tuple[int, int]]:
    """Étendues des clauses d'exclusion. Une clause court jusqu'à la virgule ou au
    point-virgule qui suit son premier article (« à l'exception des articles L. 1
    et L. 2, ») ; sans article avant la ponctuation (« à l'exception du 3° du
    II, »), elle s'arrête à cette ponctuation."""
    out = []
    for e in RE_EXCLUSION.finditer(texte):
        p = re.search(r"[,;]", texte[e.end():])
        fin_p = e.end() + p.start() if p else len(texte)
        suite = [m for m in refs if m.start() >= e.end()]
        if not suite or suite[0].start() > fin_p:
            out.append((e.start(), fin_p))
            continue
        p2 = re.search(r"[,;]", texte[suite[0].end():])
        out.append((e.start(), suite[0].end() + p2.start() if p2 else len(texte)))
    return out


def references(texte: str, *, code_courant: Optional[str] = None) -> list[Reference]:
    """Articles et plages cités dans un fragment, hors clauses d'exclusion.

    Un code nommé après une énumération (« L. 1 et L. 2 du code de commerce »)
    vaut pour les articles qui le précèdent depuis le dernier mot « article(s) » ;
    sans code nommé, l'article est dans `code_courant`.
    """
    refs = list(RE_ARTICLE.finditer(texte))
    exclus = _exclusions(texte, refs)
    out: list[Reference] = []
    en_attente: list[Reference] = []
    fin_prec = 0
    i = 0
    while i < len(refs):
        m = refs[i]
        if any(a <= m.start() < b for a, b in exclus):
            i += 1
            fin_prec = m.end()
            continue
        ref = Reference(debut=_num(m))
        if i + 1 < len(refs) and RE_A.match(texte[m.end():refs[i + 1].start()]):
            i += 1
            m = refs[i]
            ref.fin = _num(m)
        en_attente.append(ref)
        mc = RE_DU_CODE.match(texte[m.end():])
        if mc:
            cid = code_nomme(texte[m.end() + mc.start("code"):], code_courant)
            for r in en_attente:
                r.code = cid
            out.extend(en_attente)
            en_attente = []
        fin_prec = m.end()
        i += 1
    out.extend(en_attente)
    sauf = tuple(_num(m) for m in refs if any(a <= m.start() < b for a, b in exclus))
    for r in out:
        if r.code is None:
            r.code = code_courant
        if r.fin is not None:
            r.sauf = sauf
    return out


# ---------------------------------------------------------------------------
# Compteurs « Lifou » : mentions et entrées
# ---------------------------------------------------------------------------

#: La formule de la fiche 3.6.1 (« dans sa rédaction résultant de… ») et sa variante « issue de ».
RE_FORMULE = re.compile(
    r"dans\s+(?:sa|leur|la|leurs)\s+rédactions?\s+(?:résultant|resultant|issue)\s+"
    r"(?:de\s+la\s+|de\s+l['’]\s*|du\s+|des\s+|de\s+|d['’]\s*)?", re.I)
#: Autres façons de figer une rédaction, hors du périmètre de l'indicateur ; comptées à part.
RE_AUTRES_FORMULES = re.compile(
    r"dans\s+(?:sa|leur|la)\s+rédaction\s+(?P<forme>antérieure|en\s+vigueur|applicable|indiquée|mentionnée)", re.I)
RE_SUBDIVISION = re.compile(
    r"\b(?:partie|livre|titre|chapitre|section|sous-section|paragraphe)\b|présent\s+code", re.I)
#: Fin de phrase : fin de ligne, point-virgule, ou point suivi d'une majuscule
#: (« L. 2 » n'en est pas une : le point suit une majuscule et précède un chiffre).
_FIN_PHRASE = re.compile(r"\n|;|(?<!\bart)(?<!\bn°)(?<=[a-zéèêûôç\d»)\]IVX])\.\s+(?=[A-ZÉÈÀÇ«])")
#: En tête d'une cellule de droite : « Résultant de la », « Dans sa rédaction issue du »…
_TETE_CELLULE = re.compile(
    r"^\s*(?:dans\s+(?:sa|leur)\s+rédaction\s+)?(?:(?:résultant|resultant|issue)\s+)?"
    r"(?:de\s+la\s+|de\s+l['’]\s*|du\s+|des\s+|de\s+|d['’]\s*|la\s+|l['’]\s*|le\s+)?", re.I)


def phrases(texte: str) -> list[tuple[int, int]]:
    """Bornes des phrases d'un texte."""
    out = []
    a = 0
    for m in _FIN_PHRASE.finditer(texte):
        if m.start() > a:
            out.append((a, m.start()))
        a = m.end()
    if a < len(texte):
        out.append((a, len(texte)))
    return out


@dataclass
class Entree:
    """Une entrée de compteur : (article ou plage cités, texte cité), et d'où elle vient.

    `cause` : None si la grammaire a lu l'entrée ; sinon, pourquoi elle ne l'a pas lue.
    """

    redaction: str                   # rédaction qui porte le compteur
    code: str                        # code de cette rédaction
    forme: str                       # « prose » ou « tableau »
    segment: str                     # phrase ou ligne de tableau
    reference: Optional[Reference]
    texte: Optional[TexteCite]
    cause: Optional[str] = None


CAUSE_TEXTE_RENVOI = "texte cité par renvoi (« la même loi », « la présente ordonnance »)"
CAUSE_TEXTE_NON_LU = "texte cité non lu"
CAUSE_ARTICLE_NON_LU = "article cité non lu"
CAUSE_SUBDIVISION = "subdivision citée (livre, titre, chapitre), pas un article"


def _texte_en_tete(fragment: str, nature: Optional[str] = None) -> tuple[Optional[TexteCite], Optional[str]]:
    """Texte cité en tête d'un fragment (ce qui suit la formule), ou la cause de l'échec."""
    q = _TETE_CELLULE.sub("", fragment, count=1)
    q = q.lstrip()
    m = RE_TEXTE.match(q)
    if m and (t := lire_texte(m)) is not None:
        return t, None
    if nature is not None:
        m2 = RE_TEXTE_SANS_NATURE.match(q)
        if m2 and (t := lire_texte(m2, nature=nature)) is not None:
            return t, None
    if RE_TEXTE_RENVOI.match(q):
        return None, CAUSE_TEXTE_RENVOI
    return None, CAUSE_TEXTE_NON_LU


def entrees_prose(fiche: dict[str, Any]) -> list[Entree]:
    """Entrées de compteur de la prose d'une rédaction (tableaux exclus).

    Pour chaque formule d'une phrase : le texte cité est celui qui la suit ;
    les articles cités sont ceux qui la précèdent dans la phrase (depuis la
    formule précédente), ou, s'il n'y en a pas, ceux qui suivent le texte
    cité (forme inversée : « Sont applicables, dans leur rédaction résultant
    de…, les articles… »).
    """
    texte = fiche.get("prose") or ""
    out: list[Entree] = []
    code = fiche["code"]
    for a, b in phrases(texte):
        ph = texte[a:b]
        formules = list(RE_FORMULE.finditer(ph))
        borne = 0
        for k, f in enumerate(formules):
            reste = ph[f.end():]
            t, cause = _texte_en_tete(reste)
            fin_t = f.end() + (len(reste) - len(reste.lstrip())) + (len(t.brut) if t else 0)
            suivante = formules[k + 1].start() if k + 1 < len(formules) else len(ph)
            arriere = ph[borne:f.start()]
            refs = references(arriere, code_courant=code)
            if not refs:
                refs = references(ph[fin_t:suivante], code_courant=code)
            borne = fin_t
            if not refs:
                out.append(Entree(fiche["id"], code, "prose", ph, None, t,
                                  cause or (CAUSE_SUBDIVISION if RE_SUBDIVISION.search(arriere)
                                            else CAUSE_ARTICLE_NON_LU)))
                continue
            out.extend(Entree(fiche["id"], code, "prose", ph, r, t, cause) for r in refs)
    return out


def _entete_compteur(grille: list[list[str]]) -> Optional[int]:
    """Indice de la ligne d'en-tête d'un tableau de compteur (« … rédaction … »), ou None."""
    for i, ligne in enumerate(grille[:3]):
        if len(ligne) >= 2 and re.search(r"r[ée]daction", ligne[-1], re.I) and not RE_ARTICLE.search(ligne[0]):
            return i
    return None


_QUALIFICATIF = re.compile(r"^\s*(?:jusqu|à\s+compter|à\s+l['’]exception|sauf|pour\b|sous\s+réserve|et\s+à)", re.I)


def entrees_tableaux(fiche: dict[str, Any]) -> list[Entree]:
    """Entrées des tableaux de compteur (« articles applicables » / « dans leur rédaction… »).

    Une ligne dont la cellule de droite a plusieurs paragraphes, chacun avec
    son texte cité, s'apparie paragraphe à paragraphe avec la cellule de
    gauche si les nombres concordent ; sinon l'entrée est dite ambiguë, pas
    devinée.
    """
    out: list[Entree] = []
    code = fiche["code"]
    for g in fiche.get("tableaux") or []:
        h = _entete_compteur(g)
        if h is None:
            continue
        me = re.search(rf"(?:résultant|resultant|issue)\s+(?:de\s+la\s+|de\s+l['’]|du\s+|de\s+)?({_NATURE})",
                       g[h][-1], re.I)
        nature = me.group(1) if me else "inconnue"
        for ligne in g[h + 1:]:
            if len(ligne) < 2 or _entete_compteur([ligne]) is not None:
                continue
            gauche, droite = ligne[0], ligne[-1]
            seg = f"{gauche} ¦ {droite}".replace("\n", " / ")
            par_g = [p for p in gauche.split("\n") if RE_ARTICLE.search(p)]
            textes: list[tuple[Optional[TexteCite], Optional[str]]] = []
            for p in (p for p in droite.split("\n") if p.strip()):
                if _QUALIFICATIF.match(p):
                    continue
                textes.append(_texte_en_tete(p, nature))
            if not par_g:
                if textes:
                    cause = CAUSE_SUBDIVISION if RE_SUBDIVISION.search(gauche) else (
                        "cellule de gauche vide" if not re.search(r"\w", gauche) else CAUSE_ARTICLE_NON_LU)
                    out.append(Entree(fiche["id"], code, "tableau", seg, None, textes[0][0], cause))
                continue
            if not textes:
                out.extend(Entree(fiche["id"], code, "tableau", seg, r, None, "cellule de droite sans texte cité")
                           for r in references(gauche, code_courant=code))
                continue
            if len(textes) == 1:
                appariement = [(gauche, textes[0])]
            elif len(textes) == len(par_g):
                appariement = list(zip(par_g, textes))
            else:
                out.extend(Entree(fiche["id"], code, "tableau", seg, r, None,
                                  "plusieurs textes cités sur la ligne, appariement ambigu")
                           for r in references(gauche, code_courant=code))
                continue
            for frag, (t, cause) in appariement:
                out.extend(Entree(fiche["id"], code, "tableau", seg, r, t, cause)
                           for r in references(frag, code_courant=code))
    return out


def entrees(fiche: dict[str, Any]) -> list[Entree]:
    """Toutes les entrées de compteur d'une rédaction : prose, puis tableaux."""
    return entrees_prose(fiche) + entrees_tableaux(fiche)


def porte_compteur(fiche: dict[str, Any]) -> bool:
    """La rédaction porte une mention « dans sa rédaction résultant de », en prose ou en tableau."""
    if RE_FORMULE.search(fiche.get("prose") or ""):
        return True
    return any(_entete_compteur(g) is not None for g in fiche.get("tableaux") or [])


def est_outre_mer(fiche: dict[str, Any]) -> bool:
    """La rédaction nomme l'outre-mer (texte, tableaux) ou est rangée sous une subdivision qui le nomme."""
    if RE_OM.search(fiche.get("prose") or ""):
        return True
    if any(RE_OM.search(t) for t in fiche.get("tm") or []):
        return True
    return any(RE_OM.search(c) for g in fiche.get("tableaux") or [] for ligne in g for c in ligne)


# ---------------------------------------------------------------------------
# Compteurs : résolution par les liens de LEGI
# ---------------------------------------------------------------------------

#: Liens qui disent quel texte a **produit** une rédaction : « Modifié par »
#: (`MODIFIE`, cible), « Créé par » (`CREE`, cible), déplacement,
#: rectification ; `MODIFICATION` et `CREATION` (source) disent la même
#: relation lue à rebours (vérifié sur le CMF : le texte lié est daté au plus
#: tard du début de la rédaction). `CODIFICATION` est recopié sur toutes les
#: rédactions d'un article codifié : il ne compte que pour une rédaction
#: qu'aucun autre lien ne dit produite.
LIENS_PRODUCTEURS = frozenset({("MODIFIE", "cible"), ("MODIFICATION", "source"), ("CREE", "cible"),
                               ("CREATION", "source"), ("DEPLACE", "cible"), ("RECTIFICATION", "source")})


def liens_producteurs(f: dict[str, Any]) -> tuple[tuple[str, str, str, str], ...]:
    """(numtexte, date de signature, nature, type) des textes qui ont produit la rédaction."""
    prod = [(l[2], l[3], l[4], l[0]) for l in f["liens"] if (l[0], l[1]) in LIENS_PRODUCTEURS]
    if not prod:
        prod = [(l[2], l[3], l[4], l[0]) for l in f["liens"] if l[0] == "CODIFICATION"]
    return tuple(prod)


def _produit_par(lien: tuple, t: TexteCite) -> bool:
    """Le lien désigne-t-il le texte cité ? Par le numéro ; sans numéro, par la nature et la date."""
    num, dt, nat = lien[0], lien[1], lien[2]
    if t.num:
        return num.replace(" ", "") == t.num
    return bool(t.date) and dt == t.date and (not nat or nat[:3] == t.nature[:3])


class Index:
    """Rédactions des codes par (code, numéro normé), réduites à ce qu'exige la résolution."""

    def __init__(self) -> None:
        #: (code, numéro) → [(id, début, fin, état, liens producteurs)]
        self.par_num: dict[tuple[str, str], list[tuple]] = collections.defaultdict(list)
        self.nums: dict[str, set[str]] = collections.defaultdict(set)
        #: code → textes qui ont produit au moins une de ses rédactions (numéro, ou nature:date)
        self.textes_du_code: dict[str, set[str]] = collections.defaultdict(set)
        #: (code, nature abrégée, date de signature) → numéros des textes qui ont produit ses rédactions
        self.textes_par_date: dict[tuple[str, str, str], set[str]] = collections.defaultdict(set)

    def ajouter(self, f: dict[str, Any]) -> None:
        n = num_norme(f["num"])
        if not n:
            return
        liens = liens_producteurs(f)
        self.par_num[(f["code"], n)].append((f["id"], f["debut"], f["fin"], f["etat"], liens))
        self.nums[f["code"]].add(n)
        for num, dt, nat, _ in liens:
            self.textes_du_code[f["code"]].add(num.replace(" ", "") or f"{nature_legi(nat)}:{dt}")
            self.textes_par_date[(f["code"], nature_legi(nat)[:3], dt)].add(num.replace(" ", ""))

    def plage(self, code: str, debut: str, fin: str, *, a_date: Optional[str],
              texte: Optional[TexteCite], sauf: Iterable[str] = ()) -> list[str]:
        """Numéros d'une plage : ceux du code entre les bornes, de même préfixe, en vigueur
        à `a_date` (début de la rédaction qui cite) ou produits par le texte cité. Les
        bornes sont toujours gardées : une borne absente se dira non résolue."""
        lo, hi = cle_num(debut), cle_num(fin)
        # Bornes de même préfixe : ce préfixe seul ; préfixes différents (R et D) : la famille.
        prefixes = {lo[0]} if lo[0] == hi[0] else {p for p, f in _FAMILLE.items() if f == _FAMILLE.get(lo[0])}
        at = date.fromisoformat(a_date) if a_date and a_date < _SENTINELLE else None
        out = {debut, fin}
        for n in self.nums.get(code, ()):
            k = cle_num(n)
            if k[0] not in prefixes or not (lo[1:] <= k[1:] <= hi[1:]) or n in out:
                continue
            reds = self.par_num[(code, n)]
            if at is not None and any(_en_vigueur(e, d, fn, at) for _, d, fn, e, _ in reds if d):
                out.add(n)
            elif texte is not None and any(_produit_par(l, texte) for *_, ls in reds for l in ls):
                out.add(n)
        return sorted(out - set(sauf), key=cle_num)


#: Familles de préfixes : une plage « R. 2123-9 à D. 2123-22-4 » parcourt les deux.
_FAMILLE = {"L": "L", "LO": "L", "R": "R", "R*": "R", "D": "R", "D*": "R", "A": "A"}


def plage_plausible(debut: str, fin: str) -> bool:
    """Une plage est plausible si ses bornes sont de la même famille, dans l'ordre, et
    si leur premier nombre a autant de chiffres (« L. 522-10-1 à L. 5211-11-1 », coquille
    de la source, ferait parcourir des milliers d'articles)."""
    a, b = cle_num(debut), cle_num(fin)
    if not a[1] or not b[1] or _FAMILLE.get(a[0]) != _FAMILLE.get(b[0]):
        return False
    return len(str(a[1][0])) == len(str(b[1][0])) and a[1] <= b[1]


@dataclass
class Resolution:
    """Résolution d'une paire (article cité, texte cité)."""

    statut: str                        # « résolue » ou « non résolue »
    cause: Optional[str] = None
    redaction: Optional[str] = None
    lien: Optional[str] = None         # type du lien qui a résolu
    date_divergente: bool = False      # même numéro de texte, date de signature différente
    par_date: Optional[str] = None     # diagnostic : la rédaction que donnerait la date du texte cité
    regle: Optional[str] = None        # « numéro », « nature et date », « date, numéro divergent »
    mort_nee_ecartee: bool = False     # une rédaction mort-née produite par le même texte a été écartée


CAUSE_ABSENT = "article absent de LEGI sous ce numéro, dans ce code"
CAUSE_PLUSIEURS = "plusieurs rédactions produites par le texte cité"
CAUSE_TEXTE_INCONNU = "texte cité absent des liens du code"
CAUSE_NON_PRODUITE = "le texte cité n'a produit aucune rédaction de cet article"
CAUSE_CODE = "code cité non reconnu"
CAUSE_PLAGE = "plage mal formée dans la source (bornes incohérentes)"
CAUSE_ENSEMBLE = ("le texte cité n'a produit aucune rédaction de cet article, mais d'autres de la même "
                  "mention (compteur posé sur un ensemble)")


def resoudre(index: Index, code: str, num: str, t: TexteCite) -> Resolution:
    """Résout (article, texte cité) à une seule rédaction par les liens producteurs de LEGI.

    Sans rédaction produite par le texte cité, la paire n'est **pas**
    résolue ; on note seulement, pour diagnostic, la rédaction qu'une règle
    de date donnerait (en vigueur à la date du texte, sinon la première
    après) : le Guide (p. 475) admet un compteur posé « par commodité » sur un
    ensemble d'articles dont un seul a été modifié.
    """
    reds = index.par_num.get((code, num))
    if not reds:
        return Resolution("non résolue", CAUSE_ABSENT)

    def candidats(pred: Callable[[tuple], bool]) -> dict[str, tuple]:
        trouves: dict[str, tuple] = {}
        for rid, _d, _f, etat, ls in reds:
            for lien in ls:
                if pred(lien):
                    trouves.setdefault(rid, (lien, etat))
        return trouves

    trouves = candidats(lambda l: _produit_par(l, t))
    regle = "numéro" if t.num else "nature et date"
    if not trouves and t.num and t.date and t.num not in index.textes_du_code.get(code, ()):
        # Numéro cité inconnu de tout le code : coquille probable (« loi n° 96-42 du
        # 21 février 1996 » pour 96-142). La date de signature identifie alors le
        # texte, à condition qu'un seul texte de cette nature, signé ce jour-là, ait
        # produit des rédactions du code (deux ordonnances du même jour sont
        # fréquentes). Compté à part.
        if t.nature == "INCONNUE":
            nums = set().union(*(v for (c, _n, d), v in index.textes_par_date.items() if c == code and d == t.date))
        else:
            nums = index.textes_par_date.get((code, t.nature[:3], t.date), set())
        if len(nums) == 1:
            seul = next(iter(nums))
            trouves = candidats(lambda l: l[1] == t.date and l[0].replace(" ", "") == seul)
            regle = "date, numéro divergent"
    mort_nee = False
    if len(trouves) > 1:
        # Une rédaction mort-née n'a jamais été en vigueur (décision 0008) : elle ne
        # peut pas être « la rédaction résultant de » quand une autre existe.
        vivantes = {r: v for r, v in trouves.items() if v[1] != "MODIFIE_MORT_NE"}
        if len(vivantes) == 1:
            trouves, mort_nee = vivantes, True
    if len(trouves) == 1:
        rid, (lien, _) = next(iter(trouves.items()))
        return Resolution("résolue", None, rid, lien[3],
                          date_divergente=bool(t.date and lien[1] and lien[1] != t.date),
                          regle=regle, mort_nee_ecartee=mort_nee)
    if len(trouves) > 1:
        return Resolution("non résolue", CAUSE_PLUSIEURS)
    par_date = None
    if t.date:
        at = date.fromisoformat(t.date)
        en_v = [rid for rid, d, fn, e, _ in reds if d and _en_vigueur(e, d, fn, at)]
        apres = sorted((d, rid) for rid, d, _fn, _e, _ in reds if d and d > t.date)
        if len(en_v) == 1:
            par_date = en_v[0]
        elif not en_v and apres:
            par_date = apres[0][1]
    cause = CAUSE_NON_PRODUITE if t.cle() in index.textes_du_code.get(code, ()) else CAUSE_TEXTE_INCONNU
    return Resolution("non résolue", cause, par_date=par_date)


@dataclass
class Paire:
    """Une paire mesurée, avec sa résolution et la première rédaction qui la cite."""

    cle: tuple
    resolution: Resolution
    code: str                          # code de la rédaction porteuse
    porteuse: str
    num_porteuse: str
    segment: str
    outre_mer: bool
    en_vigueur: bool


def moitie(f: dict[str, Any]) -> int:
    """Moitié (0 ou 1) d'une rédaction, par sa chronique : les rédactions d'un même
    article tombent du même côté. Sert à séparer la moitié sur laquelle une
    grammaire a été mise au point de celle qui l'éprouve."""
    cle = min(f.get("versions") or [f["id"]])
    return int(cle[8:]) % 2 if cle[8:].isdigit() else 0


def paires_compteurs(fiches: Iterable[dict[str, Any]], codes: Iterable[str] = CODES_COMPTEURS,
                     moities: Iterable[int] = (0, 1)) -> tuple[list[Paire], dict[str, Any]]:
    """Paires (code, article, texte cité) des compteurs des `codes`, résolues.

    Rend les paires (une par clé et par périmètre de rédaction porteuse) et
    des comptes annexes : rédactions porteuses, entrées telles qu'écrites,
    autres formules figeant une rédaction. `moities` : les moitiés (`moitie`)
    des rédactions porteuses retenues ; l'index de résolution est toujours
    complet.
    """
    moities = frozenset(moities)
    codes = frozenset(codes)
    index = Index()
    porteuses: list[dict[str, Any]] = []
    autres: collections.Counter[str] = collections.Counter()
    for f in fiches:
        index.ajouter(f)
        if f["code"] in codes and "prose" in f and moitie(f) in moities:
            if porte_compteur(f):
                porteuses.append(f)
            txt = (f.get("prose") or "") + "\n" + "\n".join(c for g in f.get("tableaux") or [] for l in g for c in l)
            for m in RE_AUTRES_FORMULES.finditer(txt):
                autres[" ".join(m.group("forme").lower().split())] += 1
    cache: dict[tuple, Resolution] = {}
    paires: list[Paire] = []
    #: entrée telle qu'écrite (code, article ou plage, texte cité) → (outre-mer, en vigueur, résolue)
    entrees_ecrites: dict[tuple, tuple[bool, bool, bool]] = {}
    for f in sorted(porteuses, key=lambda f: f["id"]):
        om = est_outre_mer(f)
        en_v = _en_vigueur(f["etat"], f["debut"], f["fin"]) is True
        lues: list[tuple[Entree, list]] = []
        for e in entrees(f):
            if e.cause is None and e.reference is not None and e.texte is not None:
                r = e.reference
                code_inconnu = r.code is None or r.code.startswith("inconnu:")
                if r.fin is not None and not plage_plausible(r.debut, r.fin):
                    res_e = [((r.code, f"{r.debut}..{r.fin}", e.texte.cle()), Resolution("non résolue", CAUSE_PLAGE))]
                else:
                    nums = ([r.debut] if r.fin is None or code_inconnu else
                            index.plage(r.code, r.debut, r.fin, a_date=f["debut"], texte=e.texte, sauf=r.sauf))
                    res_e = []
                    for n in nums:
                        cle = (r.code, n, e.texte.cle())
                        if cle not in cache:
                            cache[cle] = (Resolution("non résolue", CAUSE_CODE) if code_inconnu
                                          else resoudre(index, r.code, n, e.texte))
                        res_e.append((cle, cache[cle]))
            else:
                ref = e.reference.debut if e.reference else ""
                res_e = [(("non lue", " ".join(e.segment.split())[:200], ref), Resolution("non résolue", e.cause))]
            lues.append((e, res_e))
        # Le texte cité a produit d'autres articles de la même mention (plage ou
        # énumération d'une phrase, ligne de tableau), pas celui-ci : compteur
        # posé sur un ensemble (Guide de légistique, p. 475).
        mentions: dict[tuple, bool] = collections.defaultdict(bool)
        for e, res_e in lues:
            if e.texte is not None:
                mentions[(e.segment, e.texte.cle())] |= any(res.statut == "résolue" for _, res in res_e)
        for e, res_e in lues:
            if e.texte is not None and mentions[(e.segment, e.texte.cle())]:
                res_e = [(cle, dataclasses.replace(res, cause=CAUSE_ENSEMBLE)
                          if res.cause == CAUSE_NON_PRODUITE else res) for cle, res in res_e]
            ok = all(res.statut == "résolue" for _, res in res_e)
            r = e.reference
            cle_e = ((r.code, r.debut, r.fin, e.texte.cle() if e.texte else None) if r is not None and e.cause is None
                     else ("non lue", " ".join(e.segment.split())[:200], r.debut if r else ""))
            prec = entrees_ecrites.get(cle_e)
            entrees_ecrites[cle_e] = (om or bool(prec and prec[0]), en_v or bool(prec and prec[1]), ok)
            for cle, res in res_e:
                paires.append(Paire(cle, res, f["code"], f["id"], f["num"], e.segment, om, en_v))
    annexes = {"redactions_porteuses": len(porteuses),
               "porteuses_outre_mer": sum(1 for f in porteuses if est_outre_mer(f)),
               "porteuses_en_vigueur": sum(1 for f in porteuses if _en_vigueur(f["etat"], f["debut"], f["fin"]) is True),
               "porteuses_par_code": dict(collections.Counter(f["code"] for f in porteuses)),
               "autres_formules": dict(autres.most_common()),
               "entrees_ecrites": _resume_entrees(entrees_ecrites)}
    return paires, annexes


def _resume_entrees(entrees: dict[tuple, tuple[bool, bool, bool]]) -> dict[str, Any]:
    """Entrées telles qu'écrites, dédoublonnées : une plage n'est résolue que si tous ses articles le sont."""
    out = {}
    for nom, garder in (("outre_mer", lambda om, v: om), ("outre_mer_en_vigueur", lambda om, v: om and v)):
        vals = [ok for om, v, ok in entrees.values() if garder(om, v)]
        n, k = len(vals), sum(vals)
        out[nom] = {"entrees": n, "resolues": k, "taux_pct": round(100 * k / n, 1) if n else None}
    return out


def _resume(paires: list[Paire]) -> dict[str, Any]:
    """Taux et causes sur des paires dédoublonnées par clé."""
    uniques: dict[tuple, Paire] = {}
    for p in paires:
        uniques.setdefault(p.cle, p)
    res = [p.resolution for p in uniques.values()]
    n = len(res)
    ok = sum(1 for r in res if r.statut == "résolue")
    causes = collections.Counter(r.cause for r in res if r.statut != "résolue")
    strict = sum(1 for r in res if r.statut == "résolue" and r.regle == "numéro" and not r.mort_nee_ecartee)
    par_date = sum(1 for r in res if r.statut != "résolue" and r.par_date)
    return {
        "paires": n, "resolues": ok, "taux_pct": round(100 * ok / n, 1) if n else None,
        "causes": dict(causes.most_common()),
        "liens_resolvants": dict(collections.Counter(r.lien for r in res if r.statut == "résolue").most_common()),
        "dates_divergentes": sum(1 for r in res if r.date_divergente),
        "regles": dict(collections.Counter(r.regle for r in res if r.statut == "résolue").most_common()),
        "mort_nees_ecartees": sum(1 for r in res if r.mort_nee_ecartee),
        "non_resolues_qu_une_date_donnerait": par_date,
        # Variante la plus stricte : par le seul numéro du texte cité, sans écarter de
        # rédaction mort-née ni lire la date quand le numéro est une coquille.
        "resolues_numero_seul": strict,
        "taux_numero_seul_pct": round(100 * strict / n, 1) if n else None,
        # Ce qu'ajouterait une règle de date (rédaction en vigueur à la date du texte cité) :
        # hors indicateur, le Guide ne dit pas à partir de quand la rédaction s'applique.
        "taux_avec_regle_de_date_pct": round(100 * (ok + par_date) / n, 1) if n else None,
    }


def mesurer_compteurs(fiches: Iterable[dict[str, Any]], codes: Iterable[str] = CODES_COMPTEURS,
                      exemples: int = 6, graine: int = 4, moities: Iterable[int] = (0, 1)) -> dict[str, Any]:
    """Part des entrées de compteur résolues à une seule rédaction. Indicateur : ≥ 90 %.

    Unité de l'indicateur, fixée avant la mesure (§10 de `docs/07`) : la
    **paire** (code, article, texte cité), plages dépliées, dédoublonnée sur
    toutes les rédactions des codes mesurés, dans le périmètre **outre-mer**
    (rédaction porteuse qui nomme l'outre-mer ou est rangée sous une
    subdivision qui le nomme). Une mention que la grammaire n'a pas lue
    compte comme une paire non résolue. Rendus aussi : les rédactions
    porteuses en vigueur à `DATE_REF`, toutes les mentions (outre-mer ou
    non), chaque code, et les entrées telles qu'écrites (une plage n'y est
    résolue que si tous ses articles le sont).
    """
    paires, annexes = paires_compteurs(fiches, codes, moities)
    om = [p for p in paires if p.outre_mer]
    out: dict[str, Any] = {"date_ref": DATE_REF.isoformat(), **annexes}
    out["indicateur"] = {"seuil_pct": 90.0, "plancher_pct": 70.0, **_resume(om)}
    out["outre_mer_en_vigueur"] = _resume([p for p in om if p.en_vigueur])
    out["toutes_mentions"] = _resume(paires)
    out["par_code"] = {c: _resume([p for p in om if p.code == c]) for c in sorted(set(codes))}
    ex: dict[str, list] = collections.defaultdict(list)
    vus: set[tuple] = set()
    for p in om:
        c = p.resolution.cause
        if c and p.cle not in vus and len(ex[c]) < exemples:
            vus.add(p.cle)
            ex[c].append({"porteuse": p.porteuse, "num_porteuse": p.num_porteuse, "paire": list(p.cle),
                          "par_date": p.resolution.par_date, "segment": " ".join(p.segment.split())[:240]})
    out["exemples_non_resolues"] = dict(ex)
    resolues = sorted({p.cle: p for p in om if p.resolution.statut == "résolue"}.values(), key=lambda p: p.cle)
    rnd = random.Random(graine)
    out["echantillon_resolues"] = [
        {"porteuse": p.porteuse, "num_porteuse": p.num_porteuse, "paire": list(p.cle),
         "redaction": p.resolution.redaction, "lien": p.resolution.lien}
        for p in rnd.sample(resolues, min(10, len(resolues)))]
    return out


# ---------------------------------------------------------------------------
# Fait générateur fiscal : le `NOTA` du CGI et de ses annexes
# ---------------------------------------------------------------------------

#: Bornes lexicales de la population, fixées par l'étude (`MOTIFS_NOTA`, §1.7 de
#: `docs/07`) : les quatre motifs fiscaux. Non retouchées par cette mesure.
MOTIFS_FISCAUX = ("exercices", "au_titre_de", "fait_generateur", "contrats_en_cours")

#: Faits auxquels un `NOTA` rattache l'application, par type. Noms de tête
#: seulement : le complément (« clos », « réalisées », « pour lesquelles la
#: taxe est exigible ») est lu entre le nom et la date.
FAITS: dict[str, str] = {
    "exercice": r"exercices?|périodes?\s+d['’]imposition",
    "imposition": (r"impositions?|revenus?|cotisations?|taxes?|droits?|prélèvements?|contributions?|"
                   r"redevances?|bases?\s+d['’]imposition|années?\s+d['’]imposition|déclarations?|"
                   r"avis\s+d['’]imposition|crédits?\s+d['’]impôts?|réductions?\s+d['’]impôts?|déductions?|"
                   r"amortissements?|résultats?|bénéfices?|plus-values?|moins-values?|gains?|produits?|profits?|"
                   r"dividendes?|intérêts?|distributions?|rémunérations?|salaires?|pensions?|indemnités?|"
                   r"primes?|sommes|loyers?"),
    "opération": (r"opérations?|cessions?|livraisons?|acquisitions?|successions?|donations?|mutations?|"
                  r"transmissions?|faits?\s+générateurs?|dépenses?|versements?|investissements?|souscriptions?|"
                  r"ventes?|actes?|apports?|importations?|exportations?|prestations?|achats?|locations?|"
                  r"travaux|factures?|encaissements?|paiements?|rachats?|retraits?|dons?|demandes?|"
                  r"attributions?|transferts?|fusions?|scissions?|immatriculations?|constructions?|"
                  r"décès|libéralités?|émissions?|échanges?|options?|levées?|remboursements?|recettes?|"
                  r"transactions?|dépôts?|réalisations?|mises?\s+en\s+service|achèvements?"),
    "contrat": r"contrats?|conventions?|baux|bail|engagements?|accords?|polices?|adhésions?|plans?",
}
RE_FAIT = re.compile("|".join(rf"(?P<{k.replace('é', 'e')}>\b(?:{v})\b)" for k, v in FAITS.items()), re.I)
_TYPE = {k.replace("é", "e"): k for k in FAITS}

#: Ce qui introduit le jour d'un fait. « du », « le », « au » seuls n'en sont pas : ils
#: datent aussi bien un texte, un acompte, une réclamation ; seulement « clos le … »,
#: « réalisées le … », et « du … au … ».
_PARTICIPE = (r"(?:clos|ouverts?|arrêtée?s?|intervenue?s?|réalisée?s?|versée?s?|perçue?s?|conclue?s?|"
              r"souscrite?s?|effectuée?s?|ouvertes?|consentie?s?|engagée?s?|payée?s?|achevée?s?|émise?s?)")
_INTRO_JOUR = (r"à\s+compter\s+du|à\s+partir\s+du|après\s+le|postérieurement\s+au|avant\s+le|"
               r"antérieurement\s+au|jusqu['’]au|depuis\s+le|entre\s+le|et\s+le|"
               rf"{_PARTICIPE}\s+(?:le|au)|du(?=\s+{DATE_TXT}\s+(?:au|jusqu))")
_INTRO_AN = (r"au\s+titre\s+(?:de\s+l['’]année|de\s+l['’]exercice|des\s+années|des\s+exercices|de)|"
             r"de\s+l['’]année|des\s+années|au\s+cours\s+de\s+l['’]année|à\s+compter\s+de\s+l['’]année|"
             r"à\s+partir\s+de\s+l['’]année|à\s+compter\s+de|à\s+partir\s+de|pour\s+l['’]année|en|pour|de")
#: Date d'un fait : jour précis, année (imposition, exercice), ou renvoi à une date dite avant.
RE_DATE_FAIT = re.compile(
    rf"(?P<jour>\b(?:{_INTRO_JOUR})\s+(?P<jma>{DATE_TXT}))|"
    rf"(?P<an>\b(?:{_INTRO_AN})\s+(?:l['’]an\s+)?(?P<annee>(?:19|20)\d{{2}})\b(?!\s*-))|"
    r"(?P<renvoi>\b(?:à\s+compter|à\s+partir)\s+de\s+(?:cette|la\s+même|cette\s+même)\s+date)", re.I)
#: Ce qui date un texte, pas un fait : référence de texte et son intitulé, publication au JO.
RE_MASQUE = re.compile(
    rf"(?:{_NATURE}|décision)(?:\s+{_NUM_TEXTE})?(?:\s*(?:QPC|DC))?\s*,?\s*du\s+{DATE_TXT}"
    r"(?:\s+(?:de\s+finances|de\s+financement|rectificative|relative?|portant|pour\s+l['’]|tendant|visant|"
    r"d['’]orientation|de\s+modernisation|de\s+programmation|habilitant|ratifiant|modifiant)[^,;:()]*)?|"
    rf"\bJO(?:RF)?\s+(?:du\s+)?{DATE_TXT}|\b(?:Loi|Décret|Ordonnance)\s+\d{{2,4}}-\d+\s+\d{{4}}-\d{{2}}-\d{{2}}",
    re.I)
RE_DATE_RELATIVE = re.compile(
    r"l['’]année\s+(?:suivant|qui\s+suit)|"
    r"(?:à\s+compter|à\s+partir)\s+de\s+la\s+(?:date\s+d['’]entrée\s+en\s+vigueur|publication|promulgation)|"
    r"lendemain|(?:à\s+compter|à\s+partir)\s+du\s+(?:premier|1er)\s+jour|"
    r"date\s+(?:de\s+)?(?:publication|promulgation|réception)", re.I)
_FIN_PHRASE_NOTA = re.compile(r"\n|(?<=[a-zéèêûôç\d»)\]])\.\s+(?=[A-ZÉÈÀÇ«(])|;")


@dataclass
class FaitDate:
    """Un fait générateur daté, tiré d'un `NOTA` : type, date (ou année), extrait."""

    fait: str                        # exercice, imposition, opération, contrat
    nom: str                         # nom de tête lu (« exercices », « cessions »)
    date: Optional[str]              # ISO, si la date est un jour
    annee: Optional[int]             # si la date est une année (imposition, exercice)
    renvoi: bool                     # « à compter de cette date » : date dite plus haut
    debut: int
    fin: int
    extrait: str


def faits_dates(nota: str, fenetre: int = 160) -> list[FaitDate]:
    """Faits générateurs datés d'un `NOTA`, par une grammaire déterministe.

    Chaque expression de date qui n'appartient pas à une référence de texte
    (« loi n° … du … », « JORF du … ») est rattachée aux noms de fait qui la
    précèdent dans la même phrase, à `fenetre` caractères au plus : le groupe
    court du premier nom introduit (« aux opérations ») jusqu'à la date. « À
    compter de cette date » prend la dernière date de jour non masquée qui
    précède ; sans elle, rien n'est rendu. La relation à la date (« à compter
    du », « jusqu'au », « au plus tard ») n'est pas rendue.
    """
    if not nota:
        return []
    masques = [(m.start(), m.end()) for m in RE_MASQUE.finditer(nota)]

    def masque(i: int) -> bool:
        return any(a <= i < b for a, b in masques)

    fins = [0] + [m.end() for m in _FIN_PHRASE_NOTA.finditer(nota)] + [len(nota) + 1]
    faits = [m for m in RE_FAIT.finditer(nota) if not masque(m.start())]
    out: list[FaitDate] = []
    for d in RE_DATE_FAIT.finditer(nota):
        if masque(d.start()):
            continue
        debut_phrase = max(f for f in fins if f <= d.start())
        avant = [f for f in faits if debut_phrase <= f.start() and f.end() <= d.start()
                 and d.start() - f.end() <= fenetre]
        jour = annee = None
        renvoi = False
        if d.group("jour"):
            mj = RE_DATE.match(d.group("jma"))
            jour = date_iso(*mj.groups()) if mj else None
        elif d.group("an"):
            annee = int(d.group("annee"))
        else:
            # « à compter de cette date » : la dernière date de jour non masquée qui
            # précède, quel que soit son introducteur (« entrent en vigueur le … »).
            renvoi = True
            prec = [x for x in RE_DATE.finditer(nota, 0, d.start()) if not masque(x.start())]
            jour = date_iso(*prec[-1].groups()) if prec else None
        if not avant or (jour is None and annee is None):
            continue
        # Le fait est le groupe nominal qui court du premier nom de fait introduit
        # (« aux opérations », « des exercices », « et aux donations ») jusqu'à la
        # date, sans autre date entre les deux ; à défaut, le nom le plus proche.
        # Son type : « exercice » si un exercice y figure (la règle fiscale se
        # rattache alors à l'exercice), sinon celui du premier nom.
        borne = max([debut_phrase] + [x.end() for x in RE_DATE_FAIT.finditer(nota, debut_phrase, d.start())
                                      if not masque(x.start())])
        groupe = [f for f in avant if f.start() >= borne]
        introduits = [f for f in groupe if _INTRODUIT.search(nota[max(0, f.start() - 12):f.start()])]
        tete = introduits[0] if introduits else avant[-1]
        noms = [f for f in groupe if f.start() >= tete.start()] or [tete]
        types = [_TYPE[next(k for k, v in f.groupdict().items() if v)] for f in noms]
        fait = "exercice" if "exercice" in types else types[0]
        out.append(FaitDate(fait, tete.group(0), jour, annee, renvoi, tete.start(), d.end(),
                            nota[tete.start():d.end()]))
    return out


#: Article ou préposition qui introduit l'objet d'une règle d'application.
_INTRODUIT = re.compile(r"(?:\baux?|\bà\s+l['’]|\bà\s+la|\bdes|\bles|\bpour\s+les|\bl['’]|\bla|\ble|\bdu)\s*$", re.I)


def _motifs(nota: str) -> list[re.Match]:
    return [m for k in MOTIFS_FISCAUX for m in MOTIFS_NOTA[k].finditer(nota)]


CAUSES_NOTA = (
    ("date fixée par décret", RE_DATE_DECRET),
    ("date relative à un autre événement (publication, année suivante…)", RE_DATE_RELATIVE),
    ("renvoi « à compter de cette date » sans date qui précède", re.compile(r"(?:cette|même)\s+date", re.I)),
)


def classer_nota(nota: str) -> dict[str, Any]:
    """Faits datés d'un `NOTA` à motif fiscal, couverture et, sinon, cause de l'échec."""
    paires = faits_dates(nota)
    motifs = _motifs(nota)
    couverts = [m for m in motifs if any(p.debut <= m.end() and m.start() <= p.fin for p in paires)]
    cause = None
    if not paires:
        for nom, rx in CAUSES_NOTA:
            if rx.search(nota):
                cause = nom
                break
        else:
            cause = ("fait nommé sans date de fait dans sa phrase" if RE_DATE_FAIT.search(nota) or RE_DATE.search(nota)
                     else "aucune date : la borne lexicale n'a pas ici de sens temporel")
    return {"paires": paires, "motifs": len(motifs), "motifs_couverts": len(couverts),
            "couvert": bool(paires), "couvert_strict": bool(paires) and len(couverts) == len(motifs),
            "cause": cause}


def mesurer_fait_generateur(fiches: Iterable[dict[str, Any]], codes: Iterable[str] = CODES_FISCAUX,
                            moities: Iterable[int] = (0, 1), echantillon: int = 30,
                            graine: int = 2026) -> dict[str, Any]:
    """Part des `NOTA` à motif fiscal dont la grammaire tire un fait et une date. Indicateur : ≥ 95 %.

    Population (fixée avant la mesure) : rédactions du CGI et de ses annexes
    I à IV dont le `NOTA` porte l'un des quatre motifs fiscaux de
    `MOTIFS_NOTA`. Couverture, au sens de l'indicateur : au moins une paire
    (fait, date). Couverture stricte, rendue aussi : chaque occurrence d'un
    motif tombe dans une paire. Rendus : par code, en vigueur à `DATE_REF`,
    textes de `NOTA` distincts, causes des échecs, et un échantillon tiré au
    sort de `NOTA` couverts pour le contrôle à la main.
    """
    codes = frozenset(codes)
    moities = frozenset(moities)
    lignes: list[dict[str, Any]] = []
    total = collections.Counter()
    for f in fiches:
        if f["code"] not in codes or moitie(f) not in moities:
            continue
        total["redactions"] += 1
        nota = f.get("nota") or ""
        if nota:
            total["avec_nota"] += 1
        if not nota or not _motifs(nota):
            continue
        c = classer_nota(nota)
        lignes.append({"id": f["id"], "num": f["num"], "code": f["code"],
                       "en_vigueur": _en_vigueur(f["etat"], f["debut"], f["fin"]) is True,
                       "nota": nota, **c})

    def resume(ls: list[dict[str, Any]]) -> dict[str, Any]:
        n = len(ls)
        ok = sum(1 for l in ls if l["couvert"])
        strict = sum(1 for l in ls if l["couvert_strict"])
        types = collections.Counter(p.fait for l in ls for p in l["paires"][:1])
        precision = collections.Counter("jour" if p.date else "année" for l in ls for p in l["paires"][:1])
        return {"notas": n, "couverts": ok, "taux_pct": round(100 * ok / n, 1) if n else None,
                "couverts_strict": strict, "taux_strict_pct": round(100 * strict / n, 1) if n else None,
                "causes": dict(collections.Counter(l["cause"] for l in ls if not l["couvert"]).most_common()),
                "premier_fait": dict(types.most_common()), "precision_date": dict(precision.most_common()),
                "renvois": sum(1 for l in ls for p in l["paires"] if p.renvoi)}

    distincts: dict[str, dict] = {}
    for l in lignes:
        distincts.setdefault(l["nota"], l)
    out: dict[str, Any] = {"date_ref": DATE_REF.isoformat(), **total,
                           "indicateur": {"seuil_pct": 95.0, **resume(lignes)},
                           "en_vigueur": resume([l for l in lignes if l["en_vigueur"]]),
                           "textes_distincts": resume(list(distincts.values())),
                           "par_code": {c: resume([l for l in lignes if l["code"] == c]) for c in sorted(codes)}}
    echecs = [l for l in distincts.values() if not l["couvert"]]
    out["echecs"] = [{"id": l["id"], "num": l["num"], "cause": l["cause"], "nota": l["nota"][:400]}
                     for l in echecs]
    couverts = sorted((l for l in distincts.values() if l["couvert"]), key=lambda l: l["id"])
    rnd = random.Random(graine)
    out["echantillon"] = [
        {"id": l["id"], "num": l["num"],
         "paires": [{"fait": p.fait, "nom": p.nom, "date": p.date, "annee": p.annee, "extrait": p.extrait}
                    for p in l["paires"]],
         "nota": l["nota"][:600]}
        for l in rnd.sample(couverts, min(echantillon, len(couverts)))]
    return out


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------


def _fiches(cache: Optional[Path], travailleurs: int) -> Iterator[dict[str, Any]]:
    """Rédactions des codes : depuis le cache s'il existe, sinon lues en flux sur le miroir
    (et écrites dans le cache si un chemin est donné)."""
    if cache is not None and cache.exists():
        yield from lire_cache(cache)
        return
    flux = collecter(Mirror(), (*CODES_COMPTEURS, *CODES_FISCAUX), travailleurs=travailleurs, verbeux=True)
    if cache is None:
        yield from flux
        return
    ecrire_cache(flux, cache)
    yield from lire_cache(cache)


def _sans_objets(x: Any) -> Any:
    if dataclasses.is_dataclass(x):
        return _sans_objets(dataclasses.asdict(x))
    if isinstance(x, dict):
        return {str(k): _sans_objets(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_sans_objets(v) for v in x]
    return x


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m juris.corpus.mesures_elargissement",
                                 description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collecter", help="rédactions des codes, en flux, vers un cache JSON Lines (hors dépôt)")
    c.add_argument("--cache", type=Path, required=True)
    c.add_argument("--travailleurs", type=int, default=4)
    for nom, aide in (("compteurs", "compteurs outre-mer du CMF et du CGCT : part des paires résolues"),
                      ("fait-generateur", "NOTA fiscaux du CGI et annexes : part dont on tire un fait et une date")):
        m = sub.add_parser(nom, help=aide)
        m.add_argument("--cache", type=Path, default=None,
                       help="cache de `collecter` ; absent : lu en flux sur le miroir (≈ 6 min), puis écrit")
        m.add_argument("--moitie", type=int, choices=(0, 1), default=None,
                       help="moitié des rédactions (0 : mise au point de la grammaire, 1 : épreuve)")
        m.add_argument("--travailleurs", type=int, default=4)
    a = ap.parse_args(argv)
    if a.cmd == "collecter":
        n = ecrire_cache(collecter(Mirror(), (*CODES_COMPTEURS, *CODES_FISCAUX),
                                   travailleurs=a.travailleurs, verbeux=True), a.cache)
        print(f"{n} rédactions écrites dans {a.cache}")
        return 0
    moities = (0, 1) if a.moitie is None else (a.moitie,)
    fiches = _fiches(a.cache, a.travailleurs)
    if a.cmd == "compteurs":
        out = mesurer_compteurs(fiches, moities=moities)
    else:
        out = mesurer_fait_generateur(fiches, moities=moities)
    print(json.dumps(_sans_objets(out), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
