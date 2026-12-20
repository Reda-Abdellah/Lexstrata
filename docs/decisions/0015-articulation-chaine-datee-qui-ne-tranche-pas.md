# 0015 — Articulation des niveaux : une chaîne datée et citée, qui restitue ce que le code prévoit et ce que la branche a écrit, sans trancher

- Date : 2026-12-06
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par DATA-11, à valider par Reda

## Contexte

La décision [0006](0006-du-general-au-specialise.md) (point 4) confie à DATA-11
de restituer, à une date, la chaîne des normes et le bloc de matières dont
relève une question, tels que les articles L. 2253-1 à L. 2253-3 en vigueur à
cette date le définissent, sans trancher un cas. Mesuré sur la base (§2.8 de
[`02`](../02_these_et_architecture.md)) :

- les articles d'articulation sont **versionnés et changent de forme** : sans
  liste avant le 5 mai 2004 (ancien L. 132-23) ; une énumération de 4 matières
  où l'accord d'entreprise ne peut déroger, et ailleurs la dérogation sauf
  clause contraire de la branche, de 2004 à 2017 (L. 132-23, puis L. 2253-3
  recodifié, 6 matières en 2016) ; depuis le **24 septembre 2017**, 13
  matières où la branche prévaut (L. 2253-1), 4 où elle peut se réserver la
  primauté (L. 2253-2), la primauté de l'entreprise ailleurs (L. 2253-3) ;
- le **1er janvier 2018** n'est pas une date du code : il vient de
  l'article 16 IV de l'ordonnance n° 2017-1385, texte non codifié ; les I et II
  maintiennent les verrouillages confirmés par avenant avant le 1er janvier
  2019. Ces dispositions sont dans le `NOTA` des rédactions de L. 2253-2 et
  L. 2253-3, que l'étage 1 LEGI n'ingère pas (vérifié sur les XML et sur
  Légifrance) ;
- rattacher un article de branche à une matière est un calcul déterministe
  dans une minorité de cas seulement : au 1er janvier 2020, sur 130 926
  articles de convention en vigueur, environ 28 % se rattachent (par titre
  surtout, par renvoi pour 112) ; deux sur trois ne se rattachent à rien que
  la base sache lire ;
- la lecture naïve des renvois (« l'article cite L. 3121-44, donc il relève
  du 6° ») est fausse le plus souvent : à l'échantillon, 3 ou 4 sur 30. La
  chronique LEGI garde un numéro réemployé pour un autre objet, les clauses
  de CPPNI recopient la liste du code, le 11° ne cite L. 1224-1 que comme
  condition, les concordances de l'ancien code sont éclatées.

## Décision

1. **Forme de la restitution : une `Chaine`** (`juris/query/articulation_sorties.py`,
   version 0.1), du plus général au plus spécialisé :
   `regime` (les rédactions d'articulation en vigueur, découpées en blocs,
   chaque matière avec la rédaction LEGI, le numéro de son « n° », l'empan de
   son libellé, les articles qu'elle cite lus à la date, les NOTA relevés et
   les limites) → `matieres` et `blocs` (ceux de la demande) → `loi` (les
   articles du code en vigueur, avec provenance) → `branche` (les articles de
   la convention rattachés, chacun avec sa méthode, ce qui la fonde, et sa
   qualification à la date par `PointInTime`) → `clauses_d_articulation` (ce
   que la branche écrit de l'articulation et de sa primauté, cité) →
   `accords_ti` (liés par brochure, à examiner, décision 0005) → `decompte`
   → `avertissements` → `portee`.
2. **Le décompte est obligatoire et fait une partition** : tout article de la
   convention en vigueur est rattaché à la demande, rattaché ailleurs, écarté
   pour une raison connue (texte d'un arrêté, clause d'articulation), non
   déterminable par cause (renvoi rompu, renvois ailleurs, renvois non
   résolus, sans indice), ou dans un chevauchement consigné (décision 0013).
   Le modèle refuse un décompte qui ne tombe pas juste. Le niveau de
   l'entreprise y figure toujours : `non_ingere`.
3. **La règle d'un bloc est une étiquette de lecture** tirée d'une expression
   citée de sa clause (`indice`) ; la clause, citée en entier, fait foi.
4. **Rattachement déterministe, par trois méthodes rendues comme telles** :
   `renvoi` (table `renvois`, avec contrôle de continuité de la rédaction,
   article cité comme objet de la matière, concordance non éclatée, clauses
   d'articulation et arrêtés exclus), `lien_autre_code` (lien de la source
   vers L. 912-1 du code de la sécurité sociale), `titre` (lexique fixé dans
   le module, rendu comme un indice). **Un article non rattaché n'est pas
   « dans le bloc résiduel »** : L. 2253-3 vise les « matières autres que »
   celles des listes, et la base ne prouve pas qu'un article n'est d'aucune
   d'elles ; il est non déterminable, décompté.
5. **Où s'arrête la restitution.** Elle dit ce que le code prévoit à la date
   et ce que la branche a écrit. Elle ne dit jamais :
   - quelle norme s'applique à un salarié ou à une entreprise, ni laquelle
     « l'emporte » : aucun champ « applicable » ou « prévaut » sur un article
     de branche ; la règle n'est portée que par le bloc, citée ;
   - si un accord d'entreprise assure des « garanties au moins
     équivalentes » : c'est une appréciation, et l'accord d'entreprise n'est
     pas en base ;
   - si une clause de verrouillage produit effet : la base la cite
     (`expression_de_primaute`), elle ne sait pas si un avenant l'a confirmée
     avant le 1er janvier 2019 (article 16 de l'ordonnance, hors base) ;
   - qu'un accord hors convention s'applique à la branche (décision 0005).
   Un client (skill, serveur MCP) restitue `portee`, `decompte` et
   `avertissements` avec la chaîne, et ne reformule pas un bloc en conseil.
6. **Pas de LLM à cette étape.** Les erreurs mesurées du rattachement ont des
   causes structurelles, corrigées par des règles ; le gisement restant (les
   articles « sans indice ») est celui où un modèle aurait quelque chose à
   lire, au prix d'un span obligatoire et d'une vérité mesurée (étage 5) :
   non fait.
7. **Un module à part, en lecture seule** (`juris/query/articulation.py`) :
   aucune écriture, aucun changement de schéma. Son exposition par `Lecture`,
   la ligne de commande `juris.py` et le serveur MCP se branche après
   DATA-10 (`Scope` v2, `nodes.niveau`).

## Conséquences

- Restitution en une à deux secondes pour une convention ; mesure du fonds
  en une minute environ par date (§2.8 de `02`).
- Le `NOTA` des articles d'articulation est relevé à la main dans le module
  (`NOTA_RELEVES`) en attendant que l'étage 1 LEGI l'ingère : suite à ouvrir
  (7 897 articles du code portent un NOTA, §2.7 de `02`).
- Le lexique des titres est une liste fermée, mesurée sur échantillon
  (56 sur 60) ; l'élargir se mesure de même. Le motif `parcours … mandat`
  a été ajouté après l'exemple des télécommunications (2148).
- Revenir en arrière : retirer les deux modules, leurs tests et leurs
  fixtures ; rien d'autre ne dépend d'eux. Rendre la restitution plus
  affirmative (par exemple ranger les non-rattachés dans le bloc résiduel)
  demanderait une nouvelle décision : ce serait affirmer sans preuve.
