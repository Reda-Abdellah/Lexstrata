"""Audit de l'étage 2 contre la vérité du banc, sur le fonds entier.

Le banc tire 200 questions ; une famille d'erreurs rare dans le tirage peut
être fréquente dans le fonds. Ici, pour **chaque** rédaction en vigueur et
étendue (`VIGUEUR_ETEN`), on compare la date d'opposabilité de la base
(`ext_start`, propagée du texte contenant par l'étage 2) à celle que donne la
règle R4 de la vérité (publication au JORF de l'extension du texte qui a
introduit la rédaction). Pas d'échantillon, pas de modèle : un décompte.

Lecture des catégories, du point de vue d'un employeur non adhérent :

* `accord_date` / `accord_sans_date` : base et vérité disent la même chose ;
* `base_plus_tot` : la base rend la rédaction opposable avant la vérité.
  Entre les deux dates, `pit` affirme une obligation qui n'existait pas ;
* `base_plus_tard` : l'inverse, `pit` dit « étendu après » à tort ;
* `base_sans_date` : `pit` s'abstient là où la source permet de conclure ;
* `base_date_verite_sans` : `pit` affirme là où la vérité s'abstient.
"""
from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import date
from pathlib import Path

from .truth import Article, Truth, article_reserve


def audit_extension(truth: Truth, base_path: Path | str) -> dict:
    base = sqlite3.connect(f"file:{base_path}?mode=ro", uri=True)
    ext_base = {r[0].split(":", 1)[-1]: r[1] for r in base.execute(
        "SELECT node_id, ext_start FROM nodes WHERE kind = 'article' AND state = 'VIGUEUR_ETEN'")}
    base.close()
    chron = truth.chronicles()
    first: dict[str, str] = {}
    for r in truth.db.execute("SELECT id, debut FROM articles"):
        c = chron.get(r["id"], r["id"])
        if c not in first or (r["debut"] or "") < first[c][1]:
            first[c] = (r["id"], r["debut"] or "")
    cats: Counter = Counter()
    how_c: Counter = Counter()
    src_c: Counter = Counter()
    jours_plus_tot: list[int] = []
    exemples: dict[str, list[str]] = {}
    for r in truth.db.execute("SELECT * FROM articles WHERE etat = 'VIGUEUR_ETEN'"):
        art = Article(r)
        is_first = first.get(chron.get(r["id"], r["id"]), (None,))[0] == r["id"]
        _, how, _, ext = truth.introducer_extension(art, is_first)
        e = ext.jorf if ext and ext.jorf and not ext.reserves and not article_reserve(r["text"]) else None
        b = ext_base.get(r["id"])
        if b is None and e is None:
            cat = "accord_sans_date"
        elif b == e:
            cat = "accord_date"
        elif b is None:
            cat = "base_sans_date"
        elif e is None:
            cat = "base_date_verite_sans"
        elif b < e:
            cat = "base_plus_tot"
            # fenêtre où `pit` affirme à tort : de l'entrée en vigueur de la
            # rédaction (ou de la date de la base, si elle est postérieure)
            # jusqu'à la publication retenue par la vérité
            debut = max(b, r["debut"] or b)
            jours_plus_tot.append(max(0, (date.fromisoformat(e) - date.fromisoformat(debut)).days))
        else:
            cat = "base_plus_tard"
        cats[cat] += 1
        how_c[(cat, how)] += 1
        if e is not None:
            src_c[(cat, ext.source)] += 1
        exemples.setdefault(cat, [])
        if len(exemples[cat]) < 3:
            exemples[cat].append(f"{r['id']} base={b} verite={e} ({how})")
    jours_plus_tot.sort()
    med = jours_plus_tot[len(jours_plus_tot) // 2] if jours_plus_tot else 0
    fenetre_nulle = sum(1 for j in jours_plus_tot if j == 0)
    return {
        "redactions_etendues": sum(cats.values()),
        "categories": dict(cats.most_common()),
        "par_introducteur": {f"{c} / {h}": n for (c, h), n in how_c.most_common()},
        "source_de_la_date_verite": {f"{c} / {x}": n for (c, x), n in src_c.most_common()},
        "base_plus_tot_fenetre_jours_mediane": med,
        "base_plus_tot_fenetre_nulle": fenetre_nulle,
        "exemples": exemples,
    }
