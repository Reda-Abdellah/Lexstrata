"""Sorties typées de la lecture : le contrat que voient le skill et le serveur MCP.

Ce module ne contient que des modèles ; `lecture.py` les remplit à partir de
`PointInTime`, sans autre logique de sélection. Un adaptateur (ligne de
commande `--json`, serveur MCP d'ACCES-02) les sérialise tels quels.

Règles portées par ces modèles :

* **Le décompte est obligatoire** : chaque réponse a un champ `decompte` sans
  valeur par défaut. Un client ne peut pas recevoir une liste sans savoir ce
  qu'elle ne montre pas : articles en vigueur non affichés, écartés pour une
  raison connue, non déterminables. Chaque motif non déterminable du mode de
  la question figure, à zéro compris.
* **L'inconnu est `None`**, jamais une valeur plausible : date de fin
  absente, extension non renseignée, provenance illisible.
* **Indépendants de KALI** : `idcc` et `code` sont optionnels partout ;
  `code` (Code du travail, LEGI) est servi depuis DATA-10. Les accords hors
  convention (`TI`, décision 0005) ont leur place, `hors_convention`, que
  DATA-05 a complétée des accords liés par brochure et du décompte des
  accords non situés, sans changer le contrat.
* **Chaque rédaction dit d'où vient son lien** (DATA-10, décision 0010) :
  sous `idcc`, un article qui ne désigne pas la convention mais dont le texte
  figure dans son conteneur porte `rattachement` (`texte_attache`) ; ses
  voisins n'en portent pas, ils répondent par leur propre IDCC.
"""
from __future__ import annotations

import json
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

from ..schemas.common import Provenance
from .fait_generateur import ApplicationAuFait, FaitGenerateur
from .nota import PasEncoreApplicable

#: Version du contrat de sortie. Un champ retiré ou renommé la fait changer.
#: 1.1 (ACCES-03) : ajouts seulement — motifs `trou_dans_la_chronique`,
#: `chevauchement`, `validite_inversee` rendus et décomptés (sans
#: opposabilité aussi : `retenus` peut y être inférieur à `en_vigueur`),
#: `ALaDate.motif`, `Filtres.fond`, `Filtres.fenetres_consignees`,
#: `Filtres.clore_par_remplacante`, `Entonnoir.apres_fonds`,
#: `Base.fenetres_consignees`, `Ecart.redactions`, `Ecart.fenetre`.
#: 1.2 (DATA-10) : ajouts seulement — `Redaction.niveau`, `.territoire`,
#: `.rattachement`, `.rattachements` (lecture d'une rédaction), `Redaction.code`
#: rempli (LEGI), `Filtres.textes_attaches`, `Decompte.par_rattachement`,
#: `Base.rattachements`, `ReponseHistorique.textes_attaches` ; le filtre
#: `code` est servi.
VERSION_SORTIES = "1.2"
#: 1.3 (DATA-16) : ajouts seulement — `Filtres.fait_generateur` (le fait que la
#: question rattache à l'application : nature et date) et `Redaction.au_fait`
#: (la rédaction de la chronique qui s'applique à ce fait, issue, motif,
#: règles du NOTA, parcours). Une réponse **sans** fait générateur est
#: inchangée à l'octet : ces champs y sont omis, pas nuls, et elle porte
#: `version` 1.2 (`VERSION_SORTIES`) ; une réponse avec fait générateur
#: porte 1.3.
#: 1.4 (DATA-19) : ajouts seulement — motif `seconde_nature` de `au_fait` (le NOTA couvre
#: le fait, mais une autre règle vise tout ou partie de l'article pour une autre nature de
#: fait, où la question ne le situe pas) ; réserves « condition sur un fait d'une autre
#: nature » ; un NOTA recopié par ses règles date la rédaction précédente.
VERSION_SORTIES_FAIT_GENERATEUR = "1.4"
#: 1.5 (DATA-22, décision 0032) : ajouts seulement — `ALaDate.pas_encore_applicable` (une
#: rédaction LEGI en vigueur à la date dont le NOTA fixe une date d'application unique
#: postérieure : la date, la forme, la phrase et son empan) et l'avertissement « en vigueur, pas
#: encore applicable » (date, phrase, provenance de la rédaction). La désignation, les listes, le
#: décompte et l'opposabilité ne changent pas. Une réponse **sans** rédaction concernée est
#: inchangée à l'octet : le champ y est omis, pas nul, et elle garde sa version (1.2, ou 1.4 avec
#: un fait générateur) ; une réponse avec une rédaction concernée porte 1.5.
VERSION_SORTIES_APPLICATION = "1.5"

Vigueur = Literal["en_vigueur", "hors_vigueur", "indeterminee"]
Opposabilite = Literal[
    "opposable",                 # extension datée, antérieure, confirmée à l'article
    "extension_heritee",         # datée, antérieure, héritée du texte parent (décision 0004)
    "etendu_apres",              # étendu, mais après la date
    "non_etendu",                # la source dit non étendu
    "extension_non_datee",       # étendu sans date d'extension
    "extension_non_renseignee",  # la source ne dit rien
]
Motif = Literal[
    "validite_indeterminee", "extension_non_datee",
    "extension_non_renseignee", "extension_heritee",
    # Fenêtres consignées dans `anomalies` et qui couvrent la date (ACCES-03) :
    # trou entre deux rédactions consécutives de la chronique (hors vigueur,
    # un par trou), chevauchement (en vigueur), bornes inversées par la source
    # (hors vigueur selon l'intervalle retenu).
    "trou_dans_la_chronique", "chevauchement", "validite_inversee",
]

#: Motifs qui portent sur des articles **hors vigueur** selon leur intervalle
#: (ou de vigueur indécidable) : comptés à part, hors de `en_vigueur`. Tout
#: autre motif porte sur un article en vigueur et entre dans la partition.
MOTIFS_HORS_VIGUEUR = frozenset({"validite_indeterminee", "trou_dans_la_chronique",
                                 "validite_inversee"})


class _Modele(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _AjoutsOmis(_Modele):
    """Champs ajoutés en 1.3 (DATA-16), **omis** de la sortie quand ils valent `None` : une
    réponse sans fait générateur reste celle de 1.2, à l'octet (testé). Le schéma les décrit,
    non requis."""

    _OMIS_SI_NUL: tuple[str, ...] = ()

    @model_serializer(mode="wrap")
    def _sans_ajouts_nuls(self, handler):
        d = handler(self)
        for k in self._OMIS_SI_NUL:
            if d.get(k, 0) is None:
                del d[k]
        return d


class Intervalle(_Modele):
    """Validité `[debut, fin[`. `None` : borne absente de la source, ou
    intervalle ouvert (fin) ; l'état actuel dit lequel."""

    debut: Optional[date]
    fin: Optional[date]


class Extension(_Modele):
    """Extension telle que la base la connaît, sans inférence ajoutée ici."""

    etendu: Optional[bool] = Field(
        description="ce que l'état de l'article dit : étendu, non étendu, ou None (rien)")
    debut: Optional[date] = Field(description="date de l'arrêté d'extension, si datée")
    fin: Optional[date] = None
    source: Optional[Literal["article", "texte"]] = Field(
        description="'article' : l'article est dit étendu, date du texte parent ; "
                    "'texte' : extension et date héritées du texte parent (décision 0004)")


class Anomalie(_Modele):
    """Incohérence de la source consignée sur la rédaction, lue mais non corrigée.

    Formes connues : `validite_inversee:<début>><fin>` (étage 1 : bornes
    inversées, fin neutralisée), `trou:<début>/<fin>:<voisine>` et
    `chevauchement:<début>/<fin>:<voisine>` (étage 3, DATA-06 : fenêtre
    `[début, fin[` entre cette rédaction et sa voisine de chronique). Une
    forme inconnue garde `brut` et laisse le reste à `None`."""

    brut: str
    forme: str
    debut: Optional[date] = None
    fin: Optional[date] = None
    voisine: Optional[str] = Field(default=None, description="rédaction voisine (trou, chevauchement)")


class ALaDate(_AjoutsOmis):
    """Qualification d'une rédaction à la date de la question, par les règles
    de `PointInTime` : vigueur lue sur l'intervalle, opposabilité sur la date
    d'extension. `opposabilite` n'est renseignée que pour une rédaction en
    vigueur à la date. `pas_encore_applicable` (1.5) est omis quand il est nul."""

    _OMIS_SI_NUL = ("pas_encore_applicable",)

    date: date
    vigueur: Vigueur
    opposabilite: Optional[Opposabilite]
    explication: str
    motif: Optional[Motif] = Field(
        default=None,
        description="la base ne conclut pas sur la vigueur de cette rédaction à cette date : "
                    "pourquoi (vigueur indécidable, trou, chevauchement, bornes inversées) ; "
                    "l'opposabilité indécidable se lit sur `opposabilite`")
    # 1.5 (DATA-22)
    pas_encore_applicable: Optional[PasEncoreApplicable] = Field(
        default=None,
        description="en vigueur, pas encore applicable d'après le NOTA (LEGI) : la date "
                    "d'application unique qu'il fixe, postérieure à la date, et la phrase qui la "
                    "porte (portée : tout ou partie de l'article) ; un avertissement, la rédaction "
                    "reste désignée ; absent : rien n'est dit de son application (pas de NOTA, ou "
                    "NOTA à plusieurs dates ou à date non écrite, non signalé)")


Niveau = Literal["loi", "reglement", "accord_interprofessionnel", "accord_professionnel",
                 "branche", "entreprise"]
TypeRattachement = Literal["conteneur", "texte_attache", "brochure", "code", "entreprise"]


class Rattachement(_Modele):
    """Un lien d'une norme à une population, avec son origine dans la source
    (DATA-10, décision 0010). `idcc` est la convention **visée** par le lien,
    pas forcément celle de l'article. Aucun lien n'est daté par la source."""

    type: TypeRattachement = Field(
        description="conteneur : la convention (ou l'accord hors convention) que l'article "
                    "désigne ; texte_attache : son texte figure dans le conteneur de la "
                    "convention `idcc` ; brochure : accord hors convention qui partage une "
                    "brochure JO avec `idcc` (éditorial) ; code : le code LEGI")
    idcc: Optional[str] = None
    code: Optional[str] = None
    conteneur: Optional[str] = Field(default=None, description="conteneur KALI qui fonde le lien")
    texte: Optional[str] = Field(default=None, description="texte listé par ce conteneur")
    rubrique: Optional[str] = Field(
        default=None, description="rubrique du conteneur qui liste le texte (« Textes "
                                  "Attachés », « Textes Salaires », « Textes Extensions »)")
    brochure: Optional[str] = None
    origine: str = Field(description="où la source porte le lien")
    critere_application: bool = Field(
        description="False pour la brochure : un regroupement éditorial, à examiner, jamais "
                    "un critère d'application (décision 0005)")


class Redaction(_AjoutsOmis):
    """Une rédaction datée d'un article : l'unité de citation.

    Citer une rédaction, c'est donner `node_id`, `validite` et `provenance`
    (archive DILA, chemin, SHA-256 du fichier source)."""

    _OMIS_SI_NUL = ("au_fait",)

    node_id: str
    chronique: Optional[str] = Field(description="identifiant commun aux rédactions successives")
    fond: Optional[str]
    idcc: Optional[str]
    code: Optional[str] = Field(default=None, description="code d'appartenance (LEGI, "
                                                          "`LEGITEXT…`) ; None sur KALI")
    num: Optional[str]
    titre: Optional[str]
    etat_actuel: str = Field(description="état à la date de la dernière archive, pas à la date demandée")
    validite: Intervalle
    extension: Extension
    a_la_date: Optional[ALaDate] = None
    motif: Optional[Motif] = Field(
        default=None, description="dans `non_determinables` : pourquoi la base ne conclut pas")
    chemin: list[str] = Field(description="convention › texte › section")
    parents: list[str] = Field(description="identifiants du texte puis de la section")
    provenance: Optional[Provenance] = Field(description="None : absente ou illisible en base")
    anomalies: list[Anomalie] = Field(description="dans l'ordre de la base : étage 1, puis étage 3")
    citation: str = Field(description="forme lisible : IDCC · article · état (extension) [début → fin] · id")
    texte: Optional[str] = None
    extrait: Optional[str] = None
    score: Optional[float] = Field(default=None, description="BM25, plus petit = plus pertinent")
    # 1.2 (DATA-10)
    niveau: Optional[Niveau] = Field(
        default=None, description="niveau de la norme : loi, reglement, "
                                  "accord_interprofessionnel, accord_professionnel, branche, "
                                  "entreprise ; None : non lu (base antérieure) ou non déterminé")
    territoire: Optional[str] = Field(
        default=None, description="APPLI_GEO de l'article, à défaut de son texte parent "
                                  "(NATIONAL, DEPARTEMENTAL …, REGIONAL …) ; None : non dit")
    rattachement: Optional[Rattachement] = Field(
        default=None, description="sous un filtre `idcc` : le lien par lequel l'article y "
                                  "répond quand ce n'est pas son propre IDCC (texte_attache) ; "
                                  "None : il désigne lui-même la convention, ou pas de filtre")
    rattachements: Optional[list[Rattachement]] = Field(
        default=None, description="lire_article : tous les rattachements, principal d'abord ; "
                                  "None dans les listes")
    # 1.3 (DATA-16)
    au_fait: Optional[ApplicationAuFait] = Field(
        default=None, description="avec un fait générateur : la rédaction de la même chronique "
                                  "qui s'applique à ce fait (`redaction`, peut-être une autre que "
                                  "celle-ci), l'issue (nota, vigueur, survie, aucune, "
                                  "non_determinable), le motif, les règles du NOTA qui la fondent "
                                  "et le parcours ; absent sans fait générateur (1.3)")


class Filtres(_AjoutsOmis):
    """La question telle que la base l'a reçue."""

    _OMIS_SI_NUL = ("fait_generateur",)

    date: date
    idcc: Optional[str] = None
    code: Optional[str] = None
    num: Optional[str] = None
    contient: Optional[str] = None
    requete: Optional[str] = Field(default=None, description="requête plein texte, telle que saisie")
    expression_fts: Optional[str] = Field(default=None, description="expression FTS5 exécutée")
    opposable_branche: bool = Field(
        default=False, description="employeur non adhérent : ne retenir que l'opposable à "
                                   "toute la branche (extension datée et antérieure)")
    inclut_extension_heritee: bool = False
    fond: Optional[str] = Field(
        default="kali", description="fonds interrogé ; None : tous (LEGI compris, DATA-08)")
    fenetres_consignees: bool = Field(
        default=True, description="trous, chevauchements et bornes inversées consignés dans "
                                  "`anomalies` rendus non déterminables à toute date de leur "
                                  "fenêtre (ACCES-03) ; False : réponses d'avant")
    clore_par_remplacante: bool = Field(
        default=False, description="règle R2 : rédaction REMPLACE ou MODIFIE sans date de fin "
                                   "close par l'entrée en vigueur de la suivante de sa "
                                   "chronique ; non appliquée par défaut")
    textes_attaches: bool = Field(
        default=True, description="sous `idcc`, compter aussi les articles dont le texte "
                                  "figure dans le conteneur de la convention sans qu'ils la "
                                  "désignent (rattachement texte_attache, DATA-10) ; False : "
                                  "son propre IDCC seulement, réponses d'avant ; False aussi "
                                  "quand la base ne porte pas ces rattachements")
    # 1.3 (DATA-16)
    fait_generateur: Optional[FaitGenerateur] = Field(
        default=None, description="le fait auquel la question rattache l'application (nature, "
                                  "date ou année), distinct de `date` ; chaque rédaction listée "
                                  "porte alors `au_fait` ; absent sans lui (1.3)")


class Decompte(_Modele):
    """Ce que la liste ne montre pas, toujours présent.

    Sous `opposable_branche`, tout article en vigueur est dans exactement une
    des trois issues : retenu, écarté pour une raison connue, non
    déterminable (décision 0004). Sans elle, dans l'une des deux : retenu, ou
    non déterminable pour chevauchement (ACCES-03). Le modèle refuse un
    décompte qui ne tombe pas juste. Les motifs de `MOTIFS_HORS_VIGUEUR`
    comptent à part : ces articles ne sont pas comptés en vigueur, leur
    vigueur même est indécidable ou contredite par la source (trou, bornes
    inversées)."""

    date: date
    opposable_branche: bool
    inclut_extension_heritee: bool
    en_vigueur: int = Field(description="articles en vigueur à la date sous les filtres, tous")
    retenus: int = Field(description="articles qui répondent à la question")
    affiches: int = Field(description="articles listés dans la réponse (coupe `limite`)")
    ecartes_raison_connue: dict[str, int] = Field(
        description="en vigueur, non opposables pour une raison connue : etendu_apres, non_etendu")
    non_determinables: dict[str, int] = Field(
        description="par motif ; chaque motif du mode figure, à zéro compris")
    total_non_determinables: int
    par_opposabilite: dict[str, int] = Field(
        description="ventilation des articles en vigueur, hors ceux d'un chevauchement consigné")
    libelles: dict[str, str] = Field(description="libellé de chaque motif non déterminable")
    par_rattachement: dict[str, int] = Field(
        default_factory=dict,
        description="sous `idcc` : articles en vigueur selon leur lien à la convention "
                    "(conteneur : son propre IDCC ; texte_attache : son texte figure dans le "
                    "conteneur demandé) ; sous `code` : {code: n} ; somme = en_vigueur ; "
                    "vide sans filtre (1.2)")

    @model_validator(mode="after")
    def _juste(self) -> "Decompte":
        if self.total_non_determinables != sum(self.non_determinables.values()):
            raise ValueError("décompte : total des non déterminables faux")
        if self.par_rattachement and sum(self.par_rattachement.values()) != self.en_vigueur:
            raise ValueError("décompte : la ventilation par rattachement ne fait pas en_vigueur")
        if self.affiches > self.retenus:
            raise ValueError("décompte : plus d'articles affichés que retenus")
        # Motifs portant sur des articles en vigueur : ils entrent dans la partition.
        part = {k: v for k, v in self.non_determinables.items() if k not in MOTIFS_HORS_VIGUEUR}
        if not self.opposable_branche:
            if self.ecartes_raison_connue or set(part) - {"chevauchement"}:
                raise ValueError("décompte : sans opposabilité, un article en vigueur est "
                                 "retenu, ou non déterminable pour chevauchement")
        total = self.retenus + sum(self.ecartes_raison_connue.values()) + sum(part.values())
        if total != self.en_vigueur:
            raise ValueError(f"décompte : {self.en_vigueur} en vigueur, mais "
                             f"{total} retenus, écartés ou non déterminables")
        return self


class AccordLie(_Modele):
    """Accord hors convention lié à l'IDCC demandé (décision 0005, DATA-05).

    `node_id` est celui du conteneur `TI` (`kali_cont:…`) : l'accord, pas un
    article. `lire_article` en rend le titre, l'état et la provenance, pas
    les articles ; ceux-ci se trouvent par `rechercher` sans `idcc`."""

    node_id: str
    titre: Optional[str] = None
    lien: Literal["brochure"] = Field(description="d'où vient le lien ; un regroupement "
                                                  "éditorial, pas un critère d'application")
    brochure: Optional[str] = Field(
        default=None, description="numéro de brochure JO partagé avec la convention")
    articles_en_vigueur: Optional[int] = Field(
        default=None, description="articles de l'accord en vigueur à la date, mêmes filtres "
                                  "de texte que `HorsConvention.articles_en_vigueur`")


class HorsConvention(_Modele):
    """Ce qu'un filtre par IDCC ne voit pas : les accords sans IDCC (`TI`).

    `None` dans une liste ou un compte : non calculé, pas « aucun »."""

    articles_en_vigueur: int = Field(
        description="articles KALI sans IDCC en vigueur à la date, mêmes filtres de texte, "
                    "numéro d'article non filtré ; invisibles de `idcc`")
    accords_lies_par_brochure: Optional[list[AccordLie]] = Field(
        default=None, description="accords hors convention en vigueur à la date (un article "
                                  "au moins, mêmes filtres de texte) qui partagent une brochure "
                                  "JO avec la convention demandée, par nombre d'articles "
                                  "décroissant ; None : non calculé, la base ne porte pas les "
                                  "brochures des conteneurs")
    accords_non_situes: Optional[int] = Field(
        default=None, description="accords hors convention en vigueur à la date, mêmes filtres, "
                                  "qu'aucune brochure ne rattache à une convention (sans "
                                  "brochure, ou brochure d'aucune convention), dont les accords "
                                  "nationaux interprofessionnels ; None : non calculé")
    note: str


class Entonnoir(_Modele):
    """Résultats de la requête plein texte avant et après chaque filtre exact."""

    texte_seul: int = Field(description="rédactions qui répondent, toutes dates, tous IDCC, "
                                        "tous fonds")
    apres_fonds: Optional[int] = Field(
        default=None, description="dont dans le fonds demandé (`Filtres.fond`), toutes dates ; "
                                  "None sans filtre de fonds")
    apres_idcc_et_numero: Optional[int] = Field(
        description="dont sous l'IDCC et le numéro demandés, toutes dates ; None sans ces filtres")
    en_vigueur_a_la_date: int
    retenus: int


class Base(_Modele):
    """État de la source : la base dit le droit à la date de sa dernière archive."""

    derniere_archive: Optional[str]
    date_derniere_archive: Optional[str]
    index_plein_texte: bool
    fenetres_consignees: Optional[bool] = Field(
        default=None, description="la base porte les trous et chevauchements de l'étage 3 "
                                  "(DATA-06) ; False : non lus, rejouer `build` ; None : "
                                  "non vérifié (lecture des fenêtres désactivée)")
    rattachements: Optional[bool] = Field(
        default=None, description="la base porte les rattachements dérivés de l'étage 6 "
                                  "(texte_attache, brochure ; DATA-10) ; False : rejouer "
                                  "`build` (1.2)")


class _Reponse(_Modele):
    version: str = VERSION_SORTIES
    base: Base
    avertissements: list[str] = Field(default_factory=list)


class ReponseNorme(_Reponse):
    """`norme_a_date` (`pit --json`) : ce qui était en vigueur, ou opposable, à une date.

    `limite` s'applique **séparément** à `articles` et à `non_determinables` :
    une réponse peut porter jusqu'à deux fois `limite` rédactions. Les totaux
    sont dans `decompte`, jamais coupés."""

    filtres: Filtres
    decompte: Decompte
    articles: list[Redaction] = Field(
        description="rédactions retenues (coupe `limite`, à part de `non_determinables` ; "
                    "total : `decompte.retenus`)")
    non_determinables: list[Redaction] = Field(
        description="rédactions sur lesquelles la base ne conclut pas, avec leur `motif` "
                    "(coupe `limite`, à part de `articles` ; total dans le décompte)")
    hors_convention: Optional[HorsConvention] = Field(
        description="seulement sous un filtre `idcc`")


class ReponseRecherche(ReponseNorme):
    """`rechercher` : la même réponse, restreinte par une requête plein texte et
    classée par pertinence, avec l'entonnoir des filtres."""

    entonnoir: Entonnoir


class Ecart(_Modele):
    """Trou ou chevauchement entre deux rédactions consécutives d'une chronique.

    Lu dans `anomalies` (étage 3, toute la chronique) quand la base le porte :
    `redactions` et `fenetre` sont alors renseignés, et la voisine peut être
    hors de la liste affichée. Sinon recalculé sur les rédactions affichées,
    et `fenetre` vaut `None`."""

    type: Literal["trou", "chevauchement"]
    chronique: str
    fin_precedente: date
    debut_suivante: date
    redactions: list[str] = Field(default_factory=list,
                                  description="la paire, dans l'ordre de la chronique")
    fenetre: Optional[Intervalle] = Field(
        default=None, description="[début, fin[ consigné : dates où aucune (trou) ou les deux "
                                  "(chevauchement) sont en vigueur ; None : recalculé")


class Chronique(_Modele):
    chronique: Optional[str]
    redactions: list[Redaction]


class DecompteHistorique(_Modele):
    """Ce que l'historique ne montre pas, et ce qui y rend une date indécidable."""

    redactions: int
    chroniques: int
    chroniques_affichees: int
    debut_absent: int = Field(description="rédactions sans date de début")
    fin_absente_hors_vigueur: int = Field(
        description="sorties de vigueur sans date de fin dans la source")
    trous: int
    chevauchements: int
    avec_anomalie: int
    non_determinables: int = Field(
        description="rédactions dont la vigueur est indécidable à certaines dates "
                    "(début absent, ou fin absente hors vigueur)")


class ReponseHistorique(_Reponse):
    """`historique_article` (`timeline --json`) : rédactions successives."""

    idcc: Optional[str] = None
    code: Optional[str] = None
    num: Optional[str] = None
    node_id: Optional[str] = None
    decompte: DecompteHistorique
    chroniques: list[Chronique]
    ecarts: list[Ecart]
    textes_attaches: Optional[bool] = Field(
        default=None, description="sous `idcc` et `num` : rédactions des textes attachés à "
                                  "la convention comprises (1.2) ; None hors de ce cas")


class ReponseArticle(_Reponse):
    """`lire_article` (`lire --json`) : une rédaction, son texte, sa chronique."""

    demande: str
    trouve: bool
    article: Optional[Redaction]
    chronique: list[Redaction] = Field(description="rédactions de la même chronique, sans texte")
    decompte: DecompteHistorique


#: Vue courte : champs retirés de chaque rédaction **des listes** (articles,
#: non déterminables, chroniques). Mesuré sur `pit --idcc 1351 --num 5
#: --limit 50` : 81 Ko indenté, 63 Ko compact, 37,5 Ko en vue courte ; la
#: provenance seule pèse 30 %. `lire_article` la rend toujours en entier.
EXCLU_COURT = frozenset({"provenance", "parents", "citation"})
#: Vue courte, 1.2 (DATA-10) : champs ajoutés omis des listes quand ils sont
#: vides (`None`), ce qui est leur valeur pour presque toutes les rédactions.
#: Sans cela, une réponse de 20 + 20 rédactions grossissait de 1,9 Ko en
#: médiane sur les 420 conventions, et celle de l'IDCC 1258 franchissait
#: `TAILLE_MAX` du serveur MCP. Absent se lit `None`.
OMIS_SI_VIDE_COURT = ("rattachement", "rattachements")
AVERTISSEMENT_COURT = ("vue courte : provenance, parents et citation omis des listes ; "
                       "`lire <node_id>` (outil `lire_article`) les rend pour chaque "
                       "rédaction citée")


#: Vue courte, 1.3 (DATA-16) : `au_fait` allégé dans les listes — le fait (déjà dans
#: `filtres`) retiré, chaque règle réduite à ce qui la date et à sa phrase, le parcours à ses
#: identifiants et statuts. Mesuré sur la base des codes fiscaux, CGI, `limite` 10 : 46,9 Ko
#: complet, au ras de `TAILLE_MAX` du serveur MCP.
REGLE_COURTE = ("nature", "borne", "du", "au", "annee_du", "annee_au", "plafond", "plancher",
                "effet", "portee", "extrait")
AVERTISSEMENT_AU_FAIT_COURT = ("vue courte : `au_fait` sans le fait (dans `filtres`), règles réduites "
                               "à leurs dates, effet, portée et phrase, parcours réduit aux statuts ; "
                               "`juris.py pit --json` sans `--court` rend le détail")


def _au_fait_court(au: dict) -> None:
    au.pop("fait", None)
    au["relations"] = [{k: v for k, v in x.items() if k in REGLE_COURTE
                        and (v is not None or k in ("nature", "borne", "effet", "portee", "extrait"))}
                       for x in au.get("relations") or []]
    au["parcours"] = [{"node_id": e["node_id"], "statut": e["statut"]} for e in au.get("parcours") or []]
    if not au.get("reserves"):
        au.pop("reserves", None)


#: Vue courte, 1.5 (DATA-22) : `a_la_date.pas_encore_applicable` réduit, dans les listes, à
#: la date, la forme et les faits ; la phrase et la provenance sont dans l'avertissement (une
#: fois par phrase), `lire_article` avec une date rend le détail. Mesuré sur la base de
#: référence (sécurité sociale au 2026-12-07, `contient` « pension », 12 rédactions averties
#: sur 50, une seule phrase) : +838 caractères par rédaction avertie en sortie complète, +532
#: en vue courte, dont environ 330 de provenance dans l'avertissement.
PAS_ENCORE_COURT = ("date_application", "forme", "objet")
AVERTISSEMENT_APPLICATION_COURT = (
    "vue courte : `a_la_date.pas_encore_applicable` réduit à la date, la forme et les faits ; la "
    "phrase du NOTA et la provenance sont dans l'avertissement, `lire_article` avec la date rend "
    "le détail")


def _pas_encore_court(r: dict) -> bool:
    x = (r.get("a_la_date") or {}).get("pas_encore_applicable")
    if not x:
        return False
    r["a_la_date"]["pas_encore_applicable"] = {k: x[k] for k in PAS_ENCORE_COURT
                                               if x.get(k) is not None}
    return True


def _courte(r: dict) -> bool:
    for k in EXCLU_COURT:
        r.pop(k, None)
    for k in OMIS_SI_VIDE_COURT:
        if r.get(k) is None:
            r.pop(k, None)
    if r.get("au_fait"):
        _au_fait_court(r["au_fait"])
        return True
    return False


def serialiser(rep: BaseModel, *, court: bool = False) -> str:
    """JSON compact d'une réponse ; `court` applique la vue courte aux listes.

    Compact dans les deux cas, sans espace après `,` et `:` : comme
    `model_dump_json`, et environ 5 % de moins que `json.dumps` par défaut."""
    if not court or isinstance(rep, ReponseArticle):
        return rep.model_dump_json()
    data = rep.model_dump(mode="json")
    au_fait = False
    for cle in ("articles", "non_determinables"):
        for r in data.get(cle) or []:
            au_fait |= _courte(r)
    for ch in data.get("chroniques") or []:
        for r in ch["redactions"]:
            au_fait |= _courte(r)
    data.setdefault("avertissements", []).append(AVERTISSEMENT_COURT)
    if au_fait:
        data["avertissements"].append(AVERTISSEMENT_AU_FAIT_COURT)
    pas_encore = False                           # DATA-22
    for r in (*(data.get("articles") or []), *(data.get("non_determinables") or []),
              *(r for ch in data.get("chroniques") or [] for r in ch["redactions"])):
        pas_encore |= _pas_encore_court(r)
    if pas_encore:
        data["avertissements"].append(AVERTISSEMENT_APPLICATION_COURT)
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


class EtatBase(_Modele):
    """`etat_de_la_base` (`stats --json`).

    `decompte` : le décompte d'une question sans filtre, en mode opposable, à
    la date de la dernière archive (`norme_a_date(limite=0)`) ; `None` sur une
    base sans archive. Ajouté en 1.1 pour le serveur MCP (ACCES-02), à la
    suite des champs d'avant : `stats --json` garde ceux-ci tels quels."""

    version: str = VERSION_SORTIES
    base: Base
    statistiques: dict
    index_plein_texte: dict
    decompte: Optional[Decompte] = None
    avertissements: list[str] = Field(default_factory=list)
