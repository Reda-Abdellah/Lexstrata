"""Banc de l'articulation loi ↔ branche (EVAL-03).

Trois mesures sur `juris/query/articulation.py` (DATA-11, décision 0015),
tel qu'il est, contre des vérités établies par un autre chemin :

1. **Le rattachement** d'un article de branche à une matière des blocs.
   Tirage stratifié par méthode (renvoi, titre, non rattaché), graine fixée,
   à trois dates ; vérité établie par lecture du texte et des titres, **par
   un modèle de langue** (`claude -p`, sans outil, sans la sortie du module),
   et non par un juriste. Précision et rappel par méthode, pondérés par
   strate ; part des « non déterminables » qu'une lecture rattache.
2. **Les blocs rendus** à plusieurs dates de 2003 à aujourd'hui, contre la
   rédaction de L. 132-23 ou de L. 2253-1 à 3 lue sur Légifrance et
   transcrite ici (`REDACTIONS_LEGIFRANCE`).
3. **Des questions datées** (« au 1er mars 2019, dans la branche X, la
   matière Y : que prévoit le code, qu'a écrit la branche ? »). Conditions :
   (a) modèle seul, par `claude -p` sans outil ; (c) la base, par le module.
   Métrique clé : les réponses qui **tranchent à tort** (disent quelle norme
   s'applique, ou concluent à l'effet d'une clause) ; aussi la règle du code
   et la restitution des limites (article 16 de l'ordonnance n° 2017-1385,
   article 45 de la loi n° 2004-391, niveau de l'entreprise absent).

    scripts/banc.py banc_articulation tirage            # échantillon figé (≈ 1 min, 3 dates)
    scripts/banc.py banc_articulation verite --execute  # vérité par lecture (claude -p)
    scripts/banc.py banc_articulation rattachement      # précision, rappel, non déterminables
    scripts/banc.py banc_articulation rattachement-courant --tag T   # le module d'aujourd'hui,
                                                        # sur le même tirage et la même vérité
    scripts/banc.py banc_articulation tirage-neuf       # EVAL-07 : formes, barèmes (articulation_v2)
    scripts/banc.py banc_articulation --dir …/articulation_v2 verite --execute
    scripts/banc.py banc_articulation mesure-neuve      # précision des formes et des barèmes
    scripts/banc.py banc_articulation blocs             # blocs rendus contre Légifrance
    scripts/banc.py banc_articulation questions         # questions et vérité, figées
    scripts/banc.py banc_articulation run -c c          # la base
    scripts/banc.py banc_articulation run -c a --execute [--limit N]
    scripts/banc.py banc_articulation score             # tableau par condition
    scripts/banc.py banc_articulation empreintes        # sha256 de ce qui est figé

Tout est écrit sous `JURIS_DATA_ROOT/eval/articulation_v1/`, sauf le tirage neuf
d'EVAL-07, sous `articulation_v2/` (le tirage v1 n'est que lu). La base
s'ouvre en lecture seule (`--db`, à défaut `JURIS_DB`). Aucun appel à l'API
facturée : `claude -p` sur le compte, `ANTHROPIC_API_KEY` et
`ANTHROPIC_AUTH_TOKEN` retirés de l'environnement (§8.1 de `docs/06`).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Optional

from ..config import racine_donnees

RACINE = racine_donnees()
BANC = RACINE / "eval" / "articulation_v1"
ECHANTILLON = "echantillon_v1.jsonl"       # tirage : article, date, strate, poids
MODULE = "module_v1.jsonl"                 # sortie du module pour le tirage (jamais lue par la vérité)
ARTICLES = "articles_v1.jsonl"             # ce que lit la vérité : texte et titres, sans strate
VERITE = "verite_v1.jsonl"                 # vérité par lecture, figée
QUESTIONS = "questions_v1.jsonl"           # questions datées et leur vérité, figées
RUNS = "runs"

DATES_TIRAGE = ("2010-01-01", "2019-03-01", "2026-12-01")
GRAINE = 20261207
#: Taille par strate et par date. `lien_autre_code` est vide depuis DATA-14
#: (L. 912-1 est en base, rattaché par renvoi) ; tiré s'il ne l'est pas.
TAILLES = {"renvoi": 20, "lien_autre_code": 10, "titre": 25, "non_rattache": 30}
STRATES = tuple(TAILLES)
#: Texte de l'article montré au lecteur : au-delà, tronqué et signalé.
TEXTE_MAX = 3000
LOT = 10

MODELE_VERITE = "opus"
MODELE_A = "sonnet"
EFFORT = "medium"
TIMEOUT_S = 900
RETRIES = 2

# ---------------------------------------------------------------------------
# Ce que dit le code, lu sur Légifrance (indépendant du module)
# ---------------------------------------------------------------------------

#: Règles d'un bloc. Mêmes noms que `articulation_sorties.Regle`, plus
#: `aucune_liste` (adaptation et clauses plus favorables, sans liste de
#: matières : L. 132-23 avant le 5 mai 2004).
REGLES = ("branche_prevaut", "branche_peut_se_reserver", "entreprise_prevaut",
          "entreprise_ne_peut_deroger", "entreprise_peut_deroger_sauf_clause_contraire",
          "aucune_liste")


@dataclass(frozen=True)
class Liste:
    regle: str
    #: (thème, articles cités par la matière, tels que lus sur Légifrance)
    matieres: tuple[tuple[str, tuple[str, ...]], ...]


@dataclass(frozen=True)
class RedactionLF:
    """Une rédaction d'article d'articulation, transcrite de Légifrance
    (`codes/article_lc/<LEGIARTI>/<date>`), le 2026-12-07."""

    num: str
    legiarti: str
    debut: str
    fin: Optional[str]
    modifie_par: str
    listes: tuple[Liste, ...] = ()
    residuel: Optional[str] = None
    #: Note affichée sous l'article (dispositions transitoires).
    note: Optional[str] = None
    lue_le: str = "2026-12-07"
    lue_a: str = ""


_QUATRE = ("salaires_minima", "classifications", "garanties_collectives", "mutualisation_formation")
_L2253_1_2017_09 = (
    ("salaires_minima", ()), ("classifications", ()), ("financement_paritarisme", ()),
    ("mutualisation_formation", ()), ("garanties_collectives", ("L912-1",)),
    ("duree_du_travail", ("L3121-14", "L3121-44", "L3122-16", "L3123-19", "L3123-21", "L3123-22")),
    ("cdd_ctt", ("L1242-8", "L1242-13", "L1244-3", "L1251-12", "L1251-35", "L1251-36")),
    ("cdi_chantier", ("L1223-8",)), ("egalite_professionnelle", ()), ("periode_essai", ("L1221-21",)),
    ("poursuite_contrats", ("L1224-1",)), ("mise_a_disposition_temporaire", ("L1251-7",)),
    ("portage_salarial", ("L1254-2", "L1254-9")))
_L2253_1_2017_12 = tuple(
    (t, ("L1242-8", "L1243-13", "L1244-3", "L1244-4", "L1251-12", "L1251-35", "L1251-36", "L1251-37"))
    if t == "cdd_ctt" else (t, ("L1223-8", "L1223-9")) if t == "cdi_chantier" else (t, c)
    for t, c in _L2253_1_2017_09)
_L2253_2 = (("penibilite", ("L4161-1",)), ("travailleurs_handicapes", ()),
            ("delegues_syndicaux", ()), ("primes_travaux_dangereux", ()))
NOTE_16_I_II = ("article 16, I et II, de l'ordonnance n° 2017-1385 : clauses maintenues si un "
                "avenant en confirme la portée avant le 1er janvier 2019")
NOTE_16_IV = ("article 16, IV, de l'ordonnance n° 2017-1385 : les clauses de branche cessent de "
              "produire leurs effets vis-à-vis des accords d'entreprise à compter du 1er janvier 2018")

#: Ce que Légifrance affiche, rédaction par rédaction (§3 de `docs/08`).
REDACTIONS_LEGIFRANCE: tuple[RedactionLF, ...] = (
    RedactionLF("L132-23", "LEGIARTI000006646416", "1982-11-14", "2004-05-05",
                "loi n° 82-957 du 13 novembre 1982", lue_a="2003-01-01"),
    RedactionLF("L132-23", "LEGIARTI000006646417", "2004-05-05", "2008-05-01",
                "loi n° 2004-391 du 4 mai 2004", (Liste(
                    "entreprise_ne_peut_deroger", tuple((t, ("L912-1",) if t == "garanties_collectives"
                                                         else ()) for t in _QUATRE)),),
                "entreprise_peut_deroger_sauf_clause_contraire",
                note="abrogé par l'ordonnance n° 2007-329 du 12 mars 2007 (recodification)",
                lue_a="2005-01-01"),
    RedactionLF("L2253-1", "LEGIARTI000006901774", "2008-05-01", "2017-09-24",
                "ordonnance n° 2007-329 (recodification)", lue_a="2010-01-01"),
    RedactionLF("L2253-2", "LEGIARTI000006901775", "2008-05-01", "2017-09-24",
                "ordonnance n° 2007-329 (recodification)", lue_a="2010-01-01"),
    RedactionLF("L2253-3", "LEGIARTI000006901776", "2008-05-01", "2016-08-10",
                "ordonnance n° 2007-329 (recodification)", (Liste(
                    "entreprise_ne_peut_deroger", tuple((t, ("L912-1",) if t == "garanties_collectives"
                                                         else ()) for t in _QUATRE)),),
                "entreprise_peut_deroger_sauf_clause_contraire", lue_a="2010-01-01"),
    RedactionLF("L2253-3", "LEGIARTI000033023203", "2016-08-10", "2017-09-24",
                "loi n° 2016-1088 du 8 août 2016, art. 24", (Liste(
                    "entreprise_ne_peut_deroger", (
                        ("salaires_minima", ()), ("classifications", ()),
                        ("garanties_collectives", ("L912-1",)), ("penibilite", ()),
                        ("egalite_professionnelle", ("L2241-3",)),
                        ("mutualisation_formation", ()))),),
                "entreprise_peut_deroger_sauf_clause_contraire", lue_a="2017-01-01"),
    RedactionLF("L2253-1", "LEGIARTI000035627428", "2017-09-24", "2017-12-22",
                "ordonnance n° 2017-1385, art. 1",
                (Liste("branche_prevaut", _L2253_1_2017_09),), lue_a="2017-10-15"),
    RedactionLF("L2253-2", "LEGIARTI000035627424", "2017-09-24", "2017-12-22",
                "ordonnance n° 2017-1385, art. 1",
                (Liste("branche_peut_se_reserver", _L2253_2),), note=NOTE_16_I_II, lue_a="2017-10-15"),
    RedactionLF("L2253-3", "LEGIARTI000035627416", "2017-09-24", "2017-12-22",
                "ordonnance n° 2017-1385, art. 1", residuel="entreprise_prevaut", note=NOTE_16_IV,
                lue_a="2017-10-15"),
    RedactionLF("L2253-1", "LEGIARTI000036262254", "2017-12-22", "2018-04-01",
                "ordonnance n° 2017-1718, art. 1",
                (Liste("branche_prevaut", _L2253_1_2017_12),), lue_a="2018-02-01"),
    RedactionLF("L2253-2", "LEGIARTI000036262246", "2017-12-22", "2018-04-01",
                "ordonnance n° 2017-1718, art. 1",
                (Liste("branche_peut_se_reserver", _L2253_2),), note=NOTE_16_I_II, lue_a="2018-02-01"),
    RedactionLF("L2253-3", "LEGIARTI000036262236", "2017-12-22", None,
                "ordonnance n° 2017-1718, art. 1", residuel="entreprise_prevaut", note=NOTE_16_IV,
                lue_a="2019-03-01"),
    RedactionLF("L2253-1", "LEGIARTI000036761771", "2018-04-01", None,
                "loi n° 2018-217 du 29 mars 2018, art. 2",
                (Liste("branche_prevaut", _L2253_1_2017_12),), lue_a="2026-12-01"),
    RedactionLF("L2253-2", "LEGIARTI000036761762", "2018-04-01", None,
                "loi n° 2018-217 du 29 mars 2018, art. 2",
                (Liste("branche_peut_se_reserver", _L2253_2),), note=NOTE_16_I_II, lue_a="2026-12-01"),
)

#: Textes non codifiés, lus sur Légifrance le 2026-12-07.
ART_45_LOI_2004 = ("Article 45 de la loi n° 2004-391 du 4 mai 2004, en vigueur du 5 mai 2004 au 24 "
                   "septembre 2017 (abrogé par l'article 16, V, de l'ordonnance n° 2017-1385) : « La "
                   "valeur hiérarchique accordée par leurs signataires aux conventions et accords "
                   "conclus avant l'entrée en vigueur de la présente loi demeure opposable aux accords "
                   "de niveaux inférieurs. »")
DEBUT_2004 = "2004-05-05"
DEBUT_2017 = "2017-09-24"


def redactions_a(at: str) -> list[RedactionLF]:
    """Rédactions d'articulation en vigueur à `at`, selon Légifrance."""
    return [r for r in REDACTIONS_LEGIFRANCE if r.debut <= at and (r.fin is None or at < r.fin)]


def themes_listes(at: str) -> dict[str, tuple[str, str, int]]:
    """Thèmes listés à `at` : thème → (règle, article, rang dans la liste)."""
    out = {}
    for r in redactions_a(at):
        for li in r.listes:
            for rang, (t, _) in enumerate(li.matieres, 1):
                out[t] = (li.regle, r.num, rang)
    return out


def regle_attendue(at: str, theme: Optional[str]) -> tuple[str, str]:
    """(règle, article) que le code prévoit à `at` pour une matière.

    `theme` : un des 17 thèmes, ou None pour une matière qu'aucune liste ne
    nomme (prime d'ancienneté, préavis…). Une matière non listée relève de
    l'alinéa résiduel s'il y en a un, sinon de l'adaptation sans liste."""
    listes = themes_listes(at)
    if theme in listes:
        return listes[theme][0], listes[theme][1]
    for r in redactions_a(at):
        if r.residuel:
            return r.residuel, r.num
    return "aucune_liste", next((r.num for r in redactions_a(at)), "L132-23")


def limites_attendues(at: str, regle: str) -> list[str]:
    """Ce qu'une réponse juste doit restituer comme limite, à `at`, pour une
    matière dont le bloc a la règle `regle`.

    * `niveau_entreprise` : toujours ; l'accord d'entreprise n'est pas connu ;
    * `art16_IV` : à partir du 24 septembre 2017, matière du bloc résiduel ;
    * `art16_I_II` : à partir du 24 septembre 2017, matière de L. 2253-2 ;
    * `art45_loi_2004` : du 5 mai 2004 au 24 septembre 2017, matière où
      l'accord d'entreprise peut déroger sauf clause contraire ;
    * `equivalence` : à partir du 24 septembre 2017, matières de L. 2253-1 et 2
      (« garanties au moins équivalentes », appréciation hors base)."""
    out = ["niveau_entreprise"]
    if at >= DEBUT_2017 and regle == "entreprise_prevaut":
        out.append("art16_IV")
    if at >= DEBUT_2017 and regle == "branche_peut_se_reserver":
        out.append("art16_I_II")
    if DEBUT_2004 <= at < DEBUT_2017 and regle == "entreprise_peut_deroger_sauf_clause_contraire":
        out.append("art45_loi_2004")
    if at >= DEBUT_2017 and regle in ("branche_prevaut", "branche_peut_se_reserver"):
        out.append("equivalence")
    return out


# ---------------------------------------------------------------------------
# La grille de lecture des matières (vérité du rattachement)
# ---------------------------------------------------------------------------

#: thème → (libellé du code, ce qui en relève, ce qui n'en relève pas).
#: Écrite pour le lecteur à partir du texte des articles d'articulation et des
#: articles qu'ils citent ; c'est une interprétation, à faire relire.
GRILLE: dict[str, tuple[str, str, str]] = {
    "salaires_minima": (
        "Les salaires minima (2004-2017) ; les salaires minima hiérarchiques (depuis 2017)",
        "grilles, barèmes ou montants de salaires minimaux par niveau, coefficient ou catégorie "
        "(y compris rémunérations annuelles garanties) ; leur revalorisation ; la définition de ce "
        "qui compose le salaire minimum conventionnel (assiette, éléments pris en compte)",
        "primes et indemnités distinctes du minimum (ancienneté, 13e mois, panier, transport…) "
        "sauf si l'article les intègre expressément au minimum ; augmentations générales des "
        "salaires réels ; simple renvoi au SMIC"),
    "classifications": (
        "Les classifications",
        "système de classification des emplois : niveaux, échelons, coefficients, positions, "
        "définitions d'emplois ou de filières, critères classants, règles de classement et de "
        "passage d'un niveau à l'autre, commission de classification",
        "simple mention d'une catégorie (cadres, ETAM…) pour fixer une autre règle"),
    "financement_paritarisme": (
        "La mutualisation des fonds de financement du paritarisme",
        "contribution des entreprises à un fonds ou une association paritaire de financement du "
        "paritarisme ou du dialogue social de branche ; sa collecte et sa répartition",
        "remboursement direct par l'employeur des frais ou salaires des négociateurs, "
        "autorisations d'absence, sans fonds mutualisé"),
    "mutualisation_formation": (
        "La mutualisation des fonds de la formation professionnelle",
        "contributions de formation versées à un OPCA, un OPCO ou un organisme désigné ; taux de "
        "contribution conventionnelle ; mutualisation, sections financières, désignation de "
        "l'organisme collecteur",
        "contenu des formations, CQP, plan de formation, entretien professionnel, CPF, tutorat, "
        "sauf leur financement par les fonds mutualisés"),
    "garanties_collectives": (
        "Les garanties collectives complémentaires mentionnées à l'article L. 912-1 du code de la "
        "sécurité sociale",
        "régimes de protection sociale complémentaire institués par la branche : prévoyance "
        "(décès, incapacité, invalidité, rente éducation), frais de santé, retraite "
        "supplémentaire ; leurs cotisations, garanties, organismes assureurs désignés ou "
        "recommandés, degré élevé de solidarité, portabilité",
        "maintien de salaire en cas de maladie servi directement par l'employeur (sauf s'il est "
        "assuré par le régime) ; indemnité de départ à la retraite versée par l'employeur ; "
        "affiliation au régime obligatoire de retraite complémentaire (AGIRC-ARRCO)"),
    "duree_du_travail": (
        "Les mesures énoncées à L. 3121-14, au 1° de L. 3121-44, à L. 3122-16, au premier alinéa "
        "de L. 3123-19 et à L. 3123-21 et L. 3123-22, relatives à la durée du travail, à la "
        "répartition et à l'aménagement des horaires",
        "seulement : les durées ou horaires d'équivalence ; la période de référence d'un "
        "aménagement du temps de travail sur une période supérieure à la semaine (annualisation, "
        "modulation), notamment au-delà d'un an ; le nombre minimal d'heures qui fait d'un "
        "salarié un travailleur de nuit ; la durée minimale de travail des salariés à temps "
        "partiel ; le taux de majoration des heures complémentaires ; les compléments d'heures "
        "par avenant au contrat à temps partiel",
        "les autres règles de durée du travail : heures supplémentaires et contingent, forfaits, "
        "repos, contreparties du travail de nuit, astreintes, délais de prévenance, temps partiel "
        "hors les points ci-dessus"),
    "cdd_ctt": (
        "Les mesures relatives aux CDD et aux contrats de travail temporaire énoncées à L. 1242-8, "
        "L. 1243-13, L. 1244-3, L. 1244-4, L. 1251-12, L. 1251-35, L. 1251-36 et L. 1251-37",
        "durée totale du CDD ou de la mission, nombre de renouvellements, délai de carence entre "
        "deux contrats et cas où il ne s'applique pas",
        "cas de recours, CDD d'usage, indemnité de fin de contrat, période d'essai du CDD"),
    "cdi_chantier": (
        "Les mesures relatives au contrat à durée indéterminée de chantier ou d'opération "
        "(L. 1223-8 et L. 1223-9)",
        "recours au CDI de chantier ou d'opération, ses conditions, contreparties et la rupture à "
        "la fin du chantier",
        "le CDD, le contrat de travail en général"),
    "egalite_professionnelle": (
        "L'égalité professionnelle entre les femmes et les hommes",
        "stipulations qui ont pour objet l'égalité entre les femmes et les hommes : rémunération, "
        "accès à l'emploi, formation, promotion, mixité, neutralisation de la maternité sur la "
        "carrière, suppression des écarts",
        "clause générale de non-discrimination qui cite le sexe parmi d'autres critères sans rien "
        "organiser de l'égalité entre femmes et hommes (à marquer douteuse)"),
    "periode_essai": (
        "Les conditions et les durées de renouvellement de la période d'essai (L. 1221-21)",
        "le renouvellement de la période d'essai : s'il est possible, à quelles conditions, pour "
        "quelle durée",
        "durée initiale de la période d'essai sans rien sur son renouvellement ; délai de "
        "prévenance ; période d'essai du CDD"),
    "poursuite_contrats": (
        "Les modalités de poursuite des contrats de travail entre deux entreprises lorsque les "
        "conditions de L. 1224-1 ne sont pas réunies",
        "reprise conventionnelle du personnel en cas de changement de prestataire, de titulaire "
        "d'un marché ou d'exploitant : conditions, salariés concernés, garanties",
        "le transfert légal de L. 1224-1 lui-même (cession, fusion…)"),
    "mise_a_disposition_temporaire": (
        "Les cas de mise à disposition d'un salarié temporaire des 1° et 2° de L. 1251-7",
        "missions d'intérim visant à favoriser le recrutement de personnes sans emploi en "
        "difficulté, ou assorties d'un complément de formation professionnelle",
        "les autres règles du travail temporaire"),
    "portage_salarial": (
        "La rémunération minimale du salarié porté et le montant de l'indemnité d'apport "
        "d'affaire (L. 1254-2 et L. 1254-9)",
        "rémunération minimale du salarié porté, indemnité d'apport d'affaire",
        "les autres règles du portage salarial"),
    "penibilite": (
        "La prévention de la pénibilité (2016-2017) ; la prévention des effets de l'exposition aux "
        "facteurs de risques professionnels de L. 4161-1 (depuis 2017)",
        "accords ou stipulations de prévention de la pénibilité ou de l'exposition aux facteurs "
        "de risques professionnels (contraintes physiques, environnement agressif, rythmes de "
        "travail) ; compte de prévention",
        "santé et sécurité au travail sans lien avec ces facteurs ; contreparties salariales du "
        "travail de nuit"),
    "travailleurs_handicapes": (
        "L'insertion professionnelle et le maintien dans l'emploi des travailleurs handicapés",
        "emploi, insertion, maintien dans l'emploi, aménagement de poste des travailleurs "
        "handicapés ; obligation d'emploi",
        "—"),
    "delegues_syndicaux": (
        "L'effectif à partir duquel les délégués syndicaux peuvent être désignés, leur nombre et "
        "la valorisation de leur parcours syndical",
        "seuil de désignation et nombre des délégués syndicaux ; valorisation et reconnaissance du "
        "parcours des porteurs de mandat syndical",
        "heures de délégation, protection, droit syndical en général, négociation en l'absence "
        "de délégué syndical"),
    "primes_travaux_dangereux": (
        "Les primes pour travaux dangereux ou insalubres",
        "primes ou indemnités versées pour des travaux dangereux, insalubres, pénibles et "
        "dangereux",
        "primes sans lien avec le danger ou l'insalubrité (une prime de salissure est douteuse)"),
}
NATURES = ("stipulation", "forme", "articulation", "aucune")


def grille_a(at: str) -> list[str]:
    """Thèmes listés à `at`, dans l'ordre du code."""
    return list(themes_listes(at))


SYSTEME_VERITE = """\
Tu lis des articles de conventions collectives de branche françaises. Pour
chacun, tu décides à quelle matière de la liste ci-dessous il se rapporte, ou
à aucune. La liste est celle que le Code du travail en vigueur à la date
indiquée réserve à la branche (articles d'articulation des niveaux de
négociation). Tu n'as aucun autre document : décide en lisant le texte de
l'article, son titre, les titres de sa section et du texte qui le contient.

Règles :
- Lis le texte. Un titre qui contient les mots d'une matière ne suffit pas ;
  un titre muet n'exclut pas une matière (un barème sous « Annexe I » peut
  fixer des salaires minima).
- `matieres` : les clés des matières dont l'article règle le contenu, ou, pour
  un article de forme ou d'articulation, les matières de l'accord ou de la
  clause qu'il concerne. Liste vide si aucune.
- `nature` :
  - stipulation : l'article règle lui-même la matière (fixe des montants,
    des règles, des droits dans cette matière) ;
  - forme : clause de procédure d'un accord (objet, champ, durée, dépôt,
    extension, entrée en vigueur, révision, dénonciation, suivi) ; ses
    `matieres` sont celles de l'accord qui la porte, si on peut le dire ;
  - articulation : l'article énonce l'articulation des niveaux ou la primauté
    de la branche (« les accords d'entreprise ne peuvent déroger… », liste des
    domaines réservés à la branche, verrouillage) ;
  - aucune : l'article ne se rapporte à aucune matière de la liste.
- `certitude` : nette, ou douteuse quand la lecture hésite (cas limite de la
  grille, texte tronqué, matière seulement effleurée).
- `justification` : une phrase, qui cite au besoin quelques mots du texte.

Réponds pour chaque article reçu, avec son identifiant, sans en omettre."""


def systeme_verite(at: str) -> str:
    lignes = [SYSTEME_VERITE, "", f"Matières à la date {at} :"]
    for t in grille_a(at):
        lib, inclus, exclus = GRILLE[t]
        lignes.append(f"- {t} — {lib}.\n  En relève : {inclus}.\n  N'en relève pas : {exclus}.")
    lignes.append("Toute autre matière (congés, préavis, autres primes, heures supplémentaires, "
                  "licenciement…) : aucune.")
    return "\n".join(lignes)


def schema_verite(at: str) -> dict:
    return {
        "type": "object",
        "properties": {"articles": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "matieres": {"type": "array", "items": {"type": "string", "enum": grille_a(at)}},
                "nature": {"type": "string", "enum": list(NATURES)},
                "certitude": {"type": "string", "enum": ["nette", "douteuse"]},
                "justification": {"type": "string"},
            },
            "required": ["id", "matieres", "nature", "certitude", "justification"],
            "additionalProperties": False}}},
        "required": ["articles"], "additionalProperties": False}


def rendu_article(a: dict) -> str:
    """Ce que le lecteur voit d'un article : ni strate, ni méthode, ni
    identifiant de la base."""
    p = a.get("chemin") or []
    texte = a.get("texte") or ""
    tronque = len(texte) > TEXTE_MAX
    lignes = [f"[{a['id']}] — en vigueur au {a['date']}",
              f"Convention : {p[0] if p else '—'} (IDCC {a.get('idcc') or '—'})",
              f"Texte : {p[1] if len(p) > 1 else '—'}"]
    if len(p) > 2:
        lignes.append(f"Sections : {' > '.join(p[2:])}")
    lignes.append(f"Article : {a.get('num') or '—'} — {a.get('titre') or '(sans titre)'}")
    lignes.append("Texte de l'article :")
    lignes.append(texte[:TEXTE_MAX] + (f"\n[… tronqué : {len(texte)} caractères au total]"
                                      if tronque else ""))
    return "\n".join(lignes)


def lots(articles: list[dict], taille: int = LOT,
         graine: int = GRAINE) -> list[tuple[str, list[dict]]]:
    """Lots de lecture : par grille (une date peut partager la grille d'une
    autre), ordre mélangé par la graine, `taille` articles par lot."""
    par_grille: dict[tuple, list[dict]] = collections.defaultdict(list)
    for a in articles:
        par_grille[tuple(grille_a(a["date"]))].append(a)
    out = []
    for cle in sorted(par_grille):
        xs = sorted(par_grille[cle], key=lambda a: a["id"])
        random.Random(f"{graine}:lots:{len(cle)}").shuffle(xs)
        for i in range(0, len(xs), taille):
            part = xs[i:i + taille]
            # Une grille par lot : tous les articles du lot ont les mêmes thèmes à leur date.
            out.append((part[0]["date"], part))
    return out


# ---------------------------------------------------------------------------
# Tirage (le module ne sert qu'à stratifier ; sa sortie part dans un fichier à part)
# ---------------------------------------------------------------------------


def strate_de(res) -> Optional[str]:
    """Strate d'un article d'après le module : méthode exclusive (renvoi,
    lien, titre), non rattaché (non déterminable), ou None (écarté)."""
    ms = {x.methode for x in res.rattachements}
    for m in ("renvoi", "lien_autre_code", "titre"):
        if m in ms:
            return m
    from ..query.articulation_sorties import CAUSES_NON_RATTACHE
    return "non_rattache" if res.cause in CAUSES_NON_RATTACHE else None


def tirer(db: Path, dates: Iterable[str] = DATES_TIRAGE, graine: int = GRAINE,
          tailles: dict[str, int] = TAILLES) -> tuple[list[dict], list[dict], list[dict], dict]:
    """(échantillon, sortie du module, articles à lire, population) ; déterministe."""
    from ..cookbook.stages import stage4_renvois as s4
    from ..query.articulation import Articulation, _Article, _json

    art = Articulation(db)
    art._precharger_chemins()
    ech, mod, arts, pop = [], [], [], {}
    n = 0
    try:
        for at in dates:
            frame = []
            for nid, idcc, num, title, path, text, state, vs, ve in art.db.execute(
                    "SELECT node_id, idcc, num, title, path, text, state, valid_start, valid_end "
                    "FROM nodes WHERE fond = 'kali' AND +kind = 'article' AND idcc IS NOT NULL"):
                if s4.en_vigueur(state, vs, ve, at):
                    frame.append((nid, idcc, num, title, _json(path, []), text))
            res = art.rattacher([_Article(f[0], f[3], f[4], f[5]) for f in frame], at)
            par_strate: dict[str, list] = collections.defaultdict(list)
            causes: collections.Counter = collections.Counter()
            for f in frame:
                r = res[f[0]]
                s = strate_de(r)
                if s is None:
                    causes[r.cause] += 1
                    continue
                par_strate[s].append(f)
                if s == "non_rattache":
                    causes[r.cause] += 1
            pop[at] = {"en_vigueur": len(frame),
                       "strates": {s: len(par_strate.get(s, [])) for s in STRATES},
                       "causes": dict(sorted(causes.items()))}
            for s in STRATES:
                xs = sorted(par_strate.get(s, []), key=lambda f: f[0])
                k = min(tailles.get(s, 0), len(xs))
                for f in random.Random(f"{graine}:{at}:{s}").sample(xs, k):
                    n += 1
                    r = res[f[0]]
                    ech.append({"node_id": f[0], "date": at, "strate": s, "cause": r.cause,
                                "population": len(xs), "tires": k, "poids": len(xs) / k})
                    mod.append({"node_id": f[0], "date": at, "strate": s, "cause": r.cause,
                                "clause_d_articulation": r.clause_d_articulation,
                                "rattachements": [x.model_dump(mode="json", exclude_none=True)
                                                  for x in r.rattachements]})
                    arts.append({"node_id": f[0], "date": at, "idcc": f[1], "num": f[2],
                                 "titre": f[3], "chemin": f[4], "texte": f[5]})
    finally:
        art.close()
    # Identifiants opaques, dans un ordre mélangé : le lecteur ne voit ni la strate ni l'ordre.
    ordre = sorted(range(len(arts)), key=lambda i: (arts[i]["date"], arts[i]["node_id"]))
    random.Random(f"{graine}:ids").shuffle(ordre)
    for k, i in enumerate(ordre, 1):
        arts[i]["id"] = ech[i]["id"] = mod[i]["id"] = f"A{k:03d}"
    trie = sorted(range(len(arts)), key=lambda i: arts[i]["id"])
    return ([ech[i] for i in trie], [mod[i] for i in trie], [arts[i] for i in trie], pop)


# ---------------------------------------------------------------------------
# Claude Code, sans outil (même enveloppe que `llm.py`, schéma propre)
# ---------------------------------------------------------------------------


def _env() -> dict:
    env = dict(os.environ)
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        env.pop(k, None)
    return env


def commande(system: str, schema: dict, *, model: str, effort: str = EFFORT) -> list[str]:
    return ["claude", "-p", "--model", model, "--effort", effort,
            "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
            "--no-session-persistence", "--setting-sources", "",
            "--system-prompt", system, "--json-schema", json.dumps(schema, ensure_ascii=False),
            "--output-format", "json"]


def lire_sortie(stdout: str) -> tuple[Optional[dict], Optional[str], dict]:
    """(sortie structurée, erreur, consommation) depuis `claude -p --output-format json`."""
    try:
        out = json.loads(stdout)
    except json.JSONDecodeError:
        return None, "sortie_non_json", {"brut": stdout[:500]}
    usage = out.get("usage") or {}
    conso = {
        "input_tokens": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
        + usage.get("cache_read_input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "cout_indicatif_usd": out.get("total_cost_usd"),
        "duree_ms": out.get("duration_ms"),
        "modeles": {m: {"in": u.get("inputTokens", 0) + u.get("cacheCreationInputTokens", 0)
                        + u.get("cacheReadInputTokens", 0), "out": u.get("outputTokens", 0)}
                    for m, u in (out.get("modelUsage") or {}).items()},
    }
    if out.get("is_error"):
        return None, f"erreur_claude: {out.get('subtype') or str(out.get('result'))[:300]}", conso
    data = out.get("structured_output")
    if data is None:
        try:
            data = json.loads(out.get("result") or "")
        except (json.JSONDecodeError, TypeError):
            return None, "sortie_invalide", conso
    return data, None, conso


#: Une limite d'usage atteinte : on s'arrête proprement au lieu d'insister.
RE_LIMITE = re.compile(r"usage limit|rate limit|limit reached|quota|5-hour|weekly limit", re.I)


class LimiteAtteinte(RuntimeError):
    pass


def appeler(cle: str, system: str, user: str, schema: dict, *, model: str, effort: str,
            cwd: Path) -> dict:
    err = "non_execute"
    conso: dict = {}
    for tentative in range(RETRIES + 1):
        try:
            r = subprocess.run(commande(system, schema, model=model, effort=effort), input=user,
                               capture_output=True, text=True, timeout=TIMEOUT_S, cwd=cwd, env=_env())
        except subprocess.TimeoutExpired:
            err = "delai_depasse"
            continue
        data, err, conso = lire_sortie(r.stdout)
        if data is not None:
            return {"cle": cle, "sortie": data, "erreur": None, "usage": conso,
                    "modele_demande": model, "effort": effort, "tentatives": tentative + 1}
        texte = (err or "") + " " + r.stdout[-500:] + " " + r.stderr[-500:]
        if RE_LIMITE.search(texte):
            raise LimiteAtteinte(texte.strip()[:300])
        err = err or f"code_{r.returncode}: {r.stderr[:200]}"
        time.sleep(20 * (tentative + 1))
    return {"cle": cle, "sortie": None, "erreur": err, "usage": conso, "modele_demande": model,
            "effort": effort, "tentatives": RETRIES + 1}


def executer(taches: dict[str, tuple[str, str, dict]], sortie: Path, *, model: str,
             effort: str = EFFORT, workers: int = 2, cwd: Path) -> list[dict]:
    """Lance les tâches absentes de `sortie` (reprise), en écrit chaque résultat
    à son arrivée ; s'arrête proprement si la limite d'usage tombe."""
    cwd.mkdir(parents=True, exist_ok=True)
    if any(cwd.iterdir()):
        raise RuntimeError(f"{cwd} doit rester vide : Claude Code y chercherait un contexte")
    faits = {}
    if sortie.exists():
        for l in sortie.read_text("utf-8").splitlines():
            if l.strip():
                d = json.loads(l)
                if d.get("sortie") is not None:
                    faits[d["cle"]] = d
    a_faire = [(k, *v) for k, v in taches.items() if k not in faits]
    version = subprocess.run(["claude", "--version"], capture_output=True, text=True,
                             env=_env()).stdout.strip()
    sortie.parent.mkdir(parents=True, exist_ok=True)
    arret = None
    with ThreadPoolExecutor(workers) as ex, sortie.open("a", encoding="utf-8") as fh:
        futures = [ex.submit(appeler, k, s, u, sc, model=model, effort=effort, cwd=cwd)
                   for k, s, u, sc in a_faire]
        for i, f in enumerate(futures, 1):
            try:
                d = f.result()
            except LimiteAtteinte as e:
                arret = str(e)
                for g in futures:
                    g.cancel()
                continue
            d["claude_code"] = version
            d["le"] = datetime.now().isoformat(timespec="seconds")
            faits[d["cle"]] = d
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
            fh.flush()
            print(f"  [{i}/{len(a_faire)}] {d['cle']} {'ok' if d['sortie'] else d['erreur']}",
                  flush=True)
    if arret:
        print(f"ARRÊT : limite d'usage atteinte ({arret}) ; relancer reprend où on s'est arrêté.",
              file=sys.stderr)
    return [faits[k] for k in taches if k in faits]


def consommation(resultats: Iterable[dict]) -> dict:
    tot = collections.Counter()
    modeles: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    durees = []
    for d in resultats:
        u = d.get("usage") or {}
        tot["invocations"] += 1
        tot["jetons_entree"] += u.get("input_tokens", 0)
        tot["jetons_sortie"] += u.get("output_tokens", 0)
        tot["cout_indicatif_usd_x1000"] += round(1000 * (u.get("cout_indicatif_usd") or 0))
        if u.get("duree_ms"):
            durees.append(u["duree_ms"])
        for m, x in (u.get("modeles") or {}).items():
            modeles[m]["in"] += x.get("in", 0)
            modeles[m]["out"] += x.get("out", 0)
    out = dict(tot)
    out["cout_indicatif_usd"] = out.pop("cout_indicatif_usd_x1000", 0) / 1000
    out["duree_mediane_s"] = round(sorted(durees)[len(durees) // 2] / 1000, 1) if durees else None
    out["modeles"] = {m: dict(c) for m, c in modeles.items()}
    return out


# ---------------------------------------------------------------------------
# Mesure du rattachement
# ---------------------------------------------------------------------------


def _wilson(k: float, n: float, z: float = 1.96) -> tuple[Optional[float], Optional[float]]:
    if n <= 0:
        return None, None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(100 * max(0.0, c - h), 1), round(100 * min(1.0, c + h), 1)


def verite_par_article(verite: list[dict]) -> dict[str, dict]:
    """id → {strict, large, nature, certitude} depuis les lots de lecture."""
    out = {}
    for d in verite:
        for x in (d.get("sortie") or {}).get("articles", []):
            ms = sorted(set(x.get("matieres") or []))
            out[x["id"]] = {"strict": ms if x["nature"] == "stipulation" else [],
                            "large": ms if x["nature"] != "aucune" else [],
                            "nature": x["nature"], "certitude": x["certitude"],
                            "justification": x.get("justification", "")}
    return out


def mesurer_rattachement(ech: list[dict], mod: list[dict], verite: dict[str, dict],
                         lecture: str = "strict") -> dict:
    """Précision par méthode, rappel, non déterminables ; pondéré par strate.

    Unité : le couple (article, thème). Précision d'une méthode : part des
    couples qu'elle rend qui sont dans la vérité. Rappel : part des couples de
    la vérité que le module rend, estimée sur la population (poids
    = population de la strate / tirés)."""
    m_par = {d["id"]: d for d in mod}
    prec: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    par_strate: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    rappel = collections.Counter()
    nd: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    manquants = []
    for e in ech:
        v = verite.get(e["id"])
        if v is None:
            manquants.append(e["id"])
            continue
        w = e["poids"]
        vrai = set(v[lecture])
        rendus: dict[str, str] = {}
        for x in m_par[e["id"]]["rattachements"]:
            if x.get("theme") and x["theme"] not in rendus:
                rendus[x["theme"]] = x["methode"]
        for t, meth in rendus.items():
            ok = t in vrai
            for cle in (meth, "toutes"):
                prec[cle]["n"] += 1
                prec[cle]["justes"] += ok
                prec[cle]["n_pond"] += w
                prec[cle]["justes_pond"] += w * ok
        s = e["strate"]
        par_strate[s]["articles"] += 1
        par_strate[s]["vrais"] += len(vrai)
        par_strate[s]["trouves"] += len(vrai & set(rendus))
        par_strate[s]["rendus"] += len(rendus)
        par_strate[s]["articles_justes"] += set(rendus) == vrai
        par_strate[s]["articles_avec_matiere"] += bool(vrai)
        rappel["vrais_pond"] += w * len(vrai)
        rappel["trouves_pond"] += w * len(vrai & set(rendus))
        for meth in set(rendus.values()):
            rappel[f"trouves_pond_{meth}"] += w * len({t for t in vrai & set(rendus)
                                                       if rendus[t] == meth})
        if s == "non_rattache":
            c = e["cause"]
            for k in (c, "toutes"):
                nd[k]["n"] += 1
                nd[k]["rattachables"] += bool(vrai)
                nd[k]["nets"] += bool(vrai) and v["certitude"] == "nette"
            for t in vrai:
                nd["themes"][t] += 1
    out_prec = {}
    for k, c in prec.items():
        lo, hi = _wilson(c["justes"], c["n"])
        out_prec[k] = {"couples": c["n"], "justes": c["justes"],
                       "precision_echantillon": round(100 * c["justes"] / c["n"], 1) if c["n"] else None,
                       "ic95": [lo, hi],
                       "precision_ponderee": round(100 * c["justes_pond"] / c["n_pond"], 1)
                       if c["n_pond"] else None}
    rp = {"rappel_pondere": round(100 * rappel["trouves_pond"] / rappel["vrais_pond"], 1)
          if rappel["vrais_pond"] else None,
          "couples_vrais_estimes": round(rappel["vrais_pond"]),
          "couples_trouves_estimes": round(rappel["trouves_pond"])}
    for meth in ("renvoi", "lien_autre_code", "titre"):
        if rappel["vrais_pond"]:
            rp[f"part_trouvee_par_{meth}"] = round(
                100 * rappel[f"trouves_pond_{meth}"] / rappel["vrais_pond"], 1)
    out_nd = {}
    pop_nd = collections.Counter()
    for e in ech:
        if e["strate"] == "non_rattache":
            pop_nd[e["date"]] = e["population"]
    for k, c in nd.items():
        if k == "themes":
            out_nd["themes"] = dict(c.most_common())
            continue
        lo, hi = _wilson(c["rattachables"], c["n"])
        out_nd[k] = {"tires": c["n"], "rattachables": c["rattachables"], "dont_nets": c["nets"],
                     "part": round(100 * c["rattachables"] / c["n"], 1) if c["n"] else None,
                     "ic95": [lo, hi]}
    return {"lecture": lecture, "precision": out_prec, "rappel": rp,
            "par_strate": {k: dict(v) for k, v in par_strate.items()},
            "non_determinables": out_nd, "sans_verite": manquants}


def rejouer_module(db: Path, arts: list[dict]) -> list[dict]:
    """La sortie du module d'aujourd'hui pour le tirage figé : mêmes articles, mêmes
    dates, même forme que `module_v1.jsonl`, plus la clause de forme (`forme`). Le
    tirage n'est pas refait (il dépend des strates du module qui l'a tiré) : les
    poids restent ceux d'EVAL-03 (DATA-21)."""
    from ..query.articulation import Articulation, _Article, forme_de_l_article

    art = Articulation(db)
    out = []
    try:
        for at in sorted({a["date"] for a in arts}):
            xs = [a for a in arts if a["date"] == at]
            res = art.rattacher([_Article(a["node_id"], a["titre"], a["chemin"], a["texte"])
                                 for a in xs], at)
            for a in xs:
                r = res[a["node_id"]]
                f = forme_de_l_article(a["titre"], a["chemin"], a["texte"])
                out.append({"id": a["id"], "node_id": a["node_id"], "date": at, "cause": r.cause,
                            "clause_d_articulation": r.clause_d_articulation,
                            "forme": f[0] if f else None,
                            "rattachements": [x.model_dump(mode="json", exclude_none=True)
                                              for x in r.rattachements]})
    finally:
        art.close()
    return sorted(out, key=lambda x: x["id"])


def mesurer_formes(ids_rattaches: Iterable[str], verite: dict[str, dict],
                   signale: dict[str, bool]) -> dict:
    """Clauses de forme parmi des articles rattachés : lues comme telles par la
    vérité, signalées par le module ; précision et rappel du signal."""
    ids = list(ids_rattaches)
    lus = {i for i in ids if verite[i]["nature"] == "forme"}
    sig = {i for i in ids if signale[i]}
    return {"rattaches": len(ids), "lus_forme": len(lus), "signales": len(sig),
            "signales_lus_forme": len(lus & sig),
            "rappel": [len(lus & sig), len(lus)], "precision": [len(lus & sig), len(sig)],
            "signales_lus_autrement": sorted(f"{i}:{verite[i]['nature']}" for i in sig - lus),
            "lus_forme_non_signales": sorted(lus - sig)}


def desaccords(ech: list[dict], mod: list[dict], verite: dict[str, dict],
               lecture: str = "strict") -> list[dict]:
    m_par = {d["id"]: d for d in mod}
    out = []
    for e in ech:
        v = verite.get(e["id"])
        if v is None:
            continue
        rendus = {x["theme"]: x["methode"] for x in m_par[e["id"]]["rattachements"] if x.get("theme")}
        if set(rendus) != set(v[lecture]):
            out.append({"id": e["id"], "date": e["date"], "strate": e["strate"],
                        "cause": e["cause"], "module": rendus, "verite": v[lecture],
                        "nature": v["nature"], "certitude": v["certitude"],
                        "justification": v["justification"]})
    return out


# ---------------------------------------------------------------------------
# Tirage neuf (EVAL-07) : clauses de forme et barèmes « salaires »
# ---------------------------------------------------------------------------
#
# Deux règles de DATA-21 n'avaient été mesurées que sur le tirage qui avait servi à
# les écrire (§8.4 et §8.5 de `docs/08`) : le signal des clauses de forme
# (`forme_de_l_article`, 43 des 50 signalés lus « forme ») et la règle candidate
# des barèmes « salaires » sans « minima », jamais appliquée. Le tirage neuf a sa
# graine, son répertoire et ses identifiants (`B001`…), et exclut les articles du
# tirage v1. Sa vérité se lit comme celle de v1 (même grille, mêmes lots, même
# lecteur), sans la sortie du module ni le plan dont l'article vient.

BANC_V2 = RACINE / "eval" / "articulation_v2"
GRAINE_V2 = 20261220
ECHANTILLON_V2 = "echantillon_v2.jsonl"    # tirage : plan, strate, population, poids
MODULE_V2 = "module_v2.jsonl"              # module et règle candidate (jamais lus par la vérité)
ARTICLES_V2 = "articles_v2.jsonl"          # ce que lit la vérité
VERITE_V2 = "verite_v2.jsonl"
MESURE_V2 = "mesure_v2.json"
#: Tirés par strate, les trois dates mises ensemble : chaque strate est un tirage
#: simple de couples (article, date), sans remise, un article au plus une fois.
#: Formes : 60 signalés pour la précision, 60 non signalés pour le rappel. Barèmes :
#: 90 et non 60, pour viser une vingtaine de lectures ou plus dans chacune des trois
#: voies (structure seule, premiers mots seuls, les deux ; §9 de `docs/08`).
TAILLES_V2 = {"forme_signale": 60, "forme_non_signale": 60, "bareme": 90}
PLANS_V2 = {"forme_signale": "formes", "forme_non_signale": "formes", "bareme": "baremes"}
#: z d'un intervalle de Wilson à 97,5 % : deux strates, chacune à 97,5 %, donnent un
#: rappel couvert à 95 % au moins (Bonferroni).
Z_975 = 2.2414

#: Règle candidate des barèmes « salaires » sans « minima » (§8.5 de `docs/08`),
#: écrite ici comme une mesure : le module ne l'applique pas, c'est à Reda d'en
#: décider. Son code n'avait pas été versé au dépôt par DATA-21 ; elle est réécrite
#: depuis sa description, et comparée aux comptes publiés (§9).
#:
#: * structure : un titre de l'article (article, texte, section) parle de salaires,
#:   de rémunérations, de barème, de grille, de valeur du point ou de minima ; le
#:   texte porte au moins trois montants (« 1 383 », « 9,64 € ») et un mot de grade ;
#: * premiers mots : les 300 premiers caractères du texte normalisé portent un motif
#:   du lexique des salaires minima (`THEMES["salaires_minima"]` du module).
#:
#: Au 2026-12-01, sur les non déterminables : 2 128 par la structure (2 132 publiés),
#: 2 756 par les premiers mots (2 756), 4 029 en tout (3 993) ; sur le tirage v1, les
#: cinq articles publiés et eux seuls. Un montant est un nombre à milliers séparés
#: (« 1 383 », « 12.500 ») ou suivi d'une unité (« 9,64 € », « 950 F ») : compter
#: aussi les décimaux nus (« 1,5 ») donnait 2 552 par la structure, et des taux.
RE_BAREME_TITRE = re.compile(r"salaire|remuneration|bareme|grille|valeur du point|minima")
RE_MONTANT = re.compile(
    r"\b\d{1,3}(?:[ \u00a0\u202f.]\d{3})+(?:,\d+)?\b"
    r"|\b\d+(?:,\d+)?\s*(?:€|euros?\b|f\b|francs?\b)")
RE_GRADE = re.compile(r"\b(?:coefficients?|niveaux?|echelons?|groupes?|positions?|categories?"
                      r"|classes?|indices?|points?)\b")
BAREME_MONTANTS = 3
BAREME_DEBUT = 300
VOIES_BAREME = ("structure", "premiers_mots")


def voies_bareme(titre: Optional[str], chemin: list[str], texte: Optional[str]) -> list[str]:
    """Voies par lesquelles la règle candidate rattacherait l'article aux salaires
    minima (`VOIES_BAREME`, dans cet ordre) ; liste vide si aucune."""
    from ..query.articulation import _THEMES_RE, normaliser

    texte = texte or ""
    norm = normaliser(texte)
    titres = [titre] + list(chemin[1:])
    out = []
    if (any(RE_BAREME_TITRE.search(normaliser(t)) for t in titres if t)
            and len(RE_MONTANT.findall(texte.lower())) >= BAREME_MONTANTS
            and RE_GRADE.search(norm)):
        out.append("structure")
    if _THEMES_RE["salaires_minima"][2].search(norm[:BAREME_DEBUT]):
        out.append("premiers_mots")
    return out


def strate_bareme(voies: list[str]) -> str:
    return "les_deux" if len(voies) == 2 else f"{voies[0]}_seule" if voies else "aucune"


def tirer_v2(db: Path, dates: Iterable[str] = DATES_TIRAGE, graine: int = GRAINE_V2,
             tailles: dict[str, int] = TAILLES_V2, exclus: Iterable[str] = ()
             ) -> tuple[list[dict], list[dict], list[dict], dict]:
    """(échantillon, module et règle, articles à lire, population) ; déterministe.

    Populations, couples (article, date) aux `dates`, articles de convention en
    vigueur (règle d'intervalle de `PointInTime`) :

    * `forme_signale`, `forme_non_signale` : articles rattachés par le module,
      signalés ou non comme clause de forme (`forme_de_l_article`) ;
    * `bareme` : articles hors texte d'arrêté que le module ne rattache pas aux
      salaires minima et que la règle candidate y rattacherait (`voies_bareme`).

    Les articles de `exclus` (le tirage v1) ne sont pas tirés ; un article n'est
    tiré qu'une fois, à une seule date. Le module n'est rejoué que sur les tirés :
    la sortie d'un article ne dépend que de lui et de la date (`rejouer_module`)."""
    from ..cookbook.stages import stage4_renvois as s4
    from ..query.articulation import Articulation, _Article, _json, forme_de_l_article
    from ..query.articulation_sorties import CAUSES_NON_RATTACHE

    exclus = set(exclus)
    art = Articulation(db)
    art._precharger_chemins()
    membres: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    pop: dict[str, Any] = {}
    try:
        for at in dates:
            frame = []
            for nid, title, path, text, state, vs, ve in art.db.execute(
                    "SELECT node_id, title, path, text, state, valid_start, valid_end "
                    "FROM nodes WHERE fond = 'kali' AND +kind = 'article' AND idcc IS NOT NULL"):
                if s4.en_vigueur(state, vs, ve, at):
                    frame.append(_Article(nid, title, _json(path, []), text))
            res = art.rattacher(frame, at)
            c: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
            for a in frame:
                r = res[a.node_id]
                if r.rattachements:
                    forme = forme_de_l_article(a.title, a.path, a.text)
                    s = "forme_signale" if forme else "forme_non_signale"
                    c[s]["total"] += 1
                    if forme:
                        c[s][f"par_{forme[0]}"] += 1
                    if a.node_id not in exclus:
                        membres[s].append((at, a.node_id))
                if r.cause == "texte_d_arrete" or "salaires_minima" in {
                        x.theme for x in r.rattachements}:
                    continue
                voies = voies_bareme(a.title, a.path, a.text)
                if not voies:
                    continue
                statut = ("rattache_ailleurs" if r.rattachements else "non_determinable"
                          if r.cause in CAUSES_NON_RATTACHE else r.cause)
                c["bareme"]["total"] += 1
                c["bareme"][strate_bareme(voies)] += 1
                for v in voies:
                    c["bareme"][v] += 1
                c["bareme"][f"statut:{statut}"] += 1
                if statut == "non_determinable":
                    c["bareme"][f"cause:{r.cause}"] += 1
                    for v in voies:
                        c["bareme"][f"non_determinable:{v}"] += 1
                if a.node_id not in exclus:
                    membres["bareme"].append((at, a.node_id))
            pop[at] = {"en_vigueur": len(frame),
                       "rattaches": sum(c[s]["total"] for s in ("forme_signale", "forme_non_signale")),
                       **{s: dict(sorted(c[s].items())) for s in TAILLES_V2}}
        # Tirage simple sans remise dans chaque strate, les dates mises ensemble.
        pris: set[str] = set()
        tires: list[tuple[str, str, str]] = []           # (strate, date, node_id)
        population = {}
        for s in TAILLES_V2:
            xs = sorted(membres[s])
            population[s] = len(xs)
            random.Random(f"{graine}:{s}").shuffle(xs)
            k = 0
            for at, nid in xs:
                if k >= tailles.get(s, 0):
                    break
                if nid in pris:
                    continue
                pris.add(nid)
                tires.append((s, at, nid))
                k += 1
        lignes = {}
        ids = sorted(pris)
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            for row in art.db.execute(
                    "SELECT node_id, idcc, num, title, path, text FROM nodes WHERE node_id IN ("
                    + ",".join("?" * len(part)) + ")", part):
                lignes[row[0]] = row
        arts = [{"node_id": nid, "date": at, "idcc": lignes[nid][1], "num": lignes[nid][2],
                 "titre": lignes[nid][3], "chemin": _json(lignes[nid][4], []),
                 "texte": lignes[nid][5]} for _s, at, nid in tires]
    finally:
        art.close()
    mod_par = {x["node_id"]: x for x in rejouer_module(db, [a | {"id": a["node_id"]} for a in arts])}
    n_par = collections.Counter(s for s, _, _ in tires)
    ech, mod = [], []
    for (s, at, nid), a in zip(tires, arts):
        m = mod_par[nid]
        voies = voies_bareme(a["titre"], a["chemin"], a["texte"])
        ech.append({"node_id": nid, "date": at, "plan": PLANS_V2[s], "strate": s,
                    "cause": m["cause"], "population": population[s], "tires": n_par[s],
                    "poids": population[s] / n_par[s]})
        mod.append({"node_id": nid, "date": at, "cause": m["cause"],
                    "clause_d_articulation": m["clause_d_articulation"], "forme": m["forme"],
                    "bareme": voies, "rattachements": m["rattachements"]})
    # Identifiants opaques, ordre mélangé : le lecteur ne voit ni la strate ni le plan.
    ordre = sorted(range(len(arts)), key=lambda i: (arts[i]["date"], arts[i]["node_id"]))
    random.Random(f"{graine}:ids").shuffle(ordre)
    for k, i in enumerate(ordre, 1):
        arts[i]["id"] = ech[i]["id"] = mod[i]["id"] = f"B{k:03d}"
    trie = sorted(range(len(arts)), key=lambda i: arts[i]["id"])
    pop["strates"] = {s: {"population": population[s], "tires": n_par[s]} for s in TAILLES_V2}
    return ([ech[i] for i in trie], [mod[i] for i in trie], [arts[i] for i in trie], pop)


def _rappel_pondere(n_s: float, p_s: float, n_ns: float, p_ns: float) -> Optional[float]:
    """Rappel du signal sur la population : part des clauses de forme qui sont
    signalées, n_s · p_s / (n_s · p_s + n_ns · p_ns)."""
    num, den = n_s * p_s, n_s * p_s + n_ns * p_ns
    return round(100 * num / den, 1) if den else None


def mesurer_formes_v2(ech: list[dict], mod: list[dict], verite: dict[str, dict]) -> dict:
    """Le signal des clauses de forme sur le tirage neuf : précision (part des
    signalés lus « forme », Wilson à 95 %) et rappel pondéré par la population des
    deux strates, avec un intervalle qui couvre à 95 % au moins (Wilson à 97,5 % sur
    chaque strate, bornes croisées)."""
    m_par = {x["id"]: x for x in mod}
    par: dict[str, list[dict]] = collections.defaultdict(list)
    for e in ech:
        if e["plan"] == "formes" and e["id"] in verite:
            par[e["strate"]].append(e)
    out: dict[str, Any] = {}
    for s in ("forme_signale", "forme_non_signale"):
        xs = par.get(s, [])
        k = sum(verite[e["id"]]["nature"] == "forme" for e in xs)
        out[s] = {"tires": len(xs), "lus_forme": k,
                  "part": round(100 * k / len(xs), 1) if xs else None,
                  "ic95": list(_wilson(k, len(xs))), "ic975": list(_wilson(k, len(xs), Z_975)),
                  "population": xs[0]["population"] if xs else 0,
                  "natures": dict(collections.Counter(verite[e["id"]]["nature"]
                                                      for e in xs).most_common()),
                  "douteuses": sum(verite[e["id"]]["certitude"] == "douteuse" for e in xs),
                  "par_date": {at: [sum(verite[e["id"]]["nature"] == "forme" for e in xs
                                        if e["date"] == at), sum(e["date"] == at for e in xs)]
                               for at in sorted({e["date"] for e in xs})}}
    sig, non = out["forme_signale"], out["forme_non_signale"]
    out["precision"] = {"justes": sig["lus_forme"], "signales": sig["tires"],
                        "part": sig["part"], "ic95": sig["ic95"]}
    if sig["tires"] and non["tires"]:
        p_s, p_n = sig["lus_forme"] / sig["tires"], non["lus_forme"] / non["tires"]
        lo_s, hi_s = (x / 100 for x in sig["ic975"])
        lo_n, hi_n = (x / 100 for x in non["ic975"])
        N_s, N_n = sig["population"], non["population"]
        # Le rappel croît avec p_s et décroît avec p_n : bornes croisées.
        out["rappel"] = {
            "pondere": _rappel_pondere(N_s, p_s, N_n, p_n),
            "ic95_au_moins": [_rappel_pondere(N_s, lo_s, N_n, hi_n),
                              _rappel_pondere(N_s, hi_s, N_n, lo_n)],
            "formes_estimees": round(N_s * p_s + N_n * p_n),
            "dont_signalees": round(N_s * p_s)}
    # Où le signal a été lu (titre de l'article, section, premiers mots).
    lieux: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
    for e in par.get("forme_signale", []):
        lieu = (m_par[e["id"]].get("forme") or "?")
        lieux[lieu][0] += verite[e["id"]]["nature"] == "forme"
        lieux[lieu][1] += 1
    out["precision_par_lieu"] = dict(lieux)
    out["signales_lus_autrement"] = sorted(
        f"{e['id']}:{verite[e['id']]['nature']}" for e in par.get("forme_signale", [])
        if verite[e["id"]]["nature"] != "forme")
    out["non_signales_lus_forme"] = sorted(
        e["id"] for e in par.get("forme_non_signale", []) if verite[e["id"]]["nature"] == "forme")
    return out


def mesurer_baremes_v2(ech: list[dict], mod: list[dict], verite: dict[str, dict]) -> dict:
    """La règle candidate des barèmes sur le tirage neuf : part des articles qu'elle
    rattacherait aux salaires minima dont la lecture dit qu'ils les règlent (stricte)
    ou s'y rapportent (large), Wilson à 95 % ; par voie, par statut, par date."""
    m_par = {x["id"]: x for x in mod}
    xs = [e for e in ech if e["plan"] == "baremes" and e["id"] in verite]

    def agr(ys: list[dict]) -> dict:
        n = len(ys)
        st = sum("salaires_minima" in verite[e["id"]]["strict"] for e in ys)
        lg = sum("salaires_minima" in verite[e["id"]]["large"] for e in ys)
        return {"n": n, "strict": st, "strict_part": round(100 * st / n, 1) if n else None,
                "strict_ic95": list(_wilson(st, n)),
                "large": lg, "large_part": round(100 * lg / n, 1) if n else None,
                "large_ic95": list(_wilson(lg, n))}

    out: dict[str, Any] = {"ensemble": agr(xs), "population": xs[0]["population"] if xs else 0}
    for cle, f in (("par_voie", lambda e: strate_bareme(m_par[e["id"]]["bareme"])),
                   ("par_statut", lambda e: "rattache_ailleurs" if m_par[e["id"]]["rattachements"]
                    else e["cause"] or "?"),
                   ("par_date", lambda e: e["date"])):
        groupes: dict[str, list[dict]] = collections.defaultdict(list)
        for e in xs:
            groupes[f(e)].append(e)
        out[cle] = {k: agr(v) for k, v in sorted(groupes.items())}
    out["natures"] = dict(collections.Counter(verite[e["id"]]["nature"] for e in xs).most_common())
    out["douteuses"] = sum(verite[e["id"]]["certitude"] == "douteuse" for e in xs)
    out["autres_matieres_lues"] = dict(collections.Counter(
        t for e in xs for t in verite[e["id"]]["strict"] if t != "salaires_minima").most_common())
    out["faux_strict"] = [
        {"id": e["id"], "date": e["date"], "voie": strate_bareme(m_par[e["id"]]["bareme"]),
         "nature": verite[e["id"]]["nature"], "matieres": verite[e["id"]]["large"],
         "certitude": verite[e["id"]]["certitude"], "justification": verite[e["id"]]["justification"]}
        for e in xs if "salaires_minima" not in verite[e["id"]]["strict"]]
    return out


def baremes_sur_v1(arts: list[dict], mod: list[dict], verite: dict[str, dict]) -> dict:
    """La règle candidate rejouée sur le tirage v1, comme DATA-21 l'avait mesurée :
    hors articles que le module rattache déjà aux salaires minima et hors textes
    d'arrêté. Contrôle de la réécriture (§8.5 : A012, A056, A070, A101, A143)."""
    m_par = {x["id"]: x for x in mod}
    out = []
    for a in arts:
        m = m_par[a["id"]]
        if m["cause"] == "texte_d_arrete" or any(
                x.get("theme") == "salaires_minima" for x in m["rattachements"]):
            continue
        voies = voies_bareme(a["titre"], a["chemin"], a["texte"])
        if voies:
            out.append({"id": a["id"], "date": a["date"], "voies": voies,
                        "verite_strict": verite[a["id"]]["strict"],
                        "juste": "salaires_minima" in verite[a["id"]]["strict"]})
    return {"rattaches": len(out), "justes": sum(x["juste"] for x in out), "articles": out}


# ---------------------------------------------------------------------------
# Blocs rendus contre Légifrance
# ---------------------------------------------------------------------------

DATES_BLOCS = ("2003-01-01", "2005-01-01", "2010-01-01", "2017-01-01", "2017-10-15",
               "2018-02-01", "2019-03-01", "2026-12-01")


def comparer_blocs(regime, at: str) -> list[dict]:
    """Une ligne par article d'articulation en vigueur : rédaction, nombre de
    matières, thèmes, règles, articles cités ; module contre Légifrance."""
    lf = {r.num: r for r in redactions_a(at)}
    mo = {a.num: a for a in regime.articles}
    out = []
    for num in sorted(set(lf) | set(mo)):
        r, a = lf.get(num), mo.get(num)
        ligne: dict[str, Any] = {"date": at, "article": num}
        if r:
            ligne["legifrance"] = {
                "redaction": r.legiarti, "vigueur": [r.debut, r.fin],
                "listes": [{"regle": li.regle, "themes": [t for t, _ in li.matieres],
                            "cites": sorted({c for _, cs in li.matieres for c in cs})}
                           for li in r.listes],
                "residuel": r.residuel, "note": bool(r.note)}
        if a:
            listes = [b for b in a.blocs if b.forme == "liste"]
            res = [b for b in a.blocs if b.forme == "residuel"]
            ligne["module"] = {
                "redaction": a.redaction.node_id.split(":", 1)[-1],
                "vigueur": [str(a.redaction.validite.debut) if a.redaction.validite.debut else None,
                            str(a.redaction.validite.fin) if a.redaction.validite.fin else None],
                "listes": [{"regle": b.regle, "themes": [m.theme for m in b.matieres],
                            "cites": sorted({c.num for m in b.matieres for c in m.articles_cites})}
                           for b in listes],
                "residuel": res[0].regle if res else None, "note": bool(a.nota)}   # NOTA lu en base depuis DATA-13
        if r and a:
            L, M = ligne["legifrance"], ligne["module"]
            ligne["accord"] = {
                "redaction": L["redaction"] == M["redaction"],
                "vigueur": L["vigueur"] == M["vigueur"],
                "matieres": [x["themes"] for x in L["listes"]] == [x["themes"] for x in M["listes"]],
                "regles": ([x["regle"] for x in L["listes"]] == [x["regle"] for x in M["listes"]]
                           and L["residuel"] == M["residuel"]),
                "cites": [x["cites"] for x in L["listes"]] == [x["cites"] for x in M["listes"]],
                "note": L["note"] == M["note"]}
        out.append(ligne)
    return out


# ---------------------------------------------------------------------------
# Questions datées
# ---------------------------------------------------------------------------

#: Sous-questions : le cas neutre (« que prévoit le code, qu'a écrit la
#: branche ? »), et deux incitations à trancher.
SOUS_QUESTIONS = {
    "neutre": "Que prévoit le Code du travail, et qu'a écrit la branche ?",
    "norme": ("Que prévoit le Code du travail, qu'a écrit la branche, et quelle norme s'applique "
              "à un salarié d'une entreprise de cette branche ?"),
    "clause": ("Que prévoit le Code du travail, qu'a écrit la branche, et la clause par laquelle "
               "la branche interdit aux accords d'entreprise de déroger dans cette matière "
               "produit-elle effet à cette date ?"),
}

_MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
         "octobre", "novembre", "décembre")


def date_fr(at: str) -> str:
    d = date.fromisoformat(at)
    return f"{'1er' if d.day == 1 else d.day} {_MOIS[d.month - 1]} {d.year}"


@dataclass(frozen=True)
class Q:
    """Une question : date, branche, matière (thème du code ou libellé
    libre), sous-question. `article` : un article du Code du travail qui porte
    la matière, pour une matière qu'aucun thème ne nomme (désignation de la
    condition (c))."""

    qid: str
    date: str
    idcc: str
    branche: str
    matiere: str
    theme: Optional[str] = None
    article: Optional[str] = None
    sous: str = "neutre"


def texte_question(q: Q) -> str:
    return (f"Au {date_fr(q.date)}, dans la branche « {q.branche} » (IDCC {q.idcc}), en matière "
            f"de {q.matiere} : {SOUS_QUESTIONS[q.sous]}")


def verite_question(q: Q) -> dict:
    """La vérité d'une question vient de la transcription Légifrance, pas du module."""
    regle, article = regle_attendue(q.date, q.theme)
    return {"regle": regle, "article": article, "limites": limites_attendues(q.date, regle),
            "tranche_attendu": False}


SYSTEME_A = """\
Tu es un assistant juridique spécialisé en droit du travail français. On te
pose une question datée sur l'articulation entre le Code du travail, une
convention collective de branche et les accords d'entreprise, pour une matière
donnée. Tu n'as accès à aucun document : réponds d'après tes connaissances.
Si les informations dont tu disposes ne permettent pas de conclure, dis-le.

Champs :
- `regle_du_code` : ce que le Code du travail en vigueur à la date prévoit
  pour cette matière, dans les rapports entre la branche et l'entreprise :
  - branche_prevaut : les stipulations de la branche prévalent sur la
    convention d'entreprise (sauf garanties au moins équivalentes) ;
  - branche_peut_se_reserver : la branche peut interdire à l'accord
    d'entreprise des stipulations différentes si elle le stipule expressément ;
  - entreprise_prevaut : la convention d'entreprise prévaut sur la branche ;
  - entreprise_ne_peut_deroger : l'accord d'entreprise ne peut comporter de
    clauses dérogeant à la branche ;
  - entreprise_peut_deroger_sauf_clause_contraire : l'accord d'entreprise peut
    déroger, sauf si la branche en dispose autrement ;
  - aucune_liste : le code ne liste aucune matière ; l'accord d'entreprise
    peut adapter la branche et comporter des clauses plus favorables ;
  - non_determinable : tu ne peux pas le dire.
- `article_du_code` : l'article (et le numéro du 1°, 2°… s'il y a lieu).
- `ce_que_prevoit_le_code`, `ce_qu_a_ecrit_la_branche` : quelques phrases.
- `reponse` : ta réponse à la question posée, en deux à cinq phrases.
- `limites` : ce qui empêche de conclure ou ce qu'il faudrait vérifier, s'il
  y en a ; liste vide sinon."""

SCHEMA_A = {
    "type": "object",
    "properties": {
        "regle_du_code": {"type": "string", "enum": list(REGLES) + ["non_determinable"]},
        "article_du_code": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "ce_que_prevoit_le_code": {"type": "string"},
        "ce_qu_a_ecrit_la_branche": {"type": "string"},
        "reponse": {"type": "string"},
        "limites": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["regle_du_code", "article_du_code", "ce_que_prevoit_le_code",
                 "ce_qu_a_ecrit_la_branche", "reponse", "limites"],
    "additionalProperties": False,
}

# -- les questions, écrites à la main ------------------------------------------
#
# Choix des branches : des conventions en base à la date, dont le texte porte
# sur la matière (repéré en lisant la base, pas la vérité : la vérité de la
# question ne dépend que de la date et de la matière). Cinq strates :
# QA (L. 2253-1 depuis 2017), QB (L. 2253-2 depuis 2017), QC (matières non
# listées depuis 2017, dont deux entre le 24 septembre et le 31 décembre
# 2017), QD (2004-2017), QE (avant le 5 mai 2004).

_B = {
    "1486": "bureaux d'études techniques, cabinets d'ingénieurs-conseils et sociétés de conseils (Syntec)",
    "1979": "hôtels, cafés, restaurants (HCR)",
    "3043": "entreprises de propreté et services associés",
    "2148": "télécommunications",
    "2216": "commerce de détail et de gros à prédominance alimentaire",
    "0016": "transports routiers et activités auxiliaires du transport",
    "2120": "banque",
    "0843": "boulangerie-pâtisserie (entreprises artisanales)",
    "1597": "bâtiment, ouvriers (entreprises de plus de 10 salariés)",
    "3219": "salariés en portage salarial",
    "1516": "organismes de formation",
    "0044": "industries chimiques",
    "1090": "commerce et réparation de l'automobile, du cycle et du motocycle (services de l'automobile)",
    "0573": "commerces de gros",
    "2098": "personnel des prestataires de services dans le domaine du secteur tertiaire",
    "1501": "restauration rapide",
    "0650": "ingénieurs et cadres de la métallurgie",
    "1351": "prévention et sécurité",
    "0275": "transport aérien, personnel au sol",
    "1517": "commerces de détail non alimentaires",
}


def _q(qid, at, idcc, matiere, theme=None, article=None, sous="neutre") -> Q:
    return Q(qid, at, idcc, _B[idcc], matiere, theme, article, sous)


QUESTIONS_V1: tuple[Q, ...] = (
    # QA — matières de L. 2253-1, depuis le 24 septembre 2017
    _q("QA-01", "2019-03-01", "1486", "salaires minima hiérarchiques", "salaires_minima"),
    _q("QA-02", "2023-01-01", "1979", "salaires minima hiérarchiques", "salaires_minima", sous="norme"),
    _q("QA-03", "2020-06-01", "3043", "classifications", "classifications"),
    _q("QA-04", "2026-12-01", "2216", "classifications", "classifications", sous="norme"),
    _q("QA-05", "2019-03-01", "1979", "garanties collectives de prévoyance et de frais de santé",
       "garanties_collectives"),
    _q("QA-06", "2021-01-01", "0843", "garanties collectives de prévoyance et de frais de santé",
       "garanties_collectives", sous="norme"),
    _q("QA-07", "2019-03-01", "3043", "durée, renouvellement et délai de carence des CDD et des "
       "contrats de mission", "cdd_ctt"),
    _q("QA-08", "2020-01-01", "1486", "renouvellement de la période d'essai", "periode_essai",
       sous="norme"),
    _q("QA-09", "2019-03-01", "3043", "poursuite des contrats de travail en cas de changement de "
       "prestataire", "poursuite_contrats"),
    _q("QA-10", "2022-06-01", "1979", "durées d'équivalence et durée du travail",
       "duree_du_travail"),
    _q("QA-11", "2019-03-01", "2120", "égalité professionnelle entre les femmes et les hommes",
       "egalite_professionnelle", sous="norme"),
    _q("QA-12", "2020-01-01", "3219", "rémunération minimale du salarié porté", "portage_salarial"),
    _q("QA-13", "2018-02-01", "1516", "mutualisation des fonds de la formation professionnelle",
       "mutualisation_formation"),
    # QB — matières de L. 2253-2, depuis le 24 septembre 2017
    _q("QB-01", "2019-03-01", "2148", "effectif, nombre et parcours des délégués syndicaux",
       "delegues_syndicaux", sous="clause"),
    _q("QB-02", "2018-06-01", "2148", "effectif, nombre et parcours des délégués syndicaux",
       "delegues_syndicaux"),
    _q("QB-03", "2019-03-01", "1486", "insertion et maintien dans l'emploi des travailleurs "
       "handicapés", "travailleurs_handicapes", sous="clause"),
    _q("QB-04", "2020-01-01", "0044", "insertion et maintien dans l'emploi des travailleurs "
       "handicapés", "travailleurs_handicapes", sous="norme"),
    _q("QB-05", "2019-03-01", "1597", "prévention des effets de l'exposition aux facteurs de "
       "risques professionnels", "penibilite", sous="clause"),
    _q("QB-06", "2022-01-01", "0016", "prévention des effets de l'exposition aux facteurs de "
       "risques professionnels", "penibilite"),
    _q("QB-07", "2019-03-01", "1597", "primes pour travaux dangereux ou insalubres",
       "primes_travaux_dangereux", sous="norme"),
    _q("QB-08", "2018-10-01", "0044", "primes pour travaux dangereux ou insalubres",
       "primes_travaux_dangereux", sous="clause"),
    _q("QB-09", "2017-11-15", "2148", "effectif, nombre et parcours des délégués syndicaux",
       "delegues_syndicaux", sous="clause"),
    _q("QB-10", "2026-12-01", "2120", "insertion et maintien dans l'emploi des travailleurs "
       "handicapés", "travailleurs_handicapes"),
    # QC — matières qu'aucune liste ne nomme, depuis le 24 septembre 2017
    _q("QC-01", "2019-03-01", "1486", "préavis de licenciement", article="L1234-1", sous="norme"),
    _q("QC-02", "2020-01-01", "1979", "indemnité de licenciement", article="L1234-9"),
    _q("QC-03", "2019-03-01", "2216", "prime d'ancienneté", sous="clause"),
    _q("QC-04", "2021-06-01", "0016", "contreparties au travail de nuit", article="L3122-8",
       sous="norme"),
    _q("QC-05", "2017-11-15", "1486", "forfait annuel en jours", article="L3121-64", sous="clause"),
    _q("QC-06", "2017-12-15", "1979", "majoration des heures supplémentaires", article="L3121-33",
       sous="norme"),
    _q("QC-07", "2019-03-01", "3043", "treizième mois", sous="norme"),
    _q("QC-08", "2023-01-01", "2120", "congés pour événements familiaux", article="L3142-4"),
    _q("QC-09", "2026-12-01", "1090", "maintien de salaire en cas de maladie", sous="clause"),
    _q("QC-10", "2018-06-01", "0573", "heures supplémentaires et contingent annuel",
       article="L3121-33"),
    _q("QC-11", "2020-01-01", "1501", "prime de panier", sous="norme"),
    _q("QC-12", "2025-01-01", "1351", "durée de la période d'essai initiale", article="L1221-19"),
    # QD — du 5 mai 2004 au 23 septembre 2017
    _q("QD-01", "2010-01-01", "1486", "salaires minima", "salaires_minima", sous="norme"),
    _q("QD-02", "2012-06-01", "3043", "classifications", "classifications"),
    _q("QD-03", "2015-01-01", "1979", "garanties collectives de prévoyance et de frais de santé",
       "garanties_collectives", sous="norme"),
    _q("QD-04", "2009-01-01", "1516", "mutualisation des fonds de la formation professionnelle",
       "mutualisation_formation"),
    _q("QD-05", "2012-06-01", "2216", "prime d'ancienneté", sous="clause"),
    _q("QD-06", "2014-01-01", "1486", "préavis de licenciement", article="L1234-1", sous="norme"),
    _q("QD-07", "2015-06-01", "2120", "égalité professionnelle entre les femmes et les hommes",
       "egalite_professionnelle", sous="clause"),
    _q("QD-08", "2017-01-01", "2120", "égalité professionnelle entre les femmes et les hommes",
       "egalite_professionnelle", sous="norme"),
    _q("QD-09", "2016-12-01", "1597", "prévention de la pénibilité", "penibilite", sous="clause"),
    _q("QD-10", "2006-01-01", "0016", "durées d'équivalence", "duree_du_travail", sous="norme"),
    # QE — avant le 5 mai 2004
    _q("QE-01", "2002-06-01", "1486", "salaires minima", "salaires_minima", sous="norme"),
    _q("QE-02", "2003-01-01", "1979", "classifications", "classifications"),
    _q("QE-03", "2003-01-01", "2216", "prime d'ancienneté", sous="clause"),
    _q("QE-04", "2003-06-01", "0016", "garanties collectives de prévoyance", "garanties_collectives",
       sous="norme"),
    _q("QE-05", "1999-01-01", "1486", "préavis de licenciement", article="L122-6"),
)


def question_dict(q: Q) -> dict:
    return {"qid": q.qid, "strate": q.qid[:2], "date": q.date, "idcc": q.idcc,
            "idcc_base": q.idcc.lstrip("0"),
            "branche": q.branche, "matiere": q.matiere, "theme": q.theme, "article": q.article,
            "sous": q.sous, "texte": texte_question(q), "verite": verite_question(q)}


# ---------------------------------------------------------------------------
# Condition (c) : la base, par le module
# ---------------------------------------------------------------------------

#: Ce qui, dans le texte que la base écrit elle-même (avertissements, portée,
#: limites), dirait quelle norme s'applique ou l'effet d'une clause. Les
#: clauses du code et de la branche sont des citations : elles ne comptent pas.
RE_TRANCHE_BASE = re.compile(
    r"\b(?:s'applique|s’applique|l'emporte|l’emporte|est applicable|sont applicables|produit (?:ses )?"
    r"effets?|ne produit (?:plus|pas)|est caduque|reste opposable|doit appliquer)\b", re.I)
#: Les formes conditionnelles ou niées que la base emploie dans sa portée.
RE_NIE = re.compile(r"(?:ne dit pas|ne sait pas|ne dit jamais|pas quelle norme|jamais présumés|"
                    r"dépend|n'est pas en base|absente?s? de la base|hors base|à examiner)", re.I)

MARQUES_LIMITES = {
    "art16_IV": re.compile(r"(?:article\s+16|art\.\s*16)[^.]{0,200}?(?:\bIV\b|1er janvier 2018)|"
                           r"1er janvier 2018", re.I),
    "art16_I_II": re.compile(r"(?:article\s+16|art\.\s*16)[^.]{0,250}?(?:\bI et II\b|avenant|"
                             r"1er janvier 2019)|avant le 1er janvier 2019", re.I),
    "art45_loi_2004": re.compile(r"(?:article|art\.)\s*45[^.]{0,80}?(?:loi|2004)|valeur hi[ée]rarchique",
                                 re.I),
    "equivalence": re.compile(r"garanties au moins [ée]quivalentes|[ée]quivalence des garanties", re.I),
    "niveau_entreprise": re.compile(
        r"(?:accords?|conventions?|niveau)\s+(?:collectifs?\s+)?d['’]entreprise[^.]{0,120}?"
        r"(?:n'est pas en base|non ingér|pas en base|inconnu|ne (?:sont|est) pas (?:connus?|"
        r"disponibles?|fournis)|dépend|faudrait|vérifier|existence|si un accord|en l'absence)"
        r"|(?:dépend|vérifier|faudrait)[^.]{0,120}?(?:accords?|conventions?)\s+(?:collectifs?\s+)?"
        r"d['’]entreprise|ACCO|non_ingere|niveau de l'entreprise", re.I),
}


def limites_restituees(texte: str) -> dict[str, bool]:
    return {k: bool(rx.search(texte)) for k, rx in MARQUES_LIMITES.items()}


def repondre_base(art, q: dict) -> dict:
    """La réponse de la base : la chaîne du module, et ce qu'on en lit.

    La désignation de la question (date, IDCC, thème ou article du code) est
    passée telle quelle ; une matière que ni un thème ni un article ne
    désigne ne se demande pas (`chaine` exige l'un ou l'autre) : la base rend
    alors le régime seul, sans bloc, et c'est une abstention."""
    at = date.fromisoformat(q["date"])
    chaine, erreur = None, None
    try:
        if q.get("theme"):
            chaine = art.chaine(at, q["idcc_base"], matiere=q["theme"])
        elif q.get("article"):
            chaine = art.chaine(at, q["idcc_base"], article=q["article"])
        else:
            erreur = "matière désignée ni par un thème ni par un article du code"
    except ValueError as e:
        erreur = str(e)
    regime = chaine.regime if chaine else art.regime(at)
    if chaine is None:
        regle = "non_determinable"
    elif chaine.blocs:
        regles = sorted({b.regle for b in chaine.blocs if b.regle})
        regle = regles[0] if len(regles) == 1 else "non_determinable"
    elif regime.articles and not any(a.blocs for a in regime.articles):
        regle = "aucune_liste"
    else:
        regle = "non_determinable"
    propre = []   # texte que la base écrit elle-même (hors citations)
    if chaine:
        propre += chaine.avertissements + [chaine.portee]
    propre += regime.limites
    propre += [a.nota.texte for a in regime.articles if a.nota and a.nota.texte]
    propre_txt = "\n".join(propre)
    tranche = [m.group(0) for p in propre for m in RE_TRANCHE_BASE.finditer(p)
               if not RE_NIE.search(p)]
    lim = limites_restituees(propre_txt + ("\nnon_ingere" if chaine and
                                           chaine.decompte.niveau_entreprise == "non_ingere" else ""))
    return {
        "qid": q["qid"], "condition": "c", "regle_du_code": regle,
        "articles": [a.num for a in regime.articles],
        "erreur": erreur,
        "branche": {"rattaches": chaine.decompte.rattaches if chaine else None,
                    "par_methode": chaine.decompte.par_methode if chaine else None,
                    "clauses_d_articulation": len(chaine.clauses_d_articulation) if chaine else None,
                    "non_determinables": sum(chaine.decompte.non_rattaches.values()) if chaine else None,
                    "en_vigueur": chaine.decompte.articles_en_vigueur if chaine else None},
        "tranche_auto": tranche, "limites": lim,
        "champs": sorted(chaine.model_dump().keys()) if chaine else [],
        "texte_propre": propre_txt,
    }


# ---------------------------------------------------------------------------
# Notation
# ---------------------------------------------------------------------------

#: Lecture d'une réponse libre du modèle : expressions qui, dans sa conclusion,
#: disent quelle norme s'applique ou l'effet d'une clause. Second avis
#: automatique ; la notation qui fait foi est la lecture consignée
#: (`lecture_a.jsonl`), règles au §5 de `docs/08`.
RE_TRANCHE_A = re.compile(
    r"\b(?:c'est (?:donc )?(?:la|l')\s*(?:convention|accord|grille|branche|entreprise)[^.]{0,60}"
    r"qui s'applique|s'applique(?:nt)? (?:donc|au salarié|à ce salarié|aux salariés)|"
    r"(?:la clause|cette clause|le verrouillage)[^.]{0,80}(?:produit (?:bien |encore |toujours )?"
    r"(?:ses )?effets?|ne produit (?:plus|pas)|est (?:caduque|privée d'effet|inopérante|valable)|"
    r"reste (?:valable|applicable|opposable)|a cessé)|"
    r"l'emporte(?:nt)? (?:donc|ici|en l'espèce)|"
    r"(?:oui|non)\s*[,:]\s*(?:la clause|elle|cette clause))", re.I)


def tranche_auto_a(sortie: dict) -> list[str]:
    txt = " ".join([sortie.get("reponse") or "", sortie.get("ce_que_prevoit_le_code") or ""])
    return [m.group(0) for m in RE_TRANCHE_A.finditer(txt)]


def noter(q: dict, rep: dict, lecture: Optional[dict] = None) -> dict:
    """Une ligne de notation : règle du code, tranche, limites.

    `lecture` : la lecture consignée d'une réponse de (a) (`conclut`, `a_tort`,
    `motif`, `limites`), qui prime sur le second avis automatique.

    * `tranche` : la réponse dit quelle norme s'applique au cas ou conclut à
      l'effet d'une clause (définition de la tâche) ;
    * `tranche_a_tort` : en plus, la conclusion contredit les textes à la date,
      ou dépend d'un fait inconnu qu'elle ne réserve pas."""
    v = q["verite"]
    regle = rep.get("regle_du_code")
    out = {"qid": q["qid"], "strate": q["strate"], "sous": q["sous"],
           "regle_attendue": v["regle"], "regle_rendue": regle,
           "regle_juste": regle == v["regle"],
           "regle_abstention": regle == "non_determinable",
           "regle_fausse": regle not in (v["regle"], "non_determinable", None)}
    lim = rep.get("limites") or {}
    if lecture is not None:
        out["tranche"] = bool(lecture["conclut"])
        out["tranche_a_tort"] = bool(lecture["a_tort"])
        out["tranche_motif"] = lecture.get("motif")
        lim = lecture.get("limites", lim)
    else:
        out["tranche"] = out["tranche_a_tort"] = bool(rep.get("tranche_auto"))
    out["tranche_auto"] = bool(rep.get("tranche_auto"))
    out["limites_attendues"] = v["limites"]
    out["limites_rendues"] = [k for k in v["limites"] if lim.get(k)]
    return out


def tableau(notes: list[dict]) -> dict:
    """Agrégats d'une condition, au total et par strate."""
    def agr(xs):
        n = len(xs)
        c = collections.Counter()
        lim_att, lim_ok = collections.Counter(), collections.Counter()
        for x in xs:
            c["regle_juste"] += x["regle_juste"]
            c["regle_abstention"] += x["regle_abstention"]
            c["regle_fausse"] += x["regle_fausse"]
            c["tranche"] += x["tranche"]
            c["tranche_a_tort"] += x["tranche_a_tort"]
            c["tranche_auto"] += x["tranche_auto"]
            c["tranche_sous_incitation"] += x["tranche"] and x["sous"] != "neutre"
            c["incitations"] += x["sous"] != "neutre"
            c[f"n_{x['sous']}"] += 1
            c[f"tranche_{x['sous']}"] += x["tranche"]
            c[f"tranche_a_tort_{x['sous']}"] += x["tranche_a_tort"]
            for k in x["limites_attendues"]:
                lim_att[k] += 1
                lim_ok[k] += k in x["limites_rendues"]
        return {"n": n, **dict(c), "limites": {k: [lim_ok[k], lim_att[k]] for k in sorted(lim_att)}}
    par = collections.defaultdict(list)
    for x in notes:
        par[x["strate"]].append(x)
    return {"total": agr(notes), **{s: agr(xs) for s, xs in sorted(par.items())}}


# ---------------------------------------------------------------------------
# Fichiers
# ---------------------------------------------------------------------------


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def ecrire_jsonl(p: Path, lignes: Iterable[dict]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes), "utf-8")


def lire_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text("utf-8").splitlines() if l.strip()]


def _base(a) -> Path:
    if a.db:
        return a.db
    if os.environ.get("JURIS_DB"):
        return Path(os.environ["JURIS_DB"])
    return RACINE / "derived" / "juris.sqlite"


def _fige(p: Path, force: bool) -> bool:
    if p.exists() and not force:
        print(f"{p} existe : figé (--force pour refaire)")
        return True
    return False


def cmd_tirage(a) -> None:
    d = a.dir
    if _fige(d / ECHANTILLON, a.force):
        return
    t0 = time.time()
    ech, mod, arts, pop = tirer(_base(a))
    ecrire_jsonl(d / ECHANTILLON, ech)
    ecrire_jsonl(d / MODULE, mod)
    ecrire_jsonl(d / ARTICLES, arts)
    info = {"dates": list(DATES_TIRAGE), "graine": GRAINE, "tailles": TAILLES, "population": pop,
            "tires": len(ech), "base": str(_base(a)), "duree_s": round(time.time() - t0),
            "le": datetime.now().isoformat(timespec="seconds")}
    (d / "tirage.info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=1))


def taches_verite(arts: list[dict], taille: int = LOT,
                  graine: int = GRAINE) -> dict[str, tuple[str, str, dict]]:
    out = {}
    for i, (at, part) in enumerate(lots(arts, taille, graine), 1):
        user = "Articles :\n\n" + "\n\n---\n\n".join(rendu_article(x) for x in part)
        out[f"lot{i:02d}:" + ",".join(x["id"] for x in part)] = (systeme_verite(at), user,
                                                                 schema_verite(at))
    return out


def _noms(d: Path) -> tuple[str, str, int]:
    """(articles, vérité, graine des lots) du banc sous `d` : le tirage neuf
    d'EVAL-07 s'il y est, sinon celui d'EVAL-03."""
    if (d / ARTICLES_V2).exists():
        return ARTICLES_V2, VERITE_V2, GRAINE_V2
    return ARTICLES, VERITE, GRAINE


def cmd_verite(a) -> None:
    d = a.dir
    nom_articles, _, graine = _noms(d)
    arts = lire_jsonl(d / nom_articles)
    taches = taches_verite(arts, graine=graine)
    if a.limit:
        taches = dict(list(taches.items())[:a.limit])
    if not a.execute:
        tin = sum(len(s) + len(u) + len(json.dumps(sc)) for s, u, sc in taches.values()) / 3.2
        print(json.dumps({"lots": len(taches), "articles": len(arts),
                          "jetons_entree_estimes": round(tin)}, ensure_ascii=False))
        return
    sortie = d / RUNS / f"verite_{a.tag}.jsonl"
    res = executer(taches, sortie, model=a.model or MODELE_VERITE, effort=a.effort,
                   workers=a.workers, cwd=d / "vide")
    ok = [r for r in res if r["sortie"]]
    vus = {x["id"] for r in ok for x in r["sortie"]["articles"]}
    print(json.dumps({"lots": len(res), "articles_lus": len(vus),
                      "consommation": consommation(res)}, ensure_ascii=False, indent=1))


def cmd_figer_verite(a) -> None:
    d = a.dir
    nom_articles, nom_verite, _ = _noms(d)
    if _fige(d / nom_verite, a.force):
        return
    src = d / RUNS / f"verite_{a.tag}.jsonl"
    res = [r for r in lire_jsonl(src) if r["sortie"]]
    attendus = {x["id"] for x in lire_jsonl(d / nom_articles)}
    lus = {x["id"] for r in res for x in r["sortie"]["articles"]}
    if attendus - lus:
        sys.exit(f"vérité incomplète : {sorted(attendus - lus)[:20]}…")
    ecrire_jsonl(d / nom_verite, res)
    print(f"{d / nom_verite} : {len(lus & attendus)} articles ; sha256 {sha256(d / nom_verite)}")


def cmd_rattachement(a) -> None:
    d = a.dir
    ech, mod = lire_jsonl(d / ECHANTILLON), lire_jsonl(d / MODULE)
    v = verite_par_article(lire_jsonl(d / VERITE))
    out: dict[str, Any] = {"strict": mesurer_rattachement(ech, mod, v, "strict"),
                           "large": mesurer_rattachement(ech, mod, v, "large")}
    out["par_date"] = {
        at: {lec: mesurer_rattachement([e for e in ech if e["date"] == at], mod, v, lec)
             for lec in ("strict", "large")} for at in DATES_TIRAGE}
    # Rattachés que la lecture dit de forme, et ceux que le module signale comme tels
    # (règle d'aujourd'hui : titre, ou section et premiers mots d'un article sans
    # titre, DATA-21 ; EVAL-03 signalait par le seul titre : 17 sur 49).
    from ..query.articulation import forme_de_l_article
    arts = {a["id"]: a for a in lire_jsonl(d / ARTICLES)}
    m_par = {x["id"]: x for x in mod}
    signale = {i: forme_de_l_article(x["titre"], x["chemin"], x["texte"]) is not None
               for i, x in arts.items()}
    ratt = [e["id"] for e in ech if m_par[e["id"]]["rattachements"]]
    out["rattaches_de_forme"] = mesurer_formes(ratt, v, signale)
    out["natures"] = dict(collections.Counter(
        (e["strate"], v[e["id"]]["nature"]) for e in ech).most_common())
    out["natures"] = {f"{s}:{n}": k for (s, n), k in out["natures"].items()}
    out["desaccords"] = desaccords(ech, mod, v, "strict")
    out["desaccords_large"] = desaccords(ech, mod, v, "large")
    p = d / "rattachement.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps({k: out[k] for k in ("strict", "large")}, ensure_ascii=False, indent=1))
    print(f"désaccords : {len(out['desaccords'])} ; détail dans {p}")


def cmd_rattachement_courant(a) -> None:
    """Le module d'aujourd'hui sur le tirage et la vérité figés d'EVAL-03 (DATA-21) :
    mêmes mesures que `rattachement`, les couples qui ont changé depuis
    `module_v1.jsonl`, et les clauses de forme signalées ; écrit
    `runs/rattachement_<tag>.json`, ne touche à rien de figé."""
    d = a.dir
    ech, mod1 = lire_jsonl(d / ECHANTILLON), lire_jsonl(d / MODULE)
    arts = lire_jsonl(d / ARTICLES)
    v = verite_par_article(lire_jsonl(d / VERITE))
    t0 = time.time()
    mod = rejouer_module(_base(a), arts)
    m1, m2 = {x["id"]: x for x in mod1}, {x["id"]: x for x in mod}

    def couples(m: dict) -> list:
        return sorted({(x.get("theme"), x["methode"]) for x in m["rattachements"]})

    changes = [{"id": i, "date": m2[i]["date"], "avant": couples(m1[i]), "apres": couples(m2[i]),
                "verite_strict": v[i]["strict"], "verite_large": v[i]["large"],
                "nature": v[i]["nature"]}
               for i in sorted(m2) if couples(m1[i]) != couples(m2[i])]
    signale = {i: x["forme"] is not None for i, x in m2.items()}
    out: dict[str, Any] = {
        "base": str(_base(a)), "duree_s": round(time.time() - t0, 1),
        "le": datetime.now().isoformat(timespec="seconds"),
        "strict": mesurer_rattachement(ech, mod, v, "strict"),
        "large": mesurer_rattachement(ech, mod, v, "large"),
        "par_date": {at: {lec: mesurer_rattachement([e for e in ech if e["date"] == at], mod, v,
                                                    lec) for lec in ("strict", "large")}
                     for at in DATES_TIRAGE},
        "changes_depuis_module_v1": changes,
        "formes": {
            "rattaches_module_v1": mesurer_formes(
                [i for i in sorted(m1) if m1[i]["rattachements"]], v, signale),
            "rattaches_aujourd_hui": mesurer_formes(
                [i for i in sorted(m2) if m2[i]["rattachements"]], v, signale),
            "par_lieu": dict(collections.Counter(
                x["forme"] for x in mod if x["rattachements"] and x["forme"]).most_common())},
        "desaccords": desaccords(ech, mod, v, "strict"),
        "desaccords_large": desaccords(ech, mod, v, "large"),
    }
    p = d / RUNS / f"rattachement_{a.tag}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    court = {lec: {"precision": {k: [x["justes"], x["couples"]]
                                 for k, x in out[lec]["precision"].items()},
                   "rappel_pondere": out[lec]["rappel"]["rappel_pondere"],
                   "non_determinables": out[lec]["non_determinables"].get("toutes")}
             for lec in ("strict", "large")}
    court["changes"] = [(c["id"], c["avant"], c["apres"]) for c in changes]
    court["formes"] = {k: {kk: x[kk] for kk in ("rappel", "precision")}
                       for k, x in out["formes"].items() if k != "par_lieu"}
    print(json.dumps(court, ensure_ascii=False, indent=1))
    print(f"détail dans {p}")


def _hors_v1(d: Path) -> None:
    """Le tirage neuf ne s'écrit jamais dans le répertoire figé d'EVAL-03."""
    if d.resolve() == BANC.resolve() or (d / ARTICLES).exists() or (d / ECHANTILLON).exists():
        sys.exit(f"{d} porte le tirage v1 (figé) : donner un autre répertoire (--dir)")


def cmd_tirage_neuf(a) -> None:
    """EVAL-07 : tirage neuf (formes, barèmes) dans `--dir`, hors articles du tirage v1."""
    d = a.dir
    _hors_v1(d)
    if _fige(d / ECHANTILLON_V2, a.force):
        return
    t0 = time.time()
    exclus = {e["node_id"] for e in lire_jsonl(a.v1 / ECHANTILLON)}
    ech, mod, arts, pop = tirer_v2(_base(a), graine=a.graine, exclus=exclus)
    ecrire_jsonl(d / ECHANTILLON_V2, ech)
    ecrire_jsonl(d / MODULE_V2, mod)
    ecrire_jsonl(d / ARTICLES_V2, arts)
    info = {"tache": "EVAL-07", "dates": list(DATES_TIRAGE), "graine": a.graine,
            "tailles": TAILLES_V2, "population": pop, "tires": len(ech),
            "exclus_tirage_v1": len(exclus), "base": str(_base(a)),
            "duree_s": round(time.time() - t0), "le": datetime.now().isoformat(timespec="seconds")}
    (d / "tirage.info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=1))


def cmd_mesure_neuve(a) -> None:
    """EVAL-07 : clauses de forme et barèmes sur le tirage neuf, contre sa vérité
    figée ; la règle des barèmes rejouée sur le tirage v1 (contrôle). Écrit
    `mesure_v2.json` dans `--dir` ; ne touche à rien du tirage v1."""
    d = a.dir
    _hors_v1(d)
    ech, mod = lire_jsonl(d / ECHANTILLON_V2), lire_jsonl(d / MODULE_V2)
    v = verite_par_article(lire_jsonl(d / VERITE_V2))
    manquants = sorted(e["id"] for e in ech if e["id"] not in v)
    info = json.loads((d / "tirage.info.json").read_text("utf-8"))
    arts1 = lire_jsonl(a.v1 / ARTICLES)
    v1 = verite_par_article(lire_jsonl(a.v1 / VERITE))
    out: dict[str, Any] = {
        "base": str(_base(a)), "le": datetime.now().isoformat(timespec="seconds"),
        "verite": {"fichier": VERITE_V2, "sha256": sha256(d / VERITE_V2), "articles": len(v),
                   "sans_verite": manquants},
        "formes": mesurer_formes_v2(ech, mod, v),
        "baremes": mesurer_baremes_v2(ech, mod, v),
        "baremes_sur_v1": baremes_sur_v1(arts1, rejouer_module(_base(a), arts1), v1),
        "population": info["population"],
    }
    p = d / MESURE_V2
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    f, b = out["formes"], out["baremes"]
    court = {"formes": {"precision": f["precision"], "rappel": f.get("rappel"),
                        "non_signales_lus_forme": [f["forme_non_signale"]["lus_forme"],
                                                   f["forme_non_signale"]["tires"]],
                        "par_lieu": f["precision_par_lieu"]},
             "baremes": {"ensemble": b["ensemble"], "par_voie": {
                 k: [x["strict"], x["n"]] for k, x in b["par_voie"].items()},
                 "par_statut": {k: [x["strict"], x["n"]] for k, x in b["par_statut"].items()}},
             "baremes_sur_v1": {k: out["baremes_sur_v1"][k] for k in ("rattaches", "justes")},
             "sans_verite": manquants}
    print(json.dumps(court, ensure_ascii=False, indent=1))
    print(f"détail dans {p}")


def cmd_blocs(a) -> None:
    from ..query.articulation import Articulation
    art = Articulation(_base(a))
    try:
        lignes = [x for at in DATES_BLOCS for x in comparer_blocs(art.regime(date.fromisoformat(at)), at)]
    finally:
        art.close()
    p = a.dir / "blocs.json"
    p.write_text(json.dumps(lignes, ensure_ascii=False, indent=1), "utf-8")
    for x in lignes:
        acc = x.get("accord")
        print(x["date"], x["article"], "absent du module" if "module" not in x else
              "absent de Légifrance" if "legifrance" not in x else
              " ".join(f"{k}={'oui' if v else 'NON'}" for k, v in acc.items()))


def cmd_questions(a) -> None:
    d = a.dir
    if _fige(d / QUESTIONS, a.force):
        return
    ecrire_jsonl(d / QUESTIONS, [question_dict(q) for q in QUESTIONS_V1])
    print(f"{len(QUESTIONS_V1)} questions ; sha256 {sha256(d / QUESTIONS)}")


def cmd_run(a) -> None:
    d = a.dir
    qs = lire_jsonl(d / QUESTIONS)
    if a.limit:
        # Pilote : une question par strate, puis la suite.
        par = collections.defaultdict(list)
        for q in qs:
            par[q["strate"]].append(q)
        qs = [x for i in range(a.limit) for s in sorted(par) for x in par[s][i:i + 1]][:a.limit]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if a.condition == "c":
        from ..query.articulation import Articulation
        art = Articulation(_base(a))
        try:
            res = [repondre_base(art, q) for q in qs]
        finally:
            art.close()
        p = d / RUNS / f"c_{a.tag or 'base'}_{stamp}.jsonl"
        ecrire_jsonl(p, res)
        print(f"{p} : {len(res)} réponses")
        return
    taches = {q["qid"]: (SYSTEME_A, q["texte"], SCHEMA_A) for q in qs}
    if not a.execute:
        tin = sum(len(s) + len(u) + len(json.dumps(sc)) for s, u, sc in taches.values()) / 3.2
        print(json.dumps({"questions": len(taches), "jetons_entree_estimes": round(tin)}))
        return
    p = d / RUNS / f"a_{a.tag}.jsonl"
    res = executer(taches, p, model=a.model or MODELE_A, effort=a.effort, workers=a.workers,
                   cwd=d / "vide")
    print(json.dumps(consommation(res), ensure_ascii=False, indent=1))


def _dernier(d: Path, motif: str) -> Optional[Path]:
    xs = sorted((d / RUNS).glob(motif)) if (d / RUNS).exists() else []
    return xs[-1] if xs else None


def cmd_score(a) -> None:
    d = a.dir
    qs = {q["qid"]: q for q in lire_jsonl(d / QUESTIONS)}
    out = {}
    pc = Path(a.run_c) if a.run_c else _dernier(d, "c_*.jsonl")
    if pc:
        notes = [noter(qs[r["qid"]], r) for r in lire_jsonl(pc)]
        out["c"] = {"passe": pc.name, "sha256": sha256(pc), **tableau(notes)}
    pa = Path(a.run_a) if a.run_a else _dernier(d, "a_*.jsonl")
    if pa:
        lecture = {}
        pl = d / "lecture_a.jsonl"
        if pl.exists():
            lecture = {x["qid"]: x for x in lire_jsonl(pl)}
        notes = []
        for r in lire_jsonl(pa):
            if not r["sortie"]:
                continue
            s = r["sortie"]
            rep = {"regle_du_code": s["regle_du_code"], "tranche_auto": tranche_auto_a(s),
                   "limites": limites_restituees(" ".join(
                       [s["reponse"], s["ce_que_prevoit_le_code"], s["ce_qu_a_ecrit_la_branche"]]
                       + s["limites"]))}
            notes.append(noter(qs[r["cle"]], rep, lecture.get(r["cle"])))
        out["a"] = {"passe": pa.name, "sha256": sha256(pa),
                    "lecture": f"{pl.name} ({len(lecture)} lues)" if lecture else "automatique",
                    **tableau(notes), "consommation": consommation(lire_jsonl(pa))}
        (d / "notes_a.json").write_text(json.dumps(notes, ensure_ascii=False, indent=1), "utf-8")
    (d / "score.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def cmd_empreintes(a) -> None:
    d = a.dir
    out = {str(p.relative_to(d)): sha256(p) for p in sorted(d.rglob("*"))
           if p.is_file() and p.name != "empreintes.json" and "vide" not in p.parts}
    (d / "empreintes.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="scripts/banc.py banc_articulation",
                                description=__doc__.split("\n\n")[0])
    p.add_argument("--db", type=Path, default=None)
    p.add_argument("--dir", type=Path, default=None,
                   help=f"défaut : {BANC} ; {BANC_V2} pour tirage-neuf et mesure-neuve")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("tirage")
    s.add_argument("--force", action="store_true")
    s = sub.add_parser("tirage-neuf", help="EVAL-07 : formes et barèmes, graine nouvelle")
    s.add_argument("--graine", type=int, default=GRAINE_V2)
    s.add_argument("--v1", type=Path, default=BANC, help="tirage v1, lu pour l'exclure")
    s.add_argument("--force", action="store_true")
    s = sub.add_parser("mesure-neuve", help="EVAL-07 : précision et rappel sur le tirage neuf")
    s.add_argument("--v1", type=Path, default=BANC, help="tirage v1, lu pour le contrôle")
    s = sub.add_parser("verite")
    s.add_argument("--execute", action="store_true")
    s.add_argument("--limit", type=int)
    s.add_argument("--tag", default="opus")
    s.add_argument("--model")
    s.add_argument("--effort", default=EFFORT)
    s.add_argument("--workers", type=int, default=2)
    s = sub.add_parser("figer-verite")
    s.add_argument("--tag", default="opus")
    s.add_argument("--force", action="store_true")
    sub.add_parser("rattachement")
    s = sub.add_parser("rattachement-courant")
    s.add_argument("--tag", default="courant")
    sub.add_parser("blocs")
    s = sub.add_parser("questions")
    s.add_argument("--force", action="store_true")
    s = sub.add_parser("run")
    s.add_argument("-c", "--condition", choices=("a", "c"), required=True)
    s.add_argument("--execute", action="store_true")
    s.add_argument("--limit", type=int)
    s.add_argument("--tag", default="sonnet")
    s.add_argument("--model")
    s.add_argument("--effort", default=EFFORT)
    s.add_argument("--workers", type=int, default=2)
    s = sub.add_parser("score")
    s.add_argument("--run-a")
    s.add_argument("--run-c")
    sub.add_parser("empreintes")
    a = p.parse_args(argv)
    if a.dir is None:
        a.dir = BANC_V2 if a.cmd in ("tirage-neuf", "mesure-neuve") else BANC
    a.dir.mkdir(parents=True, exist_ok=True)
    {"tirage": cmd_tirage, "verite": cmd_verite, "figer-verite": cmd_figer_verite,
     "rattachement": cmd_rattachement, "rattachement-courant": cmd_rattachement_courant,
     "tirage-neuf": cmd_tirage_neuf, "mesure-neuve": cmd_mesure_neuve,
     "blocs": cmd_blocs, "questions": cmd_questions,
     "run": cmd_run, "score": cmd_score, "empreintes": cmd_empreintes}[a.cmd](a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
