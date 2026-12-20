# 0025 — Fait générateur : un paramètre `nature:date`, une règle de sélection par le `NOTA`, « non déterminable » motivé

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par DATA-16, **à valider par Reda**.
  Applique la décision 0022 ; complète 0007 (contrat de sortie), 0009
  (serveur MCP) et 0019 (`NOTA` en base) ; ne les remplace pas.

## Contexte

La décision 0022 fait du fait générateur la dimension d'applicabilité du
premier élargissement : la rédaction qui s'applique à un fait daté (exercice,
imposition, opération, contrat), distinct de la date de la question, lue de
façon déterministe dans le `NOTA`. DATA-16 devait trancher la forme du
paramètre (« une date et une nature, ou une date seule ») et écrire la règle.
Mesures au §2.9 bis de [`02`](../02_these_et_architecture.md) :

- la relation (fait, borne, effet, portée, texte source) se lit dans 98,5 %
  des 1 904 `NOTA` à motif fiscal du CGI et de ses annexes, datée dans 95,6 % ;
  98,3 % et 95,5 % sur les 2 149 des huit codes fiscaux en base (DATA-15) ;
- les `NOTA` rattachent l'application à cinq natures de fait qui ne se
  comparent pas entre elles : imposition 865 relations, opération 586,
  exercice **ouvert** 507, exercice **clos** 339, contrat 14. Un exercice clos
  le 31 décembre 2024 ne dit pas s'il a été ouvert avant ou après le
  31 décembre 2023 (art. 223 VK) ;
- contrôle à la main sur deux tirages (41 et 40 `NOTA`) : premières relations
  justes 35 et 36, fausses 1 et 2, avant corrections ;
- la règle, rejouée sur 1 614 chroniques réelles, ne désigne jamais une
  rédaction plus ancienne que celle que le `NOTA` date, et laisse 13,1 % des
  questions non déterminables, motif à l'appui.

## Décision

1. **Le paramètre est un fait, nature et date**, écrit `nature:date`, la même
   forme en ligne de commande (`pit --fait-generateur`) et dans l'outil MCP
   (`fait_generateur`, chaîne) ; structuré en sortie (`FaitGenerateur`) :
   - natures : `exercice_clos`, `exercice_ouvert`, `exercice` (deux dates :
     `exercice:OUVERTURE/CLÔTURE`), `imposition`, `operation`, `contrat` ;
   - date au jour (`AAAA-MM-JJ`), ou à l'année pour une imposition
     (`imposition:2020`) ;
   - une forme illisible est une erreur qui dit la forme attendue, jamais un
     fait deviné.

   Une date seule a été écartée : comparée à toutes les règles d'un `NOTA`,
   elle rendrait « couvert » un exercice clos par une règle sur les exercices
   ouverts. La nature n'est pas devinée non plus : une règle d'une autre
   nature rend `nature_differente`, qui dit laquelle demander.
2. **La liste reste celle de la date de la question** ; chaque rédaction
   listée porte `au_fait`, la rédaction de sa chronique qui s'applique au
   fait, avec l'issue (`nota`, `vigueur`, `survie`, `aucune`,
   `non_determinable`), le motif, l'explication, les règles du `NOTA` et leur
   phrase, les réserves non évaluées et le parcours. Le décompte ne change pas.
3. **La règle de sélection** est celle du §2.9 bis de `02` : de la rédaction la
   plus récente à la plus ancienne, la première dont le `NOTA` couvre le fait,
   sinon celle en vigueur à la date du fait (vigueur de `pit`, fenêtres
   consignées comprises) ; une rédaction que son `NOTA` réserve à des faits
   postérieurs est sautée, l'ancienne survit. Conventions, chacune comptée :
   - « au titre de 2025 » sans « à compter » : première année d'application ;
   - `NOTA` recopié à l'identique : il date la rédaction précédente ;
   - `NOTA` cumulatif : la règle du texte le plus récent date la rédaction ;
   - exception et maintien de l'ancienne règle : réserves, non évaluées ;
   - date de départ antérieure de plus d'un an au texte qui l'écrit, pour un
     fait antérieur à la vigueur : `retroactivite_incertaine`.
4. **Non déterminable, motivé**, quand le `NOTA` se contredit, ne se lit pas,
   exclut le fait sans dire ce qui s'applique, renvoie à un décret (plafond non
   atteint) ou à la publication (la base n'a pas le Journal officiel), vise une
   autre nature ou une partie de l'article dans un sens que la vigueur
   contredit — sauf si le fait précède tout ce que la rédaction peut régir.
5. **Contrat** : par ajouts. Sans le paramètre, sorties identiques à l'octet
   (champs omis, pas nuls ; `version` 1.2), testé sur quinze commandes et
   outils contre les sorties du code d'avant. Avec lui, `version` 1.3
   (`VERSION_SORTIES_FAIT_GENERATEUR`) ; `VERSION_OUTILS` 1.2.

## Conséquences

- Un client qui ignore le paramètre ne voit rien changer ; un client 1.2 qui
  le passe reçoit deux champs de plus, décrits dans le schéma de sortie.
- La vue courte allège `au_fait` (fait, détail des règles, raisons du
  parcours) : CGI sans numéro, `limite` 10, 39,4 Ko au lieu de 46,9.
- EVAL-05 mesure l'exactitude : la cohérence publiée ici n'en est pas une.
- Revenir en arrière, ou changer la forme :
  - une **date seule** : rendre `nature` facultative dans `FaitGenerateur.lire`
    et comparer à toutes les natures, au prix des faux « couvert » dits
    au point 1 ;
  - un **objet** plutôt qu'une chaîne dans l'outil MCP : ajouter le type à
    `ArgsNorme.fait_generateur`, la sortie ne change pas ;
  - **retirer** : ôter l'argument de `ArgsNorme`, l'option de `pit`, le
    paramètre de `norme_a_date` ; `au_fait` et `Filtres.fait_generateur`
    disparaissent avec lui, les réponses sans fait n'ayant jamais changé.
