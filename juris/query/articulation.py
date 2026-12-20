"""Articulation de la loi, de la branche et de l'entreprise à une date (DATA-11).

Depuis les ordonnances de 2017, le Code du travail fixe lui-même
l'articulation des niveaux de négociation : les matières où la convention de
branche prévaut (L. 2253-1), celles où elle peut se réserver la primauté
(L. 2253-2), et ailleurs la primauté de la convention d'entreprise
(L. 2253-3). Avant, la loi du 4 mai 2004 (ancien L. 132-23, puis L. 2253-3
recodifié en 2008, complété en 2016) listait les matières où l'accord
d'entreprise ne pouvait pas déroger. Ces listes sont des articles LEGI
versionnés : elles se lisent **à la date**, comme le reste de la base
(décision 0006), et ce module les lit, sans rien supposer du régime.

Ce que fait le module, en lecture seule et sans LLM :

1. **Les blocs à une date** (`Articulation.regime`). Les articles
   d'articulation sont L. 2253-1 à L. 2253-3 et les articles de l'ancien code
   que la source relie à eux par concordance (L. 132-23). Leur rédaction en
   vigueur est découpée en blocs par sa forme : une liste numérotée
   (« 1° … »), une énumération (« En matière de A, de B et de C, … »), un
   alinéa résiduel (« Dans les autres matières… », « Dans les matières
   autres que… »). Chaque matière garde sa provenance : la rédaction LEGI, le
   numéro de son « n° », l'empan de son libellé, les articles qu'elle cite
   (lus par la grammaire de l'étage 4, `stage4_renvois.references`) et leur
   rédaction en vigueur à la date. La règle de chaque bloc est une étiquette
   tirée d'une expression citée de sa clause ; la clause fait foi.

2. **Le rattachement d'un article de branche à une matière**
   (`Articulation.rattacher`), par trois méthodes déterministes, mesurées
   (§2.8 de `docs/02`) :

   * `renvoi` : l'article cite (table `renvois`, étage 4, DATA-03) un article
     du code que la matière cite comme son objet. Lu à la date comme
     `cibles_a_la_date` : l'article cité s'il est en vigueur, sinon celui qui
     le reprend par concordance, s'il est seul. **Contrôle de continuité** :
     la rédaction que visait le renvoi à la date de l'article de branche (ou,
     pour l'ancien code, celle qui l'a repris) doit être celle que vise la
     matière, ou une rédaction de la même subdivision du code : la chronique
     LEGI garde un numéro réemployé pour un autre objet (L. 3121-44 : forfait
     en jours de 2008 à 2016, aménagement du temps de travail ensuite). Les
     clauses qui énoncent l'articulation (CPPNI, « domaines de prédominance »)
     et les textes d'arrêtés ne sont pas rattachés par renvoi. Mesuré au 1er
     janvier 2020 : la lecture sans ces règles rattachait 1 018 articles, à
     l'échantillon presque tous à tort ; avec elles, 112, dont 25 sur 30
     portent sur la matière ;
   * `lien_autre_code` : lien de la source vers l'article d'un autre code que
     la matière cite, lu dans le libellé du lien, quand ce code n'est pas en
     base : la rédaction n'est pas datée. Depuis DATA-14, le code de la
     sécurité sociale est en base : L. 912-1, que cite le 5° de L. 2253-1,
     se lit à la date comme un article du Code du travail, et un article de
     branche qui le cite se rattache par `renvoi`, continuité comprise ;
   * `titre` : le titre de l'article, de sa section ou de son texte contient
     les mots propres de la matière, selon un lexique fixé ici (`THEMES`) et
     mesuré sur échantillon. Un indice, pas une preuve : il est rendu comme
     tel. Un motif trop large seul (« mutualisation ») exige le contexte de
     sa matière dans un titre de l'article (`CONTEXTE_REQUIS`, DATA-21). Une
     clause de forme (préambule, dépôt, entrée en vigueur…) rattachée par le
     titre de son accord est marquée (`forme_de_l_article`).

   Ce qui ne se rattache à rien est **non déterminable**, décompté par
   cause : la base ne prouve pas qu'un article n'est d'aucune matière listée,
   et L. 2253-3 ne vise que « les matières autres que » celles-là.

3. **La chaîne** pour (date, IDCC, matière ou article du code)
   (`Articulation.chaine`) : l'article de loi en vigueur, le bloc de la
   matière à la date, les articles de la branche rattachés et leur
   opposabilité à la date (`PointInTime.qualify_reason`), les clauses de la
   branche qui citent les articles d'articulation, les accords hors
   convention liés par brochure (décision 0005, à examiner), et le décompte
   de ce qui n'est pas déterminable.

Ce qu'il ne fait pas : dire quelle norme l'emporte pour un cas. Cela dépend
d'accords d'entreprise que la base n'a pas (ACCO, DATA-09), de l'appréciation
des « garanties au moins équivalentes », de dispositions transitoires hors
du code (article 16 de l'ordonnance n° 2017-1385) et de la jurisprudence.
La restitution s'arrête à ce que le code prévoit et à ce que la branche a
écrit (décision 0015).

    python -m juris.query.articulation regime --date 2020-01-01
    python -m juris.query.articulation chaine --date 2020-01-01 --idcc 1486 --matiere L2253-1:6
    python -m juris.query.articulation chaine --date 2020-01-01 --idcc 1486 --article L3121-44
    python -m juris.query.articulation mesure --date 2018-01-01 --date 2020-01-01
    python -m juris.query.articulation echantillon --date 2020-01-01 --methode titre --n 40

La base s'ouvre en lecture seule (`--db`, à défaut `JURIS_DB`, à défaut
`JURIS_DATA_ROOT/derived/juris.sqlite`). Cette ligne de commande est celle de
la mesure ; la lecture se sert par `Lecture.articulation` et
`Lecture.regime_articulation`, `juris.py articulation regime|chaine|mesure`
et les outils MCP `regime_articulation` et `articulation_a_date`, mêmes
réponses à l'octet près (ACCES-04).
"""
from __future__ import annotations

import argparse
import collections
import json
import random
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Optional

from ..config import base_par_defaut
from ..cookbook.stages import stage4_renvois as s4
from ..cookbook.store import Store
from ..schemas.common import Provenance, TextSpan
from .nota import nota_de
from .articulation_sorties import (
    CAUSES_NON_RATTACHE, RAISONS_ECARTE, ALaDate, AccordTi, ArticleBranche, ArticleCite, ArticleDArticulation,
    Bloc, Chaine, DecompteArticulation, Demande, Intervalle, LienConvention, Matiere, Rattachement,
    RedactionLegi, Regime,
)
from .pit import Hit, LinkedAgreement, PointInTime

CODE_DU_TRAVAIL = s4.CODE_DU_TRAVAIL
#: Le code de la sécurité sociale : cité par les matières (L. 912-1), en base
#: depuis DATA-14. Une base qui ne le porte pas le rend `hors_base`.
CODE_SECURITE_SOCIALE = s4.CODE_SECURITE_SOCIALE

#: Les articles d'articulation du nouveau code. Leurs prédécesseurs (L. 132-23)
#: se lisent dans la source par les arêtes `concorde`, pas ici.
ARTICLES_D_ARTICULATION = ("L2253-1", "L2253-2", "L2253-3")

#: Limites de la restitution, rendues avec chaque régime. Les deux premières
#: tiennent à des textes que la base n'a pas, vérifiés sur Légifrance le
#: 2026-12-06 (§2.8 de `docs/02`).
LIMITES_TOUJOURS = (
    "Le NOTA des articles du code est en base, rendu tel quel avec sa provenance ; les dates "
    "d'application qu'il porte sont lues, pas appliquées (§2.7 ter de docs/02).",
    "La jurisprudence n'est pas en base : des réserves d'extension citent la décision du Conseil "
    "d'État du 13 décembre 2021 (n° 433232) sur les salaires minima hiérarchiques ; la base ne "
    "la voit qu'à travers elles.",
    "Le niveau de l'entreprise (ACCO) n'est pas en base : la chaîne s'arrête à la branche et "
    "aux accords hors convention.",
    "Hors périmètre : L. 2252-1 (accords interprofessionnels et branche) et L. 2253-4 à "
    "L. 2253-7 (groupe, entreprise, établissement).",
)
#: À partir du 24 septembre 2017 (rédactions issues de l'ordonnance n° 2017-1385).
LIMITE_ORDONNANCE_2017 = (
    "Dispositions transitoires hors du code, recopiées dans le NOTA de L. 2253-2 et "
    "L. 2253-3 : l'article 16 de "
    "l'ordonnance n° 2017-1385 du 22 septembre 2017 (IV : « pour l'application de l'article "
    "L. 2253-3 […] dans sa rédaction issue de la présente ordonnance », les clauses de branche "
    "cessent de produire leurs effets à l'égard des accords d'entreprise à compter du 1er "
    "janvier 2018 ; I et II : clauses de verrouillage maintenues si un avenant les confirme "
    "avant le 1er janvier 2019). Le code date les nouvelles rédactions du 24 septembre 2017.")
DEBUT_ORDONNANCE_2017 = "2017-09-24"
#: Du 5 mai 2004 au 23 septembre 2017 (DATA-21) : l'article 45 de la loi n° 2004-391, texte
#: non codifié que la base n'a pas, lu sur Légifrance le 2026-12-07 (EVAL-03, §3 de
#: `docs/08` ; `JORFTEXT000000613810`), dates de vigueur telles que la page les affiche.
#: L'article 16, V, de l'ordonnance n° 2017-1385 l'abroge ; la suite (son II : avenant
#: de confirmation avant le 1er janvier 2019) est dans le NOTA de L. 2253-2, en base.
LIMITE_LOI_2004_ART45 = (
    "Disposition hors du code, que la base n'a pas : l'article 45 de la loi n° 2004-391 du 4 "
    "mai 2004, en vigueur du 5 mai 2004 au 24 septembre 2017 selon Légifrance (abrogé par "
    "l'article 16, V, de l'ordonnance n° 2017-1385) : « La valeur hiérarchique accordée par "
    "leurs signataires aux conventions et accords conclus avant l'entrée en vigueur de la "
    "présente loi demeure opposable aux accords de niveaux inférieurs. » La base ne dit pas "
    "quelle valeur hiérarchique les signataires d'un accord de branche lui ont accordée, ni ce "
    "qu'il en résulte pour un accord d'entreprise.")
DEBUT_LOI_2004 = "2004-05-05"

#: Base rejouée avant DATA-13 : le NOTA n'y est pas lu, et la base le dit.
LIMITE_NOTA_NON_LU = ("Le NOTA de {nums} n'est pas lu dans cette base : rejouer "
                      "`build --fond legi --force` (DATA-13).")

PORTEE = (
    "Restitution de ce que le Code du travail prévoit à la date (articles d'articulation, "
    "matières, clauses citées) et de ce que la branche a écrit (articles rattachés, avec leur "
    "opposabilité et la méthode du rattachement). Elle ne dit pas quelle norme s'applique à un "
    "salarié ou à une entreprise : cela dépend d'accords d'entreprise que la base n'a pas, de "
    "l'appréciation des « garanties au moins équivalentes », de dispositions transitoires hors "
    "du code et de la jurisprudence. Un rattachement par titre est un indice. Pas de conseil "
    "juridique.")

# ---------------------------------------------------------------------------
# Lexique : les mots propres de chaque matière
# ---------------------------------------------------------------------------
#
# Une matière reçoit un thème, clé stable d'une rédaction à l'autre
# (« salaires minima » en 2004, « salaires minima hiérarchiques » en 2017),
# reconnu sur son libellé. Le même thème porte les motifs qu'un titre de
# l'article de branche, de sa section ou de son texte doit contenir pour s'y
# rattacher. Les motifs reprennent les mots du libellé de la matière, et
# seulement eux : « période d'essai » seule ne suffit pas pour le 10°, qui ne
# vise que son renouvellement ; « travail de nuit » ne suffit pas pour le 6°,
# qui ne vise que les mesures des articles qu'il cite. Faux positifs relevés
# à l'échantillon et écartés : « entreprises dépourvues de délégués
# syndicaux », « délai de carence » de la maladie, « prime de salissure ».
# Textes comparés sans accents ni capitales (`normaliser`).

_CTX_CDD = r"(?:contrats?|cdd|missions?|duree determinee|travail temporaire)"

#: thème → (motif sur le libellé de la matière, motifs sur les titres)
THEMES: dict[str, tuple[str, tuple[str, ...]]] = {
    "salaires_minima": (r"salaires minima", (
        r"salaires? minim(?:a|um|aux|ums)\b",
        r"minima (?:conventionnels|hierarchiques|salariaux|garantis)",
        r"remunerations? minimales? (?:hierarchiques?|garanties?|conventionnelles?|annuelles?"
        r"|mensuelles?)",
        r"^remunerations? minimales?\.?$",
        r"salaires? (?:mensuels? )?(?:minimaux|minimums|minimas)",
        r"grilles? (?:des |de )?salaires", r"baremes? (?:des |de )?salaires",
        r"remunerations? annuelles? (?:minimales? )?garanties?", r"\bsmh\b", r"\brag\b")),
    "classifications": (r"classifications", (r"classifications?\b",)),
    "financement_paritarisme": (r"paritarisme", (
        r"financement du paritarisme",
        r"fonds (?:de |du |d'|pour le )?(?:financement |fonctionnement |gestion |developpement )?"
        r"(?:du |de )?paritarisme",
        r"(?:cotisations?|contributions?|aide|financement) (?:au |du |pour le |de )?paritarisme",
        r"financement du dialogue social")),
    "mutualisation_formation": (r"mutualisation des fonds (?:de la formation|recueillis)", (
        r"mutualisation", r"\bopca\b", r"\bopco\b", r"organismes? paritaires? collecteurs?",
        r"operateurs? de competences")),
    "garanties_collectives": (r"garanties collectives", (
        r"prevoyance", r"complementaire (?:sante|frais)", r"frais (?:de sante|medicaux)",
        r"garanties? collectives?", r"\bmutuelle\b", r"retraite supplementaire",
        r"remboursements? (?:complementaires? )?(?:de |des )?frais (?:de soins|medicaux|de sante)")),
    "duree_du_travail": (r"duree du travail", (
        r"(?:heures?|horaires?|durees?|regimes?|periodes?|temps) d'equivalence",
        r"equivalences? (?:d'heures|horaires?)", r"complements? d'heures",
        r"duree minimale (?:de travail |du travail |hebdomadaire )?(?:a |du |des |de )?"
        r"(?:temps partiel|salaries a temps partiel)")),
    "cdd_ctt": (r"duree determinee", (
        rf"carence.{{0,40}}{_CTX_CDD}|{_CTX_CDD}.{{0,40}}carence",
        r"renouvellements? (?:du |des |de )?(?:contrats? (?:de travail )?a duree determinee|cdd"
        r"|contrats? de mission)",
        r"duree (?:totale|maximale) (?:du |des )?(?:contrats? (?:de travail )?a duree determinee"
        r"|cdd|contrats? de mission)")),
    "cdi_chantier": (r"chantier", (
        r"contrats? (?:de travail )?(?:a duree indeterminee )?(?:de chantier|d'operation)",
        r"\bcdi (?:de )?(?:chantier|d'operation)")),
    "egalite_professionnelle": (r"egalite professionnelle", (
        r"egalite professionnelle",
        r"egalite (?:salariale|de remuneration|des remunerations|entre (?:les )?femmes et (?:les )?"
        r"hommes|entre (?:les )?hommes et (?:les )?femmes|hommes?[ -]femmes?|femmes?[ -]hommes?)",
        r"\bmixite\b")),
    "periode_essai": (r"periode d'essai", (r"renouvellement (?:de la )?periode d'essai",)),
    "poursuite_contrats": (r"poursuite des contrats", (
        r"changement (?:de |d')(?:prestataire|titulaire|marche|exploitant)",
        r"reprise (?:du |des )?(?:personnels?|salaries)",
        r"continuite (?:de l'emploi|des contrats)",
        r"transferts? (?:conventionnels? )?(?:des |du )?(?:contrats|personnels?|salaries)",
        r"garantie de l'emploi")),
    "mise_a_disposition_temporaire": (r"salarie temporaire", (
        r"mise a disposition (?:d'un |des )?(?:salaries? )?(?:temporaires?|interimaires?)",
        r"cas de recours (?:au travail temporaire|a l'interim)")),
    "portage_salarial": (r"salarie porte", (
        r"portage salarial", r"salaries? portes?\b", r"apport d'affaires?")),
    "penibilite": (r"risques professionnels|penibilite", (
        r"penibilite", r"facteurs? de risques? professionnels?",
        r"compte (?:personnel|professionnel) de prevention")),
    "travailleurs_handicapes": (r"handicap", (r"handicap", r"obligation d'emploi des travailleurs")),
    "delegues_syndicaux": (r"delegues syndicaux", (
        r"(?<!depourvues de )(?<!depourvue de )(?<!absence de )(?<!sans )delegues? syndica",
        r"parcours (?:syndica|(?:des |de )?(?:porteurs? de mandats?|representants? du personnel"
        r"|elus|militants))")),
    "primes_travaux_dangereux": (r"travaux dangereux", (
        r"travaux (?:penibles,? )?(?:dangereux|insalubres)",
        r"primes? (?:de |pour )?(?:danger|insalubrite)", r"insalubr")),
}
_THEMES_RE = {k: (re.compile(a), tuple(re.compile(p) for p in ps),
                  re.compile("|".join(f"(?:{p})" for p in ps)))
              for k, (a, ps) in THEMES.items()}

#: Motifs trop larges seuls (DATA-21) : thème → (motif, contexte). Le motif ne
#: rattache que si un titre de l'article (article, section, texte) porte aussi le
#: contexte. « Mutualisation » seul désigne surtout celle des risques de prévoyance
#: et de santé (L. 912-1 du code de la sécurité sociale), de l'inaptitude, des
#: indemnités de départ, des heures de délégation ; le 4° de L. 2253-1 ne vise que
#: celle des fonds de la formation professionnelle. Mesuré sur le fonds (§2.8 de
#: `docs/02`, `mesure_motif`) : aux 2010-01-01, 2019-03-01 et 2026-12-01, le motif
#: seul rattachait 90, 176 et 173 articles ; avec le contexte, 37, 38 et 38, tous de
#: formation à la lecture des titres ; un seul article de formation perdu (titres
#: muets : « Majoration de la contribution des entreprises au fonds de mutualisation »).
_CONTEXTE_FORMATION = re.compile(
    r"\bformations?\b|\bcompetences\b|professionnalisation|\bapprenti|\bopca|\bopco"
    r"|organismes? paritaires? collecteurs?|\bfongecif\b|\bcif\b|\bdif\b|\bcpf\b")
CONTEXTE_REQUIS: dict[str, tuple[str, re.Pattern]] = {
    "mutualisation_formation": (r"mutualisation", _CONTEXTE_FORMATION),
}
#: Le compte d'EVAL-03 (§4.4 de `docs/08`), repris par `mesure_motif` : un titre qui
#: parle de risques, de prévoyance, de santé, de garanties ou d'assureur, sans
#: parler de formation.
_RE_RISQUES_EVAL03 = re.compile(r"risques?|prevoyance|sante|garanties?|assureur")

# Clauses de forme (DATA-11, élargi par DATA-21) : préambule, dépôt, extension,
# entrée en vigueur, durée, révision, dénonciation… Rattachées par le titre de leur
# texte, elles suivent l'accord sans rien dire de la matière : marquées
# (`article_de_forme`, `forme_lue_sur`), rangées en dernier, comptées à part.
# Reconnues au titre de l'article ; pour un article sans titre, au titre de sa
# section (« Préambule », « Dispositions finales ») ou à ses premiers mots (« Le
# présent accord sera déposé… »). Mesuré contre la vérité figée du banc de
# l'articulation (§4 de `docs/08`).

#: Sans ambiguïté.
_FORME_NETS = (
    r"depot|publicite|entree en (?:vigueur|application)|date d'(?:effet|application|entree)"
    r"|denonciation|preambule|formalites|dispositions? (?:finales|diverses)"
    r"|clause de (?:revoyure|rendez-vous)|delai d'opposition|notification|signature"
    r"|demande d'extension")
#: Ambigus : la « Durée » de l'accord ou la durée du travail, la « Révision » de
#: l'accord ou du barème, l'« Adhésion » à l'accord ou au régime de prévoyance, la
#: « Mise en place » de l'accord ou du régime. Clause de forme seulement seuls,
#: suivis d'une ponctuation, d'un autre mot de forme, ou de l'accord lui-même.
_FORME_AMBIGUS = (
    r"duree|revisions?|objet|adhesions?|suivi|application|extension|champ d'application"
    r"|mise en (?:oeuvre|œuvre|place)")
_ACTE = r"(?:present|presente|accord|avenant|annexe|convention|protocole|texte|deliberation)"
_FORME_SUITE = (
    r"(?=\s*$|\s*[.,;:–—―-]"
    rf"|\s+(?:et|ou)\s+(?:la |le |l'|les |de |d')?(?:{_FORME_NETS}|{_FORME_AMBIGUS})"
    rf"|\s+(?:de l'|du |de la |des |de |d')(?:{_ACTE}|validite|application)"
    r"|\s+(?:territorial|professionnel|geographique))")
#: Numérotation en tête d'un titre : « Article 3 : », « Titre VIII », « 4. ».
_NUMEROTATION = (
    r"^(?:(?:article|art\.|titre|chapitre|section|sous-section|partie|annexe)\s+[\w.]+"
    r"(?:\s+(?:bis|ter|quater))?\s*[:.–—―-]?\s*|\d+(?:\.\d+)*\s*[.)–—―-]?\s*)?")
RE_FORME = re.compile(_NUMEROTATION + rf"(?:{_FORME_NETS}|(?:{_FORME_AMBIGUS}){_FORME_SUITE})")
#: Premiers mots d'un article sans titre qui est une clause de forme.
RE_OUVERTURE_DE_FORME = re.compile(
    r"^\W*(?:"
    r"(?:le|la|les|cet|cette|ce) (?:present(?:e|s|es)? |nouvel(?:le)? )?"
    r"(?:accord|avenant|annexe|protocole|convention|texte|deliberation|disposition)s?"
    r"(?: [^.]{0,80}?)? "
    r"(?:entre(?:ra|nt|ront)? en (?:vigueur|application)|prend(?:ra|ront|nent)? effet"
    r"|(?:est|sera) conclue? pour une duree"
    r"|(?:est|sera|seront) (?:depose|deposee|deposes|notifie|edite|etabli|fait)"
    r"|fera l'objet d'(?:un depot|une (?:demande d')?extension|une publicite|une notification)"
    r"|(?:est|sera) applicable a (?:compter|partir)|s'applique(?:ra|nt)? a (?:compter|partir)"
    r"|(?:est|sera) prevue? valable|pourra (?:etre )?(?:revise|denonce"
    r"|faire l'objet d'une revision))"
    r"|les parties (?:signataires )?(?:demandent|conviennent de demander|s'engagent a demander)"
    r" l'extension"
    r"|toute organisation syndicale [^.]{0,120}pourra (?:y )?adherer"
    r"|vu (?:le|la|les|l') )")
RE_SANS_TITRE = re.compile(
    r"(?:art(?:icle|\.)?\s*)?(?:\d+(?:[.-]\d+)*|[ivxlc]+|premier|unique|1er)"
    r"(?:\s*(?:bis|ter|quater))?\s*\.?")


def normaliser(s: Optional[str]) -> str:
    """Sans accents, en minuscules, apostrophes droites, espaces simples."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.replace("’", "'")).strip().lower()


def theme_de_matiere(libelle: str) -> Optional[str]:
    """Thème d'une matière, lu sur son libellé ; None si aucun n'est reconnu."""
    t = normaliser(libelle)
    for k, (a, _, _) in _THEMES_RE.items():
        if a.search(t):
            return k
    return None


_CACHE_TITRES: dict[str, dict[str, str]] = {}


def themes_du_titre(titre: Optional[str]) -> dict[str, str]:
    """Thèmes dont un motif se trouve dans le titre : thème → motif."""
    if not titre:
        return {}
    if titre not in _CACHE_TITRES:
        t = normaliser(titre)
        out: dict[str, str] = {}
        for k, (_, ps, tous) in _THEMES_RE.items():
            if tous.search(t):
                out[k] = next(p.pattern for p in ps if p.search(t))
        if len(_CACHE_TITRES) > 200_000:
            _CACHE_TITRES.clear()
        _CACHE_TITRES[titre] = out
    return _CACHE_TITRES[titre]


def est_article_de_forme(titre: Optional[str]) -> bool:
    """Le titre de l'article est celui d'une clause de forme (`RE_FORME`)."""
    return bool(titre) and bool(RE_FORME.match(normaliser(titre)))


def sans_titre(titre: Optional[str]) -> bool:
    """Pas de titre, ou un numéro seul (« Article 3 »)."""
    t = normaliser(titre)
    return not t or RE_SANS_TITRE.fullmatch(t) is not None


def forme_de_l_article(titre: Optional[str], chemin: list[str],
                       texte: Optional[str]) -> Optional[tuple[str, str]]:
    """Où une clause de forme se reconnaît : (`article`, titre), (`section`, titre de
    la section la plus proche) ou (`premiers_mots`, début du texte) ; None sinon.

    La section et les premiers mots ne valent que pour un article sans titre : un
    article titré « Modification du tableau des garanties » sous une section
    « Préambule » règle la matière (relevé à la vérité du banc, `docs/08`)."""
    if titre and est_article_de_forme(titre):
        return ("article", titre)
    if not sans_titre(titre):
        return None
    sections = chemin[2:]
    if sections and sections[-1] and RE_FORME.match(normaliser(sections[-1])):
        return ("section", sections[-1])
    debut = normaliser((texte or "")[:400])
    if RE_OUVERTURE_DE_FORME.match(debut):
        return ("premiers_mots", debut[:80])
    return None


# ---------------------------------------------------------------------------
# Lecture des blocs d'une rédaction
# ---------------------------------------------------------------------------

RE_POINT = re.compile(r"^(\s*)(\d+)°\s*(.*?)\s*[;.]?\s*$")
RE_EN_MATIERE = re.compile(
    r"^\s*En matière (?:de |d['’])(?P<liste>.+?),\s+(?P<prop>(?:une|la)\s+convention\b.*)$", re.S)
RE_RESIDUEL = re.compile(r"^\s*Dans les (?:autres matières|matières autres que)\b")
RE_SEPARATEUR = re.compile(r",\s+(?:de |d['’])|\s+et\s+(?:de |d['’])")
RE_SUBDIVISION = re.compile(r"\b(?:titre|livre|chapitre)\s+[IVXLC]+(?:er)?\b[^,;:]*", re.I)

#: Étiquette de lecture d'une clause : (règle, expression cherchée). La
#: première qui se trouve dans la clause l'emporte ; l'expression trouvée est
#: rendue (`Bloc.indice`).
REGLES = (
    ("branche_peut_se_reserver", re.compile(r"le stipule expressément")),
    ("branche_prevaut", re.compile(
        r"stipulations de la convention de branche(?: ou de l'accord couvrant un champ territorial "
        r"ou professionnel plus large)? prévalent sur la convention d'entreprise")),
    ("entreprise_prevaut", re.compile(
        r"stipulations de la convention d'entreprise[^.]{0,300}? prévalent sur celles")),
    ("entreprise_ne_peut_deroger", re.compile(r"ne peut comporter des clauses dérogeant")),
    ("entreprise_peut_deroger_sauf_clause_contraire", re.compile(
        r"peut comporter des (?:stipulations|dispositions) dérogeant[^.]*?sauf si cette convention "
        r"ou cet accord en dispose autrement")),
)


@dataclass
class MatiereLue:
    numero: Optional[int]
    rang: int
    alinea: int
    debut: int
    fin: int
    libelle: str
    theme: Optional[str]
    references: list[s4.Reference]
    subdivisions: list[str]


@dataclass
class BlocLu:
    forme: str                      # liste | residuel
    regle: Optional[str]
    indice: Optional[str]
    alineas: list[tuple[int, int]]  # empans des alinéas qui énoncent la règle
    matieres: list[MatiereLue] = field(default_factory=list)
    renvoie_a: list[str] = field(default_factory=list)


def _regle(clause: str) -> tuple[Optional[str], Optional[str]]:
    for nom, rx in REGLES:
        m = rx.search(clause)
        if m:
            return nom, m.group(0)
    return None, None


def lire_blocs(texte: Optional[str]) -> tuple[list[BlocLu], list[tuple[int, int]]]:
    """Blocs d'une rédaction d'article d'articulation, et alinéas hors bloc.

    Fonction pure, sur le texte tel que stocké (`nodes.text`). Les alinéas
    sont les lignes non vides. Formes lues :

    * liste numérotée : des alinéas « n° … » consécutifs ; l'alinéa qui les
      introduit (terminé par « : ») et ceux qui les suivent, jusqu'à un
      alinéa résiduel, énoncent la règle ;
    * énumération : « En matière de A, de B et de C, une convention… » ; les
      matières sont séparées par « , de » et « et de » ; l'alinéa énonce la
      règle ;
    * résiduel : « Dans les autres matières… », « Dans les matières autres
      que… ».

    Les numéros d'articles cités sont lus par `stage4_renvois.references` sur
    le texte entier, puis rangés dans la matière dont le libellé les contient.
    """
    if not texte:
        return [], []
    paras = [(m.start(), m.end()) for m in re.finditer(r"[^\n]+", texte) if m.group().strip()]
    refs = s4.references(texte)
    pris: set[int] = set()
    blocs: list[BlocLu] = []

    def refs_dans(d: int, f: int) -> list[s4.Reference]:
        return [r for r in refs if d <= r.debut and r.fin <= f]

    def matiere(numero, rang, alinea, d, f) -> MatiereLue:
        lib = texte[d:f]
        return MatiereLue(numero, rang, alinea, d, f, lib, theme_de_matiere(lib), refs_dans(d, f),
                          [m.group(0).strip() for m in RE_SUBDIVISION.finditer(lib)])

    # Listes numérotées.
    i = 0
    while i < len(paras):
        m = RE_POINT.match(texte[paras[i][0]:paras[i][1]])
        if not m:
            i += 1
            continue
        premier = i
        items = []
        while i < len(paras):
            d0 = paras[i][0]
            m = RE_POINT.match(texte[d0:paras[i][1]])
            if not m:
                break
            items.append((i, int(m.group(2)), d0 + m.start(3), d0 + m.end(3)))
            i += 1
        alineas = []
        if premier > 0 and texte[paras[premier - 1][0]:paras[premier - 1][1]].rstrip().endswith(":"):
            alineas.append(premier - 1)
        j = i
        while j < len(paras) and not RE_RESIDUEL.match(texte[paras[j][0]:paras[j][1]]) \
                and not RE_POINT.match(texte[paras[j][0]:paras[j][1]]):
            alineas.append(j)
            j += 1
        clause = "\n".join(texte[paras[k][0]:paras[k][1]] for k in alineas)
        regle, indice = _regle(clause)
        b = BlocLu("liste", regle, indice, [paras[k] for k in alineas])
        for rang, (k, numero, d, f) in enumerate(items, 1):
            b.matieres.append(matiere(numero, rang, k + 1, d, f))
            pris.add(k)
        pris.update(alineas)
        blocs.append(b)
        i = j
    # Énumérations et alinéas résiduels.
    for k, (d, f) in enumerate(paras):
        if k in pris:
            continue
        p = texte[d:f]
        m = RE_EN_MATIERE.match(p)
        if m:
            regle, indice = _regle(p)
            b = BlocLu("liste", regle, indice, [(d, f)])
            base = d + m.start("liste")
            liste = m.group("liste")
            bornes, debut = [], 0
            for sep in RE_SEPARATEUR.finditer(liste):
                bornes.append((debut, sep.start()))
                debut = sep.end()
            bornes.append((debut, len(liste)))
            for rang, (a, z) in enumerate(bornes, 1):
                seg = liste[a:z]
                a += len(seg) - len(seg.lstrip())
                z -= len(seg) - len(seg.rstrip())
                b.matieres.append(matiere(None, rang, k + 1, base + a, base + z))
            blocs.append(b)
            pris.add(k)
        elif RE_RESIDUEL.match(p):
            regle, indice = _regle(p)
            b = BlocLu("residuel", regle, indice, [(d, f)],
                       renvoie_a=[r.num for r in refs_dans(d, f)
                                  if r.rattachement in ("non_precise", "code_du_travail", "anaphore")])
            blocs.append(b)
            pris.add(k)
    autres = [paras[k] for k in range(len(paras)) if k not in pris]
    return blocs, autres


#: Un article cité comme condition de la matière, pas comme son objet :
#: « lorsque les conditions d'application de l'article L. 1224-1 ne sont pas
#: réunies » (11° de L. 2253-1). Un article de branche qui cite L. 1224-1
#: (transfert légal des contrats) parle de l'autre cas que la matière ; il
#: n'y est pas rattaché par renvoi.
RE_CONDITION = re.compile(
    r"(?:conditions?\s+d['’]application|lorsque|sauf|à\s+l['’]exception)\b[^;:]*$", re.I)


def role_de_la_citation(texte: str, debut_item: int, debut: int) -> str:
    """`condition` si l'article est cité dans une condition de la matière, `objet` sinon."""
    return "condition" if RE_CONDITION.search(texte[max(debut_item, debut - 80):debut]) else "objet"


def _code_nomme_apres(texte: str, fin: int) -> Optional[str]:
    """LEGITEXT du code nommé juste après un numéro (« … du code de la sécurité sociale »)."""
    fen = texte[fin:fin + 160]
    m = s4.RE_AUTRE_CODE.search(fen)
    if m and re.match(r"code\s+de\s+la\s+s[ée]curit[ée]\s+sociale|CSS\b", fen[m.start():], re.I):
        return CODE_SECURITE_SOCIALE
    return None


# ---------------------------------------------------------------------------
# Lecture de la base
# ---------------------------------------------------------------------------


def _d(s: Optional[str]) -> Optional[date]:
    return date.fromisoformat(s[:10]) if s else None


def _json(raw: Optional[str], defaut):
    if not raw:
        return defaut
    try:
        return json.loads(raw)
    except ValueError:
        return defaut


def _provenance(raw: Any) -> Optional[Provenance]:
    p = raw if isinstance(raw, dict) else _json(raw, None)
    if not p:
        return None
    try:
        return Provenance.model_validate(p)
    except ValueError:
        return None


def _iso(at: date | str) -> str:
    return at.isoformat() if isinstance(at, date) else str(at)[:10]


@dataclass
class _Cite:
    """Un article cité par une matière, lu à la date (interne)."""

    num: str
    code: Optional[str]
    code_nomme: str
    statut: str
    chronique: Optional[str]
    redaction: Optional[str]
    plage: bool
    debut: int
    fin: int
    role: str = "objet"


@dataclass
class _Matiere:
    cle: str
    article: str
    lue: MatiereLue
    redaction: str
    cites: list[_Cite]
    bloc: "_Bloc"


@dataclass
class _Bloc:
    article: str
    redaction: str
    lu: BlocLu
    matieres: list[_Matiere] = field(default_factory=list)


@dataclass
class _Regime:
    at: str
    redactions: list[tuple[str, s4._Redaction]]   # (num de l'article, rédaction en vigueur)
    textes: dict[str, str]
    autres: dict[str, list[tuple[int, int]]]
    blocs: list[_Bloc]
    hors_vigueur: list[str]

    @property
    def matieres(self) -> list[_Matiere]:
        return [m for b in self.blocs for m in b.matieres]


@dataclass
class _Article:
    """Ce qu'il faut d'un article de branche pour le rattacher."""

    node_id: str
    title: Optional[str]
    path: list[str]
    text: Optional[str]

    @property
    def texte_d_arrete(self) -> bool:
        """L'article appartient au texte d'un arrêté (« Arrêté portant extension… »),
        rangé par KALI sous la convention : un acte de l'administration, pas une
        stipulation de la branche."""
        return len(self.path) >= 2 and normaliser(self.path[1]).startswith("arrete")


@dataclass
class _Resultat:
    rattachements: list[Rattachement]
    cause: Optional[str]                 # pourquoi aucun rattachement (écarté ou non déterminable)
    clause_d_articulation: bool
    rompus: int = 0                      # renvois vers la demande, continuité rompue


#: Ce que la branche écrit de sa propre primauté : « les accords d'entreprise
#: ne pourront déroger… », « le présent accord revêt un caractère impératif »,
#: « verrouillage de l'accord dans le cadre de l'article L. 2253-2 ». Repéré,
#: cité avec son empan, jamais interprété : la portée d'une telle clause
#: dépend du bloc de la matière à la date et des dispositions transitoires
#: (article 16 de l'ordonnance n° 2017-1385). Motifs écartés à l'échantillon :
#: « verrouillage » des portes et armoires, « obligations de caractère
#: impératif » (absences autorisées).
RE_PRIMAUTE = re.compile(
    r"ne (?:peut|peuvent|pourra|pourront|saurait|sauraient)(?: pas)?(?: y)? (?:être )?déroger"
    r"|ne (?:peut|peuvent|pourra|pourront) (?:pas )?comporter de(?:s)? (?:clauses|stipulations"
    r"|dispositions) (?:dérogeant|différentes|moins favorables)"
    r"|(?:accord|avenant|convention|texte|dispositions?)\b[^.]{0,80}?\b(?:a|ont|revêt|revêtent|présente"
    r"|présentent|confèrent|conférer)\s+(?:à\s+[^.]{0,60}?)?un\s+caractère\s+impératif"
    r"|caractère\s+impératif\s+au\s+sens"
    r"|(?:clauses?|stipulations?)\s+de\s+verrouillage|verrouillage\s+(?:de\s+l['’]accord|de\s+la\s+"
    r"convention|du\s+présent|des\s+dispositions|dans\s+le\s+cadre)"
    r"|(?:primauté|prévalent?|prévaudra|prévaudront)\s+sur\s+(?:les\s+|la\s+|l['’])?(?:accords?"
    r"|conventions?)\s+(?:collectifs?\s+)?d['’](?:entreprise|établissement)",
    re.I)


def expression_de_primaute(texte: Optional[str]) -> Optional[tuple[int, int, str]]:
    """Première expression de primauté du texte : (début, fin, expression)."""
    m = RE_PRIMAUTE.search(texte or "")
    return (m.start(), m.end(), m.group(0)) if m else None


#: Une clause dont les renvois touchent au moins ce nombre de matières
#: recopie la liste du code (CPPNI, « domaines de prédominance ») : mesuré au
#: 1er janvier 2020, 23 des 26 articles qui touchent deux matières ou plus
#: citent aussi L. 2253-1 à 3 ; les 3 autres, à deux matières, sont des
#: stipulations (CDD et contrats de mission).
SEUIL_ENUMERATION = 3

#: Un alinéa de note de réserve ou d'exclusion d'extension : « (1) Article
#: étendu sous réserve… », « (4) Alinéa exclu de l'extension… ». Écrit par
#: l'arrêté d'extension, pas par les signataires (§2.5 de `docs/02`).
RE_NOTE = re.compile(
    r"^\s*\(\d+\)\s.*?\b(?:étendue?s?\s+sous\s+réserve|exclue?s?\b|exclusion|extension)", re.I)


def _notes(texte: Optional[str]) -> list[tuple[int, int]]:
    if not texte:
        return []
    return [(m.start(), m.end()) for m in re.finditer(r"[^\n]+", texte) if RE_NOTE.match(m.group())]


class Articulation:
    """Lit l'articulation des niveaux à une date. Lecture seule.

    `db` : chemin de la base, un `Store` ou un `PointInTime` déjà ouverts.
    `contexte_requis` : les motifs qui ne rattachent qu'avec un contexte
    (`CONTEXTE_REQUIS` par défaut) ; `{}` rend le lexique d'avant DATA-21, pour la
    mesure (`mesure_motif`).
    """

    def __init__(self, db: Path | str | Store | PointInTime, *,
                 contexte_requis: Optional[dict[str, tuple[str, re.Pattern]]] = None) -> None:
        self.contexte_requis = CONTEXTE_REQUIS if contexte_requis is None else contexte_requis
        self.pit = db if isinstance(db, PointInTime) else PointInTime(db)
        self.db = self.pit.store.db
        # Le niveau d'une rédaction LEGI est lu en base (`nodes.niveau`, DATA-10),
        # jamais recalculé ici ; une base antérieure le lit `NULL`.
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(nodes)")}
        self._col_niveau = "niveau" if "niveau" in cols else "NULL"
        self._ix: Optional[s4.IndexCode] = None
        self._chemins: dict[str, list[str]] = {}
        self._regimes: dict[str, _Regime] = {}
        self._articulation: Optional[dict[str, str]] = None

    def close(self) -> None:
        self.pit.close()

    # -- le code -------------------------------------------------------------

    @property
    def ix(self) -> s4.IndexCode:
        """Index des articles LEGI de l'étage 4, chargé une fois (1 à 5 s sur le fonds)."""
        if self._ix is None:
            self._ix = s4.IndexCode(self.db)
        return self._ix

    def chemin(self, node_id: str) -> list[str]:
        """Chemin (`path`) d'une rédaction, lu une fois."""
        if node_id not in self._chemins:
            r = self.db.execute("SELECT path FROM nodes WHERE node_id = ?", (node_id,)).fetchone()
            self._chemins[node_id] = _json(r[0], []) if r else []
        return self._chemins[node_id]

    def _precharger_chemins(self) -> None:
        for nid, p in self.db.execute(
                "SELECT node_id, path FROM nodes WHERE fond = 'legi' AND kind = 'article'"):
            self._chemins[nid] = _json(p, [])

    def chroniques_d_articulation(self) -> dict[str, str]:
        """Chronique → numéro, pour L. 2253-1 à 3 et leurs prédécesseurs.

        Les prédécesseurs sont les articles dont une arête `concorde` mène à
        une rédaction de L. 2253-1 à 3, en remontant (L. 132-23 de l'ancien
        code) : la source les relie, rien n'est supposé ici."""
        if self._articulation is None:
            ix = self.ix
            out: dict[str, str] = {}
            for num in ARTICLES_D_ARTICULATION:
                for r in ix.par_num.get((CODE_DU_TRAVAIL, num), []):
                    out[r.chronique] = num
            pile = list(out)
            while pile:
                c = pile.pop()
                ids = [r.node_id for r in ix.par_chronique.get(c, [])]
                if not ids:
                    continue
                for (src,) in self.db.execute(
                        f"SELECT DISTINCT src FROM edges WHERE kind = 'concorde' AND dst IN "
                        f"({','.join('?' * len(ids))})", ids):
                    r = ix.par_id.get(src)
                    if r is not None and r.chronique not in out:
                        out[r.chronique] = ix.par_chronique[r.chronique][-1].num or r.num or "?"
                        pile.append(r.chronique)
            self._articulation = out
        return self._articulation

    def _resoudre_cite(self, ref: s4.Reference, texte: str, at: str, debut_item: int) -> _Cite:
        role = role_de_la_citation(texte, debut_item, ref.debut)
        if ref.rattachement in ("autre_code", "anaphore_autre_code"):
            code = ref.code or _code_nomme_apres(texte, ref.fin)
            if code not in self.ix.codes:
                return _Cite(ref.num, code, "autre_code", "hors_base", None, None, ref.plage,
                             ref.debut, ref.fin, role)
            # Un autre code en base (L. 912-1 du code de la sécurité sociale,
            # DATA-14) : lu à la date comme le Code du travail.
            nomme = "autre_code"
        else:
            code = CODE_DU_TRAVAIL
            nomme = "present_code" if ref.rattachement == "non_precise" else "code_du_travail"
        en_v = [r for r in self.ix.par_num.get((code, ref.num), [])
                if s4.en_vigueur(r.state, r.debut, r.fin, at)]
        chrons = {r.chronique for r in en_v}
        if not chrons:
            return _Cite(ref.num, code, nomme, "absent_a_la_date", None, None,
                         ref.plage, ref.debut, ref.fin, role)
        if len(chrons) > 1:
            return _Cite(ref.num, code, nomme, "ambigu", None, None, ref.plage,
                         ref.debut, ref.fin, role)
        return _Cite(ref.num, code, nomme, "resolu", chrons.pop(),
                     en_v[0].node_id if len(en_v) == 1 else None, ref.plage, ref.debut, ref.fin,
                     role)

    def _regime(self, at: date | str) -> _Regime:
        at = _iso(at)
        if at in self._regimes:
            return self._regimes[at]
        ix = self.ix
        redactions, hors, textes, autres, blocs = [], [], {}, {}, []
        for chron, num in sorted(self.chroniques_d_articulation().items(), key=lambda x: x[1]):
            en_v = ix.a_la_date(chron, at)
            if not en_v:
                hors.append(num)
            for r in en_v:
                redactions.append((num, r))
        for num, r in redactions:
            texte = self.db.execute("SELECT text FROM nodes WHERE node_id = ?",
                                    (r.node_id,)).fetchone()[0] or ""
            textes[r.node_id] = texte
            lus, autres[r.node_id] = lire_blocs(texte)
            for lu in lus:
                b = _Bloc(num, r.node_id, lu)
                for m in lu.matieres:
                    cle = f"{num}:{m.numero}" if m.numero is not None else f"{num}:al{m.alinea}.{m.rang}"
                    cites = [self._resoudre_cite(x, texte, at, m.debut) for x in m.references]
                    b.matieres.append(_Matiere(cle, num, m, r.node_id, cites, b))
                blocs.append(b)
        reg = _Regime(at, redactions, textes, autres, blocs, sorted(set(hors)))
        self._regimes[at] = reg
        return reg

    # -- restitution du régime -------------------------------------------------

    def _redaction_legi(self, node_id: str, at: Optional[date]) -> RedactionLegi:
        row = self.db.execute(
            "SELECT node_id, num, chronicle_id, state, valid_start, valid_end, path, provenance, "
            f"{self._col_niveau} FROM nodes WHERE node_id = ?", (node_id,)).fetchone()
        a = None
        if at is not None:
            q = self.pit.qualify_reason(node_id, at)
            if q:
                a = ALaDate(vigueur=q[0], opposabilite=None, motif=q[2])
        return RedactionLegi(
            node_id=row[0], num=row[1], niveau=row[8], chronique=row[2],
            etat_actuel=row[3],
            validite=Intervalle(debut=_d(row[4]), fin=_d(row[5])), a_la_date=a,
            chemin=_json(row[6], []), provenance=_provenance(row[7]))

    @staticmethod
    def _span(node_id: str, d: int, f: int) -> TextSpan:
        return TextSpan(node_id=node_id, char_start=d, char_end=f)

    def _matiere_sortie(self, m: _Matiere) -> Matiere:
        return Matiere(
            cle=m.cle, article=m.article, numero=m.lue.numero, rang=m.lue.rang,
            libelle=m.lue.libelle, theme=m.lue.theme,
            articles_cites=[ArticleCite(
                num=c.num, code=c.code, code_nomme=c.code_nomme, statut=c.statut,
                role=c.role, chronique=c.chronique, redaction=c.redaction, plage=c.plage,
                span=self._span(m.redaction, c.debut, c.fin)) for c in m.cites],
            subdivisions_citees=m.lue.subdivisions,
            span=self._span(m.redaction, m.lue.debut, m.lue.fin), redaction=m.redaction)

    def _bloc_sortie(self, b: _Bloc, texte: str) -> Bloc:
        return Bloc(
            article=b.article, forme=b.lu.forme, regle=b.lu.regle, indice=b.lu.indice,
            clause="\n".join(texte[d:f] for d, f in b.lu.alineas),
            spans=[self._span(b.redaction, d, f) for d, f in b.lu.alineas],
            matieres=[self._matiere_sortie(m) for m in b.matieres],
            renvoie_a=b.lu.renvoie_a)

    def regime(self, at: date) -> Regime:
        """Les articles d'articulation en vigueur à `at`, lus en blocs."""
        reg = self._regime(at)
        articles = []
        non_lus = []
        for num, r in reg.redactions:
            texte = reg.textes[r.node_id]
            n = nota_de(self.db, r.node_id)
            if n.statut == "non_lu":
                non_lus.append(num)
            articles.append(ArticleDArticulation(
                num=num, redaction=self._redaction_legi(r.node_id, at),
                blocs=[self._bloc_sortie(b, texte) for b in reg.blocs if b.redaction == r.node_id],
                autres_alineas=[texte[d:f] for d, f in reg.autres[r.node_id]],
                nota=n if n.statut == "lu" else None))
        limites = list(LIMITES_TOUJOURS)
        if non_lus:
            limites.insert(0, LIMITE_NOTA_NON_LU.format(nums=", ".join(non_lus)))
        if reg.at >= DEBUT_ORDONNANCE_2017:
            limites.insert(0, LIMITE_ORDONNANCE_2017)
        elif reg.at >= DEBUT_LOI_2004:
            limites.insert(0, LIMITE_LOI_2004_ART45)
        return Regime(date=at, articles=articles, articles_hors_vigueur=reg.hors_vigueur,
                      limites=limites)

    # -- rattachement ----------------------------------------------------------

    def _cibles(self, matieres: Iterable[_Matiere]) -> dict[str, list[tuple[_Matiere, _Cite]]]:
        out: dict[str, list[tuple[_Matiere, _Cite]]] = collections.defaultdict(list)
        for m in matieres:
            for c in m.cites:
                if c.statut == "resolu" and c.chronique and c.role == "objet":
                    out[c.chronique].append((m, c))
        return out

    def _renvois_de(self, srcs: list[str]) -> dict[str, list[tuple]]:
        out: dict[str, list[tuple]] = collections.defaultdict(list)
        for i in range(0, len(srcs), 900):
            part = srcs[i:i + 900]
            for row in self.db.execute(
                    "SELECT src, renvoi_id, origine, num, debut, fin, date_ref, methode, chronique, "
                    "a_la_date, concordance FROM renvois WHERE src IN "
                    f"({','.join('?' * len(part))})", part):
                out[row[0]].append(row)
        return out

    def _liens_autres_codes(self, srcs: list[str], codes: set[str]) -> dict[str, list[tuple]]:
        """Liens de la source vers un autre code (non ingéré) : (code, numéro du libellé)."""
        out: dict[str, list[tuple]] = collections.defaultdict(list)
        if not codes:
            return out
        dsts = [f"kali_unk:{c}" for c in codes]
        for i in range(0, len(srcs), 900):
            part = srcs[i:i + 900]
            for src, dst, label in self.db.execute(
                    "SELECT src, dst, label FROM edges WHERE typelien IS NOT NULL AND src IN "
                    f"({','.join('?' * len(part))}) AND dst IN ({','.join('?' * len(dsts))})",
                    part + dsts):
                n = s4.numero_du_libelle(label)
                if n:
                    out[src].append((dst.split(":", 1)[1], n))
        return out

    def _visee(self, row: tuple, chron_cible: str, via: str) -> Optional[str]:
        """Rédaction que visait le renvoi à la date de l'article de branche.

        Par la chronique : la rédaction en vigueur au début de l'article de
        branche (`renvois.a_la_date`). Par concordance (l'article cité n'est
        plus en vigueur) : la rédaction de l'article qui le reprend, en
        vigueur le jour où l'article cité a pris fin."""
        if via == "chronique":
            return row[9]
        anc = self.ix.par_chronique.get(row[8], [])
        fins = [r.fin for r in anc]
        if not anc or any(f is None for f in fins):
            return None
        rs = self.ix.a_la_date(chron_cible, max(fins))
        return rs[0].node_id if len(rs) == 1 else None

    def _continuite(self, visee: Optional[str], de_la_matiere: Optional[str]) -> Optional[str]:
        if visee is None or de_la_matiere is None:
            return None
        if visee == de_la_matiere:
            return "meme_redaction"
        if self.chemin(visee) and self.chemin(visee) == self.chemin(de_la_matiere):
            return "meme_subdivision"
        return None

    def rattacher(self, articles: list[_Article], at: date | str,
                  matieres: Optional[list[_Matiere]] = None,
                  chroniques: Optional[dict[str, Optional[str]]] = None) -> dict[str, _Resultat]:
        """Rattache des articles de branche aux matières en vigueur à `at`.

        `matieres` : à défaut, toutes celles du régime à la date.
        `chroniques` : au lieu des matières, des articles du code (chronique →
        rédaction en vigueur à la date) ; seule la méthode `renvoi` vaut
        alors, et `Rattachement.matiere` est None.

        Règles, mesurées au §2.8 de `docs/02` :

        * un article du texte d'un arrêté n'est pas une stipulation de la
          branche : écarté (`texte_d_arrete`) ;
        * une **clause d'articulation** — l'article cite L. 2253-1 à 3 ou
          l'ancien L. 132-23, ou ses renvois touchent au moins
          `SEUIL_ENUMERATION` matières (CPPNI, « domaines de prédominance de la
          branche » qui recopient la liste) — n'est pas rattachée par renvoi :
          elle énonce l'articulation, elle ne règle pas la matière ;
        * renvoi : seulement vers un article que la matière cite comme son
          objet (`role_de_la_citation`) ; par concordance, seulement quand
          l'ancien article est repris par un seul article en vigueur (sinon
          l'article visé n'est pas déterminable) ; continuité exigée
          (`_continuite`).
        """
        at = _iso(at)
        reg = self._regime(at)
        toutes = self._cibles(reg.matieres)
        if chroniques is not None:
            cibles = {c: [(None, _Cite("", CODE_DU_TRAVAIL, "code_du_travail", "resolu", c, r,
                                       False, 0, 0))] for c, r in chroniques.items()}
            par_theme: dict[str, list[_Matiere]] = {}
            autres_codes: dict[tuple[str, str], list[_Matiere]] = {}
        else:
            ms = reg.matieres if matieres is None else matieres
            cibles = self._cibles(ms)
            par_theme = collections.defaultdict(list)
            autres_codes = collections.defaultdict(list)
            for m in ms:
                if m.lue.theme:
                    par_theme[m.lue.theme].append(m)
                for c in m.cites:
                    if c.statut == "hors_base" and c.code and c.role == "objet":
                        autres_codes[(c.code, c.num)].append(m)
        autres_codes_tous: dict[tuple[str, str], list[_Matiere]] = collections.defaultdict(list)
        for m in reg.matieres:
            for c in m.cites:
                if c.statut == "hors_base" and c.code and c.role == "objet":
                    autres_codes_tous[(c.code, c.num)].append(m)
        artic = self.chroniques_d_articulation()
        srcs = [a.node_id for a in articles if not a.texte_d_arrete]
        renvois = self._renvois_de(srcs)
        liens = self._liens_autres_codes(srcs, {c for c, _ in autres_codes_tous})
        out: dict[str, _Resultat] = {}
        for a in articles:
            if a.texte_d_arrete:
                out[a.node_id] = _Resultat([], "texte_d_arrete", False)
                continue
            rs: list[Rattachement] = []
            vus: set[tuple] = set()
            rompu = resolus = cite_articulation = False
            touchees: set[str] = set()
            notes = refs_texte = None
            candidats: list[tuple] = []
            for row in renvois.get(a.node_id, ()):
                (_, rid, origine, num, debut, fin, date_ref, methode, chron, a_date, conc) = row
                if not methode or not chron:
                    continue
                resolus = True
                suite = _json(conc, [])
                if chron in artic or any(c in artic for c in suite):
                    cite_articulation = True
                if self.ix.a_la_date(chron, at):
                    cibles_r = [(chron, "chronique")]
                else:
                    cibles_r = [(c, "concordance") for c in suite if self.ix.a_la_date(c, at)]
                    if len(cibles_r) > 1:
                        # Ancien article éclaté entre plusieurs articles en vigueur :
                        # lequel il vise n'est pas déterminable.
                        if any(c in cibles or c in toutes for c, _ in cibles_r):
                            rompu = True
                        continue
                for c, via in cibles_r:
                    for m, _cite in toutes.get(c, ()):
                        touchees.add(m.cle)
                    for m, cite in cibles.get(c, ()):
                        visee = self._visee(row, c, via)
                        cont = self._continuite(visee, cite.redaction)
                        if cont is None:
                            rompu = True
                            continue
                        candidats.append((row, m, cite, via, visee, cont))
            for code, n in liens.get(a.node_id, ()):
                for m in autres_codes_tous.get((code, n), ()):
                    touchees.add(m.cle)
            clause = cite_articulation or len(touchees) >= SEUIL_ENUMERATION
            if not clause:
                for row, m, cite, via, visee, cont in candidats:
                    (_, rid, origine, num, debut, fin, *_rest) = row
                    cle = m.cle if m is not None else None
                    if (cle, "renvoi", rid) in vus:
                        continue
                    vus.add((cle, "renvoi", rid))
                    if notes is None:
                        notes = _notes(a.text)
                    if origine == "texte" and debut is not None:
                        dans_note = any(d <= debut < f for d, f in notes)
                        span = TextSpan(node_id=a.node_id, char_start=debut, char_end=fin)
                    else:
                        if refs_texte is None:
                            refs_texte = s4.references(a.text)
                        occ = [r for r in refs_texte if r.num == num and r.rattachement in
                               ("code_du_travail", "anaphore", "non_precise")]
                        dans_note = (all(any(d <= r.debut < f for d, f in notes) for r in occ)
                                     if occ else None)
                        span = None
                    rs.append(Rattachement(
                        matiere=cle, theme=m.lue.theme if m is not None else None,
                        methode="renvoi", renvoi=rid, origine=origine, num_cite=num, via=via,
                        article_de_la_matiere=cite.num or None, redaction_visee=visee,
                        redaction_de_la_matiere=cite.redaction, continuite=cont, span=span,
                        dans_note_d_extension=dans_note))
            # Une clause d'articulation cite L. 912-1 parce que la liste le cite :
            # pas plus de rattachement par lien que par renvoi.
            for code, n in ([] if clause else liens.get(a.node_id, ())):
                for m in autres_codes.get((code, n), ()):
                    if (m.cle, "lien", n) in vus:
                        continue
                    vus.add((m.cle, "lien", n))
                    rs.append(Rattachement(matiere=m.cle, theme=m.lue.theme,
                                           methode="lien_autre_code", origine="lien", num_cite=n,
                                           article_de_la_matiere=n))
            if par_theme:
                titres = [("article", a.title)]
                if len(a.path) >= 2 and not normaliser(a.path[1]).startswith("convention collective"):
                    titres.append(("texte", a.path[1]))
                titres += [("section", s) for s in a.path[2:]]
                deja = {r.matiere for r in rs}
                contexte: Optional[list[str]] = None
                for ou, t in sorted(titres, key=lambda x: ("article", "section", "texte").index(x[0])):
                    for theme, motif in themes_du_titre(t).items():
                        requis = self.contexte_requis.get(theme)
                        if requis is not None and motif == requis[0]:
                            # Motif trop large seul : un titre de l'article doit porter
                            # le contexte de la matière (`CONTEXTE_REQUIS`).
                            if contexte is None:
                                contexte = [normaliser(x) for _, x in titres if x]
                            if not any(requis[1].search(x) for x in contexte):
                                continue
                        for m in par_theme.get(theme, ()):
                            if m.cle in deja:
                                continue
                            deja.add(m.cle)
                            rs.append(Rattachement(matiere=m.cle, theme=theme, methode="titre",
                                                   titre=t, ou=ou, motif=motif))
            cause = None
            if not rs:
                cause = ("clause_d_articulation" if clause
                         else "renvoi_rompu" if rompu else "renvois_ailleurs" if resolus
                         else "renvois_non_resolus" if a.node_id in renvois else "sans_indice")
            out[a.node_id] = _Resultat(rs, cause, clause, int(rompu))
        return out

    # -- articles de branche ---------------------------------------------------

    @staticmethod
    def _lien_convention(h: Hit, idcc: Optional[str]) -> Optional[LienConvention]:
        """Le lien par lequel `h` répond à la convention `idcc`, tel que la base le
        porte (DATA-10) : son propre IDCC (`conteneur`, lu sur sa ligne), ou le
        rattachement `texte_attache` que `PointInTime` a joint au `Hit`. Rien
        n'est recalculé ici."""
        if h.rattachement:
            r = h.rattachement
            champs = ("idcc", "code", "conteneur", "texte", "rubrique", "brochure", "origine")
            return LienConvention(type=r["type"], **{k: r.get(k) for k in champs},
                                  critere_application=r["type"] != "brochure")
        if h.idcc is not None and h.idcc == idcc:
            return LienConvention(
                type="conteneur", idcc=h.idcc, conteneur=h.conteneur,
                origine="CONTEXTE/CONTENEUR@cid" if h.conteneur else "CONTEXTE/CONTENEUR@num",
                critere_application=True)
        return None

    def _lien_brochure(self, la: LinkedAgreement, idcc: str) -> LienConvention:
        """Le lien d'un accord hors convention à `idcc` : la brochure qu'ils partagent
        (décision 0005), avec la ligne de l'étage 6 quand la base la porte."""
        row = None
        if self.pit.has_rattachements:
            row = self.db.execute(
                "SELECT conteneur, origine FROM rattachements WHERE node_id = ? AND "
                "type = 'brochure' AND idcc = ? AND brochure = ? LIMIT 1",
                (la.node_id, idcc, la.brochure)).fetchone()
        return LienConvention(type="brochure", idcc=idcc, conteneur=row[0] if row else None,
                              brochure=la.brochure, origine=row[1] if row else "NUMS_BROCH",
                              critere_application=False)

    def _article_branche(self, h: Hit, at: date, res: _Resultat,
                         garder: Optional[set[Optional[str]]] = None, *,
                         lien: Optional[LienConvention] = None) -> ArticleBranche:
        q = self.pit.qualify_reason(h.node_id, at)
        a = None
        if q:
            a = ALaDate(vigueur=q[0], opposabilite=q[1] if q[0] == "en_vigueur" else None,
                        motif=q[2])
        rs = [r for r in res.rattachements if garder is None or r.matiere in garder]
        prim = expression_de_primaute(h.text)
        chemin = _json(h.path, []) if isinstance(h.path, str) else list(h.path or [])
        forme = forme_de_l_article(h.title, chemin, h.text)
        return ArticleBranche(
            node_id=h.node_id, idcc=h.idcc, num=h.num, titre=h.title, chemin=chemin,
            etat_actuel=h.state, validite=Intervalle(debut=_d(h.valid_start), fin=_d(h.valid_end)),
            a_la_date=a, rattachements=rs, article_de_forme=forme is not None,
            forme_lue_sur=forme[0] if forme else None,
            clause_d_articulation=res.clause_d_articulation,
            expression_de_primaute=prim[2] if prim else None,
            span_primaute=TextSpan(node_id=h.node_id, char_start=prim[0], char_end=prim[1])
            if prim else None,
            provenance=_provenance(h.provenance),
            niveau=h.niveau, territoire=h.territoire, rattachement=lien)

    @staticmethod
    def _art(h: Hit) -> _Article:
        p = _json(h.path, []) if isinstance(h.path, str) else list(h.path or [])
        return _Article(h.node_id, h.title, p, h.text)

    def _hits_ti(self, conteneur: str, at: str) -> list[Hit]:
        """Articles sans IDCC d'un conteneur TI, en vigueur à `at` (règle d'intervalle)."""
        ids = [r[0] for r in self.db.execute(
            "SELECT DISTINCT a.dst FROM edges t JOIN edges a ON a.src = t.dst AND a.kind = 'contient' "
            "WHERE t.src = ? AND t.kind = 'contient' AND t.dst LIKE 'kali_text:%' "
            "AND a.dst LIKE 'kali_arti:%'", (conteneur,))]
        out = []
        for nid in ids:
            h = self.pit.article(nid)
            if h and h.idcc is None and s4.en_vigueur(h.state, h.valid_start, h.valid_end, at):
                out.append(h)
        return out

    # -- la chaîne -------------------------------------------------------------

    def cles(self, at: date) -> list[str]:
        return [m.cle for m in self._regime(at).matieres]

    def _code_de_l_article(self, num: str, code: Optional[str]) -> str:
        """Le code où lire l'article demandé : `code` s'il est donné (`LEGITEXT…`,
        préfixe `legi_text:` toléré), le Code du travail sinon. Un numéro absent
        de ce code est une erreur qui nomme les autres codes en base qui le
        portent : la base ne choisit pas le code à la place de la question."""
        code = code.strip().split(":", 1)[-1] if code else CODE_DU_TRAVAIL
        if code not in self.ix.codes:
            raise ValueError(f"code « {code} » absent de la base ; codes en base : "
                             + (", ".join(self.ix.codes) or "aucun (LEGI non ingéré)"))
        if not self.ix.par_num.get((code, num)):
            ailleurs = [c for c in self.ix.codes if c != code and self.ix.par_num.get((c, num))]
            raise ValueError(
                f"article inconnu en base dans le code {code} : {num!r}"
                + (f" ; il existe dans : {', '.join(ailleurs)} (préciser `code`)"
                   if ailleurs else ""))
        return code

    def chaine(self, at: date, idcc: str, *, matiere: Optional[str] = None,
               article: Optional[str] = None, code: Optional[str] = None,
               limite: Optional[int] = None, textes_attaches: bool = True) -> Chaine:
        """La chaîne datée pour (date, IDCC, matière ou article du code).

        `matiere` : une clé à la date (`L2253-1:6`) ou un thème
        (`salaires_minima`). `article` : un numéro d'article de code
        (`L3121-44`, `L. 3121-44`), du Code du travail, ou du code `code`
        (`LEGITEXT000006073189` pour L. 912-1 du code de la sécurité sociale,
        en base depuis DATA-14). L'un ou l'autre.

        `limite` coupe les listes, jamais le décompte : au plus `limite`
        articles dans `branche`, autant dans `clauses_d_articulation`, autant
        sous l'ensemble des accords hors convention ; None : tout. `textes_attaches` (DATA-10, décision 0010) : la population de la
        convention comprend les articles dont le texte figure dans son
        conteneur sans qu'ils la désignent, chacun avec son `rattachement` ;
        False : son propre IDCC seulement."""
        if (matiere is None) == (article is None):
            raise ValueError("chaine : une matière ou un article du code, l'un ou l'autre")
        if code is not None and article is None:
            raise ValueError("chaine : `code` ne vaut qu'avec `article`")
        reg = self._regime(at)
        avert: list[str] = []
        blocs_sortie: list[Bloc] = []
        matieres_sel: list[_Matiere] = []
        chroniques: Optional[dict[str, Optional[str]]] = None
        loi_ids: list[str] = []
        if matiere is not None:
            cle = matiere.replace("°", "").replace(" ", "")
            matieres_sel = [m for m in reg.matieres if m.cle == cle]
            if not matieres_sel and cle not in THEMES:
                raise ValueError(f"matière inconnue au {at} : {matiere!r} ; clés : "
                                 f"{', '.join(self.cles(at)) or 'aucune'} ; thèmes : "
                                 f"{', '.join(THEMES)}")
            if not matieres_sel:
                matieres_sel = [m for m in reg.matieres if m.lue.theme == cle]
            if not matieres_sel:
                residuels = [b for b in reg.blocs if b.lu.forme == "residuel"]
                blocs_sortie = [self._bloc_sortie(b, reg.textes[b.redaction]) for b in residuels]
                avert.append(
                    f"Au {at}, aucun article d'articulation ne liste la matière « {cle} »"
                    + (" ; le code prévoit, pour les matières qu'il ne liste pas, le bloc "
                       "résiduel cité." if residuels else " ; aucun bloc résiduel non plus.")
                    + " Aucun article de branche n'est rattaché : il n'y a pas de matière à "
                      "laquelle le rattacher.")
            for m in matieres_sel:
                for c in m.cites:
                    if c.redaction:
                        loi_ids.append(c.redaction)
        else:
            num = s4.normaliser_numero(article)
            code = self._code_de_l_article(num, code)
            chrons = {r.chronique for r in self.ix.par_num.get((code, num), [])}
            chroniques = {}
            for c in sorted(chrons):
                en_v = self.ix.a_la_date(c, _iso(at))
                if en_v:
                    chroniques[c] = en_v[0].node_id if len(en_v) == 1 else None
                    loi_ids += [r.node_id for r in en_v]
                else:
                    for s in self.ix.concordance(c):
                        en_s = self.ix.a_la_date(s, _iso(at))
                        if en_s:
                            chroniques[s] = en_s[0].node_id if len(en_s) == 1 else None
                            loi_ids += [r.node_id for r in en_s]
                    avert.append(f"{num} n'est pas en vigueur au {at} ; la loi restituée est "
                                 "celle des articles qui le reprennent (concordance), s'il y en a.")
            matieres_sel = [m for m in reg.matieres
                            if any(c.chronique in chroniques for c in m.cites)]
            if not matieres_sel:
                avert.append(
                    f"Au {at}, aucune matière des articles d'articulation ne cite {num}. Les "
                    "matières sans article cité (salaires minima, classifications…) ne se "
                    "rattachent pas par renvoi : le bloc de cet article n'est pas déterminable "
                    "par la base.")
        if matieres_sel:
            vus_b = []
            for m in matieres_sel:
                if m.bloc not in vus_b:
                    vus_b.append(m.bloc)
            blocs_sortie = [self._bloc_sortie(b, reg.textes[b.redaction]) for b in vus_b]

        # Branche : articles en vigueur, et ceux dont la vigueur est indécidable ;
        # sous `textes_attaches`, ceux d'un texte attaché à la convention aussi,
        # chacun avec le lien qui l'y fait répondre (`Hit.rattachement`).
        en_vigueur = self.pit.in_force(at, idcc=idcc, limit=10 ** 7,
                                       textes_attaches=textes_attaches)
        indetermines = self.pit.undetermined(at, idcc=idcc, limit=10 ** 7,
                                             textes_attaches=textes_attaches)
        tous = en_vigueur + [h for h, _ in indetermines]
        arts = [self._art(h) for h in tous]
        if chroniques is not None:
            res = self.rattacher(arts, at, chroniques=chroniques)
            garder: set[Optional[str]] = {None}
        else:
            res = self.rattacher(arts, at)
            garder = {m.cle for m in matieres_sel}
        ids_en_v = {h.node_id for h in en_vigueur}
        branche: list[ArticleBranche] = []
        non_ratt = {k: 0 for k in CAUSES_NON_RATTACHE}
        ecartes = {k: 0 for k in RAISONS_ECARTE}
        autres_mat = 0
        rattaches = rattaches_indet = 0
        census = self.pit.census(at, idcc=idcc, textes_attaches=textes_attaches)
        ratt_par_lien = {k: 0 for k in census.by_rattachement}
        for h in tous:
            r = res[h.node_id]
            siens = [x for x in r.rattachements if x.matiere in garder]
            if siens:
                lien = self._lien_convention(h, idcc)
                branche.append(self._article_branche(h, at, r, garder, lien=lien))
                if h.node_id in ids_en_v:
                    rattaches += 1
                    k = lien.type if lien and lien.type in ratt_par_lien else "conteneur"
                    ratt_par_lien[k] = ratt_par_lien.get(k, 0) + 1
                else:
                    rattaches_indet += 1
            elif h.node_id in ids_en_v:
                if r.rattachements and chroniques is None:
                    autres_mat += 1
                elif r.rattachements:
                    non_ratt["renvois_ailleurs"] += 1
                elif r.cause in ecartes:
                    ecartes[r.cause] += 1
                else:
                    non_ratt[r.cause] += 1
        branche.sort(key=_ordre_branche)
        par_methode: collections.Counter[str] = collections.Counter()
        for b in branche:
            for m in {x.methode for x in b.rattachements}:
                par_methode[m] += 1
        opp_indet = sum(1 for b in branche if b.a_la_date and b.a_la_date.vigueur == "en_vigueur"
                        and b.a_la_date.opposabilite in ("extension_non_datee",
                                                         "extension_non_renseignee",
                                                         "extension_heritee"))
        affiches = branche if limite is None else branche[:limite]

        # Clauses d'articulation de la branche.
        clauses = [self._article_branche(h, at, res[h.node_id], set(),
                                         lien=self._lien_convention(h, idcc))
                   for h in en_vigueur if res[h.node_id].clause_d_articulation
                   or expression_de_primaute(h.text)]
        clauses.sort(key=lambda b: (b.num or "", b.node_id))
        clauses_aff = clauses if limite is None else clauses[:limite]

        # Accords hors convention liés par brochure (décision 0005).
        accords: Optional[list[AccordTi]] = None
        oa = self.pit.outside_agreements(at, idcc)
        if oa is not None:
            accords = []
            # `limite` borne l'ensemble des articles listés sous les accords hors
            # convention, pas chaque accord : 11 accords liés pour l'IDCC 16, 91
            # articles rattachés à la 5° (mesuré, §2.8 de docs/02).
            reste = limite
            for la in oa.linked:
                hits = self._hits_ti(la.node_id, _iso(at))
                r_ti = self.rattacher([self._art(h) for h in hits], at, chroniques=chroniques) \
                    if chroniques is not None else self.rattacher([self._art(h) for h in hits], at)
                lien = self._lien_brochure(la, idcc)
                arts_ti = [self._article_branche(h, at, r_ti[h.node_id], garder, lien=lien)
                           for h in hits
                           if any(x.matiere in garder for x in r_ti[h.node_id].rattachements)]
                arts_ti.sort(key=_ordre_branche)
                montres = arts_ti if reste is None else arts_ti[:reste]
                if reste is not None:
                    reste -= len(montres)
                accords.append(AccordTi(conteneur=la.node_id, titre=la.title, brochure=la.brochure,
                                        articles_en_vigueur=la.in_force, rattaches=len(arts_ti),
                                        articles=montres))
            if oa.linked:
                avert.append(
                    f"{len(oa.linked)} accord(s) hors convention partagent une brochure avec "
                    f"l'IDCC {idcc} : regroupement éditorial du Journal officiel, pas un critère "
                    "d'application ; à examiner, jamais présumés applicables (décision 0005).")

        vigueur_indet = {"validite_indeterminee": census.undetermined_validity, **census.by_interval}
        cites_nr = sum(1 for m in matieres_sel for c in m.cites if c.statut != "resolu")
        if any(x.methode == "titre" for b in branche for x in b.rattachements):
            avert.append("Les rattachements par titre sont des indices : le titre de l'article, "
                         "de sa section ou de son texte contient les mots de la matière.")
        if any(x.dans_note_d_extension for b in branche for x in b.rattachements):
            avert.append("Certains renvois ne figurent que dans une note de réserve ou "
                         "d'exclusion d'extension, écrite par l'arrêté et non par les "
                         "signataires (`dans_note_d_extension`).")
        if any(b.article_de_forme for b in branche):
            avert.append("Des articles de forme (préambule, dépôt, extension, entrée en "
                         "vigueur…) suivent le titre de leur texte (`article_de_forme`) ; "
                         "reconnus à leur titre, ou, sans titre, à celui de leur section ou à "
                         "leurs premiers mots (`forme_lue_sur`).")
        n_att = census.by_rattachement.get("texte_attache", 0)
        if n_att:
            avert.append(
                f"{n_att} article(s) en vigueur répondent à l'IDCC {idcc} par un texte attaché "
                f"(`rattachement.type` = texte_attache), dont {ratt_par_lien.get('texte_attache', 0)} "
                "rattaché(s) à la demande : leur texte figure dans le conteneur de la convention, "
                "mais la source les range sous une autre convention ou un accord hors "
                "convention ; lien non daté par la source, territoire à vérifier (`territoire`).")
        if len(affiches) < len(branche) or len(clauses_aff) < len(clauses) or any(
                len(t.articles) < t.rattaches for t in accords or []):
            avert.append("Listes coupées à `limite` : totaux dans `decompte` (rattaches, "
                         "clauses_listees) et `accords_ti[].rattaches` ; resserrer la demande "
                         "ou relever la limite.")
        for num, r in reg.redactions:
            if not any(m.redaction == r.node_id for m in matieres_sel):
                continue
            n = nota_de(self.db, r.node_id)
            if n.statut == "lu":
                msg = f"{num} : la source porte un NOTA — {n.texte}"
                if n.date_application:
                    msg += (f" (date d'application lue : {n.date_application}, "
                            f"{n.rapport_a_la_vigueur} ; lue, pas appliquée)")
                avert.append(msg)
            elif n.statut == "non_lu":
                avert.append(LIMITE_NOTA_NON_LU.format(nums=num))
        decompte = DecompteArticulation(
            date=at, articles_en_vigueur=census.in_force, rattaches=rattaches,
            rattaches_vigueur_non_determinable=rattaches_indet, affiches=len(affiches),
            par_methode=dict(sorted(par_methode.items())),
            rattaches_a_d_autres_matieres=autres_mat if chroniques is None else None,
            ecartes=ecartes, non_rattaches=non_ratt, vigueur_non_determinable=vigueur_indet,
            opposabilite_non_determinable=opp_indet, articles_cites_non_resolus=cites_nr,
            accords_ti_lies=len(oa.linked) if oa is not None else None,
            accords_ti_non_situes=oa.unsituated if oa is not None else None,
            niveau_entreprise="non_ingere",
            en_vigueur_par_rattachement=dict(census.by_rattachement),
            rattaches_par_rattachement=ratt_par_lien,
            clauses_listees=len(clauses), clauses_affichees=len(clauses_aff))
        attaches = bool(textes_attaches and self.pit.has_rattachements)
        return Chaine(
            demande=Demande(date=at, idcc=idcc, matiere=matiere, article=article,
                            code=code if article is not None else None,
                            textes_attaches=attaches),
            regime=self.regime(at),
            matieres=[self._matiere_sortie(m) for m in matieres_sel],
            blocs=blocs_sortie,
            loi=[self._redaction_legi(n, at) for n in dict.fromkeys(loi_ids)],
            branche=affiches, clauses_d_articulation=clauses_aff, accords_ti=accords,
            decompte=decompte, avertissements=avert, portee=PORTEE)

    # -- mesures (§2.8 de docs/02) ---------------------------------------------

    def _articles_en_vigueur(self, at: str, *, idcc: Optional[str] = None,
                             sans_idcc: bool = False) -> list[_Article]:
        """Rédactions KALI en vigueur à `at` par la règle d'intervalle de
        `PointInTime` et de l'étage 4, sans les fenêtres consignées."""
        where = ["fond = 'kali'", "+kind = 'article'"]
        params: list[Any] = []
        if idcc:
            where.append("idcc = ?")
            params.append(idcc)
        elif sans_idcc:
            where.append("idcc IS NULL")
        else:
            where.append("idcc IS NOT NULL")
        out = []
        for nid, title, path, text, state, vs, ve in self.db.execute(
                "SELECT node_id, title, path, text, state, valid_start, valid_end FROM nodes WHERE "
                + " AND ".join(where), params):
            if s4.en_vigueur(state, vs, ve, at):
                out.append(_Article(nid, title, _json(path, []), text))
        return out

    def mesure(self, dates: Iterable[date], *, idcc: Optional[str] = None,
               sans_idcc: bool = False) -> dict[str, Any]:
        """Les mesures du §2.8 de `docs/02`, en lecture seule.

        Par date : les matières par bloc ; le rattachement des articles de
        branche en vigueur (tous IDCC, ou un seul), par méthode (inclusif, et
        exclusif dans l'ordre renvoi, lien, titre) et par matière ; la
        continuité des renvois ; le non déterminable par cause. Environ une
        minute par date sur le fonds."""
        self._precharger_chemins()
        out: dict[str, Any] = {}
        for at in dates:
            at = _iso(at)
            reg = self._regime(at)
            blocs = []
            for b in reg.blocs:
                blocs.append({
                    "article": b.article, "redaction": b.redaction, "forme": b.lu.forme,
                    "regle": b.lu.regle, "matieres": [
                        {"cle": m.cle, "theme": m.lue.theme,
                         "cites": {c.num: c.statut for c in m.cites}} for m in b.matieres]})
            arts = self._articles_en_vigueur(at, idcc=idcc, sans_idcc=sans_idcc)
            res = self.rattacher(arts, at)
            inclusif: collections.Counter[str] = collections.Counter()
            exclusif: collections.Counter[str] = collections.Counter()
            par_matiere: dict[str, collections.Counter[str]] = collections.defaultdict(
                collections.Counter)
            continuite: collections.Counter[str] = collections.Counter()
            causes: collections.Counter[str] = collections.Counter()
            divers: collections.Counter[str] = collections.Counter()
            for a in arts:
                r = res[a.node_id]
                if r.clause_d_articulation:
                    divers["clauses_d_articulation"] += 1
                if expression_de_primaute(a.text):
                    divers["expression_de_primaute"] += 1
                    if r.rattachements:
                        divers["expression_de_primaute_et_rattache"] += 1
                if not r.rattachements:
                    causes[r.cause] += 1
                    continue
                ms = {x.methode for x in r.rattachements}
                for mth in ms:
                    inclusif[mth] += 1
                exclusif[next(m for m in ("renvoi", "lien_autre_code", "titre") if m in ms)] += 1
                forme = forme_de_l_article(a.title, a.path, a.text)
                if forme:
                    divers["rattaches_articles_de_forme"] += 1
                    divers[f"rattaches_articles_de_forme_par_{forme[0]}"] += 1
                if any(x.dans_note_d_extension for x in r.rattachements):
                    divers["rattaches_par_une_note_d_extension"] += 1
                for x in r.rattachements:
                    par_matiere[x.matiere][x.methode] += 1
                    if x.methode == "renvoi":
                        continuite[f"{x.via}:{x.continuite}"] += 1
                if len({x.matiere for x in r.rattachements}) > 1:
                    divers["plusieurs_matieres"] += 1
                if r.rompus:
                    divers["rattaches_avec_un_renvoi_rompu"] += 1
            rattaches = sum(exclusif.values())
            out[at] = {
                "blocs": blocs,
                "articles_en_vigueur": len(arts),
                "rattaches": rattaches,
                "rattaches_pct": round(100 * rattaches / len(arts), 2) if arts else None,
                "par_methode_inclusif": dict(inclusif.most_common()),
                "par_methode_exclusif": dict(exclusif.most_common()),
                "par_matiere": {k: dict(v.most_common()) for k, v in sorted(par_matiere.items())},
                "renvois_continuite": dict(continuite.most_common()),
                "ecartes": {k: causes.get(k, 0) for k in RAISONS_ECARTE},
                "non_rattaches": {k: causes.get(k, 0) for k in CAUSES_NON_RATTACHE},
                "divers": dict(divers.most_common()),
            }
        return out

    def mesure_motif(self, dates: Iterable[date], *, theme: str = "mutualisation_formation",
                     exemples: int = 15) -> dict[str, Any]:
        """Un motif à contexte (`CONTEXTE_REQUIS`), avant et après la règle (DATA-21).

        Par date, sur les articles de convention en vigueur : les rattachements par
        titre au thème, avec le lexique d'avant (`contexte_requis={}`) et avec la
        règle ; ceux du motif seul, retenus ou écartés ; parmi eux, ceux dont le
        titre parle de risques, de prévoyance, de santé, de garanties ou d'assureur
        sans parler de formation (le compte d'EVAL-03, §4.4 de `docs/08`) ; les
        titres retenus et écartés les plus fréquents. Lecture seule ; environ 30 s
        par date sur le fonds."""
        if theme not in CONTEXTE_REQUIS:
            raise ValueError(f"thème sans contexte requis : {theme!r} ; "
                             f"thèmes : {', '.join(CONTEXTE_REQUIS)}")
        motif = CONTEXTE_REQUIS[theme][0]
        self._precharger_chemins()
        avant = Articulation(self.pit, contexte_requis={})
        avant._ix, avant._chemins = self.ix, self._chemins

        def du_theme(res: dict[str, _Resultat]) -> dict[str, Rattachement]:
            return {nid: x for nid, r in res.items() for x in r.rattachements
                    if x.theme == theme and x.methode == "titre"}

        def risques(x: Rattachement) -> bool:
            t = normaliser(x.titre)
            return bool(_RE_RISQUES_EVAL03.search(t)) and "formation" not in t

        out: dict[str, Any] = {}
        for at in dates:
            at = _iso(at)
            arts = self._articles_en_vigueur(at)
            av = du_theme(avant.rattacher(arts, at))
            ap = du_theme(self.rattacher(arts, at))
            seul = {n: x for n, x in av.items() if x.motif == motif}
            retenus = {n: ap[n] for n in seul if n in ap}
            ecartes = {n: x for n, x in seul.items() if n not in ap}
            out[at] = {
                "titre_avant": len(av), "titre_apres": len(ap),
                "motif_seul_avant": len(seul), "motif_seul_retenus": len(retenus),
                "motif_seul_ecartes": len(ecartes),
                "autres_perdus": len(set(av) - set(ap) - set(seul)),
                "risques_sans_formation_avant": sum(risques(x) for x in seul.values()),
                "risques_sans_formation_retenus": sum(risques(x) for x in retenus.values()),
                "titres_retenus": collections.Counter(
                    x.titre for x in retenus.values()).most_common(exemples),
                "titres_ecartes": collections.Counter(
                    x.titre for x in ecartes.values()).most_common(exemples),
            }
        return out

    def echantillon(self, at: date, *, methode: str, n: int = 40, graine: int = 1,
                    theme: Optional[str] = None, idcc: Optional[str] = None) -> list[dict]:
        """Rattachements tirés au hasard (graine fixée), pour le contrôle manuel."""
        at = _iso(at)
        arts = self._articles_en_vigueur(at, idcc=idcc)
        res = self.rattacher(arts, at)
        par_id = {a.node_id: a for a in arts}
        pool = [(nid, x) for nid, r in res.items() for x in r.rattachements
                if x.methode == methode and (theme is None or x.theme == theme)]
        pool.sort(key=lambda t: (t[0], t[1].matiere or ""))
        rnd = random.Random(graine)
        out = []
        for nid, x in rnd.sample(pool, min(n, len(pool))):
            a = par_id[nid]
            out.append({"node_id": nid, "matiere": x.matiere, "theme": x.theme,
                        "titre_article": a.title, "titre_rattache": x.titre, "ou": x.ou,
                        "num_cite": x.num_cite, "continuite": x.continuite,
                        "texte": (a.text or "")[:300]})
        return out


def _ordre_branche(b: ArticleBranche) -> tuple:
    def rang(x: Rattachement) -> int:
        if x.methode == "renvoi":
            return 0 if x.continuite == "meme_redaction" else 1
        if x.methode == "lien_autre_code":
            return 2
        return 3 + ("article", "section", "texte").index(x.ou or "texte")
    meilleur = min((rang(x) for x in b.rattachements), default=9)
    return (b.article_de_forme, meilleur, b.idcc or "", b.num or "", b.node_id)


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------


def _base_par_defaut() -> Path:
    """`JURIS_DB`, sinon la référence sous `JURIS_DATA_ROOT` (`juris/config.py`)."""
    return base_par_defaut()


def _date(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def _texte_regime(r: Regime) -> list[str]:
    out = [f"Articulation au {r.date} :"]
    for a in r.articles:
        v = a.redaction.validite
        out.append(f"  {a.num} — {a.redaction.node_id} [{v.debut or '-∞'} → {v.fin or '∞'}[")
        for b in a.blocs:
            out.append(f"    bloc {b.forme}, règle {b.regle or '—'} (« {b.indice or '—'} »)")
            for m in b.matieres:
                cites = ", ".join(f"{c.num}{'' if c.statut == 'resolu' else ' (' + c.statut + ')'}"
                                  for c in m.articles_cites)
                out.append(f"      {m.cle:<14} {m.theme or '—':<30} {m.libelle[:70]}"
                           + (f"  [{cites}]" if cites else ""))
        if not a.blocs:
            out.append("    aucune liste de matières")
        if a.nota:
            out.append(f"    NOTA : {a.nota.texte}")
            if a.nota.date_application:
                out.append(f"      date d'application lue : {a.nota.date_application} "
                           f"({a.nota.rapport_a_la_vigueur} ; lue, pas appliquée)")
            if a.nota.provenance:
                out.append(f"      source : {a.nota.provenance.archive}")
    if r.articles_hors_vigueur:
        out.append(f"  hors vigueur à la date : {', '.join(r.articles_hors_vigueur)}")
    out += [f"  limite : {x}" for x in r.limites]
    return out


def _lien_texte(b: ArticleBranche) -> str:
    """Suffixe d'une ligne d'article : niveau, territoire et lien à la convention,
    quand ils disent quelque chose (texte attaché, brochure, accord régional)."""
    out = []
    r = b.rattachement
    if r is not None and r.type == "texte_attache":
        out.append(f"texte attaché ({r.rubrique or '?'}), rangé sous l'IDCC {b.idcc or 'aucun'}")
    elif r is not None and r.type == "brochure":
        out.append(f"brochure {r.brochure}, éditorial")
    if b.niveau and b.niveau != "branche":
        out.append(b.niveau)
    # La source écrit « NATIONAL » ou « A NATIONAL » ; le reste est infra-national.
    if b.territoire and b.territoire.split()[-1] != "NATIONAL":
        out.append(f"territoire {b.territoire}")
    return "".join(f" · {x}" for x in out)


def _texte_chaine(c: Chaine, limite: int) -> list[str]:
    d = c.decompte
    out = [f"Chaîne au {c.demande.date}, IDCC {c.demande.idcc}, "
           + (f"matière {c.demande.matiere}" if c.demande.matiere else
              f"article {c.demande.article}"
              + (f" ({c.demande.code})" if c.demande.code and c.demande.code != CODE_DU_TRAVAIL
                 else ""))]
    for m in c.matieres:
        out.append(f"  matière {m.cle} ({m.theme or '—'}) : {m.libelle}")
    for b in c.blocs:
        out.append(f"  bloc {b.article} {b.forme}, règle {b.regle or '—'} : {b.clause[:300]}")
    for r in c.loi:
        v = r.validite
        out.append(f"  loi : {r.num} {r.node_id} [{v.debut or '-∞'} → {v.fin or '∞'}[ "
                   f"({r.niveau or 'niveau ?'})")
    par_lien = ", ".join(f"{k} {v}" for k, v in d.en_vigueur_par_rattachement.items())
    out.append(f"  branche : {d.rattaches} en vigueur rattachés sur {d.articles_en_vigueur}"
               + (f" ({par_lien})" if par_lien else "")
               + f" (+{d.rattaches_vigueur_non_determinable} de vigueur non déterminable) ; "
               f"par méthode {d.par_methode}"
               + (f" ; rattachés par lien {d.rattaches_par_rattachement}"
                  if d.rattaches_par_rattachement.get("texte_attache") else ""))
    for b in c.branche[:limite]:
        x = b.rattachements[0]
        how = (f"renvoi {x.num_cite} ({x.via}, {x.continuite}"
               + (", note d'extension" if x.dans_note_d_extension else "") + ")"
               if x.methode == "renvoi" else
               f"lien {x.num_cite}" if x.methode == "lien_autre_code" else
               f"titre ({x.ou}) « {(x.titre or '')[:60]} »")
        a = b.a_la_date
        out.append(f"    {b.node_id} art. {b.num or '—'} · {a.vigueur if a else '?'}"
                   f"/{(a.opposabilite or a.motif or '—') if a else '?'} · {how}"
                   + (" · forme" if b.article_de_forme else "") + _lien_texte(b))
    total = d.rattaches + d.rattaches_vigueur_non_determinable
    vus = min(limite, len(c.branche))
    if total > vus:
        out.append(f"    … {total - vus} de plus (--json, --limit pour les lister)")
    n_cl = d.clauses_listees if d.clauses_listees is not None else len(c.clauses_d_articulation)
    out.append(f"  clauses d'articulation de la branche : {n_cl}")
    for b in c.clauses_d_articulation[:limite]:
        out.append(f"    {b.node_id} art. {b.num or '—'} {b.titre or ''}" + _lien_texte(b))
    if n_cl > min(limite, len(c.clauses_d_articulation)):
        out.append(f"    … {n_cl - min(limite, len(c.clauses_d_articulation))} de plus")
    if c.accords_ti is not None:
        out.append(f"  accords hors convention liés par brochure : {len(c.accords_ti)} "
                   f"(non situés : {d.accords_ti_non_situes})")
        for t in c.accords_ti:
            out.append(f"    {t.conteneur} [{t.brochure}] {(t.titre or '')[:70]} : "
                       f"{t.rattaches} article(s) rattaché(s) sur {t.articles_en_vigueur}")
    out.append(f"  écartés (raison connue) : {d.ecartes}")
    out.append(f"  non rattachés (non déterminable) : {d.non_rattaches}"
               + (f" ; rattachés à d'autres matières : {d.rattaches_a_d_autres_matieres}"
                  if d.rattaches_a_d_autres_matieres is not None else ""))
    out.append(f"  vigueur non déterminable : {d.vigueur_non_determinable} ; opposabilité non "
               f"déterminable (listés) : {d.opposabilite_non_determinable} ; articles cités non "
               f"résolus : {d.articles_cites_non_resolus} ; entreprise : {d.niveau_entreprise}")
    out += [f"  ! {a}" for a in c.avertissements]
    out.append(f"  portée : {c.portee}")
    return out


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m juris.query.articulation",
                                description=__doc__.split("\n\n")[0])
    p.add_argument("--db", type=Path, default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("regime", help="articles d'articulation et blocs à une date")
    s.add_argument("--date", type=_date, required=True)
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("chaine", help="loi, bloc, branche, accords liés, non déterminable")
    s.add_argument("--date", type=_date, required=True)
    s.add_argument("--idcc", required=True)
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--matiere", help="clé à la date (L2253-1:6) ou thème (salaires_minima)")
    g.add_argument("--article", help="article de code (L3121-44), du Code du travail par défaut")
    s.add_argument("--code", help="avec --article : code LEGITEXT… (LEGITEXT000006073189 pour "
                                  "L. 912-1 du code de la sécurité sociale)")
    s.add_argument("--limite", type=int, default=30)
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("mesure", help="couverture du rattachement (§2.8 de docs/02)")
    s.add_argument("--date", type=_date, action="append", required=True)
    s.add_argument("--idcc")
    s.add_argument("--sans-idcc", action="store_true", help="les accords hors convention")
    s = sub.add_parser("echantillon", help="rattachements tirés au hasard, contrôle manuel")
    s.add_argument("--date", type=_date, required=True)
    s.add_argument("--methode", choices=("renvoi", "lien_autre_code", "titre"), required=True)
    s.add_argument("--theme")
    s.add_argument("--idcc")
    s.add_argument("--n", type=int, default=40)
    s.add_argument("--graine", type=int, default=1)
    s = sub.add_parser("motif", help="un motif à contexte, avant et après (DATA-21)")
    s.add_argument("--date", type=_date, action="append", required=True)
    s.add_argument("--theme", default="mutualisation_formation")
    s.add_argument("--exemples", type=int, default=15)
    a = p.parse_args(argv)
    db = a.db or _base_par_defaut()
    if not db.exists():
        print(f"base absente : {db}", file=sys.stderr)
        return 2
    art = Articulation(db)
    try:
        if a.cmd == "regime":
            r = art.regime(a.date)
            print(r.model_dump_json(indent=1) if a.json else "\n".join(_texte_regime(r)))
        elif a.cmd == "chaine":
            try:
                # Tout dans le modèle ; le texte coupe à `--limite` à l'affichage.
                c = art.chaine(a.date, a.idcc, matiere=a.matiere, article=a.article, code=a.code)
            except ValueError as e:
                print(json.dumps({"erreur": str(e)}, ensure_ascii=False) if a.json else str(e),
                      file=sys.stdout if a.json else sys.stderr)
                return 2
            print(c.model_dump_json(indent=1) if a.json else "\n".join(_texte_chaine(c, a.limite)))
        elif a.cmd == "mesure":
            print(json.dumps(art.mesure(a.date, idcc=a.idcc, sans_idcc=a.sans_idcc),
                             ensure_ascii=False, indent=1))
        elif a.cmd == "echantillon":
            print(json.dumps(art.echantillon(a.date, methode=a.methode, n=a.n, graine=a.graine,
                                             theme=a.theme, idcc=a.idcc),
                             ensure_ascii=False, indent=1))
        elif a.cmd == "motif":
            print(json.dumps(art.mesure_motif(a.date, theme=a.theme, exemples=a.exemples),
                             ensure_ascii=False, indent=1))
    finally:
        art.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
