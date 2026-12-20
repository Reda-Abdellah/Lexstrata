"""Contrat des outils MCP : arguments typés, descriptions, schémas, appel.

Chaque outil valide ses arguments, appelle la méthode de `Lecture` du même
nom et rend son modèle de `sorties.py`, sérialisé par `serialiser` : la
réponse est celle de `juris.py … --json --court`, à l'octet près. Aucune
règle de sélection ici ; ce module traduit, il ne choisit rien.

Contrat pensé pour survivre à LEGI (DATA-08) et à un `Scope` généralisé
(DATA-10) :

* aucun paramètre propre à KALI n'est obligatoire : les seuls requis sont la
  date des faits, la requête plein texte et l'identifiant d'une rédaction ;
* `idcc` et `code` sont optionnels dans les quatre outils qui filtrent ;
  `code` est servi depuis DATA-10 (un `LEGITEXT…`, exclusif d'`idcc`) ;
* `textes_attaches` (DATA-10, ajouté sans changer `VERSION_OUTILS`) dit si,
  sous `idcc`, les articles d'un texte attaché à la convention sont listés ;
* les arguments portent les noms des paramètres de `Lecture` (sauf `date`,
  qui y est `at`) : un paramètre ajouté là s'ajoute ici sans traduction ;
* un argument retiré ou renommé change `VERSION_OUTILS`.

L'articulation des niveaux (ACCES-04, décision 0015) ajoute deux outils,
`regime_articulation` et `articulation_a_date` (méthodes
`Lecture.regime_articulation` et `Lecture.articulation`), sérialisés par
`articulation_sorties.serialiser_articulation`, comme `juris.py articulation
… --json` : `VERSION_OUTILS` 1.1, par ajouts. `articulation_a_date` est le seul
outil où `idcc` est requis (la chaîne articule une loi et une convention) et
où `code` se combine avec lui (le code de l'article demandé).

Les accords d'entreprise (ACCES-05, décision 0031) ajoutent `accords_entreprise`
(`Lecture.accords_entreprise`, contrat de sortie à part, `acco.VERSION_SORTIES_ACCO`),
comme `juris.py accords --json` : `VERSION_OUTILS` 1.3, par ajout. Un accord ne se
lit jamais par `lire_article` ni `historique_article` (erreur d'outil) : la base ne
lui attribue aucune vigueur.

Deux ajouts au contrat de sortie, tous deux côté serveur et sans requête
propre :

* `etat_de_la_base` rend `EtatDeLaBase` : `EtatBase`, plus le décompte de
  toute la base à une date, pour que chaque sortie d'outil porte le sien
  (critère d'ACCES-02) ;
* une réponse plus longue que `TAILLE_MAX` caractères n'est pas envoyée :
  Claude Code la refuserait et la déposerait dans un fichier que le modèle,
  sans outil de fichiers, ne lit pas (mesuré, décision 0009). L'outil rend à
  la place une erreur qui dit comment resserrer, avec le décompte.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..query import fts
from ..query.acco import ReponseAccords
from ..query.articulation_sorties import (
    LIMITE_ARTICULATION,
    Chaine,
    ReponseRegime,
    schema_sortie_court,
    serialiser_articulation,
)
from ..query.lecture import LIMITE_ACCORDS_OUTIL, Lecture
from ..query.sorties import (
    EXCLU_COURT,
    PAS_ENCORE_COURT,
    REGLE_COURTE,
    Decompte,
    EtatBase,
    ReponseArticle,
    ReponseHistorique,
    ReponseNorme,
    ReponseRecherche,
    serialiser,
)

log = logging.getLogger("juris.serve")

#: Version du contrat d'entrée des outils. Un argument retiré ou renommé la
#: fait changer ; la sortie a la sienne (`sorties.VERSION_SORTIES`,
#: `articulation_sorties.VERSION_ARTICULATION`).
#: 1.1 (ACCES-04) : ajouts seulement — outils `regime_articulation` et
#: `articulation_a_date`.
#: 1.2 (DATA-16) : ajouts seulement — argument `fait_generateur` de `norme_a_date`
#: (et de `non_determinables`, qui partage ses arguments) ; absent, les réponses sont
#: celles de 1.1 à l'octet.
#: 1.3 (ACCES-05) : ajouts seulement — outil `accords_entreprise` (ACCO, métadonnées seules) ;
#: arguments `siret`, `siren` de `articulation_a_date` (niveau entreprise).
VERSION_OUTILS = "1.3"

#: Rédactions listées au plus par appel, dans chacune des deux listes
#: (`articles`, `non_determinables`). Vue courte : 0,7 à 1,1 Ko par rédaction
#: (34,5 Ko pour la clé 1261/« 1 » et ses 30 rédactions ; 108 Ko pour 50 + 50
#: sous l'IDCC 1090). La taille, plus que le nombre, borne : `TAILLE_MAX`.
LIMITE_MAX = 50

#: Taille au-delà de laquelle une réponse n'est pas envoyée, en caractères de
#: JSON compact : Claude Code transmet au modèle `structuredContent`, qu'il
#: resérialise sans espaces (la vue courte de `serialiser` en a, 5 % de plus).
#: Mesuré avec Claude Code 2.1.334 sur des réponses réelles : 46 869
#: caractères sont lus ; 50 234 sont déposés dans un fichier, le modèle n'en
#: voit qu'un aperçu de 2 Ko ; dès 53 624, refus (« exceeds maximum allowed
#: tokens »). Sans outil de fichiers, le modèle ne lit ni l'un ni l'autre.
TAILLE_MAX = 48_000

#: Erreurs attendues, rendues comme `juris.py --json` les écrit : base absente,
#: filtre non servi, requête vide, index absent. Jamais de réponse partielle.
ERREURS_ATTENDUES = (ValueError, FileNotFoundError, PermissionError, fts.IndexAbsent,
                     sqlite3.OperationalError)


# -- arguments ------------------------------------------------------------------


class _Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


_DATE = "date des faits, AAAA-MM-JJ"
_IDCC = ("IDCC de la convention collective (KALI), p. ex. « 1090 ». Absent : toutes les "
         "conventions et les accords hors convention mêlés")
_CODE = ("code de la loi (LEGI), identifiant LEGITEXT… : LEGITEXT000006072050 pour le Code "
         "du travail (ancien code compris), LEGITEXT000006073189 pour le Code de la sécurité "
         "sociale, LEGITEXT000006074069 pour le Code de l'action sociale et des familles. "
         "Exclusif d'idcc ; le numéro s'écrit « L1234-9 »")
_ATT = ("avec idcc (défaut true) : lister aussi les articles dont le texte figure dans le "
        "conteneur de la convention sans qu'ils la désignent (accord commun à plusieurs "
        "conventions…), chacun avec son `rattachement` (texte_attache) ; false : son propre "
        "IDCC seulement")
_NUM = ("numéro de l'article tel que la source l'écrit (« 1 », « 5.2 »). Une même clé "
        "(idcc, num) désigne souvent plusieurs articles différents")
_OPP = ("employeur non adhérent à une organisation signataire : ne retenir que l'opposable à "
        "toute la branche (extension datée, publiée avant la date). Le décompte range alors "
        "chaque article en vigueur en retenu, écarté pour raison connue ou non déterminable")
_HER = ("avec opposable_branche : retenir aussi l'extension héritée du texte parent "
        "(décision 0004), non déterminable par défaut")
_LIM = "rédactions listées au plus ; coupe la liste, jamais le décompte"
_TXT = "joindre le texte intégral de chaque rédaction (sortie bien plus lourde)"
_COURT = ("vue courte (défaut) : listes sans provenance, parents ni citation ; lire_article "
          "les rend pour chaque rédaction citée")
_FAIT = ("fait générateur, distinct de date (fiscal surtout) : « nature:AAAA-MM-JJ », nature "
         "exercice_clos, exercice_ouvert, imposition, operation, contrat ; « imposition:2020 » "
         "pour une année ; « exercice:OUVERTURE/CLÔTURE ». Chaque rédaction listée porte alors "
         "`au_fait` : la rédaction de sa chronique qui s'applique à ce fait (par son NOTA, sinon "
         "en vigueur à la date du fait), ou non déterminable avec son motif")


class ArgsNorme(_Arguments):
    date: dt.date = Field(description=_DATE)
    idcc: Optional[str] = Field(default=None, description=_IDCC)
    code: Optional[str] = Field(default=None, description=_CODE)
    num: Optional[str] = Field(default=None, description=_NUM)
    contient: Optional[str] = Field(
        default=None, description="sous-chaîne du texte (LIKE) ; pour un sujet, préférer rechercher")
    opposable_branche: bool = Field(default=False, description=_OPP)
    inclut_extension_heritee: bool = Field(default=False, description=_HER)
    textes_attaches: bool = Field(default=True, description=_ATT)
    limite: int = Field(default=20, ge=1, le=LIMITE_MAX, description=_LIM)
    texte: bool = Field(default=False, description=_TXT)
    court: bool = Field(default=True, description=_COURT)
    # 1.2 (DATA-16, décision 0025)
    fait_generateur: Optional[str] = Field(
        default=None, pattern=r"^[a-z_]+:\d{4}(?:-\d{2}-\d{2}(?:/\d{4}-\d{2}-\d{2})?)?$",
        description=_FAIT)


class ArgsRecherche(_Arguments):
    requete: str = Field(
        min_length=1,
        description="mots, tous requis ; \"expression exacte\", préfixe* (licenci*), OU en "
                    "capitales. Accents et casse indifférents ; ni pluriel ni synonyme")
    date: dt.date = Field(description=_DATE)
    idcc: Optional[str] = Field(default=None, description=_IDCC)
    code: Optional[str] = Field(default=None, description=_CODE)
    num: Optional[str] = Field(default=None, description=_NUM)
    champ: Optional[Literal["texte", "titres"]] = Field(
        default=None, description="une colonne seulement : « titres » (convention › texte › "
                                  "section, titre de l'article) ou « texte » (corps)")
    opposable_branche: bool = Field(default=False, description=_OPP)
    inclut_extension_heritee: bool = Field(default=False, description=_HER)
    textes_attaches: bool = Field(default=True, description=_ATT)
    limite: int = Field(default=10, ge=1, le=LIMITE_MAX, description=_LIM)
    texte: bool = Field(default=False, description=_TXT)
    court: bool = Field(default=True, description=_COURT)


class ArgsHistorique(_Arguments):
    node_id: Optional[str] = Field(
        default=None, description="une rédaction (kali_arti:KALIARTI… ou KALIARTI…) : sa "
                                  "chronique seule, le plus sûr")
    idcc: Optional[str] = Field(default=None, description=_IDCC)
    num: Optional[str] = Field(default=None, description=_NUM + " ; avec idcc, à défaut de node_id")
    code: Optional[str] = Field(default=None, description=_CODE)
    date: Optional[dt.date] = Field(
        default=None, description="qualifier chaque rédaction à cette date (vigueur, opposabilité)")
    max_chroniques: int = Field(default=4, ge=1, le=50,
                                description="chroniques listées sous une clé (idcc, num)")
    textes_attaches: bool = Field(default=True, description=_ATT)
    court: bool = Field(default=True, description=_COURT)


class ArgsLire(_Arguments):
    node_id: str = Field(min_length=1,
                         description="identifiant de la rédaction, kali_arti:KALIARTI… ou KALIARTI…")
    date: Optional[dt.date] = Field(
        default=None, description="qualifier la rédaction et sa chronique à cette date")


_IDCC_ART = "IDCC de la convention collective (KALI), p. ex. « 3043 » ; requis"
_MAT = ("matière, l'un de matiere ou article : clé à la date (« L2253-1:7 », le 7° de "
        "L. 2253-1 ; les clés se lisent par regime_articulation) ou thème stable "
        "(« cdd_ctt », « salaires_minima », « duree_du_travail »…)")
_ART = ("article de code dont on cherche la matière et la branche, l'un de matiere ou "
        "article : « L3121-44 » (Code du travail par défaut)")
_CODE_ART = ("avec article, s'il n'est pas du Code du travail : LEGITEXT000006073189 pour le "
             "Code de la sécurité sociale (L912-1)")
_LIM_ART = ("articles listés au plus dans branche, autant dans clauses_d_articulation, autant "
            "sous l'ensemble de accords_ti ; coupe les listes, jamais le décompte")
_COURT_ART = ("vue courte (défaut) : régime sans ses blocs (regime_articulation les rend), "
              "provenance omise des listes (lire_article la rend), accords hors convention "
              "sans article rattaché omis (comptés)")


_SIRET_ART = ("niveau entreprise, facultatif : SIRET d'un employeur (14 chiffres) ; la chaîne "
              "liste alors ses accords d'entreprise conclus à la date dont un thème déclaré se "
              "rapporte à la matière (`entreprise`), un indice ; exclusif de siren")
_SIREN_ART = "niveau entreprise, facultatif : SIREN (9 chiffres), tous les établissements"


class ArgsRegime(_Arguments):
    date: dt.date = Field(description=_DATE)


class ArgsArticulation(_Arguments):
    date: dt.date = Field(description=_DATE)
    idcc: str = Field(min_length=1, description=_IDCC_ART)
    matiere: Optional[str] = Field(default=None, description=_MAT)
    article: Optional[str] = Field(default=None, description=_ART)
    code: Optional[str] = Field(default=None, description=_CODE_ART)
    textes_attaches: bool = Field(default=True, description=_ATT)
    limite: int = Field(default=LIMITE_ARTICULATION, ge=1, le=LIMITE_MAX, description=_LIM_ART)
    court: bool = Field(default=True, description=_COURT_ART)
    # 1.3 (ACCES-05) : niveau entreprise, sur une base avec ACCO.
    siret: Optional[str] = Field(default=None, pattern=r"^\d{14}$", description=_SIRET_ART)
    siren: Optional[str] = Field(default=None, pattern=r"^\d{9}$", description=_SIREN_ART)


_SIRET = ("SIRET de l'établissement de dépôt, 14 chiffres ; l'un de siret ou siren. Un "
          "accord d'entreprise peut être déposé sous le SIRET d'un autre établissement (le "
          "siège) : siren pour tous les établissements")
_SIREN = "SIREN de l'entreprise, 9 chiffres : accords de tous ses établissements"
_THEME = ("code de thème ACCO (« 041 »…) ; les codes et libellés figurent dans chaque accord "
          "rendu (`themes`)")
_LIM_ACCO = ("accords listés au plus, les plus récemment signés d'abord ; coupe la liste, "
             "jamais le décompte")


class ArgsAccords(_Arguments):
    date: dt.date = Field(description=_DATE)
    siret: Optional[str] = Field(default=None, pattern=r"^\d{14}$", description=_SIRET)
    siren: Optional[str] = Field(default=None, pattern=r"^\d{9}$", description=_SIREN)
    theme: Optional[str] = Field(default=None, description=_THEME)
    limite: int = Field(default=LIMITE_ACCORDS_OUTIL, ge=1, le=LIMITE_MAX, description=_LIM_ACCO)


class ArgsEtat(_Arguments):
    date: Optional[dt.date] = Field(
        default=None, description="date du décompte de toute la base ; défaut : date de la "
                                  "dernière archive")


# -- sortie ajoutée -------------------------------------------------------------


class EtatDeLaBase(EtatBase):
    """`etat_de_la_base` par MCP : `EtatBase` (`juris.py stats --json`), plus le
    décompte de toute la base à une date, sans filtre, en mode opposable à
    toute la branche (le seul qui range chaque article en vigueur)."""

    decompte: Decompte
    avertissements: list[str] = Field(default_factory=list)


def _date_archive(etat: EtatBase) -> Optional[dt.date]:
    s = etat.base.date_derniere_archive
    try:
        return dt.date.fromisoformat(s[:10]) if s else None
    except ValueError:
        return None


# -- appels ---------------------------------------------------------------------


def _norme(lec: Lecture, a: ArgsNorme) -> ReponseNorme:
    return lec.norme_a_date(a.date, **a.model_dump(exclude={"date", "court"}))


def _non_determinables(lec: Lecture, a: ArgsNorme) -> ReponseNorme:
    return lec.non_determinables(a.date, **a.model_dump(exclude={"date", "court"}))


def _rechercher(lec: Lecture, a: ArgsRecherche) -> ReponseRecherche:
    return lec.rechercher(a.requete, a.date, **a.model_dump(exclude={"requete", "date", "court"}))


def _historique(lec: Lecture, a: ArgsHistorique) -> ReponseHistorique:
    return lec.historique_article(at=a.date, **a.model_dump(exclude={"date", "court"}))


def _lire(lec: Lecture, a: ArgsLire) -> ReponseArticle:
    return lec.lire_article(a.node_id, at=a.date)


def _regime(lec: Lecture, a: ArgsRegime) -> ReponseRegime:
    return lec.regime_articulation(a.date)


def _articulation(lec: Lecture, a: ArgsArticulation) -> Chaine:
    return lec.articulation(a.date, **a.model_dump(exclude={"date", "court"}))


def _accords(lec: Lecture, a: ArgsAccords) -> ReponseAccords:
    return lec.accords_entreprise(a.date, **a.model_dump(exclude={"date"}))


def _etat(lec: Lecture, a: ArgsEtat) -> EtatDeLaBase:
    etat = lec.etat_de_la_base()
    quand = a.date or _date_archive(etat)
    if quand is None:
        raise ValueError("date requise : la base ne date pas sa dernière archive")
    # `limite=0` : aucune rédaction listée, le décompte seul (1 à 3 s sur le fonds).
    d = lec.norme_a_date(quand, opposable_branche=True, limite=0).decompte
    # Depuis le contrat 1.1 (ACCES-03), `EtatBase` porte déjà un décompte, à la
    # date de la dernière archive ; l'outil le remplace par celui de la date
    # demandée.
    champs = etat.model_dump(exclude={"decompte", "avertissements"})
    return EtatDeLaBase(
        **champs, decompte=d,
        avertissements=[
            f"décompte de toute la base au {quand}, sans filtre, en mode opposable à toute la "
            "branche : un ordre de grandeur de ce que la base ne tranche pas ; chaque question "
            "filtrée a le sien"])


# -- registre -------------------------------------------------------------------


@dataclass(frozen=True)
class Outil:
    nom: str
    titre: str
    description: str
    arguments: type[_Arguments]
    sortie: type[BaseModel]
    appel: Callable[[Lecture, BaseModel], BaseModel]
    #: méthode de `Lecture` appelée : le nom de l'outil, sauf `articulation_a_date`
    methode: Optional[str] = None
    #: sérialisation de la réponse (celle de la ligne de commande) ; défaut : `serialiser`
    serialiseur: Optional[Callable[..., str]] = None
    #: schéma de sortie ; défaut : `schema_sortie`
    schema: Optional[Callable[[type[BaseModel]], dict]] = None

    @property
    def methode_de_lecture(self) -> str:
        return self.methode or self.nom


_COMMUN = (" La réponse porte toujours `decompte` (en vigueur, retenus, écartés pour raison "
           "connue, non déterminables par motif) et `avertissements` : les restituer.")

OUTILS: dict[str, Outil] = {o.nom: o for o in (
    Outil(
        "norme_a_date", "Norme à une date",
        "Rédactions d'articles en vigueur à une date ou, avec opposable_branche, opposables à "
        "toute la branche (employeur non adhérent). Pour un article désigné (idcc et num ; "
        "code et num pour un article de code). "
        "La base décide ; chaque rédaction porte son intervalle de validité, sa qualification "
        "à la date (`a_la_date`) et sa section (`chemin`). Plusieurs chroniques sous une même "
        "clé : les départager par le texte ou la section, jamais au hasard. Avec "
        "fait_generateur (un exercice, une imposition, une opération datés), chaque rédaction "
        "porte `au_fait` : celle de sa chronique que le NOTA rattache à ce fait, à restituer "
        "avec sa règle et son motif. Une rédaction de code en vigueur dont le NOTA fixe une date "
        "d'application postérieure porte `a_la_date.pas_encore_applicable` et un avertissement "
        "« en vigueur, pas encore applicable » : elle reste la rédaction en vigueur, le dire avec "
        "la phrase citée ; sans lui, rien n'est dit de son application." + _COMMUN
        + " Équivaut à `juris.py pit --json --court`.",
        ArgsNorme, ReponseNorme, _norme),
    Outil(
        "non_determinables", "Non déterminables à une date",
        "Même question que norme_a_date, réponse centrée sur ce que la base ne peut pas "
        "trancher : `non_determinables` (chaque rédaction avec son `motif`), `articles` vide."
        + _COMMUN,
        ArgsNorme, ReponseNorme, _non_determinables),
    Outil(
        "rechercher", "Recherche plein texte après les filtres",
        "Trouver un article par son sujet quand son numéro est inconnu : plein texte (FTS5, "
        "classement BM25) appliqué APRÈS les filtres exacts (date, idcc, num, opposabilité). "
        "`entonnoir` dit combien de rédactions chaque filtre a retirées. Zéro résultat : "
        "élargir (moins de mots, préfixe*, OU, champ « titres ») avant de conclure qu'il n'y a "
        "rien. Erreur IndexAbsent si la base n'a pas d'index." + _COMMUN
        + " Équivaut à `juris.py recherche --json --court`.",
        ArgsRecherche, ReponseRecherche, _rechercher),
    Outil(
        "historique_article", "Historique d'un article",
        "Rédactions successives : la chronique d'une rédaction (node_id, le plus sûr), ou "
        "toutes celles qu'une clé (idcc et num) regroupe, souvent plusieurs articles "
        "différents. `ecarts` (trous, chevauchements) et `decompte` (bornes absentes) disent "
        "où la vigueur est indécidable. Équivaut à `juris.py timeline --json --court`.",
        ArgsHistorique, ReponseHistorique, _historique),
    Outil(
        "lire_article", "Lire une rédaction",
        "Une rédaction par son identifiant : texte intégral, intervalle, extension, "
        "provenance complète (archive DILA, fichier, SHA-256), anomalies de la source, et sa "
        "chronique ; avec date, sa qualification à cette date. À appeler pour chaque rédaction "
        "citée. Équivaut à `juris.py lire --json`.",
        ArgsLire, ReponseArticle, _lire),
    Outil(
        "etat_de_la_base", "État de la base",
        "Dernière archive (la base dit le droit à cette date), statistiques, index plein texte, "
        "et décompte de toute la base à une date. Lent (environ 15 s) et inutile en routine : "
        "chaque réponse porte déjà `base`.",
        ArgsEtat, EtatDeLaBase, _etat),
    Outil(
        "regime_articulation", "Articulation loi, branche, entreprise : le régime à une date",
        "Articles du Code du travail qui fixent l'articulation des niveaux, en vigueur à une "
        "date : L. 2253-1 (matières où la convention de branche prévaut), L. 2253-2 (où elle "
        "peut se réserver la primauté), L. 2253-3 (ailleurs, l'accord d'entreprise) depuis le "
        "24 septembre 2017 ; avant, l'ancien L. 132-23 puis L. 2253-3 (matières où l'accord "
        "d'entreprise ne peut déroger), et aucune liste avant le 5 mai 2004. Chaque bloc porte "
        "sa clause citée (qui fait foi) et une étiquette de lecture `regle` ; chaque matière, "
        "sa clé (« L2253-1:6 »), son thème, son libellé, les articles qu'elle cite lus à la "
        "date. `limites` (dispositions transitoires hors base, NOTA non ingéré) : à restituer. "
        "Sert aussi à connaître les clés avant articulation_a_date. Équivaut à `juris.py "
        "articulation regime --json`.",
        ArgsRegime, ReponseRegime, _regime, serialiseur=serialiser_articulation,
        schema=schema_sortie_court),
    Outil(
        "articulation_a_date", "Articulation loi, branche, entreprise : la chaîne à une date",
        "Pour une convention (idcc), à une date, et une matière (clé ou thème) ou un article de "
        "code : le bloc de la matière et sa clause, les articles de loi en vigueur, les "
        "articles de la convention rattachés à la matière (`branche` : méthode renvoi, ou titre, "
        "un indice ; `niveau`, `territoire`, `rattachement.type` conteneur ou texte_attache), "
        "les clauses où la branche écrit sa primauté (citées, leur effet n'est pas dit), les "
        "accords hors convention liés par brochure (à examiner, jamais présumés applicables). "
        "Restitue ce que le code prévoit et ce que la branche a écrit ; ne dit jamais quelle "
        "norme s'applique à un cas ni si une clause de verrouillage produit effet (accords "
        "d'entreprise hors base, avenant de confirmation de l'art. 16 de l'ordonnance "
        "2017-1385 hors base). Avec siret ou siren, `entreprise` liste les accords d'entreprise "
        "de l'employeur conclus à la date dont un thème déclaré se rapporte à la matière : un "
        "indice, sans leur texte, jamais « en vigueur » ni « applicable ». La réponse porte "
        "`decompte` (rattachés, non déterminables par cause), `avertissements` et `portee` : les "
        "restituer. Équivaut à `juris.py articulation chaine --json --court`.",
        ArgsArticulation, Chaine, _articulation, methode="articulation",
        serialiseur=serialiser_articulation, schema=schema_sortie_court),
    Outil(
        "accords_entreprise", "Accords d'entreprise d'un employeur à une date",
        "Accords d'entreprise (ACCO, métadonnées seules : la base n'a pas leur texte) d'un "
        "employeur, par siret (établissement de dépôt) ou siren (tous ses établissements), "
        "conclus à la date ou avant. Chaque accord porte son `statut` (« conclu le…, effet le…, "
        "fin annoncée le… ou durée indéterminée ; statut actuel non déterminable »), `a_la_date` "
        "(situation dans la période que les métadonnées annoncent, ou non déterminable avec son "
        "motif), ses thèmes, l'IDCC déclaré à la signature et sa provenance. Ne jamais dire "
        "qu'un accord est en vigueur, ni ce qu'il prévoit, ni qu'il s'applique à un salarié ou "
        "l'emporte sur la branche : la source ne publie ni état, ni dénonciation, ni révision, "
        "ni texte en base. L'absence d'un accord ne prouve pas qu'il n'existe pas (fonds depuis "
        "le 1er septembre 2017, diffusion différée, dépôt sous un autre SIRET). Un avenant est "
        "rattaché à son accord par les dates de son titre : un indice. Un accord ne se lit pas "
        "par lire_article. La réponse porte toujours `decompte` (accords de l'employeur, "
        "signés après la date, retenus, par situation, non déterminables par motif) et "
        "`avertissements` : les restituer. Équivaut à `juris.py accords --json`.",
        ArgsAccords, ReponseAccords, _accords),
)}

ANNOTATIONS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
               "openWorldHint": False}


# -- schémas --------------------------------------------------------------------


def _epurer(s):
    """Schéma d'entrée compact, lu par le modèle à chaque tour : sans titres, et
    `Optional[X] = None` écrit `X` (l'argument absent vaut `None`)."""
    if isinstance(s, list):
        return [_epurer(x) for x in s]
    if not isinstance(s, dict):
        return s
    s = {k: (v if k == "properties" else _epurer(v)) for k, v in s.items() if k != "title"}
    if "properties" in s:
        s["properties"] = {k: _epurer(v) for k, v in s["properties"].items()}
    alt = s.get("anyOf")
    if alt and len(alt) == 2 and {"type": "null"} in alt and "default" in s and s["default"] is None:
        autre = next(x for x in alt if x != {"type": "null"})
        s = {**autre, **{k: v for k, v in s.items() if k not in ("anyOf", "default")}}
    return s


def schema_entree(model: type[BaseModel]) -> dict:
    return _epurer(model.model_json_schema())


def schema_sortie(model: type[BaseModel]) -> dict:
    """Schéma de la sortie ; dans la vue courte, les champs `EXCLU_COURT` d'une
    rédaction manquent : ils n'y sont donc pas requis."""
    s = model.model_json_schema(mode="serialization")
    defs = s.get("$defs", {})
    red = defs.get("Redaction")
    if red:
        red["required"] = [k for k in red.get("required", []) if k not in EXCLU_COURT]
    # 1.3 (DATA-16) : `au_fait` allégé en vue courte (`sorties._au_fait_court`).
    for nom, garde in (("ApplicationAuFait", None), ("Relation", REGLE_COURTE), ("Etape", ("node_id", "statut"))):
        d = defs.get(nom)
        if d and "required" in d:
            d["required"] = [k for k in d["required"] if (garde is None and k != "fait")
                             or (garde is not None and k in garde)]
    # 1.5 (DATA-22) : `pas_encore_applicable` réduit en vue courte (`sorties._pas_encore_court`).
    d = defs.get("PasEncoreApplicable")
    if d and "required" in d:
        d["required"] = [k for k in d["required"] if k in PAS_ENCORE_COURT]
    return s


def descripteurs() -> list[dict]:
    """La liste que rend `tools/list`."""
    return [{"name": o.nom, "title": o.titre, "description": o.description,
             "inputSchema": schema_entree(o.arguments),
             "outputSchema": (o.schema or schema_sortie)(o.sortie),
             "annotations": {"title": o.titre, **ANNOTATIONS}}
            for o in OUTILS.values()]


# -- service --------------------------------------------------------------------


class OutilInconnu(KeyError):
    pass


@dataclass(frozen=True)
class Resultat:
    """Ce que rend un outil : le JSON (texte), sa structure, et s'il s'agit d'une erreur."""

    texte: str
    structure: Optional[dict]
    erreur: bool


def _erreur(message: str, type_: str, **extra) -> Resultat:
    data = {"erreur": message, "type": type_, **extra}
    return Resultat(json.dumps(data, ensure_ascii=False), None, True)


class Service:
    """Les outils sur une base. Elle s'ouvre à la première question, en lecture
    seule (`Lecture`), et reste ouverte ; une base absente se retente à chaque
    appel et rend, d'ici là, une erreur d'outil."""

    def __init__(self, db: Path | str, *, taille_max: int = TAILLE_MAX) -> None:
        self.db = Path(db)
        self.taille_max = taille_max
        self._lec: Optional[Lecture] = None

    def _lecture(self) -> Lecture:
        if self._lec is None:
            self._lec = Lecture(self.db)
        return self._lec

    def close(self) -> None:
        if self._lec is not None:
            self._lec.close()
            self._lec = None

    def appeler(self, nom: str, arguments: Optional[dict]) -> Resultat:
        outil = OUTILS.get(nom)
        if outil is None:
            raise OutilInconnu(nom)
        t0 = time.perf_counter()
        try:
            a = outil.arguments.model_validate(arguments or {})
        except ValidationError as e:
            detail = " ; ".join(f"{'.'.join(map(str, x['loc'])) or 'arguments'} : {x['msg']}"
                                for x in e.errors())
            r = _erreur(f"arguments invalides : {detail}", "ArgumentsInvalides")
        else:
            try:
                rep = outil.appel(self._lecture(), a)
            except ERREURS_ATTENDUES as e:
                r = _erreur(str(e), type(e).__name__)
            except Exception as e:  # un défaut du code ne doit pas tuer le serveur
                log.exception("outil %s", nom)
                r = _erreur(f"erreur interne : {e}", type(e).__name__)
            else:
                r = self._rendre(rep, court=getattr(a, "court", False),
                                 serialiseur=outil.serialiseur or serialiser)
        log.info("%s %.2f s %.1f Ko%s", nom, time.perf_counter() - t0, len(r.texte) / 1024,
                 " erreur" if r.erreur else "")
        return r

    def _rendre(self, rep: BaseModel, *, court: bool,
                serialiseur: Callable[..., str] = serialiser) -> Resultat:
        texte = serialiseur(rep, court=court)
        structure = json.loads(texte)
        taille = len(json.dumps(structure, ensure_ascii=False, separators=(",", ":")))
        if taille <= self.taille_max:
            return Resultat(texte, structure, False)
        # Trop long pour le client : une erreur qui dit comment resserrer, et
        # le décompte, plutôt qu'une réponse tronquée ou déposée hors de vue.
        decompte = getattr(rep, "decompte", None)
        return _erreur(
            f"réponse de {taille} caractères, au-delà de {self.taille_max} : resserrer "
            "(limite plus basse, court=true, sans texte, filtres idcc/num, ou rechercher ; "
            "pour l'articulation, une matière plutôt qu'un thème), puis lire_article pour "
            "chaque rédaction citée",
            "ReponseTropLongue",
            decompte=decompte.model_dump(mode="json") if decompte is not None else None)
