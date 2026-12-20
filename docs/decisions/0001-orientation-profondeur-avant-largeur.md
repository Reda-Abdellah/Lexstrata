# 0001 — KALI est le corpus pilote ; généraliser en profondeur avant la largeur

- Date : 2026-12-02
- Statut : acceptée

## Contexte

Le projet est construit sur le fonds KALI (conventions collectives). La
question posée : les conventions collectives sont-elles l'objectif final, ou
vaut-il mieux généraliser à plusieurs secteurs avec des spécialisations ?

Ce qui a de la valeur est la méthode : étages idempotents, déterministe
d'abord, `Validity` / `Scope` / `Provenance`, l'indéterminé décompté plutôt
que tu. Elle n'est pas propre à KALI. Mais l'avantage mesuré du projet l'est.

## Décision

KALI est le corpus pilote, pas le périmètre final. On généralise **en
profondeur avant la largeur**, dans cet ordre :

1. **Fermer la verticale droit social** : KALI + LEGI (Code du travail),
   opposabilité des rédactions historiques, banc d'évaluation
   *point-in-time*. C'est la spécialisation n° 1, celle où l'avantage est
   mesuré.
2. **Rendre le moteur multi-fonds** en ingérant LEGI, qui l'impose : un
   cookbook par fonds, et un `Scope` qui cesse d'être taillé pour le droit du
   travail (`idcc`, `extended`) pour décrire une population et un territoire.
3. **Les secteurs comme assemblages** : un secteur = un ensemble d'IDCC + un
   ensemble de codes et de textes LEGI (BTP : conventions du bâtiment + Code
   de la construction et de l'habitation, par exemple). Un domaine n'entre
   que si l'on y a mesuré un trou que les concurrents ne couvrent pas.

Raisons de ne pas commencer par la largeur :

- **Les secteurs, au sens des branches, sont déjà couverts** : les 420 IDCC
  du fonds. Une spécialisation sectorielle ajoute le droit propre au
  secteur, presque entièrement dans LEGI ; elle suppose donc l'étape 1.
- **L'avantage ne se transpose pas mécaniquement.** Les deux trous qui
  fondent le projet, une date d'extension absente de la source et une clé
  (convention, numéro) fausse dans 76 % des cas ambigus, sont propres à
  KALI. LEGI publie ses versions datées et plusieurs outils les exposent déjà
  (droit-francais-skill, muchiny/mcp-legifrance : §10.2 de
  [`01`](../01_etat_de_l_art.md)). En couverture brute, OpenLegi annonce
  15 sources : ce terrain n'est pas le nôtre.
- **Le cœur n'était pas éprouvé** : deux défauts de la requête centrale
  corrigés le 2 décembre 2026 (§2.6 de [`02`](../02_these_et_architecture.md)),
  31,2 % de renvois non résolus, aucun banc d'évaluation. Élargir alors
  aurait multiplié des affirmations non démontrées.

## Conséquences

- Épopées `EPIC-VERTICALE-SOCIALE` (étapes 1 et 2) et `EPIC-ACCES` du
  backlog de développement, non publié.
- L'étape 3 n'a pas d'épopée tant que l'étape 1 n'est pas close. Ce qui
  l'avancerait : un client ou un financeur identifié dans un secteur précis ;
  l'étape 1 resterait un préalable.
