"""Sorties typées de l'articulation loi, branche, entreprise (DATA-11, ACCES-04).

Modèles seuls ; `articulation.py` les remplit, `Lecture.articulation` et
`Lecture.regime_articulation` les servent à la ligne de commande
(`juris.py articulation`) et au serveur MCP (`articulation_a_date`,
`regime_articulation`), qui les sérialisent par `serialiser_articulation`,
à l'octet près (décision 0015). Le contrat de la lecture (`sorties.py`) en
fournit les types partagés : vigueur, opposabilité, motif, niveau,
rattachement à la convention, état de la base.

Règles portées par ces modèles, les mêmes que celles de `sorties.py` :

* **Le décompte est obligatoire** : `Chaine.decompte` n'a pas de valeur par
  défaut, et chaque cause de non-détermination y figure, à zéro compris. Une
  liste d'articles de branche ne se lit jamais sans ce qu'elle ne montre pas.
* **L'inconnu est `None`**, jamais une valeur plausible.
* **Toute assertion porte sa provenance** : une matière, le numéro de son
  1° et l'empan de son libellé dans la rédaction LEGI qui la porte ; un
  rattachement, sa méthode et ce qui le fonde (renvoi de la table `renvois`,
  lien de la source, ou titre et motif du lexique) ; un article de branche,
  le lien par lequel il répond à la convention (`rattachement`).
* **Restituer n'est pas trancher** : la chaîne dit ce que le code prévoit à
  la date et ce que la branche a écrit ; aucun champ ne dit quelle norme
  s'applique à un cas (`Chaine.portee`).
"""
from __future__ import annotations

import json
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

from ..schemas.common import Provenance, TextSpan
from . import sorties
# Les types de la qualification à une date sont ceux du contrat de la lecture
# (ACCES-04) : une même rédaction KALI se qualifie de même par `norme_a_date`
# et par la chaîne. `MotifVigueur` est `sorties.Motif`, comme
# `sorties.ALaDate.motif` : `PointInTime.qualify_reason` n'y rend que les
# motifs de vigueur (indéterminée, trou, chevauchement, bornes inversées).
from .sorties import Base, Niveau, Opposabilite, Vigueur
from .sorties import Motif as MotifVigueur
from .acco import NiveauEntreprise
from .nota import Nota

#: Version du contrat de sortie de l'articulation. Un champ retiré ou renommé
#: la fait changer.
#: 0.2 (ACCES-04) : ajouts seulement — `ArticleBranche.niveau`, `.territoire`,
#: `.rattachement` (lien à la convention : conteneur, texte attaché, brochure) ;
#: `RedactionLegi.niveau` lu en base (`nodes.niveau`), type `sorties.Niveau` ;
#: `AccordTi.rattaches` ; `DecompteArticulation.en_vigueur_par_rattachement`,
#: `.rattaches_par_rattachement`, `.clauses_listees`, `.clauses_affichees` ;
#: `Demande.code`, `.textes_attaches` ; `Chaine.base` ; `ReponseRegime` ; `limite`
#: coupe aussi les clauses et l'ensemble des articles des accords hors
#: convention ; vue courte (`serialiser_articulation`).
#: 0.3 (DATA-13) : `nota` lu en base remplace `nota_non_ingere`.
#: 0.4 (DATA-21) : ajout seulement — `ArticleBranche.forme_lue_sur` ;
#: `article_de_forme` se lit aussi, pour un article sans titre, sur sa section
#: et ses premiers mots.
VERSION_ARTICULATION = "0.4"
#: 0.5 (ACCES-05) : ajouts seulement, et seulement sur une base qui porte les
#: accords d'entreprise (ACCO) — `Chaine.entreprise` (avec `siret` ou `siren`),
#: `DecompteArticulation.niveau_entreprise` à `employeur_non_designe` ou
#: `employeur_designe`. Sur une base sans ACCO, la chaîne reste en 0.4, à l'octet.
VERSION_ARTICULATION_ENTREPRISE = "0.5"

#: Ce qu'un bloc prévoit, lu sur sa clause par une expression citée
#: (`Bloc.indice`) ; le texte de la clause fait foi.
Regle = Literal[
    "branche_prevaut",                               # L. 2253-1 depuis 2017
    "branche_peut_se_reserver",                      # L. 2253-2 depuis 2017
    "entreprise_prevaut",                            # L. 2253-3 depuis 2017
    "entreprise_ne_peut_deroger",                    # L. 132-23 al. 3 (2004), L. 2253-3 al. 1 (2008-2017)
    "entreprise_peut_deroger_sauf_clause_contraire", # L. 132-23 al. 4 (2004), L. 2253-3 al. 2 (2008-2017)
]
Methode = Literal["renvoi", "lien_autre_code", "titre"]
Continuite = Literal["meme_redaction", "meme_subdivision"]
#: Article de branche en vigueur écarté du rattachement pour une raison connue.
RAISONS_ECARTE = (
    "texte_d_arrete",         # il appartient au texte d'un arrêté (d'extension) : un acte de
                              # l'administration, pas une stipulation de la branche
    "clause_d_articulation",  # il énonce l'articulation (cite L. 2253-1 à 3 ou L. 132-23, ou ses
                              # renvois touchent au moins trois matières) : listé à part
)
RaisonEcarte = Literal["texte_d_arrete", "clause_d_articulation"]
#: Pourquoi un article de branche en vigueur n'est rattaché à rien : non déterminable.
CAUSES_NON_RATTACHE = (
    "renvoi_rompu",         # il cite un article que vise la demande, mais la rédaction qu'il
                            # visait à sa date est dans une autre subdivision que celle que vise
                            # la demande (numéro réemployé), n'est pas datée, ou l'ancien article
                            # cité est repris par plusieurs articles (concordance éclatée)
    "renvois_ailleurs",     # renvois résolus, aucun vers ce que vise la demande
    "renvois_non_resolus",  # seulement des renvois que l'étage 4 n'a pas résolus
    "sans_indice",          # ni renvoi, ni lien, ni titre du lexique
)
CauseNonRattache = Literal["renvoi_rompu", "renvois_ailleurs", "renvois_non_resolus",
                           "sans_indice"]


class _Modele(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Intervalle(_Modele):
    """Validité `[debut, fin[` ; `None` : borne absente ou intervalle ouvert."""

    debut: Optional[date]
    fin: Optional[date]


class ALaDate(_Modele):
    """Qualification d'une rédaction à la date, par `PointInTime.qualify_reason`."""

    vigueur: Vigueur
    opposabilite: Optional[Opposabilite] = Field(
        description="pour une rédaction KALI en vigueur ; None pour le code (LEGI) et hors vigueur")
    motif: Optional[MotifVigueur] = Field(
        default=None, description="la base ne conclut pas sur la vigueur à cette date : pourquoi")


class RedactionLegi(_Modele):
    """Une rédaction d'un article du code, citée avec sa provenance."""

    node_id: str
    num: Optional[str]
    niveau: Optional[Niveau] = Field(
        description="`nodes.niveau` (DATA-10), lu en base : loi (L), reglement (R, D, et "
                    "l'annexe d'un article réglementaire) ; None : non lu (base antérieure) ou "
                    "non déterminé")
    chronique: Optional[str] = Field(description="l'article : identifiant commun de ses rédactions")
    etat_actuel: str = Field(description="état à la date de la dernière archive")
    validite: Intervalle
    a_la_date: Optional[ALaDate] = None
    chemin: list[str] = Field(description="code › partie › livre › titre › chapitre › section")
    provenance: Optional[Provenance]


class ArticleCite(_Modele):
    """Un article cité dans le libellé d'une matière, lu à la date."""

    num: str = Field(description="numéro normalisé (`L3121-44`)")
    code: Optional[str] = Field(
        description="LEGITEXT du code cité ; None : code non identifié")
    code_nomme: Literal["code_du_travail", "present_code", "autre_code"] = Field(
        description="ce que dit le texte : « du code du travail », « du présent code » ou rien "
                    "(dans un article du code, le présent code), ou un autre code nommé")
    statut: Literal["resolu", "absent_a_la_date", "ambigu", "hors_base"] = Field(
        description="hors_base : code non ingéré (le code de la sécurité sociale)")
    role: Literal["objet", "condition"] = Field(
        description="objet : la matière est faite des mesures de cet article (« énoncées à », "
                    "« mentionnées à ») ; condition : il n'est cité que comme condition (« lorsque "
                    "les conditions d'application de l'article L. 1224-1 ne sont pas réunies ») "
                    "et ne sert pas au rattachement")
    chronique: Optional[str] = None
    redaction: Optional[str] = Field(default=None, description="rédaction en vigueur à la date")
    plage: bool = Field(description="dans une énumération « L. x à L. y » : bornes seules")
    span: TextSpan


class Matiere(_Modele):
    """Une matière d'une liste du code, à une date.

    `cle` : `<article>:<n>` pour le n° d'une liste numérotée (`L2253-1:6`),
    `<article>:al<k>.<rang>` pour l'élément d'une énumération sans numéro
    (`L2253-3:al1.2`, alinéa 1, deuxième matière)."""

    cle: str
    article: str = Field(description="numéro de l'article qui la liste")
    numero: Optional[int] = Field(description="n du « n° » ; None : énumération sans numéro")
    rang: int = Field(description="position dans la liste, à partir de 1")
    libelle: str
    theme: Optional[str] = Field(
        description="clé stable d'une rédaction à l'autre, lue sur le libellé par le lexique ; "
                    "None : aucun thème reconnu")
    articles_cites: list[ArticleCite]
    subdivisions_citees: list[str] = Field(
        description="« titre VI du livre Ier de la quatrième partie » : non dépliées")
    span: TextSpan = Field(description="empan du libellé dans la rédaction LEGI")
    redaction: str = Field(description="rédaction LEGI qui porte la matière (provenance au bloc)")


class Bloc(_Modele):
    """Ce qu'un article d'articulation prévoit pour un ensemble de matières.

    `forme` : `liste` (des matières énumérées) ou `residuel` (« dans les
    autres matières », « dans les matières autres que… »). `regle` est une
    étiquette de lecture tirée d'une expression du texte (`indice`) ; la
    clause citée fait foi."""

    article: str
    forme: Literal["liste", "residuel"]
    regle: Optional[Regle] = Field(description="None : aucune expression connue dans la clause")
    indice: Optional[str] = Field(description="l'expression de la clause qui donne `regle`")
    clause: str = Field(description="les alinéas qui énoncent la règle, cités")
    spans: list[TextSpan] = Field(description="empans de ces alinéas dans la rédaction")
    matieres: list[Matiere]
    renvoie_a: list[str] = Field(
        description="articles du code que le bloc résiduel cite (« autres que celles mentionnées "
                    "aux articles L. 2253-1 et L. 2253-2 »)")


class ArticleDArticulation(_Modele):
    """Une rédaction en vigueur à la date d'un article d'articulation, lue en blocs."""

    num: str
    redaction: RedactionLegi
    blocs: list[Bloc]
    autres_alineas: list[str] = Field(
        description="alinéas hors de tout bloc, cités (adaptation, principe de faveur…)")
    nota: Optional[Nota] = Field(
        default=None, description="le NOTA de la rédaction, lu en base avec sa provenance "
                                  "(DATA-13) ; la date d'application lue n'est pas appliquée. "
                                  "None si la rédaction n'en porte pas ou si la base ne l'a pas lu "
                                  "(une limite du régime le dit alors)")


class Regime(_Modele):
    """Les articles d'articulation en vigueur à une date, et leurs blocs."""

    date: date
    articles: list[ArticleDArticulation]
    articles_hors_vigueur: list[str] = Field(
        description="articles d'articulation sans rédaction en vigueur à la date")
    limites: list[str]


class Rattachement(_Modele):
    """Pourquoi un article de branche se rattache à une matière.

    `renvoi` : l'article cite (table `renvois`, étage 4) un article du code
    que la matière cite, et la rédaction qu'il visait à sa date est celle que
    vise la matière à la date de la question (`meme_redaction`), ou une autre
    rédaction de la même subdivision (`meme_subdivision`).
    `lien_autre_code` : lien de la source vers l'article d'un autre code que
    la matière cite (L. 912-1 du code de la sécurité sociale).
    `titre` : un titre (de l'article, de sa section, de son texte) contient
    les mots de la matière, selon le lexique (`motif`)."""

    matiere: Optional[str] = Field(
        description="clé de la matière à la date ; None : question par article du code, le "
                    "rattachement est à l'article demandé")
    theme: Optional[str]
    methode: Methode
    # renvoi et lien
    renvoi: Optional[str] = Field(default=None, description="renvoi_id de la table `renvois`")
    origine: Optional[Literal["lien", "libelle", "texte"]] = None
    num_cite: Optional[str] = Field(default=None, description="numéro que cite l'article de branche")
    via: Optional[Literal["chronique", "concordance"]] = None
    article_de_la_matiere: Optional[str] = Field(
        default=None, description="numéro que cite la matière")
    redaction_visee: Optional[str] = Field(
        default=None, description="rédaction LEGI que visait le renvoi à la date de l'article "
                                  "de branche (reprise par concordance pour l'ancien code)")
    redaction_de_la_matiere: Optional[str] = None
    continuite: Optional[Continuite] = None
    span: Optional[TextSpan] = Field(default=None, description="référence écrite : son empan")
    dans_note_d_extension: Optional[bool] = Field(
        default=None, description="le numéro cité ne figure que dans une note de réserve ou "
                                  "d'exclusion d'extension (écrite par l'arrêté) ; None : non vu")
    # titre
    titre: Optional[str] = Field(default=None, description="le titre qui porte les mots")
    ou: Optional[Literal["article", "section", "texte"]] = None
    motif: Optional[str] = Field(default=None, description="motif du lexique qui a reconnu le titre")


class LienConvention(sorties.Rattachement):
    """Le lien par lequel un article de branche répond à la convention demandée :
    `sorties.Rattachement` (DATA-10, décision 0010), tel quel.

    `conteneur` : l'article désigne la convention (son propre IDCC) ;
    `texte_attache` : son texte figure dans le conteneur de la convention, mais
    la source range l'article sous une autre convention (`idcc` de l'article)
    ou sous un accord hors convention ; lien non daté par la source ;
    `brochure` : article d'un accord hors convention qui partage une brochure
    du Journal officiel avec la convention (`accords_ti`) : regroupement
    éditorial, jamais un critère d'application (décision 0005)."""


class ArticleBranche(_Modele):
    """Une rédaction KALI, sa qualification à la date et ses rattachements."""

    node_id: str
    idcc: Optional[str] = Field(description="IDCC sous lequel la source range l'article")
    num: Optional[str]
    titre: Optional[str]
    chemin: list[str] = Field(description="conteneur › texte › section")
    etat_actuel: str
    validite: Intervalle
    a_la_date: Optional[ALaDate]
    rattachements: list[Rattachement]
    article_de_forme: bool = Field(
        description="clause de forme (préambule, dépôt, extension, entrée en vigueur…) : "
                    "rattachée par le titre de son texte, elle ne règle pas la matière ; "
                    "reconnue où le dit `forme_lue_sur`")
    clause_d_articulation: bool = Field(
        description="énonce l'articulation : cite L. 2253-1, L. 2253-2, L. 2253-3 ou l'ancien "
                    "L. 132-23 (renvoi résolu), ou ses renvois touchent au moins trois matières ; "
                    "jamais rattaché par renvoi")
    expression_de_primaute: Optional[str] = Field(
        default=None, description="ce que l'article écrit de sa primauté sur les accords "
                                  "d'entreprise (« ne pourront déroger », « caractère impératif »), "
                                  "cité, non interprété")
    span_primaute: Optional[TextSpan] = None
    provenance: Optional[Provenance]
    # 0.2 (ACCES-04)
    niveau: Optional[Niveau] = Field(
        default=None, description="`nodes.niveau` (DATA-10) : branche, accord_professionnel, "
                                  "accord_interprofessionnel ; None : non lu ou non déterminé")
    territoire: Optional[str] = Field(
        default=None, description="APPLI_GEO de l'article, à défaut de son texte parent "
                                  "(NATIONAL, REGIONAL …) ; None : non dit. Un accord "
                                  "régional ne vaut que sur son territoire")
    rattachement: Optional[LienConvention] = Field(
        default=None, description="d'où vient le lien à la convention demandée : `conteneur` "
                                  "(son propre IDCC), `texte_attache` (texte listé par le "
                                  "conteneur de la convention, non daté), `brochure` (accord "
                                  "hors convention, éditorial) ; None : non déterminé")
    # 0.4 (DATA-21)
    forme_lue_sur: Optional[Literal["article", "section", "premiers_mots"]] = Field(
        default=None, description="où la clause de forme se reconnaît : titre de l'article ; "
                                  "pour un article sans titre, titre de sa section "
                                  "(« Préambule », « Dispositions finales ») ou premiers mots "
                                  "(« Le présent accord sera déposé… ») ; None : pas une clause "
                                  "de forme")


class AccordTi(_Modele):
    """Accord hors convention lié par brochure (décision 0005) : à examiner,
    jamais présumé applicable ni mêlé aux articles de la convention."""

    conteneur: str
    titre: Optional[str]
    brochure: str
    articles_en_vigueur: int
    rattaches: int = Field(description="ses articles en vigueur rattachés à la demande, tous")
    articles: list[ArticleBranche] = Field(
        description="ses articles en vigueur rattachés à la demande (`limite` coupe l'ensemble "
                    "des articles listés sous les accords, dans leur ordre ; total : "
                    "`rattaches`)")

    @model_validator(mode="after")
    def _coupe(self) -> "AccordTi":
        if len(self.articles) > self.rattaches:
            raise ValueError("accord hors convention : plus d'articles listés que rattachés")
        return self


class DecompteArticulation(_Modele):
    """Ce que la chaîne ne montre pas ou ne tranche pas, toujours présent."""

    date: date
    articles_en_vigueur: int = Field(
        description="articles de la convention en vigueur à la date (PointInTime.census)")
    rattaches: int = Field(description="en vigueur, rattachés à la demande, listés dans `branche`")
    rattaches_vigueur_non_determinable: int = Field(
        description="rattachés à la demande, vigueur non déterminable à la date, listés aussi")
    affiches: int = Field(description="articles listés dans `branche` (coupe `limite`)")
    par_methode: dict[str, int] = Field(
        description="articles listés, par méthode de rattachement (un article peut en avoir deux)")
    rattaches_a_d_autres_matieres: Optional[int] = Field(
        description="en vigueur, rattachés à une autre matière seulement ; None pour une "
                    "question par article du code (comptés alors dans `renvois_ailleurs`)")
    ecartes: dict[str, int] = Field(
        description="en vigueur, écartés pour une raison connue, sans autre rattachement ; "
                    "chaque raison figure, à zéro compris")
    non_rattaches: dict[str, int] = Field(
        description="en vigueur, rattachés à rien de ce que vise la demande : non déterminable, "
                    "par cause ; chaque cause figure, à zéro compris")
    vigueur_non_determinable: dict[str, int] = Field(
        description="articles de la convention dont la vigueur à la date n'est pas déterminable, "
                    "par motif (PointInTime)")
    opposabilite_non_determinable: int = Field(
        description="articles listés, en vigueur, dont l'opposabilité à la date n'est pas "
                    "déterminable (extension non datée, non renseignée, ou seulement héritée)")
    articles_cites_non_resolus: int = Field(
        description="articles cités par la matière que la base ne lit pas à la date (absents, "
                    "ambigus, autre code non ingéré)")
    accords_ti_lies: Optional[int] = Field(description="None : base sans brochures")
    accords_ti_non_situes: Optional[int] = Field(description="None : base sans brochures")
    niveau_entreprise: Literal["non_ingere", "employeur_non_designe", "employeur_designe"] = Field(
        description="non_ingere : la base n'a pas les accords d'entreprise (ACCO), la chaîne "
                    "s'arrête à la branche ; employeur_non_designe : ACCO en base, aucun siret ni "
                    "siren demandé ; employeur_designe : `Chaine.entreprise` liste ses accords "
                    "dont un thème se rapporte à la matière (un indice)")
    # 0.2 (ACCES-04)
    en_vigueur_par_rattachement: dict[str, int] = Field(
        default_factory=dict,
        description="articles en vigueur selon leur lien à la convention : conteneur (son "
                    "propre IDCC), texte_attache (texte listé par son conteneur) ; somme = "
                    "articles_en_vigueur ; vide : non ventilé")
    rattaches_par_rattachement: dict[str, int] = Field(
        default_factory=dict,
        description="les `rattaches`, selon le même lien ; somme = rattaches ; vide : non "
                    "ventilé")
    clauses_listees: Optional[int] = Field(
        default=None, description="articles en vigueur qui énoncent l'articulation ou écrivent "
                                  "leur primauté, tous (`clauses_d_articulation`)")
    clauses_affichees: Optional[int] = Field(
        default=None, description="ceux listés dans `clauses_d_articulation` (coupe `limite`)")

    @model_validator(mode="after")
    def _partition(self) -> "DecompteArticulation":
        """Tout article en vigueur est dans exactement une issue : rattaché à la
        demande, rattaché ailleurs, écarté pour une raison connue, non rattaché
        (par cause), ou dans un chevauchement consigné (vigueur non
        déterminable, décision 0013)."""
        if set(self.non_rattaches) != set(CAUSES_NON_RATTACHE):
            raise ValueError("non_rattaches : chaque cause doit figurer, à zéro compris")
        if set(self.ecartes) != set(RAISONS_ECARTE):
            raise ValueError("ecartes : chaque raison doit figurer, à zéro compris")
        total = (self.rattaches + (self.rattaches_a_d_autres_matieres or 0)
                 + sum(self.ecartes.values()) + sum(self.non_rattaches.values())
                 + self.vigueur_non_determinable.get("chevauchement", 0))
        if total != self.articles_en_vigueur:
            raise ValueError(f"décompte : {total} issues pour {self.articles_en_vigueur} articles "
                             "en vigueur")
        if self.en_vigueur_par_rattachement and \
                sum(self.en_vigueur_par_rattachement.values()) != self.articles_en_vigueur:
            raise ValueError("décompte : la ventilation par rattachement ne fait pas "
                             "articles_en_vigueur")
        if self.rattaches_par_rattachement and \
                sum(self.rattaches_par_rattachement.values()) != self.rattaches:
            raise ValueError("décompte : la ventilation des rattachés ne fait pas rattaches")
        if self.affiches > self.rattaches + self.rattaches_vigueur_non_determinable:
            raise ValueError("décompte : plus d'articles affichés que rattachés")
        if (self.clauses_listees is not None and self.clauses_affichees is not None
                and self.clauses_affichees > self.clauses_listees):
            raise ValueError("décompte : plus de clauses affichées que listées")
        return self


class Demande(_Modele):
    """La question telle que reçue."""

    date: date
    idcc: str
    matiere: Optional[str] = None
    article: Optional[str] = None
    code: Optional[str] = Field(
        default=None, description="avec `article` : le code où il se lit (`LEGITEXT…`) ; "
                                  "None sans `article`")
    textes_attaches: bool = Field(
        default=True, description="les articles dont le texte figure dans le conteneur de la "
                                  "convention sans qu'ils la désignent entrent dans la "
                                  "population (DATA-10) ; False : son propre IDCC seulement")


class Chaine(_Modele):
    """Du plus général au plus spécialisé, à une date : la loi, le bloc, la
    branche, les accords hors convention liés, et ce qui n'est pas déterminable."""

    version: str = VERSION_ARTICULATION
    base: Optional[Base] = Field(
        default=None, description="état de la source (dernière archive) ; None hors de `Lecture`")
    demande: Demande
    regime: Regime
    matieres: list[Matiere] = Field(description="la matière demandée, ou celles qui citent l'article")
    blocs: list[Bloc] = Field(
        description="le bloc de chaque matière à la date ; le bloc résiduel quand la matière "
                    "demandée n'est listée nulle part à cette date")
    loi: list[RedactionLegi] = Field(description="articles du code en vigueur à la date")
    branche: list[ArticleBranche] = Field(
        description="articles rattachés à la demande, en vigueur puis de vigueur non "
                    "déterminable (coupe `limite` ; totaux dans `decompte`)")
    clauses_d_articulation: list[ArticleBranche] = Field(
        description="articles de la convention en vigueur qui énoncent l'articulation (citent "
                    "L. 2253-1 à 3 ou L. 132-23, ou énumèrent les matières) ou écrivent leur "
                    "primauté sur les accords d'entreprise (`expression_de_primaute`) ; coupe "
                    "`limite`, total : `decompte.clauses_listees`")
    accords_ti: Optional[list[AccordTi]] = Field(description="None : base sans brochures")
    decompte: DecompteArticulation
    avertissements: list[str]
    portee: str = Field(description="ce que la restitution est, et ce qu'elle n'est pas")
    # 0.5 (ACCES-05) : omis quand il est nul.
    entreprise: Optional[NiveauEntreprise] = Field(
        default=None, description="avec siret ou siren, sur une base avec ACCO : les accords de "
                                  "l'employeur conclus à la date dont un thème déclaré se "
                                  "rapporte à la matière, statut et situation à la date ; un "
                                  "indice, jamais « en vigueur » ni « applicable »")

    @model_serializer(mode="wrap")
    def _sans_entreprise_nulle(self, suite):
        """`entreprise` nul est omis : une chaîne sans niveau entreprise se
        sérialise comme en 0.4, à l'octet (ACCES-05)."""
        d = suite(self)
        if self.entreprise is None and isinstance(d, dict):
            d.pop("entreprise", None)
        return d


PORTEE_REGIME = (
    "Restitution de ce que le Code du travail prévoit à la date : les articles d'articulation "
    "en vigueur, découpés en blocs ; la règle d'un bloc est une étiquette de lecture tirée "
    "d'une expression citée de sa clause, et la clause fait foi. Elle ne dit pas quelle norme "
    "s'applique à un salarié ou à une entreprise, ni si une clause de branche produit effet. "
    "Pas de conseil juridique.")


class ReponseRegime(_Modele):
    """`regime_articulation` (`juris.py articulation regime --json`) : les
    articles d'articulation en vigueur à une date, lus en blocs."""

    version: str = VERSION_ARTICULATION
    base: Optional[Base] = None
    regime: Regime
    portee: str = PORTEE_REGIME


# ---------------------------------------------------------------------------
# Sérialisation, et vue courte
# ---------------------------------------------------------------------------
#
# Mesuré au 2020-01-01 sur la base d'intégration (§2.8 de `docs/02`) : une
# chaîne complète pèse 42 à 66 Ko de JSON compact pour trois conventions
# ordinaires, au-delà du plafond du serveur MCP (48 000 caractères, décision
# 0009) ; le régime y compte pour 22 Ko, la provenance pour 480 caractères par
# article. La vue courte retire ce qu'un autre appel rend en entier : les blocs
# du régime (`regime_articulation`), la provenance (`lire_article`).

#: `limite` par défaut de la chaîne servie (`Lecture.articulation`, `juris.py
#: articulation chaine`, outil `articulation_a_date`) : articles listés au plus
#: dans `branche`, autant dans `clauses_d_articulation`, autant sous l'ensemble
#: des accords hors convention. Mesuré en vue courte sur les 420 conventions
#: (§2.8 de `docs/02`).
LIMITE_ARTICULATION = 10

#: Vue courte : champs retirés des articles d'articulation du régime imbriqué
#: (le régime entier : `regime_articulation`).
EXCLU_COURT_REGIME = frozenset({"blocs", "autres_alineas"})
EXCLU_COURT_REDACTION_DU_REGIME = frozenset({"provenance", "chemin"})
#: Vue courte : champs retirés de chaque article des listes (`lire_article`
#: les rend).
EXCLU_COURT_ARTICLE = frozenset({"provenance"})
#: Vue courte : champs retirés de chaque accord du niveau entreprise
#: (`accords_entreprise` les rend, provenance comprise).
EXCLU_COURT_ACCORD = frozenset({"provenance"})
#: Vue courte : champs retirés des matières des blocs, réduites à leur clé et
#: à leur thème (la matière demandée est rendue en entier dans
#: `Chaine.matieres` ; les libellés des autres, par `regime_articulation`).
EXCLU_COURT_MATIERE_DE_BLOC = frozenset({"articles_cites", "subdivisions_citees", "span",
                                         "redaction", "libelle"})
AVERTISSEMENT_COURT = (
    "vue courte : régime sans ses blocs (outil `regime_articulation`, `juris.py articulation "
    "regime`), autres matières des blocs réduites à leur clé et leur thème, provenance omise "
    "des listes "
    "(`lire_article` la rend pour chaque rédaction citée), champs vides omis, accords hors "
    "convention sans article rattaché à la demande omis (comptés dans "
    "`decompte.accords_ti_lies` ; `court=false` les liste)")

AVERTISSEMENT_COURT_ENTREPRISE = (
    "vue courte : provenance des accords d'entreprise omise (`accords_entreprise` la rend, "
    "avec le même siret ou siren et la même date)")


def _sans_vides(d: dict, modele: type[BaseModel]) -> None:
    """Retire les champs `None` qui ont une valeur par défaut : absent se lit `None`."""
    for k in [k for k, v in d.items() if v is None]:
        f = modele.model_fields.get(k)
        if f is not None and not f.is_required():
            del d[k]


def _article_court(a: dict) -> None:
    for k in EXCLU_COURT_ARTICLE:
        a.pop(k, None)
    for r in a.get("rattachements") or []:
        _sans_vides(r, Rattachement)
    if a.get("rattachement"):
        _sans_vides(a["rattachement"], LienConvention)
    _sans_vides(a, ArticleBranche)


def serialiser_articulation(rep: BaseModel, *, court: bool = False) -> str:
    """JSON compact d'une réponse d'articulation ; `court` applique la vue courte.

    Même forme que `sorties.serialiser` : `model_dump_json` sans `court`,
    sinon le JSON compact du modèle allégé, avec un avertissement qui le dit.
    Le régime seul (`ReponseRegime`) n'a pas de vue courte."""
    if not court or not isinstance(rep, Chaine):
        return rep.model_dump_json()
    d = rep.model_dump(mode="json")
    for a in d["regime"]["articles"]:
        for k in EXCLU_COURT_REGIME:
            a.pop(k, None)
        for k in EXCLU_COURT_REDACTION_DU_REGIME:
            a["redaction"].pop(k, None)
    for b in d["blocs"]:
        for m in b["matieres"]:
            for k in EXCLU_COURT_MATIERE_DE_BLOC:
                m.pop(k, None)
    for r in d["loi"]:
        r.pop("provenance", None)
    for a in d["branche"] + d["clauses_d_articulation"]:
        _article_court(a)
    if d["accords_ti"] is not None:
        # Un accord lié par brochure sans article rattaché à la demande ne dit
        # rien de la matière : compté (`accords_ti_lies`), non listé.
        d["accords_ti"] = [t for t in d["accords_ti"] if t["rattaches"]]
    for t in d["accords_ti"] or []:
        for a in t["articles"]:
            _article_court(a)
    for a in (d.get("entreprise") or {}).get("accords", []):
        for k in EXCLU_COURT_ACCORD:
            a.pop(k, None)
    d["avertissements"].append(AVERTISSEMENT_COURT)
    if d.get("entreprise"):
        d["avertissements"].append(AVERTISSEMENT_COURT_ENTREPRISE)
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def schema_sortie_court(modele: type[BaseModel]) -> dict:
    """Schéma de sortie qui admet la vue courte : les champs qu'elle retire n'y
    sont pas requis."""
    s = modele.model_json_schema(mode="serialization")
    retires = {
        "ArticleDArticulation": EXCLU_COURT_REGIME,
        "RedactionLegi": EXCLU_COURT_REDACTION_DU_REGIME,
        "Matiere": EXCLU_COURT_MATIERE_DE_BLOC,
        "ArticleBranche": EXCLU_COURT_ARTICLE,
        "AccordRapporte": EXCLU_COURT_ACCORD,
    }
    for nom, champs in retires.items():
        d = s.get("$defs", {}).get(nom)
        if d:
            d["required"] = [k for k in d.get("required", []) if k not in champs]
    return s
