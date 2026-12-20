# 0014 — Accords hors convention : nature et brochures sur le conteneur, restitution par `pit`

- Date : 2026-12-06
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine, prise en autonomie par l'agent de DATA-05 (vague 2,
  décision 0006) ; à valider par Reda. Met en œuvre la décision 0005 sans la
  modifier.

## Contexte

La décision [0005](0005-accords-hors-convention-situes-par-brochure.md) fixe
le *quoi* : aucun IDCC attribué aux articles d'un conteneur `TI`, `NATURE` et
`NUMS_BROCH` ingérés par l'étage 1, accords liés par brochure listés à part
sous `pit --idcc`, accords non situés décomptés. Elle laisse ouverts la
forme du stockage, ce qu'est un accord « en vigueur à la date », le cas
d'une base partiellement rejouée, et le contrat de sortie. Mesures au §2.5 de
[`02`](../02_these_et_architecture.md).

## Décision

1. **Stockage sur le conteneur, hors de `Scope`.** `NormNode.nature` et
   `NormNode.brochures`, colonnes `nodes.nature` et `nodes.brochures` (JSON),
   renseignées pour les seuls conteneurs KALI : `[]` quand la source ne
   donne pas de brochure, `NULL` quand rien n'a été lu (autre nœud, ou base
   antérieure). Pas dans `Scope` : la brochure est un regroupement éditorial,
   pas un critère d'application (0005). Pas dans le journal des changements,
   qui ne suit que le texte, l'état et l'intervalle. Colonnes ajoutées à la
   première écriture, jamais à la lecture, comme `code` (DATA-08).
2. **Un accord est en vigueur** à une date s'il a au moins un article sans
   IDCC en vigueur à cette date (même règle de vigueur que
   `outside_conventions`), sous les mêmes filtres de texte (`contient`,
   requête plein texte). L'article se rattache aux conteneurs qui listent son
   texte, comme dans la mesure de `rattachement.py`. Les 113 articles dont le
   texte est aussi listé sous une convention en font partie.
3. **Lien par égalité exacte des numéros de brochure** : un accord est lié à
   l'IDCC X s'il porte une brochure d'un conteneur de X ; non situé s'il ne
   porte la brochure d'aucune convention. Un tome (`3005T1`) n'est pas sa
   brochure mère. Accords liés rangés par nombre d'articles en vigueur
   décroissant ; liste non coupée (30 au plus par convention, mesuré).
4. **« Non calculé » plutôt que partiel.** Si un conteneur KALI au moins n'a
   pas ses brochures lues (base antérieure, étage 1 rejoué en partie), les
   deux champs valent `None`, la note le dit et la ligne de commande avertit :
   une liste partielle tairait des accords sans le dire.
5. **Un avertissement quand un accord est lié**, pour qu'un client (skill,
   serveur MCP) le restitue comme « à examiner », jamais comme applicable ni
   comme article de la convention.
6. **Contrat de sortie inchangé, 1.1.** Aucun champ ajouté, retiré ni
   renommé : `HorsConvention.accords_lies_par_brochure` et
   `accords_non_situes`, toujours `None` jusqu'ici, sont remplis ; leurs
   descriptions et la note changent.
7. **Une incohérence nature/IDCC du conteneur est consignée** dans ses
   `anomalies` (`nature_ti_avec_idcc:<idcc>`, `nature_idcc_sans_numero`,
   `nature_inconnue:<valeur>`), pas corrigée. Aucune sur le fonds.
8. **La mesure ne porte que sur KALI**, et relit les conteneurs de la source
   dans l'état du rejeu (instantané puis deltas), plus l'instantané seul.

## Conséquences

- Base à rejouer par `build --fond kali --force` (6 min 55 s, +10 Mo sur la
  base d'intégration) ; rien d'autre ne change (empreintes des nœuds et des
  arêtes identiques, 23 166 créateurs, 81,55 % datés). Une base non rejouée
  reste lisible et répond « non calculé ».
- `pit --idcc` au 2 décembre 2026 : 302 conventions sur 420 ont au moins un
  accord lié (médiane 3, max 30) ; 359 accords en vigueur ne sont pas situés.
  Banc v1, condition (c) : 194/200, réponses identiques à la référence.
- 170 des 359 accords non situés portent une brochure qu'aucune convention
  ne porte (prévoyance du BTP 3107, travail temporaire 3212, tome 1 des
  travaux publics…) : la brochure ne les situe pas ; rapprocher les tomes en
  situerait 16. À trancher avec le rattachement multiple (DATA-10).
- DATA-10 trouve les brochures en base et une fonction de lien
  (`pit.link_agreements`) ; un rattachement typé `brochure` peut s'en
  dériver sans relire le XML.
