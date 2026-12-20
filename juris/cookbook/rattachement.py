"""Rattachement des textes KALI aux conventions : nature du conteneur, brochures.

KALI range chaque texte dans un *conteneur*. La source en déclare deux
natures (`META_COMMUN/NATURE`) :

    IDCC   une convention collective ; `NUM` porte l'IDCC
    TI     un texte hors convention, sans IDCC : accord professionnel,
           interbranches ou interprofessionnel, ou ancienne convention restée
           sans numéro (banques 1975, coiffure 1980…)

Les articles d'un conteneur `TI` n'ont pas d'IDCC, et une requête filtrée par
IDCC ne les voit pas. Ce n'est pas un défaut d'ingestion : c'est ce que dit la
source. Mais un accord professionnel étendu, ou la convention qu'une branche
appliquait avant la sienne, peut régir les employeurs de cette branche.

La source fournit un moyen **déterministe** de situer un conteneur `TI` : les
numéros de brochure du Journal officiel (`NUMS_BROCH`), que portent aussi les
conventions. Un accord qui partage une brochure avec une convention concerne
la branche de cette convention. Les activités professionnelles (`ACTS_PRO`)
en sont un second indice, plus faible : des libellés à faire correspondre mot
pour mot.

Mesuré le 2 décembre 2026 (DATA-05, base du 1ᵉʳ décembre) : les 44 466
articles sans IDCC relèvent tous d'un conteneur `TI` ; la brochure en rattache
52,2 % à au moins un IDCC ; les accords nationaux interprofessionnels, sans
brochure, ne se situent pas ainsi. `mesure()` refait ces chiffres ; elle doit
rester exécutable.

Depuis DATA-05 (décision 0005), l'étage 1 ingère nature et brochures des
conteneurs, et `pit --idcc` restitue à part les accords liés par brochure et
le décompte des accords non situés. `controle_ingestion()` compare la base au
XML, `restitution()` refait ce que `pit` rend, pour toutes les conventions.
"""
from __future__ import annotations

import json
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterable, Iterator, Optional
from xml.etree import ElementTree as ET

NATURE_CONVENTION = "IDCC"
NATURE_TEXTE_ISOLE = "TI"

# Depuis DATA-08, le Code du travail (LEGI) est dans la même base, sans IDCC :
# la mesure ne porte que sur KALI. Sans ce filtre, ses 42 326 articles
# tombaient dans `sans_texte_parent`.
_KALI = "fond = 'kali' COLLATE NOCASE"


# ---------------------------------------------------------------------------
# Niveau de la norme (DATA-10, décision 0010) : règles déterministes
# ---------------------------------------------------------------------------
#
# Lues dans la source, sans modèle. KALI : la nature du conteneur, puis, pour
# un conteneur `TI`, le début de son titre (mesuré sur les 974 conteneurs TI :
# 94 anciennes conventions, 33 accords interprofessionnels par le titre).
# LEGI : la lettre du numéro d'article (L., R., D.), sinon la partie du code.
# Une règle qui ne conclut pas rend `None`, jamais un niveau plausible.

_TITRE_INTERPRO = re.compile(r"^\s*accord\s+(national\s+)?interprofessionnel", re.I)
_TITRE_CONVENTION = re.compile(r"^\s*convention\s+collective", re.I)


def niveau_conteneur(nature: Optional[str], titre: Optional[str]) -> Optional[str]:
    """Niveau d'une norme KALI d'après son conteneur (nature et titre).

    `IDCC` : la branche. `TI` : accord interprofessionnel si le titre commence
    par « Accord (national) interprofessionnel » ; ancienne convention sans
    numéro (« Convention collective… ») : la branche ; sinon accord
    professionnel (accord de branche hors convention, interbranches,
    protocole, avenant isolé). Limite mesurée : un texte interprofessionnel
    titré autrement (« Convention du 15 novembre 2024 relative à l'assurance
    chômage ») passe pour professionnel ; un protocole d'application d'un ANI
    aussi, à raison."""
    if nature == NATURE_CONVENTION:
        return "branche"
    if nature != NATURE_TEXTE_ISOLE:
        return None
    if titre and _TITRE_INTERPRO.match(titre):
        return "accord_interprofessionnel"
    if titre and _TITRE_CONVENTION.match(titre):
        return "branche"
    return "accord_professionnel"


# « Annexe à l'article R233-84 » (Code du travail), « Annexe 1 à l'art.
# R611-9 » (sécurité sociale, DATA-14) : l'annexe suit l'article qu'elle annexe.
_NUM_LETTRE = re.compile(r"^(?:Annexe\b.*?\b(?:article\s+|art\.\s*))?(?P<l>[LRD])\*?\s?\d", re.I)


def niveau_code(num: Optional[str], partie: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Niveau d'un article de code (LEGI) : (niveau, anomalie).

    La lettre du numéro dit la nature de la norme : L. la loi, R. et D. le
    règlement (décret en Conseil d'État, décret simple) ; une annexe « à
    l'article R… » suit l'article. À défaut de lettre, la partie du code
    (« Partie législative… », « Partie réglementaire… ») ; à défaut, `None`.
    Une lettre que la partie contredit (D5424-6-1 rangé en partie
    législative) est consignée, la lettre l'emporte."""
    m = _NUM_LETTRE.match(num or "")
    par_partie = None
    p = (partie or "").lower()
    if p.startswith("partie législative"):
        par_partie = "loi"
    elif p.startswith("partie réglementaire"):
        par_partie = "reglement"
    if not m:
        return par_partie, None
    niveau = "loi" if m.group("l").upper() == "L" else "reglement"
    anomalie = None
    if par_partie and par_partie != niveau:
        anomalie = f"niveau_contredit_par_la_partie:{num}:{partie}"
    return niveau, anomalie


@dataclass(frozen=True)
class ConteneurMeta:
    """Nature, IDCC, brochures et activités d'un conteneur KALI.

    L'étage 1 en ingère nature et brochures depuis DATA-05 (`nodes.nature`,
    `nodes.brochures`) ; les activités ne servent pas à rattacher."""

    ident: str                     # KALICONT…, sans préfixe
    nature: Optional[str]          # 'IDCC' | 'TI'
    idcc: Optional[str]
    brochures: tuple[str, ...]
    activites: tuple[str, ...]

    @property
    def node_id(self) -> str:
        return f"kali_cont:{self.ident}"


def conteneur_meta(root: ET.Element) -> Optional[ConteneurMeta]:
    """Lit nature, IDCC, brochures et activités d'un XML de conteneur."""

    def txt(path: str) -> Optional[str]:
        return (root.findtext(path) or "").strip() or None

    def liste(path: str) -> tuple[str, ...]:
        return tuple(t for t in ((e.text or "").strip() for e in root.findall(path)) if t)

    ident = txt("./META/META_COMMUN/ID")
    if ident is None:
        return None
    return ConteneurMeta(
        ident=ident,
        nature=txt("./META/META_COMMUN/NATURE"),
        idcc=txt("./META/META_SPEC/META_CONTENEUR/NUM"),
        brochures=liste("./NUMS_BROCH/NUM_BROCH"),
        activites=liste("./ACTS_PRO/ACT_PRO"),
    )


def iter_conteneurs(archive: Path) -> Iterator[ConteneurMeta]:
    """Conteneurs d'une archive KALI, lus en flux (12 s sur le global)."""
    import tarfile

    with tarfile.open(archive, "r:gz") as tf:
        for m in tf:
            if not (m.isfile() and m.name.endswith(".xml") and "/conteneur/" in m.name):
                continue
            fh = tf.extractfile(m)
            if fh is None:
                continue
            try:
                meta = conteneur_meta(ET.fromstring(fh.read()))
            except ET.ParseError:
                continue
            if meta is not None:
                yield meta


def index_brochures(metas: Iterable[ConteneurMeta]) -> dict[str, set[str]]:
    """Brochure → IDCC des conventions qui la portent (32 brochures sur 315 en ont plusieurs)."""
    out: dict[str, set[str]] = defaultdict(set)
    for m in metas:
        if m.nature == NATURE_CONVENTION and m.idcc:
            for b in m.brochures:
                out[b].add(m.idcc)
    return out


def metas_du_miroir(mirror=None) -> list[ConteneurMeta]:
    """Conteneurs de la source dans l'état où le rejeu les laisse.

    Archives KALI du miroir dans l'ordre de rejeu (instantané global, puis
    deltas) : la dernière version d'un conteneur l'emporte, comme en base.
    105 des 1 394 conteneurs ont été republiés par un delta depuis le 8
    novembre 2026 ; l'instantané seul les donnerait dans leur état antérieur."""
    from ..corpus.dila import Mirror
    from ..schemas.common import Fond

    mirror = mirror or Mirror()
    out: dict[str, ConteneurMeta] = {}
    for arc in mirror.archives(Fond.KALI):
        for _, raw in mirror.iter_members(arc, contains="/conteneur/"):
            try:
                m = conteneur_meta(ET.fromstring(raw))
            except ET.ParseError:
                continue
            if m is not None:
                out[m.ident] = m
    return list(out.values())


def metas_de_la_base(db: sqlite3.Connection) -> Optional[list[ConteneurMeta]]:
    """Conteneurs tels que l'étage 1 les a ingérés ; `None` si la base ne porte
    pas les brochures (colonne absente, ou un conteneur sans brochures lues).
    Les activités ne sont pas ingérées : `()`."""
    if "brochures" not in {r[1] for r in db.execute("PRAGMA table_info(nodes)")}:
        return None
    rows = db.execute(f"SELECT node_id, nature, idcc, brochures FROM nodes "
                      f"WHERE kind='conteneur' AND {_KALI}").fetchall()
    if not rows or any(r[3] is None for r in rows):
        return None
    return [ConteneurMeta(ident=r[0].split(":", 1)[1], nature=r[1], idcc=r[2],
                          brochures=tuple(json.loads(r[3])), activites=()) for r in rows]


def controle_ingestion(base: list[ConteneurMeta], source: list[ConteneurMeta]) -> dict[str, object]:
    """Nature, IDCC et brochures en base contre la source rejouée : ce que
    l'étage 1 a ingéré est-il ce que dit le XML ?"""
    b = {m.ident: (m.nature, m.idcc, m.brochures) for m in base}
    s = {m.ident: (m.nature, m.idcc, m.brochures) for m in source}
    ecarts = sorted(k for k in b.keys() | s.keys() if b.get(k) != s.get(k))
    return {"conteneurs_base": len(b), "conteneurs_source": len(s),
            "identiques": sum(1 for k in b if b[k] == s.get(k)),
            "ecarts": len(ecarts), "exemples": ecarts[:10]}


def restitution(pit, dates: Iterable[date]) -> dict[str, object]:
    """Ce que `pit --idcc` restitue hors convention, pour toutes les conventions.

    Mêmes fonctions que la requête (`PointInTime.agreements_in_force`,
    `link_agreements`), appliquées à chaque IDCC de la base. La population est
    celle de `pit` : tous les articles sans IDCC d'un conteneur `TI`, les 113
    que liste aussi une convention compris (la mesure ci-dessus les met à
    part)."""
    from ..query.pit import link_agreements

    conts = pit.containers()
    if conts is None:
        return {"calcule": False}
    idccs = sorted({r["idcc"] for r in conts.values() if r["idcc"]})
    out: dict[str, object] = {"calcule": True, "conventions": len(idccs)}
    for d in dates:
        counts = pit.agreements_in_force(d)
        per = [link_agreements(conts, counts, i) for i in idccs]
        lies = [len(p.linked) for p in per]
        situes = {x.node_id for p in per for x in p.linked}
        non_situes = per[0].unsituated if per else len(counts)
        out[d.isoformat()] = {
            "articles_sans_idcc_en_vigueur": pit.outside_conventions(d),
            "accords_en_vigueur": len(counts),
            "accords_lies_a_une_convention_au_moins": len(situes),
            "accords_non_situes": non_situes,
            # Lié à une convention au moins, ou non situé : une partition, 0 attendu.
            "ecart_a_la_partition": len(counts) - len(situes) - non_situes,
            "idcc_avec_accords_lies": f"{sum(1 for n in lies if n)}/{len(idccs)}",
            "accords_lies_par_idcc": _centiles([n for n in lies if n]),
        }
    return out


def visibles_par_idcc(pit, dates: Iterable[date]) -> dict[str, object]:
    """Articles que `pit --idcc X` voit en vigueur, pour chaque convention, avant
    et après les textes attachés (DATA-10, décision 0010).

    Même fonction que la requête (`PointInTime.census`, `by_rattachement`),
    appliquée aux 420 IDCC : « avant » est le rattachement principal (son
    propre IDCC), « après » y ajoute les articles dont le texte figure dans le
    conteneur de X sans qu'ils le désignent. Sur une base sans l'étage 6,
    `apres == avant`. Compte aussi les clés (X, numéro) qui désignent à la
    date plusieurs chroniques, avant et après : ce que l'ajout rend ambigu."""
    from ..query.pit import _VALIDITY

    idccs = sorted({r[0] for r in pit.store.query(
        "SELECT idcc FROM nodes WHERE kind = 'conteneur' AND fond = 'kali' COLLATE NOCASE "
        "AND idcc IS NOT NULL")})
    out: dict[str, object] = {"conventions": len(idccs),
                              "rattachements_en_base": pit.has_rattachements}
    for d in dates:
        par: dict[str, tuple[int, int]] = {}
        cles = [0, 0]
        ajoutes: dict[str, bool] = {}            # article ajouté → sans IDCC
        for x in idccs:
            c = pit.census(d, idcc=x)
            par[x] = (c.by_rattachement.get("conteneur", 0),
                      c.by_rattachement.get("texte_attache", 0))
            for i, att in enumerate((False, True)):
                where, params = pit._filters(d, x, None, None, fond="kali", textes_attaches=att)
                cles[i] += pit.store.query(
                    "SELECT COUNT(*) FROM (SELECT num FROM nodes WHERE " + " AND ".join(where)
                    + f" AND ({_VALIDITY}) = 'en_vigueur' AND num IS NOT NULL "
                    "GROUP BY num HAVING COUNT(DISTINCT COALESCE(chronicle_id, node_id)) > 1)",
                    params)[0][0]
            if par[x][1]:
                where, params = pit._filters(d, x, None, None, fond="kali")
                ajoutes.update((r[0], bool(r[1])) for r in pit.store.query(
                    "SELECT node_id, idcc IS NULL FROM nodes WHERE " + " AND ".join(where)
                    + f" AND ({_VALIDITY}) = 'en_vigueur' AND idcc IS NOT :idcc", params))
        touches = {x: v[1] for x, v in par.items() if v[1]}
        sans_idcc = sum(ajoutes.values())
        out[d.isoformat()] = {
            "avant": sum(v[0] for v in par.values()),
            "apres": sum(v[0] + v[1] for v in par.values()),
            "ajouts": sum(touches.values()),
            "articles_distincts_ajoutes": len(ajoutes),
            "dont_sans_idcc": sans_idcc,
            "idcc_touches": f"{len(touches)}/{len(idccs)}",
            "ajouts_par_idcc_touche": _centiles(list(touches.values())),
            "part_ajoutee_par_idcc_touche_pct": _centiles(
                [round(100 * v[1] / v[0], 1) if v[0] else 100.0
                 for v in par.values() if v[1]]),
            "premiers": [{"idcc": x, "avant": par[x][0], "ajouts": n}
                         for x, n in sorted(touches.items(), key=lambda t: (-t[1], t[0]))[:8]],
            "idcc_sans_article_avant_avec_apres": sorted(
                x for x, v in par.items() if v[1] and not v[0]),
            "cles_ambigues": {"avant": cles[0], "apres": cles[1]},
            "par_idcc": {x: list(v) for x, v in par.items()},
        }
    return out


def _centiles(xs: list[int]) -> dict[str, float]:
    if not xs:
        return {"n": 0}
    s = sorted(xs)
    return {"n": len(s), "mediane": statistics.median(s), "p90": s[int(0.9 * len(s))], "max": s[-1]}


def mesure(
    db: sqlite3.Connection,
    metas: Optional[list[ConteneurMeta]] = None,
    dates: Iterable[date] = (),
) -> dict[str, object]:
    """Répartition des articles sans IDCC, sans double compte.

    Chaque article tombe dans une seule catégorie, d'après les conteneurs qui
    listent son ou ses textes parents :

        ti_seul            conteneur(s) TI uniquement
        ti_et_convention   un conteneur TI, et une convention qui liste aussi
                           le texte dans ses « Textes Attachés »
        convention_seule   une convention seulement : rattachement réellement
                           manqué (0 sur le fonds du 8 novembre 2026)
        texte_non_liste    aucun conteneur ne liste le texte
        texte_absent       texte parent hors base
        sans_texte_parent  aucune arête depuis un texte

    Sans `metas`, la nature d'un conteneur se déduit de son IDCC en base ;
    avec, elle se lit dans la source et l'alignement des deux est vérifié.
    Pour chaque date de `dates`, compte ce qu'une requête par IDCC tait.
    """
    q = db.execute
    total = q(f"SELECT COUNT(*) FROM nodes WHERE kind='article' AND {_KALI}").fetchone()[0]
    arts = {r[0]: r[1] for r in q(
        f"SELECT node_id, json_extract(path,'$[0]') FROM nodes WHERE kind='article' AND {_KALI} "
        "AND idcc IS NULL")}
    textes = {r[0] for r in q(f"SELECT node_id FROM nodes WHERE kind='texte' AND {_KALI}")}
    conts = {r[0]: (r[1], r[2]) for r in q(
        f"SELECT node_id, idcc, title FROM nodes WHERE kind='conteneur' AND {_KALI}")}

    by_id = {m.node_id: m for m in metas or []}
    def nature(c: str) -> str:
        if c in by_id and by_id[c].nature:
            return by_id[c].nature
        return NATURE_CONVENTION if conts[c][0] else NATURE_TEXTE_ISOLE

    art_txt: dict[str, set[str]] = defaultdict(set)
    for a, t in q(
        "SELECT e.dst, e.src FROM edges e JOIN nodes a ON a.node_id=e.dst "
        "WHERE e.kind='contient' AND a.kind='article' AND a.idcc IS NULL "
        "AND e.src LIKE 'kali_text:%'"
    ):
        art_txt[a].add(t)
    txt_cont: dict[str, set[str]] = defaultdict(set)
    for t, c in q(
        "SELECT e.dst, e.src FROM edges e JOIN nodes c ON c.node_id=e.src "
        "WHERE e.kind='contient' AND c.kind='conteneur'"
    ):
        txt_cont[t].add(c)
    titres_ti = {v[1] for c, v in conts.items() if nature(c) == NATURE_TEXTE_ISOLE and v[1]}

    cat: Counter[str] = Counter()
    contexte_ti = 0
    art_ti: dict[str, set[str]] = {}          # article ti_seul → ses conteneurs TI
    for a, titre_ctx in arts.items():
        ts = art_txt.get(a, set())
        if not ts:
            cat["sans_texte_parent"] += 1
            continue
        if not ts & textes:
            cat["texte_absent"] += 1
            continue
        cs = set().union(*(txt_cont.get(t, set()) for t in ts))
        ti = {c for c in cs if nature(c) == NATURE_TEXTE_ISOLE}
        cv = cs - ti
        if ti and cv:
            cat["ti_et_convention"] += 1
        elif ti:
            cat["ti_seul"] += 1
            art_ti[a] = ti
        elif cv:
            cat["convention_seule"] += 1
        else:
            cat["texte_non_liste"] += 1
            contexte_ti += titre_ctx in titres_ti

    out: dict[str, object] = {
        "articles": total,
        "sans_idcc": len(arts),
        "repartition": dict(cat.most_common()),
        "texte_non_liste_contexte_ti": contexte_ti,
        "plusieurs_textes_parents": sum(1 for a in arts if len(art_txt.get(a, ())) > 1),
    }

    # Même mécanisme hors population : un texte listé sous une autre
    # convention que celle de ses articles. `--idcc` de l'autre ne le voit pas.
    r = q(
        "WITH tc AS (SELECT e.dst t, c.idcc FROM edges e JOIN nodes c ON c.node_id=e.src "
        "  WHERE e.kind='contient' AND c.kind='conteneur' AND c.idcc IS NOT NULL), "
        "at AS (SELECT DISTINCT e.dst a, e.src t FROM edges e JOIN nodes a ON a.node_id=e.dst "
        "  WHERE e.kind='contient' AND a.kind='article' AND a.idcc IS NOT NULL "
        "  AND e.src LIKE 'kali_text:%') "
        "SELECT COUNT(DISTINCT at.a), COUNT(DISTINCT at.t), COUNT(DISTINCT tc.idcc) "
        "FROM at JOIN nodes a ON a.node_id=at.a JOIN tc ON tc.t=at.t WHERE tc.idcc <> a.idcc"
    ).fetchone()
    out["listes_sous_une_autre_convention"] = {"articles": r[0], "textes": r[1], "idcc": r[2]}

    if not metas:
        return out

    out["nature_x_idcc"] = {
        f"{n}/{'avec' if i else 'sans'} IDCC": k
        for (n, i), k in Counter((m.nature, m.idcc is not None) for m in metas).most_common()
    }
    b2i = index_brochures(metas)
    a2i: dict[str, set[str]] = defaultdict(set)
    for m in metas:
        if m.nature == NATURE_CONVENTION and m.idcc:
            for x in m.activites:
                a2i[x].add(m.idcc)

    def idcc_par(c: str, champ: str, index: dict[str, set[str]]) -> set[str]:
        return {i for x in getattr(by_id[c], champ) for i in index.get(x, ())} if c in by_id else set()

    ti_conts = set().union(*art_ti.values()) if art_ti else set()
    brochure_idcc = {c: idcc_par(c, "brochures", b2i) for c in ti_conts}
    activite_idcc = {c: idcc_par(c, "activites", a2i) for c in ti_conts}
    lien_b = {a: set().union(*(brochure_idcc[c] for c in art_ti[a])) for a in art_ti}
    lien_a = {a: set().union(*(activite_idcc[c] for c in art_ti[a])) for a in art_ti}
    n = len(art_ti)
    out["situation_ti_seul"] = {
        "articles": n,
        "par_brochure": sum(1 for a in art_ti if lien_b[a]),
        "par_activite": sum(1 for a in art_ti if lien_a[a]),
        "par_l_un_ou_l_autre": sum(1 for a in art_ti if lien_b[a] or lien_a[a]),
        "non_situes": sum(1 for a in art_ti if not (lien_b[a] or lien_a[a])),
        "idcc_par_article_brochure": _centiles([len(v) for v in lien_b.values() if v]),
    }

    if dates:
        from ..query.pit import _VALIDITY   # même définition de la vigueur que `pit`

        n_idcc = q("SELECT COUNT(DISTINCT idcc) FROM nodes WHERE kind='article' AND idcc IS NOT NULL").fetchone()[0]
        par_date = {}
        for d in dates:
            v = dict(q(f"SELECT node_id, ({_VALIDITY}) FROM nodes WHERE kind='article' "
                       f"AND {_KALI} AND idcc IS NULL", {"at": d.isoformat()}))
            live = [a for a in art_ti if v.get(a) == "en_vigueur"]
            # Un accord se rattache à un IDCC par ses propres brochures, et un
            # texte par son propre conteneur : un article à deux textes
            # parents ne doit pas faire passer l'un pour lié via l'autre.
            per: dict[str, tuple[set[str], set[str]]] = defaultdict(lambda: (set(), set()))
            for a in live:
                for t in art_txt[a]:
                    for c in txt_cont.get(t, set()) & art_ti[a]:
                        for i in brochure_idcc.get(c, ()):
                            per[i][0].add(c)
                            per[i][1].add(t)
            par_date[d.isoformat()] = {
                "en_vigueur": len(live),
                "indeterminee": sum(1 for a in art_ti if v.get(a) == "indeterminee"),
                "textes": len(set().union(*(art_txt[a] for a in live))) if live else 0,
                "conteneurs": len({c for a in live for c in art_ti[a]}),
                "lies_par_brochure": sum(1 for a in live if lien_b[a]),
                "idcc_touches": f"{len(per)}/{n_idcc}",
                "accords_par_idcc": _centiles([len(p[0]) for p in per.values()]),
                "textes_par_idcc": _centiles([len(p[1]) for p in per.values()]),
            }
        out["par_date"] = par_date
    return out


def main(argv: list[str]) -> int:
    """`python -m juris.cookbook.rattachement [--db CHEMIN] [AAAA-MM-JJ …]` : mesure
    en lecture seule.

    Base : `--db`, sinon `JURIS_DB`, sinon la référence. Les conteneurs de la
    source sont relus au miroir (instantané puis deltas, 17 s). Sur une base
    qui porte les brochures (DATA-05), s'ajoutent le contrôle de l'ingestion
    et la restitution de `pit` à chaque date."""
    import argparse
    import os

    from ..corpus.dila import DEFAULT_DATA_ROOT
    from ..query.pit import PointInTime

    p = argparse.ArgumentParser(prog="python -m juris.cookbook.rattachement")
    p.add_argument("--db", default=os.environ.get(
        "JURIS_DB", str(Path(DEFAULT_DATA_ROOT) / "derived" / "juris.sqlite")))
    p.add_argument("dates", nargs="*", type=date.fromisoformat)
    p.add_argument("--visibles", action="store_true",
                   help="seulement les articles visibles par IDCC, avant et après les textes "
                        "attachés (DATA-10), sans relire le miroir ; `par_idcc` en entier")
    a = p.parse_args(argv)
    if a.visibles:
        pit = PointInTime(a.db)
        print(json.dumps(visibles_par_idcc(pit, a.dates), ensure_ascii=False, indent=1))
        pit.close()
        return 0
    db = sqlite3.connect(Path(a.db).resolve().as_uri() + "?mode=ro", uri=True)
    source = metas_du_miroir() or None
    out = mesure(db, source, a.dates)
    base = metas_de_la_base(db)
    if base is not None and source:
        out["ingestion"] = controle_ingestion(base, source)
        pit = PointInTime(a.db)
        out["restitution"] = restitution(pit, a.dates)
        pit.close()
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
