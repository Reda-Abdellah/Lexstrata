# 0010 — `Scope` v2 : rattachements typés et sourcés, niveau, territoire ; les textes attachés listés avec la convention

- Date : 2026-12-06
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par l'agent de DATA-10 (vague 3,
  décision 0006), à valider par Reda. Ne modifie pas la décision 0005 : la
  brochure reste à part.

## Contexte

`Scope` v1 portait un IDCC, l'extension, `geo` et `code`. Ce qu'il ne savait
pas dire, mesuré (§2.5 bis de [`02`](../02_these_et_architecture.md)) :

- **un texte listé sous plusieurs conventions.** Le conteneur d'une
  convention liste ses textes dans sa structure (`STRUCTURE_TXT/TM`, rubriques
  « Texte de base », « Textes Attachés », « Textes Salaires », « Textes
  Extensions ») ; l'article, lui, ne désigne qu'un conteneur
  (`CONTEXTE/CONTENEUR`). 12 726 articles ont un texte listé par le conteneur
  d'une autre convention que la leur (12 613 avec IDCC, 113 sans), 1 538
  textes, 134 IDCC visés. `pit --idcc` de cette autre convention ne les
  voyait pas. Ce sont surtout des accords communs : grilles régionales du
  BTP signées pour les ouvriers des entreprises de moins et de plus de dix
  salariés (1596 et 1597 : 1 802 articles), accords des carrières et
  matériaux (87, 135, 211, 3249), petits déplacements des travaux publics
  (1702, 2614), accords territoriaux agricoles repris par la convention
  nationale de 2020 (7024, 7025, « ex-IDCC ») ;
- **le lien direct de l'article à son conteneur** (`CONTEXTE/CONTENEUR@cid`),
  non ingéré. Il désigne le conteneur de l'IDCC de l'article pour les
  263 731 articles avec IDCC (relu dans le corpus XML du banc, puis dans la
  base rejouée), et le conteneur `TI` de chacun des 44 466 articles sans
  IDCC, y compris ceux dont aucun conteneur ne liste le texte. Il ne
  pouvait pas aller dans `parents` : l'étage 2
  identifie le créateur par les parents (DATA-07) ;
- **un article de code** (LEGI), sans IDCC : DATA-08 a stocké `nodes.code`,
  que `pit` ne servait pas ;
- **le niveau de la norme** (loi, règlement, accord interprofessionnel,
  accord professionnel, branche, entreprise), qui se lit dans la source : la
  lettre du numéro d'un article de code, la nature et le titre du conteneur
  KALI ;
- **l'entreprise** (ACCO, DATA-12) : SIRET et IDCC du jour de la signature,
  pas encore ingérés.

## Décision

1. **`Scope` v2, par ajouts.** `Scope.niveau` (`Niveau` : `loi`,
   `reglement`, `accord_interprofessionnel`, `accord_professionnel`,
   `branche`, `entreprise`) et `Scope.rattachements`, une liste de
   `Rattachement` typés : `conteneur`, `texte_attache`, `brochure`, `code`,
   `entreprise`. Chacun porte ce qu'il vise (`idcc`, `code`, `siret`), ce qui
   le fonde (`conteneur`, `texte`, `rubrique`, `brochure`) et son
   **origine** dans la source (`CONTEXTE/CONTENEUR@cid`,
   `STRUCTURE_TXT/TM/LIEN_TXT`, `NUMS_BROCH`, `CONTEXTE/TEXTE@cid`). La
   brochure n'est jamais un critère d'application
   (`critere_application = False`, décision 0005). `idcc` et `code` restent
   le rattachement principal, et un validateur refuse un rattachement
   principal qui les contredit. La **population** est la liste des
   rattachements qui sont des critères (`Scope.idcc_vises()`), le
   **territoire** est `geo` (APPLI_GEO du texte, que l'article tient de son
   texte parent). `entreprise` (avec `siret`) est réservé à DATA-12.
   Version du schéma : **v1.1.0** (ajouts seulement ; un nœud v1.0.0 reste
   lisible).
2. **Deux sources, deux écrivains.** Le rattachement principal et le niveau
   sont ce que le XML de la norme dit d'elle-même : l'étage 1 les lit
   (KALI : `CONTEXTE/CONTENEUR` ; LEGI : `CONTEXTE/TEXTE`, numéro, partie) et
   les stocke sur la ligne de `nodes` (`idcc`, `code`, colonnes ajoutées
   `conteneur` et `niveau`, hors des `parents`). Les rattachements dérivés
   sont ce que **d'autres fichiers** disent de la norme : un nouvel étage 6
   (`stage6_rattachements.deriver`, déclaré dans `kali_idcc_v1`) les lit dans
   la base et les écrit dans une table `rattachements` (`texte_attache` par
   article, `brochure` par accord `TI`, par la règle de `link_agreements`).
   Il recalcule tout et n'écrit que l'écart (empreinte de ligne).
3. **Niveau, règles déterministes.** KALI : conteneur `IDCC` → `branche` ;
   `TI` → `accord_interprofessionnel` si le titre commence par « Accord
   (national) interprofessionnel », `branche` s'il commence par « Convention
   collective » (ancienne convention sans numéro), `accord_professionnel`
   sinon. LEGI : `loi` pour un article L., `reglement` pour R. et D. (une
   annexe suit l'article qu'elle annexe), à défaut la partie du code, sinon
   `None` ; une lettre que la partie contredit est consignée en anomalie
   (`niveau_contredit_par_la_partie`), la lettre l'emporte.
4. **Décision à soumettre de la tâche : un article atteint par un
   rattachement secondaire (`texte_attache`) est listé avec les articles de
   la convention, pas à part**, après eux, chacun avec son `rattachement`
   (convention visée, conteneur, texte, rubrique, origine), son `territoire`
   et son niveau ; le décompte les ventile (`par_rattachement`) et un
   avertissement dit le lien et ses limites. Réversible :
   `textes_attaches=False` (`--sans-textes-attaches`, argument MCP du même
   nom) rend les réponses d'avant. Raisons :
   - le lien est **structurel, pas éditorial** : c'est la liste des textes
     que le conteneur de la convention déclare siens, celle-là même par
     laquelle 151 506 articles sont listés sous leur propre convention
     (rubrique « Textes Attachés » ; 260 769 toutes rubriques). Seul le
     `CONTEXTE` de l'article n'en retient qu'une. La décision 0005 mettait
     les accords `TI` à part parce que la brochure est un regroupement du
     Journal officiel ; cet argument ne vaut pas ici ;
   - Légifrance publie ces textes sous les deux conventions : vérifié sur
     trois textes le 6 décembre 2026, la rubrique IDCC de la page porte les
     deux numéros (« 7024 et 7025 » ; « 1597 et 1596 » ; « 16 » pour un accord
     `TI`), et le fil d'Ariane situe parfois le texte sous la convention que
     l'article ne désigne pas (1597 pour des articles rangés sous 1596) ;
   - à part, ces articles resteraient invisibles d'une question par numéro
     (`--idcc 1597 --num 1`), la seule que pose le banc ;
   - ce qui reste incertain est dit, pas tu : le lien n'est pas daté par la
     source (liste actuelle du conteneur) ; un accord régional ne vaut que
     sur son territoire (`territoire`) ; une clé (IDCC, numéro) désigne plus
     souvent plusieurs articles (mesuré au §2.5 bis), ce que l'avertissement
     « articles différents » couvre déjà ;
   - mesuré sur le banc v1 (condition (c)) : voir Conséquences.
5. **`code` servi.** `pit --code LEGITEXT…` (argument `code` des outils)
   interroge un code : le filtre de fonds ne s'y applique pas, le code
   désigne son fonds. Exclusif d'`idcc` (la chaîne loi, branche, entreprise
   est DATA-11). Un code absent de la base est une erreur, pas une liste
   vide, qui se lirait comme l'absence de loi.
6. **Contrat de sortie 1.2, par ajouts** : `Redaction.niveau`,
   `.territoire`, `.rattachement` (sous `idcc`, seulement pour un article
   d'un texte attaché ; `None` sinon, pour ne pas alourdir la vue courte),
   `.rattachements` (`lire_article` : tous, principal d'abord),
   `Redaction.code` rempli, `Filtres.textes_attaches`,
   `Decompte.par_rattachement` (somme vérifiée : `en_vigueur`),
   `Base.rattachements`, `ReponseHistorique.textes_attaches`. Contrat
   d'outils : `textes_attaches` ajouté sous le nom de `Lecture`,
   `VERSION_OUTILS` inchangée.
7. **Migration sans écriture à la lecture.** Une base antérieure se lit :
   colonnes et table absentes sont lues comme `NULL`, `pit` y rend les
   réponses d'avant et la réponse le dit (`Base.rattachements = false`,
   avertissement). `build` (sans `--force`) rejoue l'étage 6 et crée la
   table ; `build --fond kali --force` puis `build --fond legi --force`
   remplissent `conteneur` et `niveau`.

## Conséquences

Mesuré sur la copie de la base d'intégration rebâtie (`agents/DATA-10.sqlite`,
§2.5 bis de `02`) :

- `build --fond kali --force` en 8 min 43 s, `build --fond legi --force` en
  8 min 15 s ; aucun nœud créé, articles visibles par IDCC identiques à
  l'article près pour les 420 conventions, 23 166 créateurs et 81,55 %
  comme avant ; `build` suivant : 0 ligne écrite. +41 Mo. Les 308 197
  articles KALI ont leur conteneur, toujours celui de leur IDCC.
- Étage 6 : 16 159 rattachements `texte_attache` (12 726 articles, 134
  IDCC), 1 851 `brochure` (544 accords, 306 IDCC, identiques à
  `link_agreements`).
- `pit --idcc`, somme sur les 420 conventions, avant → après : 48 246 →
  48 473 articles en vigueur au 2003-01-01, 126 309 → 134 039 au 2019-03-14,
  172 038 → 182 040 au 2026-12-02 (23, 86 et 114 conventions touchées ; au
  plus +1 896, pour 1597). Les clés (IDCC, numéro) ambiguës passent de
  8 289 à 8 635 au 2019-03-14.
- Banc v1, condition (c) : 194/200, une affirmation fausse (S5-024), les
  200 réponses et leurs contextes identiques à la passe d'intégration. Le
  banc ne mesure pas l'effet sur une réponse en langue naturelle : 33 de
  ses clés voient des articles attachés, que l'adaptateur écarte par le
  texte désigné. À mesurer par EVAL-02 ; si les ajouts y font perdre des
  réponses justes, `textes_attaches=False` par défaut est un changement
  d'une ligne.
- Coût : temps médian inchangé (0,39 s), +0,19 s au plus ; réponse
  courte +1,0 Ko en médiane (niveau, territoire), `rattachement` vide omis
  de la vue courte ; aucun nouveau dépassement du plafond MCP.
- Limites publiées : lien non daté (133 liens en vigueur au 2019-03-14
  visent une convention publiée plus tard) ; articles attachés plus souvent
  régionaux (37 % contre 9,7 %) ; règle de niveau `TI` par le titre (un
  texte interprofessionnel titré « Convention … » passe pour
  professionnel) ; les 113 articles sans IDCC listés sous une convention
  restent aussi comptés dans `hors_convention`.
- Pour DATA-11 : `nodes.niveau` (indexé) et `Scope.niveau` situent chaque
  article dans la pyramide ; `--code` sert la loi ; la combinaison loi +
  branche reste à écrire (`idcc` et `code` exclusifs ici).
- Pour DATA-12 : `TypeRattachement.ENTREPRISE` et `Rattachement.siret`
  sont réservés ; le rattachement principal d'un accord d'entreprise (SIRET)
  ira sur sa ligne, l'IDCC du jour de la signature en rattachement dérivé
  ou principal selon ce que dit le XML, avec son origine ; `Niveau.ENTREPRISE`
  existe.
- Le rapprochement des tomes d'une brochure, que la décision 0014 renvoyait
  ici (16 accords en `3005T1`, tome 1 des travaux publics), n'est pas
  appliqué : il resterait un lien éditorial, et la règle de
  `link_agreements` (égalité exacte) est celle que la table reproduit.
- Retour arrière : `textes_attaches=False` partout (une valeur par défaut) ;
  retirer l'étage 6 de la déclaration et la table ; les colonnes
  `conteneur` et `niveau` sont inertes pour le reste du code.
