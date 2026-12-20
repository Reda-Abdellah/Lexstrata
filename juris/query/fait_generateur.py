"""Le fait générateur : la relation entre le fait et la date dans le `NOTA` fiscal (DATA-16).

Un `NOTA` du code général des impôts rattache l'application d'une rédaction à
un **fait** daté, distinct de la date de la question : « ces dispositions
s'appliquent aux exercices clos à compter du 31 décembre 2020 » ; « à compter
des impositions établies au titre de 2015 » ; « aux cessions réalisées entre
le 1er janvier 2018 et le 31 décembre 2023 ». EVAL-04 (§10 de `docs/07`) a
montré qu'une grammaire déterministe en tire un fait et une date
(`mesures_elargissement.faits_dates`, 96,7 % des `NOTA`) ; ses erreurs
venaient toutes de la **relation** entre les deux, qu'elle ne lisait pas
(« au plus tard » rendu comme une date de départ, « ne s'applique pas »
perdu). Ce module lit cette relation, puis s'en sert pour désigner, dans une
chronique, la rédaction qui s'applique à un fait daté (décision 0022).

**La relation** (`Relation`), lue clause par clause sur les paires d'EVAL-04,
sans retoucher leur grammaire :

* le *fait* : son type (exercice, imposition, opération, contrat, ceux
  d'EVAL-04) et sa *nature* pour la question (`NatureFait` : exercice clos ou
  ouvert, imposition, opération, contrat) ;
* la *borne* : un ensemble de dates de faits, `[du, au]` en jours ou
  `[annee_du, annee_au]` en années, bornes incluses (« à compter du »,
  « après le », « jusqu'au », « avant le », « entre le … et le … », « au
  titre des années … à … », « pour la première fois ») ; un *plafond* quand
  la date de départ est fixée par décret « et au plus tard » ; une date
  `decret` ou `publication` quand elle n'est pas écrite ;
* l'*effet* : `s_applique`, `ne_s_applique_pas` (« ne s'applique pas », « est
  suspendue »), `abrogation` (« est abrogé à compter des impositions… »),
  `maintien` (l'ancienne règle « reste applicable » à ces faits),
  `exception` (« à l'exception de celles pour lesquelles… ») ;
* la *portée* : l'article (« ces dispositions », « l'article 1387 A »,
  « les dispositions issues du 2° du I de l'article précité »), une partie
  de l'article (« le II », « les dispositions du I bis »), ou un autre
  article (« le I de l'article 1518 ter », cité dans le `NOTA` de
  l'article 1468 bis).

Une paire sans verbe d'application avant le fait (« la liste doit être
adressée … avant le 15 février 2001 ») n'est pas une règle d'application :
elle n'est pas rendue en relation, et la mesure la compte à part.

**La règle de sélection** (`selectionner`), écrite au §2.9 bis de `docs/02` :
parcourir la chronique de la rédaction la plus récente à la plus ancienne ; la
première qui s'applique au fait l'emporte — par son `NOTA` s'il couvre le fait,
sinon par sa vigueur à la date du fait. Une rédaction dont le `NOTA` réserve
l'application à des faits postérieurs est sautée (l'ancienne règle survit pour
les faits antérieurs). « Non déterminable », avec son motif, dès que le
parcours rencontre une rédaction dont le `NOTA` ne se lit pas, se contredit,
renvoie à un décret ou à la publication, vise une autre nature de fait ou une
partie de l'article seulement, dans un sens que la vigueur contredit.

Rien n'est deviné : ce que la grammaire ne lit pas rend la rédaction non
déterminable pour les faits qu'elle pourrait régir. Pas de conseil
juridique : la sortie dit quelle rédaction la source rattache au fait, et
pourquoi, avec la phrase du `NOTA` qui le dit.

Requête : `PointInTime.application_au_fait`, `Lecture.norme_a_date(fait_generateur=…)`,
`juris.py pit --fait-generateur nature:date`, outil MCP `norme_a_date` (décision 0025).

Mesures (§2.9 bis de `docs/02`), sur le cache d'EVAL-04 ou sur une base en lecture seule :
`python -m juris.query.fait_generateur mesure|regle (--cache C | --db B)`, et
`tirage --cache C --graine G` pour le contrôle à la main.
"""
from __future__ import annotations

import argparse
import collections
import datetime as _dt
import json
import random
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from ..corpus.mesures_elargissement import (
    CODES_FISCAUX,
    DATE_TXT,
    RE_FAIT,
    RE_MASQUE,
    _FIN_PHRASE_NOTA,
    _TYPE,
    _motifs,
    date_iso,
    faits_dates,
    lire_cache,
    moitie,
    num_norme,
)

# ---------------------------------------------------------------------------
# Vocabulaire et modèles
# ---------------------------------------------------------------------------

#: Nature du fait, pour la question et pour la relation. Un exercice se date
#: par sa clôture ou par son ouverture : un `NOTA` dit l'une ou l'autre, et
#: l'une ne se déduit pas de l'autre. `exercice` (question) porte les deux.
NatureFait = Literal["exercice_clos", "exercice_ouvert", "exercice", "imposition", "operation",
                     "contrat"]
NATURES: tuple[str, ...] = ("exercice_clos", "exercice_ouvert", "exercice", "imposition",
                            "operation", "contrat")

Effet = Literal["s_applique", "ne_s_applique_pas", "abrogation", "maintien", "exception"]
Portee = Literal["article", "partie", "autre_article"]
Borne = Literal["a_compter", "apres", "jusqu_au", "avant", "entre", "jour", "annee_debut",
                "annees", "au_plus_tard", "decret", "publication"]


class _Modele(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


_RE_FAIT_Q = re.compile(
    r"^\s*(?P<nature>[a-z_]+)\s*:\s*(?:(?P<annee>\d{4})|(?P<jour>\d{4}-\d{2}-\d{2})"
    r"|(?P<ouv>\d{4}-\d{2}-\d{2})\s*/\s*(?P<clo>\d{4}-\d{2}-\d{2}))\s*$")


class FaitGenerateur(_Modele):
    """Le fait auquel la question rattache l'application : sa nature et sa date.

    Forme écrite (ligne de commande, outil MCP) : `nature:date`, la date au
    jour ou à l'année — `exercice_clos:2021-12-31`, `exercice_ouvert:2021-01-01`,
    `exercice:2021-01-01/2021-12-31` (ouverture/clôture), `imposition:2020`,
    `imposition:2020-05-15`, `operation:2024-03-01`, `contrat:2019-06-30`.
    Décision 0025 (à valider par Reda)."""

    nature: NatureFait
    # `_dt.date` : le champ `date` masquerait le type dans le corps de la classe.
    date: Optional[_dt.date] = Field(
        default=None, description="jour du fait ; pour `exercice`, la clôture")
    annee: Optional[int] = Field(default=None, ge=1800, le=2999,
                                 description="année seule (imposition au titre de l'année…)")
    ouverture: Optional[_dt.date] = Field(
        default=None, description="`exercice` seulement : date d'ouverture")

    @classmethod
    def lire(cls, ecrit: str) -> "FaitGenerateur":
        """`nature:date` → `FaitGenerateur` ; une forme illisible est une `ValueError` qui dit
        la forme attendue."""
        m = _RE_FAIT_Q.match(ecrit or "")
        attendu = ("forme attendue « nature:AAAA-MM-JJ » ou « nature:AAAA », nature parmi "
                   + ", ".join(NATURES) + " ; « exercice:AAAA-MM-JJ/AAAA-MM-JJ » (ouverture/clôture)")
        if not m or m["nature"] not in NATURES:
            raise ValueError(f"fait générateur « {ecrit} » illisible : {attendu}")
        n = m["nature"]
        try:
            if m["ouv"]:
                if n != "exercice":
                    raise ValueError(f"fait générateur « {ecrit} » : deux dates pour un exercice "
                                     "seulement (ouverture/clôture)")
                o, c = date.fromisoformat(m["ouv"]), date.fromisoformat(m["clo"])
                if o > c:
                    raise ValueError(f"fait générateur « {ecrit} » : ouverture après la clôture")
                return cls(nature=n, date=c, ouverture=o)
            if m["annee"]:
                if n.startswith("exercice"):
                    raise ValueError(f"fait générateur « {ecrit} » : un exercice se date au jour "
                                     "(clôture ou ouverture)")
                return cls(nature=n, annee=int(m["annee"]))
            return cls(nature=n, date=date.fromisoformat(m["jour"]))
        except ValueError as e:
            if "fait générateur" in str(e):
                raise
            raise ValueError(f"fait générateur « {ecrit} » : date invalide ; {attendu}") from e

    def ecrit(self) -> str:
        if self.nature == "exercice" and self.ouverture:
            return f"exercice:{self.ouverture.isoformat()}/{self.date.isoformat()}"
        return f"{self.nature}:{self.date.isoformat() if self.date else self.annee}"

    def intervalle(self, nature_relation: str) -> Optional[tuple[date, date]]:
        """Les jours que le fait occupe, vu d'une relation de cette nature ; None : le fait ne
        se compare pas à cette nature (exercice clos contre ouvert, imposition contre cession)."""
        if nature_relation == "exercice":
            return None                     # ni clos ni ouvert : le NOTA ne dit pas quelle date
        if nature_relation in ("exercice_clos", "exercice_ouvert"):
            if self.nature == nature_relation and self.date:
                return self.date, self.date
            if self.nature == "exercice":
                d = self.date if nature_relation == "exercice_clos" else self.ouverture
                return (d, d) if d else None
            return None
        if nature_relation != self.nature:
            return None
        if self.date:
            return self.date, self.date
        return date(self.annee, 1, 1), date(self.annee, 12, 31)

    def jours(self) -> tuple[date, date]:
        """Les jours du fait, pour la vigueur : sa date, ou son année entière. Un exercice se
        situe à sa clôture (`exercice`, `exercice_clos`) ou à son ouverture."""
        if self.date:
            return self.date, self.date
        if self.ouverture:
            return self.ouverture, self.ouverture
        return date(self.annee, 1, 1), date(self.annee, 12, 31)


class Relation(_Modele):
    """Une règle d'application lue dans un `NOTA` : tel fait, telle borne, tel effet, telle portée."""

    fait: str = Field(description="type du fait (EVAL-04) : exercice, imposition, opération, contrat")
    nature: Optional[NatureFait] = Field(
        description="nature pour la question ; `exercice` : sans participe (ni clos ni ouvert)")
    nom: str = Field(description="nom de tête lu (« exercices », « cessions »)")
    borne: Borne
    du: Optional[_dt.date] = Field(default=None, description="premier jour couvert, inclus")
    au: Optional[_dt.date] = Field(default=None, description="dernier jour couvert, inclus")
    annee_du: Optional[int] = None
    annee_au: Optional[int] = None
    plafond: Optional[_dt.date] = Field(
        default=None, description="date de départ inconnue (décret) mais au plus tard ce jour")
    plancher: Optional[_dt.date] = Field(
        default=None, description="date de départ inconnue (décret, publication), mais pas "
                                  "avant ce jour : la date du texte cité, ou « comprise entre »")
    effet: Effet
    portee: Portee
    sujet: Optional[str] = Field(default=None, description="ce que la clause dit s'appliquer, tel qu'écrit")
    source: Optional[str] = Field(default=None, description="le texte modificatif cité en tête de "
                                                           "la clause, tel qu'écrit")
    source_date: Optional[_dt.date] = Field(
        default=None, description="date de ce texte (la plus récente citée en tête) : dans un "
                                  "NOTA cumulatif, la règle du texte le plus récent date la rédaction")
    lecture: list[str] = Field(default_factory=list,
                               description="conventions de lecture appliquées, en clair")
    debut: int = Field(ge=0, description="début de la clause dans le NOTA, en caractères")
    fin: int = Field(ge=0)
    extrait: str = Field(description="la clause lue, telle qu'écrite")


class Lecture(_Modele):
    """Ce que la grammaire lit dans un `NOTA` : relations, paires écartées et leur cause."""

    relations: list[Relation] = Field(default_factory=list)
    paires: int = Field(default=0, description="paires (fait, date) d'EVAL-04 dans le NOTA")
    ecartees: dict[str, int] = Field(default_factory=dict,
                                     description="paires sans relation, par cause")
    motif_fiscal: bool = Field(default=False, description="le NOTA porte un motif fiscal (EVAL-04)")


# ---------------------------------------------------------------------------
# Grammaire de la relation
# ---------------------------------------------------------------------------

_JOUR = re.compile(DATE_TXT, re.I)

#: Verbes d'application, du plus spécifique au plus général. Le premier qui
#: répond, le plus proche avant le fait, donne l'effet.
_NEG = (r"\bne\s+(?:s['’]appliqu\w+|(?:sont|est|seront|sera)\s+pas\s+applicables?|"
        r"(?:sont|est|seront|sera)\s+(?:plus\s+)?applicables?)\s+(?:pas|plus)?|"
        r"\bn['’](?:est|sont)\s+(?:pas|plus)\s+applicables?|\bne\s+s['’]appliqu\w+\s+(?:pas|plus)|"
        r"\bsuspendu\w*|\bnon\s+applicables?")
_ABROG = (r"\babrog\w+|\bsupprimée?s?\b|\bcess\w+\s+(?:de\s+s['’]appliquer|d['’]être\s+applicables?|"
          r"de\s+produire)")
_MAINT = (r"\b(?:rest|demeur)\w*\s+(?:applicables?|en\s+vigueur|régi\w*|soumis\w*)|"
          r"\bcontinu\w+\s+(?:à|de)\s+(?:s['’]appliquer|être\s+applicables?|produire)|\bmaintenu\w*")
_POS = (r"\bs['’]appliqu\w+|\bapplicables?\b|\bappliqu(?:ée?s?|ent|e)\b(?!\s+(?:de|à)\s+l)|"
        r"\bentr\w+\s+en\s+vigueur|\bprend\w*\s+effet|\bpris\s+effet|\best\s+applicable|"
        # « le taux "7 %" est remplacé par le taux "10 %" pour les opérations dont… » : la
        # modification, donc cette rédaction, vaut pour ces faits.
        r"\b(?:est|sont)\s+(?:remplacée?s?|modifiée?s?|complétée?s?|rétablie?s?)\b")
RE_VERBE = re.compile(rf"(?P<neg>{_NEG})|(?P<abrog>{_ABROG})|(?P<maint>{_MAINT})|(?P<pos>{_POS})", re.I)
RE_EXCEPTION = re.compile(r"\bà\s+l['’]exception\s+d|\bsauf\b|\bhormis\b|\bexception\s+faite", re.I)
RE_PREMIERE_FOIS = re.compile(r"pour\s+la\s+première\s+fois", re.I)
RE_AU_PLUS_TARD = re.compile(r"\bau\s+plus\s+tard\b", re.I)
RE_DECRET = re.compile(
    r"date\s+(?:fixée|prévue|déterminée)\s+par\s+(?:un\s+|le\s+|des\s+|l['’])?(?:décret|arrêté)|"
    r"publication\s+(?:du|des)\s+décrets?|décrets?\s+d['’]application", re.I)
RE_COMPRISE = re.compile(rf"comprise\s+entre\s+le\s+(?P<d1>{DATE_TXT})\s+et\s+le\s+(?P<d2>{DATE_TXT})",
                         re.I)
RE_PUBLICATION = re.compile(
    r"(?:lendemain|jour|date)\s+(?:de\s+(?:la\s+)?|d['’])?(?:sa\s+|la\s+|leur\s+)?"
    r"(?:publication|promulgation)|"
    r"(?:à\s+compter|à\s+partir)\s+de\s+(?:la\s+)?(?:publication|promulgation|"
    r"(?:la\s+)?date\s+d['’]entrée\s+en\s+vigueur)|"
    r"l['’]année\s+(?:suivant|qui\s+suit)|(?:à\s+compter|à\s+partir)\s+du\s+(?:premier|1er)\s+jour", re.I)
RE_EN_COURS = re.compile(r"\ben\s+cours\b", re.I)
RE_RELATIVE = re.compile(r"\b(?:dont|pour\s+lesquel\w+|lesquel\w+|auxquel\w+|desquel\w+)\b|"
                         r"\bayant\s+fait\s+l['’]objet", re.I)
RE_DATE_FIXEE = re.compile(rf"^\s*(?:Cette|La)\s+date\s+(?:a\s+été\s+)?fixée\s+[^.;]{{0,160}}?"
                           rf"\b(?:au|le)\s+({DATE_TXT})", re.I)
RE_CETTE_DATE = re.compile(r"(?:après|à\s+compter\s+de|à\s+partir\s+de|avant)\s+cette\s+(?:même\s+)?date",
                           re.I)

#: Avant le sujet : la disposition citée en tête (« Conformément au … de la loi … , »,
#: « Loi n° … art. … : », « Aux termes du … , »). Le sujet commence après.
RE_TETE = re.compile(
    r"^\W*(?:NOTA\s*:?\s*)?(?:\(\d\)\s*)?(?:(?:Conformément|Aux\s+termes|En\s+application|"
    r"Selon|Par\s+application)\b[^,:]*?(?:\d{4}|précitée?|même\s+loi|dudit\s+article|"
    r"ladite\s+(?:loi|ordonnance)|même\s+ordonnance)"
    r"(?:\s+(?:de\s+finances|de\s+financement|rectificative|portant|relative?|pour)[^,:]*)?"
    r"[^,:]*[,:]|[^:]{0,200}?\b(?:art\.?|article)\s*[\w-]+(?:\s+[IVX]+\b)?[^:]{0,40}:)", re.I)
#: Sujet qui renvoie au texte modificatif, pas à une partie de l'article du code.
RE_SUJET_SOURCE = re.compile(
    r"précitée?|dudit\s+article|du\s+même\s+article|de\s+la\s+(?:présente\s+)?loi|"
    r"de\s+l['’]ordonnance|du\s+(?:présent\s+)?décret|de\s+la\s+même\s+loi|de\s+ladite|"
    r"issue?s?\s+d|résult\w+\s+d|(?:introduite?s?|induite?s?)\s+par|cette\s+loi", re.I)
RE_SUJET_ARTICLE = re.compile(
    r"^(?:\W*(?:ces|les\s+présentes|cette|la\s+présente)\s+(?:dispositions?|mesures?|modifications?)|"
    r"\W*(?:le\s+)?présent\s+article|\W*(?:les\s+)?dispositions?\s*$|\W*dispositions\b|\W*cet\s+article|"
    r"\W*(?:les\s+)?dispositions\s+du\s+présent\s+article|\W*(?:elles?|ils?)\s*$)", re.I)
RE_PRESENT_ARTICLE = re.compile(r"\b(?:du|le|au)\s+présent\s+article\b", re.I)
#: Partie d'article en tête du sujet : « le II », « les I et II », « le 2° du I »,
#: « le dernier alinéa », « les dispositions du I bis », « le a du 1 ».
RE_SUJET_PARTIE = re.compile(
    r"^\W*(?:(?:les?\s+)?dispositions\s+(?:du|des|de\s+l['’]|de\s+la)\s*|les?\s+|la\s+|l['’])?"
    r"(?:[IVX]+(?:\s*(?:bis|ter|quater|[A-H]))?\b|\d+°|\d+\b|[a-z]\)|[A-H]\b|[a-h]\b|"
    r"(?:premier|deuxième|troisième|quatrième|cinquième|second|dernier|avant[-\s]dernier)\s+alinéa|"
    r"(?:\w+\s+)?alinéas?\b|phrase)", re.I)
RE_MODIFIEE_PAR = re.compile(r"telles?\s+qu['’](?:elles?|ils?)\s+résult|"
                             r"dans\s+(?:leur|sa)\s+rédaction\s+(?:issue|résultant)", re.I)
#: Numéro d'article du CGI dans une clause : « l'article 1649 quater B quater du code
#: général des impôts », « article 44 septdecies », « l'article 209-0 B ».
_SUFFIXES = (r"bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies|undecies|duodecies|"
             r"terdecies|quaterdecies|quindecies|sexdecies|septdecies|octodecies|novodecies|vicies|"
             r"unvicies|duovicies|tervicies|quatervicies|quinvicies|sexvicies|septvicies")
RE_ARTICLE_CGI = re.compile(
    rf"\barticles?\s+(?P<num>\d+(?:-\d+)*(?:\s+(?:{_SUFFIXES}|(?-i:[A-Z]{{1,3}})|0\s+(?-i:[A-Z]))\b)*)"
    rf"(?P<suite>\s+(?:du|de\s+la|de\s+l['’])\s*(?:code|loi|ordonnance|décret|livre)\w*|"
    rf"\s+(?:précité|dudit|de\s+la\s+présente|du\s+même|de\s+ce\s+même))?", re.I)
#: Fin de la tête qui cite le texte modificatif : sa dernière référence datée (« loi n° … du
#: 29 décembre 2012 [de finances …] »), puis « JORF du … », « art. 70-C », « article 40 II et
#: 41 II », et la ponctuation.
RE_SUITE_TETE = re.compile(
    r"(?:\s+(?:de\s+finances?|de\s+financement|rectificative|portant|relative?|pour)[^,:]*?"
    r"(?=\s*,?\s*(?:art|JO|[,:])))?"
    rf"(?:\s*(?:JORF|JO)\s+(?:du\s+)?{DATE_TXT})?"
    r"(?:\s*,?\s*(?:art(?:icle)?s?\.?\s*[\w-]+(?:\s*[(,]?\s*[IVX]+\)?)?(?:\s*,?\s*(?-i:[A-Z])\b)?"
    r"(?:\s+et\s+[\w-]+(?:\s+[IVX]+)?)*))?\s*[,:]?", re.I)
RE_ART_TETE = re.compile(r"\bart(?:icle)?s?\.?\s*(\d+(?:-\d+)*)(?:\s*,?\s*[IVX]+\b|\s*\(\s*[IVX]+\s*\))?"
                         r"(?:\s+et\s+(\d+))?", re.I)


def _fin_tete(s: str) -> int:
    """Où commence le sujet : après la citation du texte modificatif qui ouvre la clause
    (« Conformément au IV, A de l'article 29 de la loi n° 2020-1721 du 29 décembre 2020, »,
    « Loi n° 2008-776 du 4 août 2008 JORF 5 août 2008 art. 122 II : »)."""
    ms = list(RE_MASQUE.finditer(s))
    if not ms:
        m = RE_TETE.match(s)
        return m.end() if m else 0
    m = ms[-1]
    return m.end() + RE_SUITE_TETE.match(s, m.end()).end() - m.end()


def _source_tete(tete: str) -> dict[str, Any]:
    """Le texte modificatif cité en tête d'une clause et sa date (la plus récente citée :
    « … de la loi n° 2018-1317 …, dans sa rédaction résultant … de la loi n° 2026-103 … »)."""
    dates = _textes_dates(tete)
    s = " ".join(tete.split()).strip(" ,:;")
    return {"source": (s[:200] or None) if dates else None,
            "source_date": max(dates) if dates else None}


def _articles_tete(s: str) -> set[str]:
    """Numéros d'articles du texte modificatif cités en tête (« article 40 II et 41 II ») :
    « le I de l'article 40 », dans le sujet, est alors celui de ce texte, pas du code."""
    out: set[str] = set()
    for m in RE_ART_TETE.finditer(s):
        out.update(x for x in m.groups() if x)
    return out


def _phrases(nota: str) -> list[tuple[int, int]]:
    fins = [0] + [m.end() for m in _FIN_PHRASE_NOTA.finditer(nota)] + [len(nota)]
    return [(a, b) for a, b in zip(fins, fins[1:]) if b > a]


def _phrase_de(phrases: list[tuple[int, int]], i: int) -> tuple[int, int]:
    for a, b in phrases:
        if a <= i < b:
            return a, b
    return phrases[-1] if phrases else (0, 0)


def _d(iso: Optional[str]) -> Optional[date]:
    return date.fromisoformat(iso) if iso else None


def _dates_jour(s: str) -> list[tuple[int, int, date]]:
    out = []
    for m in _JOUR.finditer(s):
        iso = date_iso(*m.groups())
        if iso:
            out.append((m.start(), m.end(), date.fromisoformat(iso)))
    return out


def _nature(fait: str, groupe: str) -> Optional[str]:
    """Nature d'une paire pour la question : l'exercice par son participe le plus proche
    de la date (« exercices ouverts à compter du », « clos le »)."""
    if fait == "exercice":
        ms = list(re.finditer(r"(?:exercices?|périodes?\s+d['’]imposition)\s+(?:comptables?\s+)?"
                              r"(?P<p>clos|ouvert\w*|arrêté\w*|en\s+cours)", groupe, re.I))
        if ms:
            p = ms[-1]["p"].lower()
            if p.startswith("clos") or p.startswith("arrêt"):
                return "exercice_clos"
            if p.startswith("ouvert"):
                return "exercice_ouvert"
        return "exercice"
    return {"imposition": "imposition", "opération": "operation", "contrat": "contrat"}.get(fait)


#: Ce qui précède le sujet sans en être : « art. 15 : », « Toutefois, » ; ce qui le suit :
#: l'auxiliaire du verbe (« ces dispositions sont applicables »).
RE_SUJET_TETE = re.compile(r"^\s*(?:art(?:icle|\.)\s*[\w-]+(?:\s*\(?[IVX]+\b\)?)?(?:\s+[A-Z]\b)?\s*:\s*|"
                           r"(?:Toutefois|Par\s+ailleurs|En\s+outre|Cependant)\s*,\s*|\(\d\)\s*)+", re.I)
RE_SUJET_QUEUE = re.compile(r"[\s,]+(?:(?:ne|n['’])\s*)?(?:sont|est|seront|sera|restent|reste|"
                            r"demeurent|demeure)?\s*$", re.I)
RE_REF_SOURCE_AVANT = re.compile(r"(?:dudit|ledit|du\s+même|ce\s+même|de\s+cet)\s*$", re.I)


#: Marque d'un élément de liste devant le sujet : « A.- », « IV.-», « 3° », « 113 IV : ».
RE_MARQUE_LISTE = re.compile(r"^\s*(?:[\"«.]\s*)*(?:(?:\d+\s+)?[IVX]+(?:\s*,\s*[IVX]+)*\s*:|"
                             r"(?:[IVX]+|(?-i:[A-H])|\d+°)\s*(?:\.\s*[-―–]|\.-|-|\)|\.)?\s*:?)\s*(?=\S)",
                             re.I)


def _sujet(texte: str) -> str:
    s = re.sub(r"^\W*NOTA\s*(?:\(\d\))?\s*:?\s*|^\s*\(NOR\s*:[^)]*\)\s*,?\s*", "", texte, flags=re.I)
    s = RE_SUJET_TETE.sub("", s)
    s = re.sub(r"^\s*[-–\"«.]+\s*", "", s)
    m = RE_MARQUE_LISTE.match(s)
    if m and re.match(r"(?:les?|la|l['’]|ces|cet|cette)\b", s[m.end():], re.I):
        s = s[m.end():]
    s = re.sub(r",\s*dans\s+(?:leur|sa)\s+rédaction\s+(?:issue|résultant)[^,]*,", " ", s)
    return " ".join(RE_SUJET_QUEUE.sub("", s).strip(" ,;:-").split())


def _portee(sujet: str, num: Optional[str], *, cite_source: bool = False,
            articles_source: Iterable[str] = ()) -> tuple[Portee, list[str]]:
    """Portée d'une clause d'après son sujet, rapporté au numéro de l'article qui porte le NOTA.

    `cite_source` : la clause commence par citer le texte modificatif (« Loi … art. 15 : »,
    « Conformément au II de l'article 63 de la loi … , ») ; une subdivision nue qui suit
    (« Le I s'applique… ») est alors celle de ce texte, pas de l'article du code.
    `articles_source` : les articles de ce texte cités en tête (« article 40 II et 41 II : Le
    I de l'article 40 s'applique… »)."""
    s = sujet
    source = set(articles_source) - ({num_norme(num)} if num else set())
    pa = RE_PRESENT_ARTICLE.search(s)
    if pa:
        # « Les dispositions du présent article », « le II du présent article ».
        if RE_SUJET_PARTIE.match(s[:pa.start()]) and not RE_SUJET_ARTICLE.match(s):
            return "partie", []
        return "article", []
    refs = [m for m in RE_ARTICLE_CGI.finditer(s)
            if not (m["suite"] and re.match(r"\s+(?:de\s+la\s+loi|de\s+l['’]\s*ordonnance|du\s+décret|"
                                            r"précité|dudit|de\s+la\s+présente|du\s+même|"
                                            r"de\s+ce\s+même)", m["suite"], re.I))
            and not RE_REF_SOURCE_AVANT.search(s[:m.start()])
            and num_norme(m["num"]) not in source
            # « l'article 42 I », la tête citant « l'article 42 II de la loi » : un article du
            # texte modificatif et sa subdivision, pas l'article 42 du code.
            and not (re.fullmatch(r"\d+\s+[IVX]+", m["num"].strip()) and m["num"].split()[0] in source)]
    if refs and num:
        propres = [m for m in refs if num_norme(m["num"]) == num_norme(num)]
        if not propres:
            return "autre_article", [f"sujet : un autre article ({refs[0]['num']})"]
        avant = s[:propres[0].start()]
        if RE_SUJET_PARTIE.match(avant) and not RE_SUJET_SOURCE.search(avant):
            return "partie", []
        return "article", []
    if not s or RE_SUJET_ARTICLE.match(s):
        return "article", []
    # « les dispositions du second alinéa du I telles qu'elles résultent du 4° du I dudit
    # article » : une partie de l'article du code, telle que le texte cité l'a modifiée.
    mp = RE_MODIFIEE_PAR.search(s)
    if mp and RE_SUJET_PARTIE.match(s) and not RE_SUJET_SOURCE.search(s[:mp.start()]):
        return "partie", []
    if RE_SUJET_SOURCE.search(s):
        return "article", ["sujet : des dispositions du texte modificatif, lues comme celles "
                           "qui ont produit cette rédaction"]
    if RE_SUJET_PARTIE.match(s):
        if cite_source:
            return "article", ["sujet : une subdivision du texte modificatif cité en tête, lue "
                               "comme les dispositions qui ont produit cette rédaction"]
        return "partie", []
    return "article", ["sujet non reconnu, lu comme l'article"]


_MOIS = ("janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|"
         "novembre|décembre|decembre")


def _intro_de_liste(nota: str, phrases: list[tuple[int, int]], a: int) -> Optional[str]:
    """L'introduction d'une liste dont la phrase en `a` est un élément : en remontant les
    éléments qui finissent par « ; », la phrase qui finit par « : ». None sinon."""
    k = next((i for i, (x, _) in enumerate(phrases) if x == a), None)
    if k is None:
        return None
    j = k - 1
    while j >= 0:
        t = nota[phrases[j][0]:phrases[j][1]].rstrip()
        if not t:
            j -= 1
            continue
        if t.endswith(":"):
            return t
        if not t.endswith(";"):
            return None
        j -= 1
    return None


def _portee_abrogation(portee: Portee, lecture: list[str], effet: str, sujet: str
                       ) -> tuple[Portee, list[str]]:
    """Une abrogation ne vaut pour l'article entier que si son sujet le désigne (« L'article
    1387 A est abrogé », « Ces dispositions sont abrogées ») : une subdivision nue (« les
    dispositions du b sexies seront abrogées ») est lue comme partielle, quelle que soit la
    lecture du sujet par ailleurs. Lire l'abrogation d'une partie comme celle de l'article
    rendrait « aucune rédaction » à tort."""
    if effet == "abrogation" and portee == "article" and sujet and not RE_SUJET_ARTICLE.match(sujet) \
            and RE_SUJET_PARTIE.match(sujet):
        return "partie", [x for x in lecture if not x.startswith("sujet : une subdivision")] + [
            "abrogation d'une subdivision nue : lue comme partielle"]
    return portee, lecture


def _verbe(avant: str) -> Optional[re.Match]:
    """Le verbe d'application le plus proche avant le fait, dans la clause."""
    ms = list(RE_VERBE.finditer(avant))
    return ms[-1] if ms else None


def _effet(m: re.Match) -> Effet:
    if m["neg"]:
        return "ne_s_applique_pas"
    if m["abrog"]:
        return "abrogation"
    if m["maint"]:
        return "maintien"
    return "s_applique"


def _textes_dates(s: str) -> list[date]:
    """Dates des textes cités (« loi n° … du 29 décembre 2012 ») : bornes basses d'une date
    relative à leur publication ou fixée par un décret à venir."""
    out = []
    for m in RE_MASQUE.finditer(s):
        for _, _, d in _dates_jour(m.group(0)):
            out.append(d)
    return out


_INTRO_JOUR = [
    ("a_compter", re.compile(r"(?:à\s+compter|à\s+partir)\s+du\s*$|(?:depuis|dès)\s+le\s*$", re.I)),
    ("apres", re.compile(r"(?:après\s+le|postérieurement\s+au)\s*$", re.I)),
    ("jusqu_au", re.compile(r"jusqu['’]au\s*$", re.I)),
    ("avant", re.compile(r"(?:avant\s+le|antérieurement\s+au)\s*$", re.I)),
    ("entre", re.compile(r"entre\s+le\s*$|\bdu\s*$", re.I)),
    ("second", re.compile(r"\bet\s+le\s*$|\bau\s*$", re.I)),
    ("jour", re.compile(r"\b(?:le|au)\s*$", re.I)),
]


def _borne_jour(intro: str) -> str:
    for nom, rx in _INTRO_JOUR:
        if rx.search(intro):
            return nom
    return "a_compter"


#: Après une année : la fin d'un intervalle, ou « et suivantes ».
RE_ANNEE_FIN = re.compile(
    r"^\s*(?:(?:à|au)\s+(?:l['’]année\s+|titre\s+de\s+)?|et\s+(?:de\s+|à\s+)?(?:l['’]année\s+)?)"
    r"(?P<a2>(?:19|20)\d{2})\b", re.I)
RE_ANNEE_SUIV = re.compile(r"^\s*(?:,\s*)?(?:et\s+(?:des|les)\s+(?:années|exercices)\s+suivant\w*|"
                           r"et\s+suivant\w*)", re.I)


def relations(nota: Optional[str], *, num: Optional[str] = None) -> Lecture:
    """Les relations fait-date d'un `NOTA`, clause par clause. Déterministe.

    `num` : le numéro de l'article qui porte le NOTA, pour la portée (« l'article
    1518 ter » cité dans le NOTA de 1468 bis est un autre article).

    Les paires viennent de `faits_dates` (EVAL-04), inchangé ; ce module lit autour
    d'elles le verbe, la borne, l'effet et la portée. Une date que la source ne
    donne pas (fixée par décret, relative à la publication) devient une relation
    à borne `decret` ou `publication`, sans date, avec le plancher et le plafond
    que la clause écrit."""
    if not nota:
        return Lecture()
    fiscal = bool(_motifs(nota))
    phrases = _phrases(nota)
    paires = faits_dates(nota)
    out: list[Relation] = []
    ecartees: collections.Counter[str] = collections.Counter()
    vues: set[tuple[int, int]] = set()            # phrases qui portent une relation datée
    for i, p in enumerate(paires):
        a, b = _phrase_de(phrases, p.debut)
        phrase = nota[a:b]
        groupe = nota[p.debut:p.fin]
        apres = nota[p.fin:b]
        # Le fait de la relation est le nom le plus proche de la date (EVAL-04 rend le premier
        # du groupe : « les livraisons de biens …, s'appliquent aux opérations dont… »).
        noms = [m for m in RE_FAIT.finditer(groupe)]
        noyau = p.debut + (noms[-1].start() if noms else 0)
        avant = nota[a:noyau]
        # Le verbe précède le fait, forme nominale comprise (« Dispositions applicables aux
        # opérations réalisées… », « (1) Dispositions abrogées à compter des impositions… »).
        verbe = _verbe(avant)
        intro_liste = None
        if verbe is None:
            # Élément d'une liste : « Le présent article est applicable : a) A compter de
            # l'imposition des revenus de l'année 2010 … ; b) Aux revenus perçus… ».
            intro_liste = _intro_de_liste(nota, phrases, a)
            if intro_liste is not None:
                verbe = _verbe(intro_liste)
        if verbe is None:
            ecartees["sans verbe d'application avant le fait (délai, condition, règle de fond)"] += 1
            continue
        effet = _effet(verbe)
        # Ce qui sépare le verbe du fait : « au plus tard », « pour la première fois »,
        # « à l'exception de celles pour lesquelles ».
        zone = avant[verbe.start():] if intro_liste is None else intro_liste[verbe.start():] + avant
        entre_verbe_et_fait = avant[verbe.end():] if intro_liste is None else avant
        if RE_EXCEPTION.search(entre_verbe_et_fait):
            effet = "exception"
        lecture: list[str] = []
        # Sujet : après la disposition citée en tête, jusqu'au verbe.
        source = avant if intro_liste is None else intro_liste
        ft = _fin_tete(source[:verbe.start()])
        brut = source[ft:verbe.start()]
        sujet_net = _sujet(brut)
        if intro_liste is not None:
            lecture.append("élément d'une liste : verbe et sujet lus dans son introduction")
        portee, lp = _portee(sujet_net, num, cite_source=bool(ft) or bool(RE_SUJET_TETE.match(brut)),
                             articles_source=_articles_tete(source[:ft]))
        portee, lp = _portee_abrogation(portee, lp, effet, sujet_net)
        lecture += lp
        # Type : celui du nom le plus proche de la date (« plus-values réalisées au titre des
        # cessions intervenues à compter du … » : une cession) ; un exercice du groupe l'emporte,
        # comme dans EVAL-04 (« versements effectués au titre des exercices ouverts … »).
        # Les noms pris dans une relative (« aux impositions dont le fait générateur intervient… »,
        # « aux opérations pour lesquelles le fait générateur de la taxe intervient… », « aux
        # acquisitions … ayant fait l'objet d'une déclaration de chantier ») qualifient le nom qui
        # la précède : c'est lui, le fait.
        i = len(noms) - 1
        rel = RE_RELATIVE.search(groupe, noms[0].end()) if noms else None
        if rel is not None:
            avant_rel = [k for k, m in enumerate(noms) if m.end() <= rel.start()]
            if avant_rel:
                i = avant_rel[-1]
        typ = p.fait if p.fait == "exercice" or not noms else _TYPE[next(
            k for k, v in noms[i].groupdict().items() if v)]
        nature = _nature(typ, groupe)
        nom = noms[i].group(0) if noms else p.nom
        # La date et ce qui l'introduit : dans le groupe, après le dernier nom de fait.
        kw: dict[str, Any] = {}
        borne: str
        if p.renvoi:
            # « à compter de cette date » : la date dite plus haut. Si elle est elle-même
            # un plafond (« à une date fixée par décret, au plus tard le … »), la date de
            # départ est inconnue, au plus tard celle-là.
            contexte = nota[max(0, a - 400):p.debut]
            if RE_DECRET.search(phrase) or RE_DECRET.search(contexte[-300:]):
                if RE_AU_PLUS_TARD.search(phrase) or RE_AU_PLUS_TARD.search(contexte[-300:]):
                    borne, kw = "au_plus_tard", {"plafond": _d(p.date)}
                else:
                    borne = "decret"
            else:
                borne, kw = "a_compter", {"du": _d(p.date)}
                lecture.append("« à compter de cette date » : la date dite plus haut")
        elif p.date:
            dj = _dates_jour(groupe)
            if not dj:
                ecartees["date non relue"] += 1
                continue
            s_d, e_d, d = dj[-1]
            intro = groupe[:s_d]
            borne = _borne_jour(intro)
            if borne == "second":
                # Seconde date d'un intervalle (« entre le … et le … », « du … au … ») : lue
                # avec la première, sauf si celle-ci n'a pas d'année (« entre le 1er janvier
                # et le 31 décembre 2005 ») : EVAL-04 ne l'a pas lue, l'intervalle se lit ici.
                m1 = re.search(rf"(?:entre\s+le|\bdu)\s+(\d{{1,2}})\s*(?:er)?\s+({_MOIS})\s*"
                               r"(?:inclus\s*)?(?:et\s+le|au)\s*$", intro, re.I)
                d1 = _d(date_iso(m1[1], m1[2], str(d.year))) if m1 else None
                if d1 is None or d1 > d:
                    ecartees["seconde date d'un intervalle, lue avec la première"] += 1
                    continue
                borne, kw = "entre", {"du": d1, "au": d}
                lecture.append("intervalle sans année à sa première date : l'année de la seconde")
            elif borne == "entre":
                fin2 = _dates_jour(apres[:60])
                m2 = re.match(r"^\s*(?:inclus\s*)?(?:et\s+le|au|et\s+jusqu['’]au)\s+", apres)
                if m2 and fin2 and fin2[0][0] == m2.end():
                    kw = {"du": d, "au": fin2[0][2]}
                else:
                    borne, kw = "a_compter", {"du": d}
            elif borne == "a_compter":
                m2 = re.match(r"^\s*(?:inclus\s*)?,?\s*(?:et\s+)?jusqu['’]au\s+", apres)
                fin2 = _dates_jour(apres[:80])
                if m2 and fin2 and fin2[0][0] == m2.end():
                    borne, kw = "entre", {"du": d, "au": fin2[0][2]}
                else:
                    kw = {"du": d}
            elif borne == "apres":
                kw = {"du": d + timedelta(days=1)}
            elif borne == "jusqu_au":
                if re.search(rf"(?:à\s+compter|à\s+partir)\s+du\s+{DATE_TXT}\s*(?:inclus\s*)?,?\s*(?:et\s+)?"
                             r"jusqu['’]au\s*$", intro, re.I):
                    # « à compter du 31 décembre 2020 jusqu'au 31 décembre 2022 » : lue avec la
                    # première date, en intervalle.
                    ecartees["seconde date d'un intervalle, lue avec la première"] += 1
                    continue
                kw = {"au": d}
            elif borne == "avant":
                kw = {"au": d - timedelta(days=1)}
            else:                                   # « clos le 31 décembre 2020 »
                kw = {"du": d, "au": d}
            # Plafond : « à compter d'une date fixée par décret, et au plus tard aux impositions
            # dont le fait générateur intervient à compter du 1er janvier 2025 ».
            if borne == "a_compter" and RE_AU_PLUS_TARD.search(zone + intro):
                borne, kw = "au_plus_tard", {"plafond": d}
        else:
            y = p.annee
            suite = apres
            m2 = RE_ANNEE_FIN.match(suite)
            if RE_ANNEE_SUIV.match(suite) or re.search(r"(?:à\s+compter|à\s+partir)\s+d", zone + groupe, re.I) \
                    or RE_PREMIERE_FOIS.search(zone + groupe):
                borne, kw = "annee_debut", {"annee_du": y}
            elif m2 and int(m2["a2"]) >= y:
                borne, kw = "annees", {"annee_du": y, "annee_au": int(m2["a2"])}
            elif re.search(r"(?:19|20)\d{2}\s+(?:à|et\s+(?:de\s+)?)\s*$", groupe[:groupe.rfind(str(y))]):
                # Seconde année d'un intervalle déjà lu (« de 2026 et de 2027 ») : EVAL-04 rend
                # la dernière ; la première est dans le groupe.
                y1 = int(re.findall(r"((?:19|20)\d{2})", groupe)[-2])
                borne, kw = "annees", {"annee_du": y1, "annee_au": y}
            elif effet in ("ne_s_applique_pas", "maintien", "exception"):
                # « ne s'applique pas à l'établissement des bases d'imposition de l'année 2027 » :
                # cette année-là, pas les suivantes.
                borne, kw = "annees", {"annee_du": y, "annee_au": y}
            else:
                borne, kw = "annee_debut", {"annee_du": y}
                lecture.append(f"« au titre de {y} » sans « à compter » : lu comme la première "
                               "année d'application (la rédaction vaut jusqu'à la suivante)")
        if borne in ("decret", "au_plus_tard"):
            pl = RE_COMPRISE.search(phrase)
            dates_textes = _textes_dates(nota)
            if pl:
                kw["plancher"] = _d(date_iso(*pl.groups()[1:4]))
                if borne == "decret":
                    borne, kw["plafond"] = "au_plus_tard", _d(date_iso(*pl.groups()[5:8]))
            elif dates_textes:
                kw["plancher"] = min(dates_textes)
        vues.add((a, b))
        out.append(Relation(fait=typ, nature=nature, nom=nom, borne=borne, effet=effet,
                            portee=portee, sujet=sujet_net or None,
                            lecture=lecture, debut=a, fin=b, extrait=phrase.strip(),
                            **_source_tete(source[:ft]), **kw))
    # Clauses sans date écrite : décret à venir, publication. Une phrase qui a déjà sa
    # relation datée n'en reçoit pas d'autre.
    for a, b in phrases:
        if (a, b) in vues:
            continue
        phrase = nota[a:b]
        dec, pub = RE_DECRET.search(phrase), RE_PUBLICATION.search(phrase)
        plafond_renvoi = None
        if not (dec or pub) and RE_CETTE_DATE.search(phrase):
            # « Ces dispositions entrent en vigueur à une date fixée par décret et au plus tard le
            # 1er janvier 2008. Il est applicable aux dépenses exposées au cours des exercices
            # clos après cette date d'entrée en vigueur. » : la date est celle du décret.
            prec = nota[max(0, a - 300):a]
            dec = RE_DECRET.search(prec)
            if dec:
                pt = re.search(rf"au\s+plus\s+tard\s+le\s+({DATE_TXT})", prec, re.I)
                plafond_renvoi = _d(date_iso(*pt.groups()[1:4])) if pt else None
        if not (dec or pub):
            continue
        faits = [m for m in RE_FAIT.finditer(phrase)]
        verbe = None
        fait = None
        for m in faits:
            v = _verbe(phrase[:m.start()])
            if v is not None:
                verbe, fait = v, m
                break
        if fait is None:
            continue
        # Un exercice nommé après le verbe l'emporte, comme dans EVAL-04 (« aux dépenses
        # exposées au cours des exercices clos après cette date »).
        exercices = [m for m in faits if m.start() >= fait.start() and m.group("exercice")]
        if exercices:
            fait = exercices[-1]
        typ = _TYPE[next(k for k, v in fait.groupdict().items() if v)]
        ft = _fin_tete(phrase[:verbe.start()])
        brut = phrase[ft:verbe.start()]
        sujet = _sujet(brut)
        effet = _effet(verbe)
        portee, lp = _portee(sujet, num, cite_source=bool(ft) or bool(RE_SUJET_TETE.match(brut)),
                             articles_source=_articles_tete(phrase[:ft]))
        portee, lp = _portee_abrogation(portee, lp, effet, sujet)
        borne = "decret" if dec and (not pub or dec.start() < pub.start()) else "publication"
        kw: dict[str, Any] = {}
        pl = RE_COMPRISE.search(phrase)
        pt = re.search(rf"au\s+plus\s+tard\s+(?:le|au)\s+({DATE_TXT})", phrase, re.I)
        fixee = RE_DATE_FIXEE.search(nota[b:b + 300]) if borne == "decret" else None
        if fixee:
            # « Cette date a été fixée par l'article 1 du décret n° 2013-1006 du 12 novembre
            # 2013 au 1er janvier 2014. » : le NOTA dit lui-même la date du décret.
            borne, kw = "a_compter", {"du": _d(date_iso(*fixee.groups()[1:4]))}
            lp = lp + ["date fixée par décret, que le NOTA donne dans la phrase suivante"]
        elif pl and borne == "decret":
            borne = "au_plus_tard"
            kw = {"plancher": _d(date_iso(*pl.groups()[1:4])), "plafond": _d(date_iso(*pl.groups()[5:8]))}
        elif (pt or plafond_renvoi) and borne == "decret":
            borne, kw = "au_plus_tard", {"plafond": _d(date_iso(*pt.groups()[1:4])) if pt else plafond_renvoi}
            if not pt:
                lp = lp + ["« cette date » : la date fixée par décret dite plus haut, et son plafond"]
        if borne in ("decret", "publication", "au_plus_tard") and "plancher" not in kw:
            dates_textes = _textes_dates(nota)
            if dates_textes and not RE_EN_COURS.search(phrase):
                kw["plancher"] = min(dates_textes)
        out.append(Relation(fait=typ, nature=_nature(typ, phrase[fait.start():]), nom=fait.group(0),
                            borne=borne, effet=effet, portee=portee,
                            sujet=sujet or None, lecture=lp, debut=a, fin=b,
                            **_source_tete(phrase[:ft]),
                            extrait=phrase.strip(), **kw))
    # Deux paires d'une même règle (« au titre de 2026 et de 2027 ») rendent la même relation.
    uniques: dict[tuple, Relation] = {}
    for r in out:
        uniques.setdefault((r.debut, r.nature, r.borne, r.du, r.au, r.annee_du, r.annee_au,
                            r.plafond, r.effet), r)
    out = sorted(uniques.values(), key=lambda r: (r.debut, r.fin))
    return Lecture(relations=out, paires=len(paires), ecartees=dict(ecartees), motif_fiscal=fiscal)


# ---------------------------------------------------------------------------
# Règle de sélection : la rédaction d'une chronique qui s'applique à un fait daté
# ---------------------------------------------------------------------------

#: Issue de la sélection. `nota` : le NOTA de la rédaction désignée couvre le fait ;
#: `vigueur` : aucun NOTA ne rattache ce fait, la rédaction est celle en vigueur à sa
#: date ; `survie` : la rédaction suivante ne s'applique, d'après son NOTA, qu'à des faits
#: postérieurs, l'ancienne régit donc encore ce fait ; `aucune` : aucune rédaction ne
#: s'applique (fait antérieur à la première, ou postérieur à l'abrogation) ;
#: `non_determinable` : avec son motif.
Issue = Literal["nota", "vigueur", "survie", "aucune", "non_determinable"]
MotifFait = Literal[
    "nota_non_lu",                 # base rejouée avant DATA-13 : le NOTA n'a pas été lu
    "nota_illisible",              # motif fiscal, mais aucune règle d'application lue
    "date_par_decret",             # date de départ fixée par décret (plafond éventuel non atteint)
    "date_relative_publication",   # relative à la publication du texte : la base n'a pas le JO
    "nature_differente",           # le NOTA rattache l'application à une autre nature de fait
    "seconde_nature",              # couvre ce fait, mais une autre règle du NOTA vise tout ou partie
                                   # de l'article pour une autre nature de fait, où la question ne
                                   # situe pas le fait (DATA-19)
    "portee_partielle",            # une partie de l'article seulement, dans un sens que la vigueur contredit
    "nota_contradictoire",         # plusieurs règles du même NOTA rendent des sens contraires
    "exclu_par_le_nota",           # « ne s'applique pas » à ce fait : rien ne dit ce qui s'applique
    "borne_de_fin",                # le NOTA borne l'application à des faits antérieurs à celui-ci
    "annee_coupee",                # le fait est une année que la date du NOTA, ou la vigueur, coupe
    "abrogee",                     # NOTA qui couvre le fait, mais rédaction abrogée avant lui
    "vigueur_non_determinable",    # la vigueur à la date du fait n'est pas déterminable
    "trou_dans_la_chronique",      # aucune rédaction en vigueur à la date du fait, et pas de survie
    "retroactivite_incertaine",    # couvre un fait antérieur à sa vigueur par une date de départ
                                   # antérieure au 1er janvier de l'année qui précède le texte
]
Statut = Literal["couvre", "posterieur", "pas_encore", "borne_de_fin", "exclu", "abroge", "muet",
                 "indetermine"]


class RedactionChronique(_Modele):
    """Une rédaction telle que la règle la lit : bornes de vigueur, état, NOTA."""

    node_id: str
    num: Optional[str] = None
    fond: Optional[str] = None
    etat: Optional[str] = None
    debut: Optional[_dt.date] = None
    fin: Optional[_dt.date] = None
    nota: Optional[str] = Field(default=None, description="None : non lu ; '' : sans NOTA")


class Etape(_Modele):
    """Une rédaction du parcours, de la plus récente à celle qui décide."""

    node_id: str
    statut: Statut
    raison: str


class ApplicationAuFait(_Modele):
    """Quelle rédaction de la chronique s'applique au fait, et pourquoi."""

    fait: FaitGenerateur
    issue: Issue
    redaction: Optional[str] = Field(default=None, description="node_id de la rédaction désignée")
    motif: Optional[MotifFait] = None
    explication: str
    relations: list[Relation] = Field(
        default_factory=list, description="les règles du NOTA qui fondent l'issue, avec leur phrase")
    reserves: list[str] = Field(
        default_factory=list, description="exceptions que le NOTA pose sur un autre fait (« à "
                                          "l'exception de celles pour lesquelles une promesse… ») : "
                                          "non évaluées, à restituer")
    parcours: list[Etape] = Field(default_factory=list)


#: Vigueur d'une rédaction à un jour : ('en_vigueur' | 'hors_vigueur' | 'indeterminee', motif).
Vigueur = Callable[[RedactionChronique, date], tuple[str, Optional[str]]]
_EN_VIGUEUR = {"VIGUEUR", "VIGUEUR_ETEN", "VIGUEUR_NON_ETEN", "VIGUEUR_DIFF"}


def vigueur_simple(r: RedactionChronique, d: date) -> tuple[str, Optional[str]]:
    """La règle de `pit._VALIDITY`, sans les fenêtres consignées : pour les tests et la mesure.
    `PointInTime.application_au_fait` passe la sienne (`qualify_reason`)."""
    if r.debut is None:
        return ("hors_vigueur", None) if r.fin is not None and r.fin <= d else ("indeterminee",
                                                                               "validite_indeterminee")
    if r.debut > d:
        return "hors_vigueur", None
    if r.fin is not None:
        return ("en_vigueur", None) if r.fin > d else ("hors_vigueur", None)
    return ("en_vigueur", None) if (r.etat or "") in _EN_VIGUEUR else ("indeterminee", "validite_indeterminee")


def _ensemble(x: Relation) -> tuple[Optional[date], Optional[date]]:
    """Les jours de faits que couvre une relation à bornes écrites, bornes incluses."""
    if x.annee_du is not None or x.annee_au is not None:
        return (date(x.annee_du, 1, 1) if x.annee_du else None,
                date(x.annee_au, 12, 31) if x.annee_au else None)
    return x.du, x.au


Verdict = Literal["dedans", "avant", "apres", "coupe", "decret", "publication"]


def _verdict(x: Relation, lo: date, hi: date) -> Verdict:
    """Où tombe le fait `[lo, hi]` par rapport aux faits que la relation vise."""
    if x.borne in ("decret", "publication"):
        if x.plancher and hi < x.plancher:
            return "avant"
        return x.borne                                   # type: ignore[return-value]
    if x.borne == "au_plus_tard":
        if x.plafond and lo >= x.plafond:
            return "dedans"
        if x.plancher and hi < x.plancher:
            return "avant"
        return "decret"
    s_lo, s_hi = _ensemble(x)
    if s_lo is not None and hi < s_lo:
        return "avant"
    if s_hi is not None and lo > s_hi:
        return "apres"
    if (s_lo is None or lo >= s_lo) and (s_hi is None or hi <= s_hi):
        return "dedans"
    return "coupe"


def _plancher(r: RedactionChronique, rels: list[Relation]) -> Optional[date]:
    """Le premier jour de fait que la rédaction pourrait régir, quelle que soit la lecture de son
    NOTA : son entrée en vigueur, les dates de départ et planchers lus, les dates des textes cités.
    None si le NOTA vise des faits « en cours » (sans borne basse) ou si rien ne date."""
    if r.nota and RE_EN_COURS.search(r.nota):
        return None
    cands = [d for d in [r.debut] + _textes_dates(r.nota or "") if d]
    for x in rels:
        s_lo, _ = _ensemble(x)
        cands += [d for d in (s_lo, x.plancher, x.plafond) if d]
    return min(cands) if cands else None


def _phrase_regle(x: Relation) -> str:
    return f"« {x.extrait} »"


def _statut(r: RedactionChronique, fait: FaitGenerateur, precedente: Optional[RedactionChronique]
            ) -> tuple[Statut, Optional[str], str, list[Relation], list[str]]:
    """Statut d'une rédaction pour le fait : (statut, motif, raison, relations, réserves)."""
    lo, hi = fait.jours()
    if r.nota is None:
        if (r.fond or "").lower() == "kali":
            return "muet", None, "la source ne porte pas de NOTA à part (KALI)", [], []
        return ("indetermine", "nota_non_lu", "NOTA non lu en base (LEGI rejoué avant DATA-13 : "
                "`build --fond legi --force`)", [], [])
    if not r.nota.strip():
        return "muet", None, "sans NOTA", [], []
    st, motif, raison, rel, reserves = _statut_nota(r, fait)
    recopie = _recopie(r, precedente)
    if recopie:
        # NOTA recopié de la rédaction précédente : il date la modification d'avant. Ses règles
        # valent encore pour le contenu qu'elle a produit, mais cette rédaction-ci n'est entrée
        # en vigueur qu'à sa date : elle couvre le fait seulement s'il la suit. Recopié par ses
        # règles (DATA-19) : reformulé ou augmenté de mentions sans règle, il n'apporte aucune
        # règle que le NOTA précédent n'ait déjà (même fait, borne, effet, portée, date de texte).
        raison = recopie + " ; " + raison
        if (st == "couvre" or motif == "seconde_nature") and r.debut is not None and r.debut > lo:
            if r.debut > hi:
                return ("pas_encore", None, raison + " ; mais la rédaction n'entre en vigueur "
                        "qu'après le fait", rel, reserves)
            if st == "couvre":
                return ("indetermine", "annee_coupee", raison + " ; mais la rédaction entre en "
                        "vigueur dans l'année du fait", rel, reserves)
    return st, motif, raison, rel, reserves


def _cle_regle(x: Relation) -> tuple:
    """Ce qui fait qu'une règle est la même d'un NOTA à l'autre, quelle que soit sa rédaction."""
    return (x.fait, x.nature, x.borne, x.du, x.au, x.annee_du, x.annee_au, x.plafond, x.plancher,
            x.effet, x.portee, x.source_date)


def regles_recopiees(nota: Optional[str], nota_precedent: Optional[str], *,
                     num: Optional[str] = None) -> bool:
    """Vrai si toutes les règles de `nota` (au moins une) se lisent déjà dans `nota_precedent`
    (`_cle_regle`), quelle que soit leur rédaction, et s'il n'y a pas plus de paires (fait,
    date) que lui : le NOTA n'apporte rien sur les faits, il recopie les règles qui datent la
    modification d'avant (DATA-19). Une seule règle nouvelle, de quelque nature qu'elle soit,
    et c'est elle qui date la rédaction (NOTA cumulatif) : faux. Une paire de plus, même que
    la grammaire ne lit pas en règle (« Pour l'imposition des revenus de l'année 2001, le
    montant de l'impôt … est réduit de 5 % », art. 197), peut dater la rédaction : faux."""
    if not (nota or "").strip() or not (nota_precedent or "").strip():
        return False
    ici = relations(nota, num=num)
    if not ici.relations:
        return False
    avant = relations(nota_precedent, num=num)
    cles = {_cle_regle(x) for x in avant.relations}
    return ici.paires <= avant.paires and all(_cle_regle(x) in cles for x in ici.relations)


def _recopie(r: RedactionChronique, precedente: Optional[RedactionChronique]) -> Optional[str]:
    """« NOTA recopié … » si le NOTA de `r` reprend celui de la précédente, à l'identique ou
    par toutes ses règles ; None sinon."""
    if precedente is None or not (precedente.nota or "").strip():
        return None
    if precedente.nota.strip() == (r.nota or "").strip():
        return "NOTA recopié de la rédaction précédente"
    if regles_recopiees(r.nota, precedente.nota, num=r.num):
        return ("NOTA recopié de la rédaction précédente par ses règles : chacune y est déjà, au "
                "même fait, à la même date, pour le même texte, et il n'en ajoute aucune")
    return None


def _statut_nota(r: RedactionChronique, fait: FaitGenerateur
                 ) -> tuple[Statut, Optional[str], str, list[Relation], list[str]]:
    """Statut d'une rédaction à NOTA non vide, par les règles qu'on y lit."""
    lu = relations(r.nota, num=r.num)
    propres = [x for x in lu.relations if x.portee != "autre_article"]
    # Une exception (« à l'exception de celles pour lesquelles une promesse… ») ou un maintien
    # de l'ancienne règle (« le taux de 7 % reste applicable aux travaux … ayant fait l'objet
    # d'un devis accepté avant le … ») vise un sous-ensemble de faits défini par d'autres
    # conditions que la question ne porte pas : réserve à restituer, non évaluée.
    reserves = [x.extrait for x in propres if x.effet in ("exception", "maintien")]
    regles = [x for x in propres if x.effet not in ("exception", "maintien")]
    if not regles:
        if lu.motif_fiscal and not any(x.portee == "autre_article" for x in lu.relations):
            return ("indetermine", "nota_illisible", "NOTA à motif fiscal où aucune règle "
                    "d'application ne se lit", [], reserves)
        return "muet", None, "NOTA sans règle d'application qui vise cet article", [], reserves
    meme = [x for x in regles if fait.intervalle(x.nature or "") is not None]
    if not meme:
        natures = sorted({x.nature or x.fait for x in regles})
        return ("indetermine", "nature_differente", "le NOTA rattache l'application à : "
                + ", ".join(natures) + f" ; la question porte sur : {fait.nature}", regles, reserves)
    autres = [x for x in regles if fait.intervalle(x.nature or "") is None]
    # Une règle d'une autre nature qui écarte des faits (« elles ne s'appliquent pas aux
    # investissements que le contribuable justifie avoir pris l'engagement de réaliser avant
    # le … ») vise un sous-ensemble défini par un fait que la question ne porte pas : réserve,
    # comme une exception, restituée et non évaluée.
    reserves = reserves + [x.extrait for x in autres if x.effet == "ne_s_applique_pas"]
    st = _statut_meme_nature(r, fait, meme, reserves)
    if st[0] != "couvre":
        return st
    return _seconde_nature(st, fait, autres)


def _situe_par_l_ordre(fait: FaitGenerateur, x: Relation) -> bool:
    """Vrai si le fait tombe sans ambiguïté dans les faits que vise `x`, d'une autre nature.

    Seule déduction admise : un exercice s'ouvre avant de se clore, et une opération tombe
    dans un exercice ouvert avant elle et clos après elle. Un exercice ouvert le O, ou celui
    d'une opération du T, se clôt au plus tôt ce jour-là : « exercices clos à compter du D »,
    sans borne de fin, le couvre si O ≥ D (T ≥ D). Un exercice clos le C, ou celui d'une
    opération du T, s'est ouvert au plus tard ce jour-là : « exercices ouverts jusqu'au F »,
    sans borne de départ, le couvre si C ≤ F (T ≤ F). Rien d'autre ne se déduit : ni la durée
    d'un exercice, ni le rapport d'une imposition ou d'un contrat à un exercice."""
    if x.borne in ("decret", "publication", "au_plus_tard") or fait.date is None:
        return False
    s_lo, s_hi = _ensemble(x)
    if x.nature == "exercice_clos" and s_lo is not None and s_hi is None:
        plus_tot = (fait.date if fait.nature in ("exercice_ouvert", "operation") else None)
        return plus_tot is not None and plus_tot >= s_lo
    if x.nature == "exercice_ouvert" and s_hi is not None and s_lo is None:
        plus_tard = (fait.date if fait.nature in ("exercice_clos", "operation") else None)
        return plus_tard is not None and plus_tard <= s_hi
    return False


def _seconde_nature(st: tuple[Statut, Optional[str], str, list[Relation], list[str]],
                    fait: FaitGenerateur, autres: list[Relation]
                    ) -> tuple[Statut, Optional[str], str, list[Relation], list[str]]:
    """Un NOTA qui couvre le fait dans sa nature peut aussi rattacher tout ou partie de l'article
    à des faits d'une autre nature : « les 1° et 3° bis … s'appliquent aux exercices clos à
    compter du 31 décembre 2019 », à côté de « … aux investissements réalisés à compter du
    1er janvier 2019 » (244 quater E). Si la question ne situe pas le fait dans cette autre
    nature, la rédaction ne s'applique peut-être pas, ou pas en entier : non déterminable
    (DATA-19, EVAL-05). Une règle d'un texte plus ancien que celui qui décide date le contenu
    hérité (convention du NOTA cumulatif) : elle n'est pas opposée."""
    rel, reserves = st[3], list(st[4])
    d = max((x.source_date for x in rel if x.source_date), default=None)
    clauses = {(x.debut, x.fin) for x in rel}
    for x in autres:
        if x.effet not in ("s_applique", "abrogation"):
            continue
        if d is not None and x.source_date is not None and x.source_date < d:
            continue
        if x.effet == "s_applique" and _situe_par_l_ordre(fait, x):
            continue
        if x.effet == "s_applique" and (x.debut, x.fin) in clauses:
            # Même phrase que la règle qui décide : une condition de cette règle sur un autre
            # fait (« demandes … introduites à compter du 1er juillet 2019 portant sur des
            # revenus perçus à compter du 1er janvier 2018 », L251 ZF). Réserve, comme une
            # exception : restituée, non évaluée.
            reserves.append(f"condition sur un fait d'une autre nature ({x.nature or x.fait}), "
                            f"non évaluée : « {x.extrait} »")
            continue
        quoi = "une partie de l'article" if x.portee == "partie" else "l'article"
        verbe = "abroge" if x.effet == "abrogation" else "rattache aussi"
        return ("indetermine", "seconde_nature", f"le NOTA couvre ce fait, mais il {verbe} {quoi} "
                f"à des faits d'une autre nature ({x.nature or x.fait}), où la question ne situe "
                "pas le fait", rel + [x], reserves)
    return st[0], st[1], st[2], rel, reserves


def _statut_meme_nature(r: RedactionChronique, fait: FaitGenerateur, meme: list[Relation],
                        reserves: list[str]
                        ) -> tuple[Statut, Optional[str], str, list[Relation], list[str]]:
    """Statut par les règles du NOTA de la nature du fait (comparables à lui)."""
    verdicts = []
    for x in meme:
        flo, fhi = fait.intervalle(x.nature or "")
        verdicts.append((x, _verdict(x, flo, fhi)))
    par_effet = collections.defaultdict(list)
    for x, v in verdicts:
        par_effet[x.effet].append((x, v))
    # Ce qui écarte le fait ou l'abroge l'emporte.
    for effet in ("ne_s_applique_pas", "abrogation"):
        for x, v in par_effet.get(effet, []):
            if v in _INCERTAIN:
                return _incertain(x, v, reserves)
            if v != "dedans":
                continue
            if effet == "ne_s_applique_pas":
                return "exclu", "exclu_par_le_nota", "le NOTA écarte ce fait", [x], reserves
            if x.portee == "article":
                return "abroge", None, "le NOTA abroge la rédaction pour ce fait", [x], reserves
            return ("indetermine", "portee_partielle", "le NOTA abroge une partie de l'article "
                    "pour ce fait", [x], reserves)
    pos = par_effet.get("s_applique", [])
    if not pos:
        return "muet", None, "les règles du NOTA ne visent pas ce fait", [], reserves
    # NOTA cumulatif : les paragraphes s'ajoutent d'une rédaction à l'autre, chacun citant le
    # texte qui a modifié l'article. Le plus récent date cette rédaction-ci ; les plus anciens
    # datent le contenu qu'elle a hérité, qui doit aussi s'appliquer au fait.
    dates = {x.source_date for x, _ in pos if x.source_date}
    recente = max(dates) if len(dates) > 1 else None
    nouv = [(x, v) for x, v in pos if recente is None or x.source_date in (recente, None)]
    anciens = [(x, v) for x, v in pos if recente is not None and x.source_date not in (recente, None)]
    st = _statut_groupe(r, nouv, fait, reserves)
    if st[0] == "couvre" and anciens:
        bloquants = [(x, v) for x, v in anciens if v != "dedans"]
        if bloquants:
            x, v = bloquants[0]
            return ("indetermine", _MOTIF_INCERTAIN.get(v, "portee_partielle"),
                    "le NOTA couvre ce fait pour la dernière modification, mais une règle plus "
                    "ancienne qu'il recopie ne s'y applique pas encore, ou pas de façon "
                    "déterminable", st[3] + [x], reserves)
    if anciens and recente is not None:
        st = (st[0], st[1], st[2] + f" (règle du texte du {recente.isoformat()}, la plus récente du "
              "NOTA)", st[3], st[4])
    return st


_INCERTAIN = ("decret", "publication", "coupe")
_MOTIF_INCERTAIN = {"decret": "date_par_decret", "publication": "date_relative_publication",
                    "coupe": "annee_coupee"}


def _incertain(x: Relation, v: str, reserves: list[str]
               ) -> tuple[Statut, Optional[str], str, list[Relation], list[str]]:
    raison = {"decret": "date de départ fixée par décret" + (
                  f", au plus tard le {x.plafond.isoformat()}" if x.plafond else ""),
              "publication": "date relative à la publication du texte (la base n'a pas le "
                             "Journal officiel)",
              "coupe": "le fait chevauche la date du NOTA"}[v]
    return "indetermine", _MOTIF_INCERTAIN[v], raison, [x], reserves


def _statut_groupe(r: RedactionChronique, pos: list[tuple[Relation, str]], fait: FaitGenerateur,
                   reserves: list[str]) -> tuple[Statut, Optional[str], str, list[Relation], list[str]]:
    """Statut par des règles positives (« s'applique ») d'un même texte modificatif."""
    lo, _ = fait.jours()
    for x, v in pos:
        if v in _INCERTAIN:
            return _incertain(x, v, reserves)
    art = [(x, v) for x, v in pos if x.portee == "article"]
    part = [(x, v) for x, v in pos if x.portee == "partie"]
    if art:
        vs = {v for _, v in art}
        if len(vs) > 1:
            return ("indetermine", "nota_contradictoire", "les règles du NOTA situent ce fait de "
                    "part et d'autre de leurs dates", [x for x, _ in art], reserves)
        v = vs.pop()
        if any(pv != v for _, pv in part):
            return ("indetermine", "portee_partielle", "une partie de l'article a une autre date "
                    "d'application pour ce fait", [x for x, _ in art + part], reserves)
        rel = [x for x, _ in art]
    else:
        # Une partie seulement : le reste de l'article suit la vigueur. Les deux lectures doivent
        # s'accorder sur le fait.
        vs = {v for _, v in part}
        v = vs.pop() if len(vs) == 1 else "coupe"
        rel = [x for x, _ in part]
        en_vig = r.debut is not None and r.debut <= lo
        if v == "coupe" or (v == "dedans") != en_vig or v == "apres":
            return ("indetermine", "portee_partielle", "le NOTA ne date qu'une partie de l'article, "
                    "et sa date et la vigueur de la rédaction ne s'accordent pas sur ce fait",
                    rel, reserves)
    if v == "dedans":
        return "couvre", None, "le NOTA couvre ce fait", rel, reserves
    if v == "avant":
        return ("posterieur", None, "le NOTA réserve la rédaction à des faits postérieurs", rel,
                reserves)
    return "borne_de_fin", "borne_de_fin", "le NOTA borne la rédaction à des faits antérieurs", rel, reserves


def _depart_lointain(x: Relation) -> bool:
    """Garde de rétroactivité (décisions 0025 et 0029) : la date de départ de la règle précède le
    1er janvier de l'année qui précède le texte qui l'écrit.

    Jusque-là, c'est la « petite rétroactivité » d'une loi de finances : revenus ou exercices
    de l'année écoulée, même pour une loi votée en février (19 février 2026 → cessions à compter
    du 15 février 2025). Au-delà, la date peut rappeler le début d'un régime (« l'article 210 F
    s'applique aux cessions réalisées entre le 1er janvier 2012 et le 31 décembre 2017 », loi du
    29 décembre 2014) plutôt que dater cette rédaction : pour un fait antérieur à la vigueur, la
    lecture ne tranche pas. DATA-19 a mesuré la borne d'un an glissant (366 jours) qui précédait
    celle-ci : 0 erreur évitée et 3 abstentions à tort sur le banc fiscal, 210 F et 238 octies A
    gardés par l'une et l'autre (§2.9 bis de `docs/02`)."""
    lo = _ensemble(x)[0]
    return bool(x.source_date and lo and lo < date(x.source_date.year - 1, 1, 1))


def _cle(r: RedactionChronique) -> tuple:
    return (r.debut or date.min, r.node_id)


def _jour(d: Optional[date]) -> str:
    return d.isoformat() if d else "?"


def selectionner(chronique: Iterable[RedactionChronique], fait: FaitGenerateur, *,
                 vigueur: Optional[Vigueur] = None) -> ApplicationAuFait:
    """La rédaction de la chronique qui s'applique au fait, par la règle du §2.9 bis de `docs/02`.

    Parcours de la plus récente à la plus ancienne (mort-nées écartées : jamais en vigueur,
    décision 0008). Pour chacune, son statut pour le fait (`_statut`) :

    * `couvre` : son NOTA couvre le fait → elle s'applique (issue `nota`), même hors de sa
      vigueur, sauf abrogée avant le fait sans rédaction qui la suive (`abrogee`) ;
    * `posterieur` : son NOTA la réserve à des faits postérieurs → la précédente ; `pas_encore` :
      NOTA recopié qui couvre le fait, mais rédaction entrée en vigueur après lui → la précédente ;
    * `muet` : pas de règle sur ce fait (pas de NOTA, autre article, exceptions et maintiens
      seulement, rendus en réserves) → sa vigueur
      à la date du fait décide : en vigueur, elle s'applique (`vigueur`) ; pas encore en
      vigueur, la précédente ; plus en vigueur, elle s'applique encore si la suivante a été
      écartée comme postérieure (`survie`), sinon aucune (abrogée) ou non déterminable (trou) ;
    * `abroge` : son NOTA l'abroge pour ce fait → aucune ;
    * `exclu`, `borne_de_fin`, `indetermine` : non déterminable, motif à l'appui, sauf si le fait
      précède tout ce que la rédaction pourrait régir (`_plancher`) → la précédente.

    Fait antérieur à toute la chronique → aucune."""
    vig = vigueur or vigueur_simple
    reds = sorted((r for r in chronique if "MORT_NE" not in (r.etat or "").upper()), key=_cle)
    lo, hi = fait.jours()
    parcours: list[Etape] = []
    saut: Optional[str] = None                      # pourquoi la plus récente a été écartée
    reserves_vues: list[str] = []

    def fin(issue: Issue, r: Optional[RedactionChronique], expl: str, motif: Optional[str] = None,
            rel: Iterable[Relation] = (), reserves: Iterable[str] = ()) -> ApplicationAuFait:
        res = list(dict.fromkeys(list(reserves)))
        return ApplicationAuFait(fait=fait, issue=issue, redaction=r.node_id if r else None,
                                 motif=motif, explication=expl, relations=list(rel), reserves=res,
                                 parcours=parcours)

    for i in range(len(reds) - 1, -1, -1):
        r = reds[i]
        derniere = i == len(reds) - 1
        st, motif, raison, rel, reserves = _statut(r, fait, reds[i - 1] if i else None)
        parcours.append(Etape(node_id=r.node_id, statut=st, raison=raison))
        reserves_vues += reserves
        vig_txt = f"en vigueur [{_jour(r.debut)} → {_jour(r.fin) if r.fin else '…'}["
        if st == "couvre":
            lointaines = [x for x in rel if _depart_lointain(x)]
            if r.debut is not None and hi < r.debut and lointaines:
                x = lointaines[0]
                return fin("non_determinable", r, f"le NOTA de {r.node_id} ({vig_txt}) couvre ce "
                           f"fait, antérieur à sa vigueur, par une date de départ "
                           f"({_ensemble(x)[0].isoformat()}) antérieure au 1er janvier de l'année qui "
                           f"précède le texte qui l'écrit ({x.source_date.isoformat()}) : elle peut "
                           f"dater le régime "
                           f"plutôt que cette rédaction : {_phrase_regle(x)}",
                           "retroactivite_incertaine", rel, reserves)
            if derniere and r.fin is not None and r.fin <= lo and (r.etat or "").upper().startswith("ABROG"):
                return fin("non_determinable", r, f"le NOTA de {r.node_id} couvre ce fait, mais la "
                           f"rédaction est abrogée le {_jour(r.fin)}, avant le fait, et rien ne la "
                           "suit : la source ne dit pas si l'abrogation vaut pour ce fait",
                           "abrogee", rel, reserves)
            return fin("nota", r, f"le NOTA de {r.node_id} ({vig_txt}) rattache cette rédaction "
                       f"au fait : {'; '.join(_phrase_regle(x) for x in rel)}", rel=rel,
                       reserves=reserves)
        if st == "posterieur":
            saut = "posterieur"
            continue
        if st == "pas_encore":
            saut = "pas_encore"
            continue
        if st == "abroge":
            return fin("aucune", None, f"le NOTA de {r.node_id} abroge l'article pour ce fait : "
                       f"{'; '.join(_phrase_regle(x) for x in rel)}", rel=rel, reserves=reserves)
        if st == "muet":
            v_lo, m_lo = vig(r, lo)
            v_hi, m_hi = vig(r, hi)
            if "indeterminee" in (v_lo, v_hi) or m_lo or m_hi:
                m = m_lo or m_hi
                return fin("non_determinable", r, f"{r.node_id} : {raison} ; sa vigueur à la date "
                           f"du fait n'est pas déterminable ({m or 'vigueur indéterminée'})",
                           "trou_dans_la_chronique" if m == "trou_dans_la_chronique"
                           else "vigueur_non_determinable", reserves=reserves_vues)
            if v_lo == v_hi == "en_vigueur":
                return fin("vigueur", r, f"{r.node_id} : {raison} ; {vig_txt}, donc en vigueur à "
                           "la date du fait" + (" ; la rédaction suivante ne s'applique qu'à des "
                                               "faits postérieurs" if saut == "posterieur" else ""),
                           reserves=reserves_vues)
            if v_lo != v_hi:
                return fin("non_determinable", r, f"{r.node_id} : {raison} ; la rédaction entre ou "
                           f"sort de vigueur dans l'année du fait ({vig_txt})", "annee_coupee",
                           reserves=reserves_vues)
            if r.debut is not None and hi < r.debut:
                saut = "pas_encore"
                continue
            # Sortie de vigueur avant le fait.
            if saut == "posterieur":
                return fin("survie", r, f"{r.node_id} ({vig_txt}) n'est plus en vigueur à la date "
                           "du fait, mais la rédaction suivante ne s'applique, d'après son NOTA, "
                           "qu'à des faits postérieurs : l'ancienne règle régit encore ce fait",
                           reserves=reserves_vues)
            if derniere:
                return fin("aucune", None, f"la dernière rédaction, {r.node_id} ({vig_txt}), n'est "
                           "plus en vigueur à la date du fait, et aucun NOTA ne la rattache au fait")
            return fin("non_determinable", None, f"{r.node_id} ({vig_txt}) n'est plus en vigueur "
                       "à la date du fait et la suivante ne l'est pas encore : trou dans la "
                       "chronique", "trou_dans_la_chronique")
        # exclu, borne_de_fin, indetermine : la rédaction pourrait régir le fait.
        plancher = _plancher(r, rel)
        if plancher is not None and hi < plancher:
            parcours[-1] = Etape(node_id=r.node_id, statut=st,
                                 raison=raison + f" ; mais le fait précède le {plancher.isoformat()}, "
                                        "avant tout ce que cette rédaction peut régir")
            saut = "pas_encore"
            continue
        motif = motif or ("exclu_par_le_nota" if st == "exclu" else "borne_de_fin")
        return fin("non_determinable", r, f"{r.node_id} ({vig_txt}) : {raison}"
                   + (f" : {'; '.join(_phrase_regle(x) for x in rel)}" if rel else ""),
                   motif, rel, reserves)
    if not reds:
        return fin("non_determinable", None, "chronique vide", "vigueur_non_determinable")
    premiere = reds[0]
    if premiere.debut is None:
        return fin("non_determinable", None, f"{premiere.node_id} : date de début absente",
                   "vigueur_non_determinable")
    if saut == "posterieur":
        return fin("aucune", None, f"la première rédaction de la chronique ({premiere.node_id}, en "
                   f"vigueur le {_jour(premiere.debut)}) ne s'applique, d'après son NOTA, qu'à des "
                   "faits postérieurs à celui-ci, et la chronique n'en a pas d'antérieure",
                   reserves=reserves_vues)
    return fin("aucune", None, f"le fait précède la première rédaction de la chronique "
               f"({premiere.node_id}, en vigueur le {_jour(premiere.debut)}) et aucun NOTA ne l'y "
               "rattache")


# ---------------------------------------------------------------------------
# Mesure : la relation sur les NOTA fiscaux d'EVAL-04 (§2.9 bis de `docs/02`)
# ---------------------------------------------------------------------------

#: Causes d'un NOTA à motif fiscal sans relation lue.
CAUSE_SANS_PAIRE = "aucune paire (fait, date) d'EVAL-04"
CAUSE_SANS_VERBE = "paires sans verbe d'application avant le fait (délai, condition, règle de fond)"
CAUSE_AUTRE = "autre"
_ECARTEES_SANS_VERBE = {"sans verbe d'application avant le fait (délai, condition, règle de fond)",
                        "seconde date d'un intervalle, lue avec la première"}


def _cause(lu: Lecture, nota: str) -> str:
    """Cause d'un NOTA sans relation : pas de paire (cause d'EVAL-04), ou paires écartées."""
    if not lu.paires:
        from ..corpus.mesures_elargissement import classer_nota
        return f"{CAUSE_SANS_PAIRE} : {classer_nota(nota)['cause']}"
    if lu.ecartees and set(lu.ecartees) <= _ECARTEES_SANS_VERBE:
        return CAUSE_SANS_VERBE
    return CAUSE_AUTRE


def _convention(lecture: str) -> str:
    """Nom court d'une convention de lecture, pour la compter."""
    if "au titre de" in lecture and "à compter" in lecture:
        return "« au titre de N » sans « à compter » : première année d'application"
    return lecture.split(" (")[0]


def population(fiches: Iterable[dict[str, Any]], codes: Iterable[str] = CODES_FISCAUX,
               moities: Iterable[int] = (0, 1)) -> list[dict[str, Any]]:
    """Les rédactions de la population d'EVAL-04 (§10.1 de `docs/07`) : NOTA à motif fiscal."""
    codes, moities = frozenset(codes), frozenset(moities)
    return [f for f in fiches if f["code"] in codes and moitie(f) in moities
            and f.get("nota") and _motifs(f["nota"])]


def mesurer(fiches: Iterable[dict[str, Any]], *, moities: Iterable[int] = (0, 1),
            codes: Iterable[str] = CODES_FISCAUX) -> dict[str, Any]:
    """Couverture de la relation : part des NOTA à motif fiscal où au moins une relation se lit
    (fait, borne, effet, portée), échecs par cause, répartitions. Unité : la rédaction, comme
    l'indicateur d'EVAL-04 ; les textes distincts sont rendus aussi."""
    codes = tuple(codes)
    pop = population(fiches, codes=codes, moities=moities)
    lignes = []
    for f in pop:
        lu = relations(f["nota"], num=f["num"])
        lignes.append((f, lu))

    def resume(ls: list[tuple[dict, Lecture]]) -> dict[str, Any]:
        n = len(ls)
        ok = [x for x in ls if x[1].relations]
        datees = [x for x in ls if any(r.borne not in ("decret", "publication", "au_plus_tard")
                                       for r in x[1].relations)]
        causes = collections.Counter(_cause(lu, f["nota"]) for f, lu in ls if not lu.relations)
        paires = sum(lu.paires for _, lu in ls)
        ecartees = collections.Counter()
        for _, lu in ls:
            ecartees.update(lu.ecartees)
        rels = [r for _, lu in ls for r in lu.relations]
        conv = collections.Counter(_convention(x) for r in rels for x in r.lecture)
        return {
            "notas": n, "avec_relation": len(ok), "taux_pct": round(100 * len(ok) / n, 1) if n else None,
            "avec_relation_datee": len(datees),
            "taux_datee_pct": round(100 * len(datees) / n, 1) if n else None,
            "causes": dict(causes.most_common()),
            "paires_eval04": paires, "paires_ecartees": dict(ecartees.most_common()),
            "relations": len(rels),
            "bornes": dict(collections.Counter(r.borne for r in rels).most_common()),
            "effets": dict(collections.Counter(r.effet for r in rels).most_common()),
            "portees": dict(collections.Counter(r.portee for r in rels).most_common()),
            "natures": dict(collections.Counter(r.nature for r in rels).most_common()),
            "conventions": dict(conv.most_common()),
        }

    distincts: dict[str, tuple[dict, Lecture]] = {}
    for f, lu in lignes:
        distincts.setdefault(f["nota"], (f, lu))
    eval04 = [(f, lu) for f, lu in lignes if lu.paires]
    out = {"population": resume(lignes),
           "textes_distincts": resume(list(distincts.values())),
           "couverts_eval04": resume(eval04),
           "non_couverts_eval04": resume([(f, lu) for f, lu in lignes if not lu.paires]),
           "par_moitie": {m: resume([(f, lu) for f, lu in lignes if moitie(f) == m])
                          for m in sorted(set(moities))},
           "par_code": {c: resume([(f, lu) for f, lu in lignes if f["code"] == c])
                        for c in codes if any(f["code"] == c for f, _ in lignes)}}
    out["echecs"] = [{"id": f["id"], "num": f["num"], "cause": _cause(lu, f["nota"]),
                      "nota": f["nota"][:400]}
                     for f, lu in distincts.values() if not lu.relations]
    return out


#: Les codes fiscaux que DATA-15 met en base (décision 0022) : CGI et annexes I à IV, livre des
#: procédures fiscales, code des impositions sur les biens et services, code des douanes.
CODES_FISCAUX_EN_BASE = {
    "LEGITEXT000006069577": "Code général des impôts",
    "LEGITEXT000006069568": "CGI, annexe I",
    "LEGITEXT000006069569": "CGI, annexe II",
    "LEGITEXT000006069574": "CGI, annexe III",
    "LEGITEXT000006069576": "CGI, annexe IV",
    "LEGITEXT000006069583": "Livre des procédures fiscales",
    "LEGITEXT000044595989": "Code des impositions sur les biens et services",
    "LEGITEXT000006071570": "Code des douanes",
}


def fiches_en_base(db, codes: Iterable[str]) -> list[dict[str, Any]]:
    """Les rédactions d'articles des `codes`, lues en base (lecture seule), sous la forme des
    fiches de `mesures_elargissement` : `id` (node_id complet), `num`, `code`, `etat`, `debut`,
    `fin`, `nota`, et `versions` réduit à la chronique (pour `moitie`). La sentinelle DILA de
    fin (2999) est déjà normalisée à l'entrée ; la date d'entrée en vigueur non fixée
    (2222-02-22) est gardée telle quelle."""
    codes = list(codes)
    marques = ",".join("?" * len(codes))
    cols = {r[1] for r in db.execute("PRAGMA table_info(nodes)")}
    nota = "nota" if "nota" in cols else "NULL"
    out = []
    for nid, num, code, state, vs, ve, n, chron in db.execute(
            f"SELECT node_id, num, code, state, valid_start, valid_end, {nota}, chronicle_id "
            f"FROM nodes WHERE fond = 'legi' AND kind = 'article' AND code IN ({marques})", codes):
        c = (chron or nid).split(":", 1)[-1]
        out.append({"id": nid, "num": num, "code": code, "etat": state, "debut": vs, "fin": ve,
                    "nota": n, "versions": [c]})
    return out


def mesurer_regle(fiches: Iterable[dict[str, Any]], *, moities: Iterable[int] = (0, 1),
                  codes: Iterable[str] = CODES_FISCAUX, vigueur: Optional[Vigueur] = None
                  ) -> dict[str, Any]:
    """Cohérence de la règle de sélection sur les chroniques réelles, sans vérité extérieure.

    Pour chaque rédaction de la population dont le NOTA porte une règle positive, datée, sur
    l'article entier, on pose le fait que cette règle désigne à sa date de départ (« exercices
    clos à compter du 31 décembre 2020 » → `exercice_clos:2020-12-31`) et on rejoue la règle
    sur toute la chronique (vigueur sans fenêtres consignées : `vigueur_simple`). Attendu : cette
    rédaction, ou une plus récente qui la remplace pour ce fait ; une plus ancienne serait une
    incohérence. Rend la répartition des issues et des motifs : ce que la règle tranche sur le
    fonds, et ce qu'elle laisse non déterminable. Ce n'est pas une mesure d'exactitude (EVAL-05).
    `vigueur` : celle de `PointInTime` (fenêtres consignées comprises) pour une mesure en base."""
    fiches = list(fiches)
    codes = frozenset(codes)
    pop = {f["id"] for f in population(fiches, codes=codes, moities=moities)}
    par_chron: dict[str, list[dict]] = collections.defaultdict(list)
    for f in fiches:
        if f["code"] in codes:
            par_chron[min(f["versions"]) if f.get("versions") else f["id"]].append(f)
    par_code: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)

    def _date(s: Optional[str]) -> Optional[date]:
        return date.fromisoformat(s) if s and not s.startswith("2999") else None

    issues: collections.Counter[str] = collections.Counter()
    exemples: dict[str, list[str]] = collections.defaultdict(list)
    for chron in par_chron.values():
        if not any(f["id"] in pop for f in chron):
            continue
        reds = [RedactionChronique(node_id=f["id"], num=f["num"], fond="legi", etat=f["etat"],
                                   debut=_date(f["debut"]), fin=_date(f["fin"]), nota=f.get("nota") or "")
                for f in chron]
        tries = sorted((r for r in reds if "MORT_NE" not in (r.etat or "")), key=_cle)
        ordre = {r.node_id: i for i, r in enumerate(tries)}
        for f in chron:
            if f["id"] not in pop or f["id"] not in ordre:
                continue
            i = ordre[f["id"]]
            if i and ((tries[i - 1].nota or "").strip() == f["nota"].strip()
                      or regles_recopiees(f["nota"], tries[i - 1].nota, num=f["num"])):
                continue                                # NOTA recopié : il date la précédente
            # La règle qui date cette rédaction : celle du texte le plus récent du NOTA.
            regles = [x for x in relations(f["nota"], num=f["num"]).relations
                      if x.effet == "s_applique" and x.portee == "article" and x.nature in (
                          "exercice_clos", "exercice_ouvert", "imposition", "operation", "contrat")]
            recente = max((x.source_date for x in regles if x.source_date), default=None)
            for x in regles:
                if recente is not None and x.source_date not in (recente, None):
                    continue
                if x.du is not None:
                    fait = FaitGenerateur(nature=x.nature, date=x.du)
                elif x.annee_du is not None and not x.nature.startswith("exercice"):
                    fait = FaitGenerateur(nature=x.nature, annee=x.annee_du)
                else:
                    continue
                a = selectionner(reds, fait, vigueur=vigueur)
                if a.issue == "non_determinable":
                    k = f"non_determinable:{a.motif}"
                elif a.redaction is None:
                    k = a.issue
                elif a.redaction == f["id"]:
                    k = f"{a.issue}:cette_redaction"
                else:
                    k = f"{a.issue}:" + ("plus_recente" if ordre.get(a.redaction, -1) > ordre[f["id"]]
                                         else "plus_ancienne")
                issues[k] += 1
                par_code[f["code"]][k] += 1
                if len(exemples[k]) < 3:
                    exemples[k].append(f"{f['num']} ({f['id']}) {fait.ecrit()} → {a.redaction}")
                break                                  # une question par rédaction
    n = sum(issues.values())

    def tranchees(c: collections.Counter) -> dict[str, Any]:
        t = sum(c.values())
        nd = sum(v for k, v in c.items() if k.startswith("non_determinable"))
        return {"questions": t, "non_determinables": nd,
                "tranchees_pct": round(100 * (t - nd) / t, 1) if t else None,
                "plus_anciennes": sum(v for k, v in c.items() if k.endswith("plus_ancienne"))}
    return {"questions": n, **{k: v for k, v in tranchees(issues).items() if k != "questions"},
            "issues": dict(issues.most_common()),
            "parts_pct": {k: round(100 * v / n, 1) for k, v in issues.most_common()} if n else {},
            "par_code": {c: tranchees(v) for c, v in sorted(par_code.items())},
            "exemples": dict(exemples)}


def _compact(r: Relation) -> dict[str, Any]:
    return {k: v for k, v in r.model_dump(mode="json").items()
            if k not in ("debut", "fin", "extrait") and v not in (None, [], "")}


def tirage(fiches: Iterable[dict[str, Any]], *, graine: int, n: int = 40, moities: Iterable[int] = (1,),
           exclure: Iterable[str] = (), identifiants: Iterable[str] = ()) -> list[dict[str, Any]]:
    """NOTA distincts tirés au sort pour le contrôle à la main de la relation.

    `identifiants` : un tirage donné (celui d'EVAL-04), dédoublonné par texte de NOTA, sans
    hasard. Sinon : parmi les textes distincts des moitiés `moities` où une relation se lit,
    hors des textes que portent les rédactions `exclure`, triés par identifiant de leur
    première rédaction, `random.Random(graine).sample`."""
    pop = population(fiches, moities=(0, 1))
    par_id = {f["id"]: f for f in pop}
    if identifiants:
        choisis: dict[str, dict] = {}
        for i in identifiants:
            f = par_id.get(i)
            if f is not None:
                choisis.setdefault(f["nota"], f)
        retenus = list(choisis.values())
    else:
        exclus = {par_id[i]["nota"] for i in exclure if i in par_id}
        distincts: dict[str, dict] = {}
        for f in sorted(pop, key=lambda f: f["id"]):
            if moitie(f) in set(moities) and f["nota"] not in exclus:
                distincts.setdefault(f["nota"], f)
        cands = [f for f in distincts.values() if relations(f["nota"], num=f["num"]).relations]
        cands.sort(key=lambda f: f["id"])
        retenus = random.Random(graine).sample(cands, min(n, len(cands)))
    return [{"id": f["id"], "num": f["num"], "nota": f["nota"],
             "relations": [_compact(r) for r in relations(f["nota"], num=f["num"]).relations]}
            for f in retenus]


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m juris.query.fait_generateur",
                                 description="Relation fait-date des NOTA fiscaux : mesure (DATA-16)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mesure", help="couverture de la relation, échecs par cause")
    g = sub.add_parser("regle", help="cohérence de la règle de sélection sur les chroniques")
    for x in (m, g):
        src = x.add_mutually_exclusive_group(required=True)
        src.add_argument("--cache", type=Path, help="cache de `mesures_elargissement collecter` "
                                                    "(CGI et annexes, la population d'EVAL-04)")
        src.add_argument("--db", type=Path, help="base juris, ouverte en lecture seule : les huit "
                                                 "codes fiscaux (`CODES_FISCAUX_EN_BASE`)")
        x.add_argument("--code", action="append", help="avec --db : un code (LEGITEXT…), répétable")
        x.add_argument("--moitie", type=int, choices=(0, 1), default=None)
    t = sub.add_parser("tirage", help="NOTA distincts tirés au sort, pour le contrôle à la main")
    t.add_argument("--cache", type=Path, required=True)
    t.add_argument("--graine", type=int, required=True)
    t.add_argument("--n", type=int, default=40)
    t.add_argument("--moitie", type=int, choices=(0, 1), default=1)
    t.add_argument("--exclure", type=Path, help="fichier d'identifiants LEGIARTI à exclure, un par ligne")
    t.add_argument("--identifiants", type=Path,
                   help="fichier d'identifiants : ce tirage-là, sans hasard (celui d'EVAL-04)")
    s = sub.add_parser("lire", help="relations d'un NOTA lu sur l'entrée standard")
    s.add_argument("--num", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "lire":
        print(relations(sys.stdin.read(), num=a.num).model_dump_json(indent=1))
        return 0
    vigueur = None
    codes: tuple[str, ...] = CODES_FISCAUX
    if getattr(a, "db", None):
        import sqlite3

        from .pit import PointInTime
        codes = tuple(a.code or CODES_FISCAUX_EN_BASE)
        db = sqlite3.connect(Path(a.db).resolve().as_uri() + "?mode=ro", uri=True)
        fiches = fiches_en_base(db, codes)
        db.close()
        if a.cmd == "regle":
            # La vigueur de `pit`, fenêtres consignées comprises : celle que sert la requête.
            pit = PointInTime(a.db)

            def vigueur(r: RedactionChronique, d: date) -> tuple[str, Optional[str]]:
                q = pit.qualify_reason(r.node_id, d)
                return ("indeterminee", "absent") if q is None else (q[0], q[2])
    else:
        fiches = list(lire_cache(a.cache, codes=CODES_FISCAUX))
    moities = (0, 1) if getattr(a, "moitie", None) is None else (a.moitie,)
    if a.cmd == "mesure":
        out = mesurer(fiches, moities=moities, codes=codes)
    elif a.cmd == "regle":
        out = mesurer_regle(fiches, moities=moities, codes=codes, vigueur=vigueur)
    else:
        def lis(p: Path) -> list[str]:
            return [x.strip() for x in p.read_text().split() if x.strip()]
        out = tirage(fiches, graine=a.graine, n=a.n, moities=(a.moitie,),
                     exclure=lis(a.exclure) if a.exclure else (),
                     identifiants=lis(a.identifiants) if a.identifiants else ())
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
