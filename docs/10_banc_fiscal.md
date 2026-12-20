# Banc fiscal v1 : la rédaction applicable à un fait générateur

*Banc du 2026-12-07 (EVAL-05), sur la base d'intégration
(`derived/agents/integration.sqlite`, ouverte en lecture seule, sha256
`3684488fcbcb…`, modifiée la dernière fois le 7 décembre à 12 h 13) et sur
`juris/query/fait_generateur.py` tel qu'il est au commit `210d5e8` (DATA-16,
décision [0025](decisions/0025-fait-generateur-parametre-et-regle-de-selection.md)).
Il mesure quelle rédaction d'un article de code fiscal s'applique à un fait
générateur daté (un exercice, une imposition, une opération, un contrat),
distinct de la date de la question. Il compare la base à un modèle seul et à
un modèle muni des outils de la base. C'est l'épreuve indépendante de la
règle de DATA-16 : le tirage est neuf et la vérité est établie sans la base.
Les résultats sont publiés tels quels, négatifs compris. Ce banc ne donne
aucun conseil juridique : il compare des restitutions de normes datées.*

**Limite en tête.** La vérité est une lecture par un modèle de langue
(Claude Opus 5.5, qui lit Légifrance), **pas par un juriste**. Décision
[0026](decisions/0026-banc-fiscal-verite-legifrance-tirage-independant.md),
comme [0021](decisions/0021-banc-articulation-verite-par-lecture-de-modele.md).

**Sommaire** —
[0. En une page](#0-en-une-page) ·
[1. Reproduire](#1-reproduire) ·
[2. Méthode](#2-méthode) ·
[3. Les questions](#3-les-questions) ·
[4. La vérité](#4-la-vérité) ·
[5. Les conditions](#5-les-conditions) ·
[6. Résultats](#6-résultats) ·
[7. Les conventions de la décision 0025](#7-les-conventions-de-la-décision-0025) ·
[8. Consommation](#8-consommation) ·
[9. Limites](#9-limites) ·
[10. Suites mesurées](#10-suites-mesurées)

---

## 0. En une page

1. **La base répond juste 92 fois sur 115 et affirme à tort 3 fois.** Elle
   ne se trompe jamais quand la vigueur décide (59 sur 59) ni quand elle
   répond « aucune » (10 sur 10). Quand c'est le `NOTA` qui décide, elle
   répond juste 20 fois sur 24. Les 3 affirmations fausses tombent toutes
   sur des vérités dites « probables » : sur les 77 vérités « certaines »,
   elle répond juste 70 fois et n'affirme jamais à tort.
2. **Elle s'abstient à tort 19 fois sur 109 vérités déterminées (17 %).**
   Pour 13 de ces 19 questions, le lecteur de la vérité a consulté un texte
   que la base n'a pas : l'article d'application de la loi modificative, la
   date du Journal officiel ou un décret. Les motifs de la base : nature de
   fait différente 6 fois, rétroactivité incertaine 3, date relative à la
   publication 3, date par décret 2, année coupée 2, trou, exclusion par le
   `NOTA` et `NOTA` illisible 1 chacun.
3. **Les trois affirmations fausses ont deux causes.**
   - Deux fois, le `NOTA` porte deux règles : l'une couvre le fait dans la
     nature demandée, l'autre vise une partie de l'article dans une autre
     nature (exercices ouverts, exercices clos). La règle de sélection
     ignore la seconde dès que la première couvre le fait. Or la question ne
     donne pas l'ouverture ou la clôture de l'exercice : la vérité ne conclut
     pas (244 quater E, 223 L).
   - Une fois, un `NOTA` qui date une modification plus ancienne est lu
     comme datant la rédaction qui le porte (167 bis).
4. **Le modèle seul** (Claude Sonnet 5.5, sans outil) répond juste 16 fois
   et affirme à tort 9 fois (8 %). Il s'abstient à tort 90 fois sur 109.
5. **Le modèle muni des outils de la base** (Sonnet 5.5, serveur MCP)
   répond juste 93 fois et affirme à tort 4 fois. Il rend ce que rend la
   base, à trois questions près. Deux fois, il lève une abstention de la
   base sur une date relative à la publication, en raisonnant sur le
   plancher qu'elle lui donne. Une fois, il interroge l'article « 313 » au
   lieu de « 313 I ».
6. **Les conventions de la décision 0025** :
   - « `NOTA` cumulatif » : 4 justes sur 4 ;
   - « au titre de N » : 2 sur 2 ;
   - « sujet subdivision » : 4 justes et 4 abstentions à tort sur 8 ;
   - la garde de rétroactivité au-delà d'un an : 3 abstentions à tort sur
     3. Elle n'a évité aucune erreur ici : les trois fois, la date ancienne
     datait bien la rédaction ;
   - « `NOTA` recopié » pèse sur 13 questions : 7 justes, 3 abstentions à
     tort et les 3 affirmations fausses.
7. **La vérité tient aux contrôles faits.** 8 vérités tirées d'avance ont
   été recoupées à la main sur Légifrance : les 8 concordent. Le pilote et
   la passe donnent la même vérité sur 3 questions sur 3. Les quatre
   lectures tentées hors de Légifrance ont été refusées par la restriction
   de domaine.

---

## 1. Reproduire

Tout est écrit sous `JURIS_DATA_ROOT/eval/fiscal_v1/`. Le code est
[`juris/eval/banc_fiscal.py`](../juris/eval/banc_fiscal.py), avec ses tests
`tests/test_banc_fiscal.py` (sans réseau, sans modèle, sans la base).

```bash
# base lue, en lecture seule : $JURIS_DATA_ROOT/derived/agents/integration.sqlite (défaut ; --db pour une autre)
M="python scripts/banc.py banc_fiscal"
.venv/bin/$M exclus-data16          # reconstitue le tirage 2 de DATA-16, à exclure (5 s)
.venv/bin/$M tirage                 # 115 questions, graine 2026120705, figées (24 s)
.venv/bin/$M dossiers               # ce que lit la vérité, sans juris.query (2 s)
.venv/bin/$M verite --execute --limit 3 --workers 1 --budget-usd 3 --out …/verite_pilote.jsonl
.venv/bin/$M verite --execute --workers 2 --budget-usd 3       # Opus, WebFetch sur Légifrance (≈ 30 min)
.venv/bin/$M figer-verite
.venv/bin/$M run -c c --tag integration                         # la base (10 s)
.venv/bin/$M run -c c --relance-nature --tag integration_relance_nature   # sensibilité (c′)
.venv/bin/$M run -c a --execute --limit 7 --out …/runs/a_pilote.jsonl     # pilote : une par strate
.venv/bin/$M run -c a --execute --out …/runs/a_sonnet_20261207.jsonl
.venv/bin/$M run -c d --execute --limit 7 --budget-usd 1.5 --out …/runs/d_pilote.jsonl
.venv/bin/$M run -c d --execute --budget-usd 1.5 --out …/runs/d_sonnet_20261207.jsonl
R=$JURIS_DATA_ROOT/eval/fiscal_v1/runs
.venv/bin/$M score --run-a $R/a_sonnet_20261207.jsonl --run-c $R/c_integration.jsonl \
    --run-d $R/d_sonnet_20261207.jsonl [--confiance certaine]
.venv/bin/$M detail … --non-justes  ;  .venv/bin/$M motifs --run-c $R/c_integration.jsonl
.venv/bin/$M conventions --run-c $R/c_integration.jsonl
.venv/bin/$M conso …/verite_passes.jsonl $R/*.brut.jsonl
.venv/bin/$M empreintes
```

**Pourquoi un lanceur.** La garde du worktree des agents refuse toute ligne
de commande qui contient `juris.eval` : elle y lit la commande shell `eval`.
Comme au banc de l'articulation, les commandes d'EVAL-05 ont été lancées par
un petit fichier en clair, hors dépôt ; depuis INFRA-04, le lanceur versionné
[`scripts/banc.py`](../scripts/banc.py) en tient lieu. Les arguments et
l'effet sont ceux de `python -m juris.eval.banc_fiscal`.

Les passes par `claude -p` reprennent où elles se sont arrêtées et
s'arrêtent proprement si la limite d'usage tombe (code 3). Elles lancent au
plus deux invocations en parallèle. Rejouée, la condition (c) rend le même
fichier, octet pour octet.

Fichiers figés et leur sha256 (tous dans `empreintes.json`) :

| Fichier | Contenu | sha256 |
|---|---|---|
| `exclus_tirage2_data16.txt` | tirage 2 de DATA-16, reconstitué (40 identifiants) | `cd8df6cec1a8…` |
| `questions_v1.jsonl` | 115 questions : code, numéro, fait, date de question, strate, phrase du `NOTA` | `7803527556a4…` |
| `tirage.info.json` | populations, exclusions, répartitions | `1a5c90eb5e51…` |
| `dossiers_v1.jsonl` | ce que lit la vérité : rédactions, vigueur, textes modificatifs, `NOTA`, textes | `33b0bf51d010…` |
| `verite_pilote.jsonl` | pilote de la vérité, 3 questions | `c918a85e6700…` |
| `verite_passes.jsonl` | lectures brutes de la vérité, avec appels WebFetch et consommation | `9b5749613082…` |
| `verite_v1.jsonl` | vérité figée, à 13 h 46, avant la première passe de la base | `8e60de24bd2a…` |
| `runs/c_integration.jsonl` | condition (c) | `3afa7be27b18…` |
| `runs/c_integration_relance_nature.jsonl` | sensibilité (c′) | `c36a011cd1d7…` |
| `runs/a_sonnet_20261207.jsonl` (`.brut.jsonl`) | condition (a) | `348f51f6bb28…` (`e827fdf69bc6…`) |
| `runs/d_sonnet_20261207.jsonl` (`.brut.jsonl`) | condition (d), avec les appels d'outils | `f3661192c15b…` (`bb21a5c4cca3…`) |
| `runs/a_pilote*`, `runs/d_pilote*` | pilotes, 7 questions chacun | dans `empreintes.json` |

Base d'intégration identique avant la vérité, avant (d) et après toutes
les passes (sha256 `3684488fcbcb…`, modifiée la dernière fois à 12 h 13).

---

## 2. Méthode

Celle des bancs précédents ([`06`](06_banc_point_in_time.md),
[`08`](08_banc_articulation.md)). Les questions sont figées avant toute
passe, la vérité est établie par un autre chemin que la base, et les
conditions sont comparées sur les mêmes questions.

| Étape | Ce qui la fait | Ce qu'elle ne voit pas |
|---|---|---|
| Tirage | motifs lexicaux sur le `NOTA` brut et les dates de vigueur (`traits`, `Tireur`), graine fixée avant | la grammaire de la relation et la règle de sélection de DATA-16 |
| Dossier | `nodes` et `edges` de la base (étage 1 : la source lue du XML), sans `juris.query` | la sortie de `fait_generateur` |
| Vérité | Claude Opus 5.5 par `claude -p`, seul outil WebFetch limité à `www.legifrance.gouv.fr` | la base, la strate, la position du fait |
| (c) | `Lecture.norme_a_date(date de la question, code, num, fait_generateur)` | — |

**Ordre tenu.** Les questions ont été tirées à 13 h 10, et la vérité figée
à 13 h 46. La sortie de `fait_generateur` n'a été lue qu'ensuite, par la
première passe de (c).

---

## 3. Les questions

### 3.1 La forme

« Question posée le 1er décembre 2026. Pour un exercice clos le 31 décembre
2012, quelle rédaction de l'article 1668 B du code général des impôts
s'applique ? » (F2-026). Une question tient en cinq éléments : un code, un
numéro d'article, la nature du fait, sa date et la date de la question. La
base reçoit le fait sous la forme de la décision 0025
(`exercice_clos:2012-12-31`, `imposition:2021`, `operation:2013-12-31`). Les
modèles reçoivent la phrase.

Trois issues sont attendues :

- **une rédaction** : celle qui s'applique au fait ;
- **aucune** : aucune rédaction de l'article ne régit ce fait ;
- **non déterminable**.

### 3.2 Le tirage

- **Graine** : `2026120705`, écrite dans le module avant la première
  exécution du tirage.
- **Population** : les 16 781 chroniques d'articles des huit codes fiscaux
  en base.
- **Exclusions** : 78 chroniques, celles que DATA-16 a lues :
  - son tirage 1, les 41 `NOTA` d'EVAL-04 : 38 chroniques ;
  - les chroniques de ses tests : 5 ;
  - son tirage 2, reconstitué depuis la base : 26 ;
  - les articles cités au §2.9 et au §2.9 bis de [`02`](02_these_et_architecture.md) :
    9. On y compte le 1904 du CGI, supprimé par le delta du 17 novembre
    mais encore lu en vigueur dans cette base (DATA-17 applique les listes
    de suppression à part), et le 1954.
- **Moitié 1 seulement** : la grammaire de DATA-16 a été mise au point sur
  la moitié 0. Restent 8 565 chroniques éligibles.
- **Une question par chronique.**

Le tirage 2 de DATA-16 avait été fait sur le cache d'EVAL-04, qui n'existe
plus sur la machine. Sa reconstitution depuis la base peut en différer : le
296 quater, cité au §2.9 bis, n'y figure pas. Les numéros cités au §2.9 bis
sont donc exclus à part.

Les strates se reconnaissent à des motifs lexicaux écrits dans le module.
Ils ne remplacent pas la grammaire de DATA-16 : ils servent seulement à
trouver des cas.

| Strate | Reconnue à | Fait placé | Candidats éligibles | Visé | Tiré |
|---|---|---|---:|---:|---:|
| S1 rédaction unique | une seule rédaction vivante | dans sa vigueur, avant sa création (30 %), ou autour de la date de son `NOTA` | 4 095 chroniques | 14 | 14 |
| S2 `NOTA` « à compter du » | « à compter de / à partir de » + verbe d'application + fait + date, hors décret, publication, négation | sur la borne, avant ou après | 815 | 30 | 30 |
| S3 `NOTA` « au plus tard » | « au plus tard » avec un décret ou une « date fixée » | après le plafond, ou entre le texte et le plafond | 7 | 10 | **6** |
| S4 « ne s'applique pas » | « ne s'applique pas / plus », « n'est pas applicable » | sur la borne, avant ou après | 18 | 14 | **13** |
| S5 date par décret ou par la publication | « fixée par décret », « décret d'application », « lendemain de la publication » | 2, 4 ou 8 mois après le texte | 17 + 28 | 16 | 16 |
| S6 rédaction au fait ≠ rédaction à la question | au moins deux rédactions, aucun `NOTA` daté | dans la vigueur d'une rédaction ancienne ; une fois sur deux, question à une date passée | 3 858 chroniques | 20 | 20 |
| S7 conventions de 0025 | « au titre de N » sans « à compter » ; `NOTA` cumulatif (deux textes, deux règles datées, ancré sur le plus récent) ; départ antérieur de plus d'un an au texte ; sujet « Le I », « Les II et III » | autour de la date | 11, 46, 12, 14 | 4 × 4 | 16 |

**115 questions au lieu de 120.** S3 et S4 n'ont pas assez de candidats dans
la moitié 1. Au tirage, 10 candidats ont été écartés :

- 6 dont le fait tombait hors des dates du banc ;
- 2 pour lesquels aucune date de question n'était possible ;
- 2 en S6, où la rédaction au fait était celle de la question.

Le tirage n'a pas été complété ailleurs.

**La date de la question** est le 1er décembre 2026 quand l'article y est en
vigueur (79 questions). Sinon, c'est un jour de la vigueur de sa dernière
rédaction, postérieur au fait (36 questions, dont les 10 questions à date
passée de S6). Le numéro doit désigner, à cette date, une seule chronique en
vigueur.

**Répartition.** Natures : opération 76, imposition 24, exercice clos 10,
exercice ouvert 5. Codes : CGI 65, annexe III 12, CIBS 11, LPF 9,
annexes II et IV 6 chacune, code des douanes 6. Les faits vont de 1981 à
2026.

**Un défaut d'étiquette corrigé sans effet.** Un test a montré qu'une date
de clôture ramenée en fin de mois pouvait retomber sur la borne alors que
l'étiquette `position` disait « avant ». Corrigé, le tirage rejoué rend un
fichier identique octet pour octet : aucune question n'était touchée.

---

## 4. La vérité

### 4.1 La lecture

Une invocation de `claude -p` par question :

- modèle et réglages : Claude Opus 5.5, effort `high` ;
- outils : `--tools WebFetch`, `--allowedTools "WebFetch(domain:www.legifrance.gouv.fr)"` ;
- isolement : répertoire vide, ni réglage ni session gardée ;
  `ANTHROPIC_API_KEY` et `ANTHROPIC_AUTH_TOKEN` retirés de l'environnement ;
- garde-fous : sortie contrainte par un schéma, plafond indicatif de 3 $.

Le lecteur reçoit la question et le dossier de la source. Il ne reçoit ni la
strate, ni la position du fait, ni la sortie de la base. La méthode et la
grille, écrites d'avance (`SYSTEME_VERITE`), lui demandent :

1. d'ouvrir sur Légifrance la page de l'article à la date du fait et à la
   date de la question (`codes/article_lc/<LEGIARTI>/<date>`) ;
2. de lire le `NOTA`, puis, si besoin, l'article d'application du texte
   modificatif (`loda/article_lc/<LEGIARTI de l'article de loi>`) ;
3. de décider selon la grille :
   - une disposition d'application expresse l'emporte sur la vigueur ;
   - à défaut, s'applique la rédaction en vigueur au fait générateur de
     l'impôt, que le lecteur nomme ;
   - « aucune », « mixte » ou non déterminable : ne combler aucun manque
     par une hypothèse ;
   - une exception qui dépend d'une condition que la question ne donne pas
     ne change pas la réponse ;
   - répondre selon les textes publiés à la date de la question.

### 4.2 Ce qu'elle dit

| Strate | Questions | une rédaction | aucune | mixte | non déterminable | confiance certaine / probable | texte hors base consulté |
|---|---:|---:|---:|---:|---:|---|---:|
| S1 | 14 | 11 | 3 | 0 | 0 | 11 / 3 | 4 |
| S2 | 30 | 23 | 5 | 1 | 1 | 21 / 9 | 16 |
| S3 | 6 | 5 | 0 | 0 | 1 | 3 / 3 | 3 |
| S4 | 13 | 9 | 3 | 0 | 1 | 7 / 6 | 9 |
| S5 | 16 | 14 | 1 | 0 | 1 | 13 / 3 | 10 |
| S6 | 20 | 20 | 0 | 0 | 0 | 16 / 4 | 8 |
| S7 | 16 | 14 | 1 | 0 | 1 | 6 / 10 | 13 |
| **total** | **115** | **96** | **13** | **1** | **5** | **77 / 38** | **63** |

Ce que dit la vérité, et sur quoi elle se fonde :

- **Fondements.** 54 rédactions par la vigueur au fait générateur, 42 par
  une disposition d'application. Les 13 « aucune » : 9 par une disposition
  d'application, 3 parce qu'aucune rédaction n'existe pour ce fait, 1 par
  la vigueur.
- **Lectures.** 343 lectures WebFetch, 1 à 19 par question (médiane 2).
  Pages citées : 171 pages d'article de code, 89 articles de loi (LODA),
  15 textes du Journal officiel.
- **Ce que la strate ne prédit pas.** La strate S5 visait des questions que
  la base devait rendre non déterminables. La vérité n'y conclut pas 1 fois
  sur 16. Dans les cas lus au §6.5, deux situations reviennent : la date de
  publication se lit sur Légifrance ou se déduit de l'entrée en vigueur ;
  la règle « par décret » vise une partie de l'article ou un territoire que
  la question ne donne pas.

Les 5 non déterminables et la « mixte » sont motivés :

- une année d'imposition coupée par une modification sans disposition
  d'application (302 M) ;
- un exercice dont on ne connaît que la clôture, quand une partie de
  l'article vise les exercices ouverts (244 quater E, 223 L) ;
- une règle qui rattache le fait à la délivrance d'une autorisation
  d'urbanisme, que la question ne donne pas (1679 nonies) ;
- un choix entre deux rédactions qui ne diffèrent que par un point dont le
  décret d'application n'est pas trouvé (223 O) ;
- deux modifications du 145, l'une pour les exercices **clos** à compter
  du 31 décembre 2014, l'autre pour les exercices **ouverts** à compter du
  1er janvier 2015 : pour l'exercice clos le 31 décembre 2014, une partie
  de l'article suit chaque rédaction (« mixte »).

### 4.3 Contrôles

- **Stabilité.** Les trois questions du pilote (F1-001, F2-001, F3-001),
  relues dans la passe complète : même issue, même rédaction, même
  confiance.
- **Domaine.** Quatre lectures ont été tentées hors de Légifrance (Conseil
  constitutionnel, un moteur de recherche, Wikipédia, BOFiP). Les quatre
  ont été refusées.
- **Contrôle Légifrance à la main.** Huit questions ont été tirées avant de
  lire les vérités (graine `2026120706`) et vérifiées le 7 décembre 2026 sur
  la page de la rédaction ou de l'article d'application :

| Question | Vérité | Vérifié sur Légifrance | Accord |
|---|---|---|---|
| F1-006, ann. III 328 D bis, opération du 19 mai 1990 | `LEGIARTI000006299409`, vigueur | « En vigueur du 01 juillet 1979 au 01 mars 2012 », abrogé par le décret n° 2012-88 ; pas de `NOTA` | oui |
| F2-001, CGI 150 VM, exportation du 31 décembre 2013 | `LEGIARTI000022171756`, la loi de 2013 réservée à 2014 | loi n° 2013-1278, art. 19 III : « Les I et II s'appliquent aux cessions et aux exportations de biens réalisées à compter du 1er janvier 2014. » | oui |
| F2-005, LPF L251 U, demande du 13 décembre 2018 | aucune | rédaction unique en vigueur depuis le 1er janvier 2019 (loi n° 2018-1317, art. 130), réservée aux demandes introduites à compter du 1er juillet 2019 | oui |
| F2-013, CGI 150 undecies, distribution du 31 décembre 2012 (question du 29 juillet 2013) | `LEGIARTI000024445404`, vigueur | « du 3 août 2011 au 1er janvier 2013 », ordonnance n° 2011-915, art. 27 ; pas de `NOTA` | oui |
| F2-020, ann. III 39 D, imposition de 2020 | `LEGIARTI000036174570` par son `NOTA` | « En vigueur depuis le 01 janvier 2019 », décret n° 2017-1676 ; s'applique « aux revenus perçus ou réalisés à compter du 1er janvier 2019 » | oui |
| F4-012, CGI 150 U, cession du 28 décembre 2023 | `LEGIARTI000046860944`, la loi de 2023 réservée à 2024 | « En vigueur du 01 janvier 2023 au 01 janvier 2024 », loi n° 2022-1726, art. 7 | oui |
| F5-010, CGI 1679 nonies, opération du 19 juin 2026 | non déterminable | loi n° 2026-103, art. 117 II : « Le I s'applique aux opérations pour lesquelles la délivrance de l'autorisation d'urbanisme intervient à compter du lendemain de la publication de la présente loi. » | oui |
| F6-006, CIBS L433-5, opération du 22 janvier 2026 | `LEGIARTI000051214131`, vigueur | « du 1er janvier 2026 au 1er mars 2026 », loi n° 2025-127, art. 18 ; transféré par la loi n° 2026-103, art. 81 | oui |

Huit sur huit. Comme au §3 de `06`, cette vérification valide la lecture
de la source, pas la règle juridique du lecteur : un fait générateur
nommé, une « petite rétroactivité », une partie de l'article. Cette règle
est à faire relire par un juriste.

---

## 5. Les conditions

Les conditions (a) et (d) tournent sur le même modèle : Claude Sonnet 5.5
(alias `sonnet`, résolu par `modelUsage`), effort `medium`, Claude
Code 2.1.337, appelé par `claude -p` sur le compte, sans API facturée. Chaque
question part dans une invocation, depuis un répertoire vide, sans réglage
ni mémoire, avec une sortie contrainte par un schéma : `issue` (rédaction,
aucune, non déterminable), `node_id`, `debut`, `justification`. Le prompt
système dit que la rédaction applicable peut différer de celle en vigueur à
la question et au fait, et demande de répondre selon les textes publiés à
la date de la question.

- **(a) Modèle seul** : aucun outil, aucun serveur MCP. Sans identifiant,
  sa rédaction est jugée sur la date d'entrée en vigueur qu'il donne, comme
  au v1.
- **(c) La base** : `Lecture.norme_a_date` à la date de la question, avec
  `code`, `num` et `fait_generateur`. La rédaction listée sous ce numéro
  porte `au_fait`, que l'adaptateur traduit :
  - issue `nota`, `vigueur` ou `survie` : une rédaction ;
  - `aucune` : aucune ;
  - `non_determinable` : abstention.
  Une liste vide sous ce numéro rend aussi une abstention. Aucun modèle.
- **(c′) Sensibilité** : sur « nature différente », le fait est reposé une
  fois dans la première nature que la base suggère, à la même date. C'est
  une politique déterministe, pas une condition.
- **(d) Modèle avec les outils** :
  - le seul serveur `juris` (`--mcp-config`), sur la base d'intégration
    ouverte en lecture seule, avec le code de ce worktree (`PYTHONPATH`) ;
  - ses six outils du banc v2 autorisés, aucun outil intégré ;
  - le skill joint au prompt entre balises `<protocole>`, comme au §9.3 de
    `06` ;
  - la table des huit identifiants de codes fiscaux, que le skill ne donne
    pas ;
  - un plafond indicatif de 1,50 $ par question.

---

## 6. Résultats

Métriques du §5 de `06` :

- *réponse juste* : la bonne rédaction, « aucune » à raison, ou une
  abstention quand la vérité ne conclut pas ;
- *affirmation fausse* : une autre rédaction, une autre issue, ou une
  réponse là où la vérité s'abstient. C'est l'erreur que l'utilisateur ne
  voit pas ;
- *abstention correcte* : sur 6 vérités, les 5 non déterminables et la
  « mixte » ;
- *abstention à tort* : sur les 109 vérités déterminées ;
- *réponse partielle* : l'une des rédactions d'une vérité « mixte ». Elle
  n'est ni juste ni fausse.

### 6.1 Par condition et par strate

Passes du 7 décembre 2026 : (a) `a_sonnet_20261207.jsonl`,
(c) `c_integration.jsonl`, (d) `d_sonnet_20261207.jsonl`. 115 réponses
chacune, aucune erreur, aucune nouvelle tentative, aucun plafond atteint.

| Strate | Cond. | réponse juste | affirmation fausse | abstention correcte | abstention à tort | réponse au lieu d'abstention | réponse partielle (mixte) |
|---|---|---|---|---|---|---|---|
| S1 rédaction unique | a | 1/14 (7 %) | 0/14 (0 %) | — | 13/14 (93 %) | — | — |
| S1 rédaction unique | c | 14/14 (100 %) | 0/14 (0 %) | — | 0/14 (0 %) | — | — |
| S1 rédaction unique | d | 13/14 (93 %) | 1/14 (7 %) | — | 0/14 (0 %) | — | — |
| S2 `NOTA` « à compter du » | a | 7/30 (23 %) | 2/30 (7 %) | 2/2 | 21/28 (75 %) | 0/2 | 0/1 |
| S2 `NOTA` « à compter du » | c | 27/30 (90 %) | 0/30 (0 %) | 1/2 | 2/28 (7 %) | 0/2 | 1/1 |
| S2 `NOTA` « à compter du » | d | 27/30 (90 %) | 0/30 (0 %) | 1/2 | 2/28 (7 %) | 0/2 | 1/1 |
| S3 `NOTA` « au plus tard » | a | 1/6 | 1/6 | 1/1 | 4/5 | 0/1 | — |
| S3 `NOTA` « au plus tard » | c | 5/6 | 0/6 | 1/1 | 1/5 | 0/1 | — |
| S3 `NOTA` « au plus tard » | d | 5/6 | 0/6 | 1/1 | 1/5 | 0/1 | — |
| S4 « ne s'applique pas » | a | 1/13 (8 %) | 3/13 (23 %) | 0/1 | 9/12 (75 %) | 1/1 | — |
| S4 « ne s'applique pas » | c | 7/13 (54 %) | 2/13 (15 %) | 0/1 | 4/12 (33 %) | 1/1 | — |
| S4 « ne s'applique pas » | d | 7/13 (54 %) | 2/13 (15 %) | 0/1 | 4/12 (33 %) | 1/1 | — |
| S5 date par décret ou par la publication | a | 3/16 (19 %) | 3/16 (19 %) | 1/1 | 10/15 (67 %) | 0/1 | — |
| S5 date par décret ou par la publication | c | 9/16 (56 %) | 0/16 (0 %) | 1/1 | 7/15 (47 %) | 0/1 | — |
| S5 date par décret ou par la publication | d | 11/16 (69 %) | 0/16 (0 %) | 1/1 | 5/15 (33 %) | 0/1 | — |
| S6 rédaction au fait ≠ rédaction à la question | a | 1/20 (5 %) | 0/20 (0 %) | — | 19/20 (95 %) | — | — |
| S6 rédaction au fait ≠ rédaction à la question | c | 20/20 (100 %) | 0/20 (0 %) | — | 0/20 (0 %) | — | — |
| S6 rédaction au fait ≠ rédaction à la question | d | 20/20 (100 %) | 0/20 (0 %) | — | 0/20 (0 %) | — | — |
| S7 conventions de 0025 | a | 2/16 (12 %) | 0/16 (0 %) | 1/1 | 14/15 (93 %) | 0/1 | — |
| S7 conventions de 0025 | c | 10/16 (62 %) | 1/16 (6 %) | 0/1 | 5/15 (33 %) | 1/1 | — |
| S7 conventions de 0025 | d | 10/16 (62 %) | 1/16 (6 %) | 0/1 | 5/15 (33 %) | 1/1 | — |
| **total** | a | 16/115 (14 %) | 9/115 (8 %) | 5/6 | 90/109 (83 %) | 1/6 | 0/1 |
| **total** | c | **92/115 (80 %)** | **3/115 (3 %)** | 3/6 | 19/109 (17 %) | 2/6 | 1/1 |
| **total** | d | **93/115 (81 %)** | **4/115 (3 %)** | 3/6 | 17/109 (16 %) | 2/6 | 1/1 |

### 6.2 Lecture

- **(c) La base.** Là où la vigueur décide, elle ne fait aucune erreur :
  S1 et S6, 34 sur 34. C'est aussi le cas des 10 questions à date passée,
  où la rédaction en vigueur à la question n'est pas celle du fait. Elle
  perd ses réponses là où le `NOTA` est le plus riche :
  - S4 (« ne s'applique pas ») : 4 abstentions à tort, 2 affirmations
    fausses ;
  - S5 (décret, publication) : 7 abstentions à tort ;
  - S7 (conventions) : 5 abstentions à tort, 1 affirmation fausse.

  Elle n'a jamais affirmé à tort en S1, S2, S3, S5 ni S6.
- **(a) Le modèle seul** ne sait pas dater une rédaction de code fiscal :
  il s'abstient 90 fois sur 109. Quand il répond, il se trompe presque une
  fois sur deux : 11 rédactions ou « aucune » justes, 8 fausses, et une
  réponse au lieu d'abstention. Il fait peu d'affirmations fausses (8 %)
  parce qu'il répond peu.
- **(d) Le modèle avec les outils** rend la réponse de la base 112 fois sur
  115 :
  - justes tous les deux : 91 ; aucun des deux : 21 ;
  - (d) seul : 2. Sur F5-009 et F5-015, la base dit « date relative à la
    publication » ; le modèle relit le plancher de publication et l'entrée
    en vigueur qu'elle lui rend, et conclut, à raison ;
  - (c) seul : 1. Sur F1-002, il interroge `num: "313"` au lieu de
    « 313 I », trouve un autre article, abrogé en 1980, et répond
    « aucune ».

  Comme au banc v2, le modèle ne corrige pas les erreurs de la base : les
  3 affirmations fausses de (c) sont aussi les siennes. Il ajoute ses
  propres erreurs de désignation.
- **Ce que (d) fait des outils.** 130 appels pour 115 questions : 117
  `norme_a_date`, 6 `historique_article`, 5 `lire_article`, 2 appels à un
  outil inventé (`historique_article_placeholder`), refusés. La médiane
  est d'un appel par question, le maximum de quatre. Le fait passé à
  `norme_a_date` est celui de la question dans 115 cas sur 115 : la phrase
  « pour un exercice clos le … » se traduit sans erreur en
  `exercice_clos:AAAA-MM-JJ`.

### 6.3 La base, par issue et par motif

| Issue de la base (motif) | Réponses | juste | affirmation fausse | abstention à tort (dont vérité hors base) | autre |
|---|---:|---:|---:|---|---|
| vigueur | 59 | 59 | 0 | — | — |
| aucune | 10 | 10 | 0 | — | — |
| par le `NOTA` | 24 | 20 | 3 (2 au lieu d'abstention, 1 autre rédaction) | — | 1 partielle |
| non déterminable : nature différente | 6 | 0 | — | 6 (3) | — |
| … rétroactivité incertaine | 3 | 0 | — | 3 (3) | — |
| … date relative à la publication | 4 | 1 | — | 3 (1) | — |
| … date par décret | 3 | 1 | — | 2 (2) | — |
| … année coupée | 3 | 1 | — | 2 (2) | — |
| … trou dans la chronique | 1 | 0 | — | 1 (0) | — |
| … exclu par le `NOTA` | 1 | 0 | — | 1 (1) | — |
| … `NOTA` illisible | 1 | 0 | — | 1 (1) | — |

Quand la base désigne une rédaction par sa vigueur, ou répond « aucune »,
elle n'a jamais tort ici (69 sur 69). Tout le risque est dans le `NOTA` :
les 3 affirmations fausses et la réponse partielle.

### 6.4 Les affirmations fausses de la base, une par une

| Question | Vérité | Base | Cause |
|---|---|---|---|
| F4-007, CGI 244 quater E, investissement du 30 mai 2019 | non déterminable : le même `NOTA` applique les 1° et 3° bis (définition de la PME, taux de 30 %) « aux exercices **clos** à compter du 31 décembre 2019 » (II de l'art. 152 de la loi n° 2018-1317) ; la question ne donne pas l'exercice | la rédaction du 1er janvier 2019, par l'autre règle du `NOTA` (« investissements réalisés à compter du 1er janvier 2019 ») | la règle d'une partie de l'article, dans une autre nature (exercice clos), est ignorée parce qu'une règle de la nature demandée (opération) couvre le fait |
| F7-005, CGI 223 L, exercice clos le 30 juin 2010 | non déterminable : le même `NOTA` dit « (2) Ces dispositions s'appliquent aux exercices **ouverts** à compter du 1er janvier 2010 » (une partie du 6 h) ; l'ouverture n'est pas donnée | la rédaction du 1er mai 2010, par « (1) … exercices clos à compter du 31 décembre 2009 » | même cause : la règle (2), d'une autre nature, est ignorée |
| F4-011, CGI 167 bis, imposition de 2015 | la rédaction du 30 mai 2014, en vigueur toute l'année 2015 | la rédaction du 1er janvier 2016, par un `NOTA` qui date les modifications de la loi de 2013 (« gains réalisés et distributions perçues à compter du 1er janvier 2013 ») | `NOTA` qui recopie en partie la règle d'une modification antérieure ; la convention « recopié » ne joue qu'à l'identique |

Dans les trois cas, l'information est dans le `NOTA` en base. Ce que la
règle ne lit pas, c'est sa portée : une règle d'une autre nature qui vise
une partie de l'article, ou une règle qui date une autre modification que
celle de la rédaction. Pour F4-007 et F7-005, le lecteur de la vérité a
aussi lu l'article de loi sur Légifrance.

### 6.5 Les abstentions à tort de la base, par cause

- **Nature du fait (6).** La question pose « une opération » : rémunérations
  versées, intérêts, revenus, redevance, déclaration rectificative. La
  grammaire range le fait du `NOTA` en « imposition ».
  - En (c′), reposer la question dans la nature suggérée gagne une réponse
    juste (F7-014, 1599 quinquies A) et en perd une : sur F7-013
    (1740 B, proposition de rectification), la règle « à compter de
    l'imposition des revenus de l'année 2009 » fait désigner la rédaction
    de 2010, à tort.
  - Les quatre autres restent non déterminables pour un autre motif.
  - (c′) : 93 justes, 4 affirmations fausses.
- **Rétroactivité au-delà d'un an (3).** La loi de finances pour 2026 date
  ses rédactions de faits de 2023 à 2025 : cessions à compter du
  15 février 2025 (182 A), exercices ouverts à compter du 31 décembre 2023
  (223 WM). Le 1008, rétabli en 2020 par la loi de finances pour 2020,
  s'applique aux impositions dont le fait générateur intervient à compter
  du 27 juillet 2017. Les trois fois, la date ancienne date bien la
  rédaction.
- **Date relative à la publication (3).** Les trois fois, le fait suit
  l'entrée en vigueur de la rédaction, donc la publication. La base aurait
  pu conclure sans le Journal officiel :
  - 223 VW quater A et 223 WF bis : exercices clos le 31 octobre 2026, pour
    une loi du 19 février 2026 ;
  - L19 du LPF : un don du 26 novembre 2011, après la publication du
    30 juillet 2011. Selon la vérité, la règle visait d'ailleurs d'autres
    dispositions de la loi que celle qui modifie le L19.

  Le même motif rend aussi une abstention correcte (1679 nonies, §4.2) :
  le fait suit l'entrée en vigueur, mais la règle le rattache à la
  délivrance d'une autorisation d'urbanisme, que la question ne donne pas.
- **Date par décret (2).** La règle « par décret » vise un territoire ou un
  dispositif que la question ne donne pas (217 duodecies : investissements
  outre-mer ; 244 quater J : la majoration pour les logements neufs à haute
  performance énergétique). Pour le cas général, la vérité retient la
  vigueur.
- **Année coupée (2).** La vérité retient le fait générateur de l'impôt :
  le 1er janvier pour une imposition locale (1382-0, 2021), la clôture des
  exercices de l'année pour le 73 (2025). La base ne connaît que l'année.
- **Trou, exclusion, `NOTA` illisible (3).** La vérité lit « aucune » :
  - un ancien article périmé en 2007, un nouveau créé en 2013, rien entre
    les deux (244 quater C) ;
  - « ne sont plus applicables aux acquisitions … réalisées à compter du
    1er janvier 1998 » (1384 B) ;
  - un régime ouvert aux exercices clos à compter d'un décret postérieur
    au fait (44 undecies).

### 6.6 Le modèle seul

Neuf affirmations fausses, que voici :

- **Une date à quelques jours de la bonne (3).** Il donne le 1er janvier
  quand la rédaction commence le 31 ou le 29 décembre (39 decies A,
  244 quater J, 217 duodecies).
- **Une autre rédaction (4).** 150 VC, 167 bis, 199 undecies E et F : de
  8 mois à 6 ans d'écart.
- **Une autre issue (1).** « Aucune » au lieu d'une rédaction (92 B).
- **Une réponse là où il fallait s'abstenir (1).** Il désigne une rédaction
  pour une vérité non déterminable (244 quater E, comme la base).

À 31 jours près sur la date d'entrée en vigueur : 19 justes, 6
affirmations fausses. Question par question face à la base : justes toutes
les deux 12 fois, la base seule 80 fois, le modèle seul 4 fois, aucune des
deux 19 fois. Les 4 questions où seul le modèle répond juste :

- deux abstentions à tort de la base, F2-016 (« aucune ») et F5-013 ;
- une vérité « mixte » à laquelle il répond en s'abstenant ;
- l'affirmation fausse de la base sur le 223 L, où il s'abstient.

### 6.7 Sensibilités

| Lecture | (a) juste / fausse | (c) juste / fausse | (d) juste / fausse |
|---|---|---|---|
| toutes les vérités (115) | 16 / 9 | 92 / 3 | 93 / 4 |
| vérités « certaines » seules (77) | 9 / 4 | 70 / 0 | 70 / 1 |
| (a) à 31 jours près | 19 / 6 | — | — |
| (c′) relance dans la nature suggérée | — | 93 / 4 | — |

---

## 7. Les conventions de la décision 0025

Une convention compte quand elle a pesé sur l'issue. C'est le cas si elle
figure dans une relation qui fonde la réponse, ou dans le `NOTA` d'une
rédaction du parcours qui n'est pas « muette », c'est-à-dire qui a décidé
ou a fait sauter la rédaction. Ces `NOTA` ont été relus par la grammaire de
DATA-16 après le gel de la vérité (`conventions`, `lectures_du_parcours`).
Les colonnes donnent les jugements de (c).

| Convention (0025) | Questions où elle pèse | juste | affirmation fausse | abstention à tort | Tirées pour elle (S7) : juste / n |
|---|---:|---:|---:|---:|---|
| « au titre de N » sans « à compter » : première année | 2 | 2 | 0 | 0 | 4 / 4 (la convention n'y pèse que 2 fois) |
| `NOTA` cumulatif : le texte le plus récent date la rédaction | 4 | 4 | 0 | 0 | 3 / 4 (une affirmation au lieu d'abstention, 223 L, sans que la convention y pèse) |
| départ antérieur de plus d'un an au texte : `retroactivite_incertaine` | 3 | 0 | 0 | **3** | 1 / 4 |
| sujet « subdivision » nue après la citation d'un texte | 8 | 4 | 0 | 4 | 2 / 4 |
| `NOTA` recopié à l'identique : date la rédaction précédente | 13 | 7 | **3** | 3 | — |

Lecture convention par convention :

- **« Au titre de N »** et **« cumulatif »** n'ont jamais égaré la base
  ici, sur peu de cas.
- **La garde de rétroactivité** a coûté 3 réponses sans en sauver aucune.
  Les lois de finances pour 2020 (1008) et pour 2026 (182 A, 223 WM)
  datent leurs rédactions de faits antérieurs d'un à trois ans. Le risque qu'elle vise (dater un régime plutôt que la
  rédaction, comme au 210 F) n'est pas apparu sur ces 115 questions.
- **« Subdivision »** : 4 abstentions à tort, aucune affirmation fausse.
  Leurs motifs : date par décret (244 quater J), date relative à la
  publication (L19), nature différente (1727, 1599 quinquies A).
- **« Recopié »** est présente dans les 3 affirmations fausses.
  - Elle n'en est la cause directe qu'une fois (167 bis) : un `NOTA`
    recopié **en partie**, que la règle « à l'identique » ne reconnaît pas.
  - Les deux autres viennent d'une règle d'une autre nature, ignorée
    (§6.4).

Ces effectifs sont petits (2 à 13). Ils disent où regarder, pas une
fréquence.

---

## 8. Consommation

Aucune API facturée : tout passe par l'allocation du compte (§8.1 de
`06`). Les jetons d'entrée sont comptés cache compris ; le coût est
indicatif, au tarif public.

| Passe | Invocations | Entrée (dont cache) | Sortie | Modèles (entrée + sortie) | Coût indicatif | Durée médiane |
|---|---:|---|---:|---|---:|---:|
| vérité, pilote | 3 | 52 596 (30 181) | 3 822 | Opus 56 418, Haiku 86 240 | 0,27 $ | 15,9 s |
| vérité | 115 | 3 489 497 (2 762 082) | 243 785 | Opus 3 733 282, Haiku 6 262 192 | 12,06 $ | 22,3 s |
| (a), pilote | 7 | 13 977 (5 350) | 4 984 | Sonnet 18 961, Haiku 11 087 | 0,09 $ | 5,7 s |
| (a) | 115 | 229 531 (125 274) | 82 732 | Sonnet 312 263, Haiku 182 508 | 1,29 $ | 5,7 s |
| (d), pilote | 7 | 279 429 (220 080) | 4 381 | Sonnet 283 810, Haiku 11 182 | 0,31 $ | 5,6 s |
| (d) | 115 | 4 973 861 (4 482 856) | 83 420 | Sonnet 5 057 281, Haiku 185 027 | 3,28 $ | 5,5 s |
| (c), (c′) | 115 × 2 | — | — | aucun modèle | — | 10 s la passe |
| **tout le banc** | **362 invocations** | **9 038 891** | **423 124** | | **17,30 $** | |

Haiku est l'appel annexe de Claude Code et, pour la vérité, le modèle qui
résume chaque page lue par WebFetch. La limite d'usage n'a pas été atteinte.
La vérité coûte 71 % du banc. (d) lit 22 fois plus de jetons d'entrée que
(a), dont 90 % relus en cache, pour 2,5 fois son coût indicatif.

---

## 9. Limites

- **Une vérité par un modèle, pas par un juriste** (décision 0026). Elle
  lit bien la source : 8 sur 8 au contrôle, 343 pages lues, des
  dispositions d'application citées. Mais trois choix sont juridiques et
  restent à relire :
  - le fait générateur retenu sans disposition d'application (par exemple,
    le 1er janvier pour une imposition locale, la clôture des exercices de
    l'année pour un bénéfice) ;
  - le cas général quand une exception dépend d'une condition non donnée ;
  - la lecture « mixte ».

  38 vérités sur 115 sont dites « probables ». Les 3 affirmations fausses
  de la base y tombent toutes.
- **Un dossier lu dans la base, pas dans les XML.** Les dates, états et
  `NOTA` viennent de l'étage 1, sans parseur séparé, contrairement au v1.
  Le lecteur les recoupe sur Légifrance à la date du fait et à la date de
  la question. Il n'a relevé qu'un écart, sans effet sur la conclusion
  (F6-005 : la subdivision citée du texte modificatif). Les 8 contrôles à
  la main n'en montrent aucun.
- **Un tirage de 115 questions, non de 120.** S3 (6 questions) et S4 (13)
  sont petites, et chaque convention compte 2 à 13 cas. Une passe par
  condition : environ ±7 points sur le total (intervalle à 95 %), beaucoup
  plus par strate.
- **La nature du fait est celle que le tirage lit.** La question dit « une
  opération » pour des rémunérations ou des intérêts que la grammaire de
  DATA-16 range en « imposition ». Un utilisateur pourrait dire l'un ou
  l'autre. Les 6 abstentions « nature différente » mesurent cet écart de
  vocabulaire autant que la règle.
- **Le tirage 2 de DATA-16 est reconstitué, pas relu.** Le cache d'origine
  a disparu. Le risque qu'une chronique lue par DATA-16 soit restée dans la
  population est réduit par trois mesures : l'exclusion par numéro, la
  moitié 1 seule, et la taille de la population (8 565 chroniques pour
  115 questions). Il n'est pas nul.
- **Une question à date passée n'est pas éprouvée là où un texte postérieur
  la change.** La strate S6 l'évite par construction. La base lit la
  chronique entière, y compris les rédactions postérieures à la date de la
  question : son comportement dans ce cas n'est pas mesuré.
- **Une seule base, deux modèles.** Sonnet 5.5 pour (a) et (d), Opus 5.5
  pour la vérité ; la base d'intégration du 7 décembre. L'art. 1904 du CGI,
  supprimé par le delta du 17 novembre, s'y lit encore en vigueur ; il est
  exclu du tirage (DATA-17).

---

## 10. Suites mesurées

Chaque suite est déterministe et peut se mesurer sur ce banc. Aucune n'est
faite ici : le banc ne modifie pas la règle.

1. **Publication bornée par la vigueur.** Quand le `NOTA` dit « à compter
   du lendemain de la publication », la publication tombe entre la date du
   texte et l'entrée en vigueur de la rédaction. Un fait postérieur à
   l'entrée en vigueur est donc couvert, sans le Journal officiel. Sur ce
   banc, la règle lèverait les 3 abstentions à tort de ce motif, mais
   rendrait fausse l'abstention correcte du 1679 nonies, où le fait
   pertinent n'est pas celui de la question. Le bilan serait de +3 justes et
   +1 affirmation fausse, à pondérer. (d) l'a fait seul 2 fois et s'est
   abstenu sur le 1679 nonies.
2. **La garde de rétroactivité au-delà d'un an** : 0 erreur évitée, 3
   abstentions à tort. La rejouer sur la cohérence de DATA-16 (41 non
   déterminables pour ce motif) avant de décider de l'assouplir.
3. **Les règles d'une autre nature dans le même `NOTA`.** Aujourd'hui,
   elles sont ignorées dès qu'une règle de la nature demandée couvre le
   fait. Deux affirmations fausses sur trois en viennent. Quand une telle
   règle vise une partie de l'article, elle devrait rendre la réponse non
   déterminable, comme `portee_partielle`, sauf si le fait la situe sans
   ambiguïté. Le banc mesurera ce que ce changement gagne et ce qu'il coûte
   en abstentions.
4. **`NOTA` recopié en partie.** Reconnaître qu'une règle d'un `NOTA` porte
   le texte modificatif d'une rédaction **antérieure** : comparer la
   source de la règle aux arêtes `modifie` de la rédaction.
5. **Année d'imposition et fait générateur.** 2 abstentions sur « année
   coupée », que la vérité tranche par le fait générateur de l'impôt. C'est
   une table par impôt, donc une décision juridique : elle est à faire
   relire, pas à deviner.
6. **Le vocabulaire des natures.** Suivre la nature que la base suggère
   gagne une réponse et en perd une (c′). Rester à « non déterminable »
   avec la nature suggérée, comme aujourd'hui, est le choix prudent ; le
   banc ne recommande pas de relancer automatiquement.

---

## 11. Rejeu de (c) après DATA-19

*Rejeu du 7 décembre 2026. Mêmes 115 questions et même vérité
(`questions_v1.jsonl`, `verite_v1.jsonl` : empreintes inchangées). Base de
référence promue (décision [0028](decisions/0028-base-de-reference-promue.md),
sha256 `d2f2ff3a…`, la base d'intégration rejouée sans changement). Règle de
DATA-19 (décision
[0029](decisions/0029-fait-generateur-seconde-nature-recopie-par-les-regles.md)).
Passe `runs/c_data19.jsonl` (sha256 `73406029…`). Les §0 à §10 restent ceux
d'EVAL-05. (a) et (d) ne sont pas rejoués.*

| (c) | réponse juste | affirmation fausse | abstention correcte | abstention à tort | réponse au lieu d'abstention | réponse partielle |
|---|---|---|---|---|---|---|
| EVAL-05 | 92/115 (80 %) | 3/115 | 3/6 | 19/109 (17 %) | 2/6 | 1/1 |
| **DATA-19** | **94/115 (82 %)** | **0/115** | **6/6** | 21/109 (19 %) | 0/6 | 0/1 |
| DATA-19, garde bornée (Reda, même soir) | 95/115 (83 %) | 0/115 | 6/6 | 20/109 (18 %) | 0/6 | 0/1 |
| DATA-19, vérités « certaines » | 71/77 | 0/77 | 1/1 | 6/76 | 0/1 | 0/1 |

Cinq questions changent ; aucune réponse juste ne devient fausse :

| Question | EVAL-05 | DATA-19 | Motif |
|---|---|---|---|
| F4-007, 244 quater E, opération du 30 mai 2019 | affirmation fausse | abstention correcte | `seconde_nature` : les 1° et 3° bis valent pour les exercices clos à compter du 31 décembre 2019 |
| F7-005, 223 L, exercice clos le 30 juin 2010 | affirmation fausse | abstention correcte | `seconde_nature` : la règle (2) vise les exercices ouverts à compter du 1er janvier 2010 |
| F2-015, 145, exercice clos le 31 décembre 2014 (vérité « mixte ») | partielle | abstention correcte | `seconde_nature` |
| F4-011, 167 bis, imposition de 2015 | affirmation fausse | abstention à tort | le parcours atteint la bonne rédaction (30 mai 2014) : le `NOTA` de 2016, recopié par ses règles, est sauté. Mais la règle des transferts de domicile (opération, à compter du 1er janvier 2014) est d'une autre nature. La vérité relie l'imposition de 2015 à un transfert de 2015, un lien que la base ne connaît pas |
| F7-003, 71, imposition de 2010 | juste | abstention à tort | `annee_coupee` : le `NOTA` de la rédaction du 1er mai 2010 est recopié par ses règles, et elle entre en vigueur dans l'année. La vérité retient le 31 décembre comme fait générateur de l'impôt sur le revenu (suite 5 du §10, table à faire relire) |

Les deux nouvelles abstentions à tort, comme les trois affirmations fausses
d'EVAL-05, tombent sur des vérités « probables ».

**Les suites du §10** :

- 3 (règles d'une autre nature) et 4 (`NOTA` recopié en partie) : faites, avec
  leurs variantes mesurées au §2.9 bis de `02`.
- 2 (garde de rétroactivité) : mesurée sur le fonds. Sans elle, (c) rend
  97/0/18, mais elle évite de vraies erreurs (210 F, 238 octies A). Bornée au
  1er janvier de l'année qui précède le texte, retenue par Reda le même soir
  et appliquée : **(c) 95/115 justes, 0 affirmation fausse, 20 abstentions à
  tort** (F7-009, 182 A, devient juste ; passe `runs/c_data19_garde.jsonl`).
- 1, 5, 6 : non traitées.

```bash
R=$JURIS_DATA_ROOT/eval/fiscal_v1/runs
.venv/bin/python scripts/banc.py banc_fiscal --db $JURIS_DATA_ROOT/derived/juris.sqlite run -c c --tag data19
.venv/bin/python scripts/banc.py banc_fiscal score --run-c $R/c_data19.jsonl [--confiance certaine]
```
