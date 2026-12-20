"""Résolution « point-in-time » : la requête que la similarité ne sait pas faire.

Une question juridique réelle n'est jamais « quel texte ressemble à ma
question ». Elle est :

    « Pour un salarié relevant de l'IDCC 1090, quelle rédaction de
      l'article 12 était applicable au 14 mars 2019, et m'était-elle
      opposable alors que je n'adhère à aucune organisation signataire ? »

Trois contraintes imbriquées — champ d'application, date, opposabilité — dont
aucune n'est sémantique. Les traiter par filtre déterministe donne une
réponse exacte ou aucune réponse. Les traiter par plongement vectoriel donne
toujours une réponse, parfois la bonne : c'est le pire des deux mondes pour
un usage juridique.

La recherche lexicale/sémantique garde son rôle — trouver *de quoi* on parle
quand l'utilisateur ne connaît pas le numéro d'article — mais elle s'exerce
après ces filtres, jamais à leur place. Ici, la requête plein texte
(`requete`, index FTS5 de `fts.py`) est un filtre de plus sur l'ensemble
désigné par les filtres exacts : aucun tri ni aucune coupe « top k » n'a lieu
avant eux, et le classement BM25 n'ordonne que ce qu'ils ont retenu.

La base s'ouvre en lecture seule (`Store(readonly=True)`) : interroger ne
l'écrit jamais. Une base de test se passe déjà ouverte, sous forme de `Store`.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from ..cookbook.store import Store
from . import fts

if TYPE_CHECKING:
    from .fait_generateur import ApplicationAuFait, FaitGenerateur
    from .nota import PasEncoreApplicable


@dataclass
class Hit:
    node_id: str
    chronicle_id: Optional[str]
    num: Optional[str]
    title: Optional[str]
    idcc: Optional[str]
    state: str
    valid_start: Optional[str]
    valid_end: Optional[str]
    extended: Optional[bool]
    path: str
    text: Optional[str]
    ext_start: Optional[str] = None
    ext_source: Optional[str] = None
    # Ce qu'il faut pour citer et auditer (ACCES-01) : rendu tel que stocké.
    fond: Optional[str] = None
    ext_end: Optional[str] = None
    geo: Optional[str] = None
    parents: list[str] = field(default_factory=list)
    anomalies: list[str] = field(default_factory=list)
    provenance: Optional[dict] = None
    score: Optional[float] = None   # BM25 (plus petit = meilleur), sous `requete` seulement
    # `Scope` v2 (DATA-10) : rattachement principal et niveau, tels que stockés ;
    # territoire lu sur l'article, à défaut sur son texte parent (APPLI_GEO) ;
    # `rattachement` : le lien dérivé par lequel l'article répond au filtre de
    # convention quand ce n'est pas son propre IDCC (`texte_attache`), sinon None.
    code: Optional[str] = None
    conteneur: Optional[str] = None
    niveau: Optional[str] = None
    territoire: Optional[str] = None
    rattachement: Optional[dict] = None

    def cite(self) -> str:
        ext = {True: "étendu", False: "non étendu", None: "—"}[self.extended]
        if self.extended is None and self.ext_source == "texte":
            ext = f"extension héritée du texte, {self.ext_start}"
        art = f"art. {self.num}" if self.num else (self.title or self.node_id)
        # Un article de code (LEGI) n'a pas d'IDCC : son code le situe.
        head = f"IDCC {self.idcc}" if self.idcc else (self.code or "IDCC ?")
        return (
            f"{head} · {art} · {self.state} ({ext}) "
            f"[{self.valid_start or '-∞'} → {self.valid_end or '∞'}] · {self.node_id}"
        )


# ---------------------------------------------------------------------------
# Qualification d'un article à une date
# ---------------------------------------------------------------------------
#
# Deux questions distinctes, chacune à trois issues : oui, non, et « la
# source ne permet pas de le dire ». La troisième ne se confond jamais avec
# la deuxième. Un article dont on ignore s'il était opposable n'est pas
# listé parmi les opposables, mais il est décompté : en droit, un silence se
# lit comme une absence de norme.

_IN_FORCE_STATES = "('VIGUEUR','VIGUEUR_ETEN','VIGUEUR_NON_ETEN')"

# Vigueur à la date. Elle se lit sur l'intervalle de validité, pas sur l'état
# *actuel* : une rédaction remplacée en 2006 était bel et bien en vigueur en
# 2003. L'état actuel ne sert qu'à interpréter une date de fin absente — si
# l'article est encore en vigueur, l'intervalle est ouvert ; s'il ne l'est
# plus, la date de fin manque dans la source et la question est indécidable.
_VALIDITY = f"""CASE
    WHEN valid_start IS NULL THEN
        CASE WHEN valid_end IS NOT NULL AND valid_end <= :at THEN 'hors_vigueur'
             ELSE 'indeterminee' END
    WHEN valid_start > :at THEN 'hors_vigueur'
    WHEN valid_end IS NOT NULL THEN
        CASE WHEN valid_end > :at THEN 'en_vigueur' ELSE 'hors_vigueur' END
    WHEN state IN {_IN_FORCE_STATES} THEN 'en_vigueur'
    ELSE 'indeterminee'
END"""

# Opposabilité à toute la branche, à la date. Seul un arrêté d'extension
# daté et antérieur à `at` la fonde. « Étendu » sans date ne permet de
# répondre ni oui ni non pour une date passée.
#
# Une rédaction historique ne dit plus si elle était étendue ; l'étage 2 lui
# fait hériter l'extension datée de son texte parent (`ext_source = 'texte'`,
# décision 0004). Antérieure à `at`, elle forme une issue distincte : ni
# listée par défaut, ni confondue avec l'absence d'information. Postérieure,
# l'article n'était pas étendu à la date, quoi qu'il en soit ensuite : c'est
# une exclusion pour raison connue. `{src}` vaut `NULL` sur une base sans la
# colonne : les réponses y sont celles d'avant la décision.
_OPPOSABILITY = """CASE
    WHEN extended = 1 AND ext_start IS NOT NULL AND ext_start <= :at THEN 'opposable'
    WHEN extended = 1 AND ext_start IS NOT NULL THEN 'etendu_apres'
    WHEN extended = 1 THEN 'extension_non_datee'
    WHEN extended = 0 THEN 'non_etendu'
    WHEN {src} = 'texte' AND ext_start <= :at THEN 'extension_heritee'
    WHEN {src} = 'texte' THEN 'etendu_apres'
    ELSE 'extension_non_renseignee'
END"""

# Règle R2 de la vérité du banc (ACCES-03, option `close_by_successor`) : une
# rédaction sortie de vigueur sans date de fin est close par l'entrée en
# vigueur d'une rédaction postérieure de sa chronique (début strictement
# postérieur), si celle-ci a lieu au plus tard à la date. Mesuré sur ce que
# la source date (rédactions sorties de vigueur avec une fin et une suivante) :
# la fin est le début de la suivante pour 89,2 % des REMPLACE et 92,6 % des
# MODIFIE, mais pour 36,1 % des ABROGE, 24,7 % des PERIME, 15,6 % des DENONCE,
# dont la fin est le plus souvent postérieure (chevauchement que la règle
# masquerait). La règle ne vaut donc que pour REMPLACE et MODIFIE ; elle
# n'est pas appliquée par défaut (4,2 % des REMPLACE datés finissent après le
# début de leur suivante), comme l'extension héritée (décision 0004).
_CLOSED_BY_SUCCESSOR = """(state IN ('REMPLACE','MODIFIE') AND valid_end IS NULL
    AND valid_start IS NOT NULL AND chronicle_id IS NOT NULL AND EXISTS (
        SELECT 1 FROM nodes s WHERE s.chronicle_id = nodes.chronicle_id
        AND s.valid_start > nodes.valid_start AND s.valid_start <= :at))"""

_VALIDITY_R2 = _VALIDITY.replace(
    "    ELSE 'indeterminee'\nEND",
    f"    WHEN {_CLOSED_BY_SUCCESSOR} THEN 'hors_vigueur'\n    ELSE 'indeterminee'\nEND")
if _VALIDITY_R2 == _VALIDITY:          # `_VALIDITY` réécrite sans adapter ce remplacement
    raise RuntimeError("pit : la règle R2 ne s'insère plus dans _VALIDITY")

# Fenêtres consignées dans `anomalies` (ACCES-03). La source se contredit sur
# l'intervalle ; la base l'a consigné sans corriger, et `pit` le fait valoir à
# toute date de la fenêtre, semi-ouverte `[début, fin[` :
#
#   trou:<début>/<fin>:<voisine>           étage 3 (DATA-06) : aucune des deux
#                                          rédactions consécutives n'est en vigueur
#   chevauchement:<début>/<fin>:<voisine>  étage 3 : les deux le sont ensemble
#   validite_inversee:<début>><fin>        étage 1 : DATE_FIN antérieure à
#                                          DATE_DEBUT ; fenêtre `[fin, début[`
#
# Toutes les dates sont ISO à dix caractères : les bornes se lisent à
# position fixe derrière le préfixe, et se comparent comme des chaînes.


def _window(form: str) -> str:
    """Première anomalie `form` dont la fenêtre couvre `:at`, ou NULL.

    Sous-requête corrélée sur la ligne de `nodes` ; ne lit `json_each` que
    pour les quelque 7 000 rédactions qui portent une anomalie."""
    p = f"{form}:"
    n = len(p)
    if form == "validite_inversee":       # <début>><fin> : fenêtre [fin, début[
        lo, hi = f"substr(j.value, {n + 12}, 10)", f"substr(j.value, {n + 1}, 10)"
    else:                                 # <début>/<fin>:<voisine>
        lo, hi = f"substr(j.value, {n + 1}, 10)", f"substr(j.value, {n + 12}, 10)"
    return (
        "CASE WHEN nodes.anomalies IS NULL OR NOT json_valid(nodes.anomalies) THEN NULL "
        f"ELSE (SELECT j.value FROM json_each(nodes.anomalies) j "
        f"WHERE substr(j.value, 1, {n}) = '{p}' AND {lo} <= :at AND :at < {hi} "
        "ORDER BY j.value LIMIT 1) END"
    )


# Issues qui ne permettent pas de conclure, avec leur libellé de restitution.
UNDETERMINED = {
    "validite_indeterminee":
        "vigueur à cette date non déterminable (date de début absente, "
        "ou article sorti de vigueur sans date de fin dans la source)",
    "extension_non_datee":
        "étendu, mais la source ne date pas l'extension : opposabilité à "
        "cette date non déterminable",
    "extension_non_renseignee":
        "statut d'extension non renseigné par la source (rédaction "
        "historique ou texte sans régime d'extension)",
    "extension_heritee":
        "extension datée et antérieure, héritée du texte parent mais non "
        "confirmée à l'article (rédaction historique : la source ne dit plus "
        "si elle était étendue)",
    "trou_dans_la_chronique":
        "la date tombe dans un trou consigné entre deux rédactions consécutives "
        "de la chronique : aucune n'est en vigueur selon la source, qui ne dit "
        "pas pourquoi (lacune ou suspension) ; non déterminable, compté une fois "
        "par trou",
    "chevauchement":
        "en vigueur selon son intervalle, mais une autre rédaction de la même "
        "chronique l'est aussi à cette date (chevauchement consigné) : laquelle "
        "s'applique n'est pas déterminable",
    "validite_inversee":
        "la source donne une date de fin antérieure à la date de début ; la date "
        "tombe entre les deux bornes : vigueur non déterminable",
}

# Raisons d'opposabilité indécidable, rendues par `undetermined()` sous
# `require_extension`. L'extension héritée en sort quand on l'inclut.
_UNDETERMINED_OPP = ("extension_non_datee", "extension_non_renseignee")

#: Motifs tirés des fenêtres consignées. `chevauchement` porte sur des
#: articles en vigueur ; les deux autres, sur des articles hors vigueur selon
#: leur intervalle, comptés à part comme `validite_indeterminee`.
INTERVAL_REASONS = ("chevauchement", "trou_dans_la_chronique", "validite_inversee")


@dataclass
class Census:
    """Décompte, à une date, de tout ce que les filtres désignent.

    `in_force` est le nombre total d'articles en vigueur (pas seulement ceux
    affichés) ; `by_opposability` ventile ceux qu'aucun chevauchement consigné
    ne couvre ; `undetermined_validity` compte ceux dont la vigueur même n'est
    pas décidable.

    `by_interval` (ACCES-03) compte les motifs tirés des fenêtres consignées,
    chacun à zéro compris quand la base les lit : `chevauchement` (articles en
    vigueur, `in_force = sum(by_opposability) + chevauchement`),
    `trou_dans_la_chronique` (un par trou, pas par rédaction) et
    `validite_inversee` (hors vigueur selon l'intervalle retenu). Vide quand
    `PointInTime(read_anomalies=False)`.
    """

    at: date
    in_force: int
    by_opposability: dict[str, int]
    undetermined_validity: int
    by_interval: dict[str, int] = field(default_factory=dict)
    # DATA-10 : sous un filtre de convention, les articles en vigueur selon le
    # lien qui les y fait répondre (`conteneur` : leur propre IDCC ;
    # `texte_attache` : leur texte figure dans le conteneur demandé). Somme :
    # `in_force`. Sous un filtre de code : `code`. Vide sans filtre.
    by_rattachement: dict[str, int] = field(default_factory=dict)

    @property
    def opposable(self) -> int:
        return self.by_opposability.get("opposable", 0)

    @property
    def inherited(self) -> int:
        """En vigueur, extension héritée du texte, datée et antérieure."""
        return self.by_opposability.get("extension_heritee", 0)

    @property
    def overlapping(self) -> int:
        """En vigueur, mais dans un chevauchement consigné qui couvre la date."""
        return self.by_interval.get("chevauchement", 0)


@dataclass
class LinkedAgreement:
    """Accord hors convention (conteneur `TI`) qui partage une brochure avec
    la convention demandée. `in_force` : ses articles en vigueur à la date."""

    node_id: str
    title: Optional[str]
    brochure: str
    in_force: int


@dataclass
class OutsideAgreements:
    """Accords hors convention en vigueur à une date (décision 0005).

    `linked` : ceux qui partagent une brochure avec la convention demandée,
    par nombre d'articles en vigueur décroissant. `unsituated` : le nombre
    de ceux qu'aucune brochure ne rattache à une convention (sans brochure,
    ou brochure d'aucune convention), quelle que soit la convention demandée."""

    linked: list[LinkedAgreement]
    unsituated: int


class PointInTime:
    """Interroge la base à une date donnée.

    `db` : chemin de la base, ouverte en lecture seule ; ou un `Store` déjà
    ouvert (tests, ou code qui vient de l'écrire).
    """

    def __init__(
        self, db: Path | str | Store, *,
        read_anomalies: bool = True, close_by_successor: bool = False,
    ) -> None:
        """`read_anomalies=False` : ignorer les fenêtres consignées (trous,
        chevauchements, intervalles inversés) — réponses d'avant ACCES-03.
        `close_by_successor=True` : appliquer la règle R2 aux rédactions
        REMPLACE ou MODIFIE sans date de fin (voir `_CLOSED_BY_SUCCESSOR`)."""
        self.store = db if isinstance(db, Store) else Store(db, readonly=True)
        # Une base antérieure à la décision 0004 n'a pas `ext_source` tant
        # que l'étage 2 n'a pas été rejoué : on la lit sans, sans l'écrire.
        cols = {r["name"] for r in self.store.query("PRAGMA table_info(nodes)")}
        src = "ext_source" if "ext_source" in cols else "NULL"
        self._opp = _OPPOSABILITY.format(src=src)
        # `Scope` v2 (DATA-10) : colonnes et table absentes d'une base
        # antérieure, lue sans l'écrire ; les réponses y sont celles d'avant.
        v2 = ",".join(c if c in cols else f"NULL AS {c}" for c in ("code", "conteneur", "niveau"))
        self._cols = (
            "node_id,chronicle_id,num,title,idcc,state,valid_start,valid_end,"
            f"extended,ext_start,{src} AS ext_source,path,text,"
            f"fond,ext_end,geo,parents,anomalies,provenance,{v2}"
        )
        self._has_code = "code" in cols
        self._ratt = self.store.has_rattachements()
        self._codes: Optional[list[str]] = None
        self.read_anomalies = read_anomalies
        self.close_by_successor = close_by_successor
        self._vig = _VALIDITY_R2 if close_by_successor else _VALIDITY
        # Une base sans fenêtres consignées (étage 3 non rejoué) rend les
        # réponses d'avant ACCES-03 : les sous-requêtes n'y trouvent rien.
        self._win = {f: (_window(f) if read_anomalies else "NULL")
                     for f in ("chevauchement", "trou", "validite_inversee")}
        self._stage3: Optional[bool] = None
        self._conts: Optional[dict[str, sqlite3.Row]] = None

    def has_interval_anomalies(self) -> bool:
        """La base porte-t-elle les trous et chevauchements de l'étage 3 ?

        Non tant que `build` n'a pas été rejoué avec DATA-06 : `pit` y rend
        alors les réponses d'avant ACCES-03, sans le savoir. Moins d'une
        milliseconde par l'index `idx_nodes_anom` ; lu une fois."""
        if self._stage3 is None:
            self._stage3 = bool(self.store.query(
                "SELECT 1 FROM nodes WHERE anomalies IS NOT NULL AND "
                "(instr(anomalies, '\"trou:') OR instr(anomalies, '\"chevauchement:')) LIMIT 1"))
        return self._stage3

    @property
    def has_rattachements(self) -> bool:
        """La base porte-t-elle les rattachements dérivés de l'étage 6 (DATA-10) ?"""
        return self._ratt

    def codes(self) -> list[str]:
        """Codes (LEGI) que la base porte, par `nodes.code` ; lus une fois."""
        if self._codes is None:
            self._codes = [r[0] for r in self.store.query(
                "SELECT DISTINCT code FROM nodes WHERE code IS NOT NULL ORDER BY code")
            ] if self._has_code else []
        return self._codes

    def _scope_clause(self, idcc: Optional[str], code: Optional[str],
                      textes_attaches: bool, params: dict) -> list[str]:
        """Filtre de champ d'application : convention (`idcc`) ou code (`code`).

        Sous `idcc`, un article répond par son rattachement principal (son
        propre IDCC) ou, avec `textes_attaches` et une base qui les porte, par
        un rattachement `texte_attache` à cette convention (DATA-10, décision
        0010). La brochure n'y entre jamais : elle n'est pas un critère
        d'application (décision 0005). Un code se compare à `nodes.code`
        (`LEGITEXT…`, préfixe `legi_text:` toléré)."""
        out = []
        if idcc:
            params["idcc"] = idcc
            if textes_attaches and self._ratt:
                out.append("(idcc = :idcc OR node_id IN (SELECT node_id FROM rattachements "
                           "WHERE idcc = :idcc AND type = 'texte_attache'))")
            else:
                out.append("idcc = :idcc")
        if code:
            params["code"] = code.split(":", 1)[-1]
            out.append("code = :code" if self._has_code else "0")
        return out

    def _filters(
        self, at: Optional[date], idcc: Optional[str], num: Optional[str],
        contains: Optional[str], requete: Optional[str] = None, fond: Optional[str] = "kali",
        *, code: Optional[str] = None, textes_attaches: bool = True,
    ) -> tuple[list[str], dict]:
        # `+kind` : sans statistiques (pas d'ANALYZE, base ouverte en lecture),
        # SQLite préfère l'index sur `kind`, qui couvre deux nœuds sur trois, à
        # celui sur `idcc` ; 0,47 s au lieu de 0,003 s pour un IDCC. Le `+`
        # écarte `kind` du choix d'index, sans rien changer au résultat.
        where = ["+kind = 'article'"]
        params: dict = {"at": at.isoformat() if at else None}
        # Fonds : KALI par défaut. Depuis DATA-08, le Code du travail (LEGI)
        # est dans la même base, sans IDCC ; sans ce filtre, une question sans
        # `idcc` compterait ses articles parmi ceux de la convention.
        # `fond=None` : tous les fonds. Comparaison sans casse : la base écrit
        # la valeur de `Fond` (« kali »), des bases d'essai écrivent « KALI ».
        # Un code (DATA-10) désigne son fonds : le filtre de fonds ne s'y
        # applique pas.
        if fond and not code:
            where.append("fond = :fond COLLATE NOCASE")
            params["fond"] = fond
        where += self._scope_clause(idcc, code, textes_attaches, params)
        if num:
            where.append("num = :num")
            params["num"] = num
        if contains:
            where.append("text LIKE :contains")
            params["contains"] = f"%{contains}%"
        if requete:
            where.append(fts.clause_filtre())
            params["requete"] = requete
        return where, params

    def _fts_requis(self, requete: Optional[str]) -> None:
        if requete and not fts.disponible(self.store):
            raise fts.IndexAbsent(self.store.path)

    def _qualified(self, where: list[str], cols: Optional[str] = None) -> str:
        """Lignes désignées par `where`, qualifiées à `:at`.

        Colonnes ajoutées : `v` (vigueur), `o` (opposabilité), `m` (l'issue de
        la ligne, une seule) et `pk` (clé de décompte). Ordre des motifs :
        vigueur indécidable ; hors vigueur selon l'intervalle mais entre des
        bornes inversées, puis dans un trou ; en vigueur mais dans un
        chevauchement ; sinon, en vigueur, l'opposabilité. Un trou est compté
        une fois : ses deux rédactions partagent `pk` (fenêtre et plus petit
        identifiant de la paire). `a_trou` : l'anomalie du trou, brute.

        `LIMIT -1` (aucune limite) interdit à SQLite d'aplatir la sous-requête
        dans la requête englobante, où chaque mention de `v` ou `o`
        recalculerait l'expression : recensement du fonds entier au 14 mars
        2019, 1 111 ms aplati, 734 ms ainsi (698 ms avant ACCES-03)."""
        w = self._win
        return (
            "SELECT *, CASE "
            "WHEN v = 'indeterminee' THEN 'validite_indeterminee' "
            "WHEN v = 'hors_vigueur' AND a_inv IS NOT NULL THEN 'validite_inversee' "
            "WHEN v = 'hors_vigueur' AND a_trou IS NOT NULL THEN 'trou_dans_la_chronique' "
            "WHEN v = 'en_vigueur' AND a_chev IS NOT NULL THEN 'chevauchement' "
            "WHEN v = 'en_vigueur' THEN o END AS m, "
            "CASE WHEN v = 'hors_vigueur' AND a_inv IS NULL AND a_trou IS NOT NULL "
            "THEN substr(a_trou, 6, 21) || min(node_id, substr(a_trou, 28)) "
            "ELSE node_id END AS pk "
            f"FROM (SELECT {cols or self._cols}, ({self._vig}) v, ({self._opp}) o, "
            f"({w['chevauchement']}) a_chev, ({w['trou']}) a_trou, "
            f"({w['validite_inversee']}) a_inv "
            "FROM nodes WHERE " + " AND ".join(where) + " LIMIT -1)"
        )

    def in_force(
        self,
        at: date,
        *,
        idcc: Optional[str] = None,
        num: Optional[str] = None,
        require_extension: bool = False,
        include_inherited: bool = False,
        contains: Optional[str] = None,
        requete: Optional[str] = None,
        limit: int = 50,
        fond: Optional[str] = "kali",
        code: Optional[str] = None,
        textes_attaches: bool = True,
    ) -> list[Hit]:
        """Articles en vigueur à la date `at`, rédactions historiques comprises.

        `idcc` : les articles de la convention, puis, avec `textes_attaches`
        (défaut), ceux dont le texte figure dans son conteneur sans qu'ils la
        désignent (rattachement `texte_attache`, `Hit.rattachement` ; DATA-10).
        `code` : les articles d'un code (LEGI), quel que soit `fond`.

        `require_extension=True` : ne garde que ce qui est opposable à toute
        la branche à cette date — un arrêté d'extension **daté** et antérieur
        à `at`, confirmé par l'état de l'article. Les articles dont
        l'opposabilité n'est pas déterminable sont exclus ici et rendus par
        `undetermined()` ; `census()` les compte.

        `include_inherited=True` ajoute les rédactions historiques dont
        l'extension, datée et antérieure, est héritée du texte parent
        (`Hit.ext_source == 'texte'`).

        Une rédaction qu'un chevauchement consigné couvre à la date n'est pas
        listée : elle est rendue par `undetermined()`, raison `chevauchement`
        (ACCES-03 ; `read_anomalies=False` pour l'ancien comportement).

        `requete` : expression FTS5 (voir `fts.expression`). Elle restreint
        l'ensemble retenu par les filtres exacts, puis le classe par BM25
        (`Hit.score`) ; la coupe `limit` vient après le filtre, jamais avant.

        `fond` : `'kali'` par défaut ; `None` pour tous les fonds.
        """
        self._fts_requis(requete)
        where, params = self._filters(at, idcc, num, contains, fond=fond, code=code,
                                      textes_attaches=textes_attaches)
        where.append(f"({_VALIDITY}) = 'en_vigueur'")
        if self.read_anomalies:
            where.append(f"({self._win['chevauchement']}) IS NULL")
        if require_extension:
            kept = "('opposable','extension_heritee')" if include_inherited else "('opposable')"
            where.append(f"({self._opp}) IN {kept}")
        params["limit"] = limit
        if requete:
            params["requete"] = requete
            rows = self.store.query(
                fts.cte_classement() + f"SELECT {self._cols}, m_score FROM nodes "
                "JOIN m ON m.m_node = nodes.node_id WHERE " + " AND ".join(where)
                + " ORDER BY m_score, idcc, num, valid_start, node_id LIMIT :limit",
                params,
            )
            return self._hits(rows, idcc=idcc, scores=True)
        rows = self.store.query(
            f"SELECT {self._cols} FROM nodes WHERE " + " AND ".join(where)
            + f" ORDER BY {self._primaire_d_abord(idcc)}idcc, num, valid_start, node_id "
            "LIMIT :limit",
            params,
        )
        return self._hits(rows, idcc=idcc)

    @staticmethod
    def _primaire_d_abord(idcc: Optional[str]) -> str:
        """Clé de tri : sous un filtre de convention, ses propres articles
        d'abord, ceux d'un texte attaché ensuite. Sans article attaché, l'ordre
        est celui d'avant DATA-10."""
        return "(idcc IS NOT :idcc), " if idcc else ""

    def _hits(self, rows, *, idcc: Optional[str] = None, scores: bool = False) -> list[Hit]:
        """Construit les `Hit` et les complète en deux lectures groupées :
        territoire du texte parent (APPLI_GEO), et, sous `idcc`, le lien
        `texte_attache` des articles qui ne désignent pas cette convention."""
        hits = [self._hit(r, score=r["m_score"] if scores else None) for r in rows]
        if not hits:
            return hits
        textes = sorted({h.parents[0] for h in hits if h.geo is None and h.parents})
        geo = dict(self._par_lots(
            "SELECT node_id, geo FROM nodes WHERE geo IS NOT NULL AND node_id IN ({})", textes))
        for h in hits:
            h.territoire = h.geo or (geo.get(h.parents[0]) if h.parents else None)
        autres = [h.node_id for h in hits if idcc and h.idcc != idcc]
        if autres and self._ratt:
            liens: dict[str, dict] = {}
            for r in sorted(self._par_lots(
                    "SELECT node_id, type, idcc, conteneur, texte, rubrique, origine "
                    "FROM rattachements WHERE type = 'texte_attache' AND idcc = ? "
                    "AND node_id IN ({})", autres, [idcc]),
                    key=lambda r: (r["node_id"], r["texte"])):
                liens.setdefault(r["node_id"], dict(r))
            for h in hits:
                h.rattachement = liens.get(h.node_id)
        return hits

    def _par_lots(self, sql: str, ids: list[str], avant: Optional[list] = None,
                  taille: int = 500) -> list[sqlite3.Row]:
        """`sql` (un `IN ({})`) sur `ids` par lots : borne du nombre de paramètres."""
        out: list[sqlite3.Row] = []
        for i in range(0, len(ids), taille):
            lot = ids[i:i + taille]
            out += self.store.query(sql.format(",".join("?" * len(lot))), [*(avant or []), *lot])
        return out

    def census(
        self,
        at: date,
        *,
        idcc: Optional[str] = None,
        num: Optional[str] = None,
        contains: Optional[str] = None,
        requete: Optional[str] = None,
        fond: Optional[str] = "kali",
        code: Optional[str] = None,
        textes_attaches: bool = True,
    ) -> Census:
        """Ce que la réponse ne montre pas : totaux et cas indéterminés.

        Sous `idcc`, `by_rattachement` ventile les articles en vigueur selon
        qu'ils désignent la convention (`conteneur`) ou n'y répondent que par
        un texte attaché (`texte_attache`) ; sous `code`, `{"code": n}`."""
        self._fts_requis(requete)
        where, params = self._filters(at, idcc, num, contains, requete, fond=fond, code=code,
                                      textes_attaches=textes_attaches)
        # Un trou se compte par paire, le reste par rédaction. Le lien (`p`) ne
        # se distingue que pour les articles en vigueur : une paire de trou
        # n'est jamais coupée en deux.
        p = ("CASE WHEN v = 'en_vigueur' AND idcc IS NOT :idcc THEN 0 ELSE 1 END"
             if idcc else "1")
        rows = self.store.query(
            f"SELECT v, m, {p} AS p, SUM(m <> 'trou_dans_la_chronique') "
            "+ COUNT(DISTINCT CASE WHEN m = 'trou_dans_la_chronique' THEN pk END) n "
            f"FROM ({self._qualified(where, cols='node_id, idcc')}) WHERE m IS NOT NULL "
            "GROUP BY v, m, p",
            params,
        )
        by_opp: dict[str, int] = {}
        by_interval = {k: 0 for k in INTERVAL_REASONS} if self.read_anomalies else {}
        undetermined = 0
        by_ratt: dict[str, int] = {}
        for r in rows:
            if r["m"] == "validite_indeterminee":
                undetermined += r["n"]
            elif r["m"] in INTERVAL_REASONS:
                by_interval[r["m"]] += r["n"]
            else:
                by_opp[r["m"]] = by_opp.get(r["m"], 0) + r["n"]
            if r["v"] == "en_vigueur" and (idcc or code):
                k = "code" if code else ("conteneur" if r["p"] else "texte_attache")
                by_ratt[k] = by_ratt.get(k, 0) + r["n"]
        if idcc and textes_attaches and self._ratt:
            by_ratt = {"conteneur": by_ratt.get("conteneur", 0),
                       "texte_attache": by_ratt.get("texte_attache", 0)}
        elif idcc:
            by_ratt = {"conteneur": by_ratt.get("conteneur", 0)}
        elif code:
            by_ratt = {"code": by_ratt.get("code", 0)}
        return Census(
            at=at, in_force=sum(by_opp.values()) + by_interval.get("chevauchement", 0),
            by_opposability=by_opp, undetermined_validity=undetermined,
            by_interval=by_interval, by_rattachement=by_ratt,
        )

    def undetermined(
        self,
        at: date,
        *,
        idcc: Optional[str] = None,
        num: Optional[str] = None,
        require_extension: bool = False,
        include_inherited: bool = False,
        contains: Optional[str] = None,
        requete: Optional[str] = None,
        limit: int = 50,
        fond: Optional[str] = "kali",
        code: Optional[str] = None,
        textes_attaches: bool = True,
    ) -> list[tuple[Hit, str]]:
        """Articles sur lesquels la base ne peut pas conclure, avec la raison.

        Toujours : ceux dont la vigueur à `at` est indécidable ; ceux que
        couvre à cette date une fenêtre consignée (ACCES-03) — chevauchement
        (en vigueur), trou de la chronique (une rédaction par trou, celle qui
        le précède si les filtres la désignent), intervalle inversé. Avec
        `require_extension` : en plus, ceux en vigueur dont l'opposabilité
        est indécidable, et ceux dont l'extension n'est qu'héritée du texte
        (raison `extension_heritee`), sauf si `include_inherited` les fait
        lister par `in_force()`.

        Sous `require_extension`, tout article en vigueur se trouve ainsi
        dans exactement une des trois issues : listé par `in_force()`, rendu
        ici, ou écarté pour une raison connue (étendu après, non étendu).
        Sans elle, dans exactement une des deux premières.
        """
        self._fts_requis(requete)
        where, params = self._filters(at, idcc, num, contains, requete, fond=fond, code=code,
                                      textes_attaches=textes_attaches)
        motifs = ("validite_indeterminee",) + (INTERVAL_REASONS if self.read_anomalies else ())
        reasons = ["m IN (" + ",".join(f"'{m}'" for m in motifs) + ")"]
        if require_extension:
            opp = _UNDETERMINED_OPP + (() if include_inherited else ("extension_heritee",))
            reasons.append(
                "(v = 'en_vigueur' AND m IN (" + ",".join(f"'{o}'" for o in opp) + "))"
            )
        params["limit"] = limit
        # Choix et coupe sur des lignes étroites, texte relu ensuite pour les
        # seules retenues : la fenêtre qui dédoublonne les trous trie tout ce
        # qui est non déterminable (61 000 lignes sur le fonds au 14 mars 2019
        # sous `require_extension`), et la trier avec le texte coûtait 0,5 s.
        keys = "node_id, idcc, num, valid_start, valid_end"
        picked = self.store.query(
            "SELECT node_id, m FROM (SELECT node_id, idcc, num, valid_start, m, "
            "ROW_NUMBER() OVER (PARTITION BY pk ORDER BY "
            "CASE WHEN valid_end = substr(a_trou, 6, 10) THEN 0 ELSE 1 END, node_id) rn "
            f"FROM ({self._qualified(where, cols=keys)}) WHERE " + " OR ".join(reasons)
            + f") WHERE rn = 1 ORDER BY {self._primaire_d_abord(idcc)}idcc, num, valid_start, "
            "node_id LIMIT :limit",
            params,
        )
        if not picked:
            return []
        ids = [p["node_id"] for p in picked]
        full = {r["node_id"]: r for r in self._par_lots(
            f"SELECT {self._cols} FROM nodes WHERE node_id IN ({{}})", ids)}
        hits = {h.node_id: h for h in self._hits([full[i] for i in ids], idcc=idcc)}
        return [(hits[p["node_id"]], p["m"]) for p in picked]

    def timeline(self, *, idcc: Optional[str], num: str,
                 fond: Optional[str] = "kali", code: Optional[str] = None,
                 textes_attaches: bool = True) -> list[Hit]:
        """Toutes les rédactions successives d'un article, dans l'ordre.

        C'est la vue qu'aucun assistant généraliste ne produit, et celle qui
        permet de vérifier une réponse plutôt que de la croire. L'ordre est
        celui de l'étage 3 (début, puis identifiant) : deux rédactions de même
        début s'y suivent toujours de la même façon (776 paires sur le fonds).
        Sans `idcc`, il faut un fonds (`fond='legi'` : le numéro y suffit) ou
        un code. Sous `idcc`, les articles d'un texte attaché à la convention
        en sont, comme dans `in_force` (DATA-10).
        """
        if not (idcc or fond or code):
            raise ValueError("timeline : `idcc`, un code ou un fonds")
        where = ["+kind='article'", "num = :num"]
        params: dict = {"num": num}
        where += self._scope_clause(idcc, code, textes_attaches, params)
        if fond and not code:
            where.append("fond = :fond COLLATE NOCASE")
            params["fond"] = fond
        # Les chroniques de la convention d'abord : `max_chroniques` coupe
        # après elles, pas au milieu, quand des textes attachés s'y ajoutent.
        rows = self.store.query(
            f"SELECT {self._cols} FROM nodes WHERE " + " AND ".join(where)
            + f" ORDER BY {self._primaire_d_abord(idcc)}chronicle_id, "
            "COALESCE(valid_start,'0000-01-01'), node_id",
            params,
        )
        return self._hits(rows, idcc=idcc)

    # -- lecture d'un article (ACCES-01) -------------------------------------

    def resolve_id(self, node_id: str) -> Optional[str]:
        """Identifiant complet d'un nœud, depuis sa forme préfixée ou brute.

        `KALIARTI000005845335` (forme de Légifrance et du banc) se lit
        `kali_arti:KALIARTI000005845335` : préfixe formé des quatre premières
        lettres (le fonds) et des quatre suivantes (la nature). À défaut, une
        recherche par suffixe, plus lente, tranche ; plusieurs nœuds de même
        suffixe ne donnent rien plutôt qu'un choix arbitraire.
        """
        node_id = node_id.strip()
        if self.store.query("SELECT 1 FROM nodes WHERE node_id = ?", (node_id,)):
            return node_id
        if ":" in node_id:
            return None
        guess = f"{node_id[:4].lower()}_{node_id[4:8].lower()}:{node_id}"
        if self.store.query("SELECT 1 FROM nodes WHERE node_id = ?", (guess,)):
            return guess
        rows = self.store.query("SELECT node_id FROM nodes WHERE node_id LIKE ? LIMIT 2",
                                (f"%:{node_id}",))
        return rows[0]["node_id"] if len(rows) == 1 else None

    def article(self, node_id: str) -> Optional[Hit]:
        """Un nœud par son identifiant, avec texte, provenance et anomalies."""
        nid = self.resolve_id(node_id)
        if nid is None:
            return None
        rows = self.store.query(f"SELECT {self._cols} FROM nodes WHERE node_id = ?", (nid,))
        return self._hits(rows)[0] if rows else None

    def qualify(self, node_id: str, at: date) -> Optional[tuple[str, str]]:
        """(vigueur, opposabilité) d'un nœud à la date `at`, par les mêmes
        règles que `in_force()` et `census()` : 'en_vigueur', 'hors_vigueur'
        ou 'indeterminee' ; puis l'une des issues de `_OPPOSABILITY`."""
        q = self.qualify_reason(node_id, at)
        return (q[0], q[1]) if q else None

    def qualify_reason(self, node_id: str, at: date) -> Optional[tuple[str, str, Optional[str]]]:
        """(vigueur, opposabilité, motif) d'un nœud à la date `at`.

        `motif` dit pourquoi la base ne conclut pas sur la vigueur de cette
        rédaction à cette date — `validite_indeterminee` ou l'un des
        `INTERVAL_REASONS` —, `None` sinon. L'opposabilité indécidable n'y
        figure pas : elle se lit sur la deuxième valeur."""
        rows = self.store.query(
            f"SELECT v, o, m FROM ({self._qualified(['node_id = :nid'], cols='node_id')})",
            {"at": at.isoformat(), "nid": node_id},
        )
        if not rows:
            return None
        r = rows[0]
        m = r["m"] if r["m"] in ("validite_indeterminee",) + INTERVAL_REASONS else None
        return r["v"], r["o"], m

    # -- fait générateur (DATA-16) ---------------------------------------------

    def application_au_fait(self, node_id: str, fait: "FaitGenerateur") -> Optional["ApplicationAuFait"]:
        """La rédaction de la chronique de `node_id` qui s'applique au fait daté `fait`.

        Règle du §2.9 bis de `docs/02` (`fait_generateur.selectionner`) : le NOTA de la
        rédaction la plus récente qui couvre le fait, sinon la rédaction en vigueur à la date
        du fait, par les mêmes règles de vigueur que `qualify_reason` (fenêtres consignées
        comprises) ; non déterminable, motif à l'appui, quand les NOTA ne permettent pas de
        conclure. `None` : nœud absent. Lecture seule."""
        from .fait_generateur import RedactionChronique, selectionner

        nid = self.resolve_id(node_id)
        if nid is None:
            return None
        cols = {r["name"] for r in self.store.query("PRAGMA table_info(nodes)")}
        nota = "nota" if "nota" in cols else "NULL AS nota"
        sel = f"SELECT node_id, num, fond, state, valid_start, valid_end, {nota} FROM nodes"
        rows = self.store.query(
            f"{sel} WHERE chronicle_id = (SELECT chronicle_id FROM nodes WHERE node_id = ?) "
            "AND chronicle_id IS NOT NULL", (nid,)) or self.store.query(f"{sel} WHERE node_id = ?",
                                                                         (nid,))

        def _d(s: Optional[str]) -> Optional[date]:
            return date.fromisoformat(s[:10]) if s else None

        chron = [RedactionChronique(node_id=r["node_id"], num=r["num"], fond=r["fond"],
                                    etat=r["state"], debut=_d(r["valid_start"]),
                                    fin=_d(r["valid_end"]), nota=r["nota"]) for r in rows]

        def vigueur(r: RedactionChronique, d: date) -> tuple[str, Optional[str]]:
            q = self.qualify_reason(r.node_id, d)
            return ("indeterminee", "absent") if q is None else (q[0], q[2])

        return selectionner(chron, fait, vigueur=vigueur)

    # -- application différée à la date (DATA-22) -----------------------------

    def pas_encore_applicable(self, node_id: str, at: date) -> Optional["PasEncoreApplicable"]:
        """« En vigueur, pas encore applicable » : ce que le NOTA de la rédaction dit
        de son application à `at` (décision 0032, `nota.application_a_la_date`).

        Un avertissement, jamais un filtre : `in_force`, `census` et
        `undetermined` n'en tiennent pas compte. `None` : rien à signaler —
        rédaction hors vigueur à `at` (mêmes règles que `qualify_reason`), sans
        NOTA lu (KALI, base d'avant DATA-13), ou NOTA sans date d'application
        unique postérieure à `at` ; ce silence ne dit pas qu'elle s'applique.
        Lecture seule."""
        from .nota import application_a_la_date, nota_de

        rows = self.store.query(f"SELECT fond, ({self._vig}) v FROM nodes WHERE node_id = :nid",
                                {"at": at.isoformat(), "nid": node_id})
        if not rows or (rows[0]["fond"] or "").lower() != "legi" or rows[0]["v"] != "en_vigueur":
            return None
        return application_a_la_date(nota_de(self.store.db, node_id), at)[1]

    def count_matching(
        self,
        *,
        idcc: Optional[str] = None,
        num: Optional[str] = None,
        contains: Optional[str] = None,
        requete: Optional[str] = None,
        fond: Optional[str] = None,
        code: Optional[str] = None,
        textes_attaches: bool = True,
    ) -> int:
        """Articles désignés par les filtres, **toutes dates confondues**.

        Sert à mesurer ce que le filtre de date retire : sans lui, une
        recherche rend toutes les rédactions successives d'un article, et
        celles d'autres conventions. Seule méthode dont le fonds n'est pas
        KALI par défaut : elle mesure ce qu'une recherche sans aucun filtre
        rendrait, tous fonds compris ; `fond` la restreint."""
        self._fts_requis(requete)
        if requete and not (idcc or num or contains or fond or code):
            # Le nombre de documents de l'index qui répondent : sans jointure.
            return self.store.query(fts.compte_seul(), {"requete": requete})[0][0]
        where, params = self._filters(None, idcc, num, contains, requete, fond=fond, code=code,
                                      textes_attaches=textes_attaches)
        return self.store.query(
            "SELECT COUNT(*) FROM nodes WHERE " + " AND ".join(where), params)[0][0]

    def outside_conventions(
        self, at: date, *, contains: Optional[str] = None, requete: Optional[str] = None
    ) -> int:
        """Articles KALI sans IDCC, en vigueur à `at` : ce que `--idcc` ne voit pas.

        Tous relèvent d'un conteneur `TI` (accord professionnel ou
        interprofessionnel, décision 0005). Le numéro d'article n'est pas
        filtré : il ne désigne rien hors de sa convention. Les filtres de
        texte, eux, s'appliquent."""
        self._fts_requis(requete)
        where, params = self._filters(at, None, None, contains, requete, fond="kali")
        where += ["idcc IS NULL", f"({_VALIDITY}) = 'en_vigueur'"]
        return self.store.query(
            "SELECT COUNT(*) FROM nodes WHERE " + " AND ".join(where), params)[0][0]

    def containers(self) -> Optional[dict[str, sqlite3.Row]]:
        """Conteneurs KALI avec nature et brochures (DATA-05), lus une fois.

        `None` si la base ne les porte pas : colonne absente (base antérieure,
        lue sans l'écrire), aucun conteneur, ou un conteneur au moins sans
        brochures lues (étage 1 rejoué en partie). Un calcul partiel tairait
        des accords ; mieux vaut « non calculé »."""
        if self._conts is None:
            cols = {r["name"] for r in self.store.query("PRAGMA table_info(nodes)")}
            rows = self.store.query(
                "SELECT node_id, title, idcc, nature, brochures FROM nodes "
                "WHERE kind = 'conteneur' AND fond = 'kali' COLLATE NOCASE"
            ) if "brochures" in cols else []
            ok = bool(rows) and all(r["brochures"] is not None for r in rows)
            self._conts = {r["node_id"]: r for r in rows} if ok else {}
        return self._conts or None

    def agreements_in_force(
        self, at: date, *, contains: Optional[str] = None, requete: Optional[str] = None,
    ) -> Optional[dict[str, int]]:
        """Accords hors convention en vigueur à `at` : conteneur `TI` → articles.

        Un accord est en vigueur s'il a au moins un article sans IDCC en
        vigueur à la date, sous les filtres de texte de `outside_conventions`.
        Un article se rattache aux conteneurs qui listent son texte (arête
        `contient`), comme dans la mesure de `rattachement.py` : un article à
        deux textes parents compte pour le conteneur de chacun. `None` : base
        sans brochures (voir `containers`)."""
        conts = self.containers()
        if conts is None:
            return None
        self._fts_requis(requete)
        where, params = self._filters(at, None, None, contains, requete, fond="kali")
        where += ["idcc IS NULL", f"({_VALIDITY}) = 'en_vigueur'"]
        rows = self.store.query(
            "WITH a AS (SELECT node_id FROM nodes WHERE " + " AND ".join(where) + "), "
            "t AS (SELECT DISTINCT e.src AS texte, a.node_id AS art FROM a JOIN edges e "
            "ON e.dst = a.node_id AND e.kind = 'contient' WHERE e.src LIKE 'kali_text:%') "
            "SELECT e.src AS cont, COUNT(DISTINCT t.art) AS n FROM t JOIN edges e "
            "ON e.dst = t.texte AND e.kind = 'contient' WHERE e.src LIKE 'kali_cont:%' "
            "GROUP BY e.src",
            params,
        )
        return {r["cont"]: r["n"] for r in rows
                if r["cont"] in conts and conts[r["cont"]]["nature"] == "TI"}

    def outside_agreements(
        self, at: date, idcc: str, *, contains: Optional[str] = None,
        requete: Optional[str] = None,
    ) -> Optional[OutsideAgreements]:
        """Accords hors convention en vigueur à `at`, situés par brochure (décision 0005).

        Voir `agreements_in_force` pour ce qu'est un accord en vigueur, et
        `link_agreements` pour le lien. Rien n'est rattaché à la convention
        ni présumé applicable. `None` : base sans brochures."""
        counts = self.agreements_in_force(at, contains=contains, requete=requete)
        if counts is None:
            return None
        return link_agreements(self.containers(), counts, idcc)

    def last_archive(self) -> Optional[sqlite3.Row]:
        """Dernière archive rejouée : la base dit le droit à cette date-là."""
        rows = self.store.query("SELECT name, stamp FROM archives ORDER BY stamp DESC LIMIT 1")
        return rows[0] if rows else None

    def chronicle(self, node_id: str) -> list[Hit]:
        """Les rédactions successives de l'article auquel appartient `node_id`.

        C'est la seule forme correcte de chronologie : elle suit les liens de
        version déclarés par la source, pas une clé reconstruite.
        """
        rows = self.store.query(
            f"SELECT {self._cols} FROM nodes WHERE chronicle_id = ("
            "  SELECT chronicle_id FROM nodes WHERE node_id = ?) "
            "ORDER BY COALESCE(valid_start,'0000-01-01'), node_id",
            (node_id,),
        )
        return self._hits(rows)

    def chronicles_under(self, *, idcc: Optional[str], num: str,
                         fond: Optional[str] = "kali", code: Optional[str] = None,
                         textes_attaches: bool = True) -> dict[str, list[Hit]]:
        """Regroupe par chronique réelle les articles d'un même (IDCC, numéro).

        Plus d'une entrée ici signifie que la clé (convention, numéro) ne
        désigne pas un article mais plusieurs — cas majoritaire sur KALI.
        """
        out: dict[str, list[Hit]] = {}
        for h in self.timeline(idcc=idcc, num=num, fond=fond, code=code,
                               textes_attaches=textes_attaches):
            out.setdefault(h.chronicle_id or "?", []).append(h)
        return out

    def gaps(self, *, idcc: str, num: str, textes_attaches: bool = True) -> list[tuple[str, str]]:
        """Trous et chevauchements dans une chronique.

        Un article dont les versions laissent un trou de trois mois signale
        une lacune d'ingestion ; deux versions qui se chevauchent signalent
        une incohérence amont. Dans les deux cas, mieux vaut le savoir que
        répondre quand même. Lus dans `anomalies` (étage 3) quand la base les
        porte, recalculés sur la vue (IDCC, numéro) sinon.
        """
        groups = self.chronicles_under(idcc=idcc, num=num, textes_attaches=textes_attaches)
        if self.read_anomalies and self.has_interval_anomalies():
            return [(e["type"], f"{e['chronique']} : {e['fin_precedente']} → "
                                f"{e['debut_suivante']} ({' / '.join(e['redactions'])})")
                    for e in self.consigned_gaps([h for hs in groups.values() for h in hs])]
        return [(kind, f"{chron} : {fin} → {debut}") for kind, chron, fin, debut
                in self.gaps_of(groups)]

    def consigned_gaps(self, hits: list[Hit]) -> list[dict]:
        """Trous et chevauchements consignés par l'étage 3 sur ces rédactions.

        Une entrée par paire, même si une seule des deux rédactions figure
        dans `hits` : la voisine est lue en base. C'est la lecture de la
        chronique entière, que ne donne pas la vue (IDCC, numéro) : mesuré sur
        le fonds, `gaps_of` y trouve 49 paires que l'étage 3 ne consigne pas
        (une rédaction renumérotée comble l'écart) et manque 324 des 3 598
        paires consignées. Clés : `type`, `chronique`, `fin_precedente`,
        `debut_suivante` (comme `gaps_of`), `redactions` (la paire, dans
        l'ordre de la chronique), `fenetre` (`[début, fin[` consigné)."""
        by_id = {h.node_id: h for h in hits}
        seen: set[tuple] = set()
        out: list[dict] = []
        for h in hits:
            for raw in h.anomalies:
                forme, _, reste = raw.partition(":")
                if forme not in ("trou", "chevauchement"):
                    continue
                fen, _, vois = reste.partition(":")
                d, _, f = fen.partition("/")
                key = (forme, d, f, *sorted((h.node_id, vois)))
                if key in seen:
                    continue
                seen.add(key)
                v = by_id.get(vois) or self.article(vois)
                if v is None:                    # voisine absente de la base
                    pair, fin, debut = [h.node_id, vois], d, f
                else:
                    a, b = sorted((h, v), key=lambda x: (x.valid_start or "0000-01-01", x.node_id))
                    pair, fin, debut = [a.node_id, b.node_id], a.valid_end, b.valid_start
                out.append({"type": forme, "chronique": h.chronicle_id or h.node_id,
                            "fin_precedente": fin, "debut_suivante": debut,
                            "redactions": pair, "fenetre": (d, f)})
        return sorted(out, key=lambda e: (e["chronique"], e["fenetre"], e["redactions"]))

    @staticmethod
    def gaps_of(groups: dict[str, list[Hit]]) -> list[tuple[str, str, str, str]]:
        """(type, chronique, fin précédente, début suivante) pour chaque trou
        ou chevauchement entre rédactions consécutives d'une même chronique,
        recalculés sur les rédactions données (dans l'ordre de `timeline`)."""
        out: list[tuple[str, str, str, str]] = []
        for chron, hits in groups.items():
            for a, b in zip(hits, hits[1:]):
                if a.valid_end and b.valid_start and a.valid_end != b.valid_start:
                    kind = "trou" if a.valid_end < b.valid_start else "chevauchement"
                    out.append((kind, chron, a.valid_end, b.valid_start))
        return out

    @staticmethod
    def _hit(r: sqlite3.Row, score: Optional[float] = None) -> Hit:
        ext = r["extended"]
        return Hit(
            node_id=r["node_id"], chronicle_id=r["chronicle_id"],
            num=r["num"], title=r["title"], idcc=r["idcc"],
            state=r["state"], valid_start=r["valid_start"], valid_end=r["valid_end"],
            extended=None if ext is None else bool(ext),
            path=r["path"], text=r["text"],
            ext_start=r["ext_start"], ext_source=r["ext_source"],
            fond=r["fond"], ext_end=r["ext_end"], geo=r["geo"],
            parents=_json(r["parents"], []), anomalies=_json(r["anomalies"], []),
            provenance=_json(r["provenance"], None), score=score,
            code=r["code"], conteneur=r["conteneur"], niveau=r["niveau"],
        )

    # -- rattachements (DATA-10) ----------------------------------------------

    def rattachements_de(self, node_id: str) -> list[dict]:
        """Tous les rattachements d'un nœud, principal d'abord, chacun avec son origine.

        Principal : lu sur sa ligne (`conteneur` et `idcc` sur KALI, `code`
        sur LEGI ; origine `CONTEXTE/CONTENEUR@cid`, ou `@num` sur une base
        antérieure qui n'a que l'IDCC). Puis les rattachements dérivés de
        l'étage 6 : `texte_attache` de l'article, et `brochure` de son
        conteneur quand c'est un accord hors convention (lien éditorial, à
        examiner, jamais un critère d'application)."""
        rows = self.store.query(f"SELECT {self._cols}, kind FROM nodes WHERE node_id = ?",
                                (node_id,))
        if not rows:
            return []
        r = rows[0]
        out: list[dict] = []
        vide = dict.fromkeys(("idcc", "code", "conteneur", "texte", "rubrique", "brochure"))
        if r["kind"] == "conteneur":
            pass                               # le conteneur définit la population
        elif r["conteneur"] or r["idcc"]:
            out.append({**vide, "type": "conteneur", "idcc": r["idcc"],
                        "conteneur": r["conteneur"],
                        "origine": "CONTEXTE/CONTENEUR@cid" if r["conteneur"]
                        else "CONTEXTE/CONTENEUR@num"})
        elif r["code"]:
            out.append({**vide, "type": "code", "code": r["code"],
                        "origine": "CONTEXTE/TEXTE@cid"})
        if not self._ratt:
            return out
        # Un accord hors convention : les brochures de son conteneur le situent.
        cibles = [node_id] + ([r["conteneur"]] if r["conteneur"] and not r["idcc"] else [])
        for x in self._par_lots(
                "SELECT type, idcc, code, conteneur, texte, rubrique, brochure, origine "
                "FROM rattachements WHERE node_id IN ({})", cibles):
            out.append(dict(x))
        ordre = {"conteneur": 0, "code": 0, "texte_attache": 1, "brochure": 2}
        return sorted(out, key=lambda d: (ordre.get(d["type"], 3), d["idcc"] or "",
                                          d["texte"] or "", d["brochure"] or ""))

    # -- suppressions de la source (DATA-17) ---------------------------------

    def suppressions_de(self, node_id: Optional[str] = None, *,
                        chronique: Optional[str] = None) -> list[dict]:
        """Rédactions que la source a supprimées (listes de suppression des
        deltas, décision 0027) : par identifiant (préfixé ou brut), ou celles
        d'une chronique. Chacune avec sa provenance : archive, date, liste,
        ligne, SHA-256 de la liste ; et ce que la ligne retirée disait (état,
        intervalle). Vide sur une base sans la table."""
        if not self.store.query("SELECT 1 FROM sqlite_master WHERE type='table' "
                                "AND name='suppressions'"):
            return []
        if chronique is not None:
            # Une rédaction retirée avant le calcul des chroniques n'a pas de
            # `chronicle_id` dans sa ligne gardée ; les liens de version, que la
            # suppression ne retire pas, la rattachent à sa chronique.
            rows = self.store.query(
                "WITH c AS (SELECT node_id FROM nodes WHERE chronicle_id = :c), "
                "v AS (SELECT e.dst AS id FROM edges e JOIN c ON c.node_id = e.src "
                "      WHERE e.kind = 'remplace_version' "
                "      UNION SELECT e.src FROM edges e JOIN c ON c.node_id = e.dst "
                "      WHERE e.kind = 'remplace_version') "
                "SELECT * FROM suppressions WHERE effet = 'retire' AND (node_id IN (SELECT id FROM v) "
                "OR json_extract(noeud, '$.chronicle_id') = :c) ORDER BY archive, node_id",
                {"c": chronique})
        else:
            nid = (node_id or "").strip()
            if ":" not in nid:
                nid = f"{nid[:4].lower()}_{nid[4:8].lower()}:{nid}"
            rows = self.store.query("SELECT * FROM suppressions WHERE effet = 'retire' "
                                    "AND node_id = ? ORDER BY archive", (nid,))
        out = []
        for r in rows:
            n = _json(r["noeud"], {}) or {}
            out.append({"node_id": r["node_id"], "archive": r["archive"],
                        "date": r["archive_date"], "liste": r["liste"], "ligne": r["ligne"],
                        "sha256": r["sha256"], "num": n.get("num"), "state": n.get("state"),
                        "valid_start": n.get("valid_start"), "valid_end": n.get("valid_end"),
                        "chronicle_id": n.get("chronicle_id")})
        return out

    def close(self) -> None:
        self.store.close()


def link_agreements(conts: dict, counts: dict[str, int], idcc: str) -> OutsideAgreements:
    """Situe par brochure les accords en vigueur (`counts`, conteneur → articles).

    `conts` : conteneurs KALI (`node_id` → ligne avec `title`, `idcc`,
    `nature`, `brochures` en JSON). Un accord est lié à la convention `idcc`
    s'il porte une de ses brochures — une seule en commun sur le fonds du 8
    novembre 2026, la première dans l'ordre de la source sinon ; non situé
    s'il ne porte la brochure d'aucune convention (`NATURE=IDCC`). Égalité
    exacte des numéros : « 3005T1 » est un tome, pas « 3005 »."""
    brochures = {c: _json(r["brochures"], []) for c, r in conts.items()}
    de_conventions = {b for c, r in conts.items()
                      if r["nature"] == "IDCC" and r["idcc"] for b in brochures[c]}
    de_x = {b for c, r in conts.items() if r["idcc"] == idcc for b in brochures[c]}
    linked: list[LinkedAgreement] = []
    unsituated = 0
    for c, n in counts.items():
        bs = brochures.get(c, [])
        commune = [b for b in bs if b in de_x]
        if commune:
            linked.append(LinkedAgreement(c, conts[c]["title"], commune[0], n))
        if not any(b in de_conventions for b in bs):
            unsituated += 1
    linked.sort(key=lambda x: (-x.in_force, x.node_id))
    return OutsideAgreements(linked=linked, unsituated=unsituated)


def _json(raw: Optional[str], default):
    """Colonne JSON telle que stockée ; illisible ou vide, la valeur par défaut."""
    if not raw:
        return default
    try:
        return json.loads(raw)
    except ValueError:
        return default
