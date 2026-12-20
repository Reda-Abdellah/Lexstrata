"""Étage 1 — LEGI (codes et textes consolidés) : XML → nœuds et arêtes.

Même méthode que KALI (`stage1_kali.py`) : déterministe, sans LLM, tout ce
qui est structuré dans la source en est extrait tel quel. Ce qui change est
la forme du fonds, relevée sur les XML de l'instantané du 8 novembre 2026
(§4 bis de `docs/03`) :

    <catégorie>/LEGI/TEXT/…/LEGITEXT000006072050/   un texte : ici, le Code du travail
    ├── texte/version/LEGITEXT….xml                 titre, état, dates du texte
    ├── texte/struct/LEGITEXT….xml                  ses subdivisions de premier niveau
    ├── section_ta/LEGI/SCTA/…/LEGISCTA….xml        une subdivision et ce qu'elle contient
    └── article/LEGI/ARTI/…/LEGIARTI….xml           une rédaction d'article

Le fichier d'un article ou d'une section est rangé **sous le répertoire de
son texte**. Le périmètre (le Code du travail seul) se lit donc sur le
chemin, sans ouvrir le XML : sur 2,8 millions de fichiers, c'est ce qui rend
l'ingestion d'un seul code peu coûteuse. Ce périmètre vient de la
déclaration du cookbook (`params.textes`), jamais d'une constante ici.

L'ancien Code du travail (avant la recodification du 1er mai 2008) n'est pas
un autre texte : la source le publie dans le même `LEGITEXT000006072050`,
sous trois subdivisions « … ancienne ». Il est donc ingéré avec le reste, et
`path` le dit à chaque article.

Le `NOTA` d'un article ou d'un texte (`NOTA/CONTENU`) est gardé à part du
texte, sur la rédaction (`NormNode.nota`, DATA-13) : c'est là que la source
écrit des dates d'application que `DATE_DEBUT` n'a pas. Il n'est pas
interprété ici ; `juris/query/nota.py` le lit.

Identifiants : `legi_arti:LEGIARTI…`, `legi_scta:LEGISCTA…`, `legi_text:LEGITEXT…`.
"""
from __future__ import annotations

import collections
import json
import re
import tarfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Optional
from xml.etree import ElementTree as ET

from ...schemas.common import (
    DILA_OPEN_END,
    EdgeKind,
    Fond,
    LegalState,
    NodeKind,
    Provenance,
    Validity,
    content_hash,
    normalize_dila_date,
)
from ...schemas.norm import NormEdge, NormNode, Rattachement, Scope, TypeRattachement
from ..rattachement import niveau_code
from .stage1_kali import flatten_text

# ---------------------------------------------------------------------------
# Identifiants
# ---------------------------------------------------------------------------

_DILA_ID_RE = re.compile(r"^(?P<fond>[A-Z]{4})(?P<nature>[A-Z]{4})\d+$")


def node_id(raw: Optional[str]) -> Optional[str]:
    """`LEGIARTI000006900887` → `legi_arti:LEGIARTI000006900887`.

    Règle générale des identifiants DILA : quatre lettres de fonds, quatre de
    nature, des chiffres. Elle rend les préfixes de la table KALI
    (`kali_arti`, `kali_text`, `kali_scta`, `kali_cont`) et nomme une cible
    hors fonds selon son propre fonds (`jorf_text:JORFTEXT…`). Un identifiant
    d'une autre forme garde le préfixe `legi_unk`, comme `kali_unk` sur KALI.
    """
    if not raw:
        return None
    raw = raw.strip()
    if not raw:
        return None
    m = _DILA_ID_RE.match(raw)
    if m:
        return f"{m['fond'].lower()}_{m['nature'].lower()}:{raw}"
    return f"legi_unk:{raw}"


# ---------------------------------------------------------------------------
# Utilitaires XML
# ---------------------------------------------------------------------------


def _txt(el: Optional[ET.Element]) -> Optional[str]:
    if el is None or el.text is None:
        return None
    v = " ".join(el.text.split())
    return v or None


def _parse_date(raw: Optional[str]) -> Optional[date]:
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None


def _interval(start: Optional[date], end: Optional[date], what: str) -> tuple[Validity, list[str]]:
    """Intervalle normalisé, et les anomalies qu'il porte.

    La sentinelle `2999-01-01` en fin est la règle (borne ouverte) ; en début,
    elle dit que la source ne date pas l'entrée en vigueur : c'est consigné,
    la borne devient `None` et la requête la déclarera non déterminable.
    """
    anomalies: list[str] = []
    if start is not None and start >= DILA_OPEN_END:
        anomalies.append(f"{what}debut_sentinelle")
    validity, anom = Validity.coerce(normalize_dila_date(start), normalize_dila_date(end))
    if anom:
        anomalies.append(what + anom)
    return validity, anomalies


def _state(raw: Optional[str]) -> tuple[LegalState, list[str]]:
    """État juridique ; un état que le vocabulaire ne connaît pas est consigné."""
    state = LegalState.parse(raw)
    if state is LegalState.INCONNU and raw and raw.strip().upper() != "INCONNU":
        return state, [f"etat_inconnu:{raw.strip()}"]
    return state, []


def lire_nota(root: ET.Element) -> str:
    """Le `NOTA` d'un article ou d'un texte, normalisé comme le texte (DATA-13).

    Rend `''` quand le fichier n'en porte pas ou qu'il est vide : la source a
    été lue, et elle se tait. Un `NOTA` fait seulement de `<br/>` ou d'un
    paragraphe vide (L. 2253-1, `LEGIARTI000035627428`) est vide. `None` est
    réservé à « non lu » (subdivision, KALI, base antérieure), que le parseur
    ne rend jamais ici.
    """
    return flatten_text(root.find("./NOTA/CONTENU")) or ""


def _tm_chain(texte: Optional[ET.Element], at: Optional[date]) -> list[tuple[str, str]]:
    """Chemin des subdivisions (`CONTEXTE/TEXTE/TM/TM/…`), de la racine à la feuille.

    Un niveau peut porter plusieurs `TITRE_TM` quand l'intitulé de la
    subdivision a changé : on garde celui qui couvre la date `at` (début de
    la rédaction), à défaut le dernier publié. Rend `(id, titre)`.
    """
    out: list[tuple[str, str]] = []
    if texte is None:
        return out
    level = texte.find("TM")
    while level is not None:
        titres = level.findall("TITRE_TM")
        chosen = None
        if at is not None:
            for t in titres:
                v = Validity.coerce(
                    normalize_dila_date(_parse_date(t.get("debut"))),
                    normalize_dila_date(_parse_date(t.get("fin"))),
                )[0]
                if v.covers(at):
                    chosen = t
        if chosen is None and titres:
            chosen = titres[-1]
        if chosen is not None:
            out.append(((chosen.get("id") or "").strip(), _txt(chosen) or ""))
        level = level.find("TM")
    return out


# ---------------------------------------------------------------------------
# Liens : le vocabulaire `typelien` de LEGI, relevé sur le Code du travail
# ---------------------------------------------------------------------------

#: Ce que devient un `LIEN` selon son type : `(nature de l'arête, nommé à
#: rebours)`. Un `typelien` nomme une relation de la source vers la cible du
#: lien, et `sens` dit quel bout est le fichier courant. LEGI publie chaque
#: relation sous deux noms : `MODIFIE` (la source modifie la cible) et
#: `MODIFICATION` (la source *est modifiée par* la cible), de même `ABROGE` /
#: `ABROGATION`, `CONCORDE` / `CONCORDANCE`. Relevé sur les XML : la version
#: d'un article porte « modifiée par l'ordonnance X » tantôt en
#: `MODIFIE` + `sens="cible"`, tantôt en `MODIFICATION` + `sens="source"`.
#: L'arête est toujours orientée de l'auteur vers l'objet (texte modificateur
#: → article ; ancien article → nouveau).
#:
#: `CONCORDE` est la table de concordance de la recodification de 2008 (et
#: des renumérotations suivantes) : ancien article → article qui le reprend.
#: Ce n'est pas une rédaction du même article (`remplace_version`) : deux
#: chroniques distinctes, reliées.
#:
#: Un type absent de cette table (`CREE`, `CODIFICATION`, `TRANSFERT`, …)
#: n'émet pas d'arête : il est compté par `releve()`, pas deviné ici.
LIEN_KIND: dict[str, tuple[EdgeKind, bool]] = {
    "CITATION": (EdgeKind.CITE, False),
    "MODIFIE": (EdgeKind.MODIFIE, False),
    "MODIFICATION": (EdgeKind.MODIFIE, True),
    "ABROGE": (EdgeKind.ABROGE, False),
    "ABROGATION": (EdgeKind.ABROGE, True),
    "CONCORDE": (EdgeKind.CONCORDE, False),
    "CONCORDANCE": (EdgeKind.CONCORDE, True),
}

#: Bout d'un lien qui désigne un article. Une concordance vers le texte
#: entier (« Code du travail L122-26 alinéa 9 », `id` = le LEGITEXT) ne
#: désigne aucun article : pas d'arête.
_ARTICLE_RE = re.compile(r"^[A-Z]{4}ARTI\d+$")


# ---------------------------------------------------------------------------
# Parseur
# ---------------------------------------------------------------------------


class LegiParser:
    """Transforme les XML d'une archive LEGI en nœuds et arêtes, dans un périmètre déclaré.

    `textes` : identifiants `LEGITEXT…` à ingérer, lus dans la déclaration
    du cookbook (`params`). Obligatoire : LEGI entier compte 2,8 millions de
    fichiers, et un périmètre oublié ne doit pas se traduire par l'ingestion
    de tout le fonds.
    """

    def __init__(self, provenance_factory, *, textes: Iterable[str]) -> None:
        #: `provenance_factory(path_in_archive, raw_bytes) -> Provenance`
        self._prov = provenance_factory
        self.textes = tuple(t.strip() for t in textes if t and t.strip())
        if not self.textes:
            raise ValueError("LegiParser : `textes` vide, le périmètre doit être déclaré")
        for t in self.textes:
            if not t.startswith("LEGITEXT"):
                raise ValueError(f"LegiParser : « {t} » n'est pas un identifiant LEGITEXT")
        self._dirs = tuple(f"/{t}/" for t in self.textes)
        #: Ce que le parseur a vu, pour les tests et `releve()` ; `build` ne le rapporte pas.
        self.compteurs: collections.Counter[str] = collections.Counter()

    @property
    def perimetre(self) -> tuple[str, ...]:
        """Les unités du périmètre déclaré : `build` consigne celles qu'il a
        rejouées pour chaque archive, et ne relit que celles qui manquent (DATA-14)."""
        return self.textes

    def restreindre(self, textes: Iterable[str]) -> None:
        """Ne lit plus que `textes`, sous-ensemble du périmètre déclaré.

        Pour un rejeu partiel : les textes ajoutés à la déclaration, sur une
        archive déjà rejouée pour les autres. Seule la lecture se restreint ;
        le contrôle du texte déclaré dans le XML (`texte_hors_perimetre`)
        reste celui du périmètre entier, pour qu'un rejeu partiel écrive ce
        qu'un rejeu complet écrirait.
        """
        voulus = {t.strip() for t in textes}
        hors = voulus - set(self.textes)
        if not voulus or hors:
            raise ValueError(f"LegiParser : restriction hors du périmètre déclaré : {sorted(hors)}")
        self._dirs = tuple(f"/{t}/" for t in self.textes if t in voulus)

    def in_scope(self, path: str) -> bool:
        """Le fichier est-il rangé sous un texte déclaré (et lu) ? Lu sur le chemin seul."""
        return any(d in path for d in self._dirs)

    # -- dispatch ---------------------------------------------------------

    def parse(self, path: str, raw: bytes) -> tuple[list[NormNode], list[NormEdge]]:
        if not self.in_scope(path):
            self.compteurs["hors_perimetre"] += 1
            return [], []
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            self.compteurs["xml_illisible"] += 1
            return [], []
        prov = self._prov(path, raw)
        tag = root.tag.upper()
        self.compteurs[tag] += 1
        if tag == "ARTICLE":
            return self._article(root, prov)
        if tag == "SECTION_TA":
            return self._section(root, prov)
        if tag == "TEXTE_VERSION":
            return self._texte(root, prov)
        if tag == "TEXTELR":
            return self._texte_struct(root)
        self.compteurs["racine_inconnue"] += 1
        return [], []

    def _cid_anomalies(self, cid: Optional[str]) -> list[str]:
        """Le texte que le XML déclare est-il celui que son chemin désigne ?"""
        if cid in self.textes:
            return []
        return [f"texte_hors_perimetre:{cid or 'absent'}"]

    # -- article ----------------------------------------------------------

    def _article(self, root: ET.Element, prov: Provenance):
        ident = node_id(_txt(root.find("./META/META_COMMUN/ID")))
        meta = root.find("./META/META_SPEC/META_ARTICLE")
        if ident is None or meta is None:
            self.compteurs["article_sans_id"] += 1
            return [], []

        state, anomalies = _state(_txt(meta.find("ETAT")))
        d0 = _parse_date(_txt(meta.find("DATE_DEBUT")))
        d1 = _parse_date(_txt(meta.find("DATE_FIN")))
        if (state is LegalState.MODIFIE_MORT_NE and d0 and d1
                and d0 < DILA_OPEN_END and d1 < d0):
            # Rédaction « mort-née » : remplacée avant d'entrer en vigueur. La
            # source l'écrit par une fin antérieure au début, et l'état le dit.
            # L'intervalle est vide (jamais en vigueur) au lieu d'être ouvert
            # (`Validity.coerce` neutraliserait la fin) ; les dates brutes
            # restent dans l'anomalie.
            validity, anom = Validity(start=d0, end=d0), [f"mort_ne:{d0}>{d1}"]
        else:
            validity, anom = _interval(d0, d1, "")
            if (state is LegalState.MODIFIE_MORT_NE and validity.start and validity.end
                    and validity.end > validity.start):
                # Mort-née d'après son état, mais publiée avec une durée : la
                # source se contredit. Intervalle gardé tel quel, consigné.
                anom.append(f"mort_ne_avec_duree:{validity.start}<{validity.end}")
        anomalies += anom

        texte = root.find("./CONTEXTE/TEXTE")
        cid = (texte.get("cid") or "").strip() if texte is not None else None
        anomalies += self._cid_anomalies(cid)
        titre_txt = _txt(texte.find("TITRE_TXT")) if texte is not None else None
        chain = _tm_chain(texte, validity.start)

        parents = [p for p in (node_id(cid), node_id(chain[-1][0]) if chain else None) if p]
        num = _txt(meta.find("NUM"))
        # Niveau (DATA-10) : la lettre du numéro, sinon la partie du code ;
        # une lettre que la partie contredit est consignée.
        niveau, anom_niveau = niveau_code(num, chain[0][1] if chain else None)
        if anom_niveau:
            anomalies.append(anom_niveau)
        text = flatten_text(root.find("./BLOC_TEXTUEL/CONTENU"))
        node = NormNode(
            node_id=ident,
            fond=Fond.LEGI,
            kind=NodeKind.ARTICLE,
            num=num,
            # Un article LEGI n'a pas d'intitulé propre : celui-ci est dérivé
            # du numéro, comme Légifrance l'affiche (« Article L1225-8 »).
            title=f"Article {num}" if num else None,
            text=text,
            text_hash=content_hash(text) if text else None,
            nota=lire_nota(root),
            state=state,
            validity=validity,
            scope=Scope(
                code=cid or None, niveau=niveau,
                rattachements=[Rattachement(type=TypeRattachement.CODE, code=cid,
                                            origine="CONTEXTE/TEXTE@cid")] if cid else [],
            ),
            parents=parents,
            path=[b for b in [titre_txt, *(t for _, t in chain)] if b],
            anomalies=anomalies,
            provenance=prov,
        )
        edges = self._version_edges(root)
        edges += self._link_edges(root, ident, validity)
        return [node], edges

    def _version_edges(self, root: ET.Element) -> list[NormEdge]:
        """Chaîne des rédactions d'un même article (`VERSIONS/VERSION/LIEN_ART`).

        Même forme que sur KALI, et même usage : l'étage 3 en prend les
        composantes connexes pour former les chroniques.
        """
        liens = root.findall("./VERSIONS/VERSION/LIEN_ART")
        if len(liens) < 2:
            return []
        ordered = sorted(
            liens, key=lambda e: (_parse_date(e.get("debut")) or date.min, e.get("id") or "")
        )
        out: list[NormEdge] = []
        for prev, nxt in zip(ordered, ordered[1:]):
            a, b = node_id(prev.get("id")), node_id(nxt.get("id"))
            if not a or not b or a == b:
                continue
            out.append(NormEdge(
                src=a, dst=b, kind=EdgeKind.REMPLACE_VERSION,
                validity=Validity(start=normalize_dila_date(_parse_date(nxt.get("debut")))),
            ))
        return out

    def _link_edges(self, root: ET.Element, ident: str, validity: Validity) -> list[NormEdge]:
        """Liens typés de `<LIENS>`, orientés de l'auteur vers l'objet.

        La cible est l'article quand la source le nomme (`id`), le texte
        sinon (`cidtexte`) : sur KALI, le parseur garde le texte seul et perd
        l'article cité.
        """
        out: list[NormEdge] = []
        for lien in root.findall("./LIENS/LIEN"):
            typ = (lien.get("typelien") or "").strip().upper()
            sens = (lien.get("sens") or "").strip()
            self.compteurs[f"lien:{typ}:{sens}"] += 1
            if typ not in LIEN_KIND or sens not in ("source", "cible"):
                continue
            kind, a_rebours = LIEN_KIND[typ]
            raw = (lien.get("id") or "").strip() or (lien.get("cidtexte") or "").strip()
            if kind is EdgeKind.CONCORDE and not _ARTICLE_RE.match(raw):
                continue
            other = node_id(raw)
            if other is None or other == ident:
                continue
            # Le fichier courant est l'auteur si la relation part de lui
            # (`sens="source"`) et se lit à l'endroit, ou si elle arrive à lui
            # et se lit à rebours.
            auteur = (sens == "source") != a_rebours
            src, dst = (ident, other) if auteur else (other, ident)
            label = " ".join((lien.text or "").split()) or None
            out.append(NormEdge(src=src, dst=dst, kind=kind, validity=validity, label=label))
        return out

    # -- section ----------------------------------------------------------

    def _section(self, root: ET.Element, prov: Provenance):
        ident = node_id(_txt(root.find("./ID")))
        if ident is None:
            self.compteurs["section_sans_id"] += 1
            return [], []
        title = _txt(root.find("./TITRE_TA"))
        texte = root.find("./CONTEXTE/TEXTE")
        cid = (texte.get("cid") or "").strip() if texte is not None else None
        titre_txt = _txt(texte.find("TITRE_TXT")) if texte is not None else None
        chain = _tm_chain(texte, None)
        parents = [p for p in (node_id(cid), node_id(chain[-1][0]) if chain else None) if p]
        node = NormNode(
            node_id=ident,
            fond=Fond.LEGI,
            kind=NodeKind.SECTION,
            title=title,
            state=LegalState.SANS_OBJET,
            # Le fichier d'une subdivision ne la date pas : ses bornes sont sur
            # le lien qui la rattache à son parent, donc sur l'arête `contient`.
            validity=Validity(),
            scope=Scope(code=cid or None),
            parents=parents,
            path=[b for b in [titre_txt, *(t for _, t in chain), title] if b],
            anomalies=self._cid_anomalies(cid),
            provenance=prov,
        )
        return [node], self._struct_edges(root.find("./STRUCTURE_TA"), ident)

    def _struct_edges(self, struct: Optional[ET.Element], ident: str) -> list[NormEdge]:
        """Arêtes `contient`, datées par les bornes du lien (`debut`, `fin`).

        Un article ou une subdivision entre dans un code et en sort au fil des
        réformes : l'arête porte l'intervalle, pas seulement l'appartenance.
        La cible est la rédaction nommée (`id`), celle dont le fichier existe.
        """
        if struct is None:
            return []
        out: list[NormEdge] = []
        for el in list(struct.findall("LIEN_SECTION_TA")) + list(struct.findall("LIEN_ART")):
            dst = node_id(el.get("id"))
            if not dst:
                continue
            validity, _ = _interval(_parse_date(el.get("debut")), _parse_date(el.get("fin")), "")
            label = el.get("num") if el.tag == "LIEN_ART" else _txt(el)
            out.append(NormEdge(
                src=ident, dst=dst, kind=EdgeKind.CONTIENT, validity=validity,
                label=(label or "").strip() or None,
            ))
        return out

    # -- texte ------------------------------------------------------------

    def _texte(self, root: ET.Element, prov: Provenance):
        ident_raw = _txt(root.find("./META/META_COMMUN/ID"))
        ident = node_id(ident_raw)
        ver = root.find("./META/META_SPEC/META_TEXTE_VERSION")
        if ident is None or ver is None:
            self.compteurs["texte_sans_id"] += 1
            return [], []
        state, anomalies = _state(_txt(ver.find("ETAT")))
        validity, anom = _interval(
            _parse_date(_txt(ver.find("DATE_DEBUT"))), _parse_date(_txt(ver.find("DATE_FIN"))), ""
        )
        anomalies += anom + self._cid_anomalies(ident_raw)
        title = _txt(ver.find("TITREFULL")) or _txt(ver.find("TITRE"))
        node = NormNode(
            node_id=ident,
            fond=Fond.LEGI,
            kind=NodeKind.TEXTE,
            num=_txt(root.find("./META/META_SPEC/META_TEXTE_CHRONICLE/NUM")),
            title=title,
            nota=lire_nota(root),
            state=state,
            validity=validity,
            scope=Scope(code=ident_raw),
            path=[t for t in [_txt(ver.find("TITRE"))] if t],
            anomalies=anomalies,
            provenance=prov,
        )
        return [node], []

    def _texte_struct(self, root: ET.Element):
        """`texte/struct` : les subdivisions de premier niveau, datées. Pas de nœud
        (il doublonnerait celui de `texte/version`), des arêtes seulement."""
        ident = node_id(_txt(root.find("./META/META_COMMUN/ID")))
        if ident is None:
            self.compteurs["texte_sans_id"] += 1
            return [], []
        return [], self._struct_edges(root.find("./STRUCT"), ident)


# ---------------------------------------------------------------------------
# Relevé : la structure du fonds, mesurée sur les XML (§4 bis de `docs/03`)
# ---------------------------------------------------------------------------

_NUM_RE = re.compile(r"^(?P<part>[LRDA])\*?(?P<head>\d+)(?:-|$)")


def _num_forme(num: Optional[str]) -> str:
    """Forme d'un numéro d'article du Code du travail.

    Nouveau code (depuis le 1er mai 2008) : quatre chiffres avant le premier
    tiret (`L1221-1`). Ancien code : trois (`L122-14-3`). Le reste est rangé
    à part plutôt que deviné.
    """
    if not num:
        return "absent"
    m = _NUM_RE.match(num.replace(" ", "").replace(".", ""))
    if not m:
        return "autre"
    head = m["head"]
    if len(head) == 4:
        return f"{m['part']}_4_chiffres"
    if len(head) == 3:
        return f"{m['part']}_3_chiffres"
    return f"{m['part']}_{len(head)}_chiffres"


def releve(archive: Path | str, textes: Iterable[str]) -> dict[str, Any]:
    """Relève la structure d'un texte LEGI dans une archive, en flux, sans base.

    Ce que compte le §4 bis de `docs/03` : natures de fichiers, états,
    sentinelles de dates, nombre de rédactions, types de liens, formes de
    numéros, subdivisions de premier niveau, intitulés multiples, notes.
    Un passage sur l'instantané global (1,2 Go) prend quelques minutes.
    """
    textes = tuple(textes)
    dirs = tuple(f"/{t}/" for t in textes)
    c: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    with tarfile.open(archive, "r:gz") as tf:
        while (m := tf.next()) is not None:
            tf.members = []          # en flux, sans garder les en-têtes (voir `Mirror.iter_members`)
            if not m.isfile():
                continue
            c["fichiers"]["archive"] += 1
            if not m.name.endswith(".xml") or not any(d in m.name for d in dirs):
                continue
            fh = tf.extractfile(m)
            if fh is None:
                continue
            try:
                root = ET.fromstring(fh.read())
            except ET.ParseError:
                c["fichiers"]["xml_illisible"] += 1
                continue
            tag = root.tag.upper()
            c["racine"][tag] += 1
            if tag == "SECTION_TA":
                texte = root.find("./CONTEXTE/TEXTE")
                cid = texte.get("cid") if texte is not None else None
                c["cid_conforme"][str(cid in textes)] += 1
                continue
            if tag != "ARTICLE":
                continue
            meta = root.find("./META/META_SPEC/META_ARTICLE")
            if meta is None:
                c["article"]["sans_meta"] += 1
                continue
            etat = _txt(meta.find("ETAT")) or "absent"
            c["etat"][etat] += 1
            debut, fin = _txt(meta.find("DATE_DEBUT")), _txt(meta.find("DATE_FIN"))
            c["date_debut"]["2999-01-01" if debut == "2999-01-01" else ("absente" if not debut else "datee")] += 1
            c["date_fin"]["2999-01-01" if fin == "2999-01-01" else ("absente" if not fin else "datee")] += 1
            d0, d1 = _parse_date(debut), _parse_date(fin)
            if d0 and d1 and d1 < d0:
                c["date_fin"]["inversee"] += 1
            if d0 and d1 and d0 == d1:
                c["date_fin"]["egale_au_debut"] += 1
            c["etat_x_fin"][f"{etat}:{'ouverte' if fin == '2999-01-01' else 'datee'}"] += 1
            num = _txt(meta.find("NUM"))
            c["num_forme"][_num_forme(num)] += 1
            c["type"][_txt(meta.find("TYPE")) or "absent"] += 1
            texte = root.find("./CONTEXTE/TEXTE")
            cid = texte.get("cid") if texte is not None else None
            c["cid_conforme"][str(cid in textes)] += 1
            chain = _tm_chain(texte, d0)
            c["partie"][chain[0][1] if chain else "aucune"] += 1
            c["profondeur"][len(chain)] += 1
            level = texte.find("TM") if texte is not None else None
            multi = 0
            while level is not None:
                multi += len(level.findall("TITRE_TM")) > 1
                level = level.find("TM")
            c["intitules_multiples"][str(multi > 0)] += 1
            n_versions = len(root.findall("./VERSIONS/VERSION/LIEN_ART"))
            c["versions"][min(n_versions, 10)] += 1
            debuts = [v.get("debut") for v in root.findall("./VERSIONS/VERSION/LIEN_ART")]
            c["versions_meme_debut"][str(len(debuts) != len(set(debuts)))] += 1
            nota = flatten_text(root.find("./NOTA/CONTENU"))
            c["nota"][str(bool(nota))] += 1
            c["texte"]["vide" if not flatten_text(root.find("./BLOC_TEXTUEL/CONTENU")) else "present"] += 1
            for lien in root.findall("./LIENS/LIEN"):
                c["lien"][f"{lien.get('typelien')}:{lien.get('sens')}"] += 1
    return {k: dict(v.most_common()) for k, v in c.items()}


# ---------------------------------------------------------------------------
# Mesure : ce que KALI cite du code, dans les XML bruts (§2.7 de `docs/02`)
# ---------------------------------------------------------------------------


def citations_kali(archives: Iterable[Path | str], cid: str, db=None) -> dict[str, Any]:
    """Liens `LIEN` des articles KALI vers le texte LEGI `cid`, lus dans les XML.

    La base ne les montre pas : le parseur KALI vise `cidtexte`, si bien que
    toutes les citations d'un article vers le code s'y confondent en une
    arête. Les archives sont rejouées dans l'ordre donné, la dernière version
    d'un fichier d'article l'emportant, comme dans la base. Avec `db` (base
    où LEGI est ingéré), compte les liens dont la rédaction citée y est.
    """
    par_article: dict[str, list[tuple[str, str]]] = {}
    sans_cible: dict[str, list[str]] = {}
    for arc in archives:
        with tarfile.open(arc, "r:gz") as tf:
            while (m := tf.next()) is not None:
                tf.members = []
                if not m.isfile() or "/article/" not in m.name or not m.name.endswith(".xml"):
                    continue
                fh = tf.extractfile(m)
                if fh is None:
                    continue
                try:
                    root = ET.fromstring(fh.read())
                except ET.ParseError:
                    continue
                cle = m.name.rsplit("/", 1)[-1]
                liens = root.findall("./LIENS/LIEN")
                par_article[cle] = [((l.get("id") or "").strip(), (l.get("num") or "").strip())
                                    for l in liens if (l.get("cidtexte") or "").strip() == cid]
                sans_cible[cle] = [(l.get("typelien") or "").strip() for l in liens
                                   if not (l.get("cidtexte") or l.get("id")) and (l.text or "").strip()]
    liens = [x for v in par_article.values() for x in v]
    nature = collections.Counter(i[:8] or "sans_id" for i, _ in liens)
    forme = collections.Counter(
        "nouveau" if f.endswith("_4_chiffres") else "ancien" if f.endswith("_3_chiffres") else "autre"
        for f in (_num_forme(n) for _, n in liens))
    out: dict[str, Any] = {
        "articles_kali": len(par_article),
        "articles_citant": sum(1 for v in par_article.values() if v),
        "liens": len(liens),
        "par_nature_de_cible": dict(nature.most_common()),
        "par_forme_de_numero": dict(forme.most_common()),
        "articles_avec_lien_sans_cible": sum(1 for v in sans_cible.values() if v),
        "liens_sans_cible_par_type": dict(collections.Counter(
            t for v in sans_cible.values() for t in v).most_common(8)),
    }
    if db is not None:
        cites = collections.Counter(f"legi_arti:{i}" for i, _ in liens if i.startswith("LEGIARTI"))
        en_base = {r[0]: r[1] for r in db.execute(
            "SELECT node_id, json_extract(path, '$[1]') FROM nodes "
            "WHERE fond = 'legi' AND kind = 'article' AND code = ?", (cid,))}
        concorde = {r[0] for r in db.execute("SELECT DISTINCT src FROM edges WHERE kind = 'concorde'")}
        trouves = {i: k for i, k in cites.items() if i in en_base}
        anciens = {i: k for i, k in trouves.items() if "ancienne" in (en_base[i] or "")}
        out["resolution_par_identifiant"] = {
            "liens_vers_un_article": sum(cites.values()),
            "identifiants_distincts": len(cites),
            "liens_en_base": sum(trouves.values()),
            "identifiants_en_base": len(trouves),
            "liens_vers_ancien_code": sum(anciens.values()),
            "dont_avec_concordance": sum(k for i, k in anciens.items() if i in concorde),
        }
    return out


# ---------------------------------------------------------------------------
# Mesure : la clé (code, numéro) est-elle fiable dans le temps ? (§2.7 de `docs/02`)
# ---------------------------------------------------------------------------

#: En vigueur à `:at`, lu comme `PointInTime` : sur l'intervalle, l'état ne
#: servant qu'à interpréter une fin absente. Une date de début absente rend
#: la vigueur non déterminable : l'article n'est pas compté en vigueur.
_EN_VIGUEUR_SQL = """valid_start IS NOT NULL AND valid_start <= :at
    AND ((valid_end IS NOT NULL AND valid_end > :at)
         OR (valid_end IS NULL AND state IN ('VIGUEUR','VIGUEUR_ETEN','VIGUEUR_NON_ETEN')))"""


def redactions(db, code: str, num: str, at: date) -> list[dict[str, Any]]:
    """Les rédactions d'un article du code, et leur vigueur à `at`.

    Pour vérifier un article à une date contre Légifrance sans passer par
    `pit` (dont la requête ne filtre pas encore le fonds) : même lecture de
    la vigueur, issue `en_vigueur`, `hors_vigueur` ou `indeterminee`.
    """
    rows = db.execute(
        f"""SELECT node_id, chronicle_id, state, valid_start, valid_end, anomalies,
                   json_extract(provenance, '$.archive'), json_extract(provenance, '$.sha256'),
                   CASE WHEN valid_start IS NULL THEN 'indeterminee'
                        WHEN {_EN_VIGUEUR_SQL} THEN 'en_vigueur'
                        WHEN valid_start > :at OR valid_end IS NOT NULL THEN 'hors_vigueur'
                        ELSE 'indeterminee' END
            FROM nodes WHERE fond = 'legi' AND kind = 'article' AND code = :code AND num = :num
            ORDER BY chronicle_id, valid_start, node_id""",
        {"code": code, "num": num, "at": at.isoformat()},
    ).fetchall()
    cols = ("node_id", "chronique", "etat", "debut", "fin", "anomalies", "archive", "sha256", "issue")
    return [dict(zip(cols, r)) for r in rows]


def mesure_code(db, code: str, at: date) -> dict[str, Any]:
    """Un code en base, en chiffres (§2.7 et §2.7 bis de `docs/02`), en lecture seule.

    Nœuds par nature, rédactions en vigueur à `at` (lues comme `PointInTime`),
    chroniques et la plus longue, parties de premier niveau, niveau
    (décision 0010), états, anomalies par forme.
    """
    w = "fond = 'legi' AND code = :code"
    p = {"code": code, "at": at.isoformat()}

    def rows(sql: str) -> list:
        return db.execute(sql, p).fetchall()

    formes: collections.Counter[str] = collections.Counter()
    avec_anomalie = 0
    for (a,) in rows(f"SELECT anomalies FROM nodes WHERE {w} AND anomalies IS NOT NULL"):
        avec_anomalie += 1
        formes.update(x.split(":", 1)[0] for x in json.loads(a))
    art = f"{w} AND kind = 'article'"
    return {
        "noeuds": dict(rows(f"SELECT kind, COUNT(*) FROM nodes WHERE {w} GROUP BY kind")),
        "en_vigueur": rows(f"SELECT COUNT(*) FROM nodes WHERE {art} AND {_EN_VIGUEUR_SQL}")[0][0],
        "chroniques": rows(f"SELECT COUNT(DISTINCT chronicle_id) FROM nodes WHERE {art}")[0][0],
        "chroniques_multi_redactions": rows(
            f"SELECT COUNT(*) FROM (SELECT 1 FROM nodes WHERE {art} "
            "GROUP BY chronicle_id HAVING COUNT(*) > 1)")[0][0],
        "plus_longue_chronique": rows(
            f"SELECT MAX(c) FROM (SELECT COUNT(*) c FROM nodes WHERE {art} "
            "GROUP BY chronicle_id)")[0][0],
        "premier_debut": rows(f"SELECT MIN(valid_start) FROM nodes WHERE {art}")[0][0],
        "parties": dict(rows(f"SELECT json_extract(path, '$[1]'), COUNT(*) FROM nodes "
                             f"WHERE {art} GROUP BY 1 ORDER BY 2 DESC")),
        "niveau": dict(rows(f"SELECT COALESCE(niveau, 'aucun'), COUNT(*) FROM nodes "
                            f"WHERE {art} GROUP BY 1 ORDER BY 2 DESC")),
        "etats": dict(rows(f"SELECT state, COUNT(*) FROM nodes WHERE {art} GROUP BY 1 "
                           "ORDER BY 2 DESC")),
        "noeuds_avec_anomalie": avec_anomalie,
        "anomalies_par_forme": dict(formes.most_common()),
    }


def cle_code_numero(db, code: str, dates: Iterable[date] = ()) -> dict[str, Any]:
    """Équivalent LEGI de la mesure du §2.3 : ce que vaut la clé naïve (code, numéro).

    Trois questions, sur les articles du code en base (`fond='legi'`) :

    * un numéro regroupe-t-il plusieurs chroniques (articles distincts) ?
    * une chronique (liens de version de la source) change-t-elle de numéro ?
    * à une date donnée, un numéro désigne-t-il plus d'une rédaction en
      vigueur ? C'est la question que pose un renvoi daté (DATA-03).
    """
    q = db.execute
    w = "fond = 'legi' AND kind = 'article' AND code = :code"
    p: dict[str, Any] = {"code": code}

    def one(sql: str) -> Any:
        return q(sql, p).fetchone()[0]

    out: dict[str, Any] = {
        "articles": one(f"SELECT COUNT(*) FROM nodes WHERE {w}"),
        "sans_numero": one(f"SELECT COUNT(*) FROM nodes WHERE {w} AND (num IS NULL OR num = '')"),
        "chroniques": one(f"SELECT COUNT(DISTINCT chronicle_id) FROM nodes WHERE {w}"),
        "chroniques_multi_redactions": one(
            f"SELECT COUNT(*) FROM (SELECT 1 FROM nodes WHERE {w} "
            "GROUP BY chronicle_id HAVING COUNT(*) > 1)"),
        "numeros": one(f"SELECT COUNT(DISTINCT num) FROM nodes WHERE {w} AND num <> ''"),
        "numeros_multi_noeuds": one(
            f"SELECT COUNT(*) FROM (SELECT 1 FROM nodes WHERE {w} AND num <> '' "
            "GROUP BY num HAVING COUNT(*) > 1)"),
        "numeros_melant_chroniques": one(
            f"SELECT COUNT(*) FROM (SELECT 1 FROM nodes WHERE {w} AND num <> '' "
            "GROUP BY num HAVING COUNT(DISTINCT chronicle_id) > 1)"),
        "chroniques_changeant_de_numero": one(
            f"SELECT COUNT(*) FROM (SELECT 1 FROM nodes WHERE {w} AND num <> '' "
            "GROUP BY chronicle_id HAVING COUNT(DISTINCT num) > 1)"),
    }
    out["exemples_melant"] = [
        {"num": r[0], "noeuds": r[1], "chroniques": r[2]}
        for r in q(
            f"SELECT num, COUNT(*), COUNT(DISTINCT chronicle_id) c FROM nodes WHERE {w} "
            "AND num <> '' GROUP BY num HAVING c > 1 ORDER BY c DESC, num LIMIT 10", p)
    ]
    out["exemples_changeant"] = [
        {"chronique": r[0], "numeros": r[1]}
        for r in q(
            f"SELECT chronicle_id, GROUP_CONCAT(DISTINCT num) FROM nodes WHERE {w} AND num <> '' "
            "GROUP BY chronicle_id HAVING COUNT(DISTINCT num) > 1 ORDER BY chronicle_id LIMIT 10", p)
    ]
    par_date = {}
    for at in dates:
        pa = {**p, "at": at.isoformat()}
        en_vigueur = q(f"SELECT COUNT(*), COUNT(DISTINCT num) FROM nodes WHERE {w} "
                       f"AND {_EN_VIGUEUR_SQL}", pa).fetchone()
        ambigus = q(f"SELECT num, COUNT(*), COUNT(DISTINCT chronicle_id) FROM nodes WHERE {w} "
                    f"AND num <> '' AND {_EN_VIGUEUR_SQL} GROUP BY num HAVING COUNT(*) > 1 "
                    "ORDER BY num", pa).fetchall()
        par_date[at.isoformat()] = {
            "redactions_en_vigueur": en_vigueur[0],
            "numeros_en_vigueur": en_vigueur[1],
            "numeros_a_plusieurs_redactions": len(ambigus),
            "dont_chroniques_distinctes": sum(1 for r in ambigus if r[2] > 1),
            "exemples": [{"num": r[0], "redactions": r[1], "chroniques": r[2]}
                         for r in ambigus[:5]],
        }
    out["par_date"] = par_date
    return out
