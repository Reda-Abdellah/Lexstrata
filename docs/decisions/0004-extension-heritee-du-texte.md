# 0004 — L'extension héritée du texte est une provenance distincte, et une issue distincte de la requête

- Date : 2026-12-02
- Statut : acceptée

## Contexte

Une rédaction remplacée ou abrogée ne garde dans KALI que son état final
(`ABROGE`, `REMPLACE`…) : la source ne dit plus si elle était étendue.
L'étage 2 ne datait l'extension que des articles `VIGUEUR_ETEN`, si bien
que `pit --require-extension` ne pouvait rien dire d'une date passée :
au 14 mars 2019, 37 695 articles en vigueur sortaient « statut d'extension
non renseigné », dont 28 504 rédactions historiques ; 41 322 rédactions
historiques ont pourtant un texte parent à extension datée (DATA-01).

Mesuré avant de décider (docs/02 §2.6) :

- là où la source tranche, sur les articles actuels, un texte parent à
  extension datée donne un article `VIGUEUR_ETEN` dans 99,4 % des cas
  (123 874 sur 124 681) ;
- aucun des libellés d'extension du fonds ne mentionne une exclusion ou une
  réserve ; les exclusions sont des notes dans le corps des articles, aussi
  fréquentes sous extension confirmée (1,65 %) qu'héritée (1,8 %) ;
- une rédaction créée par un avenant hérite une date trop précoce quand
  l'avenant est étendu après elle : défaut commun aux deux provenances,
  traité à part (DATA-07).

## Décision

- Colonne `ext_source` sur `nodes`, écrite par l'étage 2 : `'article'`
  quand l'état de l'article affirme l'extension (la date reste celle du
  texte parent), `'texte'` quand l'extension et sa date sont héritées du
  texte parent par un article dont la source ne dit rien. `extended` reste
  vide pour ces derniers : il reflète la source, pas l'inférence.
- Un article que la source dit non étendu n'hérite jamais.
- Dans `pit`, une extension héritée datée et antérieure forme une issue
  distincte, `extension_heritee` : ni listée par défaut sous
  `require_extension`, ni confondue avec l'absence d'information ; comptée
  sur sa propre ligne, rendue par `undetermined()` avec sa raison, listée
  sur demande (`include_inherited`, `--include-inherited`). Héritée mais
  postérieure à la date, elle est écartée pour raison connue : le texte
  n'était pas encore étendu.
- Sous `require_extension`, tout article en vigueur reste dans exactement une
  des trois issues — listé, rendu par `undetermined()`, écarté pour raison
  connue —, invariant dont dépendent les clients de l'API (banc EVAL-01).

## Conséquences

- Au 14 mars 2019, les « non renseignés » passent de 37 695 (26,4 %) à
  21 756 (15,2 %) ; 14 388 rédactions deviennent « extension héritée ».
  Au 1ᵉʳ janvier 2003, de 31 073 (54,5 %) à 28 851 (50,6 %) : seuls 19,8 %
  des textes abrogés portent encore un libellé d'extension, limite de la
  source et non du code.
- Les opposables confirmés ne changent pas (52 704 au 14 mars 2019).
- Une base antérieure reçoit la colonne au premier `build` ; `pit` la lit
  sans la colonne, avec les réponses d'avant, et sans y écrire.
- La propagation recalcule ses valeurs dérivées à chaque `build` mais
  n'écrit que ce qui change : un rejeu sans changement amont ne modifie
  aucune ligne, et une ligne périmée (article réingéré, date de texte
  corrigée) est rattrapée.
- Si la décision devait passer à « héritée = opposable », il suffit de
  changer la valeur par défaut de `include_inherited` : la base n'a pas à
  être reconstruite.
