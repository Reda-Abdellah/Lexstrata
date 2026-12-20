# 0022 — Premier élargissement : le fiscal, par le fait générateur lu dans le NOTA

- Date : 2026-12-07
- Statut : acceptée (décision de Reda)

## Contexte

L'étude de généralisation (`docs/07`) recommande d'élargir par dimension
d'applicabilité, pas par volume, et de mesurer deux candidates avant toute
ingestion. EVAL-04 (§10 de `07`) les a mesurées, indicateurs fixés d'avance :

- compteurs outre-mer (Code monétaire et financier, CGCT) : 90,2 % pour un
  seuil de 90 % ; tenu de 0,2 point, 93,4 % sur la moitié d'épreuve ; CGCT
  76,1 % ;
- fait générateur fiscal (`NOTA` du CGI et de ses annexes) : 96,7 % pour un
  seuil de 95 % ; 96,1 % sur la moitié d'épreuve ; contrôle manuel 39/41.

L'historique du BOFiP n'est pas en données ouvertes : il est archivé depuis le
2026-12-07 (INFRA-03), sans rattraper le passé.

## Décision

1. Le premier domaine ouvert au-delà du droit social est le **fiscal**, borné
   à ce que LEGI publie : CGI et annexes I à IV, LPF, CIBS, code des douanes.
   Le BOFiP n'entre pas dans la requête.
2. La dimension d'applicabilité construite est le **fait générateur** :
   la rédaction qui s'applique à un fait (exercice, imposition, opération,
   contrat) daté, distinct de la date de la question, lue de façon
   déterministe dans le `NOTA` (DATA-13), avec la relation entre le fait et
   la date (« à compter du », « jusqu'au », « au plus tard », « ne s'applique
   pas »).
3. Comme pour l'extension, ce que la grammaire ne lit pas est rendu « non
   déterminable » avec sa raison, jamais deviné.
4. Les compteurs outre-mer viennent ensuite, sur le Code monétaire et
   financier seul, après une décision sur les compteurs posés sur un
   ensemble d'articles.

## Conséquences

- Épopée EPIC-FISCAL : DATA-15 (ingestion), DATA-16 (fait générateur, lecture
  et requête), EVAL-05 (banc fiscal).
- Une déclaration de cookbook par fonds devient une limite à lever (§2 de
  `07`) : le fiscal s'ajoute à `legi_social_v1` ou à une déclaration sœur.
