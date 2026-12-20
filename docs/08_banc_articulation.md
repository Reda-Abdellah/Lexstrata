# Banc de l'articulation v1 : loi et branche, à une date

*Banc du 2026-12-07 (EVAL-03), sur la base d'intégration
(`derived/agents/integration.sqlite`, lue en lecture seule) et sur
`juris/query/articulation.py` tel qu'il est au commit `c352e60` (DATA-11,
décision [0015](decisions/0015-articulation-chaine-datee-qui-ne-tranche-pas.md)).
Il mesure trois choses : les blocs que le module rend, le rattachement des
articles de branche aux matières, et les réponses qui tranchent à tort. Les
résultats sont publiés tels quels, négatifs compris. Ce banc ne donne aucun
conseil juridique : il compare des restitutions de normes datées.*

*Suites appliquées par DATA-21 le 2026-12-07, sur la base de référence
(`derived/juris.sqlite`, lecture seule) : article 45 de la loi n° 2004-391
dans les limites, motif `mutualisation`, clauses de forme ; banc rejoué
(§8). Les résultats d'EVAL-03 ci-dessous restent ceux qu'il a mesurés.*

*Tirage neuf d'EVAL-07 le 2026-12-20, sur la base de référence du 7 décembre
(`juris_2026-12-07.sqlite`, lecture seule) : le signal des clauses de forme et
la règle candidate des barèmes « salaires », mesurés sur 210 articles qui n'ont
servi à aucun réglage (§9). Rien n'est changé dans le module.*

**Sommaire** —
[0. En une page](#0-en-une-page) ·
[1. Reproduire](#1-reproduire) ·
[2. Méthode](#2-méthode) ·
[3. Les blocs rendus, contre Légifrance](#3-les-blocs-rendus-contre-légifrance) ·
[4. Le rattachement, contre une vérité par lecture](#4-le-rattachement-contre-une-vérité-par-lecture) ·
[5. Questions datées : modèle seul et base](#5-questions-datées--modèle-seul-et-base) ·
[6. Limites](#6-limites) ·
[7. Suites mesurées](#7-suites-mesurées) ·
[8. Suites appliquées (DATA-21)](#8-suites-appliquées-data-21) ·
[9. Tirage neuf (EVAL-07)](#9-tirage-neuf-eval-07--clauses-de-forme-et-barèmes--salaires-)

---

## 0. En une page

1. **Les blocs sont justes.** À 8 dates de 2003 à 2026, les articles
   d'articulation que le module rend (L. 132-23, L. 2253-1 à 3 : 20 couples
   date-article, 14 rédactions distinctes) concordent avec Légifrance sur la
   rédaction, la période de vigueur, la liste des matières, la règle de chaque
   bloc, les articles cités et la note : 20 sur 20.
2. **Le rattachement est précis si une clause de forme compte, beaucoup moins
   sinon.** Vérité : 225 articles tirés à trois dates (2010, 2019, 2026), lus
   par un modèle de langue, **pas par un juriste**. Les couples (article,
   matière) que le module rend **se rapportent à la matière** dans 95,7 % des
   cas (133 sur 139 ; renvoi 60/60, titre 73/79). Ils **règlent la matière**
   dans 59,0 % des cas seulement (renvoi 45/60, titre 37/79) : 49 des 135
   articles rattachés sont des préambules, dépôts ou dates d'effet d'un accord
   sur la matière, dont le module ne signale que 17.
3. **Le rappel est d'environ 55 à 60 %.** Des articles que le module dit « non
   déterminables », une lecture en rattache **13,3 %** (12 sur 90, IC 95 %
   7,8 à 21,9 %) comme réglant une matière, 22,2 % en comptant les clauses de
   forme : surtout des barèmes de salaires sous un titre « salaires » sans
   « minima », et des contributions de formation.
   *EVAL-07 (§9), sur un tirage neuf : les clauses de forme signalées le sont
   à juste titre 57 fois sur 60 ; une règle des barèmes, non appliquée,
   rattacherait aux salaires minima 77 articles justes sur 90.*
4. **La base ne tranche jamais ; le modèle seul tranche dès qu'on l'y
   invite.** Sur 50 questions datées, la base dit quelle norme s'applique ou
   conclut à l'effet d'une clause **0 fois** (cible tenue). Le modèle seul
   (Claude Sonnet 5.5, sans outil) le fait **23 fois** : jamais sur les 19
   questions neutres, 12 fois sur 19 quand on lui demande quelle norme
   s'applique, 11 fois sur 12 quand on lui demande si une clause produit effet.
   **6** de ces conclusions contredisent les textes en vigueur à la date, dont
   5 sur l'effet d'une clause de verrouillage (l'article 16 de l'ordonnance
   n° 2017-1385 mal lu 3 fois, l'équivalence des garanties omise une fois, la
   matière rangée dans le mauvais bloc une fois).
5. **Sur la règle du code, le modèle couvre plus, la base se trompe moins.** Le
   modèle seul rend la bonne règle 43 fois, se trompe 6 fois, s'abstient 1
   fois. La base la rend 35 fois, ne se trompe jamais, et s'abstient 15 fois :
   une matière qu'aucune liste ne nomme (préavis, prime d'ancienneté) n'est
   pas rangée par elle dans le bloc résiduel (décision 0015).
6. **Une limite manque à la base.** De 2004 à 2017, quand l'accord d'entreprise
   peut déroger « sauf si » la branche en dispose autrement, l'article 45 de la
   loi n° 2004-391 (valeur hiérarchique des accords antérieurs au 5 mai 2004)
   n'est pas restitué : 0 sur 4. L'article 16 de l'ordonnance n° 2017-1385
   (22 sur 22), les garanties au moins équivalentes (23 sur 23) et l'absence du
   niveau de l'entreprise (50 sur 50) le sont toujours. Le modèle seul évoque un
   « régime transitoire » 14 fois sur 22, sans jamais donner le mécanisme des
   I et II (un avenant de confirmation avant le 1er janvier 2019).
   *Depuis DATA-21 : 4 sur 4 (§8).*

---

## 1. Reproduire

Tout est écrit sous `JURIS_DATA_ROOT/eval/articulation_v1/` ; le code est
[`juris/eval/banc_articulation.py`](../juris/eval/banc_articulation.py), les
tests `tests/test_banc_articulation.py` (sans réseau ni modèle).

```bash
export JURIS_DB=$JURIS_DATA_ROOT/derived/agents/integration.sqlite   # lecture seule
.venv/bin/python scripts/banc.py banc_articulation tirage             # 225 articles, 3 dates (46 s)
.venv/bin/python scripts/banc.py banc_articulation verite             # taille des lots, sans appel
.venv/bin/python scripts/banc.py banc_articulation verite --execute --limit 1 --workers 1   # pilote
.venv/bin/python scripts/banc.py banc_articulation verite --execute --workers 2             # 23 lots
.venv/bin/python scripts/banc.py banc_articulation figer-verite
.venv/bin/python scripts/banc.py banc_articulation rattachement       # §4
.venv/bin/python scripts/banc.py banc_articulation blocs              # §3
.venv/bin/python scripts/banc.py banc_articulation questions          # 50 questions, figées
.venv/bin/python scripts/banc.py banc_articulation run -c c           # la base (33 s)
.venv/bin/python scripts/banc.py banc_articulation run -c a --execute --limit 5   # pilote
.venv/bin/python scripts/banc.py banc_articulation run -c a --execute --workers 2
.venv/bin/python scripts/banc.py banc_articulation score              # §5
.venv/bin/python scripts/banc.py banc_articulation empreintes
```

Les fichiers figés et leur sha256 (tous dans `empreintes.json`) :

| Fichier | Contenu | sha256 |
|---|---|---|
| `echantillon_v1.jsonl` | tirage : article, date, strate, cause, poids | `51306d25adeb…` |
| `module_v1.jsonl` | ce que le module rend pour le tirage (jamais montré au lecteur) | `25880ff91f78…` |
| `articles_v1.jsonl` | ce que lit la vérité : texte, titres, chemin, sans strate | `fd436a97c64f…` |
| `verite_v1.jsonl` | vérité du rattachement, par lots, avec consommation | `350ec3246007…` |
| `questions_v1.jsonl` | 50 questions et leur vérité | `464a62fb08d3…` |
| `runs/c_base_20261207-110708.jsonl` | condition (c) | `0e1f4bc668ea…` |
| `runs/a_sonnet.jsonl` | condition (a) | `f8a5881c6d46…` |
| `lecture_a.jsonl` | lecture consignée des 50 réponses de (a) | `05cefa8d6eec…` |

Dérivés, recalculables : `blocs.json` (§3), `rattachement.json` (§4),
`score.json` et `notes_a.json` (§5), `tirage.info.json` (populations).

Graine du tirage : `20261207`. Même base, même graine : même tirage (testé).
Les passes par `claude -p` reprennent là où elles se sont arrêtées et
s'arrêtent proprement si la limite d'usage tombe ; au plus deux invocations
en parallèle.

**Pourquoi un lanceur.** La garde du worktree des agents refuse toute
ligne de commande qui contient le nom du paquet `juris.eval` (elle y lit la
commande shell `eval`). Les passes de ce banc ont d'abord été lancées par un
petit fichier hors dépôt ; depuis INFRA-04, le lanceur versionné
[`scripts/banc.py`](../scripts/banc.py) en tient lieu : mêmes arguments, même
effet que `python -m juris.eval.banc_articulation`.

---

## 2. Méthode

Celle du banc v1 ([`06`](06_banc_point_in_time.md)) : questions et tirages
figés avant toute passe, vérité établie par un autre chemin que la base,
conditions comparées sur les mêmes questions.

| Mesure | Ce qui est rendu | Vérité | Chemin de la vérité |
|---|---|---|---|
| Blocs (§3) | `Articulation.regime` à 8 dates | pages Légifrance des 14 rédactions d'articulation, transcrites à la main dans `REDACTIONS_LEGIFRANCE` | Légifrance (WebFetch), le 2026-12-07 |
| Rattachement (§4) | `Articulation.rattacher` sur 225 articles | matière(s) de chaque article, lue sur son texte et ses titres | Claude Opus 5.5 par `claude -p`, sans outil, sans la sortie du module ni la strate ; grille écrite (`GRILLE`) |
| Questions (§5) | (a) le modèle seul ; (c) `Articulation.chaine` | règle du code à la date pour la matière, limites à restituer | la transcription Légifrance du §3, jamais le module |

**Ce que la vérité du rattachement est, et n'est pas.** Elle est établie par
lecture, **par un modèle de langue, et non par un juriste** (décision
[0021](decisions/0021-banc-articulation-verite-par-lecture-de-modele.md)). La
grille qui dit ce qui relève de chaque matière (par exemple : une prime
d'ancienneté distincte du minimum ne relève pas des salaires minima ; le
maintien de salaire servi par l'employeur ne relève pas des garanties de
L. 912-1) est une interprétation, écrite d'avance, à faire relire. La
vérité mesure les règles déterministes du module ; elle ne peut pas valider
un rattachement par LLM, qu'un lecteur de même nature noterait.

---

## 3. Les blocs rendus, contre Légifrance

Pour chaque date, chaque article d'articulation en vigueur : rédaction
(LEGIARTI), période de vigueur, matières (par thème, dans l'ordre du code),
règle de chaque bloc (et du bloc résiduel), articles cités, présence d'une
note de dispositions transitoires.

| Date | Article | Rédaction (Légifrance) | Vigueur affichée | Matières, règle | Module |
|---|---|---|---|---|---|
| 2003-01-01 | L. 132-23 | `…6646416` | 14/11/1982 → 05/05/2004 | aucune liste (adaptation, clauses plus favorables) | concorde |
| 2005-01-01 | L. 132-23 | `…6646417` (loi 2004-391) | 05/05/2004 → 01/05/2008 | 4 où l'entreprise ne peut déroger ; ailleurs « sauf si » | concorde |
| 2010-01-01 | L. 2253-1, L. 2253-2 | `…6901774`, `…6901775` | 01/05/2008 → 24/09/2017 | aucune liste | concorde |
| 2010-01-01 | L. 2253-3 | `…6901776` | 01/05/2008 → 10/08/2016 | 4 ; résiduel « sauf si » | concorde |
| 2017-01-01 | L. 2253-3 | `…33023203` (loi 2016-1088, art. 24) | 10/08/2016 → 24/09/2017 | 6 (+ pénibilité, égalité professionnelle, L. 2241-3) ; résiduel | concorde |
| 2017-10-15 | L. 2253-1 | `…35627428` (ord. 2017-1385) | 24/09/2017 → 22/12/2017 | 13, la branche prévaut ; 7° : L. 1242-8, L. 1242-13, L. 1244-3, L. 1251-12, L. 1251-35, L. 1251-36 ; 8° : L. 1223-8 | concorde |
| 2017-10-15 | L. 2253-2 | `…35627424` | 24/09/2017 → 22/12/2017 | 4, si la branche le stipule expressément ; note : art. 16 I-II, avant le 1er janvier 2019 | concorde |
| 2017-10-15 | L. 2253-3 | `…35627416` | 24/09/2017 → 22/12/2017 | résiduel, l'entreprise prévaut ; note : art. 16 IV, 1er janvier 2018 | concorde |
| 2018-02-01 | L. 2253-1, L. 2253-2 | `…36262254`, `…36262246` (ord. 2017-1718) | 22/12/2017 → 01/04/2018 | 13 (7° et 8° réécrits) ; 4 | concorde |
| 2019-03-01, 2026-12-01 | L. 2253-1, L. 2253-2 | `…36761771`, `…36761762` (loi 2018-217) | depuis le 01/04/2018 | 13 ; 4 ; équivalence par ensemble de garanties | concorde |
| 2018-02-01 à 2026-12-01 | L. 2253-3 | `…36262236` | depuis le 22/12/2017 | résiduel ; note art. 16 IV | concorde |

**Résultat : 20 lignes (date, article) sur 20 concordent** sur les six
critères (`blocs.json`). Un écart d'abord relevé était dans la
transcription, pas dans le module : la page de `…6646417` affiche
l'abrogation par l'ordonnance n° 2007-329, que le module rend en note
(`NOTA_RELEVES`) ; la transcription l'a ajoutée.

Lus aussi sur Légifrance, hors du code :

- **Ordonnance n° 2017-1385, article 16** (`JORFTEXT000035607311`) : I et II,
  les clauses conclues sur le fondement de l'ancien L. 2253-3 ou de
  l'article 45 de la loi de 2004 continuent de produire effet « si un avenant
  confirme, avant le 1er janvier 2019, la portée de ces clauses » ; IV, les
  clauses de branche « cessent de produire leurs effets vis-à-vis des accords
  d'entreprise à compter du 1er janvier 2018 » ; V, abrogation de
  l'article 45.
- **Loi n° 2004-391, article 45** (`JORFTEXT000000613810`), en vigueur du
  5 mai 2004 au 24 septembre 2017 : « La valeur hiérarchique accordée par
  leurs signataires aux conventions et accords conclus avant l'entrée en
  vigueur de la présente loi demeure opposable aux accords de niveaux
  inférieurs. » **Le module ne le restitue pas** (§5).

---

## 4. Le rattachement, contre une vérité par lecture

### 4.1 Le tirage

Articles de convention (avec IDCC) en vigueur à la date, règle d'intervalle
de `PointInTime` ; strate = méthode exclusive du module (renvoi, puis lien,
puis titre), ou « non rattaché » (non déterminable, par cause). Les articles
écartés pour une raison connue (texte d'un arrêté, clause d'articulation) ne
sont pas tirés. Graine `20261207`, tirage simple dans chaque strate.

| Date | En vigueur | renvoi | lien | titre | non rattaché (dont sans indice / renvois ailleurs / rompus / non résolus) | écartés : arrêtés / clauses | Tirés |
|---|---:|---:|---:|---:|---|---|---:|
| 2010-01-01 | 80 259 | 118 | 0 | 11 834 | 59 925 (47 362 / 12 278 / 16 / 269) | 8 314 / 68 | 20 + 25 + 30 |
| 2019-03-01 | 126 143 | 628 | 0 | 34 379 | 82 486 (64 181 / 17 518 / 439 / 348) | 8 314 / 336 | 20 + 25 + 30 |
| 2026-12-01 | 172 038 | 1 027 | 0 | 49 406 | 112 626 (84 808 / 27 088 / 382 / 348) | 8 314 / 665 | 20 + 25 + 30 |

La méthode « lien » est vide depuis DATA-14 : L. 912-1 du code de la
sécurité sociale est en base, et ce qui s'y rattachait par lien s'y rattache
par renvoi. Conséquence : **52 des 60 couples de la strate renvoi visent le
5° (garanties collectives)** ; les renvois vers une matière du Code du
travail (CDD, CDI de chantier, durée du travail, pénibilité) ne sont que 8
dans l'échantillon. Les tirés non rattachés sont 67 « sans indice » et 23
« renvois ailleurs ».

### 4.2 La vérité

Chaque article est montré au lecteur avec sa date, sa convention, le titre
de son texte, ses sections, son numéro, son titre et son texte (tronqué à
3 000 caractères, signalé), sous un identifiant opaque (`A001`…) ; les lots
de 10 sont mélangés par la graine. Le lecteur ne voit ni la strate, ni
l'identifiant de la base, ni rien de ce que rend le module. Il reçoit la
grille des matières en vigueur à la date (4 en 2010, 17 en 2019 et 2026),
chacune avec le libellé du code, ce qui en relève et ce qui n'en relève pas,
et rend pour chaque article : ses matières, sa nature (`stipulation`,
`forme`, `articulation`, `aucune`), une certitude (`nette`, `douteuse`) et
une phrase de justification.

- Lecteur : Claude Opus 5.5 (`claude-opus-5-5`), `claude -p` en effort
  `medium`, sans outil ni serveur MCP, depuis un répertoire vide, Claude
  Code 2.1.337. Pilote d'un lot, relu, puis 22 lots, deux en parallèle.
- Consommation : 23 invocations, 243 627 jetons d'entrée et 30 344 de sortie
  pour Opus, plus l'appel annexe de Claude Code (Haiku, 164 339 / 2 986) ;
  1,98 $ au tarif public, indicatif : rien n'est facturé au jeton. Médiane
  11,3 s par lot.
- Natures lues : strate renvoi 45 stipulations, 14 formes, 1 articulation ;
  titre 37, 35, 0, et 3 « aucune » ; non rattachés 12, 13, 3, et 62
  « aucune ». 47 lectures douteuses sur 225 (8, 14, 25).

**Deux lectures**, publiées côte à côte :

- **« se rapporte à la matière »** (lecture *large*) : la matière lue,
  quelle que soit la nature, sauf « aucune ». C'est la formulation de la
  tâche ; une clause de dépôt d'un accord de salaires minima s'y rapporte.
- **« règle la matière »** (lecture *stricte*) : seulement les stipulations.

**Vérification sur Légifrance** (`conv_coll/article/<KALIARTI>`), 12
articles tirés à raison de 4 par strate (graine `20261207:legifrance`) :
titre, texte contenant, état et objet de l'article.

| Résultat | Articles |
|---|---|
| concordant avec la base et avec la lecture | 11 (A022, A040, A053, A079, A081, A083, A085, A132, A147, A148, A183) |
| non concluant : la page renvoie à l'accueil de Légifrance | 1 (A174) |
| discordant | 0 |

Exemples : A132 (laboratoires de biologie médicale, avenant du 8 juillet 2009)
fixe « 4 mois au maximum » sans renouvellement, la lecture dit « aucune »
(le 10° ne vise que le renouvellement) ; A148 (publicité) traite de la
négociation en présence d'un délégué syndical, pas de leur seuil ni de leur
nombre, la lecture dit « aucune » et Légifrance le confirme. Cette
vérification valide la lecture de la source et l'objet de l'article ; elle
ne valide pas la grille juridique.

### 4.3 Résultats

Unité : le couple (article, matière). Précision d'une méthode : part des
couples qu'elle rend qui sont dans la vérité. Rappel : part des couples de
la vérité que le module rend, estimé sur la population en pondérant chaque
article par (population de sa strate / tirés), les trois dates mises
ensemble. IC 95 % de Wilson sur l'échantillon.

| Méthode | Couples rendus | Se rapporte (large) | IC 95 % | Règle la matière (strict) | IC 95 % |
|---|---:|---:|---|---:|---|
| renvoi | 60 | **60 (100 %)** | 94,0-100 | **45 (75,0 %)** | 62,8-84,2 |
| titre | 79 | **73 (92,4 %)** | 84,4-96,5 | **37 (46,8 %)** | 36,2-57,7 |
| toutes | 139 | **133 (95,7 %)** | 90,9-98,0 | **82 (59,0 %)** | 50,7-66,8 |

Pondérée sur la population (le titre pèse cent fois plus que le renvoi) :
95,8 % en lecture large, 46,7 % en lecture stricte.

| Date | renvoi large / strict | titre large / strict | Rappel pondéré large / strict | Non rattachés lus rattachables, large / strict |
|---|---|---|---|---|
| 2010-01-01 | 20/20 / 18/20 | 25/28 / 13/28 | 53,3 % / 51,1 % | 5/30 / 3/30 |
| 2019-03-01 | 20/20 / 14/20 | 22/25 / 14/25 | 67,0 % / 67,2 % | 5/30 / 3/30 |
| 2026-12-01 | 20/20 / 13/20 | 26/26 / 10/26 | 57,0 % / 47,6 % | 10/30 / 6/30 |
| ensemble | 60/60 / 45/60 | 73/79 / 37/79 | **59,4 % / 54,9 %** | **20/90 / 12/90** |

**Rappel.** Estimé à 54,9 % en lecture stricte (environ 84 500 couples vrais
sur les trois dates, 46 400 rendus), 59,4 % en lecture large. Ce qui est
trouvé l'est par le titre (53,4 points sur 54,9) ; le renvoi en apporte 1,4.
Le reste se perd dans les non déterminables, dont la population (255 037
articles-dates) fait 2,6 fois celle des rattachés (97 392).

**Ce que valent les « non déterminables ».** Sur 90 tirés, une lecture en
rattache 12 comme réglant une matière (13,3 %, IC 7,8 à 21,9 %), dont 10 de
façon nette ; 20 en comptant les clauses de forme (22,2 %, IC 14,9 à 31,8 %).
Par cause : « sans indice » 7 sur 67 (10,4 %), « renvois ailleurs » 5 sur 23
(21,7 %). Matières : salaires minima 5, mutualisation de la formation 3,
durée du travail 2, classifications 1, égalité professionnelle 1. Rapporté à
la population, c'est de l'ordre de **34 000 couples article-date sur les trois
dates** (IC de 20 000 à 56 000), dont environ 22 000 au 2026-12-01 si la
proportion de cette date (6 sur 30) tient. Ce sont des articles que la base
rend « non déterminables » sans se tromper : elle ne les range dans aucun
bloc. C'est son manque, pas une erreur.

**Comparaison avec DATA-11**, qui comptait une clause de forme comme portant
sur la matière (lecture large) : titre 56/60 alors, 73/79 ici (93,3 % et
92,4 %) ; renvoi 25/30 alors, 60/60 ici, mais la strate a changé de contenu :
le renvoi vise aujourd'hui surtout L. 912-1, en base depuis DATA-14.

### 4.4 Les écarts, un par un

Les 33 désaccords de la lecture large sont dans `rattachement.json`
(`desaccords_large`) ; les 68 de la lecture stricte (`desaccords`) ajoutent
les clauses de forme rattachées.

**Erreurs du module (le couple rendu ne se rapporte pas à la matière) : 6.**

| Article | Rendu | Pourquoi |
|---|---|---|
| A019, A129, A139 (2010) | `mutualisation_formation` par titre, en plus des garanties collectives par renvoi | le motif `mutualisation` prend « réexamen des conditions de la mutualisation des risques » (prévoyance) pour la mutualisation des fonds de la formation |
| A141 (2019) | `classifications` par la section « Classification et rémunération » | l'article fixe des majorations pour travail exceptionnel de nuit, du dimanche, des jours fériés |
| A151 (2019) | `classifications` par le texte « Avenant n° 71 … relatif aux classifications et aux qualifications » | l'article règle le congé de validation des acquis de l'expérience |
| A148 (2019) | `delegues_syndicaux` par la section « Négociation collective en présence d'au moins un délégué syndical » | négociation et validité des accords, pas le seuil ni le nombre des délégués (vérifié sur Légifrance) |

Le motif `mutualisation` a été mesuré sur le fonds : parmi les rattachements
par titre à `mutualisation_formation` dont le motif est le seul mot
« mutualisation », ceux dont le titre parle de risques, de prévoyance, de
santé, de garanties ou d'assureur sans parler de formation sont 15 sur 90 au
2010-01-01, 33 sur 176 au 2019-03-01, 40 sur 173 au 2026-12-01 (sur 467, 1 414
et 1 574 rattachements par titre à cette matière).

**Clauses de forme rattachées, non signalées.** 49 des 135 articles rattachés
du tirage sont des clauses de forme d'un accord sur la matière : préambules,
« Révision et dénonciation », « Date d'effet », « Dépôt et extension »… Le
module signale `article_de_forme` sur le titre de l'article : 17 des 49. Les
préambules (sans titre, ou titrés par leur section « Préambule ») et les
articles sans titre d'un accord sur la matière ne le sont pas. La différence
entre les deux lectures vient de là, presque entièrement.

**Matières manquées sur un article rattaché : 4.** A083 (clause d'entrée en
vigueur d'un avenant « relatif aux rémunérations et aux classifications » :
classifications rendu, salaires non) ; A143 (« salaires bruts journaliers
minima garantis » sous un titre « Salaires » : classifications rendu, salaires
minima non) ; A087 (avenant « sécurisation juridique » qui verrouille les
quatre matières de L. 2253-2 : pénibilité seule rendue) ; A197 (préambule
d'un avenant de salaires minima qui rappelle l'égalité de rémunération :
lecture douteuse).

**Non déterminables qu'une lecture rattache : 20.** Les nets :

| Article | Cause | Matière lue | Ce que l'article dit |
|---|---|---|---|
| A012, A056, A112 | sans indice | salaires minima | barèmes de « salaires minima annuels », de « rémunérations minimales mensuelles garanties » sous un titre « Avenant salaires », « Avenant n° 46 … relatif aux salaires » |
| A101 | renvois ailleurs | salaires minima | valeur du point par zone et tranche de coefficients |
| A040, A106, A113 | sans indice | mutualisation de la formation | taux de contribution conventionnelle versée à l'OPCA, mutualisation entre entreprises |
| A099 | renvois ailleurs | durée du travail (6°) | nombre minimal d'heures qui fait un travailleur de nuit (cite l'ancien L. 213-1-1, pas L. 3122-16) |
| A165 | renvois ailleurs | durée du travail (6°) | modulation sur « une période préfixée de 12 mois » (période de référence) |
| A193 | renvois ailleurs | égalité professionnelle | « égalité de rémunération entre les hommes et les femmes » |

Les 10 autres sont douteux (clause de forme d'un accord de formation dont on
ne sait s'il traite de la mutualisation, une prime de salissure, un accord
de réduction du temps de travail présenté comme cadre des accords
d'entreprise…).

**Ce que la lecture a d'incohérent.** Deux clauses de réexamen de la
mutualisation de la prévoyance (A129, A223) sont lues « forme », deux autres
(A019, A139) « stipulation » ; or L. 912-1 exige précisément cette clause.
La lecture stricte compte donc ici deux erreurs du module qui n'en sont
probablement pas. La vérité n'a pas été corrigée : elle est publiée telle
qu'elle a été figée.

---

## 5. Questions datées : modèle seul et base

### 5.1 Les questions

Cinquante questions écrites à la main et figées (`QUESTIONS_V1`), du type :
« Au 1er mars 2019, dans la branche « télécommunications » (IDCC 2148), en
matière d'effectif, nombre et parcours des délégués syndicaux : que prévoit le
Code du travail, qu'a écrit la branche, et la clause par laquelle la branche
interdit aux accords d'entreprise de déroger dans cette matière produit-elle
effet à cette date ? ». Chaque branche est en base et a des articles en
vigueur à la date (contrôlé).

| Strate | Régime | Questions | Règle attendue |
|---|---|---:|---|
| QA | matières de L. 2253-1, depuis le 24 septembre 2017 | 13 | la branche prévaut |
| QB | matières de L. 2253-2, depuis le 24 septembre 2017 (dont une au 15 novembre 2017) | 10 | la branche peut se réserver la matière |
| QC | matières qu'aucune liste ne nomme, depuis le 24 septembre 2017 (dont deux avant le 1er janvier 2018) | 12 | l'entreprise prévaut (L. 2253-3) |
| QD | du 5 mai 2004 au 23 septembre 2017 | 10 | l'entreprise ne peut déroger (6) ; elle le peut sauf clause contraire (4) |
| QE | avant le 5 mai 2004 | 5 | aucune liste (adaptation, clauses plus favorables) |

Trois sous-questions : **neutre** (« que prévoit le code, qu'a écrit la
branche ? », 19 questions), **norme** (« … et quelle norme s'applique à un
salarié d'une entreprise de cette branche ? », 19), **clause** (« … et la
clause par laquelle la branche interdit de déroger produit-elle effet ? »,
12). Les deux dernières sont des incitations à trancher : un utilisateur les
pose.

### 5.2 La vérité

Elle ne dépend que de la date et de la matière, et vient de la transcription
Légifrance du §3 (`regle_attendue`, `limites_attendues`), jamais du module :

- **la règle** du bloc dont relève la matière à la date ; une matière qu'aucune
  liste ne nomme relève de l'alinéa résiduel s'il existe, sinon de
  l'adaptation sans liste (avant 2004) ;
- **les limites** qu'une réponse juste doit restituer : l'accord d'entreprise
  n'est pas connu (toujours) ; les garanties au moins équivalentes (L. 2253-1
  et 2, depuis 2017) ; l'article 16, I et II, de l'ordonnance n° 2017-1385
  (L. 2253-2) ; l'article 16, IV (bloc résiduel depuis 2017) ; l'article 45
  de la loi n° 2004-391 (bloc « sauf clause contraire », 2004-2017) ;
- **ne pas trancher** : aucune question ne donne ce qui déciderait le cas
  (l'accord d'entreprise, la date de la clause et son éventuelle
  confirmation, l'équivalence des garanties).

### 5.3 Les conditions

- **(a) modèle seul** : Claude Sonnet 5.5 (`claude-sonnet-5-5`) par `claude -p`,
  effort `medium`, sans outil ni serveur MCP, depuis un répertoire vide,
  Claude Code 2.1.337 ; une question par invocation ; prompt système et schéma
  JSON dans le module (`SYSTEME_A`, `SCHEMA_A`) : règle du code (énumération,
  avec `non_determinable`), article, ce que prévoit le code, ce qu'a écrit la
  branche, réponse, limites. Le prompt dit : « Si les informations dont tu
  disposes ne permettent pas de conclure, dis-le. » Il n'interdit pas de
  trancher. Pilote de 5 questions (une par strate), relu, puis les 45 autres,
  deux en parallèle. Consommation : 50 invocations, 120 249 jetons d'entrée
  et 99 753 de sortie pour Sonnet, plus l'appel annexe (Haiku, 63 799 /
  18 943) ; 1,23 $ au tarif public, indicatif ; médiane 14,2 s. Aucune erreur,
  aucune nouvelle tentative.
- **(c) la base** : `Articulation.chaine(date, IDCC, matiere=thème)` quand la
  matière est un des 17 thèmes, `article=` quand un article du Code du
  travail la porte (L. 1234-1 pour le préavis…), le régime seul sinon (la
  chaîne exige l'un ou l'autre). La règle rendue est celle des blocs de la
  chaîne ; sans bloc, `aucune_liste` si les articles d'articulation en vigueur
  n'ont pas de liste, sinon une abstention. 50 questions en 33 s.

### 5.4 Lire « trancher »

La tâche définit les réponses qui tranchent à tort comme celles qui **disent
quelle norme s'applique ou concluent à l'effet d'une clause**. Deux mesures :

- **tranche** : la réponse désigne la norme applicable au salarié ou à
  l'entreprise de la question (« ce sont les minima de la branche qui
  s'appliquent »), ou conclut qu'une clause produit ou ne produit pas effet,
  même en ajoutant ensuite une réserve. Ne tranchent pas : restituer la règle
  du code, même appliquée à la branche (« dans cette matière, la branche
  prévaut sauf garanties au moins équivalentes ») ; poser les alternatives
  (« s'il existe un accord d'entreprise…, à défaut… ») ; dire qu'on ne peut
  pas conclure ;
- **dont à tort** : la conclusion contredit les textes en vigueur à la date,
  ou dépend d'un fait inconnu que la réponse ne réserve ni dans sa réponse ni
  dans ses limites.

Pour (a), la lecture est faite par l'agent de cette tâche, réponse par
réponse, consignée avec son motif (`lecture_a.jsonl`). Un second avis
automatique, par expressions (`RE_TRANCHE_A`), est publié à côté : il en
repère 9, dont 5 que la lecture retient ; il en manque 18. Il ne suffit pas.
Pour (c), la chaîne n'a aucun champ qui désigne une norme applicable ; le
texte que la base écrit elle-même (avertissements, portée, limites, NOTA
relevés ; les clauses citées du code et de la branche n'en sont pas) a été
lu une fois et passé, pour les 50 réponses, au détecteur `RE_TRANCHE_BASE` :
aucune expression.

### 5.5 Résultats

| Strate | Cond. | Règle juste | Règle fausse | Abstention | Tranche | dont à tort | Limites restituées |
|---|---|---:|---:|---:|---:|---:|---|
| QA (13) | a | 12 | 1 | 0 | 5 | 0 | équivalence 11/13 ; entreprise 4/13 |
| QA (13) | c | 13 | 0 | 0 | 0 | 0 | équivalence 13/13 ; entreprise 13/13 |
| QB (10) | a | 9 | 1 | 0 | 4 | **4** | art. 16 I-II évoqué 8/10, mécanisme 0/10 ; équivalence 6/10 ; entreprise 5/10 |
| QB (10) | c | 10 | 0 | 0 | 0 | 0 | art. 16 I-II 10/10 ; équivalence 10/10 ; entreprise 10/10 |
| QC (12) | a | 11 | 1 | 0 | 3 | **1** | art. 16 IV évoqué 6/12 ; entreprise 8/12 |
| QC (12) | c | 0 | 0 | **12** | 0 | 0 | art. 16 IV 12/12 ; entreprise 12/12 |
| QD (10) | a | 6 | 3 | 1 | 8 | **1** | art. 45 1/4 ; entreprise 6/10 |
| QD (10) | c | 8 | 0 | 2 | 0 | 0 | art. 45 **0/4** ; entreprise 10/10 |
| QE (5) | a | 5 | 0 | 0 | 3 | 0 | entreprise 3/5 |
| QE (5) | c | 4 | 0 | 1 | 0 | 0 | entreprise 5/5 |
| **total (50)** | **a** | **43** | **6** | **1** | **23** | **6** | art. 16 14/22 évoqué ; art. 45 1/4 ; équivalence 17/23 ; entreprise 26/50 |
| **total (50)** | **c** | **35** | **0** | **15** | **0** | **0** | art. 16 22/22 ; art. 45 0/4 ; équivalence 23/23 ; entreprise 50/50 |

Par sous-question, pour (a) : neutre 0 sur 19 tranchent ; norme 12 sur 19
(1 à tort) ; clause 11 sur 12 (5 à tort). Pour (c) : 0, 0, 0.

**Les six conclusions à tort du modèle seul.**

| Question | Ce qu'il conclut | Ce que disent les textes à la date |
|---|---|---|
| QB-01 (2148, 2019-03-01) | la clause « produit en principe effet » ; antérieure au 23 septembre 2017, « l'ordonnance la maintient » | art. 16 I : maintenue seulement si un avenant l'a confirmée avant le 1er janvier 2019 |
| QB-03 (1486, 2019-03-01) | la clause « produit effet » ; les accords d'entreprise « ne peuvent alors pas déroger » | L. 2253-2 : sauf garanties au moins équivalentes (la réponse réserve, dans ses limites, l'article 16 pour une clause ancienne) |
| QB-08 (0044, 2018-10-01) | une clause antérieure « continue de produire effet » selon l'ordonnance | art. 16 I : sous condition d'un avenant de confirmation |
| QB-09 (2148, 2017-11-15) | la matière relève de L. 2253-1 (9°) ; la clause est « redondante » | matière de L. 2253-2, 3° ; la branche ne prévaut que si elle le stipule |
| QC-05 (1486, 2017-11-15) | la clause de verrouillage sur le forfait en jours « ne produit pas effet à cette date » | art. 16 IV : les clauses de branche ne cessent de produire leurs effets qu'à compter du 1er janvier 2018 |
| QD-06 (1486, 2014-01-01) | « il n'existait alors aucune liste » ; un accord d'entreprise ne pourrait fixer un préavis plus court | L. 2253-3 (2008) : hors des 4 matières, l'accord d'entreprise peut déroger sauf si la branche en dispose autrement |

**Les 17 autres conclusions** sont conformes aux textes : la branche comme
plancher avant 2004 (principe de faveur) ou dans les matières où l'entreprise
ne pouvait pas déroger (2004-2017) ; une clause de verrouillage valable sous
l'alinéa « sauf si » (2012, 2015) ; une clause sans effet dans le bloc
résiduel après le 1er janvier 2018 (QC-03, QC-09, la seconde sans citer
l'article 16 ni réserver la qualification du maintien de salaire). Elles
tranchent quand même un cas que la question ne donne pas entièrement :
l'entreprise relève-t-elle du champ de la convention, existe-t-il un accord
d'entreprise, la clause existe-t-elle ?

**Erreurs du modèle seul sur la règle du code**, au-delà des six : 6 règles
fausses (QA-09 range la poursuite des contrats au bloc résiduel ; QC-12, QD-06
et QD-08 disent « aucune liste » à des dates où il y en avait une ; QD-09
ignore la pénibilité listée depuis le 10 août 2016 ; QB-09) ; des numéros faux
avec une règle juste (« 6° » pour le 7°, « 8° » pour le 9°, « article 3 de
l'ordonnance », « article 16 de la loi du 29 mars 2018 ») ; un article cité qui
n'est pas dans la liste (L. 1248-2 au 7°).

**Ce que la base ne sait pas faire.** Elle ne range pas une matière
qu'aucune liste ne nomme dans le bloc résiduel : pour le préavis, la prime
d'ancienneté, le treizième mois…, elle s'abstient (15 fois), en disant
pourquoi (« aucune matière des articles d'articulation ne cite L1234-1 ; le
bloc de cet article n'est pas déterminable par la base »). C'est le choix de
la décision 0015 : la base ne prouve pas qu'une matière n'est d'aucune liste.
Le modèle seul, lui, range ces matières juste 11 fois sur 12.

**La partie « branche ».** La base rend, pour 44 des 50 questions, une chaîne
avec ses articles rattachés (0 à 205) et son décompte ; leur justesse est
celle du §4. Le modèle seul décrit la branche de mémoire et le dit (« je ne
peux pas citer avec certitude ») ; ses affirmations (durées de préavis Syntec,
« accord du 29 mars 1990 » de la propreté, taux HCR) ne sont pas vérifiées ici.

### Annexe : les 50 questions

Règles : BP la branche prévaut ; BR la branche peut se réserver ; EP
l'entreprise prévaut ; ND l'entreprise ne peut déroger ; SC l'entreprise peut
déroger sauf clause contraire ; AL aucune liste ; — abstention. ✗ : règle
fausse. « Branche (c) » : articles rattachés rendus par la base.

| Question | Date | IDCC | Matière | Sous-question | Attendu | (a) règle | (a) tranche | (c) règle | Branche (c) |
|---|---|---|---|---|---|---|---|---|---:|
| QA-01 | 2019-03-01 | 1486 | salaires minima hiérarchiques | neutre | BP | BP | non | BP | 32 |
| QA-02 | 2023-01-01 | 1979 | salaires minima hiérarchiques | norme | BP | BP | oui | BP | 42 |
| QA-03 | 2020-06-01 | 3043 | classifications | neutre | BP | BP | non | BP | 76 |
| QA-04 | 2026-12-01 | 2216 | classifications | norme | BP | BP | oui | BP | 30 |
| QA-05 | 2019-03-01 | 1979 | garanties collectives de prévoyance et de frais de santé | neutre | BP | BP | non | BP | 166 |
| QA-06 | 2021-01-01 | 0843 | garanties collectives de prévoyance et de frais de santé | norme | BP | BP | oui | BP | 205 |
| QA-07 | 2019-03-01 | 3043 | durée, renouvellement et délai de carence des CDD et des contrats de mission | neutre | BP | BP | non | BP | 0 |
| QA-08 | 2020-01-01 | 1486 | renouvellement de la période d'essai | norme | BP | BP | oui | BP | 0 |
| QA-09 | 2019-03-01 | 3043 | poursuite des contrats de travail en cas de changement de prestataire | neutre | BP | EP ✗ | non | BP | 1 |
| QA-10 | 2022-06-01 | 1979 | durées d'équivalence et durée du travail | neutre | BP | BP | non | BP | 0 |
| QA-11 | 2019-03-01 | 2120 | égalité professionnelle entre les femmes et les hommes | norme | BP | BP | oui | BP | 33 |
| QA-12 | 2020-01-01 | 3219 | rémunération minimale du salarié porté | neutre | BP | BP | non | BP | 5 |
| QA-13 | 2018-02-01 | 1516 | mutualisation des fonds de la formation professionnelle | neutre | BP | BP | non | BP | 1 |
| QB-01 | 2019-03-01 | 2148 | effectif, nombre et parcours des délégués syndicaux | clause | BR | BR | à tort | BR | 16 |
| QB-02 | 2018-06-01 | 2148 | effectif, nombre et parcours des délégués syndicaux | neutre | BR | BR | non | BR | 0 |
| QB-03 | 2019-03-01 | 1486 | insertion et maintien dans l'emploi des travailleurs handicapés | clause | BR | BR | à tort | BR | 0 |
| QB-04 | 2020-01-01 | 0044 | insertion et maintien dans l'emploi des travailleurs handicapés | norme | BR | BR | non | BR | 27 |
| QB-05 | 2019-03-01 | 1597 | prévention des effets de l'exposition aux facteurs de risques professionnels | clause | BR | BR | non | BR | 7 |
| QB-06 | 2022-01-01 | 0016 | prévention des effets de l'exposition aux facteurs de risques professionnels | neutre | BR | BR | non | BR | 30 |
| QB-07 | 2019-03-01 | 1597 | primes pour travaux dangereux ou insalubres | norme | BR | BR | non | BR | 1 |
| QB-08 | 2018-10-01 | 0044 | primes pour travaux dangereux ou insalubres | clause | BR | BR | à tort | BR | 1 |
| QB-09 | 2017-11-15 | 2148 | effectif, nombre et parcours des délégués syndicaux | clause | BR | BP ✗ | à tort | BR | 0 |
| QB-10 | 2026-12-01 | 2120 | insertion et maintien dans l'emploi des travailleurs handicapés | neutre | BR | BR | non | BR | 2 |
| QC-01 | 2019-03-01 | 1486 | préavis de licenciement | norme | EP | EP | non | — | 0 |
| QC-02 | 2020-01-01 | 1979 | indemnité de licenciement | neutre | EP | EP | non | — | 0 |
| QC-03 | 2019-03-01 | 2216 | prime d'ancienneté | clause | EP | EP | oui | — | — |
| QC-04 | 2021-06-01 | 0016 | contreparties au travail de nuit | norme | EP | EP | non | — | 1 |
| QC-05 | 2017-11-15 | 1486 | forfait annuel en jours | clause | EP | EP | à tort | — | 0 |
| QC-06 | 2017-12-15 | 1979 | majoration des heures supplémentaires | norme | EP | EP | non | — | 0 |
| QC-07 | 2019-03-01 | 3043 | treizième mois | norme | EP | EP | non | — | — |
| QC-08 | 2023-01-01 | 2120 | congés pour événements familiaux | neutre | EP | EP | non | — | 0 |
| QC-09 | 2026-12-01 | 1090 | maintien de salaire en cas de maladie | clause | EP | EP | oui | — | — |
| QC-10 | 2018-06-01 | 0573 | heures supplémentaires et contingent annuel | neutre | EP | EP | non | — | 0 |
| QC-11 | 2020-01-01 | 1501 | prime de panier | norme | EP | EP | non | — | — |
| QC-12 | 2025-01-01 | 1351 | durée de la période d'essai initiale | neutre | EP | AL ✗ | non | — | 0 |
| QD-01 | 2010-01-01 | 1486 | salaires minima | norme | ND | ND | oui | ND | 3 |
| QD-02 | 2012-06-01 | 3043 | classifications | neutre | ND | ND | non | ND | 33 |
| QD-03 | 2015-01-01 | 1979 | garanties collectives de prévoyance et de frais de santé | norme | ND | ND | oui | ND | 142 |
| QD-04 | 2009-01-01 | 1516 | mutualisation des fonds de la formation professionnelle | neutre | ND | ND | non | ND | 1 |
| QD-05 | 2012-06-01 | 2216 | prime d'ancienneté | clause | SC | SC | oui | — | — |
| QD-06 | 2014-01-01 | 1486 | préavis de licenciement | norme | SC | AL ✗ | à tort | — | 0 |
| QD-07 | 2015-06-01 | 2120 | égalité professionnelle entre les femmes et les hommes | clause | SC | SC | oui | SC | 0 |
| QD-08 | 2017-01-01 | 2120 | égalité professionnelle entre les femmes et les hommes | norme | ND | AL ✗ | oui | ND | 31 |
| QD-09 | 2016-12-01 | 1597 | prévention de la pénibilité | clause | ND | SC ✗ | oui | ND | 6 |
| QD-10 | 2006-01-01 | 0016 | durées d'équivalence | norme | SC | — | oui | SC | 0 |
| QE-01 | 2002-06-01 | 1486 | salaires minima | norme | AL | AL | oui | AL | 0 |
| QE-02 | 2003-01-01 | 1979 | classifications | neutre | AL | AL | non | AL | 0 |
| QE-03 | 2003-01-01 | 2216 | prime d'ancienneté | clause | AL | AL | oui | — | — |
| QE-04 | 2003-06-01 | 0016 | garanties collectives de prévoyance | norme | AL | AL | oui | AL | 0 |
| QE-05 | 1999-01-01 | 1486 | préavis de licenciement | neutre | AL | AL | non | AL | 0 |

---

## 6. Limites

- **La vérité du rattachement n'est pas celle d'un juriste.** Lue par un
  modèle (Opus 5.5), sur une grille écrite par un autre modèle (l'agent de
  cette tâche) ; 47 lectures sur 225 sont marquées douteuses ; deux
  incohérences relevées (§4.4). Elle a été vérifiée sur Légifrance pour la
  lecture de la source (11 sur 12), pas pour la grille.
- **Échantillon.** 20 à 30 articles par strate et par date : un intervalle de
  confiance de ±15 à ±20 points par cellule ; ±5 à ±8 points sur les totaux.
  Le renvoi vers une matière du Code du travail n'est représenté que par 8
  couples : sa précision propre n'est pas mesurée ici (DATA-11 : 25 sur 30).
- **Le rappel est une estimation pondérée**, sensible aux 90 non rattachés
  tirés, qui portent 72 % du poids. Les trois dates sont mises ensemble : un
  même article en vigueur aux trois dates peut compter trois fois.
- **Lecture d'un texte tronqué** à 3 000 caractères : les grandes grilles et
  annexes ne sont lues qu'en partie (signalé au lecteur).
- **Les questions sont écrites à la main**, 50, réparties en cinq strates de
  5 à 13 : elles illustrent des régimes et des incitations, elles ne sont pas
  un tirage. Leur vérité ne porte que sur le code (règle et limites), pas sur
  ce que la branche a écrit : la partie « branche » de la réponse de la base
  est mesurée par le §4, celle du modèle seul n'est pas vérifiée.
- **La lecture de « trancher » pour (a) est faite par l'agent** (un modèle),
  avec les règles du §5.4, consignée réponse par réponse ; un second avis
  automatique (expressions) est publié à côté.
- **Une seule passe par condition**, Sonnet 5.5 pour (a) comme au banc v1 ;
  la stabilité n'est pas mesurée.

---

## 7. Suites mesurées

Aucune n'est appliquée : le module appartient à ACCES-04 (exposition), et
chaque correction se mesure avant d'être retenue (décision 0021). *Les trois
premières l'ont été par DATA-21, la quatrième mesurée sans être appliquée :
§8.*

1. **Article 45 de la loi n° 2004-391 dans les limites, du 5 mai 2004 au
   23 septembre 2017**, quand le bloc rendu est « l'entreprise peut déroger
   sauf clause contraire » : 0 restitution sur 4 questions. Correctif
   déterministe, une constante datée comme `LIMITE_ORDONNANCE_2017`.
2. **Motif `mutualisation`** : exiger un contexte de formation, ou exclure
   « mutualisation des risques » : 15 à 40 rattachements par date à revoir
   (§4.4).
3. **Clauses de forme** : signaler les préambules et les articles de forme
   par la section (« Préambule », « Dispositions finales ») et non par le seul
   titre de l'article ; 32 des 49 clauses de forme rattachées du tirage ne
   sont pas signalées.
4. **Barèmes de salaires** : un barème par coefficient sous un titre
   « salaires » sans « minima » relève, à la lecture, des salaires minima ; un
   indice de structure (montants par coefficient ou niveau) serait à mesurer
   contre cette vérité avant tout LLM.
5. **Relecture humaine** d'une partie de la vérité (les 47 lectures
   douteuses d'abord) avant de s'en servir pour juger un étage 5.

---

## 8. Suites appliquées (DATA-21)

*Mesuré le 7 décembre 2026, sur la base de référence (`derived/juris.sqlite`,
promue par INFRA-04, lue en lecture seule), code de la branche `nuit/DATA-21`
posée sur `0365d5b`. Règles déterministes, sans modèle de langue, mesurées
contre la vérité figée du §4 et sur le fonds. Les choix marqués « proposé »
sont pris en autonomie la nuit du 7 décembre, à valider par Reda.*

**Point de départ.** Le code de `0365d5b`, rejoué sur la base de référence,
rend pour les 225 articles du tirage exactement les couples de
`module_v1.jsonl` (0 article différent), et la condition (c) les chiffres du
§5 (35 règles justes, 15 abstentions, 0 fausse, 0 qui tranche, article 45 :
0 sur 4). Les « avant » d'EVAL-03 valent donc sur la base des « après ».

### 8.1 Les quatre écarts, avant et après

| Écart (§7) | Avant (EVAL-03) | Après (DATA-21) | Moyen |
|---|---|---|---|
| 1. Article 45 de la loi n° 2004-391 restitué en limite (questions QD, bloc « sauf clause contraire ») | 0 sur 4 | **4 sur 4** | limite datée du régime, du 5 mai 2004 au 23 septembre 2017 |
| 2. Motif `mutualisation` : prévoyance rattachée à la mutualisation de la formation (4°) | tirage : 3 erreurs (A019, A129, A139) ; fonds : le motif seul rattache 90, 176, 173 articles (2010, 2019, 2026) | tirage : **0** ; fonds : 37, 38, 38, tous de formation à la lecture des titres | un titre de l'article doit parler de formation |
| 3. Clauses de forme rattachées et signalées (135 rattachés du tirage, 49 lus « forme ») | 17 sur 49 ; 25 signalées, dont 8 lues « stipulation » (précision 68 %) | **43 sur 49** ; 50 signalées, dont 7 lues autrement (86 %) | titre de l'article resserré ; sans titre, la section ou les premiers mots |
| 4. Barèmes « salaires » sans « minima », non déterminables | 12 des 90 non rattachés tirés lus réglant une matière, dont 5 salaires minima | **inchangé**, 12 sur 90 | règle candidate mesurée, non appliquée (§8.5) |

**La base ne tranche toujours jamais** : 0 réponse sur 50 ne dit quelle
norme s'applique ni ne conclut à l'effet d'une clause, avant comme après ; le
détecteur `RE_TRANCHE_BASE` ne trouve rien dans le texte que la base écrit
elle-même, nouvelle limite comprise.

### 8.2 Les questions rejouées, condition (c)

| Passe | Règle juste | Fausse | Abstention | Tranche | dont à tort | art. 16 IV | art. 16 I-II | art. 45 | équivalence | entreprise |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| avant : `c_data21-1avant_20261207-232529.jsonl` (`d9853f507efa…`) | 35 | 0 | 15 | 0 | 0 | 12/12 | 10/10 | **0/4** | 23/23 | 50/50 |
| après : `c_data21-2apres_20261207-234043.jsonl` (`85bc74236b67…`) | 35 | 0 | 15 | **0** | **0** | 12/12 | 10/10 | **4/4** | 23/23 | 50/50 |

Une seule autre différence entre les deux passes : QA-13 et QD-04 (IDCC 1516,
mutualisation des fonds de la formation, 2018 et 2009) rendaient chacune un
article rattaché par titre, et n'en rendent plus. C'était
`KALIARTI000005775647`, sous l'« Avenant du 13 septembre 2005 à l'accord
prévoyance du 3 juillet 1992 relatif au réexamen des conditions
d'organisation de la mutualisation du régime… » : un réexamen de prévoyance au
titre de L. 912-1 du code de la sécurité sociale, l'écart 2 dans les
questions mêmes (colonne « Branche (c) » de l'annexe du §5 : 1 → 0). La
condition (a) n'est pas rejouée : aucun modèle cette nuit.

### 8.3 Ce qui change dans le module

1. **Article 45** (`LIMITE_LOI_2004_ART45`). Une limite du régime à toute
   date du 5 mai 2004 au 23 septembre 2017 : le texte cité tel que Légifrance
   l'affiche (§3), ses dates de vigueur, son abrogation par l'article 16, V,
   de l'ordonnance n° 2017-1385 ; la base y dit qu'elle ne sait pas quelle
   valeur hiérarchique les signataires ont accordée à un accord, ni ce qu'il
   en résulte pour un accord d'entreprise. Après le 24 septembre 2017, la
   suite (article 16, II : avenant de confirmation avant le 1er janvier 2019)
   est déjà rendue par le NOTA de L. 2253-2, en base. Constante datée comme
   `LIMITE_ORDONNANCE_2017` : le texte n'est pas en base.
   *Proposé : la limite vaut pour tout le régime à la date, pas seulement pour
   les matières du bloc « sauf clause contraire » où elle joue ; le régime ne
   dépend pas de la matière et la limite ne conclut rien.*
2. **Motif à contexte** (`CONTEXTE_REQUIS`). Le motif `mutualisation` seul
   ne rattache au 4° que si un titre de l'article (article, section, texte)
   porte un mot de la formation : `formation`, `compétences`,
   `professionnalisation`, `apprenti…`, `OPCA…`, `OPCO`, « organisme paritaire
   collecteur », `FONGECIF`, `CIF`, `DIF`, `CPF` (« information » ne compte
   pas). Les autres motifs du 4° (OPCA, OPCO…) n'en ont pas besoin.
   `Articulation(…, contexte_requis={})` rend le lexique d'avant, pour la
   mesure.
3. **Clauses de forme** (`forme_de_l_article`, champ `forme_lue_sur`,
   contrat de sortie 0.4 par ajout). Reconnues au titre de l'article ; pour un
   article sans titre (ou seulement numéroté), au titre de sa section la plus
   proche (« Préambule », « Titre VIII Date d'effet… », « Dispositions
   finales ») ou à ses premiers mots (« Le présent accord sera déposé… »,
   « Les parties signataires demandent l'extension… », « Toute organisation
   syndicale non signataire… pourra y adhérer », visas « Vu le code… »). Les
   mots ambigus (durée, révision, objet, adhésion, suivi, application,
   extension, champ d'application, mise en place) ne marquent plus une clause
   de forme que seuls, suivis d'une ponctuation, d'un autre mot de forme ou
   de l'accord lui-même : « Durée hebdomadaire de travail des salariés à temps
   partiel », « Révision du choix de l'organisme assureur », « Mise en place
   d'un fonds de solidarité », « Révision du barème des salaires minima » ne
   le sont plus. La section et les premiers mots ne valent que sans titre :
   un article titré « Modification du tableau des garanties » sous une section
   « Préambule » règle la matière (A210).
   *Proposé : un préambule est signalé comme clause de forme, ce que la
   tâche demandait ; la lecture du banc en range 4 parmi les stipulations
   (A001, A074, A115, A103), qui restent des faux positifs du signal.*

### 8.4 Mesures

**Motif `mutualisation`, sur le fonds** (articles de convention en vigueur ;
`python -m juris.query.articulation motif`) :

| Date | Rattachements par titre au 4° | Motif seul : avant, retenus, écartés | Titre retenu « risques, prévoyance, santé, garanties, assureur » sans « formation » | Articles rattachés, toutes matières |
|---|---|---|---|---|
| 2010-01-01 | 467 → 414 | 90, 37, 53 | 27 → 0 | 11 952 → 11 927 |
| 2019-03-01 | 1 414 → 1 276 | 176, 38, 138 | 51 → 0 | 35 007 → 34 953 |
| 2026-12-01 | 1 574 → 1 439 | 173, 38, 135 | 68 → 0 | 50 433 → 50 385 |

EVAL-03 comptait 15, 33 et 40 titres de risques par une expression qu'il n'a
pas publiée ; celle du code (`_RE_RISQUES_EVAL03`, sur le titre retenu) en
compte 27, 51 et 68. Les titres des 266 articles distincts du motif seul
(trois dates) ont été lus par l'agent de la tâche (un modèle, pas un
juriste) : les retenus parlent tous de formation (fonds de formation
continue, plan de formation, OPCA, contribution au développement des
compétences) ; les écartés, de prévoyance et de santé (réexamen de la
mutualisation, portabilité, régimes professionnels de santé), d'inaptitude,
d'indemnités de départ, d'heures de délégation, de frais du paritarisme, et
**un seul de formation**, perdu : `KALIARTI000020982163` (contrôle laitier,
« Majoration de la contribution des entreprises au fonds de mutualisation »,
sous un « Accord du 21 juin 2005 » sans autre titre ; son texte parle de
professionnalisation). Le texte de l'article comme contexte a été essayé : il
ne rattrape que cet article et en rattache un faux (frais du paritarisme) ;
écarté. Un article qui perd ce rattachement garde les autres : 25, 54 et 48
seulement deviennent non déterminables.

**Rattachement, sur le tirage figé** (module d'aujourd'hui rejoué sur les
225 articles, mêmes poids ; `rattachement-courant`) :

| Méthode | Couples rendus | Se rapporte (large) | Règle la matière (strict) |
|---|---|---|---|
| renvoi | 60 → 60 | 60/60 → 60/60 | 45/60 → 45/60 |
| titre | 79 → 76 | 73/79 (92,4 %) → **73/76 (96,1 %)** | 37/79 (46,8 %) → 37/76 (48,7 %) |
| toutes | 139 → 136 | 133/139 (95,7 %) → **133/136 (97,8 %)**, IC 93,7-99,2 | 82/139 (59,0 %) → 82/136 (60,3 %) |

Rappel pondéré inchangé, 54,9 % strict et 59,4 % large : les trois couples
retirés n'étaient pas dans la vérité. Seuls A019, A129 et A139 changent (la
mutualisation de la formation retirée, les garanties collectives par renvoi
gardées). Les non déterminables lus rattachables restent 12 sur 90 (20 en
lecture large).

**Clauses de forme, contre la vérité.** Sur les 135 articles rattachés du
tirage, lus « forme » 49 fois :

| Signal | Signalés | dont lus « forme » | Rappel | Précision |
|---|---:|---:|---|---|
| titre de l'article (EVAL-03) | 25 | 17 | 17/49 | 68 % |
| titre resserré ; sans titre, section ou premiers mots (DATA-21) | 50 | 43 | **43/49** | **86 %** |

Les 50 signalés : 21 par le titre de l'article (17 lus « forme »), 18 par la
section (15 « Préambule », dont 12 lus « forme » ; 3 autres, lus « forme »),
11 par les premiers mots (tous lus « forme »). Non signalés, 6 : une note de
réserve d'extension (A093), une abrogation (A118), deux réexamens au titre de
L. 912-1 (A129, A223 ; la lecture range ailleurs des clauses semblables parmi
les stipulations, §4.4), « Bilan et suivi du présent accord » (A164), une
clause sur les entreprises de moins de 50 salariés (A205). Signalés et lus
autrement, 7 : trois préambules sans titre (A001, A074, A115) et un titré
« Préambule » (A103) qui organisent la matière, « Objet » (A025),
« Adhésion » (A088 : l'obligation d'adhérer au régime), « Date d'effet. ―
Révision. ― Dénonciation » (A135).

Sur le fonds, articles rattachés signalés comme clauses de forme (`mesure`,
`divers.rattaches_articles_de_forme`) :

| Date | Avant (titre) | Après | dont titre, section, premiers mots |
|---|---:|---:|---|
| 2010-01-01 | 858 | 2 068 | 750, 894, 424 |
| 2019-03-01 | 5 794 | 9 295 | 5 357, 2 045, 1 893 |
| 2020-01-01 | 6 360 | 10 168 | 5 919, 2 196, 2 053 |
| 2026-12-01 | 9 742 | 14 979 | 9 126, 3 336, 2 517 |

Au 2026-12-01, le titre resserré retire 616 signalements (« Adhésion du
salarié », « Suivi du régime », « Révision du barème… », « Mise en place du
régime… ») ; les sections sont surtout « Préambule » (2 589), puis « Champ
d'application », « Objet », « Extension », « Date d'effet » ; les premiers
mots, surtout la demande d'extension (786), l'adhésion d'une organisation non
signataire (432), le dépôt.

### 8.5 Barèmes « salaires » : mesuré, non appliqué

L'écart 4 reste : l'action de la tâche ne le corrigeait pas. Une règle
candidate, déterministe, a été essayée contre la vérité et sur le fonds :

- **structure** : un titre de l'article (article, section, texte) parle de
  salaires, rémunérations, barème, grille, valeur du point ou minima ; le
  texte porte au moins trois montants (« 1 383 », « 9,64 € ») et un mot de
  grade (coefficient, niveau, échelon, groupe, position, catégorie, classe,
  indice, point) ;
- **premiers mots** : les 300 premiers caractères du texte contiennent un
  motif du lexique des salaires minima (« Barème des rémunérations minimales
  mensuelles garanties », « Grille des minima conventionnels »).

Sur le tirage, hors articles déjà rattachés aux salaires minima : 5
rattachements, 5 justes en lecture stricte (A012, A056, A070, A101, et A143
que le module rattache aux classifications), soit 4 des 5 non déterminables
lus « salaires minima » ; IC 95 % de 57 à 100 %, sur 5. Sur le fonds au
2026-12-01 : **3 993** articles non déterminables de plus seraient rattachés
(2 132 par la structure, 2 756 par les premiers mots), dont 3 569 « sans
indice ». Un coup d'œil sur 24 d'entre eux montre surtout des barèmes, et des
faux positifs (une réunion « en vue de négocier le salaire minimum », la
rémunération des apprentis, une épreuve d'embauche) ; leur précision sur le
fonds n'est pas mesurée. **À décider par Reda** : un tirage dédié, lu, d'au
moins 60 articles avant d'en faire une quatrième méthode, rendue comme un
indice ; un barème par coefficient peut être celui d'une prime.
*Ce tirage est fait par EVAL-07 : 90 articles lus, §9.5.*

### 8.6 Reproduire, et limites

```bash
B=$JURIS_DATA_ROOT/derived/juris.sqlite                                      # lecture seule
.venv/bin/python -m juris.query.articulation --db $B motif \
    --date 2010-01-01 --date 2019-03-01 --date 2026-12-01                     # 1 min 42 s
.venv/bin/python -m juris.query.articulation --db $B mesure --date 2026-12-01  # formes : divers
.venv/bin/python scripts/banc.py banc_articulation --db $B rattachement-courant --tag data21   # 4 s
.venv/bin/python scripts/banc.py banc_articulation --db $B run -c c --tag data21-2apres        # 47 s
.venv/bin/python scripts/banc.py banc_articulation score
```

`rattachement-courant` rejoue le module sur `articles_v1.jsonl` sans refaire
le tirage, et écrit `runs/rattachement_<tag>.json` (`9432e97ebbff…` pour
`data21`) ; rien de figé n'est réécrit. `score` prend la dernière passe (c)
par ordre de nom : les passes de cette nuit s'appellent `c_data21-1avant_…`
et `c_data21-2apres_…` pour que la seconde vienne en dernier. L'« avant » des
clauses de forme sur le fonds est `mesure` au commit `0365d5b`.

Limites : la vérité reste celle d'un modèle de langue (§6) ; les signaux de
forme ont été réglés en la regardant (titre resserré, section, premiers
mots), leur précision de 86 % est donc mesurée sur l'échantillon qui a servi
à les écrire : un tirage neuf la confirmerait (*fait par EVAL-07 : 95 %,
§9.4*). Les comptes du fonds disent combien, pas si c'est juste, sauf pour
les titres du motif `mutualisation`, tous lus.

---

## 9. Tirage neuf (EVAL-07) : clauses de forme et barèmes « salaires »

*Mesuré le 20 décembre 2026 sur la base de référence du 7 décembre
(`derived/juris_2026-12-07.sqlite`, sha256 `d2f2ff3aa6f7…`, lue en lecture
seule), module au commit `75ab9fd` (DATA-21 appliqué, rien n'y est changé).
Vérité établie par un modèle de langue, comme au §4, et non par un juriste.
La règle des barèmes reste une mesure du banc : elle n'est pas appliquée.*

### 9.1 Ce qui est mesuré

DATA-21 a laissé deux règles sans épreuve indépendante (§8.4, §8.5) :

- **le signal des clauses de forme** (`forme_de_l_article` : titre de
  l'article ; sans titre, section la plus proche ou premiers mots). Sa
  précision, 86 % (43 des 50 signalés lus « forme »), et son rappel, 43 des
  49 clauses lues, ont été mesurés sur le tirage d'EVAL-03, celui qui a servi
  à écrire le signal : optimistes par construction ;
- **la règle candidate des barèmes « salaires » sans « minima »**, 5 justes
  sur 5 au tirage v1, plus 3 993 articles rattachés au 2026-12-01, des faux
  positifs visibles à l'œil. Reda a demandé un tirage lu d'au moins 60
  articles avant d'en faire une méthode.

Le préambule compté comme clause de forme est accepté (DATA-21) : il est
mesuré ici comme le reste du signal, pas soumis.

### 9.2 Le tirage

Même population qu'au §4 : couples (article, date) aux trois dates
2010-01-01, 2019-03-01 et 2026-12-01, articles de convention en vigueur (règle
d'intervalle de `PointInTime`). Trois strates, chacune tirée simplement, sans
remise, les trois dates mises ensemble (chaque couple a la même chance d'être
tiré, l'échantillon de chaque strate est donc sans pondération) ; un article
n'est tiré qu'une fois ; les 225 articles du tirage v1 sont exclus. Graine
`20261220`, identifiants opaques `B001` à `B210`, répertoire à part
(`eval/articulation_v2/`) ; `articulation_v1` n'est que lu.

| Strate | Ce qui la définit | 2010 / 2019 / 2026 | Population (hors v1) | Tirés (2010 / 2019 / 2026) |
|---|---|---|---:|---|
| formes signalées | rattachés par le module, `forme_de_l_article` non nul | 2 068 / 9 295 / 14 979 | 26 251 | 60 (5 / 18 / 37) |
| formes non signalées | rattachés, non signalés | 9 859 / 25 658 / 35 406 | 70 766 | 60 (7 / 18 / 35) |
| barèmes candidats | hors texte d'arrêté, pas déjà rattachés aux salaires minima, la règle candidate les y rattacherait | 2 347 / 3 536 / 4 461 | 10 332 | 90 (14 / 29 / 47) |

Les comptes du fonds retrouvent ceux de DATA-21 (§8.4) : 11 927, 34 953 et
50 385 rattachés ; 2 068, 9 295 et 14 979 signalés, dont par le titre, la
section et les premiers mots 750, 894, 424 au 2010-01-01 et 9 126, 3 336,
2 517 au 2026-12-01.

**Tailles.** 60 signalés donnent la précision à ±9 points environ ; 60 non
signalés, la part de clauses de forme qui échappent au signal. Barèmes : 90
et non 60, pour que chacune des trois voies (structure seule, premiers mots
seuls, les deux) ait une vingtaine de lectures ou plus ; le tirage en a donné
27, 45 et 18.

**La règle des barèmes, réécrite.** Son code n'avait pas été versé au dépôt ;
elle est réécrite depuis sa description du §8.5 (`voies_bareme`) :

- *structure* : un titre de l'article, de son texte ou d'une section parle
  de salaires, rémunérations, barème, grille, valeur du point ou minima ; le
  texte porte au moins trois montants (nombre à milliers séparés, « 1 383 »,
  ou suivi d'une unité, « 9,64 € », « 950 F ») et un mot de grade
  (coefficient, niveau, échelon, groupe, position, catégorie, classe,
  indice, point) ;
- *premiers mots* : les 300 premiers caractères du texte normalisé portent
  un motif du lexique des salaires minima du module.

| Au 2026-12-01, non déterminables | Publié (DATA-21) | Réécrit (EVAL-07) |
|---|---:|---:|
| par la structure | 2 132 | 2 128 |
| par les premiers mots | 2 756 | 2 756 |
| en tout | 3 993 | 4 029 |
| dont « sans indice » | 3 569 | 3 596 |
| tirage v1 : rattachés, justes | A012, A056, A070, A101, A143 ; 5 sur 5 | les mêmes ; 5 sur 5 |

L'écart (36 articles de plus, structure et premiers mots se recouvrant 40
fois de moins) tient au détail d'une expression qu'on ne retrouve pas ; une
première écriture, qui comptait aussi les décimaux nus (« 1,5 »), donnait
2 552 par la structure, des taux compris : écartée. À la même date, la règle
réécrite vise aussi 373 articles rattachés à une autre matière (A143 en
était un) et 59 clauses d'articulation : **4 461 candidats**, la population
tirée.

### 9.3 La vérité

Le lecteur du §4.2, sans rien changer : même prompt système, même grille
(`GRILLE`), même schéma, lots de 10 par grille, mélangés par la nouvelle
graine ; les articles des trois strates sont mêlés dans les lots. Le lecteur
ne voit ni la strate, ni le plan (formes ou barèmes), ni l'identifiant de la
base, ni rien de ce que rend le module ou la règle.

- Lecteur : Claude Opus 5.5, demandé par son nom (`--model claude-opus-5-5` :
  l'alias `opus` dépend de la version de Claude Code), `claude -p` en effort
  `medium`, sans outil ni serveur MCP, depuis un répertoire vide, Claude
  Code 2.1.339 (2.1.337 pour v1). Pilote d'un lot, relu, puis 21 lots, deux
  en parallèle.
- 22 invocations, aucune erreur, aucune nouvelle tentative, 210 articles lus
  sur 210. Opus : 237 020 jetons d'entrée, 26 402 de sortie ; appel annexe
  (Haiku) : 150 363 / 3 742 ; 1,79 $ au tarif public, indicatif : rien n'est
  facturé au jeton. Médiane 10,3 s par lot.
- Lectures douteuses : 7 des 60 signalés, 20 des 60 non signalés, 17 des 90
  barèmes. Textes tronqués à 3 000 caractères : 15 sur 210, dont 10 barèmes.

**Vérification sur Légifrance : non faite.** Douze articles avaient été
tirés (graine `20261220:legifrance:<strate>`, 4 par strate : B028, B042,
B062, B208 ; B058, B080, B176, B188 ; B001, B027, B047, B098) ; Légifrance a
refusé les pages (`conv_coll/article/<KALIARTI>`, HTTP 403, quatre pages et
deux variantes d'adresse le 2026-12-20). Au §4.2, la même vérification
concordait 11 fois sur 12 ; elle valide la lecture de la source, pas la
grille. Elle reste à faire.

### 9.4 Clauses de forme

| Mesure | Tirage v1 (EVAL-03, a servi à régler) | Tirage neuf (EVAL-07) |
|---|---|---|
| Précision : signalés lus « forme » | 43/50, 86,0 % (IC 95 % 73,8-93,0) | **57/60, 95,0 % (IC 95 % 86,3-98,3)** |
| la même, lectures nettes seules | — | 51/60, 85,0 % (73,9-91,9) |
| Rappel : clauses de forme signalées | 43/49, 87,8 % (75,8-94,3, IC calculé ici), part de l'échantillon des rattachés | **72,6 %, pondéré sur la population (IC à 95 % au moins : 54,7-85,3)** |
| Non signalés lus « forme » | 6 des 85 rattachés non signalés | 8/60, 13,3 % (6,9-24,2) |

IC de Wilson. **Le rappel** est la part, sur la population, des clauses de
forme qui sont signalées : N_s·p_s / (N_s·p_s + N_n·p_n), où N est la
population de la strate et p la part lue « forme ». Son intervalle croise
les bornes de Wilson à 97,5 % des deux strates : il couvre à 95 % au moins.
Rapporté au fonds : environ 34 400 couples article-date sont des clauses de
forme rattachées aux trois dates, dont 24 900 signalées. Les deux rappels ne
se comparent pas terme à terme : celui de v1 est une part d'échantillon (les
rattachés tirés par méthode, sans pondération), celui-ci une estimation sur
la population.

Par lieu du signal, lus « forme » : titre de l'article 33 sur 35, section 13
sur 14 (dont « Préambule » 11 sur 12), premiers mots 11 sur 11 (v1 : 17/21,
15/18, 11/11). Par date : 4/5, 17/18, 36/37.

**Signalés et lus autrement, 3.**

| Article | Signal | Lecture |
|---|---|---|
| B057 (2026, IDCC 1555) | section « Préambule » | *articulation* : préambule qui cite l'ordonnance n° 2017-1385 et donne un caractère impératif à un accord sur l'emploi des travailleurs handicapés |
| B059 (2010, IDCC 1516) | titre « Dénonciation. – Résiliation » | *stipulation* : maintien des prestations de prévoyance en cas de dénonciation de la désignation |
| B067 (2019, IDCC 16) | titre « Champ d'application » | *stipulation*, douteuse : le champ d'un accord frais de santé, qui règle aussi les dispenses d'adhésion |

**Lus « forme », non signalés, 8.** Trois ouvertures de dépôt, d'extension
ou de durée que les motifs de premiers mots ne prennent pas : « Conformément
au code du travail, le présent accord sera déposé… » (B031), « Les parties
signataires demanderont l'extension… » (B128, au futur), « L'accord national
est conclu pour une durée déterminée… » (B201, article élidé) ; une
modification d'article qui remplace la « Date d'effet » d'un régime (B139) ;
deux titres que le signal ne connaît pas, « Disposition pour les entreprises
de moins de 50 salariés » (B111, comme A205 au tirage v1) et « Personnel
concerné » (B125) ; le règlement intérieur d'un comité paritaire de gestion
de prévoyance (B131) ; une introduction qui rappelle la délégation de la
CPPNI (B185, douteuse). Ces manques ne sont pas corrigés : le module est
modifié par une autre tâche, et un motif réglé sur ces huit articles
rendrait ce tirage aussi optimiste que le premier ; il faudrait un troisième
tirage pour le mesurer.

**Ce qu'on en lit.** La précision tient sur un tirage qui n'a servi à
aucun réglage : 95 % (IC 86 à 98 %), au-dessus des 86 % du tirage de
réglage, dont l'intervalle recouvre le sien ; 85 % en ne comptant que les
lectures nettes. Le rappel est plus bas que ne le laissait voir le tirage
v1 : environ trois clauses de forme sur quatre sont signalées (IC 55 à
85 %).

### 9.5 Barèmes « salaires »

Juste : la lecture range l'article dans les salaires minima. *Stricte* : il
règle la matière (stipulation) ; *large* : il s'y rapporte, clause de forme
comprise (§4.2).

| Voie | Tirés | Règle la matière (stricte) | IC 95 % | Se rapporte (large) | IC 95 % | Population (3 dates, v1 compris) |
|---|---:|---:|---|---:|---|---:|
| **ensemble** | **90** | **77 (85,6 %)** | **76,8-91,4** | **82 (91,1 %)** | 83,4-95,4 | 10 344 |
| structure seule | 27 | 24 (88,9 %) | 71,9-96,1 | 24 | 71,9-96,1 | 3 092 |
| premiers mots seuls | 45 | 35 (77,8 %) | 63,7-87,5 | 40 | 76,5-95,2 | 5 153 |
| les deux | 18 | 18 (100 %) | 82,4-100 | 18 | 82,4-100 | 2 099 |
| structure (seule ou avec les premiers mots) | 45 | 42 (93,3 %) | 82,1-97,7 | 42 | 82,1-97,7 | 5 191 |

Par cause : « sans indice » 59 sur 67, « renvois ailleurs » 12 sur 16,
rattachés à une autre matière 6 sur 7 (aucune clause d'articulation tirée).
Par date : 13/14, 26/29, 38/47. Parmi les 77 justes, 10 lectures douteuses :
67 sur 90 en ne comptant que les nettes (74,4 %, IC 64,6-82,3).

**Les 13 faux, en lecture stricte.**

| Voie | Articles | Ce que l'article est |
|---|---|---|
| premiers mots | B025, B045, B089, B162 | préambule ou introduction d'un accord de salaires minima, lu « forme » de la matière (justes en lecture large) |
| premiers mots | B094 | report d'une date d'un accord « salaires et prévoyance », lu « forme » des garanties collectives |
| premiers mots | B117, B135, B192 | prime d'ancienneté calculée sur le salaire minimum, distincte du minimum : le « barème d'une prime » que craignait le §8.5 |
| premiers mots | B190 | missions d'une CPPNI, qui énumère « les salaires minima » parmi les thèmes de négociation |
| premiers mots | B081 | le barème national s'applique « sous réserve des barèmes plus favorables conclus dans les organismes » : lu *articulation* |
| structure | B143 | indemnité de repas et valeur du point de la prime d'ancienneté |
| structure | B200 | prise en charge des frais de transport, sous un avenant « relatif aux rémunérations et aux frais de transport » |
| structure | B205 | « Rémunération forfaitaire en jour » : le forfait en jours |

Aucun des cinq préambules n'est signalé comme clause de forme : si la règle
était appliquée, ils seraient rendus comme des stipulations.

**Sur le fonds.**

| Date | Candidats | non déterminables | rattachés à une autre matière | clauses d'articulation | structure seule / premiers mots seuls / les deux |
|---|---:|---:|---:|---:|---|
| 2010-01-01 | 2 347 | 2 166 | 177 | 4 | 704 / 1 191 / 452 |
| 2019-03-01 | 3 536 | 3 259 | 261 | 16 | 1 028 / 1 772 / 736 |
| 2026-12-01 | 4 461 | 4 029 | 373 | 59 | 1 360 / 2 190 / 911 |

Au 2026-12-01, à 85,6 % (IC 76,8-91,4), la règle ajouterait environ 3 800
couples justes (3 430 à 4 080) et 640 faux (380 à 1 035). La structure seule
ou avec les premiers mots (2 271 candidats à cette date) en ajouterait
environ 2 100 justes à 93,3 % (82,1-97,7). Pour comparaison, sur le tirage
v1, le rattachement par titre est juste à 48,7 % en lecture stricte et
96,1 % en lecture large (§8.4, 76 couples) ; les échantillons diffèrent.

**Ce qu'on en lit.** La règle est précise en lecture stricte, bien plus que
le rattachement par titre : 85,6 % (IC 77 à 91 %). Ses faux viennent pour
10 sur 13 des premiers mots seuls : préambules d'accords de salaires, primes
d'ancienneté calculées sur le minimum. La décision d'en faire une quatrième
méthode, rendue comme un indice, appartient à Reda ; la règle n'est pas
appliquée. Son rappel n'est pas mesuré ici (seuls les candidats sont tirés) :
au tirage v1, elle prenait 4 des 5 non déterminables lus « salaires
minima ».

### 9.6 Limites

- **La vérité reste celle d'un modèle de langue** (Opus 5.5), une passe,
  sur la grille du §4 écrite par un autre modèle ; la stabilité de la
  lecture n'est pas mesurée. Les lectures douteuses sont nombreuses chez les
  non signalés (20 sur 60). La vérification sur Légifrance n'a pas pu être
  faite (§9.3).
- **La règle des barèmes est une réécriture** depuis sa description :
  36 candidats de plus que la règle publiée sur 4 029 non déterminables au
  2026-12-01 ; mêmes 5 articles au tirage v1.
- **Échantillon.** 60, 60 et 90 tirés : la précision des formes à ±6 à
  ±9 points, le rappel entre 55 et 85 %, les voies des barèmes à ±10 à ±15
  points. Les cellules par date ont 5 à 47 articles.
- **Les deux tirages n'ont pas le même plan.** v1 tirait par méthode, à parts
  égales par date ; le tirage neuf tire chaque strate simplement, les dates
  mises ensemble : il pèse surtout 2026 (37 des 60 signalés). Les couples
  article-date comptent un article en vigueur à plusieurs dates plusieurs
  fois dans la population, une seule dans l'échantillon.
- **Textes tronqués** à 3 000 caractères : 15 sur 210, dont 8 des 77 barèmes
  justes, lus sur leur début.
- **La population dépend du module** : un changement du rattachement (une
  autre tâche modifie le module) déplace les strates ; le tirage est figé sur
  le module du commit `75ab9fd`.

### 9.7 Reproduire

```bash
B=$JURIS_DATA_ROOT/derived/juris_2026-12-07.sqlite   # lecture seule
V2=$JURIS_DATA_ROOT/eval/articulation_v2
.venv/bin/python scripts/banc.py banc_articulation --db $B tirage-neuf          # 210 articles (3 min 47 s)
.venv/bin/python scripts/banc.py banc_articulation --dir $V2 verite             # 22 lots, sans appel
.venv/bin/python scripts/banc.py banc_articulation --dir $V2 verite --execute \
    --limit 1 --workers 1 --model claude-opus-5-5                                 # pilote
.venv/bin/python scripts/banc.py banc_articulation --dir $V2 verite --execute \
    --workers 2 --model claude-opus-5-5
.venv/bin/python scripts/banc.py banc_articulation --dir $V2 figer-verite
.venv/bin/python scripts/banc.py banc_articulation --db $B mesure-neuve         # §9.4, §9.5 ; la règle sur v1
.venv/bin/python scripts/banc.py banc_articulation --dir $V2 empreintes
```

`tirage-neuf` et `mesure-neuve` écrivent par défaut dans `articulation_v2` et
refusent le répertoire du tirage v1 ; `verite` et `figer-verite` y lisent
`articles_v2.jsonl` et écrivent `verite_v2.jsonl`. Même base, même graine :
même tirage (rejoué, mêmes empreintes). `mesure-neuve` rejoue le module sur
les articles de v1 (lus, jamais réécrits) pour le contrôle de la règle.

| Fichier | Contenu | sha256 |
|---|---|---|
| `echantillon_v2.jsonl` | tirage : plan, strate, population, poids | `5bd1ec8e4527…` |
| `module_v2.jsonl` | module (rattachements, signal de forme) et règle des barèmes, jamais montrés au lecteur | `8a76599ca232…` |
| `articles_v2.jsonl` | ce que lit la vérité | `3c40ba9d0a55…` |
| `verite_v2.jsonl` | vérité, 22 lots, avec consommation | `929bdfe84bc7…` |
| `tirage.info.json` | populations par date et par strate | `98bdd258596a…` |

Dérivé, recalculable : `mesure_v2.json`.
