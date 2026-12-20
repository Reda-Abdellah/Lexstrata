# 0026 — Banc fiscal : tirage lexical indépendant de la règle, vérité lue par un modèle sur Légifrance, issue « mixte »

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07)
- Proposée à l'origine — prise en autonomie par EVAL-05, **à valider par Reda**.
  Applique la méthode des bancs précédents (`docs/06`, `docs/08`) et la
  limite de la décision [0021](0021-banc-articulation-verite-par-lecture-de-modele.md) ;
  mesure la règle de la décision [0025](0025-fait-generateur-parametre-et-regle-de-selection.md),
  qu'elle ne modifie pas.

## Contexte

EVAL-05 doit éprouver la règle du fait générateur (DATA-16) sur des questions
qu'elle n'a pas vues : ses corrections ont suivi la lecture de ses deux
tirages de contrôle. Aucun juriste n'est disponible dans la session. Une
vérité qui sortirait de la base, ou de la grammaire de la relation, mesurerait
la règle contre elle-même. Le §2.9 bis de [`02`](../02_these_et_architecture.md)
annonce une exactitude à mesurer ; la cohérence publiée par DATA-16 n'en est
pas une.

Mesuré ([`10_banc_fiscal.md`](../10_banc_fiscal.md)) : sur 115 questions, la
vérité lue sur Légifrance désigne une rédaction 96 fois, aucune 13 fois,
deux rédactions en partie une fois, et ne conclut pas 5 fois ; pour 63
décisions, le lecteur a consulté un texte que la base n'a pas (l'article
d'application de la loi modificative, la date de publication au Journal
officiel, un décret). Huit
vérités tirées d'avance, recoupées à la main sur Légifrance : 8 concordent.

## Décision

1. **Le tirage ne lit pas la règle évaluée.** Les strates se reconnaissent à
   des motifs lexicaux écrits dans `juris/eval/banc_fiscal.py`, sur le `NOTA`
   brut et les dates de vigueur de la source. La grammaire de DATA-16 n'est
   appelée que pour reconstituer, par identifiants, le tirage de contrôle à
   exclure, puis, après le gel de la vérité, pour relire les conventions qui
   ont pesé sur les réponses de la base. Graine `2026120705`, fixée avant le
   premier tirage ; moitié 1
   seule (la grammaire a été mise au point sur la moitié 0) ; exclues les
   chroniques des deux tirages et des tests de DATA-16, et les articles cités
   au §2.9 et au §2.9 bis de `02` (dont 1904 et 1954, que touchent les listes
   de suppression non appliquées) ; une question par chronique.
2. **La vérité est une lecture par un modèle de langue, pas par un juriste.**
   Claude Opus 5.5 par `claude -p`, effort `high`, seul outil WebFetch limité
   à `www.legifrance.gouv.fr` ; il lit le dossier de l'article (rédactions,
   vigueur, textes modificatifs, `NOTA`, lus dans `nodes` et `edges`, sans
   `juris.query`), vérifie la rédaction à la date du fait et à la date de la
   question, lit au besoin l'article d'application du texte modificatif, et
   décide selon une grille écrite d'avance (`SYSTEME_VERITE`). Il ne voit ni
   la sortie de la base, ni la strate. La vérité est figée (sha256) avant la
   première passe de la base.
3. **La question se lit à sa date.** « Réponds selon les textes publiés à la
   date de la question. » Les questions à date passée de la strate S6 sont
   tirées de sorte qu'aucun `NOTA` daté ne suive : un texte postérieur à la
   question ne peut pas en changer la réponse. Le cas où il le pourrait
   n'est pas éprouvé.
4. **Quatre issues de vérité** : une rédaction ; aucune ; « mixte » (deux
   rédactions s'appliquent chacune à une partie de l'article) ; non
   déterminable. Une réponse qui désigne l'une des rédactions d'une vérité
   « mixte » est comptée à part (« réponse partielle »), ni juste ni fausse.
5. **Notation des bancs précédents** (§5 de `06`) : une abstention correcte
   est une réponse juste ; une réponse là où la vérité s'abstient est une
   affirmation fausse. Le modèle seul est noté sur la date d'entrée en
   vigueur ; la lecture à 31 jours près est publiée à côté.
6. **(c′), relancer dans la nature que suggère la base**, est publiée comme
   sensibilité, pas comme condition : elle mesure ce que coûte le vocabulaire
   des natures, pas une réponse que la base rend.

## Conséquences

- Les chiffres du banc fiscal se lisent avec cette limite, écrite en tête de
  `10_banc_fiscal.md` : une vérité de même nature qu'un modèle évalué ne
  valide pas un étage par LLM ; elle mesure ici une règle déterministe.
- Une passe de vérité coûte 3,5 M de jetons d'entrée (Opus 3,7 M en tout,
  Haiku 6,3 M pour les lectures WebFetch) et 0,24 M de sortie, 12,06 $
  indicatifs, sur l'allocation du compte.
- Revenir en arrière : une vérité relue par un juriste prendrait le nom
  `verite_v2`, sans effacer la première ; un tirage par la grammaire de
  DATA-16 serait un autre banc, qui mesurerait la règle sur ce qu'elle lit.
