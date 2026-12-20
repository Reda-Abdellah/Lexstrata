# 0034 — Niveau entreprise de l'articulation : les accords de l'employeur rapportés à la matière par une table stricte de thèmes

- Date : 2026-12-20
- Statut : acceptée (Reda, 2026-12-20), y compris l'IDCC non filtrant et les deux phrases du module remplacées sur une base avec ACCO
- Proposée à l'origine (ACCES-05 ; trois choix de Reda le 2026-12-20 : la table stricte, `siret`/`siren` comme paramètres de l'articulation, une valeur nouvelle quand aucun employeur n'est désigné ; le reste pris en session)

## Contexte

L'articulation (décision 0015) s'arrêtait à la branche, avec
`decompte.niveau_entreprise: "non_ingere"`. ACCO est maintenant en base
(décisions 0031, 0033), métadonnées seules : la date, les signataires, des
thèmes déclarés par le déposant, mais pas le texte. Rien dans la base ne dit
ce qu'un accord prévoit, s'il est en vigueur, ni s'il l'emporte sur la
branche. Le seul lien entre un accord et une matière de L. 2253-1 à 3 est son
thème déclaré.

Mesure sur les 408 036 accords (DATA-12, `nuit.sqlite`) :

- 3,3 % n'ont aucun thème ;
- 12,5 % n'ont que « Autre, précisez » (131) ;
- 58 codes de thème en tout ;
- 35,7 % ont au moins un thème de la table stricte ci-dessous, et 54,7 % un
  thème de la table large, qui ajoute salaires (041, 042), primes (044) et
  formation (101).

## Décision

- **Paramètres.** `siret` (14 chiffres) ou `siren` (9 chiffres), facultatifs
  et exclusifs, sur `Lecture.articulation`, l'outil `articulation_a_date` et
  `juris.py articulation chaine` (`--siret`, `--siren`). Demander un
  employeur sur une base sans ACCO est une erreur.
- **Table stricte** (`acco.THEMES_ARTICULATION`), par thème de matière :

  | Thème de matière | Thèmes ACCO |
  |---|---|
  | classifications | 091 |
  | garanties_collectives | 111, 112, 113 |
  | duree_du_travail | 051, 055, 056, 059 |
  | egalite_professionnelle | 081, 083 |
  | penibilite | 061, 064 |
  | travailleurs_handicapes | 073 |
  | delegues_syndicaux | 121 |

  Dix thèmes de matière n'ont aucun correspondant, et aucun accord ne leur est
  rapporté : salaires_minima, financement_paritarisme,
  mutualisation_formation, cdd_ctt, cdi_chantier, periode_essai,
  poursuite_contrats, mise_a_disposition_temporaire, portage_salarial,
  primes_travaux_dangereux. Un avertissement le dit.
- **Accords rapportés** : ceux que retient `accords_employeur` (signés à la
  date ou avant, ou sans date de signature), et dont au moins un thème est
  dans la table pour un thème de la chaîne. Statut et situation à la date
  restent ceux de `accords_employeur` : `statut_actuel` non déterminable,
  jamais « en vigueur ».
- **Décompte** (`entreprise.decompte`, une partition validée) : rapportés,
  sans thème, au seul thème « Autre », et à d'autres thèmes, dont la somme
  fait les retenus. Les retenus et les signés après la date font les accords
  de l'employeur. S'y ajoutent les situations des rapportés et le nombre de
  rapportés qui déclarent une autre convention que celle de la chaîne, ou
  aucune.
- **IDCC.** L'IDCC que déclare un accord ne le filtre pas. Il est rendu
  (`idcc`) et compté, avec un avertissement quand il diffère de celui de la
  chaîne. Un employeur peut avoir changé de convention ou relever de
  plusieurs.
- **`decompte.niveau_entreprise`** vaut :
  - `non_ingere` : base sans ACCO ;
  - `employeur_non_designe` : ACCO en base, sans siret ni siren ;
  - `employeur_designe` : avec l'un des deux, `Chaine.entreprise` est rempli.
- **Contrat.** La chaîne d'une base sans ACCO reste en 0.4, à l'octet. Le
  champ `entreprise`, nul, est omis par le sérialiseur de `Chaine`. Sur une
  base avec ACCO, la chaîne passe en 0.5, par ajouts seulement : `entreprise`
  et les valeurs nouvelles de `niveau_entreprise`. La vue courte retire la
  provenance des accords, que rend `accords_entreprise`.
- **Deux phrases du module, fausses avec ACCO, remplacées à la lecture**,
  dans `lecture.py`, sur une base avec ACCO seulement :
  - la limite « Le niveau de l'entreprise (ACCO) n'est pas en base » devient
    `LIMITE_ACCO`, dans le régime de la chaîne et dans `regime_articulation` ;
  - dans la portée, « accords d'entreprise que la base n'a pas » devient
    « accords d'entreprise dont la base n'a pas le texte ».

  `articulation.py` ne change pas : le banc de l'articulation, qui lit le
  module, reste identique à l'octet.

## Mesures (référence promue, au 2024-07-01, SIREN 356000000, 3 295 accords, le plus gros)

| IDCC, matière | Retenus | Rapportés | Sans thème | « Autre » seul | Autres thèmes |
|---|---:|---:|---:|---:|---:|
| 1486, duree_du_travail | 3 014 | 1 582 | 151 | 243 | 1 038 |
| 3043, garanties_collectives | 3 014 | 18 | 151 | 243 | 2 602 |
| 1486, salaires_minima | 3 014 | 0 | 151 | 243 | 2 620 |

- Durée : environ 1,2 s de plus par chaîne pour ce SIREN.
- Taille par le serveur, en vue courte, avec 10 accords listés : environ
  0,85 Ko par accord.
- Sur 12 chaînes mesurées (4 matières, limite 10 ou 5, avec ou sans l'un des
  deux plus gros SIREN), une seule dépasse les 48 000 caractères du serveur :
  3043, garanties_collectives, limite 10, SIREN 356000000. Le serveur rend
  alors `ReponseTropLongue`, qui demande une limite plus basse ; à limite 5,
  la réponse fait 34 408 caractères.

## Conséquences

- Le rapprochement par thème est un indice déclaratif. Un accord rapporté
  peut ne rien dire de la matière, et un accord qui en parle peut porter un
  autre thème, aucun, ou « Autre ». Le décompte et les avertissements le
  disent à chaque réponse, et renvoient à `accords_entreprise` pour tout voir.
- Élargir la table (salaires, primes, formation) se fera par une nouvelle
  décision, mesurée sur un échantillon lu.
- Sur la référence promue, une chaîne sans employeur n'est plus identique à
  l'octet à celle d'avant. Les seuls changements sont la version 0.5,
  `employeur_non_designe`, un avertissement de plus et les deux phrases
  ci-dessus ; un test le fige.
