"""Le nœud normatif : l'unité de la base de connaissance.

Un `NormNode` est une **version datée d'un fragment de droit**, pas « un
article ». La distinction est le cœur du projet :

    Article 12 de la CCN 1090                 ← la chronique (un concept)
      ├── KALIARTI000005846281  [1981-04-01, 2009-07-01[   ← une version
      ├── KALIARTI000020885433  [2009-07-01, 2017-05-12[   ← une version
      └── KALIARTI000034682391  [2017-05-12, ∞[            ← une version

Un index vectoriel classique écrase cette structure : les trois versions se
ressemblent beaucoup, elles finissent voisines dans l'espace d'embedding, et
le système en retourne une au hasard. Pour l'utilisateur, « au hasard »
signifie : peut-être celle qui n'était pas en vigueur au moment des faits.

D'où la règle structurante de ce schéma : **la sélection temporelle et la
sélection de champ d'application sont des filtres déterministes, jamais une
affaire de similarité**. Le modèle n'arbitre que ce qu'il sait faire — la
langue — sur un ensemble déjà réduit aux normes réellement applicables.
"""
from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import (
    EdgeKind,
    Fond,
    LegalState,
    NodeId,
    NodeKind,
    Provenance,
    Validity,
    content_hash,
)

# ---------------------------------------------------------------------------
# Champ d'application
# ---------------------------------------------------------------------------
#
# `Scope` v2 (DATA-10, décision 0010). Ce que la v1 portait est inchangé :
# `idcc` et `code` sont le **rattachement principal**, celui que le XML de la
# norme lui donne lui-même (`CONTEXTE`). La v2 ajoute le niveau de la norme
# dans la pyramide, et la liste typée de ses rattachements, chacun avec son
# origine dans la source : une norme peut viser plusieurs populations (un
# accord commun à deux conventions, un accord hors convention situé par
# brochure), et toutes ne se valent pas.


class Niveau(str, Enum):
    """Niveau de la norme dans la pyramide du droit du travail (décision 0006).

    Du plus général au plus spécialisé. Le niveau dit d'où vient une norme,
    pas laquelle l'emporte : l'articulation (ordre public, blocs des articles
    L. 2253-1 à L. 2253-3, principe de faveur) relève de DATA-11. Il se lit
    dans la source, par une règle déterministe (`niveau_kali`, `niveau_legi`),
    ou reste `None`.
    """

    LOI = "loi"                                           # LEGI : article L. (partie législative)
    REGLEMENT = "reglement"                               # LEGI : article R. ou D.
    ACCORD_INTERPROFESSIONNEL = "accord_interprofessionnel"  # KALI, conteneur TI : ANI…
    ACCORD_PROFESSIONNEL = "accord_professionnel"         # KALI, conteneur TI : accord professionnel,
                                                          # interbranches, protocole…
    BRANCHE = "branche"                                   # KALI : convention collective et ses textes
    ENTREPRISE = "entreprise"                             # ACCO : accord d'entreprise, métadonnées
                                                          # seules (DATA-12, décision 0031)


class TypeRattachement(str, Enum):
    """Comment une norme se rattache à une population, et ce que vaut le lien.

    Les deux premiers types se lisent dans la source comme une appartenance ;
    `brochure` est un regroupement éditorial du Journal officiel, jamais un
    critère d'application (décision 0005) ; `entreprise` situe un accord
    d'entreprise (ACCO, DATA-12) : l'entreprise signataire, et la convention
    que l'accord déclare au jour de sa signature (décision 0031)."""

    CONTENEUR = "conteneur"          # KALI : le conteneur que l'article désigne (CONTEXTE/CONTENEUR)
    TEXTE_ATTACHE = "texte_attache"  # KALI : son texte figure dans le conteneur d'une autre convention
    BROCHURE = "brochure"            # KALI : accord TI qui partage une brochure JO avec une convention
    CODE = "code"                    # LEGI : le code consolidé d'appartenance (CONTEXTE/TEXTE)
    ENTREPRISE = "entreprise"        # ACCO : l'entreprise signataire (SIRET) et l'IDCC qu'il déclare


#: Rattachements qui situent une norme sans la rendre applicable (décision 0005).
RATTACHEMENTS_EDITORIAUX = frozenset({TypeRattachement.BROCHURE})

#: Rattachements que l'étage 1 lit dans le XML de la norme elle-même ; les
#: autres viennent d'autres fichiers (conteneurs) et sont dérivés par l'étage 6.
RATTACHEMENTS_PRINCIPAUX = frozenset({TypeRattachement.CONTENEUR, TypeRattachement.CODE,
                                      TypeRattachement.ENTREPRISE})

_REQUIS: dict[TypeRattachement, tuple[str, ...]] = {
    TypeRattachement.CONTENEUR: ("conteneur",),
    TypeRattachement.TEXTE_ATTACHE: ("idcc", "conteneur", "texte"),
    TypeRattachement.BROCHURE: ("idcc", "brochure"),
    TypeRattachement.CODE: ("code",),
    TypeRattachement.ENTREPRISE: ("siret",),
}


class Rattachement(BaseModel):
    """Un lien typé d'une norme à une population, avec son origine dans la source.

    `idcc` est la convention visée par le lien, pas forcément celle de la
    norme : un article de l'IDCC 7025 dont le texte figure aussi dans le
    conteneur de l'IDCC 7024 a un rattachement `texte_attache` d'`idcc`
    7024. Aucun lien de la source n'est daté : la liste des textes d'un
    conteneur est celle de sa dernière version publiée."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    type: TypeRattachement
    idcc: Optional[str] = Field(default=None, description="convention visée (KALI)")
    code: Optional[str] = Field(default=None, description="code visé (LEGI, `LEGITEXT…`)")
    conteneur: Optional[NodeId] = Field(
        default=None, description="conteneur KALI qui fonde le lien (`kali_cont:…`)")
    texte: Optional[NodeId] = Field(
        default=None, description="texte par lequel passe le lien (`texte_attache`)")
    rubrique: Optional[str] = Field(
        default=None, description="rubrique du conteneur qui liste le texte "
        "(`STRUCTURE_TXT/TM/TITRE_TM` : « Textes Attachés », « Textes Salaires »…)")
    brochure: Optional[str] = Field(default=None, description="numéro de brochure JO partagé")
    siret: Optional[str] = Field(default=None, description="entreprise signataire (ACCO, "
                                 "`META_ACCO/SIRET`, DATA-12) ; avec `idcc` : la convention "
                                 "que l'accord déclare au jour de sa signature")
    origine: str = Field(description="où la source porte le lien, p. ex. "
                                     "`CONTEXTE/CONTENEUR@cid`, `STRUCTURE_TXT/TM/LIEN_TXT`")

    @model_validator(mode="after")
    def _complet(self) -> "Rattachement":
        manque = [c for c in _REQUIS[self.type] if getattr(self, c) is None]
        if manque:
            raise ValueError(f"rattachement {self.type.value} : {', '.join(manque)} requis")
        return self

    @property
    def critere_application(self) -> bool:
        """Le lien peut-il fonder l'application de la norme ? Non pour la brochure."""
        return self.type not in RATTACHEMENTS_EDITORIAUX

    @property
    def principal(self) -> bool:
        return self.type in RATTACHEMENTS_PRINCIPAUX


class Scope(BaseModel):
    """À qui / où / quand une norme s'applique.

    Séparé de `Validity` à dessein : une norme peut être *en vigueur* sans
    être *applicable* au cas d'espèce (accord de branche non étendu, accord
    régional, convention d'une autre branche). Confondre les deux est
    l'erreur la plus coûteuse d'un assistant juridique, parce qu'elle produit
    une réponse qui a l'air parfaitement sourcée.

    v2 (DATA-10) : la **population** se décrit par `rattachements` (les
    conventions, le code, l'entreprise que la norme vise, chacun typé et
    sourcé), le **territoire** par `geo`, le **niveau** par `niveau`. `idcc`
    et `code` restent le rattachement principal, celui de la v1.
    """

    model_config = ConfigDict(extra="forbid")

    idcc: Optional[str] = Field(
        default=None,
        description="identifiant de convention collective (KALI), p. ex. '1090' : le "
        "rattachement principal, que l'article désigne (`CONTEXTE/CONTENEUR@num`)",
    )
    extended: Optional[bool] = Field(
        default=None,
        description="étendu par arrêté : opposable à toute la branche, pas "
        "seulement aux adhérents d'une organisation signataire",
    )
    extension_validity: Optional[Validity] = Field(
        default=None,
        description="intervalle d'extension (DATE_DEB_EXT / DATE_FIN_EXT), "
        "distinct de la validité du texte lui-même",
    )
    geo: Optional[str] = Field(
        default=None, description="territoire : APPLI_GEO du texte (NATIONAL, REGIONAL "
        "BRETAGNE, …) ; un article KALI n'en porte pas, il le tient de son texte"
    )
    code: Optional[str] = Field(
        default=None, description="code consolidé d'appartenance (LEGI), identifiant "
        "`LEGITEXT…` : le rattachement principal d'un article de code"
    )
    niveau: Optional[Niveau] = Field(
        default=None, description="niveau de la norme dans la pyramide ; None : non lu "
        "ou non déterminable par la règle (décision 0010)"
    )
    rattachements: list[Rattachement] = Field(
        default_factory=list,
        description="rattachements typés, principal compris, chacun avec son origine. "
        "L'étage 1 lit le principal dans le XML de la norme ; l'étage 6 dérive les "
        "autres (`texte_attache`, `brochure`) des conteneurs.",
    )

    @model_validator(mode="after")
    def _principal_coherent(self) -> "Scope":
        """`idcc` et `code` (v1) ne contredisent pas le rattachement principal."""
        for r in self.rattachements:
            if r.type is TypeRattachement.CONTENEUR and r.idcc != self.idcc:
                raise ValueError(f"rattachement conteneur d'IDCC {r.idcc}, Scope.idcc {self.idcc}")
            if r.type is TypeRattachement.CODE and r.code != self.code:
                raise ValueError(f"rattachement code {r.code}, Scope.code {self.code}")
        return self

    @property
    def territoire(self) -> Optional[str]:
        return self.geo

    def principal(self) -> Optional[Rattachement]:
        """Le rattachement que la norme se donne elle-même (`CONTEXTE`), s'il est lu."""
        return next((r for r in self.rattachements if r.principal), None)

    def idcc_vises(self, *, editoriaux: bool = False) -> set[str]:
        """Conventions que la norme vise : la population, côté branche.

        Sans `editoriaux`, seulement par un lien qui peut fonder l'application
        (pas la brochure). `idcc` (v1) en fait toujours partie."""
        out = {r.idcc for r in self.rattachements
               if r.idcc and (editoriaux or r.critere_application)}
        return out | ({self.idcc} if self.idcc else set())

    def applies_at(self, at: date, *, require_extension: bool = False) -> bool:
        """Le champ d'application est-il satisfait à la date `at` ?

        `require_extension=True` modélise la question réelle d'un employeur
        non adhérent : « suis-je tenu par ce texte ? ». Dans ce mode, un
        texte non étendu, ou étendu plus tard, est écarté.
        """
        if not require_extension:
            return True
        if self.extended is not True:
            return False
        if self.extension_validity and not self.extension_validity.covers(at):
            return False
        return True


# ---------------------------------------------------------------------------
# Accord d'entreprise (ACCO, DATA-12, décision 0031)
# ---------------------------------------------------------------------------
#
# Ce que le XML de métadonnées d'un accord (`TEXTE_ACCO/META/META_SPEC/
# META_ACCO`) publie, tel quel, et rien d'autre : ni le texte de l'accord, ni
# les propriétés du fichier bureautique, qui nomment leurs auteurs (91,6 % des
# fichiers de 2026, §7.8 de `docs/03`). La source ne publie **aucun état**,
# aucune dénonciation, aucune révision, aucun lien de version : un accord est
# conclu, prend effet, annonce une fin ou n'en annonce pas ; s'il est « en
# vigueur » à une date, la base ne le sait pas et ne le dit jamais.


class ThemeAccord(BaseModel):
    """Un thème déclaré au dépôt (`THEMES/THEME`) : code, libellé, groupe, tels quels."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    libelle: str
    groupe: str


class AccordEntreprise(BaseModel):
    """Métadonnées d'un accord d'entreprise, telles que la DILA les publie.

    Les dates sont celles de la source. La sentinelle `2999-01-01` devient
    `None` : en fin, elle dit une durée indéterminée (`fin_sentinelle`), en
    effet une date manquante (anomalie du nœud). Une date aberrante (année
    `0020`) est gardée telle quelle et consignée, jamais corrigée. Les codes
    non documentés (`unite`, `signataires`) restent bruts : leur lecture est
    au §7.6 de `docs/03`, ce sont des indicateurs, pas des définitions.
    """

    model_config = ConfigDict(extra="forbid")

    nature: str = Field(description="`META_COMMUN/NATURE` : ACCORD, AVENANT, ACCORD_CADRE, "
                                    "DECISION_UNILATERALE_DE_LEMPLOYEUR")
    numero: Optional[str] = Field(default=None, description="numéro de dépôt (`NUMERO`)")
    siret: Optional[str] = Field(default=None, description="établissement de dépôt (`SIRET`)")
    siret_valide: bool = Field(description="clé de Luhn juste (La Poste : somme modulo 5)")
    raison_sociale: Optional[str] = None
    ape: Optional[str] = Field(default=None, description="`CODE_APE`")
    secteur: Optional[str] = None
    idcc: Optional[str] = Field(
        default=None, description="`CODE_IDCC` normalisé ('0016' → '16') : la convention "
        "que l'accord déclare **au jour de sa signature** ; None : vide dans la source")
    idcc_brut: Optional[str] = None
    unite: Optional[str] = Field(default=None, description="`CODE_UNITE_SIGNATAIRE`, code brut "
                                 "non documenté (05 : entreprise, 01 : établissement, 02 : UES, "
                                 "07 : groupe, 08 : inter-entreprises, lus sur le texte)")
    signataires: list[str] = Field(default_factory=list,
                                   description="`SIGNATAIRES/SIGNATAIRE` : codes, jamais des noms")
    syndicats: list[str] = Field(default_factory=list, description="`SYNDICATS/SYNDICAT/LIBELLE`")
    themes: list[ThemeAccord] = Field(default_factory=list)
    signature: Optional[date] = Field(default=None, description="`DATE_TEXTE`")
    depot: Optional[date] = Field(default=None, description="`DATE_DEPOT`")
    effet: Optional[date] = Field(default=None, description="`DATE_EFFET` ; None : sentinelle "
                                  "ou absente (anomalie)")
    fin: Optional[date] = Field(default=None, description="`DATE_FIN` telle que publiée ; None : "
                                "sentinelle (durée indéterminée) ou absente")
    fin_sentinelle: bool = Field(description="`DATE_FIN` vaut 2999-01-01 : durée indéterminée")
    diffusion: Optional[date] = Field(default=None, description="`DATE_DIFFUSION`")
    maj: Optional[date] = Field(default=None, description="`DATE_MAJ`")
    conforme: Optional[bool] = Field(
        default=None, description="`CONFORME_VERSION_INTEGRALE` ; False : publication partielle, "
        "réserve sur toute citation")
    document: Optional[str] = Field(
        default=None, description="nom du fichier bureautique publié (`DOCUMENT_BUREAUTIQUE`) : "
        "un pointeur, jamais lu")

    @property
    def siren(self) -> Optional[str]:
        return self.siret[:9] if self.siret and len(self.siret) >= 9 else None

    def empreinte(self, titre: Optional[str]) -> str:
        """Empreinte des métadonnées et du titre (`TITRE_TXT`, sur le nœud) : une
        republication qui en change un est journalisée (`meta_changed`), une
        republication à l'identique non."""
        return content_hash({"titre": titre, "accord": self.model_dump(mode="json")})


# ---------------------------------------------------------------------------
# Nœud
# ---------------------------------------------------------------------------


class NormNode(BaseModel):
    """Une version datée d'un fragment normatif."""

    model_config = ConfigDict(extra="forbid")

    node_id: NodeId
    fond: Fond
    kind: NodeKind

    # identité éditoriale
    num: Optional[str] = Field(default=None, description="numéro d'article / de texte")
    title: Optional[str] = None
    chronicle_id: Optional[NodeId] = Field(
        default=None,
        description="identifiant de la chronique : toutes les versions d'un même "
        "article partagent cette valeur. C'est la clé de regroupement "
        "temporel, et elle n'existe pas telle quelle dans les fonds DILA — "
        "elle est reconstruite à l'étage 3.",
    )

    # contenu
    text: Optional[str] = Field(default=None, description="texte normalisé (sans balises)")
    text_hash: Optional[str] = Field(
        default=None, description="empreinte du texte, pour détecter les modifications réelles"
    )
    # NOTA de LEGI (DATA-13). Hors de `text` à dessein : le NOTA n'est pas la
    # norme, c'est une note de l'éditeur qui recopie la disposition transitoire
    # ou d'entrée en vigueur d'un autre texte (« Conformément au IV de
    # l'article 16 de l'ordonnance… »). Il dit souvent *quand* la rédaction
    # s'applique, alors que `validity` dit quand elle est en vigueur.
    nota: Optional[str] = Field(
        default=None,
        description="NOTA de la rédaction (LEGI, `NOTA/CONTENU`), texte normalisé comme "
        "`text`. '' : lu, la rédaction n'en porte pas ; None : non lu (KALI, subdivision "
        "LEGI, nœud écrit avant DATA-13). Même fichier que le nœud, donc même `provenance`.",
    )

    # statut dans le temps et dans l'espace juridique
    state: LegalState = LegalState.INCONNU
    validity: Validity = Field(default_factory=Validity)
    scope: Scope = Field(default_factory=Scope)

    # position dans la structure
    parents: list[NodeId] = Field(default_factory=list)
    path: list[str] = Field(
        default_factory=list,
        description="chemin lisible : [convention, texte, section] — ce qui "
        "permet de citer une source d'une façon qu'un juriste reconnaît",
    )

    anomalies: list[str] = Field(
        default_factory=list,
        description="incohérences constatées dans la source et conservées "
        "telles quelles. Une base juridique qui tait les défauts de son "
        "corpus transfère le risque à son utilisateur.",
    )

    # Conteneur KALI (DATA-05, décision 0005). Hors de `Scope` à dessein : la
    # brochure est un regroupement éditorial du Journal officiel, pas un
    # critère d'application ; elle situe un accord, elle ne le rend pas
    # applicable.
    nature: Optional[str] = Field(
        default=None,
        description="nature du conteneur KALI dans la source (`META_COMMUN/NATURE`) : "
        "'IDCC', une convention collective ; 'TI', un texte hors convention (accord "
        "professionnel ou interprofessionnel, ancienne convention sans numéro). "
        "None hors des conteneurs.",
    )
    brochures: Optional[list[str]] = Field(
        default=None,
        description="numéros de brochure du Journal officiel du conteneur "
        "(`NUMS_BROCH`), dans l'ordre de la source ; [] : la source n'en donne pas ; "
        "None hors des conteneurs",
    )

    # Accord d'entreprise (ACCO, DATA-12). Hors de `Scope` : ce sont les
    # métadonnées publiées de l'accord, pas son champ d'application ; le
    # rattachement à l'entreprise est dans `scope.rattachements`.
    accord: Optional[AccordEntreprise] = Field(
        default=None,
        description="métadonnées d'un accord d'entreprise (ACCO), sans texte ; None hors d'ACCO. "
        "Même fichier que le nœud, donc même `provenance`.",
    )

    provenance: Provenance

    def with_text_hash(self) -> "NormNode":
        if self.text is not None and self.text_hash is None:
            return self.model_copy(update={"text_hash": content_hash(self.text)})
        return self

    def in_force_at(self, at: date) -> bool:
        return self.state.is_in_force and self.validity.covers(at)

    def citation(self) -> str:
        """Référence lisible, telle qu'on la verrait dans des conclusions."""
        bits = [b for b in self.path if b]
        head = " › ".join(bits[:2]) if bits else self.fond.value.upper()
        art = f"art. {self.num}" if self.num else (self.title or self.node_id)
        flag = ""
        if self.scope.extended is True:
            flag = " (étendu)"
        elif self.scope.extended is False:
            flag = " (non étendu)"
        return f"{head} — {art}{flag} {self.validity}"


class NormEdge(BaseModel):
    """Une relation typée entre deux nœuds.

    Les arêtes portent elles-mêmes une validité : « l'article A renvoie à
    l'article B » peut cesser d'être vrai après une réécriture. Un graphe
    juridique sans arêtes datées redevient faux dès la première réforme.
    """

    model_config = ConfigDict(extra="forbid")

    src: NodeId
    dst: NodeId
    kind: EdgeKind
    validity: Validity = Field(default_factory=Validity)
    label: Optional[str] = Field(
        default=None, description="libellé source du lien, conservé tel quel"
    )
    unresolved_ref: Optional[str] = Field(
        default=None,
        description="texte de la référence quand la cible n'a pas pu être "
        "résolue. On garde la trace plutôt que de la jeter : le taux de "
        "renvois non résolus est une mesure de qualité de la base.",
    )
    # Attributs du lien DILA (`<LIEN>`), conservés depuis DATA-07. Sans
    # `sens`, une arête `modifie` partant d'un article ne dit pas qui modifie
    # qui ; sans la date, on ne sait pas quel avenant a créé une rédaction.
    typelien: Optional[str] = Field(
        default=None,
        description="type du lien dans la source (`LIEN@typelien`), tel quel : "
        "MODIFIE, MODIFICATION, CREE, CREATION, CITATION… ; chaîne vide si la "
        "source n'en donne pas. `kind` en est la projection, qui fusionne "
        "MODIFIE et MODIFICATION. `None` hors des liens.",
    )
    sens: Optional[str] = Field(
        default=None,
        description="sens du lien dans la source (`LIEN@sens`) : `source`, le "
        "nœud `src` exerce la relation sur `dst` (il le modifie, le crée, le "
        "cite) ; `cible`, il la subit (`dst` le modifie, le crée, le cite). "
        "Seules ces deux valeurs figurent dans le fonds KALI.",
    )
    signature: Optional[date] = Field(
        default=None,
        description="date de signature du texte lié (`LIEN@datesignatexte`), "
        "sentinelle DILA normalisée en `None`",
    )
    dst_element: Optional[NodeId] = Field(
        default=None,
        description="élément lié plus fin que le texte `dst` (`LIEN@id` : "
        "article, section), quand il en diffère",
    )

    def edge_id(self) -> str:
        return identite_arete(
            self.src, self.dst, self.kind.value, str(self.validity),
            self.typelien, self.sens, self.dst_element, self.unresolved_ref,
        )


def identite_arete(src: str, dst: str, kind: str, validite: str, typelien: Optional[str],
                   sens: Optional[str], dst_element: Optional[str],
                   unresolved_ref: Optional[str]) -> str:
    """Identifiant d'une arête (`NormEdge.edge_id`), calculable sur les colonnes de la base.

    `validite` : `str(Validity)`, ou `Validity.libelle()` sur les dates
    stockées. Une purge des arêtes réidentifiées le recalcule ainsi sans
    reconstruire de modèle (étage 2, `purger_liens_reidentifies`).
    """
    parts = [src, dst, kind, validite]
    # Un lien entre dans l'identité avec son type et son sens : sans eux,
    # « modifie l'accord » et « modifié par l'accord » (un lien MODIFIE de
    # sens `source` et un MODIFICATION de sens `cible` vers le même texte)
    # devenaient une seule arête, au sens de la dernière écrite. La
    # signature n'y entre pas.
    if typelien is not None:
        parts += [typelien, sens or ""]
        # Un lien de la source, une arête (DATA-03). L'élément lié entre dans
        # l'identité, et à défaut de cible le libellé : sans lui, les
        # citations d'un article vers trois articles du Code du travail (même
        # texte, même type) n'en faisaient qu'une, la dernière lue, et
        # l'article cité était perdu (83 316 liens → 46 305 arêtes). Un lien
        # vers un texte entier, sans élément, garde l'identité de DATA-07.
        if dst_element is not None:
            parts.append(dst_element)
        elif unresolved_ref is not None:
            parts.append(unresolved_ref)
    return content_hash(parts)
