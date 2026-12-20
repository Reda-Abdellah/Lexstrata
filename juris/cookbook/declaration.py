"""Déclaration d'un cookbook : les étages que `build` exécute, les seuils qu'il rapporte.

Un cookbook se déclare dans `cookbooks/<nom>/<nom>.toml`, lu par `tomllib`
(bibliothèque standard, décision 0003). Le schéma est **fermé** : une clé que
le code ne lit pas est refusée au chargement, un étage qui nomme une fonction
introuvable aussi. C'est ce qui empêche la déclaration de redevenir
décorative : elle ne peut porter que ce que `build` exécute ou mesure. Le
descriptif (source, licence, archives ingérées) vit dans le `README.md` du
cookbook.

Un seuil non tenu est un **indicateur**, rapporté avec la valeur mesurée ; il
ne fait pas échouer le build (décision 0003). Un seuil se fixe avant de
mesurer, et ne s'abaisse pas en silence.

Un fonds, une ou plusieurs déclarations **sœurs** (DATA-15, décision 0024) :
`declarations(Fond.LEGI)` les rend toutes (les codes sociaux, les codes
fiscaux), `for_fond` la seule d'un fonds qui n'en a qu'une (KALI). Des sœurs
déclarent chacune un périmètre (les textes LEGI qu'elles lisent), disjoints :
`build` les rejoue ensemble, en une passe par archive, et mesure les seuils de
chacune sur son seul périmètre. Ce qu'un étage restreint (les textes, sur
LEGI) est un paramètre déclaré (`params`), lié à l'appel au chargement : un
paramètre que l'appel n'accepte pas y est refusé, comme une clé inconnue.
"""
from __future__ import annotations

import functools
import hashlib
import importlib
import inspect
import operator
import re
import sqlite3
import tomllib
from functools import cached_property
from pathlib import Path
from typing import Any, Callable, Iterable, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator

from ..schemas.common import Fond

COOKBOOKS_ROOT = Path(__file__).resolve().parents[2] / "cookbooks"

# Préfixe de l'anomalie qu'un chevauchement de chronique doit porter pour être
# compté comme consigné. L'étage 3 l'écrit (DATA-06), à partir de la lecture
# ci-dessous.
ANOMALIE_CHEVAUCHEMENT = "chevauchement"

# Paires de rédactions consécutives d'une même chronique qui ne se raccordent
# pas : rédactions ordonnées par date de début (puis identifiant, pour un
# résultat stable), fin de l'une comparée au début de la suivante, borne
# inconnue ignorée. Une seule lecture pour la mesure (`Mesures._intervalles`)
# et pour la consignation (étage 3) : elles ne peuvent pas diverger.
# Colonnes : chronique, début, fin, début suivant, fin suivante, anomalies,
# anomalies suivantes, rédaction, rédaction suivante.
# Gabarit : `{fond}` reçoit une clause de fonds (`Mesures._f()`) pour la
# mesure d'une déclaration, ou "" pour l'étage 3, qui consigne sur toute la base.
PAIRES_NON_RACCORDEES = """
WITH s AS (
  SELECT chronicle_id, node_id, valid_start vs, valid_end ve, anomalies an,
         LEAD(valid_start) OVER w ns, LEAD(valid_end) OVER w ne,
         LEAD(anomalies)   OVER w nan, LEAD(node_id) OVER w nid
  FROM nodes WHERE kind='article' AND chronicle_id IS NOT NULL{fond}
  WINDOW w AS (PARTITION BY chronicle_id
               ORDER BY COALESCE(valid_start, '0000-01-01'), node_id)
)
SELECT chronicle_id, vs, ve, ns, ne, an, nan, node_id, nid FROM s
WHERE ns IS NOT NULL AND ve IS NOT NULL AND ve <> ns
"""


#: Forme d'une unité de périmètre (un identifiant `LEGITEXT…`) : elle entre
#: telle quelle dans une clause SQL de mesure, elle ne peut rien porter d'autre.
_UNITE_RE = re.compile(r"^[A-Z]{4,8}\d+$")


class _Ferme(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Métriques : ce qu'un seuil peut nommer
# ---------------------------------------------------------------------------

Mesure = tuple[Optional[float], dict[str, Any]]


class Mesures:
    """Les métriques mesurables sur une base, calculées à la demande.

    Une métrique rend sa valeur et ses détails. Une valeur `None` signifie
    « non mesurable » (base vide, dénominateur nul) : le seuil est alors
    rapporté comme indéterminé, jamais comme tenu.
    """

    def __init__(self, db: sqlite3.Connection, fond: Optional[Fond] = None,
                 unites: Optional[Iterable[str]] = None) -> None:
        self.db = db
        # Une base peut porter plusieurs fonds (KALI et LEGI, DATA-08) : une
        # métrique se mesure sur le fonds de la déclaration, pas sur la base.
        # `None` : tous les fonds, comme avant.
        self.fond = fond
        # Et un fonds, plusieurs déclarations sœurs (DATA-15) : une métrique se
        # mesure sur le périmètre de la déclaration (`nodes.code`, les textes
        # LEGI qu'elle lit). `None` : tout le fonds (KALI, sans périmètre).
        self.unites = None if unites is None else tuple(unites)
        for u in self.unites or ():
            if not _UNITE_RE.match(u):
                raise ValueError(f"unité de périmètre illisible : {u!r}")

    def _u(self) -> str:
        """Clause de périmètre, à insérer après un `WHERE`. Les unités sont des
        identifiants vérifiés (`_UNITE_RE`), pas une entrée libre. Une base sans
        colonne `code` (aucun nœud LEGI écrit) se mesure sur le fonds, comme avant."""
        if not self.unites:
            return ""
        if "code" not in {r[1] for r in self.db.execute("PRAGMA table_info(nodes)")}:
            return ""
        return " AND code IN (" + ", ".join(f"'{u}'" for u in self.unites) + ")"

    def _f(self) -> str:
        """Clauses de fonds et de périmètre, à insérer après un `WHERE`."""
        if self.fond is None:
            return self._u()
        return f" AND fond = '{self.fond.value}'" + self._u()

    def extension_datee_pct(self) -> Mesure:
        """Part des articles étendus qui portent une date d'opposabilité."""
        r = self.db.execute(
            "SELECT COUNT(*), COALESCE(SUM(ext_start IS NOT NULL), 0) FROM nodes "
            "WHERE kind='article' AND state='VIGUEUR_ETEN'" + self._f()
        ).fetchone()
        n, d = r[0], r[1]
        pct = round(100 * d / n, 2) if n else None
        return pct, {"articles_etendus": n, "dates": d, "non_dates": n - d}

    @cached_property
    def _intervalles(self) -> dict[str, Any]:
        """Paires de rédactions consécutives d'une même chronique qui ne se raccordent pas.

        Même lecture que `PointInTime.gaps()` : rédactions ordonnées par date
        de début (puis identifiant, pour un résultat stable), et la fin de
        l'une comparée au début de la suivante. Une borne inconnue ne compte
        ni comme trou ni comme chevauchement. La requête est
        `PAIRES_NON_RACCORDEES`, que l'étage 3 lit aussi pour consigner.
        """
        rows = self.db.execute(PAIRES_NON_RACCORDEES.format(fond=self._f())).fetchall()
        ov = [r for r in rows if r[2] > r[3]]
        gp = [r for r in rows if r[2] < r[3]]
        multi = self.db.execute(
            "SELECT COUNT(*) FROM (SELECT chronicle_id FROM nodes WHERE kind='article' "
            "AND chronicle_id IS NOT NULL" + self._f()
            + " GROUP BY chronicle_id HAVING COUNT(*) > 1)"
        ).fetchone()[0]

        def consigne(an: Optional[str]) -> bool:
            return bool(an) and f'"{ANOMALIE_CHEVAUCHEMENT}' in an

        return {
            "chroniques_multi_versions": multi,
            "chroniques_avec_chevauchement": len({r[0] for r in ov}),
            "paires_chevauchement": len(ov),
            "dont_intervalle_identique": sum(1 for r in ov if r[1] == r[3] and r[2] == r[4]),
            "dont_meme_debut": sum(1 for r in ov if r[1] == r[3] and r[2] != r[4]),
            "dont_recouvrement_partiel": sum(1 for r in ov if r[1] != r[3]),
            "chevauchements_consignes": sum(1 for r in ov if consigne(r[5]) or consigne(r[6])),
            "paires_trou": len(gp),
            "chroniques_avec_trou": len({r[0] for r in gp}),
        }

    def chroniques_avec_chevauchement(self) -> Mesure:
        """Chroniques dont deux rédactions consécutives se recouvrent."""
        i = self._intervalles
        details = {k: v for k, v in i.items() if k != "chevauchements_consignes"}
        if i["chroniques_multi_versions"]:
            details["part_des_multi_versions_pct"] = round(
                100 * i["chroniques_avec_chevauchement"] / i["chroniques_multi_versions"], 2
            )
        return float(i["chroniques_avec_chevauchement"]), details

    def chevauchements_consignes_pct(self) -> Mesure:
        """Part des chevauchements qui portent leur anomalie (« anomalies consignées »).

        Sans chevauchement, il n'y a rien à consigner : 100 %.
        """
        i = self._intervalles
        n, c = i["paires_chevauchement"], i["chevauchements_consignes"]
        pct = round(100 * c / n, 2) if n else 100.0
        return pct, {"paires_chevauchement": n, "consignees": c}

    def nota_lu_pct(self) -> Mesure:
        """Part des rédactions d'articles LEGI dont le `NOTA` est lu (DATA-13).

        Lu : `nodes.nota` non NULL, vide compris (la rédaction n'en porte pas).
        Une base dont LEGI a été rejoué avant DATA-13 n'a pas la colonne, ou
        la laisse NULL : 0 %, et le seuil dit qu'il faut un `build --fond legi
        --force`. Mesuré sur LEGI quel que soit le fonds de la déclaration :
        KALI ne porte pas de NOTA en base ; sur le périmètre de la
        déclaration quand elle en a un (DATA-15). La colonne n'est jamais
        créée ici.
        """
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(nodes)")}
        n = self.db.execute(
            "SELECT COUNT(*) FROM nodes WHERE fond = 'legi' AND kind = 'article'"
            + self._u()).fetchone()[0]
        if not n:
            return None, {"articles": 0}
        if "nota" not in cols:
            return 0.0, {"articles": n, "lus": 0, "colonne_absente": True}
        lus, avec = self.db.execute(
            "SELECT COALESCE(SUM(nota IS NOT NULL), 0), COALESCE(SUM(nota <> ''), 0) FROM nodes "
            "WHERE fond = 'legi' AND kind = 'article'" + self._u()).fetchone()
        return round(100 * lus / n, 2), {"articles": n, "lus": lus, "avec_nota": avec,
                                         "sans_nota": lus - avec, "non_lus": n - lus}


    # ACCO (DATA-12) : les deux garanties de l'option B, mesurées sur le fonds
    # quel que soit celui de la déclaration. Les tables ACCO ne sont jamais
    # créées ici.

    def _acco(self) -> Optional[int]:
        return self.db.execute("SELECT COUNT(*) FROM nodes WHERE fond = 'acco'").fetchone()[0] or None

    def acco_sans_texte_pct(self) -> Mesure:
        """Part des accords d'entreprise (ACCO) sans texte en base : l'option B
        n'ingère que les métadonnées."""
        n = self._acco()
        if not n:
            return None, {"accords": 0}
        sans = self.db.execute("SELECT COUNT(*) FROM nodes WHERE fond = 'acco' "
                               "AND text IS NULL AND text_hash IS NULL").fetchone()[0]
        return round(100 * sans / n, 2), {"accords": n, "sans_texte": sans, "avec_texte": n - sans}

    def acco_metadonnees_pct(self) -> Mesure:
        """Part des accords d'entreprise qui ont leur ligne de métadonnées
        (`accords_entreprise`) et une provenance au SHA-256 lisible."""
        n = self._acco()
        if not n:
            return None, {"accords": 0}
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name = 'accords_entreprise'"
                               ).fetchone():
            return 0.0, {"accords": n, "table_absente": True}
        ok = self.db.execute(
            "SELECT COUNT(*) FROM nodes n JOIN accords_entreprise a USING (node_id) "
            "WHERE n.fond = 'acco' AND length(json_extract(n.provenance, '$.sha256')) = 64"
        ).fetchone()[0]
        return round(100 * ok / n, 2), {"accords": n, "complets": ok, "incomplets": n - ok}


METRICS: dict[str, Callable[[Mesures], Mesure]] = {
    "extension_datee_pct": Mesures.extension_datee_pct,
    "chroniques_avec_chevauchement": Mesures.chroniques_avec_chevauchement,
    "chevauchements_consignes_pct": Mesures.chevauchements_consignes_pct,
    "nota_lu_pct": Mesures.nota_lu_pct,
    "acco_sans_texte_pct": Mesures.acco_sans_texte_pct,
    "acco_metadonnees_pct": Mesures.acco_metadonnees_pct,
}

OPS: dict[str, Callable[[float, float], bool]] = {
    ">=": operator.ge, ">": operator.gt, "==": operator.eq,
    "<=": operator.le, "<": operator.lt,
}


# ---------------------------------------------------------------------------
# Schéma de la déclaration
# ---------------------------------------------------------------------------

def _resolve(call: str) -> Any:
    module, sep, attr = call.partition(":")
    if not sep or not module or not attr:
        raise ValueError(f"`call` attend « module:attribut », reçu « {call} »")
    try:
        return getattr(importlib.import_module(module), attr)
    except (ImportError, AttributeError) as e:
        raise ValueError(f"`call` introuvable : {call} ({e})") from e


class Meta(_Ferme):
    name: str
    version: str
    fond: Fond


class Stage(_Ferme):
    """Un étage. `parser` s'applique à chaque fichier de chaque archive ;
    `store` s'applique une fois à la base après le rejeu, et rend ses décomptes.
    Un étage `a_faire` est déclaré pour être rapporté, et ne porte rien
    d'exécutable : un `call` y serait une valeur que le code ignore.

    `params` : arguments nommés passés à l'appel (au constructeur d'un
    parseur, après la fabrique de provenance). Ils sont liés à la signature
    au chargement : un nom que l'appel n'accepte pas est refusé, un
    paramètre obligatoire omis aussi."""

    id: int
    name: str
    llm: bool
    status: Literal["actif", "a_faire"] = "actif"
    kind: Optional[Literal["parser", "store"]] = None
    call: Optional[str] = None
    params: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _coherent(self) -> "Stage":
        if self.status == "actif":
            if self.kind is None or self.call is None:
                raise ValueError(f"étage {self.id} actif : `kind` et `call` requis")
            # L'appel reçoit un argument positionnel (fabrique de provenance pour
            # un parseur, base pour un étage `store`), puis `params` : un nom
            # en trop ou un paramètre obligatoire absent est refusé ici.
            try:
                inspect.signature(_resolve(self.call)).bind(None, **self.params)
            except TypeError as e:
                raise ValueError(f"étage {self.id} : `params` refusé par {self.call} ({e})") from e
        elif self.kind is not None or self.call is not None or self.params:
            raise ValueError(f"étage {self.id} à faire : ni `kind`, ni `call`, ni `params`")
        return self

    def resolve(self) -> Any:
        """L'appel déclaré, paramètres liés : `build` l'appelle comme s'il n'en avait pas."""
        assert self.call is not None
        obj = _resolve(self.call)
        return functools.partial(obj, **self.params) if self.params else obj


class Gate(_Ferme):
    metric: str
    op: Literal[">=", ">", "==", "<=", "<"]
    value: float

    @field_validator("metric")
    @classmethod
    def _connue(cls, v: str) -> str:
        if v not in METRICS:
            raise ValueError(f"métrique inconnue : {v} (connues : {', '.join(METRICS)})")
        return v


class GateResult(BaseModel):
    metrique: str
    seuil: str
    mesure: Optional[float]
    tenu: Optional[bool]
    details: dict[str, Any] = Field(default_factory=dict)
    #: La déclaration qui pose le seuil : un `build` de LEGI en mesure
    #: plusieurs, chacune sur son périmètre (DATA-15).
    declaration: Optional[str] = None

    def ligne(self) -> str:
        verdict = {True: "tenu", False: "NON TENU", None: "non mesurable"}[self.tenu]
        mesure = "—" if self.mesure is None else f"{self.mesure:g}"
        return f"{self.metrique} {self.seuil} : {mesure} — {verdict}"


class Cookbook(_Ferme):
    cookbook: Meta
    stages: list[Stage]
    quality_gates: list[Gate] = Field(default_factory=list)

    _path: Optional[Path] = PrivateAttr(default=None)
    _sha256: Optional[str] = PrivateAttr(default=None)

    @model_validator(mode="after")
    def _etages(self) -> "Cookbook":
        ids = [s.id for s in self.stages]
        if ids != sorted(set(ids)):
            raise ValueError(f"identifiants d'étage non croissants ou répétés : {ids}")
        parsers = [s for s in self.stages if s.status == "actif" and s.kind == "parser"]
        if len(parsers) != 1:
            raise ValueError(f"un seul étage `parser` actif attendu, {len(parsers)} déclaré(s)")
        return self

    @property
    def fond(self) -> Fond:
        return self.cookbook.fond

    def parser(self) -> Any:
        return next(s for s in self.stages if s.status == "actif" and s.kind == "parser").resolve()

    def store_stages(self) -> list[Stage]:
        return [s for s in self.stages if s.status == "actif" and s.kind == "store"]

    @cached_property
    def perimetre(self) -> Optional[tuple[str, ...]]:
        """Les unités que le parseur déclaré lit (les textes LEGI), ou `None`
        pour un parseur sans périmètre (KALI, lu en entier). Lu sur le parseur
        lui-même : c'est ce que `build` consigne et ce que les seuils mesurent."""
        p = getattr(self.parser()(lambda *_: None), "perimetre", None)
        return tuple(p) if p is not None else None

    def evaluate(self, db: sqlite3.Connection) -> list[GateResult]:
        """Mesure chaque seuil déclaré sur la base, sur le fonds et le périmètre
        de la déclaration. Ne décide rien : rapporte."""
        m = Mesures(db, self.fond, self.perimetre)
        out = []
        for g in self.quality_gates:
            val, details = METRICS[g.metric](m)
            out.append(GateResult(
                metrique=g.metric, seuil=f"{g.op} {g.value:g}", mesure=val,
                tenu=None if val is None else OPS[g.op](val, g.value), details=details,
                declaration=self.cookbook.name,
            ))
        return out

    def ref(self) -> dict[str, Any]:
        """Provenance du build : quelle déclaration, dans quel état."""
        return {
            "name": self.cookbook.name,
            "version": self.cookbook.version,
            "fond": self.fond.value,
            "path": str(self._path) if self._path else None,
            "sha256": self._sha256,
            "etages": [
                {"id": s.id, "name": s.name, "llm": s.llm, "status": s.status}
                | ({"params": s.params} if s.params else {})
                for s in self.stages
            ],
        }


def load(path: Path | str) -> Cookbook:
    """Charge et valide une déclaration. Refuse toute clé que le code ne lit pas."""
    path = Path(path)
    raw = path.read_bytes()
    cb = Cookbook.model_validate(tomllib.loads(raw.decode("utf-8")))
    cb._path = path
    cb._sha256 = hashlib.sha256(raw).hexdigest()
    return cb


def _chemins(fond: Fond, root: Path | str) -> list[Path]:
    found = []
    for p in sorted(Path(root).glob("*/*.toml")):
        with p.open("rb") as f:
            if tomllib.load(f).get("cookbook", {}).get("fond") == fond.value:
                found.append(p)
    return found


def for_fond(fond: Fond, root: Path | str = COOKBOOKS_ROOT) -> Cookbook:
    """La déclaration du fonds sous `root` : exactement une, sinon erreur.

    Un fonds à déclarations sœurs (LEGI : codes sociaux, codes fiscaux) se
    lit par `declarations`, ou une sœur par son chemin (`load`)."""
    found = _chemins(fond, root)
    if len(found) != 1:
        raise LookupError(
            f"{len(found)} déclaration(s) pour le fonds {fond.value} sous {root} : "
            + (", ".join(map(str, found)) or "aucune") + " ; une seule attendue"
            + (" (`declarations` les rend toutes)" if found else "")
        )
    return load(found[0])


def declarations(fond: Fond, root: Path | str = COOKBOOKS_ROOT) -> list[Cookbook]:
    """Les déclarations du fonds sous `root`, dans l'ordre des chemins ; au moins une.

    Plusieurs déclarations d'un même fonds sont des **sœurs** (DATA-15,
    décision 0024) : chacune déclare son périmètre, disjoint des autres, et
    `build` les rejoue ensemble (`run.build`, qui le vérifie)."""
    found = _chemins(fond, root)
    if not found:
        raise LookupError(f"aucune déclaration pour le fonds {fond.value} sous {root}")
    return [load(p) for p in found]
