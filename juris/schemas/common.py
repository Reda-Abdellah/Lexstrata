"""Primitives partagées par tous les artefacts de la base de connaissance.

Toute brique en aval (NormNode, NormEdge, index, réponses) importe d'ici.
Ce fichier est le contrat : le casser casse tout en cascade.

Trois invariants portés par ce module :

1. **Identité stable** — un identifiant est préfixé par son fonds et sa nature
   (`kali_arti:KALIARTI000055028169`). Une collision d'identifiants entre
   fonds (LEGI et KALI numérotent indépendamment) est donc impossible.
2. **Validité temporelle explicite** — aucun texte normatif n'est « vrai » dans
   l'absolu : il l'est sur un intervalle. `Validity` rend l'intervalle
   obligatoire, et `2999-01-01` (sentinelle DILA) devient `None`.
3. **Provenance au niveau du fragment** — toute assertion remonte à un fichier
   source identifié par SHA-256, dans une archive datée. Sans ça, la base
   n'est pas auditable, et une base juridique non auditable est inutilisable.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date
from enum import Enum
from typing import Annotated, Any, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

# ---------------------------------------------------------------------------
# Sentinelles DILA
# ---------------------------------------------------------------------------

#: Dans les fonds DILA, une fin de validité inconnue/ouverte est encodée
#: `2999-01-01`. On la normalise en `None` dès l'entrée : laisser fuiter la
#: sentinelle dans la base produit des comparaisons de dates fausses mais
#: silencieuses (« en vigueur jusqu'en 2999 » passe tous les tests).
DILA_OPEN_END = date(2999, 1, 1)

#: Idem pour une date de début inconnue.
DILA_UNKNOWN_START = date(2999, 1, 1)


def normalize_dila_date(value: Optional[date]) -> Optional[date]:
    """Remplace les sentinelles DILA par `None`."""
    if value is None or value >= DILA_OPEN_END:
        return None
    return value


# ---------------------------------------------------------------------------
# Identifiants — chaînes préfixées. La validation attrape tôt les confusions
# de nature (passer un id de texte là où un id d'article est attendu).
# ---------------------------------------------------------------------------

NodeId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+:[A-Za-z0-9_.\-]+$")]
SourceDigest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
SchemaVersion = Annotated[str, StringConstraints(pattern=r"^v\d+\.\d+\.\d+$")]

#: v1.1.0 (DATA-10, décision 0010) : `Scope` v2, par ajouts seulement —
#: `Scope.niveau`, `Scope.rattachements` ; un nœud v1.0.0 reste lisible.
#: DATA-12 (décision 0031) n'en change pas : `Fond.ACCO` et `NormNode.accord`
#: sont des ajouts sur un fonds nouveau, aucun nœud KALI ou LEGI n'en change ;
#: monter la version récrirait la provenance de chacun au prochain rejeu forcé.
SCHEMA_VERSION: SchemaVersion = "v1.1.0"


class Fond(str, Enum):
    """Fonds documentaire d'origine (vocabulaire DILA + extensions)."""

    KALI = "kali"          # conventions collectives
    LEGI = "legi"          # codes et textes consolidés
    ACCO = "acco"          # accords d'entreprise : métadonnées seules, jamais le texte (DATA-12)
    JORF = "jorf"          # Journal officiel
    CASS = "cass"          # jurisprudence Cour de cassation
    CAPP = "capp"          # jurisprudence cours d'appel
    JADE = "jade"          # jurisprudence administrative
    CNIL = "cnil"          # délibérations CNIL
    CONSTIT = "constit"    # Conseil constitutionnel
    EURLEX = "eurlex"      # droit de l'Union


class NodeKind(str, Enum):
    """Nature structurelle d'un nœud de la base."""

    CONTENEUR = "conteneur"   # KALI : une convention collective (un IDCC)
    TEXTE = "texte"           # un accord, un avenant, une loi, un décret
    SECTION = "section"       # une subdivision (titre, chapitre, annexe)
    ARTICLE = "article"       # l'unité normative atomique
    DECISION = "decision"     # une décision de justice
    MOTIF = "motif"           # un attendu / considérant isolé


class EdgeKind(str, Enum):
    """Relations typées du graphe normatif.

    La distinction structure / effet juridique / référence est délibérée :
    une traversée pour « reconstituer un texte » (CONTIENT) n'a rien à voir
    avec une traversée pour « cette règle est-elle encore debout ? »
    (MODIFIE, ABROGE), ni avec « d'où vient cette obligation ? » (CITE).
    """

    # structure
    CONTIENT = "contient"
    # effet juridique dans le temps
    MODIFIE = "modifie"
    CREE = "cree"                           # un texte crée un article dans un autre (lien KALI `CREE`)
    ABROGE = "abroge"
    REMPLACE_VERSION = "remplace_version"   # chaînage des versions d'un article
    ETEND = "etend"                         # arrêté d'extension → convention
    CONCORDE = "concorde"                   # LEGI : ancien article → article qui le reprend
                                            # (recodification) ; pas une version du même
    # référence
    CITE = "cite"
    RENVOI = "renvoi"                       # « dans les conditions prévues à … »
    VISE = "vise"                           # visas d'un texte / d'une décision
    # jurisprudence
    CASSE = "casse"
    CONFIRME = "confirme"


# ---------------------------------------------------------------------------
# Validité temporelle
# ---------------------------------------------------------------------------


class Validity(BaseModel):
    """Intervalle de validité semi-ouvert `[start, end[`.

    `end is None` signifie « toujours en vigueur à la date d'extraction ».
    Le choix du semi-ouvert est important : deux versions successives d'un
    article partagent une borne (`v1.end == v2.start`) et un intervalle fermé
    des deux côtés produirait une date où les deux versions sont valides.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    start: Optional[date] = None
    end: Optional[date] = None

    @model_validator(mode="after")
    def _ordered(self) -> "Validity":
        if self.start and self.end and self.end < self.start:
            raise ValueError(f"validité inversée : {self.start} > {self.end}")
        return self

    @classmethod
    def coerce(
        cls, start: Optional[date], end: Optional[date]
    ) -> tuple["Validity", Optional[str]]:
        """Construit un intervalle en tolérant les incohérences de la source.

        Les fonds DILA contiennent de véritables intervalles inversés
        (`DATE_DEBUT` postérieure à `DATE_FIN`) — constaté dès la première
        archive quotidienne rejouée. Deux réactions possibles : refuser le
        nœud, ou l'accepter en consignant l'anomalie.

        On consigne. Refuser reviendrait à produire une base silencieusement
        incomplète, ce qui est pire qu'une base explicitement imparfaite : en
        droit, l'absence d'un texte se lit comme son inexistence. La borne de
        fin incohérente est neutralisée (`None`) plutôt qu'inventée, et
        l'anomalie suit le nœud jusqu'à la restitution.
        """
        if start and end and end < start:
            return cls(start=start, end=None), f"validite_inversee:{start}>{end}"
        return cls(start=start, end=end), None

    def covers(self, at: date) -> bool:
        """La date `at` tombe-t-elle dans l'intervalle ?"""
        if self.start and at < self.start:
            return False
        if self.end and at >= self.end:
            return False
        return True

    def overlaps(self, other: "Validity") -> bool:
        if self.end and other.start and self.end <= other.start:
            return False
        if other.end and self.start and other.end <= self.start:
            return False
        return True

    @staticmethod
    def libelle(start: Optional[str], end: Optional[str]) -> str:
        """`[début, fin[` à partir des dates ISO telles que la base les stocke.

        Forme de `str(validity)`, qui entre dans l'identité des arêtes : une
        purge la recalcule sur les colonnes de la base (DATA-03).
        """
        return f"[{start or '-∞'}, {end or '∞'}["

    def __str__(self) -> str:
        return self.libelle(self.start.isoformat() if self.start else None,
                            self.end.isoformat() if self.end else None)


class LegalState(str, Enum):
    """État juridique, vocabulaire DILA normalisé.

    `VIGUEUR_ETEN` vs `VIGUEUR_NON_ETEN` n'est pas une nuance de catalogage :
    un accord de branche non étendu n'oblige que les employeurs adhérents
    d'une organisation signataire ; étendu par arrêté, il oblige toute la
    branche. Le même texte, deux champs d'application différents. Un système
    qui aplatit les deux en « en vigueur » donne des réponses fausses à la
    seule question qui compte pour l'utilisateur : « est-ce que ça
    s'applique à moi ? »
    """

    VIGUEUR = "VIGUEUR"
    VIGUEUR_ETEN = "VIGUEUR_ETEN"
    VIGUEUR_NON_ETEN = "VIGUEUR_NON_ETEN"
    ABROGE = "ABROGE"
    ABROGE_DIFF = "ABROGE_DIFF"
    PERIME = "PERIME"
    MODIFIE = "MODIFIE"
    REMPLACE = "REMPLACE"
    DENONCE = "DENONCE"
    SUBSTITUTION = "SUBSTITUTION"
    TRANSFERE = "TRANSFERE"
    # LEGI (DATA-08). Aucun n'est « en vigueur » au sens de `is_in_force` :
    # la vigueur différée commence à DATE_DEBUT, dans le futur ; la rédaction
    # mort-née a été remplacée avant d'entrer en vigueur ; l'annulée ne vaut
    # plus. Leur vigueur à une date se lit sur l'intervalle, comme ailleurs.
    VIGUEUR_DIFF = "VIGUEUR_DIFF"
    MODIFIE_MORT_NE = "MODIFIE_MORT_NE"
    ANNULE = "ANNULE"
    SANS_OBJET = "SANS_OBJET"   # nœud structurel : une section n'a pas d'état juridique propre
    INCONNU = "INCONNU"

    @classmethod
    def parse(cls, raw: Optional[str]) -> "LegalState":
        if not raw:
            return cls.INCONNU
        try:
            return cls(raw.strip().upper())
        except ValueError:
            return cls.INCONNU

    @property
    def is_in_force(self) -> bool:
        return self in {self.VIGUEUR, self.VIGUEUR_ETEN, self.VIGUEUR_NON_ETEN}

    @property
    def is_extended(self) -> Optional[bool]:
        """Étendu (opposable à toute la branche) ? `None` si non pertinent."""
        if self is self.VIGUEUR_ETEN:
            return True
        if self is self.VIGUEUR_NON_ETEN:
            return False
        return None


# ---------------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------------


class Provenance(BaseModel):
    """D'où vient ce nœud, précisément assez pour le rejouer.

    `archive` + `path_in_archive` + `sha256` permettent de retrouver l'octet
    exact qui a produit l'assertion, même deux ans plus tard, même si le
    fonds a changé entre-temps : les archives DILA sont immuables et datées.
    """

    model_config = ConfigDict(extra="forbid")

    fond: Fond
    archive: str = Field(description="nom du tar.gz DILA, p. ex. KALI_20261116-212357.tar.gz")
    archive_date: Optional[date] = None
    path_in_archive: str
    sha256: SourceDigest = Field(description="SHA-256 du fichier XML source")
    source_url: Optional[str] = None
    licence: str = "Licence Ouverte 2.0 (Etalab)"
    extracted_at: Optional[date] = None
    schema_version: SchemaVersion = SCHEMA_VERSION


class TextSpan(BaseModel):
    """Pointeur caractère dans le texte normalisé d'un nœud.

    Toute extraction faite par un LLM en aval (obligation, délai, montant)
    doit porter un `TextSpan` : c'est ce qui rend la sortie vérifiable sans
    refaire tourner le modèle.
    """

    model_config = ConfigDict(extra="forbid")

    node_id: NodeId
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)

    @model_validator(mode="after")
    def _ordered(self) -> "TextSpan":
        if self.char_end < self.char_start:
            raise ValueError("span inversé")
        return self


# ---------------------------------------------------------------------------
# Hachage canonique
# ---------------------------------------------------------------------------


def canonical_json(data: Any) -> str:
    """JSON canonique : clés triées, pas d'espace, chaînes `strip`ées."""

    def _norm(v: Any) -> Any:
        if isinstance(v, str):
            return v.strip()
        if isinstance(v, dict):
            return {k: _norm(v[k]) for k in sorted(v)}
        if isinstance(v, (list, tuple)):
            return [_norm(x) for x in v]
        if isinstance(v, date):
            return v.isoformat()
        if isinstance(v, Enum):
            return v.value
        return v

    return json.dumps(_norm(data), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def content_hash(data: Any, length: int = 16) -> str:
    """Empreinte stable d'un contenu, pour la détection de changement."""
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()[:length]


def sha256_file(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()
