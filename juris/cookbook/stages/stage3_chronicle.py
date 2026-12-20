"""Étage 3 — reconstruire les chroniques : « quelle rédaction, à quelle date ».

Une chronique regroupe toutes les rédactions successives d'un même article.
C'est la structure qui permet de répondre à la question la plus banale et la
plus mal traitée du domaine : *quel texte était applicable à la date des
faits ?*

La tentation est de la reconstituer par la clé évidente — même convention,
même numéro d'article. Mesuré sur le fonds complet, c'est faux : dans la
CCN 1261, 126 articles portent le numéro « 1 ». Ils n'appartiennent pas à
une chronique de 126 rédactions, mais à 62 chroniques distinctes — autant
d'accords et d'avenants attachés à la même convention, chacun ayant son
propre article 1er. Grouper par
(IDCC, numéro) fabriquerait une chronologie imaginaire — et une chronologie
imaginaire produit des réponses datées avec aplomb et fausses.

La source porte l'information exacte : `VERSIONS/LIEN_ART` liste, dans chaque
fichier d'article, toutes les versions connues de *cet* article. Ces liens
forment un graphe dont les composantes connexes sont précisément les
chroniques. On les calcule par union-find, sans heuristique.

Une chronique bien formée enchaîne ses rédactions : la fin de l'une est le
début de la suivante. Quand la source dit autre chose, l'étage 3 le consigne
dans `anomalies`, sur les **deux** rédactions de la paire, sans corriger une
date ni écarter un nœud (DATA-06) :

    chevauchement:<début>/<fin>:<rédaction voisine>
    trou:<début>/<fin>:<rédaction voisine>

`<début>/<fin>` est un intervalle semi-ouvert, en notation ISO 8601 : les
dates où les deux rédactions sont en vigueur ensemble (chevauchement), ou
celles où aucune ne l'est (trou). Une requête à une date sait ainsi si
l'anomalie la concerne sans relire la voisine ; l'identifiant de la voisine
dit où regarder. Un chevauchement est consigné sur les deux rédactions parce
qu'une requête filtrée peut n'en rendre qu'une.

La lecture des paires est celle de la mesure (`PAIRES_NON_RACCORDEES`, dans
`declaration.py`) : rédactions consécutives dans l'ordre des débuts, borne
inconnue ignorée. Le seuil `chevauchements_consignes_pct` ne peut donc pas
compter un chevauchement que l'étage n'a pas vu.

Ces deux formes appartiennent à l'étage 3 : il les recalcule à chaque
passage, retire celles devenues fausses, et ne touche à aucune autre
anomalie (`validite_inversee:…`, écrite par l'étage 1). `Store.upsert_nodes`
réécrit `anomalies` quand une archive réémet un nœud ; l'étage 3, rejoué en
fin de build, les rétablit. Rejouer sans changement amont n'écrit aucune
ligne. Rien n'y est propre à KALI : un fonds dont le parseur émet des arêtes
`remplace_version` entre articles datés en bénéficie tel quel.
"""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from typing import Optional

from ..declaration import ANOMALIE_CHEVAUCHEMENT, PAIRES_NON_RACCORDEES

ANOMALIE_TROU = "trou"

# Formes d'anomalie dont l'étage 3 est le seul auteur, et qu'il recalcule.
# Une forme abandonnée doit y rester tant qu'une base peut la porter : c'est
# ce qui permet au rejeu de la retirer.
FORMES_ETAGE3 = frozenset({ANOMALIE_CHEVAUCHEMENT, ANOMALIE_TROU})


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:          # compression de chemin
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)   # racine déterministe


def _forme(anomalie: str) -> str:
    return anomalie.split(":", 1)[0]


def anomalies_d_intervalle(
    db: sqlite3.Connection,
) -> tuple[dict[str, list[str]], dict[str, int]]:
    """Les anomalies que la chronologie de la source impose, par rédaction.

    Rend, pour chaque rédaction concernée, ses anomalies triées, et le nombre
    de paires par forme. La fenêtre d'un chevauchement va du début de la
    seconde rédaction à la première des deux fins connues ; celle d'un trou,
    de la fin de la première au début de la seconde.
    """
    par_noeud: dict[str, set[str]] = defaultdict(set)
    paires = {ANOMALIE_CHEVAUCHEMENT: 0, ANOMALIE_TROU: 0}
    for _chron, _vs, ve, ns, ne, _an, _nan, a, b in db.execute(PAIRES_NON_RACCORDEES.format(fond="")):
        if ve > ns:
            forme, fenetre = ANOMALIE_CHEVAUCHEMENT, f"{ns}/{ve if ne is None else min(ve, ne)}"
        else:
            forme, fenetre = ANOMALIE_TROU, f"{ve}/{ns}"
        paires[forme] += 1
        par_noeud[a].add(f"{forme}:{fenetre}:{b}")
        par_noeud[b].add(f"{forme}:{fenetre}:{a}")
    return {n: sorted(v) for n, v in par_noeud.items()}, paires


def consigner_intervalles(db: sqlite3.Connection) -> dict[str, int]:
    """Inscrit dans `anomalies` les chevauchements et les trous des chroniques.

    N'écrit que les lignes dont la liste change : celles de l'étage 1 gardent
    leur place et leur ordre, celles de l'étage 3 suivent, triées. Une
    anomalie d'intervalle que la source ne justifie plus est retirée ; une
    liste devenue vide redevient `NULL`, comme à l'ingestion. Ne valide pas :
    c'est à l'appelant de le faire, avec le reste de l'étage.
    """
    attendues, paires = anomalies_d_intervalle(db)
    actuelles = {
        r[0]: json.loads(r[1])
        for r in db.execute("SELECT node_id, anomalies FROM nodes WHERE anomalies IS NOT NULL")
    }
    a_revoir = set(attendues) | {
        n for n, liste in actuelles.items() if any(_forme(x) in FORMES_ETAGE3 for x in liste)
    }
    ecritures: list[tuple[Optional[str], str]] = []
    ajoutees = retirees = 0
    for n in sorted(a_revoir):
        avant = actuelles.get(n, [])
        apres = [x for x in avant if _forme(x) not in FORMES_ETAGE3] + attendues.get(n, [])
        if apres != avant:
            ajoutees += len(set(apres) - set(avant))
            retirees += len(set(avant) - set(apres))
            ecritures.append((json.dumps(apres, ensure_ascii=False) if apres else None, n))
    db.executemany("UPDATE nodes SET anomalies = ? WHERE node_id = ?", ecritures)
    return {
        "chevauchements_consignes": paires[ANOMALIE_CHEVAUCHEMENT],
        "trous_consignes": paires[ANOMALIE_TROU],
        "redactions_avec_anomalie_d_intervalle": len(attendues),
        "anomalies_ajoutees": ajoutees,
        "anomalies_retirees": retirees,
        "lignes_anomalies_ecrites": len(ecritures),
    }


def build_chronicles(store) -> dict[str, object]:
    """Calcule et inscrit `chronicle_id` sur chaque nœud d'article, puis
    consigne les chevauchements et les trous de chaque chronique.

    L'identifiant retenu est le plus petit identifiant de la composante :
    arbitraire mais **stable**, donc citable et comparable d'un rejeu à
    l'autre. Un article sans lien de version est sa propre chronique. Seules
    les lignes qui changent sont écrites : un rejeu sans changement amont
    rend `lignes_chronique_ecrites` et `lignes_anomalies_ecrites` à zéro.
    """
    store.db.execute("CREATE INDEX IF NOT EXISTS idx_nodes_chron ON nodes(chronicle_id)")

    uf = _UnionFind()
    for r in store.db.execute(
        "SELECT src, dst FROM edges WHERE kind = 'remplace_version'"
    ):
        uf.union(r["src"], r["dst"])

    rows = store.db.execute(
        "SELECT node_id, chronicle_id FROM nodes WHERE kind = 'article'"
    ).fetchall()
    updates = [
        (c, r["node_id"]) for r in rows if (c := uf.find(r["node_id"])) != r["chronicle_id"]
    ]
    store.db.executemany("UPDATE nodes SET chronicle_id = ? WHERE node_id = ?", updates)
    consignes = consigner_intervalles(store.db)
    store.db.commit()

    q = store.db.execute
    n_chron = q(
        "SELECT COUNT(DISTINCT chronicle_id) c FROM nodes WHERE kind='article'"
    ).fetchone()["c"]
    multi = q(
        "SELECT COUNT(*) c FROM (SELECT chronicle_id FROM nodes WHERE kind='article' "
        "GROUP BY chronicle_id HAVING COUNT(*) > 1)"
    ).fetchone()["c"]
    longest = q(
        "SELECT COUNT(*) c FROM nodes WHERE kind='article' GROUP BY chronicle_id "
        "ORDER BY c DESC LIMIT 1"
    ).fetchone()
    # Ce que la clé naïve (IDCC, numéro) prétendrait regrouper, pour comparaison.
    naive = q(
        "SELECT COUNT(*) c FROM (SELECT idcc, num FROM nodes WHERE kind='article' "
        "AND idcc IS NOT NULL AND num <> '' GROUP BY idcc, num HAVING COUNT(*) > 1)"
    ).fetchone()["c"]
    faux = q(
        "SELECT COUNT(*) c FROM (SELECT idcc, num FROM nodes WHERE kind='article' "
        "AND idcc IS NOT NULL AND num <> '' GROUP BY idcc, num "
        "HAVING COUNT(DISTINCT chronicle_id) > 1)"
    ).fetchone()["c"]
    return {
        "chroniques": n_chron,
        "chroniques_multi_versions": multi,
        "redactions_max": longest["c"] if longest else 0,
        "groupes_idcc_num_multiples": naive,
        "dont_melangeant_plusieurs_chroniques": faux,
        "lignes_chronique_ecrites": len(updates),
        **consignes,
    }


def chronicle_of(store, node_id: str) -> Optional[str]:
    r = store.db.execute(
        "SELECT chronicle_id FROM nodes WHERE node_id = ?", (node_id,)
    ).fetchone()
    return r["chronicle_id"] if r else None
