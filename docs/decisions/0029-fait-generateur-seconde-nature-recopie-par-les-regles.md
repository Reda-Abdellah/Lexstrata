# 0029 — Fait générateur : règle d'une autre nature et NOTA recopié par ses règles

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07) ; garde de rétroactivité bornée au 1er janvier de l'année qui précède le texte
- Proposée à l'origine (DATA-19 ; choix de détail pris en session, à valider par Reda)
- Complète : [0025](0025-fait-generateur-parametre-et-regle-de-selection.md)

## Contexte

Le banc fiscal (EVAL-05, `docs/10`) relève 3 affirmations fausses de la base
sur 115 questions. Elles ont deux causes :

- un `NOTA` qui porte deux règles de natures différentes (244 quater E : les
  investissements, et les exercices clos pour les 1° et 3° bis ; 223 L :
  exercices clos et exercices ouverts). La sélection ne regardait que la
  règle de la nature de la question ;
- un `NOTA` reformulé qui date une modification plus ancienne (167 bis). La
  convention « recopié » de 0025 ne jouait qu'à l'identique.

## Décision

1. **`seconde_nature`**, un nouveau motif de non déterminable. Il s'applique
   quand le `NOTA` couvre le fait dans sa nature, mais qu'une autre règle
   d'une autre nature vise tout ou partie de l'article, et que la question ne
   situe pas le fait dans cette nature. Trois limites :
   - seules comptent les règles d'un texte qui n'est pas plus ancien que
     celui qui décide. Une règle plus ancienne date le contenu hérité
     (convention du `NOTA` cumulatif de 0025) ;
   - une condition sur un autre fait **dans la même phrase** que la règle qui
     décide est une réserve, comme une exception : restituée, non évaluée ;
   - une règle d'une autre nature qui écarte des faits (« ne s'appliquent pas
     aux investissements dont l'engagement… ») est aussi une réserve.
2. **Une seule déduction pour situer le fait** : un exercice s'ouvre avant de
   se clore, et une opération tombe dans un exercice ouvert avant elle et clos
   après elle. Rien d'autre ne se déduit : ni la durée d'un exercice, ni le
   rapport d'une imposition à un exercice.
3. **`NOTA` recopié par ses règles** : il est traité comme recopié (0025) s'il
   a au moins une règle, si toutes ses règles se lisent déjà dans le `NOTA`
   précédent (même fait, borne, effet, portée, date de texte), et s'il n'a pas
   plus de paires (fait, date) que lui. Une paire de plus, même que la
   grammaire ne lit pas en règle, peut dater la rédaction (art. 197, « … réduit
   de 5 % »).
4. **Garde de rétroactivité** (0025) : bornée au 1er janvier de l'année qui
   précède le texte, au lieu d'un an glissant (choix de Reda, 7 décembre).
   La petite rétroactivité d'une loi de finances votée en février passe ;
   210 F et 238 octies A restent gardés. Banc (c) : 95 / 0 / 20.
5. Contrat de sortie avec fait générateur 1.4, par ajouts.

## Mesures (§2.9 bis de `02`, §11 de `10`)

| Variante | Banc (c) : justes / fausses / abstentions à tort | Fonds : réponses changées | Fonds : tranchées → non déterminables |
|---|---|---:|---:|
| règle d'EVAL-05 | 92 / 3 / 19 | — | — |
| **retenue** | **94 / 0 / 21** | 471 | 321 |
| même phrase comprise dans `seconde_nature` | 93 / 0 / 22 | 766 | 584 |
| `seconde_nature` limitée aux parties d'article | 92 / 2 / 20 | 190 | 67 |
| sans la déduction par l'ordre | 93 / 0 / 22 | 508 | 357 |
| `seconde_nature` seule | 95 / 0 / 20 | 313 | 283 |
| recopie par les règles seule | 91 / 3 / 20 | 161 | 39 |
| retenue, sans garde de rétroactivité | 97 / 0 / 18 | 542 | 321 |
| retenue, garde à l'année civile précédente | 95 / 0 / 20 | 519 | 321 |

Fonds : 24 529 faits sur 1 883 chroniques fiscales, règle d'EVAL-05 contre
variante. Ce n'est pas une mesure d'exactitude.

## Alternatives écartées

- **`seconde_nature` seule** fait mieux sur le banc (95 contre 94) : la
  recopie par les règles y coûte l'art. 71 (année coupée). Elle est retenue
  quand même. Sur le fonds, elle change 112 désignations, toutes vers une
  rédaction en vigueur à la date du fait qui porte les mêmes règles. Les
  échantillons relus sont des corrections (une rédaction de juin désignée
  pour une opération de janvier). Le banc ne tire aucun de ces cas.
- **Bloquer aussi la même phrase** : 263 abstentions de plus sur le fonds,
  une réponse juste perdue sur le banc (L251 ZF), aucune erreur évitée.
- **Retirer la garde de rétroactivité** : +3 sur le banc, mais 210 F et
  238 octies A seraient désignés à tort sur le fonds.

## Conséquences

- La base n'affirme plus à tort sur le banc fiscal. Elle s'abstient à tort
  2 fois de plus (167 bis, art. 71), sur des vérités « probables ».
- Le motif `seconde_nature` dit quelle autre nature il faudrait donner. Il ne
  propose pas de relancer la question : la relance (c′) d'EVAL-05 ne vaut que
  pour `nature_differente`.
- Revenir en arrière : `_seconde_nature` rend son statut sans rien changer ;
  `_recopie` ne compare plus que les `NOTA` identiques.
