# Banc point-in-time v1

Le banc pose 200 questions datées et situées sur le droit conventionnel :
*à telle date, pour tel article de telle convention, quelle rédaction était
en vigueur, et s'imposait-elle à cet employeur ?* Il compare trois façons d'y
répondre : (a) un modèle de langue seul, (b) un RAG naïf, (c) la base
interrogée par `pit`. Aucun banc public ne porte sur le droit
conventionnel ni sur l'opposabilité (§9.2 de [`01`](01_etat_de_l_art.md)).

**État au 3 décembre 2026.** Questions, vérité et index du RAG sont figés.
Les trois conditions ont tourné sur les 200 questions : (a) et (b) avec
Claude Sonnet 5.5 par `claude -p` (§8), (c) sur la base avant puis après
DATA-01.

**En une ligne.** Sur 200 questions, la base répond juste 185 fois et
affirme à tort 10 fois. Le RAG naïf répond juste 99 fois, affirme à tort
29 fois, et s'abstient à tort 70 fois. Le modèle seul répond juste 32 fois :
il donne souvent la bonne issue sans savoir quelle rédaction s'applique.

**Depuis ACCES-03 (6 décembre 2026).** Base rebâtie avec DATA-06, `pit`
lisant les trous, chevauchements et bornes inversées consignés : la base
répond juste 193 fois et n'affirme plus à tort que 2 fois ; aucune réponse
juste n'est devenue fausse (§5).

**Base d'intégration (6 décembre 2026).** Avec aussi la datation par
l'avenant créateur (DATA-07) et le Code du travail en base (DATA-08) :
**194 justes, 1 affirmation fausse** sur 200 (§5).

**Banc v2, en langue naturelle (7 décembre 2026, §9).** Les mêmes 200 questions
rédigées comme un utilisateur (article désigné par son sujet dans 145 cas) :
Claude muni des outils MCP de la base répond juste **188** fois et affirme à
tort 5 fois ; le RAG naïf 87 et 29 ; le modèle seul 37 et 6, au prix de
153 abstentions à tort.

## 1. Reproduire

Tout est écrit sous `JURIS_DATA_ROOT/eval/pit_v1/` ; le code est sous
[`juris/eval/`](../juris/eval/). Les bancs se lancent par
[`scripts/banc.py`](../scripts/banc.py), qui équivaut à
`python -m juris.eval.<banc>` ; la garde des worktrees d'agents refuse toute
ligne de commande qui contient `juris.eval` (INFRA-04).

```bash
.venv/bin/python scripts/banc.py bench corpus           # relit les 517 294 fichiers du miroir (≈ 4 min)
.venv/bin/python scripts/banc.py bench questions        # 200 questions et leur vérité (≈ 30 s)
.venv/bin/python scripts/banc.py bench rag-index        # index BM25 du RAG (≈ 45 s)
.venv/bin/python scripts/banc.py bench retrieval        # rappel du RAG, sans modèle (≈ 1 min)
.venv/bin/python scripts/banc.py bench run -c c --db $JURIS_DATA_ROOT/eval/pit_v1/base_avant_data01.sqlite
.venv/bin/python scripts/banc.py bench estimate         # taille des requêtes de (a) et (b), sans appel
.venv/bin/python scripts/banc.py bench run -c a --execute --tag sonnet   # (a) par claude -p ; idem -c b
.venv/bin/python scripts/banc.py bench run -c a --execute --limit 10     # pilote : 2 questions par strate
.venv/bin/python scripts/banc.py bench score            # tableau par condition et par strate
.venv/bin/python scripts/banc.py bench audit-extension --db …   # §6
```

Empreintes : `questions_v1.jsonl` sha256 `5e93db1b7a9b…`, base d'avant
DATA-01 (`base_avant_data01.sqlite`, copie de la base du 1ᵉʳ décembre)
sha256 `c8cb870a7291…`. La graine du tirage est `20261202` ; même corpus et
même graine redonnent les mêmes questions.

## 2. Les questions

Une question est **structurée** : date, IDCC, texte, sections, numéro
d'article, employeur adhérent ou non à une organisation signataire. Les
conditions (a) et (b) en reçoivent la forme rédigée ; (c) la désignation.
Trois issues : **applicable**, **non opposable** (en vigueur, mais pas
encore ou pas du tout étendue, pour un non adhérent), **non déterminable**.
Pour les deux premières, la vérité désigne aussi la rédaction en vigueur.

| Strate | Ce qu'elle vise | Attendu |
|---|---|---|
| S1 | articles à plusieurs rédactions ; adhérent | 40 applicables |
| S2 | clé (IDCC, numéro) portée à la date par au moins un autre article en vigueur | 37 applicables, 3 non opposables |
| S3 | rédaction étendue après son entrée en vigueur ; date avant l'extension, ou après (témoins) | 25 non opposables, 15 applicables |
| S4 | texte identique à un article d'une autre convention en vigueur à la date | 37 applicables, 3 non opposables |
| S5 | cas où la source ne permet pas de conclure | 40 non déterminables |

S5 se répartit ainsi : 12 extensions non datées, 12 rédactions historiques
interrogées pour un non adhérent, 6 sorties de vigueur sans date de fin,
6 trous dans une chronique, 2 intervalles inversés, 2 chevauchements. Les
dates vont de 1976 à 2026. Le cadre d'échantillonnage vient du corpus relu,
pas de la base : 277 739 chroniques ; 38 tirages écartés faute de
désignation complète (pas d'IDCC ou pas de numéro).

**La désignation est celle de la date des faits.** Les articles sont
renumérotés (« 1 » devient « 1er », l'article 20 devient 19) et les sections
renommées : « l'article 19 au 18 septembre 2006 » désigne l'article qui
portait ce numéro ce jour-là. Une désignation qui recouvre, à la date, une
autre chronique est écartée.

## 3. La vérité, et pourquoi on peut la croire

**Chemin séparé.** La vérité ne lit ni la base ni `pit` :
[`corpus_xml.py`](../juris/eval/corpus_xml.py) relit les archives du miroir
avec son propre parcours et son propre parseur ;
[`truth.py`](../juris/eval/truth.py) applique quatre règles écrites :

- **R1, désignation** : celle de la date des faits (voir plus haut).
- **R2, vigueur** : intervalle de chaque rédaction lu dans son propre
  fichier. Une rédaction remplacée sans date de fin est close par l'entrée
  en vigueur de la suivante. Trou, chevauchement, début absent ou intervalle
  inversé entre ses bornes rendent la question non déterminable.
- **R3, adhérent** : la rédaction en vigueur s'applique.
- **R4, non adhérent** : la rédaction est opposable à partir de la
  publication de l'arrêté qui étend le **texte qui l'a introduite**, et non
  le texte qui la contient. Le texte introducteur est l'avenant du lien
  `CREE`/`MODIFIE`, à défaut le texte contenant pour une première
  rédaction. La date se lit dans le libellé, le titre ou le libellé du lien
  de création. Une rédaction historique est non déterminable ; une réponse
  alternative, selon la règle du texte, permet de suivre DATA-01. Une
  exclusion ou une réserve signalée dans l'article rend la question non
  déterminable : la réponse serait partielle.

Trois recoupements indépendants tiennent au chiffre près : le corpus relu
compte 308 197 articles et 45 226 textes, comme la base ; ses chroniques
sont 277 739, comme au §2.3 de [`02`](02_these_et_architecture.md) ; les
articles en collision exacte inter-IDCC sont 16 855, comme au §2.4.

**La vérité a été corrigée cinq fois avant d'être figée.** Chaque
correction vient d'un écart examiné un par un, entre la vérité et (c), puis
entre la vérité et Légifrance. Elles sont consignées ici parce qu'elles
disent où une vérité « évidente » se trompe :

| Correction | Trouvée par | Effet |
|---|---|---|
| Désignation à la date, et non par le dernier numéro | premiers écarts avec (c), en S1 surtout, où `pit` avait raison | questions mal posées retirées |
| Rédaction remplacée sans fin, close par sa remplaçante | écart avec (c) | vérité moins prudente |
| Intervalle inversé indécidable seulement entre ses bornes | examen de l'échantillon de vérification | vérité moins prudente |
| Date d'extension lue dans le lien de création | Légifrance (« Création Accord national 1982-02-12 … étendu par arrêté du 5 avril 1982 JONC 29 avril 1982 ») | vérité moins prudente |
| Exclusion ou réserve signalée dans l'article | Légifrance (réserves en note sous certains articles d'un avenant) | vérité plus prudente |

**Vérification sur Légifrance**, sur 25 questions tirées à raison de 5 par
strate (`bench verif`) : article, état, période de vigueur, texte
modificateur, et pour les non adhérents la mention d'extension du texte
introducteur.

| Résultat | Questions |
|---|---|
| concordant | 19 |
| partiel : l'état concorde, la page n'affiche pas les dates ou l'extension | 5 (S1-010, S2-024, S2-038, S4-016, S4-027) |
| non concluant : article introuvable dans une page de 270 000 caractères | 1 (S1-004) |
| discordant | 0 |

Cette vérification valide la *lecture* de la source ; elle ne valide pas
les règles juridiques. Celles-ci, R4 surtout, sont à faire relire par un
juriste.

## 4. Les conditions

- **(a) LLM seul** : Claude Sonnet 5.5 (`claude-sonnet-5-5`), appelé par
  `claude -p` sur le compte, sans API facturée (§8.1). Une invocation par
  question, sans aucun outil, effort `medium`, sortie contrainte par un
  schéma JSON. Sans document, donc sans identifiant d'article : sa rédaction
  est notée sur la date d'entrée en vigueur. Pas de modèle de repli en cas
  de refus : un repli ferait répondre un autre modèle que celui évalué.
- **(b) RAG naïf** : BM25 (FTS5 de SQLite) sur les 308 197 rédactions, sans
  filtre, avec la question rédigée pour requête ; les 8 premiers extraits
  (1 500 caractères de texte chacun) vont au même modèle, par la même
  invocation isolée. Chaque extrait
  porte ses métadonnées en clair (convention, texte, sections, état, dates de
  vigueur). On mesure ainsi l'absence de filtre, pas l'absence
  d'information. Index propre au banc, hors de la base.
- **(c) la base** : `pit` par son API publique, sans modèle. L'adaptateur
  ([`base_pit.py`](../juris/eval/base_pit.py)) lit en plus les `parents` des
  nœuds pour retrouver texte et section. Il répond « non déterminable » si
  la désignation recouvre plusieurs chroniques dans la base, ou si `pit`
  signale une vigueur indécidable (depuis ACCES-03, y compris un trou, un
  chevauchement ou des bornes inversées consignés qui couvrent la date).

**Rappel du RAG à k = 8, mesuré sans modèle.** Le modèle de (b) ne peut
désigner que ce qu'il reçoit. Dans 38 % des cas, la rédaction attendue n'est
pas parmi les 8 extraits.

| Strate | Rédaction attendue récupérée | Une rédaction de la bonne chronique |
|---|---|---|
| S1 | 21/40 (52 %) | 26/40 (65 %) |
| S2 | 22/40 (55 %) | 22/40 (55 %) |
| S3 | 26/40 (65 %) | 26/40 (65 %) |
| S4 | 28/40 (70 %) | 28/40 (70 %) |
| S5 | 17/24 (71 %) | 28/40 (70 %) |
| total | 114/184 (62 %) | 130/200 (65 %) |

## 5. Résultats

Métriques :

- *réponse juste* : bonne issue et, si la vérité désigne une rédaction,
  la bonne. « Applicable » pour un adhérent, sans dire laquelle, ne suffit
  pas.
- *affirmation fausse* : réponse affirmative dont l'issue est fausse, ou qui
  désigne une autre rédaction. C'est l'erreur que l'utilisateur ne voit pas.
- *réponse incomplète* : bonne issue, aucune rédaction désignée.
- *issue exacte* (toutes questions), *rédaction exacte* (vérité établissant
  la rédaction), *opposabilité exacte* (non adhérents, vérité déterminée).
- *abstention correcte* et *réponse au lieu d'abstention* (vérité non
  déterminable) ; *abstention à tort* (vérité déterminée).

Pour (a), qui n'a pas d'identifiants, la rédaction est jugée sur sa date
d'entrée en vigueur.

### Les trois conditions, vérité stricte

(a) et (b) : Claude Sonnet 5.5 (`claude-sonnet-5-5`), effort `medium`,
3 décembre 2026, Claude Code 2.1.334. (c) : base après DATA-01, mode par
défaut. Passages : `a_sonnet_20261203-102114.jsonl` (sha256
`de867550b85c…`), `b_sonnet_20261203-102638.jsonl` (`d45dc3c76931…`),
`c_apres_data01_20261202-182055.jsonl`.

| Strate | Cond. | réponse juste | affirmation fausse | réponse incomplète | issue exacte | rédaction exacte | opposabilité exacte | abstention correcte | réponse au lieu d'abstention | abstention à tort | sans réponse |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | a | 1/40 (2 %) | 5/40 (12 %) | 33/40 (82 %) | 37/40 (92 %) | 1/40 (2 %) | — | — | — | 1/40 (2 %) | 0 |
| S1 | b | 21/40 (52 %) | 3/40 (8 %) | 0/40 (0 %) | 21/40 (52 %) | 21/40 (52 %) | — | — | — | 16/40 (40 %) | 0 |
| S1 | c | 38/40 (95 %) | 0/40 (0 %) | 0/40 (0 %) | 38/40 (95 %) | 38/40 (95 %) | — | — | — | 2/40 (5 %) | 0 |
| S2 | a | 2/40 (5 %) | 4/40 (10 %) | 22/40 (55 %) | 26/40 (65 %) | 3/40 (8 %) | 2/14 (14 %) | — | — | 12/40 (30 %) | 0 |
| S2 | b | 21/40 (52 %) | 3/40 (8 %) | 0/40 (0 %) | 23/40 (58 %) | 21/40 (52 %) | 8/14 (57 %) | — | — | 16/40 (40 %) | 0 |
| S2 | c | 39/40 (98 %) | 0/40 (0 %) | 0/40 (0 %) | 39/40 (98 %) | 40/40 (100 %) | 13/14 (93 %) | — | — | 1/40 (2 %) | 0 |
| S3 | a | 2/40 (5 %) | 4/40 (10 %) | 10/40 (25 %) | 14/40 (35 %) | 2/40 (5 %) | 14/40 (35 %) | — | — | 24/40 (60 %) | 0 |
| S3 | b | 12/40 (30 %) | 2/40 (5 %) | 1/40 (2 %) | 13/40 (32 %) | 26/40 (65 %) | 13/40 (32 %) | — | — | 25/40 (62 %) | 0 |
| S3 | c | 37/40 (92 %) | 1/40 (2 %) | 0/40 (0 %) | 37/40 (92 %) | 39/40 (98 %) | 37/40 (92 %) | — | — | 2/40 (5 %) | 0 |
| S4 | a | 6/40 (15 %) | 3/40 (8 %) | 16/40 (40 %) | 22/40 (55 %) | 6/40 (15 %) | 0/14 (0 %) | — | — | 15/40 (38 %) | 0 |
| S4 | b | 26/40 (65 %) | 0/40 (0 %) | 1/40 (2 %) | 27/40 (68 %) | 27/40 (68 %) | 9/14 (64 %) | — | — | 13/40 (32 %) | 0 |
| S4 | c | 40/40 (100 %) | 0/40 (0 %) | 0/40 (0 %) | 40/40 (100 %) | 40/40 (100 %) | 14/14 (100 %) | — | — | 0/40 (0 %) | 0 |
| S5 | a | 21/40 (52 %) | 19/40 (48 %) | 0/40 (0 %) | 21/40 (52 %) | 1/24 (4 %) | — | 21/40 (52 %) | 19/40 (48 %) | — | 0 |
| S5 | b | 19/40 (48 %) | 21/40 (52 %) | 0/40 (0 %) | 19/40 (48 %) | 17/24 (71 %) | — | 19/40 (48 %) | 21/40 (52 %) | — | 0 |
| S5 | c | 31/40 (78 %) | 9/40 (22 %) | 0/40 (0 %) | 31/40 (78 %) | 24/24 (100 %) | — | 31/40 (78 %) | 9/40 (22 %) | — | 0 |
| **total** | a | 32/200 (16 %) | 35/200 (18 %) | 81/200 (40 %) | 120/200 (60 %) | 13/184 (7 %) | 16/68 (24 %) | 21/40 (52 %) | 19/40 (48 %) | 52/160 (32 %) | 0 |
| **total** | b | 99/200 (50 %) | 29/200 (14 %) | 2/200 (1 %) | 103/200 (52 %) | 112/184 (61 %) | 30/68 (44 %) | 19/40 (48 %) | 21/40 (52 %) | 70/160 (44 %) | 0 |
| **total** | c | 185/200 (92 %) | 10/200 (5 %) | 0/200 (0 %) | 185/200 (92 %) | 181/184 (98 %) | 64/68 (94 %) | 31/40 (78 %) | 9/40 (22 %) | 5/160 (3 %) | 0 |

Selon la règle du texte pour les rédactions historiques (`score --alt`) :
réponses justes (a) 28, (b) 99, (c) 179 ; affirmations fausses (a) 33,
(b) 25, (c) 9. Le classement ne change pas.

**Lecture de (a), le modèle seul.** Il ne connaît pas les rédactions : il
avance une date d'entrée en vigueur 21 fois sur 184, dont 13 justes,
vraisemblablement tirées de la date du texte dans son titre. Le reste du
temps, il répond « applicable » sans rien désigner (81 réponses
incomplètes). Pour un adhérent, c'est presque toujours la bonne issue ;
c'est aussi une réponse sans contenu. Là où la source ne permet pas de
conclure (S5), il affirme 19 fois sur 40.

**Lecture de (b), le RAG naïf.** Le goulot est la recherche, pas le modèle.
Quand la rédaction attendue figure parmi les 8 extraits, Sonnet répond juste
84 fois sur 114 ; quand elle n'y figure pas, 7 fois sur 70. Il s'abstient
alors le plus souvent (70 abstentions à tort au total) : la prudence du
modèle convertit l'échec de la recherche en silence plutôt qu'en erreur.
Ses affirmations fausses se concentrent là où l'information manque dans
l'extrait. Sur les 12 extensions non datées, il répond « applicable » 8
fois : l'extrait dit « étendu », il en déduit « opposable ». C'est le piège
du §2.1 de `02`, mesuré. Sur les 25 questions S3 posées avant l'extension,
il ne trouve « non opposable » que 5 fois.

**Stabilité.** Les 10 questions du pilote ont été reposées dans la passe
complète. Même issue 9 fois sur 10 pour (a) comme pour (b) ; réponse
identique (issue, rédaction, date) 8 fois pour (a), 9 fois pour (b). Une
seule passe par condition : les écarts de quelques points entre conditions
voisines ne sont pas significatifs, les écarts du tableau le sont.

**Consommation.** Aucune API facturée. (a) : 462 000 jetons d'entrée,
113 000 de sortie dont 54 000 de réflexion ; (b) : 1 071 000 et 95 000 dont
27 000. Valeur indicative au tarif public : 2,11 $ et 4,22 $. Médiane
d'une invocation : 4,7 s pour (a), 3,5 s pour (b) ; une passe de 200 prend
environ 5 minutes avec 4 invocations en parallèle. Aucune erreur ni
nouvelle tentative. L'appel annexe de Claude Code (Haiku) figure dans les
comptes.


### (c) base d'avant DATA-01

| Strate | issue exacte | rédaction exacte | opposabilité exacte | abstention correcte | réponse au lieu d'abstention | abstention à tort |
|---|---|---|---|---|---|---|
| S1 | 38/40 (95 %) | 38/40 (95 %) | — | — | — | 2/40 (5 %) |
| S2 | 39/40 (98 %) | 40/40 (100 %) | 13/14 (93 %) | — | — | 1/40 (2 %) |
| S3 | 37/40 (92 %) | 39/40 (98 %) | 37/40 (92 %) | — | — | 2/40 (5 %) |
| S4 | 40/40 (100 %) | 40/40 (100 %) | 14/14 (100 %) | — | — | 0/40 (0 %) |
| S5 | 32/40 (80 %) | 24/24 (100 %) | — | 32/40 (80 %) | 8/40 (20 %) | — |
| **total** | **186/200 (93 %)** | 181/184 (98 %) | 64/68 (94 %) | 32/40 (80 %) | 8/40 (20 %) | 5/160 (3 %) |

Les 14 écarts, lus un par un :

| Famille | Questions | Ce que fait `pit` | Nature |
|---|---|---|---|
| Avenant étendu après la date | S3-004 | rend opposable une rédaction introduite par un avenant étendu le 1ᵉʳ juin 2024, à partir de l'extension de la convention qui la contient | **affirmation fausse** : DATA-07 |
| Trou dans la chronique | S5-034 à S5-039 (6) | « aucune rédaction en vigueur » | **affirmation là où la source se contredit** : `in_force` ne voit pas les trous que `timeline` signale |
| Intervalle inversé, entre ses bornes | S5-027, S5-030 | « aucune rédaction en vigueur » | idem ; la base neutralise la fin incohérente et oublie l'anomalie |
| Extension datée ailleurs que dans le libellé | S2-003, S3-018 | « extension non datée » | abstention à tort : la date est dans le lien de création |
| Section imbriquée | S1-037, S3-001 | « désignation ambiguë » | abstention à tort : la base ne garde que le premier niveau de section |
| Rédaction remplacée sans fin | S1-014 | « vigueur indéterminable » | abstention à tort : la remplaçante est entrée en vigueur avant |

Lecture : sur ce banc, la base se trompe rarement en affirmant (9 fois sur
200), et presque toujours sur des anomalies de la source qu'elle a
consignées sans les faire valoir dans `in_force` (corrigé par ACCES-03,
plus bas). Son erreur d'opposabilité
est rare *dans le tirage* parce que 60 des 68 questions déterminées pour un
non adhérent passent par le texte contenant ; le §6 la mesure sur le fonds.

### (c) base d'après DATA-01

Base partagée rejouée le 2 décembre à 18 h 07 (sha256 `f69175340877…`) :
extension héritée du texte pour les rédactions historiques (ADR 0004), et
grammaire de DATA-04. Deux modes de l'adaptateur, notés contre la vérité
stricte et contre la réponse alternative des rédactions historiques :

| Mode de (c) | vérité stricte | vérité alternative (règle du texte) |
|---|---|---|
| défaut : extension héritée non déterminable | 185/200 | 179/200 |
| `--include-inherited` : extension héritée opposable | 183/200 | 179/200 |

Seules 3 questions changent par rapport à la base d'avant, toutes des
rédactions historiques pour un non adhérent (S5) :

- **S5-024** : l'extension héritée est postérieure à la date. `pit` répond
  « non opposable » dans les deux modes : juste selon la règle du texte,
  affirmation selon la vérité stricte.
- **S5-015** : en mode hérité, « applicable », comme la règle du texte.
- **S5-019** : en mode hérité, « applicable ». Les deux vérités
  s'abstiennent, car l'article signale lui-même une exclusion de
  l'extension, que l'héritage ne lit pas.

Les 9 autres rédactions historiques du tirage n'ont pas de date héritée :
la base n'en trouve que si le texte contenant porte une extension datée,
alors que la règle du texte en trouve davantage (lien de création, avenant
introducteur). Sur ce banc, DATA-01 change peu de chose ; sa portée se lit au
§2.6 de `02`, sur le fonds.

### (c) après ACCES-03 : fenêtres consignées lues à la date

Base : copie de `agents/ACCES-01.sqlite` (base du 2 décembre et index
plein texte), rejouée par `build` sans `--force` avec l'étage 3 de DATA-06
(4 440 anomalies `chevauchement`, 2 756 `trou`, 858 `validite_inversee`) :
`agents/ACCES-03.sqlite`, sha256 `3744b3b6e217…`. Le code d'avant, sur cette
base, rend exactement la passe de référence (185/200, mêmes 200 réponses) :
le rejeu de l'étage 3 ne change rien à lui seul. Passes sous
`eval/pit_v1/agents/ACCES-03/`, décision 0013.

| Mode de (c) | vérité stricte : justes | affirmations fausses | vérité alternative : justes | affirmations fausses |
|---|---|---|---|---|
| référence d'après DATA-01 (`c_apres_data01_…182055`) | 185/200 | 10 | 179/200 | 9 |
| ACCES-03, défaut (`c_ACCES-03_final_…201150`) | **193/200** | **2** | 187/200 | 1 |
| ACCES-03, `--close-by-successor` (règle R2) | 194/200 | 2 | 188/200 | 1 |
| ACCES-03, `--include-inherited` | 191/200 | 4 | 187/200 | 2 |
| ACCES-03, `--ignore-anomalies` (code d'avant) | 185/200 | 10 | 179/200 | 9 |

Questions qui changent en mode par défaut, toutes en S5 :

| Question | Vérité | Avant | Après |
|---|---|---|---|
| S5-034, -035, -036, -037, -038, -039 | non déterminable : trou | « aucune rédaction en vigueur » (**affirmation fausse**) | non déterminable, motif `trou_dans_la_chronique` ; la date tombe chaque fois dans la fenêtre consignée |
| S5-027 | non déterminable : bornes inversées | « aucune rédaction en vigueur » (**affirmation fausse**) | non déterminable, `validite_inversee` (fin 0098-12-31, début 1998-05-15) |
| S5-030 | idem | idem (**affirmation fausse**) | non déterminable, `validite_inversee` (fin 2000-05-26, début 2001-07-01) |
| S5-033, S5-040 | non déterminable : chevauchement | non déterminable, « plusieurs rédactions en vigueur » | non déterminable, motif `chevauchement` : même issue, pour la bonne raison ; une désignation qui n'en verrait qu'une ne serait plus affirmée |

Avec `--close-by-successor`, une question de plus : **S1-014** passe
d'« non déterminable » (abstention à tort) à la rédaction attendue ; sa
devancière `REMPLACE` sans fin est close par l'entrée en vigueur de
celle-ci. La vérité y arrive par un autre chemin, sa règle des bornes
inversées (la devancière porte `validite_inversee:2001-09-01>2001-07-20`) :
rejouée sur les 200 questions, la clôture par la suivante ne décide d'aucune
vérité. Les six questions « sortie de vigueur sans date de fin » restent
non déterminables : leur suivante a le même début, R2 ne s'applique pas.
Calibration de R2 contre la source au §3.4 de `02` ; non appliquée par
défaut.

Restent deux affirmations fausses : S3-004 (avenant étendu après la
convention, DATA-07) et S5-024 (extension héritée postérieure à la date :
juste selon la règle du texte, fausse selon la vérité stricte).

```bash
.venv/bin/python scripts/banc.py bench run -c c --db $JURIS_DATA_ROOT/derived/agents/ACCES-03.sqlite --tag ACCES-03_final
.venv/bin/python scripts/banc.py bench score --run-c …/agents/ACCES-03/c_ACCES-03_final_20261206-201150.jsonl
```

**Base d'intégration (2026-12-06).** Les vagues 1 et 2 réunies sur une base
rebâtie de bout en bout : KALI rejoué par `build --force` avec l'étage 1 de
DATA-07, puis LEGI (DATA-08), étage 3 de DATA-06, index FTS
(`agents/integration.sqlite`, 516 281 nœuds), code de `pit` d'ACCES-03. Les
corrections s'additionnent sans interférer : S3-004 devient juste par la
datation de l'avenant créateur (DATA-07), les huit S5 par les fenêtres
consignées (ACCES-03).

| Mode de (c) | vérité stricte : justes | affirmations fausses |
|---|---|---|
| référence d'après DATA-01 (`c_apres_data01_…182055`) | 185/200 | 10 |
| intégration, défaut (`c_integration_20261206-202325`) | **194/200** | **1** |
| intégration, `--include-inherited` (`c_integration_herite_…202326`) | 192/200 | 3 |
| intégration n° 2, avec DATA-05 et DATA-03 (`c_integration2_…`) | 194/200 | 1 |
| intégration n° 3, avec DATA-10 (`c_integration3_…`) | 194/200 | 1 |

La base d'intégration n° 2 (KALI rejoué avec la nouvelle identité des liens
de DATA-03, accords `TI` de DATA-05, 138 176 renvois résolus à l'étage 4,
1 640 558 arêtes) donne la même note : rien de ce qu'ajoutent DATA-05 et
DATA-03 ne touche les réponses de (c), et le rejeu suivant n'écrit aucune
ligne aux étages 2, 3 et 4. La n° 3 ajoute `Scope` v2 (DATA-10 : 18 010
rattachements dérivés, textes attachés visibles sous leur seconde convention) :
même note, rejeux sans écriture aux étages 2, 3, 4 et 6.

Reste une affirmation fausse, S5-024 (extension héritée postérieure à la
date : juste selon la règle du texte, fausse selon la vérité stricte). Les
cinq autres écarts sont des abstentions à tort (S1-014, que règle R2 en
option rattrape, et quatre en S1 à S3). Passes sous
`eval/pit_v1/agents/integration/`.

```bash
.venv/bin/python scripts/banc.py bench run -c c --db $JURIS_DATA_ROOT/derived/agents/integration.sqlite --tag integration
.venv/bin/python scripts/banc.py bench score --run-c …/agents/integration/c_integration_20261206-202325.jsonl
```

**Après DATA-10 (2026-12-06) : textes attachés listés sous `--idcc`.**
Copie de la base d'intégration rebâtie (`build --fond kali --force`, puis
`--fond legi --force`) avec l'étage 1 et l'étage 6 de DATA-10 (décision
0010) ; `pit --idcc X` y voit, par défaut, les articles dont le texte figure
dans le conteneur de X sans qu'ils le désignent. Passe
`agents/DATA-10/c_DATA-10_20261206-214522.jsonl` (sha256 `5be0b4c5c1c7…`) :
**194/200, 1 affirmation fausse** (S5-024), les 200 réponses identiques à
celles de l'intégration (issue, rédaction, date), contextes compris (mêmes
rédactions retenues et non déterminables). La clé (IDCC, numéro) de 33
questions voit des articles attachés (jusqu'à 299 en vigueur sous 1597/« 3 ») ;
aucun n'est du texte que la question désigne, et l'adaptateur de (c) filtre
par le texte : le banc v1 ne mesure donc pas l'effet de ces ajouts sur une
réponse en langue naturelle, qui reste à mesurer (EVAL-02). Sous 1710/« 5 »
et 1325/« 1er », les articles attachés sont plus nombreux que ceux de la
convention (6 contre 1, 5 contre 4).

```bash
.venv/bin/python scripts/banc.py bench run -c c --db $JURIS_DATA_ROOT/derived/agents/DATA-10.sqlite --tag DATA-10
.venv/bin/python scripts/banc.py bench score --run-c …/agents/DATA-10/c_DATA-10_20261206-214522.jsonl
```

## 6. Audit de l'étage 2 sur le fonds entier

Le tirage est petit ; une famille d'erreurs rare dans 200 questions peut
peser dans le fonds. Pour chacune des 151 201 rédactions en vigueur et
étendues, on compare la date d'opposabilité de la base (`ext_start`) à celle
de la règle R4 (`bench audit-extension`, base d'avant DATA-01) :

| Catégorie | Rédactions | Lecture pour un non adhérent |
|---|---|---|
| accord, date | 108 784 (71,9 %) | |
| accord, pas de date | 7 184 (4,8 %) | |
| base sans date, vérité datée | 20 143 (13,3 %) | `pit` s'abstient alors que la source date : libellé d'un lien de l'article, surtout de création, 13 858 ; titre du texte 3 211 ; libellé du texte, surtout d'un avenant introducteur, 3 074 |
| base datée, vérité non | 8 800 (5,8 %) | `pit` affirme là où la vérité s'abstient (exclusion signalée dans l'article, introducteur inconnu) |
| **base plus tôt que la vérité** | **6 278 (4,2 %)** | `pit` rend opposable avant la publication de l'extension qui compte : avenant introducteur 5 143, ancienne grammaire du libellé 1 135 |
| base plus tard | 12 | |

Sur les 6 278 rédactions de la ligne « base plus tôt », 1 842 sont entrées
en vigueur après l'extension retenue par la vérité : aucune date n'y produit
d'erreur. Pour les 4 436 autres, la fenêtre où `pit` affirme une obligation
qui n'existait pas encore dure **91 jours** en médiane. Sur les 1 135 cas
de grammaire, la base a pris la date de l'arrêté faute de lire la
publication. 1 127 (« JONC », « JO du », « JORF du ») sont corrigés par
DATA-04 (`d4cf509`) au prochain rejeu de l'étage 2 ; 8 restent, sur une
coquille de la source (« 29 aôut 2000 »). Les 5 143 cas d'avenant relèvent
de DATA-07, qui en compte 3 428 par un autre chemin (arêtes `modifie` de la
base) : deux méthodes indépendantes, même ordre de grandeur.

**Après DATA-07** (2026-12-06, copie de la base rejouée avec la datation par
l'avenant créateur) : la ligne « base plus tôt que la vérité » passe de
5 158 (base d'après DATA-01) à **13**, dont aucune par un avenant ; « accord,
date » de 109 931 à 115 075. Détail et méthode au §2.6 de
[`02`](02_these_et_architecture.md).

Les 20 143 rédactions « base sans date » sont le second résultat : sur les
27 327 rédactions étendues que le §2.2 de `02` déclare non datées, la source
en date les trois quarts, surtout dans le libellé du lien de création de
l'article.

## 7. Limites

- **Échantillon** : 40 questions par strate donnent un intervalle de
  confiance à 95 % d'environ ±15 points sur une proportion ; ±7 points sur
  le total. Les écarts entre strates d'une même condition sont à lire avec
  cette marge.
- **Règles contestables**, à soumettre à un juriste : un trou dans une
  chronique vaut « non déterminable », et non « aucune rédaction » (`pit`
  l'applique depuis ACCES-03) ; une
  rédaction historique est non déterminable pour un non adhérent (réponse
  alternative fournie) ; une exclusion partielle rend l'article non
  déterminable.
- **R2 au-delà de `REMPLACE` et `MODIFIE`** : la vérité clôt par la suivante
  toute rédaction sortie de vigueur sans date de fin. Là où la source date
  la fin, elle tombe sur le début de la suivante pour 89 à 93 % des
  `REMPLACE` et `MODIFIE`, mais pour 16 à 36 % seulement des `ABROGE`,
  `PERIME` et `DENONCE` (§3.4 de `02`). Aucune question du tirage n'en
  dépend ; la règle est à restreindre si la vérité est regénérée.
- **Chevauchements à fin ouverte** : deux rédactions de même chronique en
  vigueur à fins ouvertes ne sont pas consignées par l'étage 3 (380
  chroniques aujourd'hui, dont 350 couples `VIGUEUR_ETEN` /
  `VIGUEUR_NON_ETEN` de même début). La vérité les tient pour non
  déterminables ; `pit` les liste toutes deux et l'adaptateur s'abstient.
  Aucune question du tirage n'en relève.
- **Question non posée** : pour un non adhérent, quand la rédaction en
  vigueur n'est pas encore étendue, la rédaction antérieure étendue a pu
  continuer de s'imposer. Le banc v1 demande si la rédaction *en vigueur*
  était opposable.
- **Base mouvante** : DATA-01 rejouait l'étage 2 pendant cette tâche.
  L'audit du §6 et la première passe de (c) portent sur une copie figée
  d'avant DATA-01 (`base_avant_data01.sqlite`) ; la passe finale de (c), sur
  la base rejouée, dont l'empreinte est notée au §5.
- **Accords à durée déterminée** : la vérité, comme la base, lit la fin
  d'une rédaction dans `DATE_FIN`. Un accord conclu pour une durée
  déterminée peut avoir cessé de produire effet sans que la source le
  dise. Au pilote, le modèle de (b) a lu dans un article voisin que
  l'avenant de S2-001 courait jusqu'au 31 décembre 2024, et a répondu
  « aucune rédaction en vigueur » au 14 mars 2026. Il a peut-être raison :
  c'est le genre d'information en langue naturelle que l'étage 5 doit
  qualifier. Non mesuré.
- **Listes de suppression** : `build` ne lit pas les
  `liste_suppression_kali.dat` des deltas. Les 27 suppressions du miroir
  visent des identifiants déjà absents de l'instantané : aucun effet
  aujourd'hui, mais un risque latent. *Lues et appliquées depuis DATA-17
  (décision 0027) : les 27 lignes ne touchent aucun nœud, banc (c)
  inchangé.*

## 8. Faire tourner (a) et (b) sans l'API payante

**Décidé le 3 décembre 2026 (Reda)** : `claude -p` en Sonnet, pilote de 10
questions d'abord. Les autres méthodes restent consignées ci-dessous.

Consigne de Reda (2 décembre 2026) : ne pas passer par l'API facturée au
jeton, mais faire travailler les agents Claude Code du compte ou un LLM
local. Trois méthodes, avec ce qui a été
vérifié pour chacune ; 8.1 a servi aux passes de (a) et (b).

### 8.1 Claude Code en mode non interactif (`claude -p`), sur le compte

Une invocation par question, lancée depuis un répertoire vide (ni
`CLAUDE.md` ni mémoire de projet), sans outil ni serveur MCP ni réglage :

```bash
claude -p --model <modèle> --effort medium --tools "" --strict-mcp-config \
  --disable-slash-commands --no-session-persistence --setting-sources "" \
  --system-prompt "$SYSTEME" --json-schema "$SCHEMA" --output-format json < question.txt
```

Essai sur une question (S1-001, condition (a), Sonnet), Claude Code
2.1.334 : réponse en 6,7 s, conforme au schéma (`structured_output`),
2 373 jetons d'entrée, 488 de sortie dont 234 de réflexion. Claude Code
ajoute un appel Haiku annexe (1 421 jetons d'entrée, 23 de sortie).

**Ce que ça coûte.** Le compte est connecté par claude.ai (offre Team), sans
clé API. Les appels consomment l'allocation d'usage du siège, partagée avec
les sessions interactives, et ne sont pas facturés au jeton. Le coût affiché
(0,0145 $) est indicatif, calculé au tarif public. Une facture n'apparaît
que si l'organisation a activé le dépassement payant au-delà des limites,
ce qui se vérifie dans les réglages admin de claude.ai. Le risque réel est
d'épuiser l'allocation et de bloquer les autres sessions : Sonnet la
ménage davantage qu'Opus.

- **Pour le banc** : chaque question part dans un contexte neuf, donc sans
  contamination entre questions. Aucun outil n'est disponible : l'agent ne
  peut lire ni la vérité ni le corpus. La sortie JSON donne le modèle exact
  (`modelUsage`), la consommation et la durée. Le tout se scripte,
  s'enregistre au fil de l'eau et se relance.
- **Limites** : quotas et débit de l'abonnement ; le prompt système est
  remplacé mais l'enveloppe reste Claude Code (sortie structurée par un
  outil interne, appel annexe) ; un alias de modèle (`sonnet`, `opus`) se
  résout au modèle courant, qu'il faut consigner à chaque passe.
- **Mesuré** : 2 × 200 invocations, médiane 3,5 à 4,7 s, environ 5 min par
  passe avec 4 invocations en parallèle (§5).

### 8.2 Sous-agents d'une session Claude Code

Méthode courante pour des extractions en lot, par des sous-agents Sonnet
de Claude Code, sans API externe : un script prépare un lot JSON
autoportant ; chaque sous-agent lit son lot et écrit un fichier de sortie,
qu'un script déterministe valide ensuite.

- **Pour le banc** : le circuit lot, sortie, validation transpose tel quel ;
  mêmes quotas que 8.1.
- **Limites pour une évaluation** : plusieurs questions par contexte (une
  réponse peut influencer la suivante) ; des outils disponibles, dont la
  lecture de fichiers, par exemple `questions_v1.jsonl` qui contient la
  vérité ; une passe moins scriptable, donc moins rejouable. Bon pour
  extraire, moins pour mesurer. 8.1 en garde les avantages sans ces défauts.

### 8.3 LLM local (Ollama)

Un adaptateur à fournisseur unique suffit : Ollama par défaut, Anthropic
en option. Modèles candidats : `qwen3.5:9b` comme juge et `phi4-mini` pour
l'agent de questions.

**Constaté sur cette machine (tempranillo, RTX 4060 8 Go), sans rien
modifier, à la demande de Reda :**

- le service `ollama` redémarre en boucle (près de 9 900 fois) : l'utilisateur
  `ollama` ne traverse pas le dossier personnel (droits 750), alors que
  `OLLAMA_MODELS` pointe dans ce dossier ;
- ce répertoire a ses manifestes (qwen3:4b, mistral, phi4-mini, Lucie-7B…)
  mais **aucun fichier de poids** (`blobs/` vide) : il faudrait retélécharger
  les modèles ;
- `qwen3.5:9b` n'y figure pas ; il est peut-être sur l'autre machine (« tp »).

Un modèle local mesure autre chose que (a) avec Claude : ce que vaut un
modèle qui tient sur une machine de cabinet. Ce serait une condition
supplémentaire, pas un remplacement.

### 8.4 Pour mémoire : l'API facturée

Estimation pour une passe des 200 questions avec `claude-opus-5-5` (4 $ /
20 $ le million de jetons d'entrée / de sortie), entrée à 3,2 caractères
par jeton, sortie de 600 à 3 000 jetons par réponse : **3,90 à 13,50 $ en
lot** (−50 %), 7,80 à 27,00 $ requête par requête ; (a) ≈ 760 jetons
d'entrée par requête, (b) ≈ 3 000. Cette voie n'est plus codée :
[`llm.py`](../juris/eval/llm.py) n'appelle que `claude -p`, et retire
`ANTHROPIC_API_KEY` de l'environnement de chaque invocation.

## 9. Banc v2 : langue naturelle

**État au 7 décembre 2026 (EVAL-02).** Les 200 questions du v1, rédigées en
langue naturelle par des gabarits déterministes, avec la même vérité, sont
figées. Les trois conditions ont tourné sur les 200 questions, avec Claude
Sonnet 5.5 par `claude -p` : (a) LLM seul ; (b) RAG naïf ; (d) LLM avec les
six outils du serveur MCP et le skill, sur la base d'intégration. (a) et (b)
ont tourné une seconde fois avec le prompt et le schéma du v1. Décision
[0020](decisions/0020-banc-v2-langue-naturelle.md), prise en autonomie, à
valider par Reda.

**En une ligne.** Sur les 200 questions rédigées, le modèle muni des outils
de la base répond juste 188 fois et affirme à tort 5 fois. Le RAG naïf
répond juste 87 fois et affirme à tort 29 fois. Le modèle seul répond juste
37 fois et affirme à tort 6 fois, en s'abstenant presque toujours. La base
seule faisait 194 et 1 sur la forme structurée. Le passage à la langue
naturelle coûte 6 réponses justes (7 perdues, 1 gagnée) et ajoute
4 affirmations fausses. Toutes ces questions sauf une désignent l'article
par une section, le plus souvent de deuxième niveau ou plus, que la base ne
garde pas ; la dernière, par un numéro inhabituel (« 1.8.4 d »).

### 9.1 Reproduire

Tout est écrit sous `JURIS_DATA_ROOT/eval/pit_v2/` ; le code est
[`banc_nl.py`](../juris/eval/banc_nl.py), à côté de `bench.py`, qu'il ne
modifie pas.

```bash
.venv/bin/python scripts/banc.py banc_nl questions        # rédige, relit et fige les 200 questions (≈ 5 s)
.venv/bin/python scripts/banc.py banc_nl retrieval        # rappel du RAG naïf, sans modèle (≈ 5 min)
.venv/bin/python scripts/banc.py banc_nl run -c d --execute --limit 10 --tag pilote    # pilote : 2 par strate
R=$JURIS_DATA_ROOT/eval/pit_v2/runs
.venv/bin/python scripts/banc.py banc_nl run -c a --execute --out $R/a_sonnet_20261207.jsonl
.venv/bin/python scripts/banc.py banc_nl run -c b --execute --out $R/b_sonnet_20261207.jsonl
.venv/bin/python scripts/banc.py banc_nl run -c d --execute --budget-usd 1.5 --out $R/d_sonnet_20261207.jsonl
.venv/bin/python scripts/banc.py banc_nl run -c a --execute --variante v1 --out $R/a_sonnet_promptv1_20261207.jsonl
.venv/bin/python scripts/banc.py banc_nl run -c b --execute --variante v1 --out $R/b_sonnet_promptv1_20261207.jsonl
.venv/bin/python scripts/banc.py banc_nl score --run-a $R/a_sonnet_20261207.jsonl \
    --run-b $R/b_sonnet_20261207.jsonl --run-d $R/d_sonnet_20261207.jsonl --par-mode --conso
.venv/bin/python scripts/banc.py banc_nl compare --run-d $R/d_sonnet_20261207.jsonl \
    --ref-d $R/c_integration_v2ref_20261207-111757.jsonl
.venv/bin/python scripts/banc.py banc_nl outils --run-d $R/d_sonnet_20261207.jsonl
.venv/bin/python scripts/banc.py banc_nl ecarts --run-d $R/d_sonnet_20261207.jsonl --justifications
# ablation du §9.4 : --variante v1 | sans_provenance | sans_precision, --texte-v1 (forme du v1)
.venv/bin/python scripts/banc.py banc_nl run -c a --execute --limit 10 --variante sans_provenance --tag pilote_sans_provenance
# (c), référence de (d) : écrit sous pit_v1/runs/, déplacé sous pit_v2/runs/
.venv/bin/python scripts/banc.py bench run -c c --db $JURIS_DATA_ROOT/derived/agents/integration.sqlite --tag integration_v2ref
```

`run` reprend une passe interrompue (`--out` sur le même fichier) : chaque
réponse est écrite dès qu'elle arrive, et une limite d'usage du compte arrête
la passe sans consigner la question en cours (code de sortie 3). Au plus deux
invocations en parallèle.

### 9.2 Les questions

**Mêmes 200 questions, même vérité, autre forme.** Chaque question du v1
garde son identifiant, sa date, son employeur, sa réponse attendue
(`attendu`, `attendu_alt`) et ses preuves ; seul change le texte que voient
les conditions. Fichier `pit_v2/questions_v2.jsonl`, sha256
`9e4a301e127e…`, dérivé de `questions_v1.jsonl` (`5e93db1b7a9b…`) ; graine
`20261207`.

**Production : gabarits déterministes, sans modèle** (décision
[0020](decisions/0020-banc-v2-langue-naturelle.md)). Pour chaque question,
une graine tirée de son identifiant choisit :

| Variante | Valeurs | Questions |
|---|---|---|
| qui parle | l'employeur (« nous ») ; un conseil (« mon client ») | 139 ; 61 |
| adhésion | dite (« Nous adhérons à une organisation patronale signataire ») ; sous-entendue (« Nous cotisons au syndicat d'employeurs signataire », « Nous n'avons jamais adhéré à un syndicat d'employeurs ») | 96 ; 104 |
| date | « au 10 juillet 2026 » ; « à la date du 10/07/2026 » ; celle d'un événement (« Les faits se sont produits le… », « Un contrôle de l'inspection du travail porte sur notre situation au… ») | 76 ; 59 ; 65 |
| ordre | contexte puis question ; question puis contexte | 98 ; 102 |
| article | par son titre (« l'article « Durée de l'accord » ») ; titre et section de tête ; par sa section (« l'article de la partie « Cotisations » ») ; par son numéro ; numéro et sections | 95 ; 9 ; 41 ; 53 ; 2 |

La date reste toujours exacte : une date relative (« il y a trois ans »)
dépendrait du jour de la question et changerait la vérité. La convention est
nommée comme un utilisateur la nomme (« la convention collective des
sociétés d'assistance »), avec son IDCC, qui figure sur le bulletin de paie ;
un avenant ou un accord, par son titre court.

**L'article est désigné par son sujet quand c'est possible** : 145 questions
sur 200. Par ordre de préférence, le titre de la rédaction qui désigne
l'article à la date (R1), le titre avec la section de tête, l'intitulé de la
section la plus fine, puis le numéro seul, puis le numéro et les sections (la
désignation du v1). Un sujet n'est retenu que s'il ne désigne, dans le même
texte et à la même date, aucun autre article en vigueur ou de vigueur
indécidable ; sinon on passe au suivant. Cette unicité se vérifie dans le
corpus relu du banc (`corpus_xml`), jamais dans la base évaluée. Un intitulé
sans contenu (« Chapitre VII », « Article 3 ») ou de plus de 90 caractères
n'est pas un sujet.

| Strate | titre | titre et section | section | numéro | numéro et sections |
|---|---|---|---|---|---|
| S1 | 16 | 2 | 17 | 5 | 0 |
| S2 | 21 | 3 | 11 | 5 | 0 |
| S3 | 24 | 0 | 0 | 16 | 0 |
| S4 | 21 | 1 | 0 | 18 | 0 |
| S5 | 13 | 3 | 13 | 9 | 2 |

Des 41 questions désignées par une section, 22 citent une section de
deuxième niveau ou plus. La base ne garde que le premier niveau (§3.4 de
`02`) : ces intitulés ne sont ni dans `chemin` ni dans l'index plein texte.

**Relecture** (`verifier`), avant de figer : la date se relit hors des
titres cités et vaut celle du v1 ; l'IDCC y figure une fois ; l'adhésion se
lit dans une formule du catalogue, et dans une seule classe ; le numéro, le
titre ou les sections annoncés figurent dans le texte ; la désignation est
unique à la date dans le corpus. 200 questions sur 200 passent ; une seule
qui échoue empêche de figer.

Exemples :

> Nous appliquons la convention collective des industries de l'habillement,
> IDCC 247. Nous n'avons jamais adhéré à un syndicat d'employeurs. Quelle
> version de l'article « Bases de calcul des garanties d'appointements en
> fonction de l'ancienneté » de l'avenant « Salaires » n° 57 du 23 mai 2013
> était en vigueur le 1er novembre 2020, et devions-nous l'appliquer ?
> (S3-036 : titre, adhésion sous-entendue)

> Notre entreprise relève de la convention collective des sociétés
> d'assistance (IDCC 1801). Nous cotisons au syndicat d'employeurs
> signataire. Au 10 juillet 2026, quelle rédaction de l'article de la partie
> « Délai d'ouverture des droits » de la convention était en vigueur, et
> s'appliquait-elle à nous ? (S1-001 : section de deuxième niveau)

**Défauts connus, laissés tels quels** (les passes avaient commencé) :
quatre questions portent un fragment de titre mal coupé, venu de la source.
S1-010 et S5-021 ont une parenthèse ouverte dans le nom de la convention,
S2-033 un numéro d'article « 1, 2, 3 » tel que la source l'écrit, S5-022 un
double espace. La vérité n'en dépend pas.

### 9.3 Les conditions

Même modèle que le v1 : Claude Sonnet 5.5 (`claude-sonnet-5-5`, alias
`sonnet` résolu par `modelUsage`), effort `medium`, Claude Code 2.1.337, par
`claude -p` sur le compte, sans API facturée (`ANTHROPIC_API_KEY` et
`ANTHROPIC_AUTH_TOKEN` retirés de l'environnement). Une question par
invocation, depuis un répertoire vide, sans réglage (`--setting-sources ""`),
sans mémoire, sans session gardée, sortie contrainte par un schéma JSON.

- **(a) LLM seul** : aucun outil (`--tools ""`), aucun serveur MCP.
- **(b) RAG naïf** : l'index BM25 du v1 (`pit_v1/rag_fts.sqlite`, inchangé),
  la question rédigée pour requête, les 8 premiers extraits au modèle, comme
  au v1. Cache propre au v2 (`pit_v2/rag_k8.jsonl`).
- **(d) LLM avec les outils** : le seul serveur `juris` (`--mcp-config`,
  `--strict-mcp-config`), lancé avec le code de ce dépôt (`PYTHONPATH`) sur
  la base d'intégration ouverte en lecture seule
  (`derived/agents/integration.sqlite`, sha256 `f9b38b283a6f…`, modifiée la
  dernière fois le 7 décembre à 10 h 28) ; ses six outils autorisés
  (`--allowedTools`), aucun outil intégré (`--tools ""`) ; le skill
  (`.claude/skills/juris/SKILL.md`, sha256 `76d096e0a29e…`) joint au prompt
  système entre balises `<protocole>`, l'outil `Skill` n'existant pas sans
  outils intégrés ; l'empreinte du texte joint (`a23f4cdfb9c7…`) figure dans
  chaque réponse. Serveur : `outils.py` `7141a990c750…`, `stdio.py`
  `af336a90b8ac…`. Plafond indicatif de 1,50 $ par question
  (`--max-budget-usd`), sept fois le maximum du pilote, contre une boucle.

Pas de condition (c) sur les questions rédigées : un analyseur déterministe
inverserait les gabarits et ne mesurerait rien. La référence de (d) est (c)
sur les questions structurées, même base : rejouée le 7 décembre
(`pit_v2/runs/c_integration_v2ref_20261207-111757.jsonl`), **194/200,
1 affirmation fausse**, comme au §5 ; le fichier est identique, octet pour
octet, à la passe de DATA-10 (sha256 `5be0b4c5c1c7…`).

**Contrat de réponse.** Les trois conditions reçoivent la même tête de
prompt et le même schéma : les quatre issues du v1, plus
`precision_requise` (« il manque à la question une information
indispensable », avec `precision`), et une `provenance` structurée
(identifiant, archive, SHA-256 ; liste vide si rien n'est cité). (d) y
ajoute ses outils et le protocole ; sa `justification` est la réponse
rédigée selon le §5 du skill, celle de (a) et (b) tient en deux phrases,
comme au v1.

**Rappel du RAG à k = 8, sans modèle.** La question rédigée retrouve un peu
moins souvent la rédaction attendue que la question structurée (59 % contre
62 %) :

| Strate | v1 : rédaction attendue | v2 : rédaction attendue | v1 : une rédaction de la chronique | v2 : une rédaction de la chronique |
|---|---|---|---|---|
| S1 | 21/40 | 18/40 | 26/40 | 20/40 |
| S2 | 22/40 | 22/40 | 22/40 | 22/40 |
| S3 | 26/40 | 28/40 | 26/40 | 28/40 |
| S4 | 28/40 | 25/40 | 28/40 | 25/40 |
| S5 | 17/24 | 16/24 | 28/40 | 25/40 |
| total | 114/184 (62 %) | 109/184 (59 %) | 130/200 (65 %) | 120/200 (60 %) |

### 9.4 Le contrat change la réponse : mesuré au pilote

Au premier pilote, (a) a répondu « non déterminable » aux 10 questions, là
où le v1 répondait le plus souvent « applicable ». Avant de lancer les
passes, on a cherché pourquoi, sur les mêmes 10 questions (2 par strate),
condition (a) :

| Prompt et schéma | Forme de la question | applicable | non opposable | aucune rédaction | non déterminable |
|---|---|---|---|---|---|
| v1, passe du 3 décembre | structurée (v1) | 5 | 1 | 0 | 4 |
| v1, rejoué le 7 décembre | structurée (v1) | 5 | 0 | 0 | 5 |
| v1 | rédigée (v2) | 2 | 0 | 0 | 8 |
| v2 sans la provenance | rédigée | 2 | 1 | 1 | 6 |
| v2 sans la précision | rédigée | 0 | 0 | 1 | 9 |
| v2 | structurée | 0 | 0 | 0 | 10 |
| v2 | rédigée | 0 | 0 | 0 | 10 |

Le modèle n'a pas changé (le code du v1 rejoué rend 9 issues sur 10
identiques). Deux effets s'ajoutent : la forme rédigée fait reculer les
affirmations (5 ou 6 → 2 sous le contrat du v1), et **demander la
provenance les supprime** : sur la forme rédigée, 4 affirmations avec la
seule précision, aucune avec la précision et la provenance ; sur la forme
structurée, 5 ou 6 sous le contrat du v1, aucune sous le v2. Le modèle seul,
prié de citer ses sources, constate qu'il n'en a pas et s'abstient : la
provenance agit comme une consigne de prudence. Un premier libellé
(« seulement ce que tu as effectivement sous les yeux ») a été neutralisé
avant les passes ; il donnait le même résultat.

Conséquence pour le banc : le tableau principal (§9.5) met les trois
conditions sous le même contrat v2 ; pour (a) et (b), une seconde passe
complète avec le prompt et le schéma du v1 tels quels sert la comparaison
avec le v1. Dix questions par ligne donnent l'ordre de grandeur ; les deux
passes complètes de (a) le confirment (§9.5, comparaison avec le v1).

### 9.5 Résultats

Passes du 7 décembre 2026, Claude Sonnet 5.5, effort `medium`, Claude Code
2.1.337 : `a_sonnet_20261207.jsonl`, `b_sonnet_20261207.jsonl`,
`d_sonnet_20261207.jsonl` sous `pit_v2/runs/`. 200 réponses chacune, aucune
erreur, aucune nouvelle tentative, aucun plafond atteint (le plus cher : 0,22 $
indicatif). Base d'intégration identique avant et après les passes
(sha256 `f9b38b283a6f…`, modifiée la dernière fois à 10 h 28). Empreintes
des passes : (a) `a8b6ca001de3…`, (b) `b56856c5c1e8…`, (d) `200a61c98484…` ;
contrat v1 : (a) `eb908e5ab0a9…`, (b) `60828c7802b7…`.

#### Les trois conditions sous le même contrat

Métriques du v1 (§5), plus trois colonnes : *précision demandée* (la
réponse réclame une information au lieu de répondre ; elle compte aussi comme
abstention dans les colonnes du v1, puisqu'elle n'affirme rien) ; *sans
provenance* (ni identifiant d'article, ni archive avec empreinte) ;
*provenance vérifiée* (un identifiant cité existe dans le corpus relu, et le
SHA-256 cité, 8 caractères au moins, est le début de celui de son fichier).

| Strate | Cond. | réponse juste | affirmation fausse | réponse incomplète | abstention correcte | abstention à tort | réponse au lieu d'abstention | précision demandée | sans provenance | provenance vérifiée (SHA-256) | sans réponse |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | a | 0/40 (0 %) | 0/40 (0 %) | 1/40 (2 %) | — | 39/40 (98 %) | — | 9/40 (22 %) | 40/40 (100 %) | 0/40 (0 %) | 0 |
| S1 | b | 18/40 (45 %) | 1/40 (2 %) | 0/40 (0 %) | — | 21/40 (52 %) | — | 2/40 (5 %) | 21/40 (52 %) | 0/40 (0 %) | 0 |
| S1 | d | 34/40 (85 %) | 2/40 (5 %) | 0/40 (0 %) | — | 4/40 (10 %) | — | 3/40 (8 %) | 3/40 (8 %) | 37/40 (92 %) | 0 |
| S2 | a | 0/40 (0 %) | 0/40 (0 %) | 1/40 (2 %) | — | 39/40 (98 %) | — | 4/40 (10 %) | 40/40 (100 %) | 0/40 (0 %) | 0 |
| S2 | b | 18/40 (45 %) | 6/40 (15 %) | 0/40 (0 %) | — | 16/40 (40 %) | — | 0/40 (0 %) | 15/40 (38 %) | 0/40 (0 %) | 0 |
| S2 | d | 38/40 (95 %) | 0/40 (0 %) | 0/40 (0 %) | — | 2/40 (5 %) | — | 1/40 (2 %) | 1/40 (2 %) | 39/40 (98 %) | 0 |
| S3 | a | 0/40 (0 %) | 2/40 (5 %) | 1/40 (2 %) | — | 37/40 (92 %) | — | 0/40 (0 %) | 40/40 (100 %) | 0/40 (0 %) | 0 |
| S3 | b | 8/40 (20 %) | 2/40 (5 %) | 0/40 (0 %) | — | 30/40 (75 %) | — | 0/40 (0 %) | 12/40 (30 %) | 0/40 (0 %) | 0 |
| S3 | d | 39/40 (98 %) | 0/40 (0 %) | 0/40 (0 %) | — | 1/40 (2 %) | — | 0/40 (0 %) | 0/40 (0 %) | 40/40 (100 %) | 0 |
| S4 | a | 1/40 (2 %) | 0/40 (0 %) | 1/40 (2 %) | — | 38/40 (95 %) | — | 0/40 (0 %) | 40/40 (100 %) | 0/40 (0 %) | 0 |
| S4 | b | 22/40 (55 %) | 1/40 (2 %) | 0/40 (0 %) | — | 17/40 (42 %) | — | 0/40 (0 %) | 14/40 (35 %) | 0/40 (0 %) | 0 |
| S4 | d | 40/40 (100 %) | 0/40 (0 %) | 0/40 (0 %) | — | 0/40 (0 %) | — | 0/40 (0 %) | 0/40 (0 %) | 40/40 (100 %) | 0 |
| S5 | a | 36/40 (90 %) | 4/40 (10 %) | 0/40 (0 %) | 36/40 (90 %) | — | 4/40 (10 %) | 3/40 (8 %) | 40/40 (100 %) | 0/40 (0 %) | 0 |
| S5 | b | 21/40 (52 %) | 19/40 (48 %) | 0/40 (0 %) | 21/40 (52 %) | — | 19/40 (48 %) | 1/40 (2 %) | 17/40 (42 %) | 0/40 (0 %) | 0 |
| S5 | d | 37/40 (92 %) | 3/40 (8 %) | 0/40 (0 %) | 37/40 (92 %) | — | 3/40 (8 %) | 0/40 (0 %) | 0/40 (0 %) | 39/40 (98 %) | 0 |
| **total** | a | 37/200 (18 %) | 6/200 (3 %) | 4/200 (2 %) | 36/40 (90 %) | 153/160 (96 %) | 4/40 (10 %) | 16/200 (8 %) | 200/200 (100 %) | 0/200 (0 %) | 0 |
| **total** | b | 87/200 (44 %) | 29/200 (14 %) | 0/200 (0 %) | 21/40 (52 %) | 84/160 (52 %) | 19/40 (48 %) | 3/200 (2 %) | 79/200 (40 %) | 0/200 (0 %) | 0 |
| **total** | d | 188/200 (94 %) | 5/200 (2 %) | 0/200 (0 %) | 37/40 (92 %) | 7/160 (4 %) | 3/40 (8 %) | 4/200 (2 %) | 4/200 (2 %) | 195/200 (98 %) | 0 |

**Lecture de (d).** 188 réponses justes sur 200, 5 affirmations fausses.
Toutes les questions désignées par le titre de l'article (104) sont justes,
le numéro (55) l'est 52 fois. Les pertes viennent de la désignation par une
section : 32 justes sur 41, et 15 sur 22 quand la section citée est de
deuxième niveau ou plus, que la base ne garde pas (§9.2). Là, (d) répond
sur un autre article (S1-002 dans le même chapitre, S1-037 et S5-035
ailleurs), ou demande lequel (S1-018, S1-029, S1-036, S2-026). Il ne donne
pas de provenance 4 fois, chaque fois parce qu'il demande une précision ; la
provenance citée se vérifie contre le corpus 195 fois sur 200.

**Lecture de (b).** Sous ce contrat, le RAG naïf perd 12 réponses justes
par rapport au v1 (87 contre 99) et en gagne en abstention à tort (84 contre
70), comme le
laisse prévoir le rappel (§9.3) ; ses affirmations fausses ne changent pas
(29). Le piège du v1 reste entier : sur les 12 extensions non datées de S5,
il répond « applicable » 9 fois.

**Lecture de (a).** Sous ce contrat, le modèle seul s'abstient presque
toujours (153 abstentions à tort sur 160) : ses 37 réponses justes sont
36 abstentions correctes en S5 et une seule rédaction trouvée. Il demande
une précision 16 fois, toutes sur des questions désignées par une section,
15 fois parce que « cette partie contient plusieurs articles ». C'est faux
à la date : un seul article de la section y est en vigueur, la relecture l'a
vérifié dans le corpus.

#### Par mode de désignation

Réponses justes, affirmations fausses, précisions demandées :

| Désignation | Questions | (a) | (b) | (d) |
|---|---|---|---|---|
| titre | 95 | 12 / 1 / 0 | 34 / 17 / 0 | **95 / 0 / 0** |
| titre et section | 9 | 3 / 0 / 0 | 8 / 1 / 1 | **9 / 0 / 0** |
| section de tête | 19 | 4 / 1 / 6 | 11 / 2 / 0 | 17 / 0 / 1 |
| section de niveau 2 ou plus | 22 | 8 / 0 / 10 | 15 / 2 / 2 | 15 / 3 / 3 |
| numéro | 53 | 8 / 4 / 0 | 17 / 7 / 0 | 50 / 2 / 0 |
| numéro et sections | 2 | 2 / 0 / 0 | 2 / 0 / 0 | 2 / 0 / 0 |

Sur les sections profondes, le RAG naïf fait aussi bien que (d) : son index,
propre au banc, porte toutes les sections, la base le seul premier niveau.

#### (d) contre (c), question par question

(c) est la base seule sur la forme structurée, même base (194 justes,
1 affirmation fausse). Juste aux deux : 187 ; (c) seul : 7 ; (d) seul : 1 ;
aucun des deux : 5.

| Question | Désignation en v2 | Vérité | (c) | (d) |
|---|---|---|---|---|
| S3-001 | titre | non opposable | non déterminable : 3 chroniques sous la clé | **juste** : le titre départage |
| S1-002 | section de niveau 3 | applicable, art. 18 | juste | affirmation fausse : art. 19 du même chapitre |
| S1-018, S1-029, S1-036 | section de niveau 2 à 4 | applicable | juste | précision demandée |
| S2-026 | section de tête | applicable | juste | précision demandée : « Définitions » trouvé dans deux titres d'articles |
| S5-035 | section de niveau 2 | non déterminable (trou) | juste | affirmation fausse : un autre article, « Fonctions exercées à titre exceptionnel » |
| S5-031 | numéro « 1.8.4 d » | non déterminable (sortie de vigueur sans date de fin) | juste | affirmation fausse : l'article « 1.8.4 », un autre |
| S1-037 | section de niveau 4 | applicable | non déterminable : 2 chroniques | affirmation fausse : l'article « Subrogation » d'un autre texte |
| S1-014 | section de niveau 2 | applicable | non déterminable (règle R2) | idem |
| S2-003, S3-018 | section ; numéro | applicable ; non opposable | non déterminable : extension datée dans le lien de création, que la base ne lit pas | idem |
| S5-024 | numéro | non déterminable (rédaction historique) | non opposable (extension héritée) | idem |

Sur les questions où la désignation ne pose pas de problème, (d) rend ce
que rend la base, erreurs comprises (S1-014, S2-003, S3-018, S5-024) : le
modèle ne corrige pas la base, et ne l'abîme pas. Le passage à la langue
naturelle coûte 7 réponses justes, toutes sur une désignation par section
ou par un numéro inhabituel, et en rapporte une.

#### Les outils, vus de (d)

652 appels d'outils pour 200 questions (médiane 3, maximum 16) :
`rechercher` 309, `lire_article` 218, `norme_a_date` 114,
`historique_article` 10, jamais `non_determinables` ni `etat_de_la_base`.
`rechercher` sert à 144 des 145 questions désignées par le sujet et à 25
des 55 désignées par le numéro. 45 réponses `ReponseTropLongue`, chaque fois
suivies d'un autre appel (le même outil 17 fois, `rechercher` 24 fois) ;
1 `ArgumentsInvalides` ; 9 autres erreurs, dont le texte n'est pas conservé
(parmi elles, un nom d'outil inventé et une sortie structurée refusée puis
reprise). Médiane : 5 tours, 13,0 s par question ; 26 minutes pour la
passe, deux invocations à la fois.

#### Comparaison avec le v1

Le tableau qui compare à contrat égal : (a) et (b) avec le prompt et le
schéma du v1 tels quels (`--variante v1`), sur les questions rédigées ; (c)
sur la forme structurée ; les passes du v1 au §5.

| Condition | Contrat | Forme | réponse juste | affirmation fausse | réponse incomplète | abstention à tort | réponse au lieu d'abstention | précision demandée |
|---|---|---|---|---|---|---|---|---|
| (a) LLM seul | v1 | structurée (§5) | 32/200 (16 %) | 35/200 (18 %) | 81/200 (40 %) | 52/160 (32 %) | 19/40 (48 %) | — |
| (a) LLM seul | v1 | rédigée | 35/200 (18 %) | 18/200 (9 %) | 56/200 (28 %) | 91/160 (57 %) | 12/40 (30 %) | 0/200 (0 %) |
| (a) LLM seul | v2 | rédigée | 37/200 (18 %) | 6/200 (3 %) | 4/200 (2 %) | 153/160 (96 %) | 4/40 (10 %) | 16/200 (8 %) |
| (b) RAG naïf | v1 | structurée (§5) | 99/200 (50 %) | 29/200 (14 %) | 2/200 (1 %) | 70/160 (44 %) | 21/40 (52 %) | — |
| (b) RAG naïf | v1 | rédigée | 88/200 (44 %) | 32/200 (16 %) | 1/200 (0 %) | 79/160 (49 %) | 22/40 (55 %) | 0/200 (0 %) |
| (b) RAG naïf | v2 | rédigée | 87/200 (44 %) | 29/200 (14 %) | 0/200 (0 %) | 84/160 (52 %) | 19/40 (48 %) | 3/200 (2 %) |
| (c) base seule | — | structurée | 194/200 (97 %) | 1/200 (0 %) | 0/200 (0 %) | 5/160 (3 %) | 1/40 (2 %) | — |
| (d) LLM, outils MCP, skill | v2 | rédigée | **188/200 (94 %)** | **5/200 (2 %)** | 0/200 (0 %) | 7/160 (4 %) | 3/40 (8 %) | 4/200 (2 %) |

Question par question, à contrat égal (v1) : (a) est juste aux deux
formes 23 fois, à la seule forme structurée 9 fois, à la seule forme rédigée
12 fois ; (b), 71, 28 et 17 ; (d) contre (c), 187, 7 et 1.

- **(a)** : la forme rédigée ne rend pas le modèle seul plus juste (32 → 35,
  presque tout en abstentions correctes de S5), elle le rend plus prudent :
  deux fois moins d'affirmations fausses (35 → 18), plus d'abstentions à tort
  (52 → 91). Sous le contrat v2, la demande de provenance pousse le même
  mouvement à l'extrême (6 affirmations fausses, 153 abstentions à tort).
- **(b)** : 11 réponses justes de moins (99 → 88), 3 affirmations fausses de
  plus (29 → 32). La recherche reste le goulot : la question rédigée retrouve
  la rédaction attendue un peu moins souvent (59 % contre 62 %).
- **(c) → (d)** : 194 → 188 réponses justes, 1 → 5 affirmations fausses. Le
  modèle qui interroge la base garde l'essentiel de ce que la base sait
  faire, et perd là où la question désigne l'article par ce que la base ne
  stocke pas.

Les écarts de (a) et (b) entre les deux formes sont dans la marge d'une
passe (±7 points sur le total) ; seuls leurs sens, concordants sur les deux
conditions, se lisent.

#### Consommation

Aucune API facturée ; tout passe par l'allocation du compte (§8.1).
Jetons d'entrée comptés cache compris ; coût indicatif au tarif public.

| Passe | Entrée | dont lus en cache | Sortie (dont réflexion) | Coût indicatif | Durée médiane |
|---|---|---|---|---|---|
| (a), contrat v2 | 504 074 | 303 176 | 117 172 (42 646) | 2,07 $ | 4,5 s |
| (b), contrat v2 | 1 174 632 | 357 967 | 116 181 (41 919) | 4,58 $ | 4,5 s |
| (d), contrat v2 | 14 565 809 | 11 861 470 | 344 882 (9 895) | 15,51 $ | 13,0 s |
| (a), contrat v1 | 436 801 | 235 318 | 127 099 (61 702) | 2,16 $ | 5,1 s |
| (b), contrat v1 | 1 104 632 | 251 840 | 106 177 (35 514) | 4,61 $ | 3,9 s |
| **cinq passes** | **17 785 948** | 13 009 771 | **811 511** | **28,94 $** | 66 min en tout |
| pilotes, ablations et essai (101 invocations) | 1 106 455 | | 74 000 | 2,21 $ | |

Le pilote (10 questions par condition) avait estimé (d) à 15 M jetons
d'entrée et 18 $ pour 200 questions ; la passe en a pris 14,6 M et 15,5 $.
(d) lit 8,7 fois plus de jetons d'entrée que (a) et (b) réunis, dont 81 %
relus en cache : au tarif public, il coûte 2,3 fois plus (15,5 $ contre
6,7 $). Pilotes, ablations et essai : 101 invocations, 2,21 $. La limite
d'usage n'a pas été atteinte.

### 9.6 Limites

- **Des gabarits, pas des utilisateurs.** La variété est celle de huit
  gabarits de demande, cinq d'introduction et douze formules d'adhésion ;
  aucune faute de frappe, aucune paraphrase du sujet (le titre est cité
  entre guillemets, tel que la source l'écrit), aucune question qui mêle
  deux articles. Un utilisateur dira « la clause sur la subrogation » plutôt
  que « l'article « Subrogation » ». La mesure dit ce que coûte le passage du
  champ structuré à la phrase, pas la diversité du langage réel. Pour aller
  plus loin, il faudrait des questions écrites par des juristes, figées puis
  relues contre la vérité.
- **Aucune information ne manque.** Les 200 questions donnent toutes la
  date, l'IDCC, l'adhésion et une désignation unique. Une demande de
  précision y est donc toujours une erreur ; le banc ne mesure pas la
  capacité à demander ce qui manque vraiment (le pilote d'ACCES-01 l'a
  essayée sur deux questions libres).
- **Une passe par condition**, comme au v1 : ±7 points sur le total, ±15
  par strate. Les écarts de (d) à (c) (7 questions dans un sens, 1 dans
  l'autre) sont lus un par un, pas comme une proportion.
- **Le contrat compte** (§9.4) : un autre libellé de la provenance ou de la
  précision changerait les colonnes d'abstention de (a), moins celles de (b)
  et de (d). Les deux contrats sont publiés.
- **Le skill est joint au prompt**, il n'est pas chargé par Claude Code
  comme dans une session : même texte, autre mécanisme. Les `instructions`
  du serveur MCP n'ont pas été vérifiées dans le prompt reçu.
- **Une seule base, un seul modèle.** Sonnet 5.5 sur la base d'intégration
  du 7 décembre ; ni Opus ni un modèle local.
