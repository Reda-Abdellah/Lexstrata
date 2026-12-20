"""Étage 6 — Rattachements dérivés : ce que les conteneurs disent d'une norme.

DATA-10, décision 0010. Déterministe, sans LLM : tout est dans la source.

Le rattachement **principal** d'un article est lu par l'étage 1 dans son
propre XML (`CONTEXTE/CONTENEUR` sur KALI, `CONTEXTE/TEXTE` sur LEGI) et
stocké sur sa ligne de `nodes` (`idcc`, `conteneur`, `code`). D'autres
fichiers de la source disent autre chose de la même norme ; cet étage le lit
dans la base, après le rejeu, et l'écrit dans la table `rattachements` :

    texte_attache   le conteneur d'une convention X liste, dans sa structure
                    (`STRUCTURE_TXT/TM/LIEN_TXT`, rubrique « Textes Attachés »,
                    « Textes Salaires » ou « Textes Extensions »), le texte d'un
                    article que son `CONTEXTE` range sous une autre convention,
                    ou hors convention (TI). Mesuré le 6 décembre 2026 :
                    12 726 articles, 134 IDCC. C'est le mécanisme par lequel
                    la source rattache ses propres textes à une convention :
                    un accord commun à plusieurs conventions (BTP 1596 et
                    1597, carrières et matériaux 87, 135, 211…) est listé sous
                    chacune, et son article ne désigne que l'une.
    brochure        un conteneur `TI` porte une brochure JO d'une convention
                    (décision 0005) : lien éditorial, jamais un critère
                    d'application. Même règle que `pit.link_agreements` : une
                    ligne par (accord, convention), la première brochure
                    commune dans l'ordre de la source.

Aucun de ces liens n'est daté par la source : la liste des textes d'un
conteneur est celle de sa dernière version publiée.

Idempotent : la table entière est recalculée, comparée à ce qui est écrit
par une empreinte de ligne (`rid`), et seul l'écart est écrit. Sans
changement amont, rien n'est écrit.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import Iterable, Optional

from ...schemas.common import content_hash
from ..rattachement import NATURE_CONVENTION, NATURE_TEXTE_ISOLE
from ..store import Store

#: Colonnes de la table, dans l'ordre d'écriture (hors `rid`).
COLONNES = ("node_id", "type", "idcc", "code", "conteneur", "texte", "rubrique",
            "brochure", "origine")

ORIGINE_TEXTE_ATTACHE = "STRUCTURE_TXT/TM/LIEN_TXT"
ORIGINE_BROCHURE = "NUMS_BROCH"

Ligne = tuple[Optional[str], ...]


def _conteneurs(db) -> dict[str, tuple[Optional[str], Optional[str], Optional[list[str]]]]:
    """Conteneurs KALI : `node_id` → (idcc, nature, brochures ou None si non lues)."""
    cols = {r[1] for r in db.execute("PRAGMA table_info(nodes)")}
    extra = "nature, brochures" if "brochures" in cols else "NULL, NULL"
    out = {}
    for nid, idcc, nature, broch in db.execute(
            f"SELECT node_id, idcc, {extra} FROM nodes "
            "WHERE kind = 'conteneur' AND fond = 'kali' COLLATE NOCASE"):
        if nature is None:            # base antérieure à DATA-05 : nature déduite de l'IDCC
            nature = NATURE_CONVENTION if idcc else NATURE_TEXTE_ISOLE
        out[nid] = (idcc, nature, json.loads(broch) if broch is not None else None)
    return out


def textes_attaches(db, conts: Optional[dict] = None) -> list[Ligne]:
    """Articles dont le texte figure dans le conteneur d'une autre convention.

    Une ligne par (article, convention X, texte) : l'article d'une
    convention Y ≠ X, ou d'un accord hors convention, dont un texte parent
    (arête `contient`) est listé par le conteneur de X. La rubrique est le
    `TITRE_TM` sous lequel le conteneur le liste."""
    conts = conts if conts is not None else _conteneurs(db)
    listes: dict[str, list[tuple[str, str, Optional[str]]]] = defaultdict(list)
    for c, t, rub in db.execute(
            "SELECT src, dst, label FROM edges WHERE kind = 'contient' "
            "AND src LIKE 'kali_cont:%' AND dst LIKE 'kali_text:%'"):
        idcc = conts.get(c, (None,))[0]
        if idcc:                       # le conteneur d'une convention, pas d'un accord TI
            listes[t].append((c, idcc, rub))
    if not listes:
        return []
    idcc_article = dict(db.execute(
        "SELECT node_id, idcc FROM nodes WHERE kind = 'article' AND fond = 'kali' COLLATE NOCASE"))
    out = []
    for a, t in db.execute(
            "SELECT DISTINCT dst, src FROM edges WHERE kind = 'contient' "
            "AND src LIKE 'kali_text:%' AND dst LIKE 'kali_arti:%'"):
        if a not in idcc_article:
            continue                   # article hors base : rien à rattacher
        propre = idcc_article[a]
        for c, x, rub in listes.get(t, ()):
            if x != propre:
                out.append((a, "texte_attache", x, None, c, t, rub, None, ORIGINE_TEXTE_ATTACHE))
    return out


def brochures(conts: dict) -> Optional[list[Ligne]]:
    """Accords `TI` situés par brochure : une ligne par (accord, convention).

    Même règle que `pit.link_agreements` (égalité exacte des numéros, première
    brochure commune dans l'ordre de la source). `None` si un conteneur au
    moins n'a pas ses brochures lues : une table partielle tairait des liens."""
    if any(b is None for _, _, b in conts.values()):
        return None
    par_idcc: dict[str, tuple[str, set[str]]] = {}
    for c, (idcc, nature, bs) in conts.items():
        if nature == NATURE_CONVENTION and idcc:
            par_idcc[idcc] = (c, set(bs))
    out = []
    for c, (_, nature, bs) in sorted(conts.items()):
        if nature != NATURE_TEXTE_ISOLE or not bs:
            continue
        for x, (cx, de_x) in sorted(par_idcc.items()):
            commune = [b for b in bs if b in de_x]
            if commune:
                out.append((c, "brochure", x, None, cx, None, None, commune[0], ORIGINE_BROCHURE))
    return out


def _rid(ligne: Ligne) -> str:
    return content_hash(list(ligne))


def deriver(store: Store) -> dict[str, object]:
    """Recalcule les rattachements dérivés et n'écrit que l'écart.

    Rend le décompte par type, les lignes ajoutées et retirées, et le
    contrôle du rattachement principal : articles dont le conteneur lu par
    l'étage 1 (`nodes.conteneur`) ne porte pas leur IDCC (0 attendu)."""
    db = store.db
    conts = _conteneurs(db)
    lignes = textes_attaches(db, conts)
    par_brochure = brochures(conts)
    lignes += par_brochure or []
    voulues = {_rid(x): x for x in lignes}
    store.ensure_rattachements()
    ecrites = {r[0] for r in db.execute("SELECT rid FROM rattachements")}
    ajout = [(rid, *voulues[rid]) for rid in voulues.keys() - ecrites]
    retrait = [(rid,) for rid in ecrites - voulues.keys()]
    db.executemany("DELETE FROM rattachements WHERE rid = ?", retrait)
    db.executemany(
        f"INSERT INTO rattachements(rid,{','.join(COLONNES)}) "
        f"VALUES (?{',?' * len(COLONNES)})", ajout)
    db.commit()

    ta = [x for x in lignes if x[1] == "texte_attache"]
    out: dict[str, object] = {
        "lignes": len(voulues), "ajoutees": len(ajout), "retirees": len(retrait),
        "texte_attache": {
            "lignes": len(ta), "articles": len({x[0] for x in ta}),
            "idcc": len({x[2] for x in ta}), "textes": len({x[5] for x in ta}),
            "articles_sans_idcc": _sans_idcc(db, {x[0] for x in ta}),
            "par_rubrique": dict(Counter(x[6] for x in ta).most_common()),
        },
        "brochure": None if par_brochure is None else {
            "lignes": len(par_brochure), "accords": len({x[0] for x in par_brochure}),
            "idcc": len({x[2] for x in par_brochure}),
        },
    }
    out["principal"] = controle_principal(db, conts)
    return out


def _sans_idcc(db, articles: Iterable[str]) -> int:
    ids = list(articles)
    n = 0
    for i in range(0, len(ids), 900):
        part = ids[i:i + 900]
        n += db.execute("SELECT COUNT(*) FROM nodes WHERE idcc IS NULL AND node_id IN ("
                        + ",".join("?" * len(part)) + ")", part).fetchone()[0]
    return n


def controle_principal(db, conts: Optional[dict] = None) -> dict[str, object]:
    """Le conteneur lu dans `CONTEXTE/CONTENEUR@cid` porte-t-il l'IDCC de l'article ?

    Sur une base sans la colonne (antérieure à DATA-10, non rejouée) :
    `{"lu": False}`. Une incohérence serait à consigner, pas à corriger ;
    aucune sur le fonds du 6 décembre 2026."""
    if "conteneur" not in {r[1] for r in db.execute("PRAGMA table_info(nodes)")}:
        return {"lu": False}
    conts = conts if conts is not None else _conteneurs(db)
    c: Counter[str] = Counter()
    for idcc, cont in db.execute(
            "SELECT idcc, conteneur FROM nodes WHERE kind = 'article' "
            "AND fond = 'kali' COLLATE NOCASE"):
        if cont is None:
            c["sans_conteneur"] += 1
        elif cont not in conts:
            c["conteneur_hors_base"] += 1
        elif conts[cont][0] != idcc:
            c["idcc_different"] += 1
        else:
            c["concordant"] += 1
    return {"lu": True, **dict(sorted(c.items()))}
