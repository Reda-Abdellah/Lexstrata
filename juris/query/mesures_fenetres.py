"""Mesures d'ACCES-03 : ce que `pit` fait des fenêtres consignées, sur une base.

Trois mesures, rejouables sur toute base rebâtie avec l'étage 3 de DATA-06,
qui fondent les choix de `pit.py` (docs/02 §3.4, docs/06 §5) :

* `fenetres_a_dates` : à quelques dates, combien d'articles en vigueur, de
  rédactions dans un chevauchement consigné, de trous et de bornes inversées
  couvrent la date ; et combien de chroniques ont plusieurs rédactions en
  vigueur **sans** chevauchement consigné (fin ouverte, que l'étage 3 ne
  compare pas).
* `calibration_r2` : la règle R2 (une rédaction sortie de vigueur sans date de
  fin est close par l'entrée en vigueur de la suivante) confrontée à ce que
  la source date, par état ; et sa portée sur les rédactions sans fin.
* `ecarts_vue_cle` : écarts recalculés sur la vue (IDCC, numéro) contre les
  paires consignées sur la chronique entière.

    python -m juris.query.mesures_fenetres --db …/juris.sqlite

Lecture seule.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from .pit import _VALIDITY, PointInTime

DATES = ("1990-01-01", "2003-01-01", "2010-01-01", "2019-03-14", "2026-12-06")
_IN_FORCE = "('VIGUEUR','VIGUEUR_ETEN','VIGUEUR_NON_ETEN')"


def _connexion(db: Path | str) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def fenetres_a_dates(db: Path | str, dates=DATES) -> dict[str, dict]:
    """Par date, sur le fonds KALI entier : le recensement de `pit` et les
    chevauchements non consignés (chroniques à plusieurs rédactions en
    vigueur dont aucune ne porte de chevauchement couvrant la date)."""
    q = PointInTime(db)
    con = _connexion(db)
    out = {}
    for d in dates:
        at = date.fromisoformat(d)
        c = q.census(at)
        rows = con.execute(
            f"SELECT chronicle_id, state, valid_end, ({_VALIDITY}) v FROM nodes "
            "WHERE +kind='article' AND fond='kali' AND chronicle_id IN (SELECT chronicle_id "
            "FROM nodes WHERE +kind='article' GROUP BY chronicle_id HAVING COUNT(*) > 1)",
            {"at": d}).fetchall()
        vig = defaultdict(list)
        for r in rows:
            if r["v"] == "en_vigueur":
                vig[r["chronicle_id"]].append(r)
        multi = {k: v for k, v in vig.items() if len(v) > 1}
        # Chroniques dont les rédactions en vigueur ne sont pas toutes dans un
        # chevauchement consigné couvrant la date.
        consignees = {h.chronicle_id for h, m in q.undetermined(at, limit=10**7)
                      if m == "chevauchement"}
        non_cons = {k: v for k, v in multi.items() if k not in consignees}
        out[d] = {
            "en_vigueur": c.in_force,
            "en_vigueur_dans_un_chevauchement": c.by_interval.get("chevauchement", 0),
            "trous_couvrant_la_date": c.by_interval.get("trou_dans_la_chronique", 0),
            "bornes_inversees_couvrant_la_date": c.by_interval.get("validite_inversee", 0),
            "vigueur_indeterminee": c.undetermined_validity,
            "chroniques_a_plusieurs_redactions_en_vigueur": len(multi),
            "dont_sans_chevauchement_consigne": len(non_cons),
            "dont_fins_toutes_ouvertes": sum(
                1 for v in non_cons.values() if all(r["valid_end"] is None for r in v)),
            "dont_couple_eten_non_eten": sum(
                1 for v in non_cons.values()
                if sorted(r["state"] for r in v) == ["VIGUEUR_ETEN", "VIGUEUR_NON_ETEN"]),
        }
    q.close()
    con.close()
    return out


def calibration_r2(db: Path | str, dates=DATES) -> dict[str, object]:
    """R2 contre la source. Pour chaque rédaction sortie de vigueur, datée de
    bout en bout, et suivie dans sa chronique d'une rédaction de début
    strictement postérieur : fin = début suivant (la règle aurait dit vrai),
    fin après (elle aurait masqué un chevauchement), fin avant (elle aurait
    été prudente : indéterminée sur le trou)."""
    con = _connexion(db)
    suiv = ("(SELECT MIN(s.valid_start) FROM nodes s WHERE s.chronicle_id = n.chronicle_id "
            "AND s.kind='article' AND s.valid_start > n.valid_start)")
    cal: dict[str, Counter] = defaultdict(Counter)
    for r in con.execute(
            f"SELECT state, valid_end ve, {suiv} ns FROM nodes n WHERE kind='article' "
            f"AND chronicle_id IS NOT NULL AND valid_start IS NOT NULL AND valid_end IS NOT NULL "
            f"AND state NOT IN {_IN_FORCE}"):
        if r["ns"] is None:
            continue
        k = "fin_egale" if r["ve"] == r["ns"] else ("fin_apres" if r["ve"] > r["ns"] else "fin_avant")
        cal[r["state"]][k] += 1
    sans_fin = con.execute(
        f"SELECT state, valid_start vs, {suiv} ns, anomalies FROM nodes n WHERE kind='article' "
        f"AND valid_start IS NOT NULL AND valid_end IS NULL AND state NOT IN {_IN_FORCE}").fetchall()
    portee = Counter()
    for r in sans_fin:
        portee[(r["state"], "avec_suivante" if r["ns"] else "sans_suivante")] += 1
    par_date = {}
    for d in dates:
        ind = [r for r in sans_fin if r["vs"] <= d]
        clos = [r for r in ind if r["ns"] and r["ns"] <= d and r["state"] in ("REMPLACE", "MODIFIE")]
        par_date[d] = {"sorties_sans_fin_indeterminees": len(ind), "closes_par_r2": len(clos)}
    con.close()
    return {
        "calibration": {s: {**c, "total": sum(c.values()),
                            "fin_egale_pct": round(100 * c["fin_egale"] / sum(c.values()), 1),
                            "fin_apres_pct": round(100 * c["fin_apres"] / sum(c.values()), 1)}
                        for s, c in sorted(cal.items())},
        "sans_fin": {f"{s}/{k}": n for (s, k), n in sorted(portee.items())},
        "par_date": par_date,
    }


def ecarts_vue_cle(db: Path | str) -> dict[str, int]:
    """Paires recalculées sur la vue (IDCC, numéro), comme le faisait
    `historique`, contre les paires de la chronique entière (étage 3)."""
    con = _connexion(db)
    par = defaultdict(list)
    for r in con.execute(
            "SELECT chronicle_id, node_id, idcc, num, valid_start, valid_end FROM nodes "
            "WHERE kind='article' AND chronicle_id IN (SELECT chronicle_id FROM nodes "
            "WHERE kind='article' GROUP BY chronicle_id HAVING COUNT(*) > 1)"):
        par[r[0]].append(tuple(r))
    con.close()

    def paires(rs):
        rs = sorted(rs, key=lambda r: (r[4] or "0000-01-01", r[1]))
        return {(a[1], b[1]) for a, b in zip(rs, rs[1:])
                if a[5] and b[4] and a[5] != b[4]}

    c = Counter()
    for rs in par.values():
        ref = paires(rs)
        cles = defaultdict(list)
        for r in rs:
            cles[(r[2], r[3])].append(r)
        vue = set().union(*(paires(sub) for sub in cles.values()))
        c["paires_consignees"] += len(ref)
        c["paires_vue_cle"] += len(vue)
        c["vue_cle_non_consignees"] += len(vue - ref)
        c["consignees_manquees_par_la_vue_cle"] += len(ref - vue)
    return dict(c)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", required=True)
    a = p.parse_args()
    print(json.dumps({"fenetres_a_dates": fenetres_a_dates(a.db),
                      "calibration_r2": calibration_r2(a.db),
                      "ecarts_vue_cle": ecarts_vue_cle(a.db)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
