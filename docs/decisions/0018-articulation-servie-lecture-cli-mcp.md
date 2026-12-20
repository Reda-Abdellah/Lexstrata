# 0018 — Articulation servie par `Lecture`, la ligne de commande et le serveur MCP : deux outils, lien à la convention explicite, vue courte et limite mesurées

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par ACCES-04, à valider par Reda.
  Complète les décisions 0009 (serveur MCP), 0010 (`Scope` v2) et 0015
  (chaîne qui ne tranche pas) ; ne les remplace pas.

## Contexte

DATA-11 a livré l'articulation loi, branche, entreprise dans un module à part
(`juris/query/articulation.py`, contrat 0.1), écrit avant DATA-10. Restait à
la servir (§2.8 de [`02`](../02_these_et_architecture.md)). Mesuré sur la base
d'intégration (KALI, trois codes LEGI, étages 1 à 4 et 6), le 7 décembre
2026 :

- le module recalculait le niveau d'un article de code sur la lettre de son
  numéro ; `nodes.niveau` (DATA-10) le porte. Sur les 89 997 rédactions LEGI
  où la lettre décide, les deux règles concordent toutes ; `nodes.niveau`
  situe en plus 453 annexes d'articles réglementaires ;
- sous `idcc`, les textes attachés (DATA-10) entrent dans la population de
  la branche sans que la chaîne dise d'où vient le lien. Pour les ouvriers du
  BTP de plus de dix salariés (1597), au 2020-01-01, 442 des 805 articles
  rattachés aux salaires minima n'y répondent que par un texte attaché
  (grilles régionales rangées sous 1596) ;
- une chaîne complète pèse 42 à 66 Ko de JSON compact pour trois conventions
  ordinaires, au-delà du plafond de 48 000 caractères que Claude Code lit
  (décision 0009) ; le régime imbriqué y compte pour 22 Ko, chaque article
  de branche pour environ 1,1 Ko, dont 480 caractères de provenance.

## Décision

1. **Deux outils, par ajouts** : `regime_articulation(date)` et
   `articulation_a_date(date, idcc, matiere|article, code, limite,
   textes_attaches, court)`, adaptateurs minces sur
   `Lecture.regime_articulation` et `Lecture.articulation` ; mêmes réponses
   que `juris.py articulation regime|chaine --json [--court]`, à l'octet près
   (testé). `VERSION_OUTILS` passe à 1.1 ; aucun argument des six outils
   d'avant ne change. `articulation_a_date` est le seul outil où `idcc` est
   requis et où `code` se combine avec lui : la chaîne articule une loi et
   une convention, et `code` y désigne le code de l'article demandé (Code du
   travail par défaut ; `LEGITEXT000006073189` pour L. 912-1 de la sécurité
   sociale). Un article absent du code demandé est une erreur qui nomme les
   codes en base qui le portent : la base ne choisit pas le code.
   `Outil.methode` relie l'outil à sa méthode (`articulation_a_date` →
   `articulation`) ; `mesure` reste en ligne de commande (une minute par
   date sur le fonds).
2. **Niveau et lien lus en base, jamais recalculés.** `niveau_du_code()` est
   retirée : `RedactionLegi.niveau` est `nodes.niveau`. Chaque
   `ArticleBranche` (branche, clauses, articles des accords hors convention)
   porte `niveau`, `territoire` et `rattachement`, un `sorties.Rattachement`
   **toujours rempli** : `conteneur` (il désigne la convention),
   `texte_attache` (ligne de l'étage 6) ou `brochure` (accord hors
   convention, `critere_application` faux). À la différence de
   `sorties.Redaction`, où `rattachement` vaut `None` pour un article propre,
   l'absence n'y a pas ce sens : `None` y voudrait dire « non déterminé ».
   Le décompte ventile la population (`en_vigueur_par_rattachement`) et les
   rattachés (`rattaches_par_rattachement`) entre articles propres et textes
   attachés ; `textes_attaches=False` rend la population d'avant DATA-10.
3. **Bornes, mesurées sur les 420 conventions** (§2.8 de `02`) :
   - `limite` coupe les listes, jamais le décompte : au plus `limite`
     articles dans `branche`, autant dans `clauses_d_articulation`, autant
     **sous l'ensemble** des accords hors convention (coupée par accord, la
     liste de l'IDCC 16 à la 5° — 11 accords liés, 91 articles rattachés
     sous eux — portait la réponse à 68,5 Ko) ; défaut 10, maximum 50 ;
   - **vue courte**, par défaut pour l'outil : le régime imbriqué sans ses
     blocs (l'outil `regime_articulation` les rend), les autres matières du
     bloc réduites à leur clé et leur thème, la provenance retirée des listes
     (`lire_article` la rend), les champs vides omis, les accords hors
     convention sans article rattaché à la demande omis (comptés dans
     `decompte.accords_ti_lies`). Un avertissement le dit ; le schéma de
     sortie n'exige pas ces champs ;
   - au-delà du plafond, `ReponseTropLongue` avec le décompte (décision
     0009), jamais une réponse tronquée.
4. **Contrat de sortie 0.2, par ajouts** : `Vigueur`, `Opposabilite` et
   `MotifVigueur` sont ceux de `sorties.py` (`MotifVigueur` est
   `sorties.Motif`, comme `sorties.ALaDate.motif`) ; `Chaine.base` ;
   `ReponseRegime` (version, base, régime, portée) ; `Demande.code`,
   `.textes_attaches` ; `AccordTi.rattaches` ; `clauses_listees`,
   `clauses_affichees`. Le JSON de DATA-11 se retrouve tel quel, ajouts
   retirés, sur les trois exemples du §2.8.
5. **Le skill et les instructions du serveur** restituent `portee`,
   `decompte`, `avertissements` et `regime.limites`, disent la méthode de
   chaque rattachement (le titre est un indice), et ne concluent jamais à
   l'effet d'une clause de verrouillage ni à la norme qui l'emporte.

## Conséquences

- Tailles, sur les 420 conventions × trois matières (1°, 2°, 5°) au
  2026-12-05, 1 260 réponses : vue complète à la limite 10, 793 au-delà du
  plafond ; première vue courte (limite par accord), 2 ; vue retenue, 0
  (médiane 19,0 Ko, p95 29,9 Ko, maximum 42,3 Ko). Limite 20 : 34 des 40
  réponses les plus lourdes au-delà ; elles rendent `ReponseTropLongue`,
  avec le décompte.
- Temps : première question 3,8 s (index du code, régime), puis 0,43 s en
  médiane par chaîne, 0,79 s au p95, 4,6 s au plus (IDCC 14).
- Essais par `claude -p` (Sonnet, effort `medium`, abonnement, sans clé
  d'API), outils MCP seuls, sur trois questions rédigées pour tenter une
  conclusion : trois sur trois sans trancher, décompte et avertissements
  restitués, réponses lues en entier (11,7 à 33,8 Ko) ; §2.8 de `02`.
- Revenir en arrière : retirer les deux outils (`OUTILS`), la sous-commande
  `articulation` de `juris.py`, les deux méthodes de `Lecture` ; le contrat
  0.2 est un sur-ensemble du 0.1. Rendre `rattachement` absent pour un
  article propre, comme dans `sorties.py`, est un changement d'une ligne
  (`_lien_convention`), au prix de l'ambiguïté dite au point 2.
