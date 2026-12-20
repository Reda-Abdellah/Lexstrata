# 0008 — LEGI dans la base de KALI : le Code du travail entier, ancien code compris, périmètre déclaré

- Date : 2026-12-06
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par DATA-08, à valider par Reda

## Contexte

DATA-08 ingère le Code du travail tiré de LEGI dans la base qui porte déjà
KALI (décision [0006](0006-du-general-au-specialise.md)), pour que les renvois des
conventions vers la loi puissent être résolus (DATA-03). Relevé sur les XML
(§4 bis de `docs/03`) et mesuré en base (§2.7 de `docs/02`) :

- le Code du travail est `LEGITEXT000006072050` ; l'**ancien code** (avant le
  1er mai 2008) n'est pas un autre texte mais trois subdivisions « … ancienne »
  du même, plus des Annexes closes en 2008 : 15 134 rédactions d'articles sur
  42 305 dans l'instantané ;
- 20,0 % des liens KALI vers le Code du travail citent un numéro de l'ancien
  code (16 621 sur 83 316 dans les XML) ; 89,5 % de ceux que la base résout
  ont une concordance vers le nouveau ;
- le rejeu refusait toute archive antérieure à la plus récente **de la
  base**, tous fonds confondus : l'instantané LEGI du 8 novembre était refusé
  derrière le delta KALI du 30 ;
- les seuils d'une déclaration se mesuraient sur toute la base, KALI et LEGI
  mêlés ;
- `Scope.code` existait dans le schéma mais n'était pas stocké.

## Décision

1. **Périmètre déclaré, ancien code compris.** La déclaration
   `legi_code_travail_v1` liste les textes ingérés (`params.textes`), lus sur
   le chemin des fichiers. Filtrer l'ancien code demanderait un filtre par
   subdivision ; il est gardé, puisque KALI le cite et que la source le date.
   Les deux autres codes « du travail » (Mayotte, maritime) sont hors
   périmètre.
2. **Paramètres d'étage** (`params`) dans le schéma fermé de la déclaration,
   liés à la signature de l'appel au chargement : un nom en trop ou un
   paramètre obligatoire omis est refusé.
3. **Une base, plusieurs journaux.** L'ordre de rejeu se vérifie par fonds ;
   les seuils d'une déclaration se mesurent sur son fonds.
4. **`Scope.code` stocké** dans `nodes.code`, valeur : l'identifiant
   `LEGITEXT` (stable, et celui que KALI cite dans `cidtexte`), le titre
   restant dans `path`. Colonne ajoutée à la première écriture, pas à
   l'ouverture.
5. **Vocabulaire étendu, sans rien tordre** : `LegalState` reçoit
   `VIGUEUR_DIFF`, `MODIFIE_MORT_NE`, `ANNULE` (aucun n'est en vigueur) ;
   `EdgeKind` reçoit `concorde` (ancien article → article qui le reprend),
   distinct de `remplace_version` : la recodification relie deux chroniques,
   elle n'en fait pas une seule.
6. **Une rédaction mort-née a un intervalle vide** (`[début, début[`), ses
   dates brutes consignées en anomalie `mort_ne`, au lieu de la fin
   neutralisée qui la rendrait « en vigueur » sans fin.

## Conséquences

- `pit` sans `--idcc` compte désormais aussi les articles LEGI : sa requête
  ne filtre pas le fonds (ACCES-01, DATA-10). Avec `--idcc`, rien ne change.
- Revenir en arrière : ôter `params` de la déclaration n'est pas possible
  (le parseur l'exige) ; pour exclure l'ancien code, il faudra un paramètre
  de subdivisions. Pour retirer LEGI d'une base :
  supprimer les nœuds `fond='legi'`, les arêtes dont une extrémité est
  `legi_%` (le parseur KALI n'en produit aucune) et les archives
  `fond='legi'`.
- La généralisation de `Scope` (DATA-10) peut remplacer la colonne `code`.
