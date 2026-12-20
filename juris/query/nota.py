"""Le `NOTA` des rédactions LEGI : lecture en base, et dates d'application lues (DATA-13).

Le `NOTA` d'un article de code est une note de l'éditeur. Elle recopie, le
plus souvent, la disposition transitoire ou d'entrée en vigueur d'un autre
texte : « Conformément au IV de l'article 16 de l'ordonnance n° 2017-1385 du
22 septembre 2017, […] les clauses des accords de branche […] cessent de
produire leurs effets vis-à-vis des accords d'entreprise à compter du
1er janvier 2018. » C'est là que la source écrit une date d'application que
`DATE_DEBUT` ne porte pas : la rédaction de L. 2253-3 est en vigueur depuis
le 22 décembre 2017, la règle qu'elle pose s'applique aux clauses de branche
depuis le 1er janvier 2018. **En vigueur n'est pas applicable.**

L'étage 1 LEGI garde le `NOTA` sur la rédaction (`nodes.nota`, même fichier
que `provenance`). Ce module le lit, et y reconnaît par une grammaire
déterministe les formes de date d'application, **sans les appliquer** : la
vigueur d'une rédaction reste celle de la source (`valid_start`,
`valid_end`). Ce que la grammaire couvre et ce qu'elle manque, par cause, est
mesuré par `mesure()` (§2.7 ter de `docs/02`), comme l'extension au §2.2.

Les formes (`Forme`) :

* `date` : la disposition s'applique, entre en vigueur ou prend effet à une
  date écrite (« entrent en vigueur le 1er janvier 2024 », « à compter du… ») ;
  une abrogation datée (« sont abrogées, à compter du… ») y est une borne de
  fin ;
* `faits` : elle s'applique à des faits datés, pas à une date de question
  (« aux contrats conclus à compter du… », « aux périodes courant à compter
  du… », « pour les décès intervenus à compter du… », « aux contrats en
  cours ») ; une année seule est lue dans `annee` ;
* `decret` : à une date fixée par décret, ou avec un texte à venir, souvent
  bornée (« et au plus tard le 1er mars 2008 ») ;
* `publication` : relative à la publication du texte source (« le lendemain
  de sa publication », « le premier jour du sixième mois qui suit… ») ; la
  base n'a pas le Journal officiel, la date n'est pas calculée ;
* `maintien` : l'ancienne règle demeure applicable à une population ou
  jusqu'à une date (« demeurent régis… », « continuent de produire effet si
  un avenant confirme, avant le 1er janvier 2019… ») ;
* `evenement` : un fait non daté (« à la rentrée scolaire 2020 », « à
  compter du prochain renouvellement de la commission ») ;
* `renvoi` : le `NOTA` renvoie à une autre disposition pour les conditions
  d'application, sans les dire (« dans les conditions prévues au III de ce
  même article », « … art. 36 : date d'application »).

Une date lue l'est avec sa borne (`debut`, `au_plus_tard`, `fin`) ; la date
du texte source (« n° 2017-1385 du 22 septembre 2017 ») n'en est pas une, ni
le délai d'une démarche sans verbe d'application (« peut déclarer… au plus
tard le 28 février 2019 »).

Lecture en base : `nota_de(db, node_id)`, qui distingue une rédaction sans
`NOTA` (`sans_nota`) d'une base qui ne l'a pas lu (`non_lu`). Ligne de
commande : `python -m juris.query.nota --db B {lire,mesure,echantillon,avertissement}`
(`avertissement` : « en vigueur, pas encore applicable » à une date, DATA-22).
"""
from __future__ import annotations

import argparse
import collections
import datetime as _dt
import json
import random
import re
import sqlite3
import sys
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from ..cookbook.stages.stage2_extension import MOIS
from ..schemas.common import Provenance

#: Où la source porte le `NOTA`, dans le fichier de la rédaction.
ELEMENT = "NOTA/CONTENU"

#: Les codes du périmètre `legi_social_v1` (décision 0016), pour la mesure.
CODES = {
    "LEGITEXT000006072050": "Code du travail",
    "LEGITEXT000006073189": "Code de la sécurité sociale",
    "LEGITEXT000006074069": "Code de l'action sociale et des familles",
}


class Forme(str, Enum):
    """Forme de date d'application que porte un `NOTA` (docstring du module)."""

    DATE = "date"
    FAITS = "faits"
    DECRET = "decret"
    PUBLICATION = "publication"
    MAINTIEN = "maintien"
    EVENEMENT = "evenement"
    RENVOI = "renvoi"


Borne = Literal["debut", "au_plus_tard", "fin"]


class _Modele(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FormeLue(_Modele):
    """Une forme de date d'application, lue dans le `NOTA` par la grammaire."""

    forme: Forme
    # `_dt.date` : le champ `date` masquerait le type dans le corps de la classe.
    date: Optional[_dt.date] = Field(
        default=None, description="date écrite pour cette forme ; None : la forme n'en porte "
                                  "pas (décret à venir, publication, renvoi), ou elle est partielle")
    borne: Optional[Borne] = Field(
        default=None, description="debut : à compter de, le, au ; au_plus_tard : au plus tard "
                                  "le ; fin : avant le, jusqu'au, antérieurement au")
    annee: Optional[int] = Field(
        default=None, description="année seule, sans jour ni mois (« au titre de l'année "
                                  "2006 ») : la forme est lue, pas sa date")
    objet: Optional[str] = Field(
        default=None, description="les faits que vise une forme `faits` (« contrats souscrits "
                                  "ou renouvelés »), tels qu'écrits")
    source: Optional[str] = Field(
        default=None, description="la disposition que le NOTA cite, telle qu'écrite (« au IV de "
                                  "l'article 16 de l'ordonnance n° 2017-1385 du 22 septembre 2017 »)")
    debut: int = Field(ge=0, description="début de la phrase lue, en caractères dans le NOTA")
    fin: int = Field(ge=0, description="fin de la phrase lue")
    extrait: str = Field(description="la phrase lue, telle qu'écrite : ce qui rend la lecture "
                                     "vérifiable sans relancer la grammaire")


Statut = Literal["lu", "sans_nota", "non_lu", "absent"]

#: Date d'application lue et intervalle de vigueur : le même jour que le
#: début ; dans l'intervalle, après le début (`differee`) ; à sa fin (le NOTA
#: de l'ancien code dit la date du nouveau) ; après sa fin ; avant son début
#: (un NOTA recopié d'une rédaction antérieure, ou une portée partielle).
Rapport = Literal["meme_jour", "differee", "fin_de_vigueur", "apres_la_fin", "anterieure"]


def rapport(app: Optional[date], debut: Optional[date], fin: Optional[date]) -> Optional[Rapport]:
    """Où tombe la date d'application `app` par rapport à `[debut, fin[` ?"""
    if app is None or debut is None:
        return None
    if app == debut:
        return "meme_jour"
    if app < debut:
        return "anterieure"
    if fin is not None and app == fin:
        return "fin_de_vigueur"
    if fin is not None and app > fin:
        return "apres_la_fin"
    return "differee"


class Nota(_Modele):
    """Le `NOTA` d'une rédaction, tel qu'en base, et ce que la grammaire y lit."""

    node_id: str
    statut: Statut = Field(
        description="lu : la base porte un NOTA ; sans_nota : lu, la rédaction n'en a pas ; "
                    "non_lu : la base ne l'a pas lu (KALI, subdivision, LEGI rejoué avant "
                    "DATA-13 : `build --fond legi --force`) ; absent : nœud absent de la base")
    num: Optional[str] = None
    code: Optional[str] = None
    en_vigueur_du: Optional[date] = Field(default=None, description="`valid_start` de la rédaction")
    en_vigueur_au: Optional[date] = Field(default=None, description="`valid_end` de la rédaction")
    texte: Optional[str] = Field(default=None, description="le NOTA, normalisé comme `text`")
    element: str = ELEMENT
    provenance: Optional[Provenance] = Field(
        default=None, description="fichier de la rédaction : le NOTA en fait partie")
    formes: list[FormeLue] = Field(default_factory=list)
    date_application: Optional[date] = Field(
        default=None, description="date d'application lue : la date de début unique des formes "
                                  "`date` et `faits` ; None si aucune, ou si elles en donnent "
                                  "plusieurs (`dates_de_debut`) : la lecture ne tranche pas")
    dates_de_debut: list[date] = Field(
        default_factory=list, description="dates de début distinctes des formes `date` et `faits`")

    @property
    def rapport_a_la_vigueur(self) -> Optional[Rapport]:
        """La date d'application lue, rapportée à l'intervalle de vigueur (`rapport`)."""
        return rapport(self.date_application, self.en_vigueur_du, self.en_vigueur_au)

    @property
    def application_differee(self) -> Optional[bool]:
        """La rédaction est-elle en vigueur avant de s'appliquer, d'après son NOTA ?

        Vrai quand la date d'application lue tombe dans l'intervalle de
        vigueur, après son début : en vigueur n'est pas applicable, et c'est le
        NOTA seul qui le dit (L. 2253-3, rédaction du 22 décembre 2017 :
        appliquée aux clauses de branche le 1er janvier 2018). None quand l'une
        des dates manque."""
        r = self.rapport_a_la_vigueur
        return None if r is None else r == "differee"


# ---------------------------------------------------------------------------
# Grammaire
# ---------------------------------------------------------------------------

#: Mois écrits en entier ; les abréviations de `MOIS` (« nov », « déc. »)
#: n'apparaissent pas dans les NOTA, et « mai » n'en est pas une.
_MOIS_ALT = ("janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|"
             "octobre|novembre|décembre|decembre")
#: Date écrite en lettres : « 1er janvier 2018 », « 1 er mars 2008 », « 14 mai 2022 ».
_DATE = rf"\b(?P<j>\d{{1,2}}|premier)\s*(?:er|ER)?\s+(?P<m>{_MOIS_ALT})\s+(?P<a>\d{{4}})\b"
RE_DATE = re.compile(_DATE, re.I)

#: Ce qui précède une date et dit sa borne. L'ordre compte : « au plus tard
#: le » avant « le ». Une date qu'aucune préposition ne qualifie (« n° 2017-1385
#: du 22 septembre 2017 ») est la date d'un texte, pas une date d'application.
#: « Au plus tard » se lit aussi entre virgules (« et, au plus tard, le 1er
#: janvier 2016 », « (au plus tard, au 1er octobre 2015) ») et avant « du »,
#: ellipse de « à compter du » (« à compter d'une date fixée par décret, et au
#: plus tard du 1er janvier 2027 ») : DATA-23, §2.7 ter de `docs/02`.
_PREPOSITIONS: list[tuple[re.Pattern, Borne]] = [
    (re.compile(r"au\s+plus\s+tard(?:\s*,\s*|\s+)(?:qu['’]\s*)?"
                r"(?:le|au|du|à\s+compter\s+du|jusqu['’]au)\s*$", re.I),
     "au_plus_tard"),
    (re.compile(r"(?:avant\s+le|antérieurement\s+au|jusqu['’]au|jusqu['’]à\s+la\s+date\s+du|"
                r"\bet\s+le|au\s+plus\s+tard\s+jusqu['’]au)\s*$", re.I), "fin"),
    (re.compile(r"(?:à\s+compter\s+du|à\s+partir\s+du|à\s+dater\s+du|dès\s+le|depuis\s+le|"
                r"après\s+le|postérieurement\s+au|en\s+cours\s+au|à\s+la\s+date\s+du|"
                r"\bentre\s+le)\s*$", re.I), "debut"),
]
#: Verbe d'application : « le » et « au » ne qualifient une date qu'après lui
#: (« entrent en vigueur le… », « a fixé cette date au… »).
_VERBE = (r"(?:entr\w*\s+en\s+vigueur|(?:est|sont|sera|seront)\s+en\s+vigueur|"
          r"prend\w*\s+effet|pris\s+effet|s['’]appliqu\w*|"
          r"applicables?|appliqu\w+|produi\w+\s+(?:leurs?\s+|ses\s+|son\s+)?effets?|"
          r"fix\w*\s+(?:la|cette)\s+date(?:\s+d['’]entrée\s+en\s+vigueur)?|"
          r"cess\w+\s+(?:de\s+produire\s+(?:leurs?\s+|ses\s+)?effets?|d['’]être\s+applicables?|"
          r"de\s+s['’]appliquer))")
RE_VERBE = re.compile(_VERBE, re.I)
RE_ABROGE = re.compile(r"\babrog\w+|\bsupprimée?s?\b", re.I)
_VERBE_LE = re.compile(rf"{_VERBE}(?:[^.;]{{0,120}}?)\s+(?:le|au)\s*$", re.I)

#: Les faits auxquels la disposition s'applique, entre le verbe et la date :
#: « s'appliquent aux contrats souscrits ou renouvelés à compter du… ».
RE_FAITS = re.compile(
    rf"{_VERBE}\s+(?:(?:également|notamment|pour\s+la\s+première\s+fois)\s+)?"
    rf"(?:pour\s+les|pour\s+la|pour\s+l['’]|pour|aux|au\s+calcul\s+des|au|à\s+la|à\s+l['’]|"
    rf"à\s+compter\s+des|à\s+compter\s+de\s+l['’]|à\s+compter\s+de\s+la)(?:\s+|(?<=['’]))"
    rf"(?P<objet>(?!compter\b|partir\b|plus\s+tard\b|date\b|lendemain\b|premier\s+jour\b)"
    rf"[^;:]{{2,220}}?)\s+"
    rf"(?:à\s+compter\s+du|à\s+partir\s+du|après\s+le|postérieurement\s+au|en\s+cours\s+au|"
    rf"(?:dus?|dues?|établie?s?|perçus?|réalisée?s?|versée?s?)?\s*au\s+titre\s+d|"
    rf"de\s+l['’]année|des\s+années|pour\s+l['’]année|en\s+(?=(?:19|20)\d\d))", re.I)

RE_DECRET = re.compile(
    r"date\s+(?:fixée|prévue|déterminée)\s+par\s+(?:un\s+|le\s+|des\s+|l['’])?"
    r"(?:décret|arrêté|ordonnance)|"
    r"(?:à\s+la\s+date|au\s+jour|lors)\s+(?:de\s+(?:la\s+)?publication|d['’]entrée\s+en\s+vigueur|"
    r"de\s+l['’]entrée\s+en\s+vigueur)\s+(?:du|des|de\s+l['’])(?:\s+|(?<=['’]))"
    r"(?:décrets?|arrêtés?|textes?\s+réglementaires?|dispositions\s+réglementaires)|"
    r"en\s+même\s+temps\s+que\s+(?:la\s+partie\s+réglementaire|les?\s+décrets?|l['’]arrêté|"
    r"les\s+dispositions\s+réglementaires)|"
    r"(?:publication|entrée\s+en\s+vigueur)\s+(?:du|des)\s+(?:décrets?|arrêtés?)\s+"
    r"(?:d['’]application|pris\s+pour|prévus?|mentionnés?|nécessaires?|en\s+Conseil)|"
    r"décrets?\s+d['’]application", re.I)

#: Relatif au texte source : sa publication, sa promulgation, son entrée en
#: vigueur. La base n'a pas le Journal officiel : la date n'est pas calculée.
_CE_TEXTE = (r"(?:(?:la\s+)?date\s+(?:de\s+|d['’]))?(?:"
             r"(?:sa|la|leur)\s+(?:publication|promulgation)|(?:son|leur)\s+entrée\s+en\s+vigueur|"
             r"(?:la\s+|l['’])?(?:publication|promulgation|entrée\s+en\s+vigueur)\s+"
             r"(?:de\s+(?:la\s+)?(?:présente|ladite)|du\s+présent|dudit|de\s+cette|de\s+ce|"
             r"de\s+la\s+loi|de\s+l['’]ordonnance|de\s+ladite))")
RE_PUBLICATION = re.compile(
    rf"lendemain\s+(?:de\s+)?(?:{_CE_TEXTE})|"
    rf"premier\s+jour\s+du\s+(?:\w+\s+)?mois\s+(?:qui\s+suit|suivant)|"
    rf"(?:à\s+compter\s+de|à\s+la\s+date\s+de|dès|postérieurement\s+à|antérieurement\s+à|"
    rf"postérieure?s?\s+à|antérieure?s?\s+à|"
    rf"après|avant|suivant|à\s+l['’]issue\s+de|à\s+la\s+date\s+d['’])\s+(?:{_CE_TEXTE})|"
    rf"en\s+vigueur\s+immédiatement|"
    rf"(?:jours?|mois|ans?|année)\s+(?:après|à\s+compter\s+de|suivant|qui\s+suit)\s+(?:{_CE_TEXTE})|"
    rf"(?:jours?|mois|ans?|année)\s+suivant\s+(?:celui|celle)\s+de\s+(?:{_CE_TEXTE})",
    re.I)

RE_MAINTIEN = re.compile(
    r"demeur\w*\s+(?:applicables?|régi\w*|en\s+vigueur|soumis\w*)|"
    r"rest\w*\s+(?:applicables?|régi\w*|en\s+vigueur|soumis\w*)|"
    r"continu\w*\s+(?:à|de)\s+(?:s['’]appliquer|produire|être\s+(?:applicables?|régi\w*|versée?s?))|"
    r"conserv\w*\s+(?:le\s+bénéfice|leurs?\s+droits?)|"
    r"(?:dans\s+(?:leur|sa)\s+rédaction|dispositions)\s+(?:antérieure|en\s+vigueur\s+avant)|"
    r"jusqu['’]à\s+(?:leur\s+terme|l['’]échéance|l['’]expiration)|à\s+titre\s+transitoire|"
    r"transitoirement", re.I)

#: Application liée à un fait non daté, ni décret ni publication : « à la
#: rentrée scolaire 2020 », « à compter du prochain renouvellement de la
#: commission », « à la date d'effet de la convention prévue au XXI ».
RE_EVENEMENT = re.compile(
    rf"{_VERBE}\s+(?:[^.;]{{0,80}}?\s)?(?:à\s+compter|à\s+partir)\s+(?:de\s+la|de\s+l['’]|du|des)(?:\s+|(?<=['’]))"
    rf"(?!\d|premier\s+jour|lendemain)|"
    rf"{_VERBE}\s+(?:[^.;]{{0,80}}?\s)?(?:à\s+la\s+date\s+(?:d['’]\w+|de\s+(?:la|l['’])|où|"
    rf"à\s+laquelle)|lors\s+d[ue]|à\s+la\s+rentrée|au\s+(?:prochain|premier|terme|renouvellement)|"
    rf"à\s+l['’]issue|en\s+même\s+temps|à\s+la\s+même\s+date\s+que|"
    rf"jusqu['’]à\s+(?:la|l['’]|leur|ce\s+qu)|"
    rf"(?:un|deux|trois|six|\d+)\s+(?:ans?|mois|jours?)\s+après)", re.I)

RE_RENVOI = re.compile(
    r"dans\s+les\s+conditions\s+(?:prévues|fixées|définies|mentionnées)\s+(?:à|au|aux|par)|"
    r"à\s+la\s+date\s+(?:mentionnée|prévue|fixée|définie)\s+(?:à|au|aux|par)|"
    r"se\s+reporter\s+(?:à|au|aux)|voir\s+(?:les\s+)?(?:modalités|conditions)|"
    r"selon\s+les\s+modalités\s+(?:prévues|fixées|définies)|"
    r"(?:modalités|conditions|spécificités)\s+d['’]application|"
    r"sous\s+réserve\s+des\s+dispositions|"
    r"\bdates?\s+d['’](?:application|entrée\s+en\s+vigueur|effet)\b|dispositions\s+transitoires|"
    rf"{_VERBE}\s+conformément\s+(?:aux?|à)\s", re.I)

#: Une année seule, après un verbe d'application : « s'appliquent à compter de
#: l'imposition des revenus de l'année 2006 », « au titre de 2015 », « des
#: années 2009 et suivantes ». Ni jour ni mois : `annee`, pas de `date`.
RE_ANNEE = re.compile(
    rf"{_VERBE}[^.;]{{0,160}}?(?:au\s+titre\s+(?:de\s+l['’]année\s+|de\s+|des\s+années\s+|"
    rf"du\s+\w+\s+(?:trimestre|semestre)\s+)|"
    rf"de\s+l['’]année\s+|des\s+années\s+|aux\s+années\s+|pour\s+l['’]année\s+|l['’]année\s+|"
    rf"(?:exercices?|revenus|campagnes?)\s+(?:(?:comptables?|budgétaires?)\s+)?(?:de\s+)?|"
    rf"\ben\s+(?:(?:{_MOIS_ALT})\s+)?)"
    rf"(?P<annee>(?:19|20)\d\d)\b", re.I)

#: La disposition citée en tête : « Conformément au IV de l'article 16 de
#: l'ordonnance n° 2017-1385 du 22 septembre 2017 », « Loi 99-1140
#: 1999-12-29 art. 38 II : », « Ordonnance 2007-329 du 12 mars 2007 art. 14 ».
_TEXTE_SOURCE = (r"(?:loi|ordonnance|décret|arrêté|décision)(?:\s+organique)?\s+"
                 r"(?:n°\s*|n\s*°\s*|no\s+)?\d{2,4}-\d+")
RE_SOURCE = re.compile(
    rf"(?:Conformément\s+(?:aux?\s+dispositions\s+d(?:u|es?)\s+|au\s+|aux\s+|à\s+l['’]|à\s+la\s+)"
    rf"(?P<conf>[^,:;]{{0,160}}?{_TEXTE_SOURCE}[^,:;]{{0,60}}?)(?=\s*[,:;])|"
    rf"(?P<tete>^\W*(?:NOTA\s*:?\s*)?(?:\(\d\)\s*)?{_TEXTE_SOURCE}[^:]{{0,80}}?)\s*:|"
    rf"(?P<sujet>^\W*(?:La|Le|L['’])\s*{_TEXTE_SOURCE}[^,]{{0,60}}?\s(?:dans|en)\s+son\s+"
    rf"article\s+[\w-]+(?:\s+[IVX]+\b)?))",
    re.I | re.M)

#: Faits « en cours » à l'entrée en vigueur du texte source, sans date écrite :
#: « Ces dispositions sont applicables aux contrats en cours. »
RE_EN_COURS = re.compile(
    rf"{_VERBE}\s+(?:(?:également|notamment)\s+)?(?:aux|au|à\s+la|à\s+l['’]|pour\s+les)(?:\s+|(?<=['’]))"
    rf"(?P<objet>[^.;:]{{2,100}}?\s+en\s+cours)\b(?!\s+(?:au|à\s+la\s+date|de\s+validité)\b)",
    re.I)

#: Fin de phrase : un point (ou point-virgule) suivi d'une majuscule, ou un
#: saut de ligne. « L. 2253-3 », « art. 14 » ne coupent pas : un numéro suit
#: le point d'abréviation, pas une majuscule.
_PHRASE = re.compile(r"(?<=[^\s.]{2}[.;])\s+(?=[A-ZÉÈÀÂÎÔÛÇ«(])|\n+")


def _phrases(texte: str) -> Iterable[tuple[int, int]]:
    """Découpe en phrases et paragraphes : (début, fin) dans le texte."""
    d = 0
    for m in _PHRASE.finditer(texte):
        if m.start() > d:
            yield d, m.start()
        d = m.end()
    if d < len(texte):
        yield d, len(texte)


def _mk_date(m: re.Match) -> Optional[date]:
    j = 1 if m["j"].lower() == "premier" else int(m["j"])
    mois = MOIS.get(m["m"].lower())
    try:
        return date(int(m["a"]), mois, j) if mois else None
    except ValueError:
        return None


def _dates(phrase: str) -> list[tuple[date, Borne, int]]:
    """Les dates qualifiées d'une phrase : (date, borne, position)."""
    out = []
    for m in RE_DATE.finditer(phrase):
        d = _mk_date(m)
        if d is None:
            continue
        avant = phrase[max(0, m.start() - 160):m.start()]
        borne: Optional[Borne] = None
        for rx, b in _PREPOSITIONS:
            if rx.search(avant):
                borne = b
                break
        if borne is None and _VERBE_LE.search(avant):
            borne = "debut"
        if borne == "debut" and RE_ABROGE.search(avant[-100:]):
            # « Sont abrogées, à compter du 1er mars 2008, les dispositions… » :
            # la date ouvre l'abrogation, elle ferme la règle.
            borne = "fin"
        if borne is not None:
            out.append((d, borne, m.start()))
    return out


def lire(texte: Optional[str]) -> list[FormeLue]:
    """Les formes de date d'application d'un `NOTA`, phrase par phrase.

    Déterministe : mêmes entrées, mêmes sorties. Une phrase peut porter
    plusieurs formes (« à une date fixée par décret et au plus tard le… » :
    `decret`, borné). Une phrase datée sans verbe ni préposition
    d'application ne rend rien : la date d'un texte n'est pas une date
    d'application. Les formes sans date (`publication`, `evenement`, année
    seule) ne sont lues que si la phrase n'a pas de date qualifiée ; `renvoi`,
    que si rien d'autre n'y est lu.
    """
    if not texte:
        return []
    out: list[FormeLue] = []
    source: Optional[str] = None
    for d, f in _phrases(texte):
        phrase = texte[d:f]
        if d == 0 or texte[d - 1] == "\n":
            source = None          # la source vaut pour son paragraphe
        ms = RE_SOURCE.search(phrase)
        if ms:
            source = " ".join((ms["conf"] or ms["tete"] or ms["sujet"] or "").split()) or source
        extrait = phrase.strip()

        def ajoute(forme: Forme, dt: Optional[date] = None, borne: Optional[Borne] = None,
                   objet: Optional[str] = None, annee: Optional[int] = None) -> None:
            out.append(FormeLue(forme=forme, date=dt, borne=borne, objet=objet, annee=annee,
                                source=source, debut=d, fin=f, extrait=extrait))

        dates = _dates(phrase)
        avec_date = bool(dates)
        lu = False
        if RE_DECRET.search(phrase):
            plafond = [x for x in dates if x[1] == "au_plus_tard"]
            ajoute(Forme.DECRET, plafond[0][0] if plafond else None,
                   "au_plus_tard" if plafond else None)
            dates = [x for x in dates if x[1] != "au_plus_tard"]
            lu = True
        if RE_MAINTIEN.search(phrase):
            fins = [x for x in dates if x[1] == "fin"]
            ajoute(Forme.MAINTIEN, fins[0][0] if fins else None, "fin" if fins else None)
            dates = [x for x in dates if x[1] != "fin"]
            lu = True
        faits = {m.end(): " ".join(m["objet"].split()) for m in RE_FAITS.finditer(phrase)}
        for dt, borne, pos in dates:
            if borne != "debut":
                # Une date de fin, ou un plafond, hors d'un maintien ou d'un décret :
                # « réalisées entre le… et le 31 décembre 2027 ». Sans verbe
                # d'application, c'est le délai d'une démarche (« peut déclarer…
                # au plus tard le 28 février 2019 »), pas une borne de la règle.
                if RE_VERBE.search(phrase) or RE_ABROGE.search(phrase):
                    ajoute(Forme.DATE, dt, borne)
                    lu = True
                continue
            # Les faits dont la date est la plus proche, devant elle.
            objet = next((o for e, o in sorted(faits.items(), reverse=True) if e <= pos + 30), None)
            ajoute(Forme.FAITS if objet else Forme.DATE, dt, borne, objet)
            lu = True
        if not avec_date:
            if RE_PUBLICATION.search(phrase):
                ajoute(Forme.PUBLICATION)
                lu = True
            ma = RE_ANNEE.search(phrase)
            if ma:
                objet = next(iter(faits.values()), None)
                ajoute(Forme.FAITS if objet else Forme.DATE, None, "debut", objet, int(ma["annee"]))
                lu = True
            mc = RE_EN_COURS.search(phrase)
            if mc and not lu:
                ajoute(Forme.FAITS, objet=" ".join(mc["objet"].split()))
                lu = True
            if not lu and RE_EVENEMENT.search(phrase):
                ajoute(Forme.EVENEMENT)
                lu = True
        if not lu and RE_RENVOI.search(phrase):
            ajoute(Forme.RENVOI)
    return out


def _synthese(formes: list[FormeLue]) -> tuple[Optional[date], list[date]]:
    debuts = sorted({f.date for f in formes
                     if f.forme in (Forme.DATE, Forme.FAITS) and f.borne == "debut" and f.date})
    return (debuts[0] if len(debuts) == 1 else None), debuts


# ---------------------------------------------------------------------------
# Lecture en base
# ---------------------------------------------------------------------------


def _colonne_nota(db: sqlite3.Connection) -> bool:
    return "nota" in {r[1] for r in db.execute("PRAGMA table_info(nodes)")}


def _provenance(raw: Optional[str]) -> Optional[Provenance]:
    if not raw:
        return None
    try:
        return Provenance.model_validate_json(raw)
    except ValueError:
        return None


def _d(s: Optional[str]) -> Optional[date]:
    return date.fromisoformat(s[:10]) if s else None


def nota_de(db: sqlite3.Connection, node_id: str) -> Nota:
    """Le `NOTA` d'une rédaction, sa provenance et les formes qu'on y lit. Lecture seule.

    `db` : connexion SQLite (`Store.db`, ou `sqlite3.connect(…?mode=ro)`).
    Distingue une rédaction sans NOTA (`sans_nota`) d'une base qui ne l'a pas
    lu (`non_lu`) : en droit, l'absence d'un texte se lit comme son
    inexistence, la base ne doit donc pas taire qu'elle n'a pas regardé.
    """
    col = _colonne_nota(db)
    row = db.execute(
        "SELECT node_id, num, code, valid_start, valid_end, provenance"
        + (", nota" if col else ", NULL") + " FROM nodes WHERE node_id = ?", (node_id,)).fetchone()
    if row is None:
        return Nota(node_id=node_id, statut="absent")
    base = dict(node_id=row[0], num=row[1], code=row[2], en_vigueur_du=_d(row[3]),
                en_vigueur_au=_d(row[4]), provenance=_provenance(row[5]))
    texte = row[6]
    if texte is None:
        return Nota(statut="non_lu", **base)
    if texte == "":
        return Nota(statut="sans_nota", texte="", **base)
    formes = lire(texte)
    unique, debuts = _synthese(formes)
    return Nota(statut="lu", texte=texte, formes=formes, date_application=unique,
                dates_de_debut=debuts, **base)


# ---------------------------------------------------------------------------
# Mesure : couverture de la grammaire, échecs par cause (§2.7 ter de `docs/02`)
# ---------------------------------------------------------------------------

#: Causes d'un NOTA où la grammaire ne lit aucune forme. Bornes lexicales,
#: essayées dans l'ordre ; la première qui répond l'emporte. Ce sont des
#: indices pour classer les échecs, vérifiés sur échantillon, pas une seconde
#: grammaire.
CAUSES: list[tuple[str, re.Pattern]] = [
    # Rien à lire : « . », « * », un renvoi réduit à un astérisque.
    ("sans_contenu", re.compile(r"^\W*(?:nota\W*)?$", re.I)),
    # Décision d'une juridiction : annulation, non-conformité, réserve. Elle
    # touche la vigueur, pas l'application dans le temps.
    ("juridiction", re.compile(
        r"Conseil\s+constitutionnel|\b(?:DC|QPC)\b|Conseil\s+d['’][ÉE]tat|Cour\s+de\s+cassation|"
        r"\bannul", re.I)),
    # Territoire : à qui, pas quand (`Scope`).
    ("territoire", re.compile(
        r"Nouvelle-Calédonie|Polynésie|Wallis|Mayotte|Saint-Pierre|Saint-Barthélemy|"
        r"Saint-Martin|Guadeloupe|Guyane|Martinique|Réunion|outre-mer|\bDOM\b|\bTOM\b|"
        r"Bas-Rhin|Haut-Rhin|Moselle|Alsace|Corse|Terres\s+australes", re.I)),
    # Exclusion : ce à quoi la disposition ne s'applique pas, datée ou non.
    ("exclusion", re.compile(
        r"\bne\s+(?:sont|est|seront|sera)\s+pas\s+applicables?|\bne\s+s['’]appliqu\w+\s+pas|"
        r"\bnon[\s-]+applica|n['’]est\s+pas\s+applicable|dérog", re.I)),
    # Champ : à qui ou à quoi la disposition s'applique (`Scope`).
    ("champ", re.compile(
        r"champ\s+d['’]application|(?:dispositions?|articles?)\s+(?:sont\s+)?(?:applicables?|"
        r"étendues?)\s+(?:également\s+)?(?:aux?|à)\b|(?:sont|est)\s+(?:également\s+)?"
        r"applicables?\s+(?:aux?|à)\b|s['’]appliqu\w+\s+(?:également\s+)?(?:aux?|à\s+la|"
        r"à\s+l['’]|à\s+tous)\b|étend\w*\s+(?:ces|les)\s+dispositions|\bapplication\s+(?:aux?|à)\b",
        re.I)),
    # Note de l'éditeur : codification, transfert, erratum, référence remplacée,
    # titre de l'article cité (« sanctions pénales »).
    ("editoriale", re.compile(
        r"ancien\s+article|erreur\s+matérielle|codifi|transf[ée]r|recodification|renumérot|"
        r"les\s+mots|les\s+termes|au\s+lieu\s+de|convient\s+de\s+lire|\blire\b|référence|"
        r"remplacée?s?\s+par|sanctions?\s+pénales?|dispositions\s+pénales|modifi\w+\s+par|"
        r"abrog|\bvoir\b|se\s+référer|correspond|nouveau\s+code", re.I)),
    # Une date sans jour, ou un millésime hors d'un verbe d'application.
    ("date_incomplete", re.compile(
        r"(?:compter|partir|vigueur|applicables?|appliqu\w+)\s+(?:du|de\s+l['’]année|en|le|au)\s+"
        r"(?:\d{4}\b|(?:\d{1,2}\s*(?:er)?\s+)?(?:" + _MOIS_ALT + r")\b(?!\s+\d{4}))|"
        r"(?:année|exercice|rentrée\s+scolaire)\s+\d{4}|\ben\s+\d{4}\b", re.I)),
    # Un événement que la grammaire ne lit pas encore.
    ("evenement", re.compile(
        r"en\s+vigueur\s+(?:à\s+la\s+date|en\s+même\s+temps|lors)|à\s+compter\s+de\s+(?:la|l['’])\s|"
        r"à\s+la\s+date\s+(?:de|d['’])|prochain|élection", re.I)),
]

_COLS = ("node_id", "num", "code", "valid_start", "valid_end", "state", "nota", "chronicle_id")


def _articles(db: sqlite3.Connection, codes: Iterable[str]) -> list[tuple]:
    codes = list(codes)
    marques = ",".join("?" * len(codes))
    return db.execute(
        f"SELECT {', '.join(_COLS)} FROM nodes WHERE fond = 'legi' AND kind = 'article' "
        f"AND code IN ({marques}) ORDER BY node_id", codes).fetchall()


def cause(texte: str) -> str:
    """La cause d'un NOTA sans forme lue : première borne de `CAUSES` qui répond."""
    for nom, rx in CAUSES:
        if rx.search(texte):
            return nom
    return "autre"


def mesure(db: sqlite3.Connection, codes: Iterable[str] = tuple(CODES), *,
           at: Optional[date] = None, exemples: int = 5, graine: int = 13) -> dict[str, Any]:
    """Couverture de la grammaire sur les NOTA en base, par code, échecs classés par cause.

    En lecture seule. Unité : la rédaction d'article. Rend, par code :
    rédactions, NOTA lus et non vides, NOTA où une forme est lue (couverture),
    formes, dates de début lues et leur rapport à l'intervalle de vigueur
    (même jour, fin de vigueur, application différée, antérieure ; et, pour une
    date antérieure, si le même NOTA est déjà sur une rédaction antérieure de
    la chronique : recopié), échecs par cause avec exemples tirés au sort
    (graine fixe), et NOTA distincts (un même NOTA est recopié sur les
    rédactions successives d'un article, et sur les articles d'un même texte).
    Avec `at`, les mêmes décomptes sur les rédactions en vigueur à cette date.
    """
    if not _colonne_nota(db):
        return {"erreur": "colonne nodes.nota absente : LEGI rejoué avant DATA-13 "
                          "(build --fond legi --force)"}
    rnd = random.Random(graine)
    out: dict[str, Any] = {}
    for code in codes:
        rows = _articles(db, [code])
        # NOTA des rédactions de chaque chronique, par date de début.
        par_chronique: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
        for r in rows:
            if r[6] and r[7] and r[3]:
                par_chronique[r[7]].append((r[3], r[6]))
        c: dict[str, Any] = collections.Counter()
        formes: collections.Counter[str] = collections.Counter()
        rapports: collections.Counter[str] = collections.Counter()
        rapports_ev: collections.Counter[str] = collections.Counter()
        causes: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
        distincts: dict[str, bool] = {}
        for node_id, num, _, vs, ve, state, nota, chron in rows:
            c["redactions"] += 1
            if nota is None:
                c["non_lus"] += 1
                continue
            if not nota:
                continue
            ev = (at is not None and vs is not None and vs <= at.isoformat()
                  and (ve is None or ve > at.isoformat()))
            c["avec_nota"] += 1
            c["avec_nota_en_vigueur"] += ev
            fl = lire(nota)
            distincts[nota] = bool(fl)
            if not fl:
                causes[cause(nota)].append((f"{num} ({node_id})", nota))
                continue
            c["couverts"] += 1
            c["couverts_en_vigueur"] += ev
            for f in {f.forme.value for f in fl}:
                formes[f] += 1
            unique, debuts = _synthese(fl)
            if debuts:
                c["avec_date_de_debut"] += 1
            if len(debuts) > 1:
                c["plusieurs_dates_de_debut"] += 1
            if unique is not None and vs:
                r = rapport(unique, _d(vs), _d(ve))
                if r == "anterieure" and any(d < vs and t == nota
                                             for d, t in par_chronique.get(chron, ())):
                    r = "anterieure_nota_recopie"
                rapports[r] += 1
                if ev:
                    rapports_ev[r] += 1
        n, nv = c["avec_nota"], c["avec_nota_en_vigueur"]
        out[code] = {
            "titre": CODES.get(code, code),
            **{k: c[k] for k in ("redactions", "non_lus", "avec_nota", "couverts",
                                 "avec_date_de_debut", "plusieurs_dates_de_debut")},
            "couverture_pct": round(100 * c["couverts"] / n, 2) if n else None,
            "nota_distincts": len(distincts),
            "nota_distincts_couverts": sum(distincts.values()),
            "par_forme": dict(formes.most_common()),
            "date_unique_et_vigueur": dict(rapports.most_common()),
            "echecs_par_cause": {k: len(v) for k, v in
                                 sorted(causes.items(), key=lambda kv: -len(kv[1]))},
            "exemples_d_echecs": {k: [f"{a} : {t[:300]}"
                                      for a, t in rnd.sample(v, min(exemples, len(v)))]
                                  for k, v in sorted(causes.items())},
        }
        if at is not None:
            out[code]["en_vigueur"] = {
                "date": at.isoformat(), "avec_nota": nv, "couverts": c["couverts_en_vigueur"],
                "couverture_pct": round(100 * c["couverts_en_vigueur"] / nv, 2) if nv else None,
                "date_unique_et_vigueur": dict(rapports_ev.most_common()),
            }
    return out


def echantillon(db: sqlite3.Connection, n: int = 40, *, code: Optional[str] = None,
                graine: int = 7, distincts: bool = False) -> list[dict[str, Any]]:
    """Formes datées tirées au sort, avec leur phrase : la précision se vérifie à la main.

    `distincts` : un tirage par texte de NOTA, non par rédaction ; sans lui, les
    NOTA recopiés sur des centaines d'articles (ordonnance n° 2007-329)
    dominent l'échantillon."""
    rows = [r for r in _articles(db, [code] if code else CODES) if r[6]]
    rnd = random.Random(graine)
    rnd.shuffle(rows)
    out = []
    vus: set[str] = set()
    for node_id, num, _, vs, _, _, nota, _ in rows:
        if distincts:
            if nota in vus:
                continue
            vus.add(nota)
        fl = [f for f in lire(nota) if f.date is not None]
        if not fl:
            continue
        f = rnd.choice(fl)
        out.append({"article": f"{num} ({node_id})", "en_vigueur_du": vs, "forme": f.forme.value,
                    "date": f.date.isoformat(), "borne": f.borne, "objet": f.objet,
                    "extrait": f.extrait})
        if len(out) >= n:
            break
    return out


# ---------------------------------------------------------------------------
# « En vigueur, pas encore applicable » à une date (DATA-22, décision 0032)
# ---------------------------------------------------------------------------
#
# Un avertissement, pas une règle de sélection : la rédaction désignée, la
# liste, le décompte et l'opposabilité restent ceux de `PointInTime`. Il n'est
# rendu que pour une date d'application **unique** lue dans le NOTA
# (`Nota.date_application`) ; plusieurs dates de début, ou une forme sans date
# (décret à venir, publication, événement, année seule), ne donnent rien, et ce
# silence ne dit pas que la rédaction s'applique.

#: Ce que la lecture conclut, à une date, pour une rédaction en vigueur à cette
#: date et dont le NOTA est lu. Une seule issue avertit : `pas_encore_applicable`.
Issue = Literal[
    "pas_encore_applicable",  # date unique, après la date, dans la vigueur : avertie
    "deja_applicable",        # date unique, au plus tard à la date
    "plusieurs_dates",        # plusieurs dates de début : non tranché, rien n'est dit
    "non_datee",              # des formes lues, aucune date de début (décret, publication…)
    "sans_forme",             # NOTA sans forme lue (champ, territoire, note éditoriale…)
    "fin_de_vigueur",         # la date lue est la fin de la vigueur : celle de ce qui la clôt
    "apres_la_fin",           # après la fin : ce n'est pas l'application de cette rédaction
    "texte_posterieur",       # la phrase cite un texte postérieur à la date de la question
    "maintien",               # la phrase datée maintient l'ancienne règle
    "decret",                 # la phrase datée attend un décret : la date en est le plafond
    "hors_vigueur",           # pas en vigueur à la date selon son intervalle
]
ISSUES: tuple[str, ...] = Issue.__args__   # type: ignore[attr-defined]


class PasEncoreApplicable(_Modele):
    """« En vigueur, pas encore applicable » à une date, d'après le `NOTA` (DATA-22).

    Un avertissement : la rédaction reste celle en vigueur à la date. La phrase
    lue dit la portée (tout ou partie de l'article, à quels faits) ; la
    grammaire ne la découpe pas. La provenance est celle de la rédaction : le
    NOTA est dans son fichier (décision 0019)."""

    date_application: _dt.date = Field(
        description="date d'application unique lue dans le NOTA, postérieure à la date de la "
                    "question et intérieure à la vigueur de la rédaction")
    forme: Forme = Field(description="date : la disposition s'applique à cette date ; faits : "
                                     "à des faits datés de cette date (`objet`)")
    objet: Optional[str] = Field(default=None, description="les faits visés, tels qu'écrits")
    source: Optional[str] = Field(default=None, description="la disposition que le NOTA cite")
    extrait: str = Field(description="la phrase du NOTA qui porte la date, telle qu'écrite")
    debut: int = Field(ge=0, description="empan de la phrase dans le NOTA")
    fin: int = Field(ge=0)
    element: str = ELEMENT


#: Un texte cité, et sa date : « loi n° 2018-771 du 5 septembre 2018 »,
#: « arrêté du 21 octobre 2019 », « Loi 99-1140 1999-12-29 ». Sans date écrite,
#: l'année du numéro (« loi n° 2025-1403 ») la borne par en dessous. La date
#: suit le nom ou le numéro du texte, sans rien entre : « décret … à compter du
#: 1er janvier 2027 » n'est pas la date d'un décret.
RE_TEXTE_CITE = re.compile(
    r"\b(?:loi|ordonnance|décret|arrêté|décision)(?:\s+organique)?"
    r"(?:\s*(?:n°|n\s*°|no\.?)?\s*(?P<num>(?:19|20)?\d\d)-\d+)?"
    rf"(?:\s+du\s+{_DATE}|\s+(?P<iso>(?:19|20)\d\d-\d\d-\d\d))?", re.I)


def texte_cite_le_plus_recent(*morceaux: Optional[str]) -> Optional[date]:
    """La date du texte le plus récent que citent ces morceaux (disposition citée,
    phrase). Une date écrite, sinon le 1er janvier de l'année du numéro (borne
    basse) ; None : aucun texte daté ni numéroté."""
    out: Optional[date] = None
    for m in (x for t in morceaux if t for x in RE_TEXTE_CITE.finditer(t)):
        d: Optional[date] = None
        if m["a"]:
            d = _mk_date(m)
        elif m["iso"]:
            try:
                d = date.fromisoformat(m["iso"])
            except ValueError:
                d = None
        if d is None and m["num"]:
            n = int(m["num"])
            d = date(n if n >= 1900 else 1900 + n, 1, 1)
        if d is not None and (out is None or d > out):
            out = d
    return out


def application_a_la_date(n: Nota, at: date) -> tuple[Optional[Issue], Optional[PasEncoreApplicable]]:
    """Ce que le NOTA de la rédaction `n` dit de son application à la date `at`.

    `n` doit être en vigueur à `at` : la vigueur se lit par `PointInTime`
    (intervalle, état, fenêtres consignées), pas ici ; l'intervalle seul est
    revérifié (`hors_vigueur`). Rend `(None, None)` sans NOTA lu (KALI,
    subdivision, base d'avant DATA-13, rédaction sans NOTA).

    Avertie (`pas_encore_applicable`) quand, et seulement quand :

    1. le NOTA donne une date d'application unique (`Nota.date_application`) ;
       plusieurs dates de début, ou une forme sans date, ne donnent rien ;
    2. cette date est postérieure à `at` ;
    3. elle tombe dans la vigueur, après son début (`Nota.application_differee`).
       À la fin de la vigueur, c'est la date de ce qui clôt la rédaction (le
       nouveau code au 1er mai 2008, une abrogation différée) ; après la fin,
       la rédaction ne vit pas jusque-là (décision d'inconstitutionnalité à
       effet différé, NOTA d'une rédaction suivante) ;
    4. la phrase qui la porte ne cite pas de texte postérieur à `at` : le NOTA
       en base est celui du dernier état du fichier, et un texte qui n'existait
       pas à la date de la question n'en différait pas l'application (loi
       n° 2018-771 recopiée sur des rédactions de 2014, lue au 2015-01-01) ;
    5. cette phrase n'est pas un maintien de l'ancienne règle (« dans sa
       rédaction antérieure… est applicable aux centres créés entre le… ») ;
    6. elle ne renvoie pas à un décret ou un arrêté (« à une date fixée par
       décret et, au plus tard, le 1er janvier 2016 ») : l'application attend
       un texte hors base, la date lue n'en est au mieux que le plafond, et
       c'est une forme non datée.

    Plusieurs phrases peuvent porter la même date : la première qui passe 4 à
    6 est citée ; aucune ne passe, l'issue de la première est rendue."""
    if n.statut != "lu":
        return None, None
    if (n.en_vigueur_du is None or n.en_vigueur_du > at
            or (n.en_vigueur_au is not None and n.en_vigueur_au <= at)):
        return "hors_vigueur", None
    app = n.date_application
    if app is None:
        if len(n.dates_de_debut) > 1:
            return "plusieurs_dates", None
        return ("non_datee" if n.formes else "sans_forme"), None
    if app <= at:
        return "deja_applicable", None
    r = n.rapport_a_la_vigueur
    if r in ("fin_de_vigueur", "apres_la_fin"):
        return r, None
    premiere: Optional[Issue] = None
    for f in n.formes:
        if f.forme not in (Forme.DATE, Forme.FAITS) or f.borne != "debut" or f.date != app:
            continue
        texte = texte_cite_le_plus_recent(f.source, f.extrait)
        if texte is not None and texte > at:
            premiere = premiere or "texte_posterieur"
            continue
        meme_phrase = {g.forme for g in n.formes if (g.debut, g.fin) == (f.debut, f.fin)}
        if Forme.MAINTIEN in meme_phrase:
            premiere = premiere or "maintien"
            continue
        if Forme.DECRET in meme_phrase:
            premiere = premiere or "decret"
            continue
        return "pas_encore_applicable", PasEncoreApplicable(
            date_application=app, forme=f.forme, objet=f.objet, source=f.source,
            extrait=f.extrait, debut=f.debut, fin=f.fin)
    return premiere or "deja_applicable", None


def mesure_avertissement(db: sqlite3.Connection, dates: Iterable[date],
                         codes: Optional[Iterable[str]] = None, *,
                         exemples: int = 0) -> dict[str, Any]:
    """Combien de rédactions portent l'avertissement, par code et par date (§2.7 ter de `docs/02`).

    En lecture seule. Unité : la rédaction d'article LEGI en vigueur à la date
    par la règle de `PointInTime` (`pit._VALIDITY` : intervalle, état actuel
    pour une fin absente), fenêtres consignées comprises (une rédaction dans un
    chevauchement est en vigueur, rendue non déterminable, et avertie comme les
    autres). Par code et par date : en vigueur, à NOTA, et la ventilation par
    `Issue` ; `plusieurs_dates_dont_une_apres` compte les NOTA à plusieurs dates
    de début dont l'une est postérieure à la date, ceux que l'avertissement tait
    (`plusieurs_dates_toutes_apres` : toutes le sont).
    `exemples` : les averties, identifiant, numéro, date et phrase (toutes si
    négatif)."""
    from .fait_generateur import CODES_FISCAUX_EN_BASE
    from .pit import _VALIDITY

    if not _colonne_nota(db):
        return {"erreur": "colonne nodes.nota absente : LEGI rejoué avant DATA-13 "
                          "(build --fond legi --force)"}
    titres = {**CODES, **CODES_FISCAUX_EN_BASE}
    if codes is None:
        codes = [r[0] for r in db.execute(
            "SELECT DISTINCT code FROM nodes WHERE fond = 'legi' AND kind = 'article' "
            "AND code IS NOT NULL ORDER BY code")]
    codes = list(codes)
    memo: dict[str, tuple[list[FormeLue], Optional[date], list[date]]] = {}
    out: dict[str, Any] = {}
    for code in codes:
        par_date: dict[str, Any] = {}
        for at in dates:
            rows = db.execute(
                "SELECT node_id, num, valid_start, valid_end, nota FROM nodes "
                "WHERE fond = 'legi' AND kind = 'article' AND code = :code "
                f"AND ({_VALIDITY}) = 'en_vigueur' ORDER BY node_id",
                {"code": code, "at": at.isoformat()}).fetchall()
            c: collections.Counter[str] = collections.Counter()
            averties = []
            for node_id, num, vs, ve, texte in rows:
                c["en_vigueur"] += 1
                if not texte:
                    continue
                c["avec_nota"] += 1
                if texte not in memo:
                    fl = lire(texte)
                    memo[texte] = (fl, *_synthese(fl))
                fl, unique, debuts = memo[texte]
                n = Nota(node_id=node_id, statut="lu", num=num, code=code, en_vigueur_du=_d(vs),
                         en_vigueur_au=_d(ve), texte=texte, formes=fl, date_application=unique,
                         dates_de_debut=debuts)
                issue, app = application_a_la_date(n, at)
                c[issue] += 1
                if issue == "plusieurs_dates" and any(d > at for d in debuts):
                    c["plusieurs_dates_dont_une_apres"] += 1
                    c["plusieurs_dates_toutes_apres"] += all(d > at for d in debuts)
                if app is not None:
                    averties.append({"node_id": node_id, "num": num,
                                     "date_application": app.date_application.isoformat(),
                                     "forme": app.forme.value, "extrait": app.extrait[:400]})
            par_date[at.isoformat()] = {
                "en_vigueur": c["en_vigueur"], "avec_nota": c["avec_nota"],
                "averties": c["pas_encore_applicable"],
                "par_issue": {k: c[k] for k in ISSUES if c[k]},
                "plusieurs_dates_dont_une_apres": c["plusieurs_dates_dont_une_apres"],
                "plusieurs_dates_toutes_apres": c["plusieurs_dates_toutes_apres"],
                "nota_distincts_avertis": len({a["extrait"] for a in averties}),
                **({"exemples": averties if exemples < 0 else averties[:exemples]}
                   if exemples else {}),
            }
        out[code] = {"titre": titres.get(code, code), "dates": par_date}
    return out


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m juris.query.nota",
                                description="NOTA des rédactions LEGI : lecture et mesure (DATA-13)")
    p.add_argument("--db", required=True)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("lire", help="le NOTA d'une rédaction, et les formes lues")
    s.add_argument("node_id")
    s = sub.add_parser("mesure", help="couverture de la grammaire, par code")
    s.add_argument("--code", action="append")
    s.add_argument("--at", type=date.fromisoformat)
    s.add_argument("--exemples", type=int, default=5)
    s = sub.add_parser("echantillon", help="formes datées tirées au sort")
    s.add_argument("--n", type=int, default=40)
    s.add_argument("--code")
    s.add_argument("--graine", type=int, default=7)
    s.add_argument("--distincts", action="store_true", help="un tirage par texte de NOTA")
    # DATA-22 : l'avertissement « en vigueur, pas encore applicable », par code et par date.
    s = sub.add_parser("avertissement", help="rédactions averties « en vigueur, pas encore "
                                             "applicable », par code et par date (DATA-22)")
    s.add_argument("--at", type=date.fromisoformat, action="append", required=True)
    s.add_argument("--code", action="append")
    s.add_argument("--exemples", type=int, default=0, help="averties listées ; -1 : toutes")
    a = p.parse_args(argv)
    db = sqlite3.connect(Path(a.db).resolve().as_uri() + "?mode=ro", uri=True)
    if a.cmd == "lire":
        print(nota_de(db, a.node_id).model_dump_json(indent=1))
    elif a.cmd == "avertissement":
        print(json.dumps(mesure_avertissement(db, a.at, a.code, exemples=a.exemples),
                         ensure_ascii=False, indent=1))
    elif a.cmd == "mesure":
        print(json.dumps(mesure(db, a.code or tuple(CODES), at=a.at, exemples=a.exemples),
                         ensure_ascii=False, indent=1, default=str))
    else:
        print(json.dumps(echantillon(db, a.n, code=a.code, graine=a.graine, distincts=a.distincts),
                         ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
