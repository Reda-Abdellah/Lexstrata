"""Étage 1 — KALI (conventions collectives) : XML → nœuds et arêtes.

Déterministe, sans LLM. C'est volontaire et c'est le point de méthode le plus
important du projet : **tout ce qui est déjà structuré dans la source doit
être extrait sans modèle**. Les dates de vigueur, les états juridiques, les
rattachements IDCC, les chaînes de versions sont dans le XML. Les faire
deviner à un LLM, c'est introduire un taux d'erreur sur des données exactes,
et payer pour ça.

Le modèle n'intervient qu'aux étages où la source est réellement en langue
naturelle (étage 5 : qualification des obligations, des délais, des seuils),
et toujours sur un fragment déjà identifié, daté et cité.

Les trois natures de fichiers KALI :

    conteneur/  KALICONT…   une convention collective (un IDCC), ou un
                            accord hors convention (`TI`, sans IDCC)
    texte/      KALITEXT…   un accord, un avenant
    article/    KALIARTI…   l'unité normative
    section_ta/ KALISCTA…   une subdivision
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Iterable, Iterator, Optional
from xml.etree import ElementTree as ET

from ...schemas.common import (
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
from ..rattachement import (
    NATURE_CONVENTION,
    NATURE_TEXTE_ISOLE,
    conteneur_meta,
    niveau_conteneur,
)
from .stage2_extension import parse_libelle

_WS_RE = re.compile(r"[ \t\r\f\v]+")
_NL_RE = re.compile(r"\n{3,}")


# ---------------------------------------------------------------------------
# Utilitaires XML
# ---------------------------------------------------------------------------


def _txt(el: Optional[ET.Element]) -> Optional[str]:
    if el is None or el.text is None:
        return None
    v = el.text.strip()
    return v or None


def _date(el: Optional[ET.Element]) -> Optional[date]:
    raw = _txt(el)
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None


def _attr_date(el: Optional[ET.Element], key: str) -> Optional[date]:
    if el is None:
        return None
    raw = (el.get(key) or "").strip()
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None


def flatten_text(el: Optional[ET.Element]) -> Optional[str]:
    """Texte lisible d'un bloc HTML-dans-XML.

    Les blocs `<CONTENU>` de KALI contiennent du HTML de mise en page (`<p>`,
    `<table>`, `<br/>`). On garde les frontières de blocs — un tableau de
    grille de salaires perd tout son sens si ses lignes sont recollées — sans
    conserver la mise en forme, qui n'est pas normative.
    """
    if el is None:
        return None
    parts: list[str] = []

    def walk(node: ET.Element) -> None:
        tag = node.tag.lower()
        block = tag in {"p", "div", "tr", "li", "br", "table", "h1", "h2", "h3"}
        if block:
            parts.append("\n")
        if node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
            if child.tail:
                parts.append(child.tail)
        if block:
            parts.append("\n")

    walk(el)
    out = "".join(parts)
    out = _WS_RE.sub(" ", out)
    out = _NL_RE.sub("\n\n", out)
    out = "\n".join(line.strip() for line in out.splitlines())
    out = out.strip()
    return out or None


# ---------------------------------------------------------------------------
# Identifiants
# ---------------------------------------------------------------------------

_PREFIX = {
    "KALICONT": "kali_cont",
    "KALITEXT": "kali_text",
    "KALIARTI": "kali_arti",
    "KALISCTA": "kali_scta",
}


def node_id(raw: Optional[str]) -> Optional[str]:
    """`KALIARTI000055028169` → `kali_arti:KALIARTI000055028169`."""
    if not raw:
        return None
    raw = raw.strip()
    for head, prefix in _PREFIX.items():
        if raw.startswith(head):
            return f"{prefix}:{raw}"
    return f"kali_unk:{raw}"


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


class KaliParser:
    """Transforme les XML d'une archive KALI en nœuds et arêtes."""

    def __init__(self, provenance_factory) -> None:
        #: `provenance_factory(path_in_archive, raw_bytes) -> Provenance`
        self._prov = provenance_factory

    # -- dispatch ---------------------------------------------------------

    def parse(self, path: str, raw: bytes) -> tuple[list[NormNode], list[NormEdge]]:
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            return [], []
        prov = self._prov(path, raw)
        tag = root.tag.upper()
        if tag == "ARTICLE":
            return self._article(root, prov)
        if tag == "TEXTE_VERSION":
            return self._texte(root, prov)
        if tag == "TEXTEKALI":
            return self._texte_struct(root, prov)
        if tag == "IDCC":
            return self._conteneur(root, prov)
        if tag in {"SECTION_TA", "SECTIONTA"}:
            return self._section(root, prov)
        return [], []

    # -- article ----------------------------------------------------------

    def _article(self, root: ET.Element, prov: Provenance):
        meta = root.find("./META/META_SPEC/META_ARTICLE")
        ident = node_id(_txt(root.find("./META/META_COMMUN/ID")))
        if ident is None or meta is None:
            return [], []

        anomalies: list[str] = []
        state = LegalState.parse(_txt(meta.find("ETAT")))
        validity, anom = Validity.coerce(
            normalize_dila_date(_date(meta.find("DATE_DEBUT"))),
            normalize_dila_date(_date(meta.find("DATE_FIN"))),
        )
        if anom:
            anomalies.append(anom)
        ext, anom = Validity.coerce(
            normalize_dila_date(_date(meta.find("DATE_DEB_EXT"))),
            normalize_dila_date(_date(meta.find("DATE_FIN_EXT"))),
        )
        if anom:
            anomalies.append("extension_" + anom)
        # Pas d'anomalie si `ext.start` est vide : sur KALI c'est le cas
        # général, pas l'exception. La date d'extension est portée par le
        # texte parent et redescendue à l'étage 2 (`propagate_extension`).

        ctx_texte = root.find("./CONTEXTE/TEXTE")
        ctx_cont = root.find("./CONTEXTE/CONTENEUR")
        idcc = (ctx_cont.get("num") or None) if ctx_cont is not None else None
        # Rattachement principal (DATA-10) : le conteneur que l'article
        # désigne, et le niveau qu'en donnent sa nature et son titre. Hors des
        # `parents`, qui fondent l'identification du créateur (DATA-07).
        cont_id = node_id(ctx_cont.get("cid")) if ctx_cont is not None else None
        principal = [Rattachement(type=TypeRattachement.CONTENEUR, idcc=idcc,
                                  conteneur=cont_id, origine="CONTEXTE/CONTENEUR@cid")
                     ] if cont_id else []
        niveau = niveau_conteneur(ctx_cont.get("nature"), ctx_cont.get("titre")) \
            if ctx_cont is not None else None

        path_bits = [
            (ctx_cont.get("titre") if ctx_cont is not None else None),
            (ctx_texte.get("titre_txt") if ctx_texte is not None else None)
            or _txt(root.find("./CONTEXTE/TEXTE/TITRE_TXT")),
        ]
        tm = root.find("./CONTEXTE/TEXTE/TM/TITRE_TM")
        if tm is not None:
            path_bits.append(_txt(tm))

        parents = [
            p
            for p in (
                node_id(ctx_texte.get("cid")) if ctx_texte is not None else None,
                node_id(tm.get("id")) if tm is not None else None,
            )
            if p
        ]

        text = flatten_text(root.find("./BLOC_TEXTUEL/CONTENU"))
        node = NormNode(
            node_id=ident,
            fond=Fond.KALI,
            kind=NodeKind.ARTICLE,
            num=_txt(meta.find("NUM")),
            title=_txt(meta.find("TITRE")),
            text=text,
            text_hash=content_hash(text) if text else None,
            state=state,
            validity=validity,
            scope=Scope(
                idcc=idcc,
                extended=state.is_extended,
                extension_validity=ext if (ext.start or ext.end) else None,
                geo=None,
                niveau=niveau,
                rattachements=principal,
            ),
            parents=parents,
            path=[b for b in path_bits if b],
            anomalies=anomalies,
            provenance=prov,
        )

        edges: list[NormEdge] = [
            NormEdge(src=p, dst=ident, kind=EdgeKind.CONTIENT, validity=validity)
            for p in parents
        ]
        edges += self._version_edges(root, ident)
        edges += self._link_edges(root, ident, validity)
        return [node], edges

    def _version_edges(self, root: ET.Element, ident: str) -> list[NormEdge]:
        """Chaîne des versions d'un même article.

        `VERSIONS/VERSION/LIEN_ART` liste toutes les versions connues, chacune
        avec son intervalle. On en déduit l'ordre chronologique et on relie
        chaque version à la suivante : c'est ce chaînage qui permettra à
        l'étage 3 de reconstruire une chronique et de répondre à « quelle
        rédaction était applicable le 14 mars 2019 ».
        """
        liens = root.findall("./VERSIONS/VERSION/LIEN_ART")
        if len(liens) < 2:
            return []
        ordered = sorted(
            liens,
            key=lambda e: _attr_date(e, "debut") or date.min,
        )
        out: list[NormEdge] = []
        for prev, nxt in zip(ordered, ordered[1:]):
            a, b = node_id(prev.get("id")), node_id(nxt.get("id"))
            if not a or not b or a == b:
                continue
            out.append(
                NormEdge(
                    src=a,
                    dst=b,
                    kind=EdgeKind.REMPLACE_VERSION,
                    validity=Validity(start=normalize_dila_date(_attr_date(nxt, "debut"))),
                )
            )
        return out

    def _link_edges(self, root: ET.Element, ident: str, validity: Validity) -> list[NormEdge]:
        """Liens explicites portés par `<LIENS>`, avec leur sens et leur date.

        Un lien relie l'article à un texte (`cidtexte`) et, souvent, à un
        élément de ce texte (`id` : l'article de l'avenant). Relu sur les XML
        (DATA-07) :

        * `sens` dit qui agit. Sur la rédaction d'une convention modifiée par
          un avenant, `MODIFIE`/`CREE` de sens `cible` désigne l'avenant
          qui l'a produite ; l'article de l'avenant porte le lien réciproque,
          de sens `source`, vers la nouvelle rédaction (24 798 réciproques sur
          24 819) ;
        * `datesignatexte` est la date de signature du texte à l'autre bout ;
        * le suffixe du libellé (« (VNE) », « (VE) ») n'est **pas** l'état
          actuel de l'élément lié : 14 016 liens `MODIFIE` de sens `cible`
          disent « (VNE) » d'un article aujourd'hui `VIGUEUR_ETEN`. Il n'est
          pas interprété.

        `typelien = CREE` donne une arête `cree` : rangée jusqu'ici parmi les
        citations, la création d'un article par un avenant y était
        indiscernable d'un simple renvoi. Le `typelien` brut est gardé : `kind`
        fusionne `MODIFIE` et `MODIFICATION`, que la source distingue.

        Chaque `LIEN` donne son arête (DATA-03) : l'élément lié, à défaut de
        cible le libellé, entre dans l'identité (`NormEdge.edge_id`). Vers un
        code, `id` désigne l'article (l'identifiant de sa première rédaction,
        §2.5 de docs/02) ; la cible reste le texte (`kali_unk:LEGITEXT…`),
        l'article cité est dans `dst_element`, et l'étage 4 le résout.
        """
        out: list[NormEdge] = []
        for lien in root.findall("./LIENS/LIEN"):
            cid, elem = lien.get("cidtexte") or None, lien.get("id") or None
            target = node_id(cid or elem)
            label = (lien.text or "").strip() or lien.get("naturetexte")
            kind = EdgeKind.CITE
            typ = (lien.get("typelien") or "").upper()
            if "ABROG" in typ:
                kind = EdgeKind.ABROGE
            elif "MODIF" in typ:
                kind = EdgeKind.MODIFIE
            elif typ == "CREE":
                kind = EdgeKind.CREE
            elif "ETEN" in typ:
                # Ne reconnaît pas `EXTENSION` (lien vers l'arrêté au JORF,
                # 6 203 sur le fonds) : ces liens restent des citations.
                # Défaut antérieur à DATA-07, relevé au §2.6 de docs/02.
                kind = EdgeKind.ETEND
            attrs = {
                "typelien": typ.strip(),
                "sens": (lien.get("sens") or "").strip().lower() or None,
                "signature": normalize_dila_date(_attr_date(lien, "datesignatexte")),
                "dst_element": node_id(elem) if cid and elem and elem != cid else None,
            }
            if target:
                out.append(
                    NormEdge(src=ident, dst=target, kind=kind, validity=validity, label=label,
                             **attrs)
                )
            elif label:
                out.append(
                    NormEdge(
                        src=ident,
                        dst=ident,
                        kind=EdgeKind.RENVOI,
                        validity=validity,
                        unresolved_ref=label,
                        **attrs,
                    )
                )
        return out

    # -- texte ------------------------------------------------------------

    def _texte(self, root: ET.Element, prov: Provenance):
        ident = node_id(_txt(root.find("./META/META_COMMUN/ID")))
        chron = root.find("./META/META_SPEC/META_TEXTE_CHRONICLE")
        ver = root.find("./META/META_SPEC/META_TEXTE_VERSION")
        if ident is None or ver is None:
            return [], []

        state = LegalState.parse(_txt(ver.find("ETAT")))
        validity, anom = Validity.coerce(
            normalize_dila_date(_date(ver.find("DATE_DEBUT"))),
            normalize_dila_date(_date(ver.find("DATE_FIN"))),
        )
        facts = parse_libelle(_txt(ver.find("LIBELLE_EXTENSION")))
        opposable = next((f.opposable_from for f in facts if f.opposable_from), None)
        ext_validity = Validity(start=opposable) if opposable else None

        node = NormNode(
            node_id=ident,
            fond=Fond.KALI,
            kind=NodeKind.TEXTE,
            num=_txt(chron.find("NUM")) if chron is not None else None,
            title=_txt(ver.find("TITREFULL")) or _txt(ver.find("TITRE")),
            text=None,
            state=state,
            validity=validity,
            scope=Scope(
                extended=state.is_extended if not facts else True,
                extension_validity=ext_validity,
                geo=_txt(ver.find("APPLI_GEO")),
            ),
            path=[t for t in [_txt(ver.find("TITRE"))] if t],
            anomalies=[anom] if anom else [],
            provenance=prov,
        )
        return [node], []

    def _texte_struct(self, root: ET.Element, prov: Provenance):
        """Fichier `texte/struct` : la table des matières d'un texte.

        Le fonds sépare le *contenu* d'un texte (`texte/version`) de sa
        *structure* (`texte/struct`). Seule la seconde dit quels articles et
        quelles sections composent l'accord, et sur quel intervalle chacun y
        figure — un article peut entrer ou sortir d'un texte au fil des
        avenants. Ignorer ces fichiers laisserait les articles orphelins de
        leur texte dans la moitié des cas.

        On n'émet pas de nœud ici : il viendrait doublonner celui du fichier
        de version. Uniquement des arêtes, datées.
        """
        ident = node_id(_txt(root.find("./META/META_COMMUN/ID")))
        if ident is None:
            return [], []
        edges: list[NormEdge] = []
        for el in root.findall("./STRUCT/LIEN_SECTION_TA") + root.findall("./STRUCT/LIEN_ART"):
            dst = node_id(el.get("cid") or el.get("id"))
            if not dst:
                continue
            validity, _ = Validity.coerce(
                normalize_dila_date(_attr_date(el, "debut")),
                normalize_dila_date(_attr_date(el, "fin")),
            )
            edges.append(
                NormEdge(
                    src=ident, dst=dst, kind=EdgeKind.CONTIENT,
                    validity=validity, label=(el.text or "").strip() or None,
                )
            )
        return [], edges

    # -- conteneur (IDCC) --------------------------------------------------

    def _conteneur(self, root: ET.Element, prov: Provenance):
        """Un conteneur : une convention (`NATURE=IDCC`, un IDCC) ou un texte
        hors convention (`NATURE=TI`, sans IDCC).

        Nature et brochures du Journal officiel (`NUMS_BROCH`) sont ingérées
        depuis DATA-05 (décision 0005) : la brochure situe un accord `TI` par
        rapport aux conventions qui la partagent. Les activités (`ACTS_PRO`)
        ne le sont pas : elles ne servent pas à rattacher. Sur l'instantané du
        8 novembre 2026, la nature concorde avec l'IDCC pour les 1 394
        conteneurs ; un écart serait consigné, pas corrigé.
        """
        ident = node_id(_txt(root.find("./META/META_COMMUN/ID")))
        meta = root.find("./META/META_SPEC/META_CONTENEUR")
        if ident is None or meta is None:
            return [], []

        state = LegalState.parse(_txt(meta.find("ETAT")))
        idcc = _txt(meta.find("NUM"))
        src = conteneur_meta(root)
        nature = src.nature if src else None
        anomalies = []
        if nature == NATURE_TEXTE_ISOLE and idcc:
            anomalies.append(f"nature_ti_avec_idcc:{idcc}")
        elif nature == NATURE_CONVENTION and not idcc:
            anomalies.append("nature_idcc_sans_numero")
        elif nature not in (NATURE_CONVENTION, NATURE_TEXTE_ISOLE):
            anomalies.append(f"nature_inconnue:{nature or ''}")
        node = NormNode(
            node_id=ident,
            fond=Fond.KALI,
            kind=NodeKind.CONTENEUR,
            num=idcc,
            title=_txt(meta.find("TITRE")),
            state=state,
            validity=Validity(start=_date(meta.find("DATE_PUBLI"))),
            scope=Scope(idcc=idcc, extended=state.is_extended,
                        niveau=niveau_conteneur(nature, _txt(meta.find("TITRE")))),
            path=[t for t in [_txt(meta.find("TITRE"))] if t],
            anomalies=anomalies,
            nature=nature,
            brochures=list(src.brochures) if src else [],
            provenance=prov,
        )
        edges = []
        for tm in root.findall("./STRUCTURE_TXT/TM"):
            section = _txt(tm.find("TITRE_TM"))
            for lien in tm.findall("LIEN_TXT"):
                dst = node_id(lien.get("idtxt"))
                if dst:
                    edges.append(
                        NormEdge(src=ident, dst=dst, kind=EdgeKind.CONTIENT, label=section)
                    )
        return [node], edges

    # -- section ----------------------------------------------------------

    def _section(self, root: ET.Element, prov: Provenance):
        ident = node_id(_txt(root.find("./ID")) or _txt(root.find("./META/META_COMMUN/ID")))
        if ident is None:
            return [], []
        title = _txt(root.find("./TITRE_TA")) or _txt(root.find("./TITRE"))
        node = NormNode(
            node_id=ident,
            fond=Fond.KALI,
            kind=NodeKind.SECTION,
            title=title,
            state=LegalState.SANS_OBJET,
            validity=Validity.coerce(
                normalize_dila_date(_date(root.find("./DATE_DEBUT"))),
                normalize_dila_date(_date(root.find("./DATE_FIN"))),
            )[0],
            path=[t for t in [title] if t],
            provenance=prov,
        )
        edges = []
        for lien in root.findall(".//LIEN_ART"):
            dst = node_id(lien.get("id"))
            if dst:
                edges.append(NormEdge(src=ident, dst=dst, kind=EdgeKind.CONTIENT))
        return [node], edges
