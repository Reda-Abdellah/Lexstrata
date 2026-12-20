"""Mesure du piège : à quel point les normes se ressemblent-elles entre elles ?

Thèse du projet, formulée de façon falsifiable : en droit conventionnel
français, la **similarité textuelle n'est pas corrélée à l'applicabilité**.
Deux articles quasi identiques appartiennent souvent à deux conventions
collectives différentes, donc à deux populations d'employeurs différentes ;
et deux rédactions successives du même article, elles aussi quasi identiques,
s'appliquent à deux périodes différentes.

Un système de recherche fondé sur la proximité sémantique voit ces paires
comme interchangeables. Elles ne le sont pas : choisir la mauvaise, c'est
citer un texte qui ne s'applique ni à ce salarié ni à cette date, avec
l'apparence complète d'une réponse sourcée.

Ce module ne discute pas la thèse, il la chiffre, sur le corpus réellement
ingéré :

* `exact_collisions`  — textes strictement identiques présents dans ≥ 2 IDCC
* `near_collisions`   — paires de Jaccard ≥ seuil, IDCC différents (MinHash/LSH)
* `temporal_ambiguity`— (IDCC, article) ayant plus d'une rédaction

Les trois tiennent en bibliothèque standard : la mesure doit pouvoir être
rejouée par un tiers sans installer quoi que ce soit.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from ..cookbook.store import Store

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
_WS_RE = re.compile(r"\s+")

MERSENNE = (1 << 61) - 1


def normalize(text: str) -> str:
    """Normalisation conservatrice.

    On retire les accents, la casse et la ponctuation, mais **pas les
    chiffres** : en droit conventionnel les chiffres sont souvent toute la
    différence entre deux textes par ailleurs identiques (un taux, un seuil,
    un nombre de jours). Les effacer gonflerait artificiellement le taux de
    collision et affaiblirait la mesure au lieu de la renforcer.
    """
    t = unicodedata.normalize("NFKD", text)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = _PUNCT_RE.sub(" ", t.lower())
    return _WS_RE.sub(" ", t).strip()


def shingles(text: str, k: int = 5) -> set[str]:
    """k-grammes de mots."""
    words = text.split()
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def _hash64(s: str) -> int:
    return int.from_bytes(hashlib.blake2b(s.encode("utf-8"), digest_size=8).digest(), "big")


class MinHash:
    """MinHash sans dépendance, permutations affines sur un corps premier."""

    def __init__(self, num_perm: int = 64, seed: int = 20261130) -> None:
        self.num_perm = num_perm
        rng = _lcg(seed)
        self.params = [((next(rng) % (MERSENNE - 1)) + 1, next(rng) % MERSENNE)
                       for _ in range(num_perm)]

    def signature(self, items: Iterable[str]) -> tuple[int, ...]:
        hs = [_hash64(x) % MERSENNE for x in items]
        if not hs:
            return tuple([MERSENNE] * self.num_perm)
        return tuple(
            min(((a * h + b) % MERSENNE) for h in hs) for a, b in self.params
        )


def _lcg(seed: int):
    x = seed
    while True:
        x = (6364136223846793005 * x + 1442695040888963407) % (1 << 64)
        yield x


def jaccard(sig_a: tuple[int, ...], sig_b: tuple[int, ...]) -> float:
    same = sum(1 for a, b in zip(sig_a, sig_b) if a == b)
    return same / len(sig_a)


@dataclass
class Report:
    articles_examined: int = 0
    articles_with_text: int = 0
    exact_groups: int = 0
    exact_cross_idcc_groups: int = 0
    exact_cross_idcc_articles: int = 0
    near_pairs_cross_idcc: int = 0
    near_articles_cross_idcc: int = 0
    chronicles: int = 0
    chronicles_multi_version: int = 0
    versions_max: int = 0
    naive_groups: int = 0
    naive_groups_mixing: int = 0
    examples: list[dict] = field(default_factory=list)

    def rate(self, n: int) -> str:
        if not self.articles_with_text:
            return "—"
        return f"{100 * n / self.articles_with_text:.1f} %"

    def render(self) -> str:
        L = [
            "Mesure de confusabilité du corpus",
            "=" * 34,
            f"articles examinés            : {self.articles_examined}",
            f"  dont avec texte            : {self.articles_with_text}",
            "",
            "— Collisions exactes (texte normalisé identique)",
            f"groupes de doublons          : {self.exact_groups}",
            f"  dont à cheval sur ≥2 IDCC  : {self.exact_cross_idcc_groups}",
            f"articles concernés           : {self.exact_cross_idcc_articles}"
            f"  ({self.rate(self.exact_cross_idcc_articles)} du corpus)",
            "",
            "— Quasi-collisions (MinHash, IDCC différents)",
            f"paires détectées             : {self.near_pairs_cross_idcc}",
            f"articles concernés           : {self.near_articles_cross_idcc}"
            f"  ({self.rate(self.near_articles_cross_idcc)} du corpus)",
            "",
            "— Ambiguïté temporelle (chroniques issues des liens de version)",
            f"chroniques                   : {self.chronicles}",
            f"  à plusieurs rédactions     : {self.chronicles_multi_version}"
            + (f"  ({100*self.chronicles_multi_version/self.chronicles:.1f} %)"
               if self.chronicles else ""),
            f"  rédactions max pour une    : {self.versions_max}",
            "",
            "— Danger de la clé naïve (IDCC, numéro d'article)",
            f"groupes (IDCC, numéro) > 1   : {self.naive_groups}",
            f"  mêlant ≥2 chroniques       : {self.naive_groups_mixing}"
            + (f"  ({100*self.naive_groups_mixing/self.naive_groups:.1f} % — "
               f"autant de chronologies fausses)" if self.naive_groups else ""),
        ]
        if self.examples:
            L += ["", "— Exemples"]
            for ex in self.examples[:5]:
                L.append(f"  · {ex['kind']} (J≈{ex.get('jaccard', 1.0):.2f})")
                L.append(f"      IDCC {ex['a_idcc']} {ex['a_id']}")
                L.append(f"      IDCC {ex['b_idcc']} {ex['b_id']}")
                L.append(f"      « {ex['excerpt'][:140]}… »")
        return "\n".join(L)


def measure(
    db_path: Path | str,
    *,
    min_words: int = 25,
    threshold: float = 0.85,
    num_perm: int = 64,
    bands: int = 16,
    limit: Optional[int] = None,
) -> Report:
    """Chiffre la confusabilité du corpus ingéré.

    `min_words` écarte les fragments trop courts (« Néant », « (voir annexe) »)
    dont la collision n'apprend rien. Le seuil de 0,85 est volontairement
    haut : on ne cherche pas « des textes qui se ressemblent », on cherche
    des textes qu'un système de recherche traiterait comme interchangeables.
    """
    store = Store(db_path, readonly=True)
    sql = ("SELECT node_id, idcc, num, text FROM nodes "
           "WHERE kind='article' AND text IS NOT NULL AND idcc IS NOT NULL")
    if limit:
        sql += f" LIMIT {int(limit)}"
    rows = store.query(sql)

    rep = Report(articles_examined=len(rows))

    # -- chroniques (ambiguïté temporelle) --------------------------------
    # On compte les vraies chroniques (étage 3), pas les groupes (IDCC, numéro) :
    # mesurer sur la clé naïve reviendrait à mesurer l'erreur qu'on dénonce.
    sizes = [
        r["c"]
        for r in store.query(
            "SELECT COUNT(*) c FROM nodes WHERE kind='article' AND chronicle_id IS NOT NULL "
            "GROUP BY chronicle_id"
        )
    ]
    rep.chronicles = len(sizes)
    rep.chronicles_multi_version = sum(1 for c in sizes if c > 1)
    rep.versions_max = max(sizes, default=0)
    rep.naive_groups = store.query(
        "SELECT COUNT(*) c FROM (SELECT idcc, num FROM nodes WHERE kind='article' "
        "AND idcc IS NOT NULL AND num <> '' GROUP BY idcc, num HAVING COUNT(*) > 1)"
    )[0]["c"]
    rep.naive_groups_mixing = store.query(
        "SELECT COUNT(*) c FROM (SELECT idcc, num FROM nodes WHERE kind='article' "
        "AND idcc IS NOT NULL AND num <> '' GROUP BY idcc, num "
        "HAVING COUNT(DISTINCT chronicle_id) > 1)"
    )[0]["c"]

    # -- préparation -------------------------------------------------------
    docs = []
    for r in rows:
        norm = normalize(r["text"])
        if len(norm.split()) < min_words:
            continue
        docs.append((r["node_id"], r["idcc"], norm, r["text"]))
    rep.articles_with_text = len(docs)
    if not docs:
        store.close()
        return rep

    # -- collisions exactes ------------------------------------------------
    by_hash: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for node_id, idcc, norm, _raw in docs:
        by_hash[hashlib.sha256(norm.encode()).hexdigest()].append((node_id, idcc))
    for group in by_hash.values():
        if len(group) < 2:
            continue
        rep.exact_groups += 1
        if len({idcc for _, idcc in group}) > 1:
            rep.exact_cross_idcc_groups += 1
            rep.exact_cross_idcc_articles += len(group)

    # -- quasi-collisions (LSH par bandes) ---------------------------------
    mh = MinHash(num_perm=num_perm)
    sigs: dict[str, tuple[int, ...]] = {}
    meta: dict[str, tuple[str, str]] = {}
    for node_id, idcc, norm, raw in docs:
        sigs[node_id] = mh.signature(shingles(norm))
        meta[node_id] = (idcc, raw)

    rows_per_band = max(1, num_perm // bands)
    buckets: dict[tuple[int, tuple[int, ...]], list[str]] = defaultdict(list)
    for node_id, sig in sigs.items():
        for b in range(bands):
            band = sig[b * rows_per_band : (b + 1) * rows_per_band]
            buckets[(b, band)].append(node_id)

    seen: set[tuple[str, str]] = set()
    touched: set[str] = set()
    for members in buckets.values():
        if len(members) < 2 or len(members) > 200:
            continue
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                a, b = sorted((members[i], members[j]))
                if (a, b) in seen:
                    continue
                seen.add((a, b))
                if meta[a][0] == meta[b][0]:
                    continue  # même IDCC : la confusion y est moins grave
                j_est = jaccard(sigs[a], sigs[b])
                if j_est < threshold:
                    continue
                rep.near_pairs_cross_idcc += 1
                touched.update((a, b))
                if len(rep.examples) < 10:
                    rep.examples.append({
                        "kind": "quasi-identique, IDCC différents",
                        "jaccard": j_est,
                        "a_id": a, "a_idcc": meta[a][0],
                        "b_id": b, "b_idcc": meta[b][0],
                        "excerpt": " ".join(meta[a][1].split())[:200],
                    })
    rep.near_articles_cross_idcc = len(touched)
    store.close()
    return rep
