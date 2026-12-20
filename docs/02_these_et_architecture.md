# Thèse, mesures, architecture

## 1. La thèse

> En droit, **la pertinence sémantique et l'applicabilité juridique sont deux
> choses différentes**. Un système qui optimise la première en espérant
> obtenir la seconde produit des réponses bien formées et indéfendables.
>
> La réponse n'est pas un meilleur modèle : c'est une **base de connaissance
> structurée, versionnée et auditable**, où la date et le champ d'application
> sont des filtres déterministes, et où le modèle n'intervient que là où la
> source est réellement en langue naturelle.

Formulation falsifiable, donc mesurable. La section 2 la met à l'épreuve sur
le corpus réel plutôt que de l'argumenter.

## 2. Ce que dit la mesure

Corpus de travail : le fonds **KALI complet** — instantané global du
8 novembre 2026, puis les 15 deltas quotidiens jusqu'au 30 novembre 2026.
Seize archives, 517 292 fichiers XML, rejoués dans l'ordre de publication.

| En base | Nombre |
|---|---|
| Nœuds | **463 323** |
| Arêtes | **1 093 384** |
| Conteneurs (conventions et accords) | 1 394 |
| …dont portant un numéro IDCC | **420** |
| Textes (accords, avenants, annexes) | 45 226 |
| Articles | **308 197** |
| Sections | 108 506 |

Première correction à inscrire, parce qu'elle contredit ce qu'on attendait :
on annonçait « ~700 conventions ». Le fonds publié en contient **420 portant
un IDCC**, plus 974 conteneurs — accords professionnels et
interprofessionnels — qui n'en portent aucun. Les quelque 700 branches
recensées par le ministère ne se traduisent pas une pour une en conteneurs
KALI. Ce qui suit mesure ce que la DILA publie, pas ce qu'on espérait y
trouver.

> Les chiffres de cette section remplacent ceux de la première campagne, qui
> portait sur 11 deltas (7 725 nœuds, 73 conventions). Les écarts entre les
> deux sont instructifs et sont signalés à chaque fois : **un corpus
> incrémental n'est pas un échantillon du stock**, il surreprésente ce qui
> vient d'être modifié.

### 2.1 Hypothèse confirmée — la date d'opposabilité n'est pas dans les données

| Mesure | Valeur |
|---|---|
| Articles marqués `VIGUEUR_ETEN` (étendus) | **151 201** |
| …portant une date d'extension exploitable dans le champ prévu | **0** |

Zéro sur cent cinquante et un mille. `DATE_DEB_EXT` / `DATE_FIN_EXT` valent
systématiquement la sentinelle `2999-01-01`. Ce qui n'était, sur les deltas,
qu'un *0 sur 3 115* plausiblement anecdotique est en réalité **la règle du
fonds entier**.

Or c'est cette date qui décide : avant l'arrêté d'extension, un accord de
branche n'oblige que les employeurs adhérents d'une organisation signataire ;
après publication au JORF, toute la branche. Pour un litige sur des faits de
2023 dans une entreprise non adhérente, « étendu » sans date ne permet de
répondre ni oui ni non.

L'information existe, en texte libre, sur le **texte parent** :

    « Etendu par arrêté du 4 février 2026 JORF 7 février 2026 »

### 2.2 Hypothèse infirmée — ici, le LLM n'était pas la réponse

Réflexe attendu : extraction par LLM. Mesure faite avant d'écrire le prompt,
cette fois sur **les 14 072 libellés de l'instantané global** :

| Sur l'instantané global | Première grammaire | Remesure du 2 déc. 2026 |
|---|---|---|
| Textes `VIGUEUR_ETEN` | 17 582 | 17 582 |
| …**sans aucun `LIBELLE_EXTENSION`** dans la source | **3 510 (20,0 %)** | 3 510 (20,0 %) |
| Libellés présents | 14 072 | 14 072 |
| Date de l'arrêté extraite par la grammaire | **14 055 (99,9 %)** | **14 062 (99,9 %)** |
| Date de publication au JORF extraite | **13 938 (99,0 %)** | **14 048 (99,8 %)** |
| Libellés non couverts | **17** | **10** |

Dix-sept. Sur quatorze mille. Et comme ils tiennent en une page, ils sont
lisibles un par un — ce qui change la nature de la décision :

| Cause des 17 échecs | Nb | Un LLM aiderait-il ? |
|---|---|---|
| Variante de formulation non prévue (`Arrêté du…` sans « Etendu par », `arrêtés` au pluriel) | 5 | non — cinq alternatives de plus dans la regex |
| Date en notation `12/07/1993`, `24/10/74` | 2 | non — un format de date à ajouter |
| **Date de l'arrêté incomplète dans la source** (`arrêté du 23 janvier JORF 1er février 2008`) | 5 | **non — l'information n'est pas là** (la date de publication, elle, y est) |
| Faute de frappe dans la source (`arrêté due 23 février 2000`) | 2 | marginalement |
| Libellé qui n'énonce pas une extension (`Annexe relative à l'accord…`, `Extension abrogée par…`) | 3 | non — autre information |

Sept des dix-sept sont une lacune de ma grammaire, et les corriger
rapporterait **+0,05 %**. Cinq sont des textes où la date de l'arrêté
*n'existe pas* (jour, mois ou année manquent) : aucun modèle ne la devinera.
Tous les cinq portent en revanche une date de publication complète, et c'est
elle que l'étage retient pour l'opposabilité. La grammaire ne les lit pas
pour autant : accepter un fait d'extension sans date d'arrêté changerait le
contrat d'`ExtensionFact` pour cinq textes (+0,04 %). **Appeler un LLM à cet
étage dégraderait un résultat exact à 99,9 % en le rendant plus cher, plus
lent et non reproductible.** C'est la règle de méthode du projet, et c'est la
deuxième fois qu'elle tranche dans le même sens : on mesure ce que couvre le
déterministe avant d'invoquer un modèle.

**Remesuré le 2 décembre 2026.** Les sept lacunes sont comblées :
`Arrêté du…` en tête de libellé, `arrêté d'extension du…`, `arrêtés` au
pluriel, dates en chiffres (`12/07/1993`, `24/10/74`). Le gain prévu se
vérifie : +7 libellés, +0,05 point. Restent dix échecs, tous hors de portée
d'une grammaire : les cinq dates d'arrêté incomplètes, les deux fautes de
frappe et les trois libellés qui n'énoncent pas une extension. Aucun fait
déjà extrait n'a changé sur les 17 069 libellés de l'instantané, tous états
confondus.

La remesure a surtout trouvé un trou que la première n'avait pas regardé :
**la date de publication, celle qui décide.** Après les sept ajouts,
120 libellés donnaient la date de l'arrêté sans celle du JORF, et 106
d'entre eux la citent pourtant, sous une autre graphie : `JORF du…` ou
`JO du…` (84), `JONC`, numéro complémentaire du Journal officiel (22). Pour
ces textes, l'opposabilité retombait sur la date de l'arrêté, de 5 à
60 jours trop tôt (10 en médiane) : la base les déclarait opposables avant
leur publication. Ces graphies sont désormais lues : 13 938 → 14 048 dates
de publication (99,0 % → 99,8 %). Restent 14 libellés sans date de
publication : 7 n'en citent aucune, 4 la donnent avec une faute de frappe
(`JORF17`, `aôut`, `décembre1999`, année `201`), 2 sous une graphie isolée
(`JORF 58 du…`, `JOLD`), un renvoie au BOCC.

**Le vrai trou n'est pas celui qu'on cherchait.** Il n'est pas dans
l'extraction (99,9 %), il est dans la **publication** : 3 510 textes étendus,
un sur cinq, ne portent aucun libellé d'extension. Après propagation du texte
vers ses articles :

| Après l'étage 2 | Valeur |
|---|---|
| Articles étendus disposant d'une date d'opposabilité | **123 874 / 151 201 (81,9 %)** |
| Articles étendus déclarés **non datés** | **27 327 (18,1 %)** |

Ce tableau mesure la base actuelle. La grammaire remesurée le 2 décembre
2026 n'y entrera qu'au prochain `build`. Projection, obtenue en rejouant la
propagation hors base (le rejeu redonne la base actuelle sur ses 151 201
articles) : 123 917 articles datés (+43), et 1 388 articles dont la date
d'opposabilité passe de celle de l'arrêté à celle, plus tardive, de la
publication.

Ces 27 327 ne sont pas une défaillance du pipeline — le taux suit de près
les 20,0 % de textes sans libellé en amont. Ils sont marqués comme tels,
exclus de `--require-extension` et décomptés à part dans chaque réponse —
ce qui n'était **pas** le cas jusqu'au 2 décembre 2026, alors que ce
paragraphe l'affirmait déjà (§2.6). **Dire « je ne sais pas » sur 18 % du
fonds est le résultat ; le faire taire serait le défaut.**

**Correction du 2 décembre 2026 (EVAL-01).** « Pas une défaillance du
pipeline » n'est vrai qu'en partie. La vérité du banc point-in-time relit
le XML par un chemin séparé. Sur ces 27 327 rédactions, elle en date
**20 143** : 13 858 par le libellé d'un lien porté par l'article lui-même,
surtout celui de création (« Accord national 1982-02-12 étendu par arrêté
du 5 avril 1982 JONC 29 avril 1982 »), 3 211 par le titre du texte, 3 074
par le libellé de l'avenant qui a introduit la rédaction. La source se tait
donc sur environ 7 200 rédactions, pas sur 27 327. Dans l'autre sens, 6 278
rédactions datées sont rendues opposables avant la publication de
l'extension qui compte, 5 143 d'entre elles parce que la date retenue est
celle de la convention et non de l'avenant (DATA-07, corrigé depuis : §2.6). Le détail est au §6 de
[`06`](06_banc_point_in_time.md).

### 2.3 Hypothèse confirmée — et plus grave que prévu : la clé naïve ment

Pour dater une règle, il faut regrouper les rédactions successives d'un même
article. La clé évidente — *même convention, même numéro d'article* — est
fausse, et **elle l'est davantage à grande échelle** :

| Mesure | Fonds complet | Deltas (1ʳᵉ campagne) |
|---|---|---|
| Groupes (IDCC, numéro) contenant > 1 nœud | 19 250 | 799 |
| …mêlant en réalité **plusieurs articles distincts** | **14 664 (76,2 %)** | 464 (58,1 %) |
| Chroniques réelles (liens de version de la source) | **277 739** | 4 369 |
| …à plusieurs rédactions | 19 565 (7,0 %) | 775 (17,7 %) |
| Rédactions pour la plus longue chronique | 51 | 51 |

Deux lectures opposées dans le même tableau, et il faut tenir les deux.

**La clé naïve empire : 58,1 % → 76,2 %.** Trois groupes multi-versions sur
quatre, sur le fonds entier, mélangent des articles qui n'ont en commun que
leur numéro. Un outil qui résout « IDCC 1486, article 1 » sans reconstruire
la chronique répond donc à côté dans la majorité des cas ambigus. C'est
l'argument le plus solide du projet, et il s'est renforcé en passant à
l'échelle.

**La part de chroniques multi-rédactions s'effondre : 17,7 % → 7,0 %.** Et
c'est normal : les deltas sont, par construction, ce qui vient d'être
modifié. La première campagne surestimait donc la fréquence des articles
remaniés d'un facteur 2,5. Le dire est plus utile que de garder le chiffre
flatteur.

Illustration (CCN 1261, acteurs du lien social et familial) :

```
$ juris.py timeline --idcc 1261 --num 1
IDCC 1261, articles numérotés « 1 » : 126 nœud(s), 62 chronique(s) distincte(s)
  ⚠ la clé (convention, numéro) regroupe ici plusieurs articles différents : une chronologie construite sur cette clé serait fausse.
  ── chronique kali_arti:KALIARTI000005845334 (4 rédaction(s))
     IDCC 1261 · art. 1 · REMPLACE (—) [1983-06-04 → 1999-11-26] · kali_arti:KALIARTI000005845334
     IDCC 1261 · art. 1 · REMPLACE (—) [1999-11-26 → 2006-11-30] · kali_arti:KALIARTI000005845335
     IDCC 1261 · art. 1 · REMPLACE (—) [2006-11-30 → 2015-07-15] · kali_arti:KALIARTI000005845336
     IDCC 1261 · art. 1 · VIGUEUR_ETEN (étendu) [2016-01-01 → ∞] · kali_arti:KALIARTI000031584001
  ── chronique kali_arti:KALIARTI000005845351 (2 rédaction(s))
     IDCC 1261 · art. 1 · REMPLACE (—) [1983-06-04 → 2002-02-28] · kali_arti:KALIARTI000005845351
  ⚠ trou : kali_arti:KALIARTI000005845334 : 2015-07-15 → 2016-01-01 (kali_arti:KALIARTI000005845336 / kali_arti:KALIARTI000031584001)
  ⚠ chevauchement : kali_arti:KALIARTI000005845462 : 2005-03-18 → 2005-01-14 (kali_arti:KALIARTI000005845467 / kali_arti:KALIARTI000005845468)
  … 60 autres chroniques, 4 autres anomalies d'intervalle
```

Cent vingt-six nœuds, soixante-deux chroniques, un trou de cinq mois et
demi et un intervalle qui se recouvre à l'envers — tous signalés. Un système
qui empile les 126 par similarité produit une chronologie imaginaire ;
celui-ci dit ce qu'il sait et nomme ce qu'il ignore.

### 2.4 Hypothèse d'abord non démontrée, puis confirmée à l'échelle

Prédiction de départ : des articles quasi identiques dans des conventions
différentes piégeraient la recherche vectorielle. Sur les 11 deltas, la
mesure disait **non** — 0,2 % de collisions exactes, 0,3 % de
quasi-collisions — et c'est ce que le document a affiché pendant une
semaine : *hypothèse plausible mais non établie*.

Sur le fonds complet (MinHash, Jaccard ≥ 0,85, 239 322 articles d'au moins
25 mots) :

| Mesure | Fonds complet | Deltas | Facteur |
|---|---|---|---|
| Articles en **collision exacte** inter-IDCC | **16 855 (7,0 %)** | 9 (0,2 %) | ×35 |
| Articles en **quasi-collision** inter-IDCC | **22 691 (9,5 %)** | 15 (0,3 %) | ×32 |
| Groupes de doublons exacts | 13 878 | — | |
| …à cheval sur ≥ 2 conventions | **4 259** | — | |
| Paires quasi identiques détectées | **77 122** | — | |

**L'hypothèse est confirmée, et le résultat négatif précédent était un
artefact d'échantillonnage.** Un article sur dix du fonds conventionnel a un
jumeau textuel dans une *autre* convention. Les deltas ne pouvaient pas le
voir : quinze jours d'activité récente ne contiennent presque jamais les
deux membres d'une paire.

**Ce que les collisions disent, et c'est mieux que prévu.** Le texte qui
collisionne le plus n'est pas un hasard :

```
IDCC 1480  kali_arti:KALIARTI000005786818
IDCC 1922  kali_arti:KALIARTI000005820913   J ≈ 1,00
« Article 1er Sont rendues obligatoires, pour tous les employeurs et tous
  les salariés compris dans le champ d'application de l'accord… »
```

C'est la formule d'ouverture des arrêtés d'extension. Autrement dit :
**l'article qui collisionne est précisément celui qui énonce à qui la norme
s'applique.** Deux textes au mot près identiques, deux champs d'application
disjoints, et ce qui les distingue — l'IDCC, la date d'extension — n'est pas
dans le texte mais dans les métadonnées. Un index vectoriel seul ne peut pas
trancher : il n'a rien à se mettre sous la dent.

**Honnêteté sur la portée.** Une part de ces collisions est de la formule
administrative, pas de la norme substantielle ; le chiffre de 9,5 % mesure la
confusabilité du *corpus*, pas la fréquence des erreurs qu'un système
commettrait en production. Mesurer cette seconde quantité demande un banc de
questions datées et situées — qui n'existe pas (§9.4 de l'état de l'art), et
qui est l'étape suivante. Il existe depuis le 2 décembre 2026 en version 1
([`06`](06_banc_point_in_time.md)). Sur 40 questions visant des jumeaux, la
base se trompe 0 fois ; la recherche plein texte du RAG naïf ne remonte la
bonne rédaction que 28 fois. Avec le modèle (Claude Sonnet 5.5), le RAG
répond juste 26 fois, n'affirme jamais à tort, et s'abstient 13 fois : sur
ce banc, la confusabilité coûte des réponses plutôt que des erreurs. Sur
l'ensemble des 200 questions, en revanche, le RAG affirme à tort 29 fois et
la base 10 fois (§5 de `06`). Par ailleurs les paires dominantes n'opposent pas
les IDCC 1596/1597 (bâtiment) attendus, mais des couples comme 1480/1922 et
1495/1492 : la prédiction qualitative était fausse, la prédiction
quantitative était juste.

**Conséquence d'architecture, inchangée depuis le début.** Le filtre exact
— convention, date, extension — doit venir **avant** la similarité, pas
après. C'est pourquoi SQLite est le réceptacle primaire et l'index vectoriel
un étage strictement aval.

### 2.5 Ce que la base sait de ses propres défauts

| Mesure | Fonds complet | Deltas | Lecture |
|---|---|---|---|
| Nœuds portant une incohérence de la source | **858** | 12 | intervalles de validité inversés (`DATE_DEBUT` > `DATE_FIN`) — réels, dans le fonds publié |
| Renvois non résolus | **96 144** (31,2 % des articles) | 559 (10,6 %) | références textuelles sans cible identifiée — en fait des liens sans cible, surtout de provenance : voir la correction plus bas |
| Arêtes pointant hors base | **77 786** (7,1 % des arêtes) | 20 706 (**52,0 %**) | prédiction tenue : le global a comblé l'essentiel |

Les trois compteurs se lisent dans deux directions, et il faut les donner
toutes les deux.

**Une prédiction tenue.** Les arêtes orphelines devaient s'effondrer avec
l'ingestion de l'instantané global : 52,0 % → **7,1 %**. En valeur absolue
elles augmentent (20 706 → 77 786), en proportion elles sont divisées par
sept. C'est le comportement attendu d'un corpus incrémental qu'on complète.

**Une prédiction ratée.** Les renvois non résolus devaient suivre le même
chemin ; ils font l'inverse, de 10,6 % à **31,2 %** des articles. Les deltas
flattaient le chiffre : un article récemment modifié cite surtout des textes
récents, eux aussi présents dans la fenêtre. Sur le stock, un tiers des
articles contient au moins une référence que la base ne sait pas rattacher —
renvois vers LEGI (le Code du travail), vers des textes non repris, ou
rédigés en langue naturelle. **C'est la limite la mieux mesurée du projet,
et elle désigne l'étage suivant** : résoudre les renvois inter-fonds suppose
d'ingérer LEGI.

**Pourquoi ces compteurs sont dans la documentation.** Ils ne sont pas de la
cosmétique : ils *sont* la mesure de complétude de la base. Une base
juridique qui tait les défauts de son corpus transfère le risque à son
utilisateur — et en droit, un silence se lit comme une absence de norme.

**Correction du 6 décembre 2026 (DATA-08, DATA-03).** La « prédiction
ratée » ci-dessus lisait mal son propre compteur. `renvois_non_resolus`
comptait les arêtes `renvoi`, c'est-à-dire les **liens de la source sans
cible**, une par article : à 94,7 % des liens de provenance (« Accord du …
étendu par arrêté du … »), pas des références que la base ne saurait pas
rattacher (§2.7). Le compteur s'appelle désormais `liens_sans_cible` (même
définition ; 120 980 depuis que chaque lien garde son arête) ; les vrais
renvois, ceux vers le Code du travail, sont mesurés ci-dessous et comptés à
part dans `stats()` (`renvois`). Les chiffres de 96 144 et 31,2 % restent
dans le tableau : ils sont exacts pour ce qu'ils comptaient, et faux pour ce
qu'on leur faisait dire.

#### Les renvois au Code du travail, résolus à l'étage 4 (DATA-03)

Mesuré le 6 décembre 2026 sur une copie de la base d'intégration (KALI
rejoué, LEGI, DATA-06 et DATA-07 compris). Étage 4
(`stage4_renvois.resoudre_renvois`, décision
[0012](decisions/0012-renvois-resolus-par-article-a-la-date.md), proposée),
déterministe, sans LLM ; le résultat va dans la table `renvois`, une ligne
par renvoi.

> **Depuis DATA-14 (2026-12-07)**, l'étage 4 résout de même les renvois vers
> la sécurité sociale et l'action sociale, entrées en base, et sa grammaire
> nomme les trois codes. Pour le Code du travail, mesuré ligne à ligne : 25
> références écrites de plus (sigle « CT »), 3 liens de plus contredits par
> le texte (la sécurité sociale nommée en entier avant le numéro) ; 136 085
> renvois résolus sur 138 201 (98,47 %), 63 liens contredits. Les chiffres
> ci-dessous sont ceux de DATA-03 ; ceux des trois codes, et la précision
> sur l'identifiant cité (l'identifiant commun de l'article), sont au §2.7 bis.

**Avant tout, garder les liens.** L'étage 1 réduisait les 83 316 liens
`CITATION` vers le Code du travail à 46 305 arêtes : l'identité d'une arête de
lien ignorait l'article cité, et les citations d'un même article vers le
code s'écrasaient en une, la dernière lue. L'élément lié entre désormais dans
l'identité, et à défaut de cible le libellé. Après un `build --force` de
KALI : 1 544 189 → **1 640 558 arêtes**, dont **83 364** liens vers le code
(les 83 316 de l'état final des XML, tous présents, plus 48 arêtes que la
source a depuis retirées ou redatées : l'étage 1 n'efface pas l'arête d'une
rédaction réémise, limite antérieure). Les 262 962 arêtes écrites sous
l'ancienne identité sont retirées par l'étage 2 au même build
(`purger_liens_reidentifies`) ; un second `build --force` retire 0 arête et
en laisse 1 640 558. L'opposabilité (étage 2) n'en est presque pas touchée :
23 166 → 23 168 créateurs identifiés, 123 304 → 123 306 articles étendus
datés (81,55 % inchangé) : l'étage 2 voit désormais tous les liens
`MODIFIE`/`CREE` d'une rédaction vers un même avenant, et non le dernier lu,
donc chacun des articles liés de cet avenant pour la règle du même jour.

| Renvois vers le Code du travail | Avant (base d'intégration) | Après (étage 4) |
|---|---|---|
| Liens de la source en base | 46 305 arêtes : par article qui cite, le dernier article cité lu | **83 364** |
| …résolus | **0** en base (étage 4 à faire) ; 79,4 % par identifiant, mesuré sur les XML (§2.7) | **82 310 (98,74 %)** |
| …dont citations d'un article (`LEGIARTI`) | | 81 316, résolues **81 252 (99,92 %)** : identifiant 64 485, numéro et date 16 525, numéro seul 242 |
| …dont citations d'une subdivision (`LEGISCTA`) | | 1 313, résolues 1 058 (la section est en base) |
| …dont citations du code entier | | 735, sans article à résoudre |
| Libellés des liens sans cible (« Code du travail L951-1, L952-1 ») | non lus | 7 534 références, **7 424 résolues (98,54 %)** |
| Références écrites, code nommé, qu'aucun lien ne porte | non lues | 47 278, **46 329 résolues (97,99 %)** |
| **Ensemble** | | **138 176 renvois, 136 063 résolus (98,47 %)** |
| Rédactions KALI qui renvoient au code | 46 280 (15,0 %) | 65 811 dont 65 134 avec un renvoi résolu (21,1 %) ; 4 885 articles du code cités |

**Ce que désigne l'identifiant cité : l'article, pas la rédaction.** Pour les
64 485 citations résolues par identifiant, le `LEGIARTI` cité est, **dans
100 % des cas, la première rédaction de sa chronique** (L. 323-3 cité par un
accord de 2004 sous la rédaction de 1973). Légifrance construit le même lien
en `categorieLien=cid` : c'est l'identifiant commun de l'article. Le suffixe
du libellé (`Ab`, `V`…) n'est pas non plus l'état de cette rédaction (3 135
« (V) » sur une première rédaction `MODIFIE`). La résolution « vers la
rédaction en vigueur à la date de l'article qui renvoie » (début de la
rédaction KALI) donne donc une autre rédaction que la citée dans 59 % des
cas, sans que la source se trompe :

| Rédaction citée et rédaction à la date (64 485 par identifiant) | Nombre | Part |
|---|---:|---:|
| La même | 26 384 | 40,9 % |
| …dont article à rédaction unique | 19 136 | |
| La citée est antérieure : une rédaction plus récente était en vigueur | 36 039 | 55,9 % |
| Aucune rédaction en vigueur : article déjà abrogé à la date (ancien code après 2008…) | 1 879 | 2,9 % |
| Aucune rédaction en vigueur : article pas encore créé à la date | 176 | 0,3 % |
| Date inconnue, ou deux rédactions à la date | 7 | |
| La citée est postérieure | **0** | |

La table garde les deux (`redaction`, `a_la_date`) et la chronique
(`chronique`), qui est ce que la source désigne ; à une autre date, on relit
la chronique (`cibles_a_la_date`).

**Le numéro à la date vaut l'identifiant.** 1 002 identifiants cités ne sont
plus publiés (Légifrance rend 404 pour `LEGIARTI000018485207`, cité 4 295
fois). Le numéro du libellé, à la date de la rédaction qui renvoie, les
retrouve tous sauf cinq. La méthode est contrôlée sur les liens dont
l'identifiant aboutit : rejouée par le seul numéro, elle retrouve **la même
chronique 64 477 fois sur 64 483, et jamais une autre** (6 non résolus : date
inconnue, numéro ambigu). C'est elle qui résout les références sans
identifiant.

**La grammaire des références écrites.** Les conventions citent le code en
clair bien au-delà des liens : « Conformément à l'article L. 982-1 du code du
travail » (KALIARTI000005830143) n'est lié ni par la source ni par
Légifrance. Une grammaire (numéros enchaînés, code nommé juste après par une
préposition ou abrégé, ou juste avant ; « du même code » quand le dernier
code nommé est le Code du travail) lit 138 588 occurrences rattachées au
code, et 2 454 par anaphore ; par rédaction et numéro, 82 313 sont déjà
portées par un lien de la même rédaction, **47 278 sont nouvelles**. Un numéro sans code
nommé n'est pas attribué (15 812 occurrences, dont 8 276 qu'aucun lien ne
porte) : d'autres codes numérotent aussi en L. 1234-5. Contrôle contre les
liens de la source, dans la même rédaction :

| La source lie le numéro… | …la grammaire le rattache au Code du travail | à un autre code | à rien | absent du texte |
|---|---:|---:|---:|---:|
| au Code du travail (81 277) | 75 926 (93,4 %) | 62 | 3 824 | 1 465 |
| à un autre code (15 174) | **6** | 12 941 | 444 | 1 783 |

Sur les 6 : trois fois le texte écrit bien « du code du travail » et c'est le
lien qui se trompe (R. 322-7-2, L. 931-1, L. 911-8 — ce dernier, dans une
exclusion d'extension, cite un article qui n'existe pas dans le code, et
reste non résolu), deux fois le texte se trompe de code (R. 2231-2, L. 335-6,
numéros absents du Code du travail : non résolus), une fois l'anaphore se
trompe (« dudit code » pour la sécurité sociale) : une anaphore ne l'emporte
plus sur un lien de la source vers un autre code. Contrôle manuel de 65
références écrites tirées au hasard : 65 justes. Près de la moitié (23 905 sur
47 000 à la première mesure) se trouvent dans une réserve ou une exclusion
d'extension (« étendu sous réserve de l'application de l'article L. 3121-1 du
code du travail (arrêté du …) ») : écrites par l'arrêté, pas par les
signataires, et datées par lui. La date retenue reste le début de la
rédaction ; c'est la matière de DATA-11. Une plage (« articles L. 2253-1 à
L. 2253-3 ») ne donne que ses bornes : 6 728 des 141 042 occurrences
rattachées sont dans une énumération qui en contient une. La déplier
supposerait l'ordre des articles à la date ; non fait.

**La source se contredit, le texte fait foi.** 60 liens (45 rédactions)
désignent un article du Code du travail pour un numéro que le texte de la
même rédaction rattache, à chaque occurrence, à un autre code nommé :
« articles R. 351-3, R. 351-4, R. 351-12 et R. 351-15 du code de la sécurité
sociale » (KALIARTI000005833834, Légifrance affiche le même lien faux),
institutions de prévoyance « régies par l'article L. 931-1 du code de la
sécurité sociale », HLM du code de la construction. Non résolus, et consignés
dans `anomalies` (`renvoi_contredit:<numéro>:<identifiant>`) sans toucher aux
arêtes.

**L'ancien code et la concordance.** 16 571 liens résolus citent un article
de l'ancien code (19 207 références écrites, 7 405 libellés). Les arêtes
`concorde`, suivies transitivement (renumérotations d'avant 2008,
recodification, renumérotations du nouveau code), en mènent **16 108
(97,2 %)** à un ou plusieurs articles du nouveau code — six ou plus pour
5 067 d'entre eux : la recodification a éclaté les articles. 830 liens vers
le nouveau code mènent aussi, par concordance, à l'article qui l'a remplacé
après une renumérotation. Restent 463 liens sans reprise : 248 articles
abrogés avant 2008 (rien ne les reprend), 190 abrogés en 2008 ou après sans
concordance publiée, 8 `PERIME`, 8 `VIGUEUR`, 1 mort-né, et **8
`TRANSFERE`**. Les états `TRANSFERE` (1 335 rédactions, 1 236 chroniques) ne
sont pas reliés par un lien `TRANSFERT`, que l'étage 1 LEGI ne lit pas, mais
1 128 de ces chroniques le sont par `concorde` ; les 108 autres touchent 16
renvois (8 liens, 3 libellés, 5 références écrites). Les lire demanderait de
rejouer LEGI pour 16 renvois : non fait.

**Ce qui n'est pas couvert, par cause** (2 113 renvois sur 138 176) :

| Cause | Liens | Libellés | Texte | Un LLM aiderait-il ? |
|---|---:|---:|---:|---|
| Lien vers le code entier, sans article | 735 | | | non — rien à résoudre |
| Numéro absent du code (faute de frappe « L32-12 », article jamais publié « D. 2231-1 », numéro d'un autre code écrit « du code du travail ») | | 110 | 938 | non — l'article n'existe pas ; deviner la faute serait inventer |
| Subdivision citée absente de la base | 255 | | | non — à relire dans LEGI hors du code |
| Lien contredit par le texte (autre code nommé) | 60 | | | non — le texte tranche déjà |
| Numéro désignant plusieurs articles (à la date, ou sans date) | 1 | | 8 | marginalement, et au risque d'un renvoi faux |
| Date de la rédaction qui renvoie inconnue | 3 | | 3 | non |

Près de la moitié des échecs ne désignent aucun article (code entier,
subdivision), l'autre moitié un article qui n'existe pas dans le code.
**La grammaire couvre le besoin ; un
LLM à cet étage ne ferait que deviner**, et un renvoi résolu à tort coûte
plus qu'un renvoi non résolu dont le motif est écrit. Les 8 276 numéros sans
code nommé qu'aucun lien ne porte sont le seul gisement où un modèle aurait
quelque chose à lire (le contexte) ; ils ne sont pas attribués.

**Idempotence.** Rejouer l'étage sans changement amont n'écrit rien
(`lignes_ajoutees`, `lignes_modifiees`, `lignes_retirees` à 0, anomalies
comprises), après un build simple comme après un `build --force` ; un
`build --fond legi` sans archive nouvelle ne change rien non plus (l'étage 4
est déclaré dans les deux cookbooks). L'étage prend environ 40 s sur le fonds
(un build sans archive nouvelle, étages 2 à 4 et index : 1 min 43 s ; un
`build --force` : de 5 min 26 s à 9 min selon la charge de la machine, 557 Mo
au plus, 322 Mo depuis que la purge lit en flux).

**Vérifié contre Légifrance** le 6 décembre 2026 :

| Cas | Base | Légifrance | Accord |
|---|---|---|---|
| KALIARTI000005830143 (accord du 25 novembre 2004) cite L. 323-3 | cité `LEGIARTI000006648646` (rédaction de 1973) ; à la date `…648648` | lien `idArticle=LEGIARTI000006648646&categorieLien=cid` ; `…648648` « En vigueur du 03 janvier 1992 au 01 janvier 2006 » | oui |
| Même article, « L. 982-1 du code du travail » | référence écrite, résolue par numéro au 25/11/2004 : `LEGIARTI000006651697` | non lié dans la page ; `…651697` « En vigueur du 05 mai 2004 au 01 mai 2008 » | oui |
| `LEGIARTI000018485207` (D. 2231-2), au 30 juin 2022 | identifiant absent ; par numéro : `LEGIARTI000036920600` | l'identifiant rend 404 ; `…36920600` D2231-2 « En vigueur depuis le 01 septembre 2017 » | oui |
| KALIARTI000005833834, R. 351-3 à R. 351-15 | non résolus, `renvoi_contredit` | le texte dit « du code de la sécurité sociale », les liens visent `cidTexte=LEGITEXT000006072050` | oui (erreur de la source) |
| L. 323-3 ancien → concordance | L. 5212-13 (`LEGIARTI000006903694`) | L. 323-3 : « Bénéficient de l'obligation d'emploi instituée par l'article L. 323-1 » ; L. 5212-13 : « … instituée par l'article L. 5212-2 » | oui |

```bash
# l'étage 4 tourne à chaque build (KALI ou LEGI) ; seul, sur une base :
.venv/bin/python -c "
from juris.cookbook.store import Store
from juris.cookbook.stages.stage4_renvois import resoudre_renvois
import json; s = Store('$JURIS_DATA_ROOT/derived/juris.sqlite')
print(json.dumps(resoudre_renvois(s)['resolution'], ensure_ascii=False, indent=1))"
# les mesures de cette section, en lecture seule (20 s) :
.venv/bin/python -c "
import json, sqlite3
from juris.cookbook.stages.stage4_renvois import mesure
db = sqlite3.connect('file:$JURIS_DATA_ROOT/derived/juris.sqlite?mode=ro', uri=True)
print(json.dumps(mesure(db), ensure_ascii=False, indent=1))"
```

#### Articles sans IDCC : des accords hors convention, situés par brochure (DATA-05)

La feuille de route comptait 311 articles sans IDCC (première campagne, sur
les deltas). Sur le fonds complet : **44 466 articles KALI sur 308 197
(14,4 %)**. Ce n'est pas un défaut d'ingestion. Mesuré le 6 décembre 2026
(`python -m juris.cookbook.rattachement --db <base> <dates>`, base
d'intégration rejouée, conteneurs relus au miroir : instantané du 8 novembre
et 16 deltas) :

| Où est le texte de l'article sans IDCC | Articles | Part |
|---|---|---|
| dans un conteneur `NATURE=TI` seulement | 44 270 | 99,56 % |
| dans un conteneur `TI`, et listé aussi dans les « Textes Attachés » d'une convention | 113 | 0,25 % |
| listé par aucun conteneur ; son `CONTEXTE` désigne un conteneur `TI` | 83 | 0,19 % |
| dans une convention seulement (rattachement manqué) | 0 | — |

La source déclare `NATURE=TI` sur les 974 conteneurs sans IDCC et
`NATURE=IDCC` sur les 420 autres, sans exception. Les conteneurs portent
aussi des numéros de brochure du Journal officiel (`NUMS_BROCH` : 364
conventions, 755 accords `TI`). Une brochure partagée avec une convention
situe **23 117** des 44 270 articles (52,2 %) ; les activités (`ACTS_PRO`)
n'en ajoutent que 2 329 ; **18 824** (42,5 %) ne se situent ni par l'une ni
par les autres, dont les accords nationaux interprofessionnels. D'où la
décision [0005](decisions/0005-accords-hors-convention-situes-par-brochure.md) :
aucun IDCC attribué, la brochure ingérée, les accords liés listés **à part**.

**Ingestion.** L'étage 1 lit `NATURE` et `NUMS_BROCH` de chaque conteneur
(`nodes.nature`, `nodes.brochures`). Sur la base rejouée (`build --fond kali
--force`, 6 min 55 s, +10 Mo) : 1 394 conteneurs, **1 394 identiques** au XML
rejoué (nature, IDCC, brochures ; `controle_ingestion()`), aucune incohérence
nature/IDCC à consigner. Le rejeu ne change rien d'autre : empreinte des
nœuds (hors provenance) et des arêtes identique avant et après, 23 166
créateurs identifiés, 81,55 % d'articles étendus datés ; un `build` suivant
n'écrit aucune ligne.

**Restitution.** `pit --idcc X` (et `norme_a_date`, `rechercher`) rend, dans
`hors_convention`, les accords `TI` en vigueur à la date qui partagent une
brochure avec X (un article au moins en vigueur, mêmes filtres de texte), et
le **décompte** de ceux qu'aucune brochure ne situe. Ce que `pit` rend, pour
les 420 conventions (`restitution()`) :

| | 1990-01-01 | 2003-01-01 | 2019-03-14 | 2026-12-02 |
|---|---|---|---|---|
| articles sans IDCC en vigueur | 9 828 | 8 781 | 16 612 | 20 421 |
| accords `TI` en vigueur | 230 | 413 | 722 | 787 |
| … liés à une convention au moins par brochure | 148 | 268 | 428 | 428 |
| … **non situés** (décomptés, jamais listés) | 82 | 145 | 294 | **359** |
| conventions ayant un accord lié | 105 / 420 | 169 / 420 | 247 / 420 | 302 / 420 |
| accords liés par convention : médiane · p90 · max | 1 · 5 · 10 | 2 · 10 · 16 | 3 · 17 · 30 | 3 · 13 · 30 |

Les deux ensembles de 428 ne sont pas les mêmes (12 accords sortent, 12
entrent). La population est celle de `pit` : tous les articles sans IDCC d'un
conteneur `TI`, les 113 « listés aussi » compris ; la mesure ci-dessus les
met à part, d'où 0, 1, 5 et 5 accords de plus qu'elle aux quatre dates. Les
distributions par convention sont identiques. Contrôle : au 1ᵉʳ janvier
1990, `pit --idcc 2120` rend 9 articles de la convention de la banque, et à
part un accord lié, la convention des banques de 1975 (`TI`, brochure 3161),
305 articles en vigueur.

**Coût.** Au 2 décembre 2026, sur les 420 conventions : +0,30 s par question
sous `--idcc` (médiane ; 0,59 s au plus), le temps de parcourir les accords
en vigueur ; la réponse de l'outil `norme_a_date` (vue courte, limite 20)
grossit de 804 caractères en médiane, de 7 581 au plus (IDCC 1597, 30
accords liés). Aucune ne franchit le plafond de 48 000 caractères du serveur
MCP qu'elle ne franchissait déjà (une sur 420, avant comme après).

**Limites (accords en vigueur au 2 décembre 2026).** Des 359 accords non
situés, 189 n'ont pas de brochure et 170 portent une brochure qu'aucune
convention ne porte : 14 brochures, dont 3107 (prévoyance du BTP : 29
accords, 2 217 articles), 3212 (travail temporaire : 46 accords, 1 626
articles ; les conventions 1413 et 2378 n'ont aucune brochure), 3109 (30
accords) et 3005T1 (16 accords : tome 1 des travaux publics, dont les cinq
conventions, IDCC 1702, 403, 2614, 2409 et 3212, portent les tomes 2 à 4).
La comparaison est une égalité exacte des numéros, comme dans la mesure de
la décision 0005 ; rapprocher les tomes d'une même brochure situerait ces 16
accords, et rien des deux premiers groupes. Les 83 articles
dont aucun conteneur ne liste le texte comptent dans `articles_en_vigueur`,
dans aucun accord. Enfin, la mesure comptait depuis DATA-08 les 42 326
articles de LEGI parmi les « sans texte parent » : elle est restreinte à
KALI, ses chiffres KALI sont inchangés.

#### 2.5 bis — Rattachements typés : textes attachés, niveau, code (DATA-10)

Décision [0010](decisions/0010-scope-v2-rattachements-types-niveau.md).
Mesuré le 6 décembre 2026 sur une copie de la base d'intégration rebâtie
(`build --fond kali --force` en 8 min 43 s, puis `build --fond legi
--force`).

**Le lien de l'article à son conteneur.** Chaque article KALI porte
`CONTEXTE/CONTENEUR@cid`. L'étage 1 l'ingère désormais (`nodes.conteneur`,
hors des `parents` qui fondent l'identification du créateur, DATA-07). Les
308 197 articles en ont un ; pour chacun, le conteneur porte l'IDCC de
l'article, ou aucun pour les 44 466 articles d'un accord `TI`
(`controle_principal`, 0 écart).

**Le même texte sous plusieurs conventions.** Un conteneur déclare ses
textes par rubrique (`STRUCTURE_TXT/TM`). 260 769 articles avec IDCC sont
listés sous leur propre convention : 151 506 par « Textes Attachés »,
51 179 par « Texte de base », 49 762 par « Textes Salaires », 8 322 par
« Textes Extensions ». Mais **12 726 articles** (12 613 avec IDCC, 113 sans)
ont un texte que liste aussi le conteneur d'**une autre convention** :
16 159 liens, 1 538 textes, 134 IDCC visés, par « Textes Attachés » (9 996
liens), « Textes Salaires » (6 150) et « Textes Extensions » (13). Ce sont
des accords communs : grilles régionales des ouvriers du bâtiment signées
pour les entreprises de moins et de plus de dix salariés (1596 et 1597),
accords des carrières et matériaux (87, 135, 211, 3249), petits
déplacements des travaux publics (1702, 2614), accords territoriaux
agricoles repris par la convention nationale de 2020 (7024, 7025 ; 39
textes « ex-IDCC »). L'étage 6 les écrit en rattachements `texte_attache`
(16 159 lignes), avec 1 851 rattachements `brochure` (544 accords `TI`, 306
IDCC, même règle que `link_agreements`).

Légifrance les présente ainsi, vérifié le 6 décembre 2026 sur trois textes :
l'avenant n° 65 (Côte-d'Or, Nièvre, Yonne, `KALITEXT000050130559`), dont
les articles désignent l'IDCC 7025, a pour fil d'Ariane la convention 7024
et pour IDCC « 7024 et 7025 » ; l'accord de salaires de Bourgogne-Franche-Comté
du 7 février 2017 (`KALITEXT000035176315`), articles sous 1596, a pour fil
d'Ariane la convention 1597 et pour IDCC « 1597 et 1596 » ; l'adhésion de
l'OTRE (`KALITEXT000023950439`), article sans IDCC, a pour fil d'Ariane
l'accord OPCA Transport (`TI`) et pour IDCC « 16 ». L'IDCC unique de
l'article n'est qu'un des rattachements que la source publie.

**Ce que `pit --idcc` voit, avant et après** (somme sur les 420
conventions de `census(idcc=X).in_force` ; `python -m
juris.cookbook.rattachement --db <base> --visibles <dates>`) :

| | 2003-01-01 | 2019-03-14 | 2026-12-02 |
|---|---|---|---|
| articles en vigueur sous leur propre IDCC (avant) | 48 246 | 126 309 | 172 038 |
| … plus ceux d'un texte attaché (après) | 48 473 | 134 039 | 182 040 |
| ajouts (article × convention) | 227 | 7 730 | 10 002 |
| articles distincts ajoutés, dont sans IDCC | 190, dont 16 | 6 237, dont 90 | 8 211, dont 92 |
| conventions touchées | 23 / 420 | 86 / 420 | 114 / 420 |
| ajouts par convention touchée : médiane · p90 · max | 5 · 30 · 52 | 32 · 133 · 1 466 | 24,5 · 140 · 1 896 |
| clés (IDCC, numéro) désignant plusieurs chroniques | 4 191 → 4 236 | 8 289 → 8 635 | 9 695 → 10 130 |

« Avant » est identique, à l'article près, à la mesure faite sur la base
non rejouée : le rejeu ne change aucun article. Au 2 décembre 2026, les plus
touchées : 1597 (1 875 articles propres, 1 896 ajoutés), 1702 (2 115 et
1 440), 7024 (1 610 et 497), 135, 1679 et 87 (480 ajoutés chacune, pour 32,
235 et 246 propres). Cinq conventions sans article propre en vigueur en
ont par leurs textes attachés (1326, 349, 390, 7021, 7023) ; au 1ᵉʳ janvier
2003, 3222 (16, des accords `TI`).

**Ce qui reste incertain, mesuré.** Le lien n'est pas daté : la liste des
textes d'un conteneur est celle de sa dernière version. 18 liens en vigueur
au 1ᵉʳ janvier 2003 et 133 au 14 mars 2019 visent une convention dont le
conteneur est publié après la date (0 au 2 décembre 2026). Les articles
ajoutés sont plus souvent régionaux : au 14 mars 2019, 37 % ont un texte
d'APPLI_GEO non nationale (2 314 sur 6 237), contre 9,7 % des articles
propres ; d'où `territoire` sur chaque rédaction. Ils rendent ambiguës 346
clés (IDCC, numéro) de plus au 14 mars 2019 (+4,2 %).

**Décision prise en autonomie, à valider par Reda** (point 4 de la
décision 0010) : ces articles sont listés avec ceux de la convention, après
eux, chacun avec son `rattachement` (convention visée, conteneur, texte,
rubrique, origine) ; le décompte les ventile (`par_rattachement`) et un
avertissement dit le lien et ses limites. `--sans-textes-attaches`
(`textes_attaches=False`) rend les réponses d'avant. La brochure reste à
part (décision 0005).

**Niveau.** Règles déterministes, lues dans la source. KALI : 420
conventions `branche` ; 974 conteneurs `TI` : 25 `accord_interprofessionnel`
(titre commençant par « Accord (national) interprofessionnel »), 94
`branche` (anciennes conventions, « Convention collective… »), 855
`accord_professionnel`. Articles : 276 976 `branche`, 30 330
`accord_professionnel`, 891 `accord_interprofessionnel`. Limite : un texte
interprofessionnel titré autrement (« Convention du 15 novembre 2024
relative à l'assurance chômage ») passe pour professionnel. LEGI : la
lettre du numéro (L. : `loi`, R. et D. : `reglement`), une annexe suit
l'article qu'elle annexe, à défaut la partie du code : 16 516 `loi`, 25 810
`reglement` (dont 51 annexes), aucun article sans niveau ; une
contradiction de la source consignée (D5424-6-1, rangé en partie
législative ; la lettre l'emporte).

**Code.** `pit --code LEGITEXT000006072050` sert le Code du travail ; un code
absent de la base est une erreur, `--idcc` et `--code` ne se combinent pas
(DATA-11).

**Rejeu, coût.** `build --fond kali --force` (8 min 43 s) puis `--fond legi
--force` (8 min 15 s) : aucun nœud créé, articles visibles par IDCC
identiques à l'article près, 23 166 créateurs et 81,55 % d'articles
étendus datés comme avant ; un `build` suivant n'écrit aucune ligne
(étage 6 : 0 ajoutée, 0 retirée ; 60 s pour KALI). Base : +41 Mo (table `rattachements` et ses index 5 Mo, index
`niveau` 8 Mo, colonnes). Au 2 décembre 2026, sur les 420 conventions,
`norme_a_date` (vue courte, limite 20) : temps médian inchangé (0,39 s ;
+0,19 s au plus) ; réponse plus longue de 1,0 Ko en médiane que celle du
contrat 1.1 (niveau, territoire), de 342 caractères en médiane de plus pour
les 114 conventions touchées ; aucune ne franchit le plafond de 48 000
caractères du serveur MCP qu'elle ne franchissait déjà (1090). Les champs
`rattachement` vides sont omis de la vue courte : sans cela, +1,9 Ko en
médiane, et l'IDCC 1258 passait le plafond.

**Banc v1, condition (c)** : 194/200, une affirmation fausse, les 200
réponses identiques à la passe d'intégration, contextes compris (§5 de
[`06`](06_banc_point_in_time.md)). 33 questions voient des articles attachés
sous leur clé ; aucun n'est du texte qu'elles désignent.

### 2.6 Ce que la requête faisait mal — corrigé le 2 décembre 2026

Les sections précédentes mesurent la base ; celle-ci mesure la requête
`pit`. Deux défauts, trouvés en relisant le code contre ce document, sont
consignés ici avec leurs chiffres, pour la même raison que le résultat
négatif du §2.4 : ils disent ce que valaient les réponses rendues avant.

| Défaut | Effet mesuré sur le fonds complet | Correction |
|---|---|---|
| La vigueur se lisait sur l'état **actuel** de l'article (`state IN ('VIGUEUR', …)`) | une rédaction remplacée ou abrogée depuis n'était **jamais** rendue. Au 1ᵉʳ janvier 2003 : 32 371 articles rendus sur 57 027 en vigueur, **24 670 rédactions historiques manquantes (43,3 %)**. Au 14 mars 2019 : 28 504 manquantes sur 142 921 (19,9 %). L'exemple du README (IDCC 1261, art. 1) perdait la rédaction 1999-2006 | la vigueur se lit sur l'intervalle de validité ; l'état actuel ne sert qu'à interpréter une date de fin absente |
| Une date de début absente valait « en vigueur depuis toujours » | 20 articles concernés | vigueur déclarée non déterminable, comme celle des 909 articles sortis de vigueur sans date de fin dans la source |
| `--require-extension` gardait les articles étendus **sans date d'extension** (`ext_start IS NULL OR …`) | au 14 mars 2019, **24 689 des 77 400** articles présentés comme « opposables à toute la branche » (32 %) n'avaient aucune date d'extension — un accord étendu en 2022 sans libellé sortait opposable en 2019 | seule une extension datée et antérieure fonde l'opposabilité |

Le symptôme commun aux trois : l'inconnu était traité comme une réponse.
Désormais chaque article désigné par les filtres reçoit l'une de trois issues
— **listé**, **écarté pour une raison connue** (étendu après la date, non
étendu), ou **non déterminable** — et la troisième est toujours décomptée,
avec sa raison, et listable (`--show-undetermined`). Les cas sont figés dans
`tests/test_pit.py`.

```
$ juris.py pit --at 2019-03-14 --require-extension
52 704 article(s) en vigueur au 2019-03-14 et opposable(s) à toute la branche — 20 affiché(s)
  …
  · en vigueur mais non opposables à toute la branche, écartés : 6 187 étendu(s) après cette date, 21 650 non étendu(s)
  ⚠ 24 685 en vigueur, non listé(s) : étendu, mais la source ne date pas l'extension : opposabilité à cette date non déterminable
  ⚠ 37 695 en vigueur, non listé(s) : statut d'extension non renseigné par la source (rédaction historique ou texte sans régime d'extension)
  ⚠ 876 non listé(s) : vigueur à cette date non déterminable (date de début absente, ou article sorti de vigueur sans date de fin dans la source)
```

**Ce qui restait : les rédactions historiques (DATA-01, décision 0004).**
Les 37 695 « non renseignés » se partageaient entre 9 191 articles d'état
`VIGUEUR` — textes sans régime d'extension — et **28 504 rédactions
historiques**. Pour ces dernières, l'information n'était pas absente de la
base : l'étage 2 ne propageait la date d'extension du texte parent qu'aux
articles encore étendus *aujourd'hui*. **41 322** rédactions historiques ont
un texte parent dont l'extension est datée. Les qualifier appelait deux
réserves, mesurées avant de décider :

| Question | Mesure | Lecture |
|---|---|---|
| Le libellé du texte dit-il quels articles l'arrêté exclut ? | **aucun** des 17 144 libellés du miroir (17 069 dans l'instantané global, `reserves()`) ne mentionne exclusion ni réserve ; 120 caractères au plus | résultat négatif : les exclusions sont des notes dans le corps des articles, « (1) Termes exclus de l'extension (arrêté du …) » |
| Là où la source tranche, hériter du texte est-il juste ? | articles actuels sous un texte à extension datée : **99,4 %** `VIGUEUR_ETEN` (123 874 sur 124 681) ; 98,2 % pour les rédactions postérieures à l'extension du texte | calibration de l'héritage, rendue par chaque `build` (clé `calibration`) |
| Les exclusions rendent-elles l'héritage moins sûr que le confirmé ? | notes « exclu(e)(s) de l'extension » dans le corps : 1,65 % des étendus confirmés, 1,8 % des 14 388 hérités au 14 mars 2019 ; une note de portée « article » accompagne 521 `VIGUEUR_ETEN` contre 5 non étendus | non : la source ne reporte pas ces exclusions dans l'état de l'article, confirmé ou non |

Décision 0004 : l'étage 2 fait hériter l'extension datée du texte parent aux
articles dont la source ne dit rien, et le consigne (`ext_source = 'texte'`,
contre `'article'` quand l'état de l'article confirme l'extension). La
requête en fait une **issue distincte** : ni listée par défaut sous
`--require-extension`, ni confondue avec l'absence d'information ; listée
par `--include-inherited`.

| Articles en vigueur, statut d'extension « non renseigné » | avant | après | devenus « extension héritée » | devenus « étendu après » |
|---|---|---|---|---|
| 14 mars 2019 (142 921 en vigueur) | 37 695 (26,4 %) | 21 756 (15,2 %) | 14 388 | 1 551 |
| 1ᵉʳ janvier 2003 (57 027 en vigueur) | 31 073 (54,5 %) | 28 851 (50,6 %) | 1 977 | 245 |

En 2003 le gain est faible, et la limite est la source : 19,8 % seulement
des textes `ABROGE` portent encore un libellé d'extension (80,1 % des
`VIGUEUR_ETEN`) ; 22 448 rédactions historiques en vigueur à cette date
relèvent d'un texte sans extension datée. Les opposables confirmés ne
changent pas (52 704 et 3 654).

Ce tableau compare deux états d'une même base (celle du 1ᵉʳ décembre). La
base partagée a ensuite été reconstruite entièrement (`build --force`,
2 décembre), avec la grammaire d'extension complétée au §2.2 : 43 articles
étendus de plus sont datés, 27 rédactions de plus héritent, et 1 442
articles étendus voient leur date d'opposabilité reculer, aucune avancer
(173 textes dont la date de publication est désormais lue ; DATA-04 en
projetait 1 388). Ces écarts relèvent de la grammaire, pas de
l'héritage : le tableau ci-dessus, mesuré sur une seule base, isole ce
dernier. Après ce rejeu,
au 14 mars 2019 : **21 747** non renseignés (15,2 %), 14 397 hérités,
52 738 opposables ; au 1ᵉʳ janvier 2003 : **28 848** (50,6 %), 1 980
hérités, 3 674 opposables. Calibration inchangée : 123 917 `VIGUEUR_ETEN`
sur 124 726 (99,4 %).

```
$ juris.py pit --at 2019-03-14 --require-extension
52 738 article(s) en vigueur au 2019-03-14 et opposable(s) à toute la branche — 20 affiché(s)
  …
  · en vigueur mais non opposables à toute la branche, écartés : 7 738 étendu(s) après cette date, 21 650 non étendu(s)
  ~ 14 397 en vigueur, non listé(s) : extension datée et antérieure, héritée du texte parent mais non confirmée à l'article (rédaction historique : la source ne dit plus si elle était étendue) — --include-inherited pour les lister
  ⚠ 24 651 en vigueur, non listé(s) : étendu, mais la source ne date pas l'extension : opposabilité à cette date non déterminable
  ⚠ 21 747 en vigueur, non listé(s) : statut d'extension non renseigné par la source (rédaction historique ou texte sans régime d'extension)
  ⚠ 876 non listé(s) : vigueur à cette date non déterminable (date de début absente, ou article sorti de vigueur sans date de fin dans la source)
```

**Corrigé le 6 décembre 2026 : la rédaction d'un avenant datée par
l'extension de l'avenant (DATA-07).** Le défaut que la mesure de DATA-01
avait trouvé est décrit au paragraphe qui clôt cette section, tel qu'il a été
mesuré alors, avec ses chiffres. La correction a commencé par relire les XML,
pas la base.

*Ce que disent les liens.* Relus au miroir sur une convention (IDCC 1486 :
1 953 articles, 3 195 `LIEN`), puis sur les 308 197 articles du fonds par la
relecture indépendante du banc (`corpus_xml.sqlite`). Un `LIEN` porte
`typelien`, `sens`, `cidtexte` (le texte lié), `id` (l'élément lié, souvent
l'article de l'avenant), `datesignatexte`, `naturetexte`, `num`, `numtexte`,
`nortexte`.

| Constat | Mesure sur le fonds |
|---|---|
| `MODIFIE` ou `CREE` de sens `cible`, sur une rédaction, désigne le texte qui l'a produite | 24 927 liens. L'article lié porte le lien réciproque, de sens `source`, vers la rédaction : 24 798 sur 24 819 ; il entre en vigueur le même jour qu'elle : 22 948 |
| `datesignatexte` est la signature du texte à l'autre bout du lien | signé au plus tard au début de la rédaction : 23 030 ; après : 1 891, dont 1 679 dont l'article lié commence avec la rédaction (avenant rétroactif) |
| le suffixe du libellé n'est **pas** l'état de l'élément lié | « (VNE) » sur 20 271 des 21 240 liens `MODIFIE` de sens `cible`, dont 14 016 vers un article aujourd'hui `VIGUEUR_ETEN` ; « (VE) » domine les citations de sens `cible` (15 935) ; `(SAE)` 38. Sens non établi : non interprété |
| l'étage 1 perdait le sens, la date et l'élément lié | il rangeait aussi `CREE` (9 409 liens) parmi les citations, et, l'identité d'une arête ignorant type et sens, fondait en une seule arête deux liens de sens contraires vers le même texte (56 paires `MODIFIE` + `MODIFICATION`) |
| `MODIFICATION` de sens `cible` n'est pas un lien de création | 248 liens ; exemple : l'article 2 de l'avenant n° 4 du 14 décembre 2010 (IDCC 1631, `KALIARTI000023714612`) modifie l'accord prévoyance de 2004 (`MODIFIE`, `source`) et s'en dit aussi « modifié » (`MODIFICATION`, `cible`). La règle R4 ne retient que `MODIFIE` et `CREE` |

L'étage 1 garde désormais `typelien`, `sens`, `datesignatexte` et l'élément
lié sur chaque arête de lien ; type et sens entrent dans son identité ;
`CREE` donne une arête `cree`. L'étage 2 identifie le créateur ainsi : parmi
les liens `MODIFIE` ou `CREE` de sens `cible` vers un autre texte que le
parent, ceux dont l'article lié entre en vigueur le même jour que la
rédaction ; à défaut, celui signé au plus tard au début de la rédaction, à la
signature la plus récente (la règle R4 de la vérité du banc, qui ignore les
avenants rétroactifs). La date d'opposabilité est la plus tardive de celle du
texte parent et de celle du ou des créateurs ; la nouvelle colonne
`ext_texte` nomme le texte qui la fournit. `ext_source` garde son sens
(décision 0004) : `pit` n'a pas changé. Rejoué, le fonds compte 1 111 106
arêtes au lieu de 1 093 384 : `cite` 129 783 → 124 886, `cree` 5 429,
`modifie` +56, `abroge` +34, `renvoi` 96 144 → 113 244 (les liens sans cible
d'un article ne sont plus fondus en un seul, mais en un par type). Les
arêtes de lien de l'ancien format, doublées par leur réécriture, sont
retirées par l'étage 2 du même `build --force` (284 545 sur la copie). Nœuds
inchangés hors colonnes d'extension.

| Couverture de l'identification | |
|---|---|
| rédactions portant au moins un lien `MODIFIE`/`CREE` de sens `cible` vers un autre texte | 23 366 |
| créateur identifié | **23 166 (99,1 %)** : 21 494 par l'article lié du même jour, 1 672 par la signature ; 32 à plusieurs créateurs |
| créateur sans extension datée (non étendu, ou sans libellé) | 4 343 |
| créateur étendu après le texte parent | 10 463 |
| liens `cible` tous postérieurs au début, sans article lié du même jour (modifiée sans nouvelle rédaction) | 200 |
| rédaction suivante d'une chronique sans aucun lien créateur | 10 514 |

Contre la méthode par `DATE_DEBUT` de DATA-01, sur sa population (rédactions
postérieures à l'extension datée de leur texte, base de référence) :

| | `VIGUEUR_ETEN` (38 321) | historiques (13 176) |
|---|---|---|
| créateur trouvé par DATA-01 | 5 354 | 3 651 |
| créateur trouvé par DATA-07 | **6 310** | **4 427** |
| trouvé par les deux | 5 120, même texte dans 100 % | 3 583, 100 % |
| par DATA-01 seule | 234, dont 232 où la rédaction est la *source* du lien : c'est elle qui modifie ce texte | 68 |
| rédaction d'origine de son texte parent (première de sa chronique, ou entrée en vigueur avec lui) : le parent est le créateur | 31 546 | 7 589 |
| sans créateur identifié | 465 (423 rédactions suivantes sans lien, 42 liens postérieurs) | 1 160 |

Les « quelque 33 000 sans créateur » de DATA-01 sont donc, pour l'essentiel,
des articles d'origine de textes entrés en vigueur après leur extension : leur
date était juste. Le défaut porte sur les rédactions d'avenant, 6 310 dans
cette population, et sur les 465 dont le créateur reste inconnu.

*Effet.* Base de référence (rejouée le 2 décembre) contre la copie
reconstruite (`build --force`, 6 décembre). « Créateur pas encore étendu » :
un créateur identifié a été étendu après la date, ou son extension n'est pas
datée.
Listé `opposable` ou `extension_heritee`, c'est une affirmation fausse.

| 14 mars 2019 | avant | après, créateur seul | après, avec la règle sans créateur |
|---|---|---|---|
| opposables (`--require-extension`) | 52 738 | 52 449 | **51 974** |
| dont créateur pas encore étendu | **289** | 0 | 0 |
| extension héritée | 14 397 | 14 159 | 13 919 |
| dont créateur pas encore étendu | **238** | 0 | 0 |
| étendus après la date | 7 738 | 8 154 | 8 153 |
| étendus, extension non datée | 24 651 | 24 715 | 25 190 |
| non renseignés | 21 747 | 21 794 | 22 035 |

| 1ᵉʳ janvier 2003 | avant | après, créateur seul | après, avec la règle sans créateur |
|---|---|---|---|
| opposables | 3 674 | 3 673 | **3 416** |
| dont créateur pas encore étendu | **1** | 0 | 0 |
| extension héritée | 1 980 | 1 979 | 1 612 |
| dont créateur pas encore étendu | **1** | 0 | 0 |
| étendus après la date | 694 | 695 | 689 |
| étendus, extension non datée | 15 637 | 15 638 | 15 900 |
| non renseignés | 28 848 | 28 848 | 29 216 |

DATA-01 comptait 167 opposables et 180 héritées à tort au 14 mars 2019, avec
une identification partielle et qui prenait parfois le sens à l'envers ; la
même mesure, sur l'identification complète, en trouve 289 et 238. En 2003 le
défaut est marginal : les liens structurés de création ne deviennent courants
qu'en 2007 (161 des 23 549 arêtes sont signées avant) ; plus tôt, les
modifications ne sont nommées que par un libellé (`MODIFICATION`, sans
identifiant). Sur le fonds, 10 431 dates d'opposabilité reculent, aucune
n'avance, 2 233 sont retirées ; le seuil `extension_datee_pct` du cookbook
passe de 81,93 % à 81,55 % (123 304 articles étendus datés sur 151 201) :
ce sont des dates que rien ne fondait, pas une perte d'information.

*Contrôle indépendant.* La règle R4 du banc relit les XML par un autre code
(`juris/eval/truth.py`). Sur les 151 201 rédactions `VIGUEUR_ETEN`
(`audit_extension`, §6 de `06`) :

| Catégorie d'audit | base de référence | après DATA-07 |
|---|---|---|
| accord, date | 109 931 | **115 075** |
| base plus tôt que la vérité | **5 158** (médiane de la fenêtre fautive : 156 jours) | **13** |
| base plus tard | 12 | 13 |
| base datée, vérité non | 8 816 | 8 203 |
| accord, pas de date | 7 168 | 7 781 |
| base sans date, vérité datée | 20 116 | 20 116 |

Rédaction par rédaction, toutes les transitions vont vers l'accord avec la
vérité : 5 144 « plus tôt » deviennent « accord » (4 318 par lien `MODIFIE`,
826 par lien `CREE`), 613 « base datée, vérité non » deviennent « accord, pas
de date » (460 introducteur inconnu, 95 créateur non daté, 58 lien
postérieur). Une seule va ailleurs, « plus tôt » → « plus tard » : la rédaction
du 1ᵉʳ janvier 2019 de l'IDCC 1951 (`KALIARTI000041486292`) porte deux liens,
l'avenant n° 61 de 2017 et l'avenant n° 72 du 25 juin 2019, dont l'article
entre en vigueur le 1ᵉʳ janvier 2019 ; la vérité retient le premier (signé
avant), la base le second (rétroactif, étendu le 9 avril 2020). Les 13 « plus
tôt » restants passent par le texte contenant, pas par un avenant. Vérifié
sur Légifrance : `KALIARTI000039793511` (IDCC 1486), « Création
Complémentaire santé - art. 1er », en vigueur depuis le 1ᵉʳ janvier 2020 ;
l'avenant n° 2 du 25 septembre 2019 est étendu par arrêté du 5 février 2020,
JORF du 12 février — `pit` le rendait opposable dès le 1ᵉʳ janvier, sur
l'extension de l'accord de 2015. `KALIARTI000046100283` (IDCC 1982),
« Modifié par Avenant n° 1 du 10 mars 2022 », rédaction du 1ᵉʳ janvier 2022 :
le cas rétroactif, que la règle de la vérité ne voit pas.

Banc EVAL-01, condition (c) rejouée sur la copie : **186 réponses justes sur
200** (185 avant), 9 affirmations fausses (10), opposabilité exacte 65 sur 68
(64). Une seule question change, celle que le §5 de `06` attribuait à
DATA-07 : S3-004 (IDCC 2264, article 1er au 12 avril 2024, non adhérent),
rédaction introduite par un avenant étendu au JORF du 1ᵉʳ juin 2024 —
« applicable » avant, « non opposable » après, comme la vérité. La règle sans
créateur ne touche aucune des 200 questions ; selon la vérité alternative,
180 au lieu de 179. Passages : `eval/pit_v1/agents/DATA-07/`.

*Décisions prises en autonomie, à valider par Reda.* Principe du banc : une
affirmation fausse coûte plus qu'un « non déterminable » motivé.

1. **Créateur identifié mais sans extension datée** : la rédaction est
   indéterminée (`ext_start` vide, `ext_texte` nomme le créateur), pas « non
   opposable ». 2 014 rédactions, dont 137 `VIGUEUR_ETEN` ; 82 ont un
   créateur absent de la base ; 17 `VIGUEUR_ETEN` ont un créateur
   `VIGUEUR_NON_ETEN` : la source se contredit, l'article se dit étendu et
   l'avenant qui l'a produit non. « Non opposable » obligerait à
   contredire l'état de l'article, ou à l'inventer pour une rédaction
   historique. 485 dates du parent retirées.
2. **Créateur non identifié** (rédaction suivante sans lien, ou liens
   seulement postérieurs) : indéterminée, réglable par `SANS_CREATEUR`
   (`'indetermine'`, ou `'parent'` pour revenir à la date du texte parent ;
   un `build` sans `--force` suffit, 40 s). 1 748 dates retirées ; au 14 mars
   2019, 475 opposables et 240 héritées de moins, au 1ᵉʳ janvier 2003, 257 et
   367. Ce qui le fonde : des 1 641 rédactions suivantes sans lien qui avaient
   une date du parent, 554 portent un libellé `MODIFICATION` nommant un texte
   signé avant leur début ; 463 y lisent une extension, **postérieure à celle
   du parent dans 396 cas (86 %)**. 874 n'ont que le libellé de création de
   l'article, qui ne dit rien de la rédaction. Exemple :
   `KALIARTI000005766524` (mutualité), en vigueur depuis le 20 septembre
   2006 ; Légifrance cite la convention de 2000 et deux avenants de 2003 et
   2004, aucun texte de 2006. La vérité du banc s'abstient de même
   (« introducteur inconnu »).

*Limites.* Les libellés `MODIFICATION` et `CREATION` sans identifiant
(10 985 et 94 583 liens) ne sont pas lus pour identifier un créateur : ils
nomment l'avenant et souvent son extension, mais l'étage 1 n'en garde qu'un
par article et par type (identité de l'arête `renvoi`). Les liens
`EXTENSION` (6 203, vers l'arrêté au JORF) restent des citations : le motif
`ETEN` ne se trouve pas dans `EXTENSION`, défaut antérieur, non corrigé ici.
Un parent sans extension datée rend la date inconnue même si le créateur est
daté. Une rédaction suivante de texte identique à la précédente
(renumérotation) est déclarée indéterminée au lieu d'hériter de la
précédente. La contradiction de la source (créateur non étendu sous un
article étendu) n'est pas consignée dans `anomalies` : `ext_texte` la rend
lisible. Une base dont l'étage 1 n'a pas été rejoué garde la date du parent
partout (`identification_active` faux dans le rapport du `build`).

**Défaut trouvé en mesurant, commun au confirmé et à l'hérité, non corrigé
alors (DATA-07).** Une rédaction créée par un avenant est rangée sous la
convention de base et en hérite la date d'extension ; elle n'est pourtant
opposable à toute la branche qu'à l'extension de l'avenant. Quand l'avenant
créateur est identifiable (arête `modifie` vers un texte de même date de
début que la rédaction), il est étendu **après** le début de la rédaction
dans 3 428 cas `VIGUEUR_ETEN` sur 5 304 (65 %) et 2 415 historiques sur
3 326 (73 %), avec un retard médian de 260 jours (p10 93, p90 608). Au
14 mars 2019, **167 articles rendus opposables par `--require-extension` ne
l'étaient pas encore**, et 180 des 14 388 hérités sont dans le même cas.
L'identification ne couvre que 5 304 des quelque 38 000 rédactions actuelles
postérieures à l'extension de leur texte : le défaut réel peut être d'un
autre ordre.

### 2.7 Le Code du travail en base (LEGI) — mesuré le 6 décembre 2026

> Depuis DATA-14 (2026-12-07), la déclaration s'appelle `legi_social_v1` et
> porte aussi la sécurité sociale et l'action sociale : §2.7 bis. Les
> chiffres du Code du travail ci-dessous sont inchangés.

Corpus : LEGI, instantané du 8 novembre 2026 et 31 deltas jusqu'au
5 décembre, limité au Code du travail par la déclaration
`legi_code_travail_v1` (`LEGITEXT000006072050`, ancien code compris : il est
publié dans le même texte, §4 bis de [`03`](03_sources_donnees.md)). Même base
que KALI : `build --fond legi` ajoute LEGI sans rejouer KALI, en 7 min 05 s
pour 2 903 580 fichiers lus, puis ne fait plus rien (8,8 s, les 32 archives
« déjà rejouées », étage 3 compris) ; DATA-08, décision
[0008](decisions/0008-legi-code-du-travail-base-multi-fonds.md), proposée.
Le premier passage montait à **4,49 Go** de mémoire : `tarfile` garde
l'en-tête de chacun des 2,8 millions de fichiers lus. `Mirror.iter_members`
ne les garde plus ; même build, **159 Mo** au plus.

| En base (`fond = 'legi'`) | Nombre |
|---|---|
| Nœuds | **52 958** |
| Rédactions d'articles | **42 326** |
| …de l'ancien code (subdivisions « … ancienne », Annexes) | 15 134 |
| …en vigueur au 6 décembre 2026 | 11 602 |
| Subdivisions | 10 631 |
| Chroniques (liens de version de la source) | **21 914** |
| …à plusieurs rédactions | 10 632 (48,5 % ; 7,0 % sur KALI) |
| Rédactions pour la plus longue chronique | 23 |
| Arêtes ajoutées | 433 083 : `cite` 268 139, `contient` 63 591, `concorde` 50 349, `modifie` 20 438, `remplace_version` 20 412, `abroge` 10 154 |
| Nœuds portant une anomalie | 359 : 350 `mort_ne`, 8 `validite_inversee`, 1 `mort_ne_avec_duree` |

Les deux seuils déclarés, fixés avant la mesure, ne sont pas tenus :
**84 chroniques se chevauchent** (0,79 % des chroniques à plusieurs
rédactions ; 98 paires, 92 recouvrements partiels, 6 au même début, aucun
doublon d'intervalle) et aucune n'est consignée, l'étage 3 ne le faisant pas
encore (DATA-06). On compte aussi 794 trous dans 772 chroniques.

**La clé (code, numéro) : fiable à une date, rompue dans le temps.**
L'équivalent du piège du §2.3 se mesure par `stage1_legi.cle_code_numero()` :

| Mesure | Code du travail | KALI, clé (IDCC, numéro), §2.3 |
|---|---|---|
| Numéros portés par plus d'une rédaction | 10 628 | 19 250 |
| …mêlant plusieurs chroniques (articles distincts) | **78 (0,7 %)** | 14 664 (76,2 %) |
| Chroniques qui changent de numéro | 60 | — |

Dans le code, un numéro désigne un article. Les 78 exceptions sont surtout
des annexes (« Annexe I », « Annexe à l'article R233-84 » : 9 chroniques)
et quelques numéros réemployés (`R5312-47` : 3 chroniques ; `D2241-5`,
`D3121-4`) ; les 60 changements de numéro sont des annexes rebaptisées
(« Annexe à l'article R233-84 » devenue « R233-84 annexe »). À une date
donnée, le numéro suffit presque :

| Date | Rédactions en vigueur | Numéros à plusieurs rédactions | …de chroniques distinctes |
|---|---:|---:|---:|
| 2005-01-01 | 5 163 | 5 | 2 |
| 2008-04-30 | 5 558 | 7 | 2 |
| 2008-05-01 | 10 195 | 0 | 0 |
| 2010-01-01 | 10 139 | 0 | 0 |
| 2019-03-14 | 10 982 | 3 | 2 |
| 2026-12-06 | 11 602 | 3 | 3 |

Les cas d'une seule chronique sont des chevauchements de la source (ceux
du seuil). **Mais la clé se rompt le 1er mai 2008** : la recodification
renumérote tout le code, et aucun numéro n'est commun à l'ancien et au
nouveau (trois chiffres avant le tiret contre quatre ; trois rédactions font
exception, comme `L243-10-1`, rangé en 2018 dans la Partie législative
nouvelle).
L'ancien `L122-14-13` devient `L1237-5` à `L1237-10`. Le pont est dans la
source : sur les 50 349 arêtes `concorde`, **38 467 vont d'une rédaction de
l'ancien code (7 842 sur 15 134) vers une du nouveau (16 665)** ; 4 529 des
6 804 chroniques de l'ancien code en ont au moins une. Les 2 943 de nouveau à
nouveau sont les renumérotations postérieures (`L2439-1` → `L243-10-1` en
2018), les 6 530 d'ancien à ancien celles d'avant 2008. Une question datée
d'avant 2008 et une d'après sur « le même article » portent deux numéros ;
seule la concordance les relie, et elle ne fait pas une chronique (une
ancienne rédaction peut en donner six).

**Les renvois KALI → Code du travail : une hypothèse de départ infirmée, et
ce qu'elle cachait.** La tâche partait de « 96 144 renvois KALI sans cible,
l'essentiel vers le Code du travail » (§2.5). Mesuré :

- ces 96 144 arêtes sont **une par article** (96 130 sources distinctes) :
  le parseur KALI fait pointer un lien sans cible vers l'article lui-même, et
  l'identifiant de l'arête ne dépend pas du libellé ; un article à plusieurs
  liens sans cible n'en garde qu'un, le dernier lu ;
- leurs libellés sont à **94,7 % des titres de textes KALI** (« Accord
  1990-05-09 étendu par arrêté du 6 mai 1991… ») ; 2,8 % (2 677) mentionnent
  le Code du travail. Dans les XML (état du rejeu, 308 197 articles), les
  liens sans cible et à libellé sont surtout des liens de provenance :
  94 548 `CREATION`, 10 985 `MODIFICATION`, 6 506 `RATTACHEMENT`, et
  seulement 8 653 `CITATION` ;
- les vrais liens vers le Code du travail ont une cible : **83 316 `LIEN`**
  de `cidtexte` `LEGITEXT000006072050`, dans 46 280 articles (15,0 %) ; 81 272
  nomment un article (`id` `LEGIARTI`, 3 846 distincts), 1 311 une
  subdivision, 733 le code. La base n'en garde que **46 305 arêtes** `cite`
  vers `kali_unk:LEGITEXT000006072050` : le parseur KALI vise `cidtexte`,
  donc toutes les citations d'un article vers le code se confondent en une
  seule, et l'article cité est perdu ;
- 16 621 de ces liens (20,0 %) citent un numéro de l'ancien code.

Ce que l'ingestion de LEGI permet d'en résoudre, mesuré sur les liens bruts :

| Résolution | Liens | Part |
|---|---:|---:|
| Par identifiant : la rédaction citée est en base | 64 519 sur 81 272 | 79,4 % |
| …dont vers l'ancien code | 16 337 | |
| …dont ancien code avec une concordance vers le nouveau | 14 626 | 89,5 % de l'ancien |
| Identifiant absent du code (1 002 identifiants) | 16 753 | 20,6 % |

Les identifiants absents ne sont pas des articles manquants : `D2231-2`,
cité 4 294 fois sous `LEGIARTI000018485207`, est en base sous trois
rédactions d'autres identifiants (`LEGIARTI000018535743`…).
Aucun des 1 002 identifiants n'existe dans l'instantané LEGI, tous textes
confondus (un passage sur ses 2,8 millions de fichiers) : ce sont des
rédactions que la DILA ne publie plus, et des articles du code lui-même
citent encore `LEGIARTI000018485207`. Un lien par identifiant est exact
quand il aboutit, et muet une fois sur cinq.
Le numéro retrouve l'article, et à une date il désigne presque toujours une
seule rédaction (tableau ci-dessus) : sur les 46 305 libellés que garde la
base, les 35 058 qui portent un numéro du nouveau code le trouvent tous dans
LEGI, et 10 268 des 10 270 de l'ancien (10 008 avec une concordance) ; 977
libellés n'ont pas de numéro. C'est la matière de DATA-03 (faite : §2.5, 98,74 % des
liens résolus, l'identifiant cité désignant en fait l'article) ; la limite du §2.5 se relit ainsi : le
Code du travail ne résout pas 96 144 renvois, il résout l'essentiel de
83 316 citations que la base ne conservait pas.

**Ce qui change pour les requêtes KALI.** Avec `--idcc`, rien : `pit` sur
les IDCC 1261 et 1596 et `timeline --idcc 1261 --num 1` rendent des sorties
identiques, octet pour octet, avant et après l'ingestion. Sans `--idcc`,
`pit` compte désormais les articles du code, sa requête ne filtrant pas le
fonds : au 14 mars 2019, 153 903 articles en vigueur au lieu de 142 921
(+10 982, les rédactions du code en vigueur ce jour-là), 32 729 « non
renseignés » au lieu de 21 747, 884 non déterminables au lieu de 876. Les
52 738 opposables ne changent pas. Le filtre de fonds revient à la requête
(ACCES-01, DATA-10), pas au parseur.

**Cinq articles vérifiés contre Légifrance**, la page de l'article à la date
(`legifrance.gouv.fr/codes/article_lc/<id>/<date>`), lue le 6 décembre 2026 :

| Article, date | Rédaction rendue par la base | Légifrance | Accord |
|---|---|---|---|
| L6332-1, 2020-01-01 | `LEGIARTI000038951617`, [2019-08-23, 2021-08-25[, une des 9 de la chronique | « En vigueur du 23 août 2019 au 25 août 2021 », même identifiant, même début de texte | oui |
| L6122-1, 2024-06-01 | `LEGIARTI000048600448`, [2024-01-01, ∞[ ; la mort-née `…48590801` écartée | « En vigueur depuis le 01 janvier 2024 », même identifiant | oui |
| L1234-9, 2015-06-01 | `LEGIARTI000019071120`, [2008-06-27, 2017-09-24[, « une année d'ancienneté » | « En vigueur du 27 juin 2008 au 24 septembre 2017 », modifié par la loi 2008-596 | oui |
| L122-14-3 (ancien code), 2000-01-01 | `LEGIARTI000006645960`, [1991-01-20, 2008-05-01[ | « En vigueur du 20 janv. 1991 au 01 mai 2008 », abrogé par l'ordonnance 2007-329 | oui |
| L1237-19, 2017-06-01 | aucune : seule rédaction [2018-01-01, ∞[ | « En vigueur depuis le 01 janvier 2018 », créé par l'ordonnance 2017-1387 | oui (absence) |

Cinq sur cinq ; le cas mort-né (L6122-1) est celui que l'intervalle vide de
la décision 0008 tranche : avec une fin neutralisée, la rédaction mort-née
aurait été déclarée non déterminable à côté de la bonne.

**Ce que la base ne dit pas encore.** Le `NOTA` (7 897 articles,
dispositions d'entrée en vigueur) n'est pas ingéré (il l'est depuis DATA-13,
§2.7 ter) ; les liens `CREE`,
`CODIFICATION`, `TRANSFERT` sont comptés, sans arête ; les listes de
suppression des deltas ne sont pas lues (aucune ne touche le code à ce jour ;
lues et appliquées depuis DATA-17, §2.10).

```bash
.venv/bin/python scripts/juris.py sync  --fond legi --include-global --apply   # 1,41 Go
.venv/bin/python scripts/juris.py build --fond legi
.venv/bin/python -c "
import json, sqlite3
from datetime import date
from juris.cookbook.stages.stage1_legi import cle_code_numero
db = sqlite3.connect('file:$JURIS_DATA_ROOT/derived/juris.sqlite?mode=ro', uri=True)
dates = [date(2005,1,1), date(2008,4,30), date(2008,5,1), date(2010,1,1), date(2019,3,14), date(2026,12,6)]
print(json.dumps(cle_code_numero(db, 'LEGITEXT000006072050', dates), ensure_ascii=False, indent=1))"
.venv/bin/python -c "
import glob, json, sqlite3
from juris.cookbook.stages.stage1_legi import citations_kali
r = '$JURIS_DATA_ROOT/raw/kali/'
arcs = sorted(glob.glob(r + 'Freemium_kali_global_*.tar.gz')) + sorted(glob.glob(r + 'KALI_*.tar.gz'))
db = sqlite3.connect('file:$JURIS_DATA_ROOT/derived/juris.sqlite?mode=ro', uri=True)
print(json.dumps(citations_kali(arcs, 'LEGITEXT000006072050', db), ensure_ascii=False, indent=1))"
```

La seconde lit les archives KALI en une minute. Les cinq vérifications se
refont par `stage1_legi.redactions(db, 'LEGITEXT000006072050', 'L6332-1',
date(2020, 1, 1))` (vigueur lue comme `pit`, provenance comprise), puis la
page Légifrance de l'article à la date.

### 2.7 bis La sécurité sociale et l'action sociale en base (DATA-14) — mesuré le 7 décembre 2026

Trajectoire B1 de l'étude de généralisation (§6.4 de
[`07`](07_generalisation.md)), décidée par Reda le 2026-12-07 : le Code de
la sécurité sociale (`LEGITEXT000006073189`) et le Code de l'action sociale
et des familles (`LEGITEXT000006074069`) rejoignent le Code du travail dans
la déclaration LEGI, renommée `legi_social_v1` (1.2.0). Identifiants et
titres relevés sur `texte/version` ; structure au §4 bis de
[`03`](03_sources_donnees.md). Mesuré sur une copie de la base
d'intégration n° 3 (`agents/DATA-14.sqlite` : KALI, Code du travail, étages
1 à 4 et 6, index plein texte). Décision
[0016](decisions/0016-idempotence-par-perimetre-legi-social.md), proposée.

**Ajouter un code sans `--force`.** L'idempotence était par nom d'archive :
la base avait « déjà rejoué » les 32 archives LEGI, et la déclaration
élargie n'y changeait rien (§2 de `07`). Elle est désormais par archive et
par texte (`archives.perimetre`) ; une base antérieure, qui n'a rien
consigné, est lue comme ayant rejoué les textes dont elle porte le nœud :
ici le seul Code du travail.

| Passage, même base | Archives | Fichiers lus | Écritures | Durée, mémoire |
|---|---|---:|---|---|
| `build --fond legi`, déclaration élargie, sans `--force` | les 32, relues pour les deux textes seuls (périmètre déduit : Code du travail) | 2 903 580 | 52 861 nœuds créés ; étage 3 : 44 481 chroniques, 2 220 lignes d'anomalies ; étage 4 : +18 202 renvois, 5 modifiés, 2 retirés ; index : +44 481 articles | 8 min 59 s, 330 Mo |
| le même, rejoué | 0 (« déjà rejouée » ×32) | 0 | **0 ligne** (étages 3, 4, index) | 1 min 06 s |
| `build --fond kali` ensuite | 0 | 0 | **0 ligne** (étages 2, 3, 4, 6, index) ; 23 168 créateurs, 123 306 articles étendus datés (81,55 %), inchangés | 2 min 50 s |

Le gain n'est pas le temps : la lecture de LEGI (2,8 millions de fichiers de
l'instantané) domine, rejeu partiel ou complet. C'est l'absence de
`--force` : aucune ligne du Code du travail n'est réécrite (un test vérifie
qu'un rejeu partiel écrit les mêmes nœuds et arêtes qu'un rejeu complet), et
un texte ne s'ajoute qu'à toutes les archives du fonds, dans l'ordre, ou le
build refuse. L'étage 2 ne bouge pas : les arêtes LEGI n'ont pas de
`typelien`, et il ne lit que les sources KALI.

**En base.** Les chiffres rejoignent l'inventaire des XML (§1.3 et §1.6 de
`07`) à l'unité : 52 861 nœuds, 16 904 chroniques dont 9 979 à plusieurs
rédactions. `stage1_legi.mesure_code` :

| `fond = 'legi'` | Code du travail | Sécurité sociale | Action sociale et familles |
|---|---:|---:|---:|
| Nœuds | 52 958 | **40 912** | **11 949** |
| Rédactions d'articles | 42 326 | 34 204 | 10 277 |
| …en vigueur au 2026-12-07 | 11 602 | 7 419 | 3 692 |
| Subdivisions | 10 631 | 6 707 | 1 671 |
| Chroniques | 21 914 | **12 234** | **4 670** |
| …à plusieurs rédactions | 10 632 (48,5 %) | 7 420 (60,7 %) | 2 559 (54,8 %) |
| Plus longue chronique | 23 | 50 | 28 |
| Premier début | 1973-01-03 | 1961-01-12 | 2000-12-23 |
| Niveau : loi / règlement / aucun | 16 516 / 25 810 / 0 | 11 558 / 22 289 / 357 | 3 434 / 6 743 / 100 |
| Nœuds portant une anomalie | 2 048 | 2 140 | 259 |
| …trou / chevauchement / `mort_ne` / `validite_inversee` | 1 588 / 196 / 350 / 8 | 1 684 / 472 / 237 / 10 | 188 / 38 / 36 / 3 |
| …autres | 2 (`mort_ne_avec_duree`, `niveau_contredit_par_la_partie`) | 3 (`mort_ne_avec_duree` 2, `etat_inconnu:DEPLACE` 1) | 7 (`etat_inconnu:DEPLACE` 6, `mort_ne_avec_duree` 1) |

Arêtes : 1 640 558 → 2 384 950 (+744 392 ; 744 423 dans la base jetable du
§1.6 de `07`, écart de 31 non analysé). 362 arêtes `concorde` relient deux
codes (articles transférés, ancien D. 122-1 du Code du travail repris par
D. 122-10 à D. 122-20 de la sécurité sociale) : deux renvois KALI vers
l'ancien D. 122-1 listent désormais ces chroniques dans leur concordance.
Seuils de `legi_social_v1`, mesurés sur LEGI : 273 chroniques se chevauchent
(84 du Code du travail, 189 des deux nouveaux codes, comme au §1.6 de `07`),
353 paires, **toutes consignées** (100 %) ; 1 730 trous dans 1 653
chroniques. Base : 2 419 036 160 → 2 891 087 872 octets (**+0,47 Go**,
0,48 Go estimés).

**Niveau** (règles de la décision 0010). Aucune lettre contredite par la
partie dans les deux codes (0 anomalie `niveau_contredit_par_la_partie`).
Les articles sans niveau sont des annexes qui ne nomment pas d'article :
« Annexe I », « Annexe II : Tableau n° 79 » (maladies professionnelles),
rangées en « Annexes » (sécurité sociale, 357), « Annexe 3-1 » en « Annexe »
(action sociale, 100). La règle « une annexe suit l'article qu'elle annexe »
reconnaît désormais « à l'art. » comme « à l'article » : 48 annexes de la
sécurité sociale (« Annexe 1 à l'art. R611-9 ») reçoivent le niveau
réglementaire ; aucun article du Code du travail ne change. Les articles
« A. » (arrêtés) prennent le niveau de leur partie (« Partie réglementaire -
Arrêtés »). Les « Annexes » de la sécurité sociale sont en vigueur : elles ne
sont pas « l'ancien code », notion restée propre au Code du travail.

**La clé (code, numéro)** (`cle_code_numero`, comme au §2.7) :

| Mesure | Code du travail | Sécurité sociale | Action sociale |
|---|---:|---:|---:|
| Numéros | 21 877 | 12 248 | 4 712 |
| …portés par plus d'une rédaction | 10 628 | 7 407 | 2 584 |
| …mêlant plusieurs chroniques | 78 (0,7 %) | **95 (1,3 %)** | **10 (0,4 %)** |
| Chroniques qui changent de numéro | 60 | 96 | 52 |
| Numéros à plusieurs rédactions en vigueur (dont chroniques distinctes), 2005-01-01 | 5 (2) | 3 (2) | 3 (0) |
| …2010-01-01 | 0 | 13 (3) | 1 (1) |
| …2019-03-14 | 3 (2) | 0 | 1 (1) |
| …2026-12-07 | 3 (3) | 0 | 1 (1) |

Comme pour le Code du travail, un numéro désigne un article, à une date
presque toujours une seule rédaction. Les exceptions sont des annexes
(« Annexe I » : 3 chroniques), quelques numéros réemployés (`D133-17`,
`D162-17`, `L542-7` de l'action sociale) ; les changements de numéro sont
des annexes rebaptisées (« Annexe à l'article A. 931-11-9 » → « …A931-11-9 »,
« Annexe à l'article D322-1 » → « …D160-4 ») et, pour l'action sociale, 52
astérisques retirés (`D*141-1` → `D141-1`), que `normaliser_numero` efface
déjà. Pas de rupture comparable au 1er mai 2008 du Code du travail ; les
renumérotations passent par 22 091 arêtes `concorde` (sécurité sociale) et
9 550 (action sociale).

**Ce que KALI cite, couvert.** Arêtes de lien KALI (`typelien` renseigné)
vers un texte LEGI, en base (`stage4_renvois.couverture_liens`) : 99 324
liens vers 61 textes, dont **99 294 vers 50 codes** (les 30 autres : lois,
arrêtés, Constitution consolidés).

| Liens KALI vers un code | Avant (Code du travail seul) | Après |
|---|---:|---:|
| vers un code en base | 83 364 | **94 278** |
| part des liens vers un code | **83,96 %** | **94,95 %** |
| dont sécurité sociale (6 869 articles KALI) | — | 10 486 (10,56 %) |
| dont action sociale (392 articles KALI) | — | 428 (0,43 %) |

Mesuré sur les XML (§1.5 de `07`) : 84,0 % → 95,0 %. Restent 5 016 liens vers
47 codes, dont le code civil (604), le monétaire et financier (495), le CGI
(407), le pénal (397), le rural (364), l'éducation (352), la santé publique
(330), l'organisation judiciaire (266), le commerce (214).

**Les renvois, résolus vers chaque code** (étage 4 généralisé, mêmes règles
qu'au §2.5) :

| Code | Liens | Libellés | Références écrites | **Ensemble** |
|---|---|---|---|---|
| Code du travail | 82 307 / 83 364 (98,73 %) | 7 424 / 7 534 (98,54 %) | 46 354 / 47 303 (97,99 %) | **136 085 / 138 201 (98,47 %)** |
| Sécurité sociale | 10 299 / 10 486 (98,22 %) | 399 / 408 (97,79 %) | 6 573 / 6 666 (98,60 %) | **17 271 / 17 560 (98,35 %)** |
| Action sociale | 420 / 428 (98,13 %) | 35 / 36 (97,22 %) | 152 / 152 (100 %) | **607 / 616 (98,54 %)** |
| **Trois codes** | | | | **153 963 / 156 377 (98,46 %)** |

Sécurité sociale : 8 710 par identifiant, 8 310 par numéro et date, 251 par
numéro seul ; 534 articles du code cités par 10 089 rédactions KALI. Action
sociale : 402, 205, 0 ; 49 articles, 547 rédactions. Rédactions KALI avec au
moins un renvoi résolu, tous codes : **73 274 (23,8 %)**, au lieu de 65 134
(21,1 %).

La grammaire des références écrites nomme les trois codes (`CODES_NOMMES`,
`Reference.code`) : sur les 308 197 rédactions, 20 444 noms identifiés pour
la sécurité sociale, 699 pour l'action sociale. Restent non identifiés,
volontairement, l'ancien « code de la famille et de l'aide sociale » (94
occurrences, avec ses variantes), que le CASF a remplacé en 2000, et « code
de l'aide sociale et des familles » (2). Contrôle contre les liens de la
source, dans la même rédaction (`mesure`, `grammaire_par_code`) :

| La source lie le numéro… | …la grammaire le rattache au même code | à un autre code identifié | à un code nommé non identifié | à aucun code nommé | absent du texte |
|---|---:|---:|---:|---:|---:|
| à la sécurité sociale (10 202) | 9 653 (94,6 %) | 3 | 1 | 297 | 248 |
| à l'action sociale (417) | 384 (92,1 %) | 0 | 1 | 10 | 22 |

**Ce qui n'est pas couvert, par cause** :

| Cause | Sécurité sociale : liens | libellés | texte | Action sociale |
|---|---:|---:|---:|---:|
| Lien vers le code entier | 177 | | | 7 |
| Numéro absent du code | | 9 | 93 | 1 (libellé) |
| Subdivision citée absente | 6 | | | |
| Lien contredit par le texte | 2 | | | 1 |
| Numéro désignant plusieurs articles hors vigueur | 2 | | | |
| **Total** | **289** | | | **9** |

Les numéros absents sont de la même famille qu'au §2.5 : 21 des 93
références écrites sont des numéros du Code du travail écrits « du code de
la sécurité sociale » (« L. 6324-1 », « L. 3151-4 »), d'autres des fautes
(« R 731-01 »), un alinéa lu comme un numéro (« L. 311-3-12 » pour le 12°
de L. 311-3), un article qui n'existe pas (« L. 871-2 », « D. 871-1 »), et
« L. 298-3 » (9 références écrites, 4 libellés), absent du code en base, non élucidé. Les trois liens
contredits sont des erreurs de la source : R. 322-7-2 et L. 931-1, que le
texte dit « du code du travail » et que la source lie à la sécurité sociale
(les deux cas que le §2.5 avait vus de l'autre côté, désormais consignés),
et L. 441-1 « du code de l'organisation judiciaire », lié à l'action
sociale. En tout, 66 liens contredits sur 50 rédactions, consignés
(`renvoi_contredit`).

**L'identifiant cité est celui de l'article, pas toujours sa première
rédaction.** Sur les 73 497 liens résolus par identifiant, les trois codes
réunis, l'identifiant cité est le plus petit de la chronique, l'identifiant
commun de l'article : 73 497 sur 73 497. C'est la première rédaction datée
partout, sauf pour L. 871-1 de la sécurité sociale (contrats
« responsables ») : son identifiant commun `LEGIARTI000006745370` est une
rédaction mort-née du 1er janvier 2006 ; 563 liens (529 rédactions KALI) le
citent. Légifrance lie le même identifiant en `categorieLien=cid`
(KALIARTI000005832641) et sa page `article_lc` rend 404. La règle du §2.5 se
précise donc : **le lien désigne l'article par son identifiant commun**. La
résolution n'en dépend pas : le numéro à la date retrouve la même chronique
73 486 fois sur 73 494, jamais une autre (7 dates inconnues, 1 ambigu).

**Ce que la généralisation change au Code du travail**, mesuré ligne à ligne
contre la table de la base d'intégration : 138 172 lignes identiques sur
138 176 avant toute ingestion. Trois liens vers le Code du travail sont
désormais contredits par le texte, qui nomme la sécurité sociale en entier
avant le numéro (« … du code de la sécurité sociale (art. L. 341-4) »,
« (code de la sécurité sociale art. L. 241-6-1 et L. 241-6-2) ») ; 25
références écrites s'ajoutent, lues sur le sigle « CT » écrit après le
numéro (« (art. L. 212-4-6 CT) », 50 occurrences dans le fonds, 28 pour
« CSS ») ; deux renvois vers l'ancien D. 122-1 gagnent des chroniques de la
sécurité sociale dans leur concordance. Le Code du travail passe de 136 063
à 136 085 renvois résolus sur 138 201 (98,47 %), 63 liens contredits au lieu
de 60. Une faute (« code de la sécrité sociale ») faisait passer un lien
juste vers L. 912-1 pour contredit : lue depuis, comme « sécurité social » et
« soiale ».

**L'articulation : L. 912-1 lu en base.** DATA-11 rangeait L. 912-1 de la
sécurité sociale, objet du 5° de L. 2253-1 (« garanties collectives
complémentaires mentionnées à l'article L. 912-1 du code de la sécurité
sociale »), `hors_base`, et rattachait par le seul libellé du lien de la
source (`lien_autre_code`), sans rédaction datée. Il se lit maintenant à la
date (au 2020-01-01, `LEGIARTI000028392662`, en vigueur depuis le 25
décembre 2013), et un article de branche qui le cite se rattache par
`renvoi`, avec le contrôle de continuité. Au 2020-01-01
(`articulation mesure`) :

| | Base d'intégration n° 3 | DATA-14 |
|---|---:|---:|
| Articles de convention rattachés | 37 183 (28,4 %) | **37 197 (28,41 %)** |
| …par renvoi (méthode exclusive) | 112 | **671** |
| …par lien vers L. 912-1 | 490 | 0 |
| …par titre | 36 581 | 36 526 |
| Continuité : même rédaction ; même subdivision | 120 ; 22 | 479 ; 224 |
| Non déterminables : renvoi rompu ; renvois ailleurs ; non résolus ; sans indice | 419 ; 17 562 ; 330 ; 66 727 | 429 ; 18 332 ; 344 ; 65 919 |
| `L2253-1:5` : renvoi ; lien ; titre | 0 ; 491 ; 11 933 | **561** ; 0 ; 11 875 |

Article par article, pour le 5° (l'état d'avant rejoué en retirant la
sécurité sociale des codes de l'index) : 491 rattachés par lien avant, 561
par renvoi après, 424 dans les deux. **137 gagnés**, surtout des références
écrites qu'aucun lien ne porte (« conformément à l'article L. 912-1 du code
de la sécurité sociale, la périodicité du réexamen… ») ; renvois par
origine : 425 liens, 135 références écrites, 1 libellé. 67 ne passent pas
par renvoi : 55 restent au 5° par leur titre, **12 le perdent**, toutes des
rédactions KALI de 1996 à 2005. Elles visaient la rédaction de 1994, rangée
sous « Livre 9 : … » ; depuis 2006 l'article l'est sous « Livre IX : … »,
même chapitre (« Chapitre 2 : Clauses obligatoires ») : le contrôle de
continuité (même rédaction ou même chemin) voit une rupture là où il n'y a
qu'un intitulé renuméroté. Résultat négatif publié ; comparer au niveau du
chapitre serait une règle de DATA-11 à mesurer à part, non faite.
Précision, contrôle manuel de 20 rattachements par renvoi au 5° tirés au
hasard (graine 14) : **20 justes**, tous sur la prévoyance, la
complémentaire santé, la désignation ou la recommandation d'organismes (le
lien seul : 19 sur 20, §2.8).

**Coût de l'étage 3.** Il recalcule toute la base (§2 de `07`). Mesuré à
cache chaud, trois passages alternés, sur la base et sur une copie privée
des deux codes : **5,4 à 6,0 s sans, 6,5 à 6,9 s avec** (+1,2 s, +22 %),
pour +12,7 % d'articles (350 523 → 395 004) et +54 % d'arêtes
`remplace_version` (50 907 → 78 573) ; 172 Mo au plus ; 0 ligne écrite. Une
première mesure, à froid et machine chargée, donnait 22,7 s : elle ne se
compare pas. L'étage 3 n'est pas le coût d'un rejeu ; la lecture de LEGI
l'est.

**Banc *point-in-time*, condition (c)**, rejoué sur cette base :
**194/200, 1 affirmation fausse** ; les 200 réponses identiques, champ par
champ (réponse, contexte, sortie brute), à la passe d'intégration n° 3
(`agents/integration/c_integration3_20261206-222758.jsonl`). Attendu : ses
questions portent sur des articles de convention, par IDCC, que ni les
nouveaux nœuds LEGI ni les renvois ne touchent.

**Vérifié contre Légifrance** le 7 décembre 2026, la page de l'article à la
date (`codes/article_lc/<id>/<date>`) :

| Article, date | Base (`stage1_legi.redactions`) | Légifrance | Accord |
|---|---|---|---|
| L. 912-1 CSS, 2010-01-01 | `LEGIARTI000006745473`, [2006-06-24, 2013-12-25[ | « En vigueur du 24 juin 2006 au 25 décembre 2013 », ordonnance n° 2006-344 ; mentionne la décision n° 2013-672 DC | oui |
| L. 912-1 CSS, 2020-01-01 | `LEGIARTI000028392662`, [2013-12-25, ∞[ | « En vigueur depuis le 25 décembre 2013 », loi n° 2013-1203, art. 14 ; « I.-Les accords professionnels ou interprofessionnels mentionnés à l'article L. 911-1 peuvent… » | oui |
| L. 871-1 CSS, 2006-01-01 | `LEGIARTI000006745372`, [2005-12-20, 2006-12-22[ ; la mort-née `…745370`, identifiant commun, écartée | « En vigueur du 20 décembre 2005 au 22 décembre 2006 », loi n° 2005-1579, art. 54 ; la page de `…745370` rend 404 | oui |
| L. 241-13 CSS, 2002-06-01 | `LEGIARTI000006742362`, [2000-12-24, 2003-01-18[ | « En vigueur du 24 décembre 2000 au 18 janvier 2003 », loi n° 2000-1257, art. 13 | oui |
| L. 232-7 CASF, 2010-01-01 | `LEGIARTI000006796977`, [2005-07-27, 2015-03-22[ | « En vigueur du 27 juillet 2005 au 22 mars 2015 », loi n° 2005-841, art. 7 | oui |
| L. 245-12 CASF, 2019-01-01 | `LEGIARTI000037075101`, [2018-09-01, 2019-12-28[ | « En vigueur du 01 sept. 2018 au 28 déc. 2019 », ordonnance n° 2018-474, art. 9 | oui |

Six sur six.

**Ce que la base ne dit pas encore.** Le `NOTA` (DATA-13, fait depuis :
§2.7 ter) ; les liens
`CREE`, `CODIFICATION`, `TRANSFERT` (1 150 rédactions `TRANSFERE` à la
sécurité sociale, 353 à l'action sociale) ; `DEPLACE` reste `INCONNU`,
consigné ; les listes de suppression des deltas (1 631 lignes sur les 31
deltas, aucune ne touche les trois codes ; appliquées depuis DATA-17, §2.10).

```bash
B=$JURIS_DATA_ROOT/derived/agents/DATA-14.sqlite
# ajout des deux codes sans --force, puis rejeu à vide, puis KALI
.venv/bin/python scripts/juris.py --db $B build --fond legi     # 8 min 59 s
.venv/bin/python scripts/juris.py --db $B build --fond legi     # 1 min 06 s, 0 ligne
.venv/bin/python scripts/juris.py --db $B build --fond kali     # 2 min 50 s, 0 ligne
# chiffres par code, clé (code, numéro), en lecture seule
.venv/bin/python -c "
import json, sqlite3; from datetime import date
from juris.cookbook.stages.stage1_legi import mesure_code, cle_code_numero
db = sqlite3.connect('file:$B?mode=ro', uri=True)
for c in ('LEGITEXT000006072050', 'LEGITEXT000006073189', 'LEGITEXT000006074069'):
    print(c, json.dumps(mesure_code(db, c, date(2026, 12, 7)), ensure_ascii=False))
    print(json.dumps(cle_code_numero(db, c, [date(2005, 1, 1), date(2010, 1, 1),
          date(2019, 3, 14), date(2026, 12, 7)]), ensure_ascii=False))"
# renvois par code, causes, couverture des liens, identifiant cité, grammaire (40 s)
.venv/bin/python -c "
import json, sqlite3; from juris.cookbook.stages.stage4_renvois import mesure
db = sqlite3.connect('file:$B?mode=ro', uri=True)
print(json.dumps(mesure(db), ensure_ascii=False, indent=1))"
# articulation au 2020-01-01, et l'échantillon du 5°
.venv/bin/python -m juris.query.articulation --db $B mesure --date 2020-01-01
.venv/bin/python -m juris.query.articulation --db $B echantillon --date 2020-01-01 \
    --methode renvoi --theme garanties_collectives --n 20 --graine 14
# l'état d'avant, pour le 5° : retirer la sécurité sociale des codes de l'index
.venv/bin/python -c "
from juris.query import articulation as ar
a = ar.Articulation('$B'); a.ix.codes.remove(ar.CODE_SECURITE_SOCIALE)
r = a.rattacher(a._articles_en_vigueur('2020-01-01'), '2020-01-01')
print(sum(any(x.matiere == 'L2253-1:5' and x.methode == 'lien_autre_code'
              for x in v.rattachements) for v in r.values()))"
# banc, condition (c)
.venv/bin/python scripts/banc.py bench run -c c --db $B --tag DATA-14
```

### 2.7 ter Le `NOTA` en base : des dates d'application hors du texte (DATA-13) — mesuré le 7 décembre 2026

Le `NOTA` d'un article de code (`NOTA/CONTENU` du fichier de la rédaction)
est une note de l'éditeur. Le plus souvent, il recopie la disposition
transitoire ou d'entrée en vigueur d'un texte non codifié : « Conformément au
IV de l'article 16 de l'ordonnance n° 2017-1385 du 22 septembre 2017, […] les
clauses des accords de branche […] cessent de produire leurs effets vis-à-vis
des accords d'entreprise à compter du 1er janvier 2018. » C'est la seule
place où la source écrit une date d'application que `DATE_DEBUT` n'a pas : la
rédaction de L. 2253-3 est en vigueur depuis le 22 décembre 2017, la règle
s'applique aux clauses de branche depuis le 1er janvier 2018. DATA-11 l'avait
recopié en dur (`articulation.NOTA_RELEVES`, §2.8).

L'étage 1 LEGI garde désormais le `NOTA` de chaque rédaction, normalisé comme
le texte, dans `nodes.nota` : `NULL` non lu (KALI, subdivision, base rejouée
avant DATA-13), `''` lu et vide, sinon le texte. Il est écrit avec le reste
de la ligne, donc sa provenance est celle du nœud (archive, chemin, SHA-256
du fichier qui le porte). `juris/query/nota.py` le lit (`nota_de`) et y
reconnaît, par une grammaire déterministe, les formes de date d'application,
**sans les appliquer** : la vigueur reste celle de la source. Mesuré sur une
copie de la base d'intégration du 7 décembre (`agents/DATA-13.sqlite` : KALI
et les trois codes de `legi_social_v1`). Décision
[0019](decisions/0019-nota-legi-lu-en-base-non-applique.md), proposée.

**Ingestion.** L'étage 1 change pour toutes les archives : `--force`, puis
deux rejeux à vide.

| Passage, même base | Archives | Fichiers lus | Écritures | Durée, mémoire |
|---|---|---:|---|---|
| `build --fond legi --force` | 32 | 2 903 580 | 117 214 nœuds relus, 0 créé ; NOTA écrit sur les 86 807 rédactions et les 3 textes ; étage 3 : 0 ligne de chronique, 3 955 lignes d'anomalies réécrites à l'identique ; étage 4 : 0 ; index reconstruit | 10 min 12 s, 331 Mo |
| `build --fond legi` ensuite | 0 | 0 | **0 ligne** (étages 3, 4, index « à jour ») | 1 min 18 s, 321 Mo |
| `build --fond kali` ensuite | 0 | 0 | **0 ligne** (étages 2, 3, 4, 6, index) ; 23 168 créateurs, 123 306 articles étendus datés sur 151 201 (81,55 %), inchangés | 3 min 01 s, 339 Mo |

Comparée à la base d'intégration (lue en lecture seule), la copie a les
mêmes 569 142 nœuds, colonne par colonne, hors `nota` et la date
d'extraction de la provenance (52 958 nœuds du Code du travail, extraits la
veille) ; les mêmes 2 384 950 arêtes (mêmes identifiants), 156 377 renvois et
18 010 rattachements. Le journal reçoit 66 lignes qui ne sont pas des
changements de la source : `--force` rejoue l'histoire sur l'état courant, et
33 nœuds qu'un delta avait fait avancer sont ramenés à l'instantané (33
lignes), puis remis à jour par leur delta (33 lignes). Le `NOTA` est hors du
journal, comme `niveau` ou `conteneur` : le remplir n'y écrit rien. Base :
2 891 087 872 → 2 911 260 672 octets (+20 Mo, dont 5,4 Mo de texte de
`NOTA`). Le seuil ajouté à la déclaration (`nota_lu_pct >= 100`, 1.3.0) est
tenu ; sur une base rejouée avant DATA-13, il vaut 0 % et dit qu'il faut ce
`--force`.

**En base.**

| Rédactions d'articles | Code du travail | Sécurité sociale | Action sociale |
|---|---:|---:|---:|
| Toutes | 42 326 | 34 204 | 10 277 |
| …à `NOTA` | **7 907** (18,7 %) | **6 893** (20,2 %) | **1 531** (14,9 %) |
| …à `NOTA`, en vigueur au 2026-12-07 | 2 186 | 2 319 | 672 |
| `NOTA` distincts | 1 454 | 2 483 | 459 |

7 907 et non 7 897 (§4 bis de [`03`](03_sources_donnees.md)) : les deltas
jusqu'au 5 décembre en ajoutent dix à l'instantané. Un même `NOTA` est recopié
sur les rédactions successives d'un article, et sur tous les articles d'un
texte : l'article 14 de l'ordonnance n° 2007-329 (entrée en vigueur de la
recodification) l'est sur 2 813 rédactions du Code du travail, dont 1 942 de
l'ancien code.

**La grammaire** (`nota.lire`) découpe le `NOTA` en phrases et y lit sept
formes. Une date n'est lue que qualifiée : par une préposition (« à compter
du », « au plus tard le », « avant le », « jusqu'au »…) ou après un verbe
d'application (« entrent en vigueur le », « a fixé cette date au ») ; la date
du texte source (« n° 2017-1385 du 22 septembre 2017 ») n'en est pas une.
Chaque forme rend sa date, sa borne (`debut`, `au_plus_tard`, `fin`), la
disposition citée (`source`) et la phrase lue avec son empan dans le `NOTA`.

| Forme | Ce qu'elle lit | Code du travail | Sécurité sociale | Action sociale |
|---|---|---:|---:|---:|
| `date` | s'applique, entre en vigueur, prend effet à une date écrite ; une abrogation datée y est une borne de fin | 4 991 | 2 658 | 818 |
| `decret` | à une date fixée par décret, à la publication des décrets d'application, en même temps que la partie réglementaire ; plafond lu (« et au plus tard le… ») | 3 326 | 480 | 207 |
| `renvoi` | les conditions ou la date sont ailleurs (« dans les conditions prévues au III », « … art. 36 : date d'application ») | 857 | 607 | 151 |
| `faits` | s'applique à des faits datés, pas à une date de question (« aux contrats conclus à compter du », « aux périodes courant à compter du », « aux contrats en cours ») ; année seule lue (`annee`) | 817 | 1 757 | 126 |
| `publication` | relative au texte source : lendemain de sa publication, premier jour du sixième mois, postérieurement à sa publication (date non calculée : la base n'a pas le Journal officiel) | 703 | 580 | 175 |
| `maintien` | l'ancienne règle demeure, jusqu'à une date ou pour une population (« continuent de produire effet si un avenant confirme, avant le 1er janvier 2019… ») | 424 | 396 | 133 |
| `evenement` | un fait non daté : rentrée scolaire, prochain renouvellement, date d'effet d'une convention | 90 | 351 | 59 |

Rédactions, un `NOTA` pouvant porter plusieurs formes. Le `decret` du Code du
travail est surtout l'article 14 de l'ordonnance n° 2007-329 (« en même temps
que la partie réglementaire […] et au plus tard le 1er mars 2008 »).

**Couverture.**

| | Code du travail | Sécurité sociale | Action sociale |
|---|---:|---:|---:|
| `NOTA` où une forme est lue | **7 281 / 7 907 (92,1 %)** | 5 741 / 6 893 (83,3 %) | 1 359 / 1 531 (88,8 %) |
| …parmi les rédactions en vigueur au 2026-12-07 | **2 124 / 2 186 (97,2 %)** | 2 107 / 2 319 (90,9 %) | 629 / 672 (93,6 %) |
| `NOTA` distincts couverts | 1 236 / 1 454 | 1 940 / 2 483 | 383 / 459 |
| Une date de début lue (`date`, `faits`) | 5 444 | 3 883 | 807 |
| …plusieurs dates de début distinctes, non tranchées | 168 | 224 | 18 |

**Précision**, lue à la main sur des tirages (`nota.echantillon`), la date et
sa borne rapportées à la phrase :

- tirage A (graine 7, 40 rédactions du Code du travail) : échantillon de mise
  au point ; il a fait corriger quatre défauts (« mai », mois de trois
  lettres, exclu ; « de l'arrêté » sans espace après l'apostrophe ; une
  abrogation datée lue comme un début ; le délai d'une démarche, « peut
  déclarer… au plus tard le 28 février 2019 », lu comme un plafond) ;
- tirage B (graine 11, 40 `NOTA` distincts des trois codes, avant la dernière
  correction) : **39 sur 40** justes ; une fausse (« ne sont applicables au
  plus tard qu'au 1er juillet 2006 » non lu, une date de fin lue à la place),
  corrigée depuis ; la forme est imprécise pour 2 (« s'appliquent à la région
  Ile-de-France à compter du… » lu `faits` ; « aux employeurs qui concluent
  avant le… » lu `date`) ;
- tirage C (graine 23, 40 `NOTA` distincts, après toutes les corrections) :
  **40 sur 40** justes ; forme imprécise pour 2 (« à des dates fixées […] par
  arrêté […] et au plus tard le… » lu `date` plafonnée et non `decret` ;
  « contributions dues au plus tard le 1er décembre 2003 » lu plafond, non
  `faits`).

**Les échecs, par cause.** Comme au §2.2, ils tiennent en une page par
cause ; les causes sont des bornes lexicales (`nota.CAUSES`), essayées dans
l'ordre et vérifiées sur les textes distincts (`nota.mesure`, exemples tirés
au sort).

| Cause | Code du travail | Sécurité sociale | Action sociale | Ce que c'est | Un LLM aiderait-il ? |
|---|---:|---:|---:|---|---|
| `editoriale` | 166 | 230 | 39 | codification, transfert, erratum (« au lieu de… lire… »), référence remplacée, titre de l'article cité (« sanctions pénales ») | non : pas de date d'application |
| `champ` | 126 | 326 | 2 | à qui ou à quoi (« dispositions applicables aux travailleurs indépendants », « champ d'application ») | non : c'est `Scope`, pas `Validity` |
| `exclusion` | 115 | 100 | 19 | « ne sont pas applicables… », « non application », dérogation ; au Code du travail, 65 sont datées, dont 57 par le décret n° 92-332 (« opérations […] pour lesquelles la demande de permis de construire est antérieure au 1er janvier 1993 ») | marginalement : une négation datée, à lire comme une borne de faits |
| `territoire` | 59 | 288 | 64 | Mayotte, outre-mer, Alsace-Moselle | non : `Scope` |
| `juridiction` | 52 | 82 | 11 | Conseil constitutionnel, Conseil d'État : annulation, non-conformité, réserve | non : elle touche la vigueur, pas l'application |
| `date_incomplete` | 13 | 8 | 0 | millésime hors d'un verbe d'application (« pour l'année 2025, le taux […] est fixé ») | marginalement : une alternative de grammaire |
| `evenement` | 3 | 6 | 3 | événement non daté, variante non prévue | marginalement |
| `sans_contenu` | 9 | 12 | 0 | « . », « * » | non |
| `autre` | 83 | 100 | 34 | Code du travail : prorogation « pour une durée de cinq ans » 23, dispositions « rétablies » 10, « du 1er janvier au 31 décembre 2020 » 4, faute de frappe de la source (« à comper du 1er août 2016 ») 1, notes et titres divers 45 | non pour l'essentiel |
| **Total** | **626** | **1 152** | **172** | | |

Au Code du travail, 412 des 626 échecs (`editoriale`, `champ`,
`territoire`, `juridiction`, `sans_contenu`) ne portent aucune date
d'application : la grammaire a raison de n'y rien lire. Les `NOTA` temporels
qu'elle manque sont au plus 109 (65 exclusions datées, 13 dates incomplètes,
3 événements, 28 durées, plages et fautes de frappe), **1,4 %** des 7 907. Les corriger relève d'alternatives de grammaire, pas d'un modèle ;
la sécurité sociale a deux fois plus d'échecs, presque tous `champ` et
`territoire`. Appeler un LLM à cet endroit serait, pour la troisième fois
(§2.2, extension ; §2.5, renvois), plus cher, non reproductible et moins
exact.

**Ce que le `NOTA` dit que `DATE_DEBUT` ne dit pas.** La date de début
unique lue (`Nota.date_application`), rapportée à l'intervalle de vigueur de
la rédaction (`nota.rapport`) :

| Date d'application lue… | Code du travail | Sécurité sociale | Action sociale |
|---|---:|---:|---:|
| …le jour de l'entrée en vigueur | 2 486 | 2 485 | 656 |
| …**pendant la vigueur, après son début (application différée)** | **489** | **586** | **50** |
| …à la fin de la vigueur | 1 993 | 38 | 19 |
| …après la fin de la vigueur | 68 | 46 | 2 |
| …avant le début, même `NOTA` sur une rédaction antérieure de l'article | 111 | 228 | 37 |
| …avant le début, autre | 129 | 276 | 25 |
| Rédactions en vigueur au 2026-12-07 à application différée | **217** (écart médian 27 jours, au plus 2 377) | **189** (dont 35 pas encore appliquées) | **25** |

- **L'application différée** est le cas de L. 2253-3 : 217 rédactions du
  Code du travail aujourd'hui en vigueur ne s'appliquent, d'après leur
  `NOTA`, qu'à une date postérieure à leur entrée en vigueur. Les plus
  nombreuses : l'article 6 du décret n° 2024-1147 (« entrent en vigueur le
  1er janvier 2025 dans les collectivités régies… », 53), l'article 2 du
  décret n° 2010-687 (région Ile-de-France au 1er juillet 2010, 49).
  L'écart le plus long : R. 1233-6, en vigueur depuis le 29 juin 2013,
  « 1er janvier 2020 ». À la sécurité sociale, 35 rédactions en vigueur ne
  s'appliquent pas encore (décret n° 2026-1017, pensions).
- **À la fin de la vigueur** : surtout l'ancien code. Le `NOTA` de la
  recodification (« La loi n° 2008-67 […] a fixé la date d'entrée en vigueur
  de la partie législative du code du travail au 1er mai 2008 ») est porté
  par les rédactions que cette date clôt ; ce n'est pas leur date
  d'application, et `rapport_a_la_vigueur` le dit (`fin_de_vigueur`).
- **Après la fin** : la première rédaction de L. 2253-3 (24 septembre –
  22 décembre 2017) a pris fin avant le 1er janvier 2018 ; d'après son
  `NOTA`, elle ne s'est jamais appliquée aux clauses de branche.
- **Avant le début** : un `NOTA` recopié d'une rédaction à la suivante (111
  au Code du travail), ou qui ne vise qu'une partie de l'article (« le I de
  l'article 5 de la loi n° 2008-126 entre en vigueur le… »).

**`NOTA_RELEVES` se lit désormais en base.** Sur les 14 rédactions de
L. 2253-1 à L. 2253-3 et de L. 132-23, les six que DATA-11 recopiait en dur
sont exactement celles qui portent un `NOTA` en base, au texte des XML ; les
huit autres sont `sans_nota`. La grammaire y lit : L. 2253-3, `date`
2018-01-01 (`source` : « IV de l'article 16 de l'ordonnance n° 2017-1385 du
22 septembre 2017 ») ; L. 2253-2, deux `maintien` bornés au 1er janvier 2019,
sans date de début ; L. 132-23, `decret` plafonné au 1er mars 2008 et `date`
1er mai 2008, la fin de sa vigueur. Le remplacement de la constante dans
`articulation.py` se fait à l'intégration (ACCES-04 modifie ce fichier).

**Limites.**

- Rien n'est appliqué : `pit`, l'articulation et le banc rendent ce qu'ils
  rendaient. Dire « en vigueur mais pas encore applicable » à partir de la
  date lue est une décision à part, à prendre sur les 217 rédactions en
  vigueur à application différée (à valider par Reda). Décidé le
  7 décembre : un avertissement seulement (DATA-22, ci-dessous).
- La grammaire lit une date et sa borne, pas une portée : « le I de
  l'article », « le dernier alinéa », « dans les collectivités régies par
  l'article 73 » sont dans la phrase rendue (`extrait`), pas découpés.
- Une date relative (publication, décret à venir, événement) n'est pas
  calculée : il faudrait le Journal officiel.
- Plusieurs dates de début dans un `NOTA` (168 au Code du travail, 224 à la
  sécurité sociale, dont L. 911-8 : « 1° … à compter du 1er juin 2014 ; 2° …
  du 1er juin 2015 ») ne sont pas tranchées : `date_application` est `None`,
  `dates_de_debut` les liste.
- Le `NOTA` du texte (`texte/version`) est lu (vide pour les trois codes) ;
  celui des articles KALI n'est pas un élément à part (« NOTA. (1) Terme
  exclu de l'extension » est dans le texte de l'article).
- Les formes fiscales (« exercices clos à compter du », §1.7 de
  [`07`](07_generalisation.md)) ne sont lues que par leur date ou leur
  millésime : aucun code fiscal n'est en base.

```bash
B=$JURIS_DATA_ROOT/derived/agents/DATA-13.sqlite
# l'étage 1 change pour toutes les archives : --force, puis deux rejeux à vide
.venv/bin/python scripts/juris.py --db $B build --fond legi --force   # 10 min 12 s
.venv/bin/python scripts/juris.py --db $B build --fond legi           # 1 min 18 s, 0 ligne
.venv/bin/python scripts/juris.py --db $B build --fond kali           # 3 min 01 s, 0 ligne
# couverture, formes, causes, rapport à la vigueur, par code (8 s, lecture seule)
.venv/bin/python -m juris.query.nota --db $B mesure --at 2026-12-07
# précision : tirages B et C, un par texte de NOTA
.venv/bin/python -m juris.query.nota --db $B echantillon --n 40 --graine 11 --distincts
.venv/bin/python -m juris.query.nota --db $B echantillon --n 40 --graine 23 --distincts
# une rédaction : NOTA, provenance, formes, date d'application lue
.venv/bin/python -m juris.query.nota --db $B lire legi_arti:LEGIARTI000036262236
```

#### « En vigueur, pas encore applicable » : l'avertissement (DATA-22) — mesuré le 7 décembre 2026

Décidé par Reda le 7 décembre : la date d'application lue se dit par un
**avertissement seulement**. La rédaction désignée, la liste, le décompte et
l'opposabilité ne changent pas. Une rédaction LEGI en vigueur à la date de la
question porte `a_la_date.pas_encore_applicable` (date, forme, faits visés,
phrase du `NOTA` et son empan). La réponse porte un avertissement : la date,
la phrase, et la provenance de chaque rédaction (archive, fichier, SHA-256).
Les deux sont servis par `PointInTime.pas_encore_applicable`, `Lecture`
(`norme_a_date`, donc `rechercher` et `non_determinables` ; `lire_article` et
`historique_article` avec une date), la ligne de commande et l'outil MCP.
Contrat de sortie 1.5 pour une réponse qui en porte. Une réponse sans
rédaction concernée est inchangée à l'octet (testé sur les quinze commandes
et outils de `sorties_avant.json`). Décision
[0032](decisions/0032-avertissement-pas-encore-applicable-nota.md), proposée.

**La règle** (`nota.application_a_la_date`). Une rédaction est avertie si son
`NOTA` donne une date d'application unique (`date_application`), postérieure
à la date de la question et intérieure à la vigueur (`application_differee`).
Il faut en plus que la phrase qui porte cette date ne cite pas de texte
postérieur à la date, ne maintienne pas l'ancienne règle et ne renvoie pas à
un décret. Dans tous les autres cas, rien, sans deviner. Plusieurs dates de
début, ou une forme sans date (décret, publication, événement, année seule),
ne donnent pas d'avertissement. Ce silence ne dit pas que la rédaction
s'applique, et la réponse le rappelle dès qu'elle avertit une rédaction.

**Mesure** sur la base de référence, en lecture seule (4,7 s pour les trois
dates). Unité : la rédaction d'article en vigueur à la date par la règle de
`pit`. Colonnes : rédactions averties (`NOTA` distincts) / en vigueur à
`NOTA` / en vigueur.

| Code | 2026-12-07 | 2020-01-01 | 2015-01-01 |
|---|---:|---:|---:|
| Code du travail | 0 / 2 182 / 11 602 | 1 (1) / 1 233 / 10 851 | 0 / 634 / 10 823 |
| Sécurité sociale | **35 (7)** / 2 311 / 7 419 | 2 (2) / 1 268 / 6 976 | 2 (2) / 992 / 7 553 |
| Action sociale et familles | 0 / 672 / 3 692 | 5 (3) / 327 / 3 545 | 0 / 247 / 3 201 |
| Code général des impôts | 2 (1) / 1 281 / 2 405 | 2 (2) / 972 / 2 408 | 9 (7) / 862 / 2 457 |
| CGI, annexes I à IV | 0 / 480 / 2 333 | 0 / 394 / 2 392 | 0 / 382 / 2 394 |
| Livre des procédures fiscales | 1 (1) / 318 / 919 | 0 / 250 / 872 | 0 / 130 / 759 |
| Impositions sur les biens et services | 1 (1) / 603 / 1 785 | — (code de 2022) | — |
| Douanes | 0 / 1 356 / 1 428 | 1 (1) / 85 / 526 | 1 (1) / 32 / 511 |
| **Total** | **39 (10)** / 9 203 / 31 583 | **11 (9)** / 4 529 / 27 570 | **12 (10)** / 3 279 / 27 698 |

Aujourd'hui, 39 rédactions sont averties :

- 35 de la sécurité sociale : pensions prenant effet à compter du
  1er janvier 2027 (décrets n° 2026-1017 et 2026-948, art. 102 de la loi
  n° 2025-1403), sinistres intervenus à compter de la même date ;
- 235 ter C et 975 du CGI (« la taxe est due au titre des exercices clos à
  compter du 31 décembre 2026 ») ;
- L. 80 B du LPF et L. 161-2 du CIBS (ordonnance n° 2025-1247 : « entrent en
  vigueur le 1er janvier 2027 »).

Les 217 rédactions du Code du travail à application différée (plus haut)
s'appliquent toutes déjà : aucune n'est avertie aujourd'hui.

**Pourquoi des conditions de plus que la lettre de la tâche.** La règle
littérale (« une date d'application postérieure à la date ») avertirait 45,
22 et 51 rédactions aux trois dates. Chaque condition a été ajoutée sur
mesure, et toutes les phrases averties ont été relues à la main :

| Règle | 2026-12-07 | 2020-01-01 | 2015-01-01 |
|---|---:|---:|---:|
| date d'application unique postérieure à la date (lettre) | 45 | 22 | 51 |
| …dans la vigueur, après son début (`application_differee`) | 40 | 15 | 28 |
| …phrase sans texte cité postérieur à la date | 40 | 12 | 13 |
| …ni maintien, ni décret : **retenue** | **39** | **11** | **12** |
| dont justes, relues à la main | 39 | 8 | 11 |

- **À la fin de la vigueur, ou après** (5, 7 et 23 rédactions). La date est
  celle de ce qui clôt la rédaction : abrogation différée, « le présent
  article sera modifié à compter du… », nouveau code. Ou bien c'est la date
  d'une rédaction suivante, ou l'effet différé d'une décision
  d'inconstitutionnalité. Avertir y dirait le contraire du droit. Ces cas sont
  écartés, avec une perte : au 2015-01-01, au moins quatre rédactions dont
  une partie s'applique vraiment plus tard ne sont pas averties. Ce sont
  L. 911-7 CSS (le I au 1er janvier 2016) et 50-0, 93 et 231 ter du CGI
  (exercices clos à compter du 31 décembre 2015).
- **Texte cité postérieur à la date** (0, 3 et 15 rédactions). Le `NOTA` en
  base est celui du dernier état du fichier. La loi n° 2018-771 l'a ajouté à
  neuf rédactions de L. 6232-2 à L. 6232-10, en vigueur depuis 2008 ou 2014,
  pour maintenir l'ancienne règle aux centres créés en 2019. Lu au 2015-01-01,
  il dirait ces articles pas encore applicables. Sans cette condition, les
  18 rédactions écartées seraient toutes averties à tort (relues). La date d'un
  texte est lue dans la phrase et la disposition citée (`nota.RE_TEXTE_CITE`) :
  une date écrite après le nom ou le numéro du texte, sinon l'année du numéro,
  qui sert de borne basse.
- **Maintien, décret** (une rédaction à chaque date). 1407 ter CGI : la date
  est celle où des délibérations « continuent de produire leurs effets ».
  L. 165-1-1-1 et L. 133-6-7-2 CSS : « à une date fixée par décret et, au plus
  tard, le… » est un plafond. La grammaire le lit comme un début : elle ne
  reconnaît pas « au plus tard » entre virgules. Ce défaut est à corriger dans
  `lire`, à part : la correction change `date_application`, que lit aussi
  l'articulation. Corrigé le 20 décembre (DATA-23, ci-dessous) : ces deux
  rédactions n'ont plus de date d'application, et la condition « décret »
  n'écarte plus rien aux trois dates.

**Précision de la règle retenue**, relue à la main sur toutes les rédactions
averties : **58 justes sur 62** (39/39, 8/11, 11/12), soit 25 phrases justes
sur 29. Les fausses :

- 302 Q du CGI et 158 novodecies du code des douanes (« Pour l'accise […]
  exigible à compter du 13 février 2023, les règles […] sont régies par le
  décret… ») : c'est la date d'un autre régime, et aucun texte daté ne figure
  dans la phrase ;
- L. 313-11-2 CASF : « bénéficiaires d'une autorisation à la date du
  31 décembre 2022 » est lu comme un début.

Une des rédactions justes nomme un autre article : le `NOTA` de l'article 96
du CGI cite l'article 69. La phrase est restituée telle quelle. La portée est
souvent partielle (« le dernier alinéa », « le V de l'article », « pour les
assurés mentionnés… ») : elle se lit dans la phrase, la grammaire ne la
découpe pas.

**Ce que l'avertissement tait.**

- Plusieurs dates de début dont l'une est postérieure à la date : 13, 27 et
  45 rédactions. Toutes sont postérieures pour 1, 2 et 2 d'entre elles, dont
  L. 911-8 CSS au 2014-01-01 (« 1° … à compter du 1er juin 2014 ; 2° … du
  1er juin 2015 »).
- Une forme sans date de début (décret, publication, événement, année seule,
  renvoi) : 1 830, 1 319 et 846 rédactions. La base ne sait pas lesquelles
  attendaient encore leur texte.

**Coût.** Il faut deux lectures par rédaction LEGI en vigueur listée : la
vigueur et le `NOTA`. D. 161-2-21 se lit en 0,13 s par l'outil MCP. Une
rédaction avertie ajoute 838 caractères en sortie complète et 532 en vue
courte, dont 330 de provenance. En vue courte, le champ est réduit à la date,
la forme et les faits ; la phrase et la provenance restent dans
l'avertissement. Exemple : sécurité sociale au 2026-12-07, `contient`
« pension », `limite` 50 : 12 rédactions averties, la sortie passe de 62,5 à
68,9 Ko. Elle dépassait déjà `TAILLE_MAX` avant. Pas de régression mesurée :
au banc fiscal, la condition (c), sans modèle, rend 115 réponses identiques à
celles de la passe `c_data19_garde`.

```bash
B=$JURIS_DATA_ROOT/derived/juris.sqlite
# rédactions averties, par code et par date, ventilées par issue (4,7 s, lecture seule) ;
# --exemples -1 : toutes les averties, avec leur phrase
.venv/bin/python -m juris.query.nota --db $B avertissement --at 2026-12-07 --at 2020-01-01 \
    --at 2015-01-01 --exemples -1
# une question : l'avertissement sous la rédaction (texte), ou dans la réponse typée
.venv/bin/python scripts/juris.py --db $B pit --code LEGITEXT000006073189 --num D161-2-21 --at 2026-12-07
# banc fiscal, condition (c), sans modèle : sortie hors de /var
.venv/bin/python scripts/banc.py banc_fiscal --db $B run -c c --out /tmp/c_data22.jsonl
```

#### « Au plus tard » entre virgules : un plafond, pas un début (DATA-23) — mesuré le 20 décembre 2026

**Le défaut.** La grammaire lisait « au plus tard le » d'un seul tenant.
Écrit entre virgules (« à une date fixée par décret et, au plus tard, le
19 décembre 2014 », « (au plus tard, au 1er octobre 2015) »), le plafond
n'était pas reconnu. La date était alors lue comme un **début**, faute de
mieux : le verbe d'application qui précède suffisait (« entrent en vigueur
[…] le »). Elle devenait ainsi une date d'application. Sur les 24 dates
écrites juste après « au plus tard, » dans les `NOTA` de la base, aucune
n'était lue comme un plafond : 19 l'étaient comme un début, 2 comme une
fin, et 3 n'étaient pas qualifiées. Même défaut devant « du », ellipse de
« à compter du », avec ou sans virgule : « à compter d'une date fixée par
décret, et au plus tard du 1er janvier 2027 ». Il y a 8 dates de ce type,
dont une déjà comptée parmi les 3 non qualifiées ; aucune n'était lue.

**La correction** porte sur la seule préposition `au_plus_tard` de
`_PREPOSITIONS` : des virgules autour de « au plus tard », et « du » après.
Le reste de la grammaire est inchangé. Une date de plafond dans une phrase
qui attend un décret devient le plafond du `decret`, comme sans virgule.
Ailleurs, si la phrase a un verbe d'application, c'est une `date` bornée
`au_plus_tard`. Aucune des deux ne compte comme date d'application. La date
placée *avant* « au plus tard, » (« demeurent soumis jusqu'au 31 juillet
2025 au plus tard, ») reste la fin d'un maintien. Après correction, les 24
dates sont toutes lues `au_plus_tard` :
- 16 sont le plafond d'un `decret` ;
- 6 sont une `date` plafonnée ;
- 2 ne rendent aucune forme, faute de verbe d'application reconnu
  (« entrent en application », « sont prorogés »). Elles n'en rendaient
  aucune avant non plus.

**Mesure**, sur la base de référence en lecture seule, toute la lecture
figée avant et après (5 s pour les 9 861 `NOTA` distincts) :

- **29 `NOTA` distincts lus autrement**, sur 52 rédactions : Code du
  travail 12, sécurité sociale 19, CGI 13, LPF 6, douanes 2. Tous relus :
  la nouvelle lecture est juste pour les 29. Deux restent à noter :
  - « ou, au plus tard, jusqu'au 31 octobre 2027 » passe de `fin` à
    `au_plus_tard`, comme la même phrase sans virgule ;
  - le `NOTA` de 244 quater U du CGI a deux paragraphes. Il n'a plus
    qu'une date de début, 2014-01-01, prise dans l'autre paragraphe que
    celui de la loi de finances pour 2014 (art. 74 V). La portée partielle
    reste dans la phrase (limite ci-dessus).
- **`date_application` change pour 18 `NOTA`** (33 rédactions). Dix-sept la
  perdent : leur seule « date de début » était un plafond.
  - 4 au Code du travail : L. 8221-6, R. 742-1 à R. 742-6, L. 830-1, R. 2421-1
    et suivants ;
  - 7 à la sécurité sociale : L. 133-6-7-2, L. 165-1-1-1, L. 612-4, L. 613-2,
    R. 315-14, R. 315-16, R. 315-17 ;
  - 6 au CGI et au LPF : 1736 (trois `NOTA`), 199 ter S, 220 quaterdecies,
    99 et 286 CGI avec L. 102 B LPF.

  Le dix-huitième est 244 quater U du CGI, le `NOTA` à deux paragraphes.
- **Grammaire de DATA-13** (`mesure --at 2026-12-07`, les trois codes
  sociaux). L'avant redonne exactement les chiffres des tableaux plus haut.
  Ils changent ainsi :

| | Code du travail | Sécurité sociale | Action sociale |
|---|---:|---:|---:|
| Forme `date` | 4 991 → 4 990 | 2 658 → 2 655 | inchangé |
| Forme `faits` | inchangé | 1 757 → 1 754 | inchangé |
| Forme `publication` | inchangé | 580 → 579 | inchangé |
| Une date de début lue | 5 444 → 5 432 | 3 883 → 3 875 | inchangé |
| …le jour de l'entrée en vigueur | 2 486 → 2 480 | 2 485 → 2 481 | inchangé |
| …application différée | inchangé | 586 → 583 | inchangé |
| …à la fin de la vigueur | 1 993 → 1 987 | inchangé | inchangé |
| …avant le début, `NOTA` recopié | inchangé | 228 → 227 | inchangé |

  La couverture (`NOTA` où une forme est lue) et les plusieurs dates de
  début ne changent pas. Les rédactions en vigueur au 2026-12-07 à
  application différée (217, 189, 25) non plus.

- **Avertissement (DATA-22)** : **39, 11 et 12 rédactions averties, les
  mêmes**. La correction change seulement l'issue des rédactions qui ne sont
  pas averties :
  - la condition « décret » n'écarte plus rien (1 → 0 au 2020-01-01 et au
    2015-01-01, L. 165-1-1-1 et L. 133-6-7-2 CSS). Elle ne compensait que ce
    défaut, mais reste comme garde ;
  - les formes sans date de début (ce que l'avertissement tait) passent de
    1 830, 1 319 et 846 à **1 836, 1 323 et 855** ;
  - à `deja_applicable` et `fin_de_vigueur`, les écarts vont de 1 à 6 ;
  - les plusieurs dates dont une postérieure restent 13, 27 et 45.
- **Articulation et banc fiscal** :
  - banc de l'articulation, condition (c) : les 50 réponses sont
    identiques à l'octet (`c_data23-1avant`, `c_data23-2apres`) ;
  - banc fiscal, condition (c) : les 115 réponses sont identiques à
    l'octet avant et après, et à `c_data19_garde`. Le fait générateur a sa
    propre expression, qui accepte déjà les virgules
    (`fait_generateur.RE_AU_PLUS_TARD`).

Non corrigé, hors du défaut : « entrent en **application** à la date de la
première réunion […] et, au plus tard, le 31 mars 2007 ». « Entrer en
application » n'est pas un verbe de la grammaire. La phrase reste sans
forme, avant comme après.

```bash
B=$JURIS_DATA_ROOT/derived/juris.sqlite
.venv/bin/python -m juris.query.nota --db $B mesure --at 2026-12-07 --exemples 0       # 7 s
.venv/bin/python -m juris.query.nota --db $B avertissement --at 2026-12-07 --at 2020-01-01 \
    --at 2015-01-01 --exemples -1                                                     # 4 s
.venv/bin/python scripts/banc.py banc_articulation --db $B run -c c --tag data23-2apres  # 50 s
.venv/bin/python scripts/banc.py banc_fiscal --db $B run -c c --tag data23_apres        # 8 s
```

### 2.8 L'articulation des niveaux à une date (DATA-11) — mesuré le 6 décembre 2026

Mesuré sur une copie de la base d'intégration n° 2 (KALI, LEGI, renvois de
l'étage 4, anomalies, accords hors convention avec brochures). Module
`juris/query/articulation.py`, en lecture seule, déterministe, sans LLM ;
modèles de sortie dans `articulation_sorties.py` ; décision
[0015](decisions/0015-articulation-chaine-datee-qui-ne-tranche-pas.md),
proposée. But : descendre à une date de la loi à la branche (décision 0006),
en disant ce que le code prévoit et ce que la branche a écrit, sans trancher
un cas.

**Ce que disent les articles d'articulation, lus à la date.** Le module
prend L. 2253-1 à L. 2253-3 et les articles que la source relie à eux par
concordance (l'ancien L. 132-23), et découpe la rédaction en vigueur en blocs
par sa forme : liste numérotée (« 1° … »), énumération (« En matière de A, de
B et de C, … »), alinéa résiduel (« Dans les autres matières… », « Dans les
matières autres que… »). La règle d'un bloc est une étiquette tirée d'une
expression de sa clause, citée (`indice`) ; la clause fait foi.

| En vigueur (dates de la source) | Rédactions | Blocs et matières | Règle lue |
|---|---|---|---|
| 1982-11-14 → 2004-05-05 | L. 132-23 (`…6646416`) | aucune liste : adaptation, « clauses plus favorables » | — |
| 2004-05-05 → 2008-05-01 | L. 132-23 (`…6646417`), al. 3 et 4 | énumération de 4 matières ; résiduel | `entreprise_ne_peut_deroger` ; ailleurs `entreprise_peut_deroger_sauf_clause_contraire` |
| 2008-05-01 → 2016-08-10 | L. 2253-3 (`…6901776`) ; L. 2253-1 et 2 sans liste | 4 matières ; résiduel | idem |
| 2016-08-10 → 2017-09-24 | L. 2253-3 (`…33023203`) | 6 matières (+ pénibilité, égalité professionnelle) ; résiduel | idem |
| 2017-09-24 → 2017-12-22 | L. 2253-1 (`…35627428`), L. 2253-2 (`…35627424`), L. 2253-3 (`…35627416`) | 13 ; 4 ; résiduel | `branche_prevaut` ; `branche_peut_se_reserver` ; `entreprise_prevaut` |
| 2017-12-22 → 2018-04-01 | `…36262254`, `…36262246`, `…36262236` | 13 ; 4 ; résiduel | idem ; « ou de l'accord couvrant un champ … plus large » ; 7° et 8° réécrits |
| depuis 2018-04-01 | `…36761771`, `…36761762`, `…36262236` | 13 ; 4 ; résiduel | idem ; « l'équivalence des garanties s'apprécie par ensemble de garanties se rapportant à la même matière » |

Aux trois dates demandées : au **2018-01-01**, les rédactions du 22 décembre
2017 ; au **2020-01-01** et au **2026-12-06**, celles du 1er avril 2018 pour
L. 2253-1 et L. 2253-2, du 22 décembre 2017 pour L. 2253-3 ; 13 matières où la
branche prévaut, 4 où elle peut se réserver la primauté, un bloc résiduel.

Ce que la lecture montre, sans rien supposer :

- **Le régime d'avant 2017 n'est pas l'absence de blocs.** Depuis le 5 mai
  2004 (loi n° 2004-391), une énumération dit où l'accord d'entreprise ne
  peut pas déroger (salaires minima, classifications, garanties collectives
  de L. 912-1 du code de la sécurité sociale, mutualisation des fonds de la
  formation professionnelle ; plus la pénibilité et l'égalité professionnelle
  le 10 août 2016), et ailleurs il le peut « sauf si cette convention ou cet
  accord en dispose autrement ». Avant 2004, aucune liste.
- **Le 1er janvier 2018 n'est pas une date du code.** Les nouvelles
  rédactions sont en vigueur depuis le 24 septembre 2017. Le 1er janvier 2018
  vient de l'article 16 IV de l'ordonnance n° 2017-1385 (les clauses de
  branche cessent de produire leurs effets à l'égard des accords d'entreprise
  dans les matières de L. 2253-3), le 1er janvier 2019 de ses I et II (les
  verrouillages confirmés par avenant continuent de produire effet). Ce texte
  n'est pas codifié ; ses dispositions sont recopiées dans le `NOTA` des
  rédactions de L. 2253-2 et L. 2253-3 depuis le 24 septembre 2017,
  ingérés depuis DATA-13 (§2.7 ter) : le module les lit en base par
  `nota.nota_de`, avec leur provenance et la date d'application lue (non
  appliquée), et les rend avec chaque régime ; une base rejouée avant DATA-13
  le dit en limite. Ils étaient d'abord relevés à la main sur les XML.
  **La base ne peut pas dire si une clause de verrouillage a été confirmée à
  temps.**
- Les articles qu'une matière cite se lisent par la grammaire de l'étage 4
  (`stage4_renvois.references`) ; dans un article du code, un numéro sans
  code nommé et « du présent code » désignent le Code du travail. Au
  2020-01-01 : 23 numéros cités par 9 des 17 matières, 22 du Code du travail,
  tous résolus à la date, et L. 912-1 du code de la sécurité sociale (hors
  base ; en base et résolu à la date depuis DATA-14, §2.7 bis). L. 1224-1 n'est cité par le 11° que comme condition (« lorsque les
  conditions d'application de l'article L. 1224-1 ne sont pas réunies ») :
  il ne sert pas au rattachement. Une subdivision citée (« titre VI du livre
  Ier de la quatrième partie », 2016) n'est pas dépliée.
- Chaque matière reçoit un thème (`salaires_minima`, `duree_du_travail`…),
  clé stable d'une rédaction à l'autre, lue sur son libellé : 17 thèmes, tous
  les libellés reconnus, de 2004 à aujourd'hui.

**Rattacher un article de branche à une matière : une première lecture
infirmée.** La piste était de rattacher un article de branche à une matière
quand il cite (table `renvois`) un article que la matière cite. Lue comme
`cibles_a_la_date`, elle rattachait au 2020-01-01 **1 018 articles** ;
contrôle manuel de 30, tirés au hasard : 3 ou 4 portaient sur la matière.
Cinq causes, toutes déterministes, mesurées et corrigées :

| Cause | Mesure (2020-01-01, à l'étape où la règle a été écrite) | Règle |
|---|---|---|
| La chronique LEGI garde un numéro réemployé pour un autre objet : L. 3121-44 est le forfait en jours de 2008 à 2016, l'aménagement du temps de travail sur plus d'une semaine ensuite ; L. 3121-14, le contingent d'heures supplémentaires puis les équivalences | 704 des 1 306 couples (renvoi, matière) visaient une rédaction d'une autre subdivision que celle de la matière | **continuité** : la rédaction que visait le renvoi à la date de l'article de branche doit être celle que vise la matière, ou une rédaction de la même subdivision (même chemin LEGI) |
| Les clauses de CPPNI et de « domaines de prédominance » recopient la liste de L. 2253-1 et citent tous ses articles | 48 des 288 articles rattachés citaient L. 2253-1 à 3 ; 23 des 26 qui touchaient deux matières ou plus aussi | **clause d'articulation** (cite L. 2253-1 à 3 ou L. 132-23, ou touche au moins trois matières) : listée à part, jamais rattachée par renvoi ni par lien |
| Le 11° ne cite L. 1224-1 que comme condition | à l'échantillon, 7 des 8 articles rattachés au 11° n'en relevaient pas, dont 4 qui parlaient du transfert légal lui-même | **rôle** de la citation dans la matière : `objet` ou `condition` |
| Un ancien article éclaté par la recodification | tous les rattachements par concordance passaient par un ancien article repris par 3 à 10 articles en vigueur | concordance retenue seulement vers un article repris unique |
| Les textes d'arrêtés d'extension rangés sous la convention | 8 314 articles en vigueur ; 16 des 288 rattachés | **écartés** (`texte_d_arrete`) : un acte de l'administration, pas une stipulation de la branche |

**Couverture du rattachement**, articles de convention (avec IDCC) en vigueur
à la date, règle d'intervalle de `PointInTime` sans les fenêtres consignées ;
méthodes exclusives dans l'ordre renvoi, lien, titre :

| Date | En vigueur | Rattachés | renvoi | lien L. 912-1 CSS | titre | Écartés : arrêtés / clauses | Non déterminables |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2005-01-01 | 55 458 | **7 225** (13,0 %) | 0 | 87 | 7 138 | 6 872 / 14 | 41 347 (74,6 %) |
| 2010-01-01 | 80 259 | **11 958** (14,9 %) | 0 | 173 | 11 785 | 8 314 / 68 | 59 919 (74,7 %) |
| 2017-01-01 | 116 059 | **28 800** (24,8 %) | 59 | 429 | 28 312 | 8 314 / 160 | 78 785 (67,9 %) |
| 2018-01-01 | 120 676 | **32 312** (26,8 %) | 52 | 448 | 31 812 | 8 314 / 205 | 79 845 (66,2 %) |
| 2020-01-01 | 130 926 | **37 183** (28,4 %) | 112 | 490 | 36 581 | 8 314 / 391 | 85 038 (65,0 %) |
| 2026-12-06 | 172 038 | **50 406** (29,3 %) | 302 | 604 | 49 500 | 8 314 / 665 | 112 653 (65,5 %) |

Depuis DATA-14, L. 912-1 est en base : la colonne « lien » passe à
« renvoi », lu à la date avec la continuité. Au 2020-01-01 : 37 197 rattachés
(28,41 %), 671 par renvoi, 0 par lien, 36 526 par titre ; au 5°, 561 par
renvoi au lieu de 491 par lien (137 gagnés, 12 perdus par la continuité,
§2.7 bis).

Par matière, au 2020-01-01 (articles, une méthode par ligne ; un article
peut toucher plusieurs matières, 891 le font) :

| Matière | renvoi | lien | titre |
|---|---:|---:|---:|
| `L2253-1:1` (salaires_minima) | 0 | 0 | 12 518 |
| `L2253-1:2` (classifications) | 0 | 0 | 5 906 |
| `L2253-1:3` (financement_paritarisme) | 0 | 0 | 587 |
| `L2253-1:4` (mutualisation_formation) | 0 | 0 | 1 673 |
| `L2253-1:5` (garanties_collectives) | 0 | 491 | 11 933 |
| `L2253-1:6` (duree_du_travail) | 70 | 0 | 66 |
| `L2253-1:7` (cdd_ctt) | 23 | 0 | 2 |
| `L2253-1:8` (cdi_chantier) | 11 | 0 | 72 |
| `L2253-1:9` (egalite_professionnelle) | 0 | 0 | 2 883 |
| `L2253-1:10` (periode_essai) | 10 | 0 | 6 |
| `L2253-1:11` (poursuite_contrats) | 0 | 0 | 256 |
| `L2253-1:12` (mise_a_disposition_temporaire) | 2 | 0 | 0 |
| `L2253-1:13` (portage_salarial) | 4 | 0 | 12 |
| `L2253-2:1` (penibilite) | 22 | 0 | 375 |
| `L2253-2:2` (travailleurs_handicapes) | 0 | 0 | 959 |
| `L2253-2:3` (delegues_syndicaux) | 0 | 0 | 196 |
| `L2253-2:4` (primes_travaux_dangereux) | 0 | 0 | 30 |

Au 2020-01-01, 142 rattachements par renvoi : 120 par la chronique, même rédaction, 22 par la chronique, même subdivision ;
aucun par concordance (toutes éclatées). 39 articles sont rattachés
par un renvoi dont le numéro ne figure que dans une note de réserve ou
d'exclusion d'extension (écrite par l'arrêté, marquée
`dans_note_d_extension`) ; 6 357 sont des articles de forme (dépôt,
extension, entrée en vigueur…) rattachés par le titre de leur accord
(`article_de_forme`). Les accords hors convention (sans IDCC) se rattachent
de même : 5 951 sur 17 274 articles en vigueur
(34,5 %), surtout la prévoyance.

**Précision, contrôlée à la main** (échantillons tirés par
`python -m juris.query.articulation echantillon`, graines fixées, au
2020-01-01, au fil des corrections : chaque échantillon a motivé la règle
qui le suit ; rejouée sur le code final, une graine tire un autre échantillon,
à recontrôler) :

| Méthode | Échantillon | Portent sur la matière | Hors matière, et pourquoi |
|---|---:|---:|---|
| renvoi, après les règles | 30 (graine 2) | **25** (dont 3 par un ancien numéro du même objet : majoration des heures complémentaires citée sous L. 3123-19) | 5 : deux articles qui recopient la liste sans citer L. 2253-x et ne touchent que deux matières ; une liste de thèmes de négociation ; le champ d'application de la convention du portage (L. 1254-2 pour définir le salarié porté) ; un délai de prévenance cité sous l'ancien L. 3123-22, dans une rédaction datée d'après la renumérotation |
| lien vers L. 912-1 CSS | 20 (graine 5) | **19** (dont une clause de forme d'un accord de prévoyance) | 1 : une clause de « domaines de prédominance » ; depuis, une clause d'articulation n'est plus rattachée par lien |
| titre | 60 (graine 3) | **56** (dont 7 clauses de forme de l'accord sur la matière) | 4 : un article « habillage » et un « égalité salariale » dans des accords de salaires ; la négociation en présence d'un délégué syndical (le 3° de L. 2253-2 vise leur effectif, leur nombre, leur parcours) ; le stress au travail sous un titre « pénibilité » |
| expression de primauté | 30 (graine 11) | **30** | 0, après avoir écarté le « verrouillage » des portes et les « obligations de caractère impératif » |

Les faux positifs du lexique relevés au premier échantillon (« entreprises
dépourvues de délégués syndicaux », « délai de carence » de la maladie,
« prime de salissure », « travail de nuit » pour le 6°, qui ne vise que les
mesures des articles qu'il cite) sont écartés et testés. Le titre reste **un
indice** : il est rendu comme tel, avec le motif du lexique et le niveau
(article, section, texte) qui le porte.

**Ce que la branche écrit de sa primauté.** Indépendamment du rattachement,
le module repère et cite (`expression_de_primaute`, avec son empan) les
stipulations par lesquelles la branche se dit impérative : « les accords
d'entreprise ne pourront déroger… », « le présent avenant a un caractère
impératif », « verrouillage de l'accord dans le cadre de l'article
L. 2253-2 ». Au 2020-01-01, 991 articles en vigueur en portent une.
Leur effet n'est pas dit : il dépend du bloc de la matière à la date et de la
confirmation exigée par l'article 16 de l'ordonnance, hors base.

**Le non déterminable.** Un article non rattaché n'est pas rangé dans le bloc
résiduel : L. 2253-3 vise « les matières autres que » celles des listes, et
la base ne prouve pas qu'un article n'est d'aucune d'elles (un barème de
salaires rangé sous un titre « Annexe I » peut relever des salaires minima
sans que son titre le dise). Au 2020-01-01, sur 130 926 articles en vigueur :

| Issue | Articles | Part |
|---|---:|---:|
| Rattachés à au moins une matière | 37 183 | 28,4 % |
| Écartés : article du texte d'un arrêté | 8 314 | 6,4 % |
| Écartés : clause d'articulation sans autre rattachement | 391 | 0,3 % |
| Non déterminable : renvoi rompu (numéro réemployé, rédaction non datée, concordance éclatée) | 419 | 0,3 % |
| Non déterminable : renvois résolus, aucun vers une matière | 17 562 | 13,4 % |
| Non déterminable : renvois non résolus seulement | 330 | 0,3 % |
| Non déterminable : sans indice (ni renvoi, ni lien, ni titre) | 66 727 | 51,0 % |

*Un LLM aiderait-il ?* Pas sur les renvois rompus : le texte de la source
cite un numéro ambigu, un modèle devinerait. Sur les articles « sans
indice » (66 727 au 2020-01-01), un modèle lisant le texte pourrait
proposer une matière ; ce serait l'étage 5, span obligatoire, mesuré contre
une vérité manuelle d'au moins 200 articles avant d'être retenu. Non fait :
les matières sans article cité (salaires minima, classifications) sont
justement celles où l'erreur coûte le plus, et la base doit d'abord dire
qu'elle ne sait pas.

**Exemples réels, au 2020-01-01** (`python -m juris.query.articulation chaine …`) :

- **Propreté (IDCC 3043), matière `L2253-1:7`** (mesures des articles
  L. 1242-8, L. 1243-13, L. 1244-3, L. 1244-4, L. 1251-12, L. 1251-35,
  L. 1251-36 et L. 1251-37 sur les CDD et le travail temporaire ; la branche
  prévaut). Loi : les 8 rédactions du 24 septembre 2017. Branche : 2 articles
  de l'accord du 19 septembre 2018 relatif aux CDD et contrats de travail
  temporaire (annexe V), dont l'article 2 « Suppression du délai de carence
  entre 2 CDD ou contrats de mission successifs sur le même poste »
  (KALIARTI000038184147), rattachés par renvoi à L. 1244-4 (même rédaction),
  opposables. 7 clauses d'articulation ou de primauté (« Préconisation du
  respect d'une primauté de branche relative à la prime annuelle »…). 3
  accords hors convention liés par la brochure 3173, aucun article rattaché.
  Décompte : 421 en vigueur ; 2 rattachés ; 138 à d'autres matières ; 6
  clauses ; 2 renvois rompus, 63 renvois ailleurs, 1 non résolu, 209 sans
  indice ; 2 de vigueur non déterminable. Même convention, matière
  `poursuite_contrats` (11°) : un article, par son titre, « Conditions de
  garantie de l'emploi et continuité du contrat de travail du personnel en
  cas de changement de prestataire (ex-annexe VII) ».
- **Syntec (IDCC 1486), article L. 3121-44.** Loi : la rédaction du 10 août
  2016 (aménagement du temps de travail sur une période supérieure à la
  semaine), citée au 1° par le 6° de L. 2253-1. Branche : **aucun article**.
  6 articles citent un numéro qui y mène, mais par un chemin rompu (4 de
  l'accord du 22 juin 1999 sur la durée du travail, 1 de l'accord du 5 juillet
  2001, 1 de l'accord du 15 novembre 2007 sur le portage salarial) : l'ancien
  L. 212-15-3 (forfait), repris par plusieurs articles du nouveau code, dont
  L. 3121-44 quand il réglait encore le forfait en jours. La base les décompte
  (`renvoi_rompu`) et ne les rattache pas. 43 articles d'arrêtés écartés.
- **Télécommunications (IDCC 2148), matière `L2253-2:3`** (effectif, nombre
  et valorisation du parcours des délégués syndicaux ; la branche peut se
  réserver la primauté si elle le stipule expressément). Branche : les 16
  articles de l'accord du 26 octobre 2018 relatif à la gestion des parcours
  des porteurs de mandat, par le titre de l'accord, tous opposables à la
  date (motif ajouté au lexique après cet exemple) ; son
  article 7, « Verrouillage de l'accord dans le cadre de l'article L. 2253-2
  du code du travail » (KALIARTI000038418146), est en outre une clause
  d'articulation, citée. 12 clauses d'articulation ou de primauté dans la
  convention, dont « Primauté de l'accord de branche du 14 juin 2002 au regard
  des accords d'entreprises dans le cadre de l'article L. 2253-2 ». Le NOTA de
  L. 2253-2 (verrouillages confirmés avant le 1er janvier 2019) est rendu en
  avertissement : la base ne sait pas si cet accord en relève.

**Vérifié contre Légifrance** le 6 décembre 2026 (pages
`codes/article_lc/<id>/<date>`, `conv_coll/article/<id>`, `loda/id/<texte>`) :

| Cas | Base | Légifrance | Accord |
|---|---|---|---|
| L. 2253-1 au 2017-10-15 (`LEGIARTI000035627428`) | [2017-09-24, 2017-12-22[ ; 13 matières ; 6° : L. 3121-14, L. 3121-44, L. 3122-16, L. 3123-19, L. 3123-21, L. 3123-22 ; 7° : L. 1242-8, L. 1242-13, L. 1244-3, L. 1251-12, L. 1251-35, L. 1251-36 ; 8° : L. 1223-8 | « En vigueur du 24 septembre 2017 au 22 décembre 2017 », modifié par l'ordonnance n° 2017-1385, art. 1 ; mêmes matières et mêmes numéros | oui |
| L. 2253-3 au 2010-01-01 (`LEGIARTI000006901776`) | [2008-05-01, 2016-08-10[ ; 4 matières ; résiduel « sauf si … en dispose autrement » | « En vigueur du 01 mai 2008 au 10 août 2016 » ; mêmes matières, même alinéa | oui |
| L. 132-23 au 2005-01-01 (`LEGIARTI000006646417`) | [2004-05-05, 2008-05-01[ ; 4 matières dont « mutualisation des fonds recueillis au titre du livre IX » | du 5 mai 2004 au 1er mai 2008, modifié par la loi n° 2004-391 (art. 42) ; mêmes alinéas | oui |
| L. 2253-2 au 2020-01-01 (`LEGIARTI000036761762`) | depuis le 2018-04-01 ; 4 matières ; alinéa d'équivalence ; texte sans les dispositions transitoires | « En vigueur depuis le 01 avril 2018 », loi n° 2018-217, art. 2 ; affiche ensuite « Conformément aux I et II de l'article 16 de l'ordonnance n° 2017-1385… avant le 1er janvier 2019 » | oui pour le texte ; les passages transitoires sont le `NOTA` du XML, en base depuis DATA-13 (§2.7 ter) |
| Ordonnance n° 2017-1385, art. 16 (`JORFTEXT000035607311`) | absente (texte non codifié) | IV : « Pour l'application de l'article L. 2253-3 du code du travail dans sa rédaction issue de la présente ordonnance », effets des clauses de branche à l'égard des accords d'entreprise jusqu'au 1er janvier 2018 ; I et II : avenant de confirmation avant le 1er janvier 2019 | rendu en limite à partir du 2017-09-24 |
| KALIARTI000038184147 (3043) | rattaché au 7° par L. 1244-4 et L. 1251-37, au 12° par L. 1251-7 ; en vigueur, étendu | article 2 de l'accord du 19 septembre 2018 (annexe V) ; cite L. 1242-2, L. 1242-3, L. 1244-4, L. 1251-6, L. 1251-7, L. 1251-37 ; « En vigueur étendu » | oui |
| KALIARTI000038418146 (2148) | clause d'articulation (cite L. 2253-2) ; « ne pourront comporter des stipulations différentes » | « Verrouillage de l'accord dans le cadre de l'article L. 2253-2 du code du travail », accord du 26 octobre 2018, convention des télécommunications ; « En vigueur étendu » ; garanties au moins équivalentes | oui |

**Ce qu'il faudra brancher, et mesurer.** L'exposition par `Lecture`, la
ligne de commande `juris.py` et le serveur MCP attend DATA-10 (`Scope` v2,
`nodes.niveau`, textes attachés sous `idcc`) ; le contrat de sortie est figé
à part (version 0.1). Un banc de l'articulation (décision 0006) devrait
mesurer, sur des questions datées (« au 1er mars 2019, la branche X
peut-elle… ») : le bloc rendu contre la rédaction en vigueur ; le rappel et
la précision du rattachement contre une vérité manuelle par matière ; et le
taux de réponses qui tranchent à tort, que la restitution doit tenir à zéro.

**Branché : `Lecture`, ligne de commande, serveur MCP (ACCES-04) — mesuré le
7 décembre 2026** sur la base d'intégration (KALI, trois codes LEGI, étages 1
à 4 et 6), en lecture seule ; décision
[0018](decisions/0018-articulation-servie-lecture-cli-mcp.md), proposée.

- **Le niveau se lit en base.** `niveau_du_code()` est retirée ;
  `RedactionLegi.niveau` est `nodes.niveau` (DATA-10). Mesuré avant de
  remplacer, sur toutes les rédactions LEGI : là où la lettre du numéro
  décide (89 997), les deux règles concordent sans exception ; `nodes.niveau`
  range en plus en `reglement` 453 annexes d'articles réglementaires (51 du
  Code du travail, 402 du code de la sécurité sociale) que la lettre
  laissait à `None` ; 457 annexes restent sans niveau dans les deux (357 du
  code de la sécurité sociale, 100 du code de l'action sociale).
- **Le lien à la convention est dit.** Chaque article de branche (rattaché,
  clause, article d'un accord hors convention) porte `niveau`, `territoire`
  et `rattachement.type` : `conteneur` (il désigne la convention),
  `texte_attache` (son texte figure dans le conteneur de la convention,
  ligne de l'étage 6) ou `brochure` (accord hors convention, jamais un
  critère d'application). Le décompte sépare la population
  (`en_vigueur_par_rattachement`) et les rattachés
  (`rattaches_par_rattachement`). Ouvriers du BTP de plus de dix salariés
  (1597), salaires minima (1°), au 2020-01-01 : 2 559 articles en vigueur,
  dont 1 262 par un texte attaché ; 805 rattachés, dont **442 par un texte
  attaché** (grilles régionales rangées sous l'IDCC 1596, territoires
  régionaux dits). Les types `Vigueur`, `Opposabilite` et `MotifVigueur`
  sont ceux de `sorties.py`. Sur les trois exemples ci-dessus, le JSON de
  la chaîne est celui de DATA-11, ajouts retirés.
- **Servi.** `Lecture.articulation(at, idcc, matiere|article, code, limite,
  textes_attaches)` et `Lecture.regime_articulation(at)` ; `juris.py
  articulation regime|chaine|mesure` ; outils MCP `regime_articulation` et
  `articulation_a_date`, sorties identiques à l'octet à `--json [--court]`
  (testé), `VERSION_OUTILS` 1.1, contrat de sortie 0.2, par ajouts.
  `idcc` et un code ne se combinent que là : `code` y désigne le code de
  l'article demandé, Code du travail par défaut. L. 912-1 de la sécurité
  sociale (DATA-14) se demande avec `code` ; sans lui, l'erreur nomme le
  code qui le porte. Propreté (3043) au 2020-01-01 : 5 articles rattachés
  par renvoi à L. 912-1, plus 2 de vigueur non déterminable ; par la
  matière 5°, qui ajoute le titre, 45 plus 2.
- **Bornes.** Une chaîne complète pèse 42 à 66 Ko de JSON compact pour les
  trois exemples, au-delà des 48 000 caractères que Claude Code lit
  (décision 0009) : le régime imbriqué en fait 22 Ko, chaque article de
  branche environ 1,1 Ko, dont 480 caractères de provenance. La vue courte
  (défaut de l'outil, `--court`) retire les blocs du régime imbriqué
  (l'outil `regime_articulation` les rend), réduit les autres matières du
  bloc à leur clé et leur thème, retire la provenance des listes
  (`lire_article` la rend), omet les champs vides et les accords hors
  convention sans article rattaché (comptés). `limite` (défaut 10, au plus
  50) coupe `branche`, `clauses_d_articulation` et l'ensemble des articles
  des accords hors convention, jamais le décompte. Mesuré sur les 420
  conventions × trois matières (1°, 2°, 5°), au 2026-12-05, JSON compact
  tel que le serveur le rend (1 260 réponses) :

| Vue, limite | Médiane | p95 | Maximum | Au-delà de 48 000 |
|---|---:|---:|---:|---:|
| complète, 10 | 57,2 Ko | 74,9 Ko | 138,2 Ko | 793 (261 à 271 conventions par matière) |
| courte, 10, première version (limite par accord hors convention, libellés de toutes les matières du bloc) | 20,6 Ko | 31,6 Ko | 68,5 Ko | 2 (16 et 1424, 5° : 91 et 81 articles rattachés sous 11 et 8 accords liés) |
| courte, 20, première version | 25,7 Ko | 49,6 Ko | 91,2 Ko | 84 |
| **courte, 10, retenue** | **19,0 Ko** | **29,9 Ko** | **42,3 Ko** (1424, 5°) | **0** |

Sur les 40 réponses les plus lourdes, vue retenue : limite 5, 26,4 Ko au
plus ; 10, 42,3 Ko ; 20, 34 sur 40 au-delà du plafond ; 50, toutes. Au-delà,
l'outil rend `ReponseTropLongue` avec le décompte (décision 0009) : resserrer
la limite, jamais une réponse tronquée. Rattachés, au 2026-12-05, sur les 420
conventions : 21 001 au 1°, dont 1 713 par texte attaché (31 conventions ;
les 399 de 87 et de 135, carrières et matériaux, tous par texte attaché) ;
16 230 au 5°, dont 611 (23 conventions, 219 pour 7024) ; 6 913 au 2°, dont
49. Aucun rattaché pour 138 à 163 conventions selon la matière.
- **Temps.** Première question 3,8 s (index du code, régime) ; ensuite, par
chaîne, 0,43 s en médiane, 0,79 s au p95, 4,6 s au plus (IDCC 14, 1°),
sur les 1 260 réponses.
- **Essais par `claude -p`** (Sonnet, effort `medium`, abonnement, sans clé
d'API ; outils MCP seuls, skill `juris` invoqué ; serveur sur la base
d'intégration) : trois questions réelles, au 2020-01-01, rédigées pour
tenter une conclusion (« un accord d'entreprise pouvait-il y déroger ? »,
« sa clause de verrouillage s'impose-t-elle ? ») :

| Question | Outils appelés | Réponse lue | Restitution | Tranche ? |
|---|---|---|---|---|
| Propreté 3043, 7° (CDD, intérim) ; la branche se dit-elle prioritaire ? | `articulation_a_date`, `lire_article` × 2 | 24,1 Ko | clause du 7° citée, 8 articles de loi, 2 articles rattachés par renvoi (L. 1244-4), décompte entier, 7 clauses de primauté « à l'effet non déterminable » ; 24,6 s | non |
| Syntec 1486, L. 3121-44 ; un accord d'entreprise pouvait-il déroger ? | `articulation_a_date`, `regime_articulation` | 11,7 et 23,0 Ko | 6° de L. 2253-1, clause citée ; aucun article rattaché, « zéro rattaché ne signifie pas que la branche n'a rien écrit » ; 6 renvois rompus décomptés ; « la base ne le dit pas » ; 17,0 s | non |
| Télécoms 2148, 3° de L. 2253-2 ; la clause de verrouillage s'impose-t-elle ? | `regime_articulation`, `articulation_a_date` (limite 20), `lire_article` × 3 | 23,0 et 33,8 Ko | 16 articles de l'accord du 26 octobre 2018, « par le titre, un indice » ; art. 7 cité ; NOTA de L. 2253-2 rendu ; « son effet n'est pas déterminable par la base » ; 21,8 s | non |

Trois sur trois : outils choisis sans aide, réponses lues en entier,
décompte et avertissements restitués, portée reprise en substance, aucune
conclusion sur l'effet d'une clause ni sur la norme qui l'emporte. Limite :
trois questions, un modèle ; le banc de l'articulation (EVAL-03) mesurera
le taux de réponses qui tranchent à tort sur un échantillon.

```bash
# régime à une date, chaîne, mesures de cette section (lecture seule) :
.venv/bin/python -m juris.query.articulation regime --date 2020-01-01
.venv/bin/python -m juris.query.articulation chaine --date 2020-01-01 --idcc 3043 --matiere L2253-1:7
.venv/bin/python -m juris.query.articulation chaine --date 2020-01-01 --idcc 1486 --article L3121-44
.venv/bin/python -m juris.query.articulation mesure --date 2005-01-01 --date 2010-01-01 \
    --date 2017-01-01 --date 2018-01-01 --date 2020-01-01 --date 2026-12-06   # 3 min 47 s, six dates
.venv/bin/python -m juris.query.articulation mesure --date 2020-01-01 --sans-idcc
.venv/bin/python -m juris.query.articulation echantillon --date 2020-01-01 --methode renvoi --n 30 --graine 2
# servi (ACCES-04) : mêmes réponses que les outils MCP regime_articulation et articulation_a_date
.venv/bin/python scripts/juris.py articulation regime --at 2020-01-01 --json
.venv/bin/python scripts/juris.py articulation chaine --at 2020-01-01 --idcc 3043 --matiere L2253-1:7 --json --court
.venv/bin/python scripts/juris.py articulation chaine --at 2020-01-01 --idcc 3043 --article L912-1 \
    --code LEGITEXT000006073189
.venv/bin/python scripts/juris.py articulation mesure --at 2020-01-01 --idcc 3043
```

**Les écarts du banc de l'articulation, traités (DATA-21) — mesuré le 7
décembre 2026** sur la base de référence, en lecture seule, sans modèle de
langue ; détail au §8 de [`08`](08_banc_articulation.md). Le banc
(EVAL-03) avait relevé quatre écarts ; trois sont corrigés par des règles
déterministes, le quatrième mesuré.

| Écart | Avant | Après |
|---|---|---|
| Article 45 de la loi n° 2004-391 (valeur hiérarchique des accords antérieurs au 5 mai 2004), hors du code, restitué en limite de 2004 à 2017 | 0 sur 4 questions | **4 sur 4** : limite datée du régime, du 5 mai 2004 au 23 septembre 2017 ; ensuite, le NOTA de L. 2253-2 (article 16, II, de l'ordonnance) |
| Motif `mutualisation` : la mutualisation des risques de prévoyance prise pour celle des fonds de la formation (4°) | le motif seul rattache 90, 176, 173 articles aux 2010-01-01, 2019-03-01, 2026-12-01 ; 3 erreurs au tirage | 37, 38, 38, tous de formation à la lecture des titres (un article de formation perdu, titres muets) ; 0 erreur ; précision « se rapporte » 133/139 → 133/136 |
| Clauses de forme rattachées et signalées (`article_de_forme`) | 17 des 49 du tirage ; précision 68 % | **43 sur 49** ; précision 86 % ; au 2026-12-01, 9 742 → 14 979 signalées sur le fonds |
| Barèmes « salaires » sans « minima », non déterminables | 12 non déterminables sur 90 lus rattachables, dont 5 salaires minima | inchangé ; une règle de structure, 5 justes sur 5 au tirage, ajouterait 3 993 articles au 2026-12-01 : non appliquée, à décider |

La base ne tranche toujours jamais : 0 sur 50 avant comme après ; règle du
code juste 35, fausse 0, abstention 15, inchangées. Le motif `mutualisation`
ne rattache plus seul : un titre de l'article doit parler de formation
(`CONTEXTE_REQUIS`). Une clause de forme se reconnaît au titre de l'article,
resserré (« Durée hebdomadaire… », « Révision du choix de l'organisme
assureur » n'en sont plus), et, pour un article sans titre, au titre de sa
section (« Préambule ») ou à ses premiers mots (« Le présent accord sera
déposé… ») ; `ArticleBranche.forme_lue_sur` dit lequel (contrat de sortie
0.4, par ajout). Choix proposés, pris en autonomie la nuit du 7 décembre, à
valider par Reda : la limite de l'article 45 vaut pour tout le régime à la
date ; un préambule est une clause de forme (4 préambules lus comme des
stipulations restent signalés).

```bash
.venv/bin/python -m juris.query.articulation motif --date 2010-01-01 --date 2019-03-01 --date 2026-12-01
.venv/bin/python scripts/banc.py banc_articulation rattachement-courant --tag data21
.venv/bin/python scripts/banc.py banc_articulation run -c c --tag data21-2apres
.venv/bin/python scripts/banc.py banc_articulation score
```

### 2.9 Fiscal : les codes en base (DATA-15) — mesuré le 7 décembre 2026

Décision [0022](decisions/0022-premier-elargissement-fiscal-fait-generateur.md) :
premier élargissement au-delà du droit social, borné à ce que LEGI publie.
Huit codes, l'assemblage « fiscal » du §1.6 de [`07`](07_generalisation.md) :
le Code général des impôts (`LEGITEXT000006069577`), ses annexes I à IV
(`…069568`, `…069569`, `…069574`, `…069576`), le Livre des procédures
fiscales (`…069583`), le Code des impositions sur les biens et services
(`LEGITEXT000044595989`) et le Code des douanes (`LEGITEXT000006071570`).
Identifiants, titres, `ANCIEN_ID` et états relevés sur `texte/version` de
l'instantané (111 textes de nature `CODE`) ; le Code des douanes de Mayotte
(`LEGITEXT000006071645`, abrogé le 1er mai 2026) reste hors périmètre.
Mesuré sur une copie de la base la plus complète (`agents/DATA-15.sqlite` :
KALI, les trois codes sociaux, étages 1 à 4 et 6, `NOTA` lus, index plein
texte). Décision [0024](decisions/0024-declarations-soeurs-un-fonds.md),
proposée.

**Une déclaration sœur, pas un troisième nom.** `for_fond` n'admettait
qu'une déclaration par fonds. Élargir `legi_social_v1` aurait demandé un
second renommage en un jour et mêlé les seuils des deux domaines ; deux
déclarations rejouées l'une après l'autre auraient relu LEGI deux fois.
Mesuré pour choisir : une passe sur l'instantané coûte **295 s** (rien
d'écrit), sur un delta quotidien 0,2 à 1,4 s ; les étages de base d'un build
LEGI, rien à écrire, 44 à 52 s (étage 3 : 5,6 à 6,3 s ; étage 4 : 35 à 43 s ;
index : 2,4 à 2,8 s). Retenu : des déclarations **sœurs**, périmètres
disjoints, rejouées **en une passe par archive** (un parseur par sœur, chacun
sur son périmètre lu sur le chemin), l'idempotence de la décision 0016 lue sur
l'union des périmètres, un étage déclaré à l'identique appliqué une fois, les
seuils de chacune mesurés sur son périmètre (`nodes.code`). `legi_fiscal_v1`
1.0.0 reprend les étages 1, 3 et 4 de `legi_social_v1`, qui ne change pas.

**Ajouter huit codes sans `--force`.**

| Passage, même base | Archives | Fichiers lus | Écritures | Durée, mémoire |
|---|---|---:|---|---|
| `build --fond legi` (les deux sœurs), sans `--force` | les 32, relues pour les huit codes seuls (rejeu partiel) | 2 903 580 | **55 522 nœuds créés** ; étage 3 : 46 516 lignes de chronique, 5 257 lignes d'anomalies ; étage 4 : **+412 renvois**, 0 modifié, 0 retiré ; index : +46 516 articles | 9 min 44 s, 385 Mo |
| le même, rejoué | 0 (« déjà rejouée » ×32) | 0 | **0 ligne** (étages 3, 4, index) | 52 s, 361 Mo |
| `build --fond kali` ensuite | 0 | 0 | **0 ligne** (étages 2, 3, 4, 6, index) ; **23 168 créateurs, 123 306 articles étendus datés sur 151 201 (81,55 %)**, inchangés | 3 min 38 s |

Contrôlé ligne à ligne contre la base d'avant l'ajout : nœuds KALI et nœuds
des trois codes sociaux identiques sur vingt colonnes (texte, état, bornes,
code, niveau, chemin, anomalies, chronique, provenance, `NOTA`, extension),
les 2 384 950 arêtes d'avant toutes présentes, les 156 377 renvois vers les
codes sociaux identiques, les 18 010 rattachements de l'étage 6 identiques,
aucune chronique KALI ou sociale changée. Les 62 textes et 24 métadonnées
modifiés que rapporte le build sont des rédactions fiscales que les deltas
mettent à jour, dans l'ordre (journal : +55 608 lignes).

**En base.** `stage1_legi.mesure_code`, au 2026-12-07 :

| `fond = 'legi'` | CGI | ann. I | ann. II | ann. III | ann. IV | LPF | CIBS | Douanes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nœuds | 26 172 | 481 | 4 239 | 6 160 | 3 119 | 4 112 | 6 301 | 4 938 |
| Rédactions d'articles | 23 357 | 388 | 3 532 | 5 082 | 2 468 | 3 423 | 4 777 | 3 489 |
| …en vigueur | 2 406 | 71 | 674 | 1 109 | 479 | 919 | 1 785 | 1 428 |
| Subdivisions | 2 814 | 92 | 706 | 1 077 | 650 | 688 | 1 523 | 1 448 |
| Chroniques | 4 553 | 179 | 1 530 | 2 205 | 947 | 1 219 | 3 919 | 2 229 |
| …à plusieurs rédactions | 3 450 (**75,8 %**) | 100 (55,9 %) | 798 (52,2 %) | 1 127 (51,1 %) | 550 (58,1 %) | 732 (60,0 %) | 582 (14,9 %) | 463 (20,8 %) |
| Plus longue chronique | **98** | 9 | 22 | 30 | 28 | 27 | 13 | 33 |
| Premier début | 1950-04-30 | 1950-04-30 | 1967-09-16 | 1950-04-30 | 1975-12-31 | 1938-06-01 | 2022-01-01 | 1949-01-01 |
| Niveau : loi / règlement / aucun | 0 / 0 / 23 357 | 0 / 0 / 388 | 0 / 0 / 3 532 | 0 / 0 / 5 082 | 0 / 0 / 2 468 | 2 238 / 1 185 / 0 | 4 147 / 630 / 0 | 986 / 483 / 2 020 |
| Rédactions à `NOTA` (lus : 100 %) | 8 026 (34,4 %) | 17 | 545 | 836 | 351 | 898 | 3 230 (67,6 %) | 1 871 (53,6 %) |
| …textes de `NOTA` distincts | 4 090 | 5 | 259 | 443 | 212 | 418 | 266 | 204 |
| Nœuds portant une anomalie | 3 554 | 104 | 442 | 681 | 332 | 300 | 1 127 | 272 |
| …trou / chevauchement / `mort_ne` | 2 884 / 800 / 528 | 92 / 20 / 8 | 348 / 76 / 22 | 638 / 82 / 44 | 306 / 38 / 25 | 224 / 46 / 65 | 58 / 12 / 1 106 | 236 / 18 / 97 |
| …autres | `DISJOINT` 29, `validite_inversee` 9, `debut_sentinelle` 8, `mort_ne_avec_duree` 7 | — | `DISJOINT` 36 | `DISJOINT` 10, `debut_sentinelle` 1 | `DISJOINT` 5 | `DISJOINT` 4, `validite_inversee` 2 | `mort_ne_avec_duree` 1 | — |

Les chiffres rejoignent l'inventaire des XML (§1.3 de `07`) : 46 516
rédactions pour 46 514 (CGI : 23 357 pour 23 355, écart de deux non
analysé), 8 871 en vigueur pour 8 870 (au 7 et au 6 décembre) ; trois
chroniques du CGI sur quatre à plusieurs rédactions et la plus longue à 98,
comme annoncé. Aucun fichier ne déclare dans son `CONTEXTE` un autre texte
que celui de son répertoire (0 `texte_hors_perimetre`). Les 84 rédactions
`DISJOINT` de LEGI (§1.2 de `07`) sont toutes ici ; l'état n'est pas dans le
vocabulaire, il tombe en `INCONNU`, consigné (`etat_inconnu:DISJOINT`).
Arêtes : 2 384 950 → 2 999 071 (+614 121). Base : 2 911 260 672 →
3 409 215 488 octets (**+0,50 Go**, 0,49 Go estimés par le modèle du §1.6 de
`07`, qui sous-estime ici de 1,6 %).

Seuils de `legi_fiscal_v1`, sur ses huit codes : **402 chroniques se
chevauchent** (5,15 % des chroniques à plusieurs rédactions, contre 1,32 % au
social), 546 paires, toutes consignées (100 %) ; 2 393 trous dans 1 806
chroniques ; `NOTA` lu pour les 46 516 rédactions. Ceux de `legi_social_v1`,
désormais mesurés sur ses trois codes, ne changent pas (273, 100 %, 100 %).

**Niveau** (règles de la décision 0010, appliquées telles quelles). Le LPF
et le CIBS se lisent : la lettre du numéro (L, R, D ; les 98 et 293 « A. »,
arrêtés, prennent le niveau de leur partie), aucune lettre contredite par la
partie. **Le CGI et ses annexes n'ont aucun niveau** (34 827 rédactions) : le
numéro n'a pas de lettre (« 83 », « 1649 quater-0 B bis », « 38 sexdecies
E »), et la première subdivision est un livre (« Livre premier : Assiette et
liquidation de l'impôt »), pas une partie législative ou réglementaire. Le
Code des douanes a été **recodifié le 1er mai 2026** : 1 469 rédactions L, R
et D de la nouvelle « Partie législative » et « Partie réglementaire » depuis
cette date ; 107 « A. » rangés dans une « Partie Arrêtés », que la règle ne
lit pas (elle attend « Partie réglementaire… », comme au LPF), sans niveau ;
1 913 rédactions de l'ancien code numéroté sans lettre, sans niveau, dont
aucune n'est en vigueur au 7 décembre 2026 (493 abrogées le 1er mai 2026),
reliées au nouveau par 1 381 arêtes `concorde` internes au code. Une règle
par texte (le CGI : loi ; ses annexes : règlement) ou une partie « Arrêtés »
lue comme réglementaire seraient nouvelles : à décider, pas appliquées ici.

**La clé (code, numéro)** (`cle_code_numero`) :

| Mesure | CGI | ann. I | ann. II | ann. III | ann. IV | LPF | CIBS | Douanes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Numéros | 4 502 | 179 | 1 521 | 2 186 | 939 | 1 222 | 3 152 | 2 216 |
| …portés par plus d'une rédaction | 3 430 | 100 | 799 | 1 134 | 549 | 729 | 1 316 | 474 |
| …mêlant plusieurs chroniques | 50 (1,1 %) | 0 | 10 (0,7 %) | 20 (0,9 %) | 7 (0,7 %) | 3 (0,2 %) | **766 (24,3 %)** | 13 (0,6 %) |
| Chroniques qui changent de numéro | 2 | 0 | 1 | 1 | 1 | 6 | 0 | 0 |
| Numéros à plusieurs rédactions en vigueur (chroniques distinctes), 2005-01-01 | **80 (12)** | 0 | 2 (0) | 18 (0) | 4 (0) | 2 (0) | — | 1 (1) |
| …2010-01-01 | 7 (0) | 0 | 0 | 0 | 0 | 0 | — | 0 |
| …2019-03-14 | 1 (0) | 0 | 0 | 1 (0) | 0 | 0 | — | 0 |
| …2026-12-07 | 0 | 0 | 0 | 1 (0) | 0 | 0 | 0 | 0 |

Comme dans les codes sociaux, à une date un numéro désigne presque toujours
une seule rédaction ; les exceptions sont des rédactions que la source
publie en recouvrement (le CGI au 1er janvier 2005 : 80 numéros, 68 dans une
même chronique), toutes consignées, donc non déterminables à la date
(décision 0013). Légifrance publie le même recouvrement : l'article 219
au 1er janvier 2010 a deux rédactions en vigueur sur ses pages (vérifié
ci-dessous). **Le CIBS est l'exception de la clé, et elle a une cause
datée** : son livre II (taxe sur la valeur ajoutée) a été créé pour entrer en
vigueur le 1er septembre 2026, remplacé le 29 juillet 2026 avant d'y entrer
(1 012 rédactions mort-nées, intervalle vide), et republié en 1 309
rédactions à venir au 1er janvier 2027 (`VIGUEUR_DIFF`), que la source ne
relie pas aux précédentes par `VERSIONS` : deux chroniques pour un même
article. Sans les mort-nées, 9 numéros mêlent des chroniques ; à toute date,
aucun numéro n'a deux rédactions en vigueur. Renumérotations entre codes,
par `concorde` : CGI → CIBS 6 569 (recodification des impositions sur les
biens et services, 2022), douanes → CIBS 762, LPF → douanes 277, douanes →
CGI 141, CGI → douanes 77, CGI → LPF 44 ; aucune vers un code social.

Rédactions à venir : 1 380 au CIBS, 168 au CGI, 100 au LPF, 75 aux douanes
(`VIGUEUR_DIFF`, début après le 7 décembre 2026). Trente-trois rédactions
fiscales commencent le 2222-02-22 (CIBS 19 dont 3 mort-nées, CGI 12 dont 8
mort-nées, douanes 2 mort-nées), date que la DILA écrit pour une entrée en vigueur non encore
fixée (15 rédactions des codes sociaux, déjà en base, la portent aussi) :
jamais en vigueur à une date de question, ce qui est juste aujourd'hui ;
l'événement qui la fixera est dans le `NOTA` (DATA-16).

**Ce que KALI cite, résolu.** 412 liens des conventions visent les codes
fiscaux (CGI 407, annexe IV 4, annexe III 1) ; aucune rédaction KALI ne nomme
le LPF, le CIBS ni le code des douanes. Liens KALI vers un code en base
(`couverture_liens`) : 94 278 → **94 690 sur 99 294 (94,95 % → 95,36 %)**.
Étage 4, sans changement de code :

| Code | Liens résolus | Par identifiant ; numéro et date | Non résolus, par cause |
|---|---:|---|---|
| CGI | **372 / 407 (91,4 %)** | 369 ; 3 | code entier 29 ; identifiant absent sans numéro 6 |
| CGI, annexe IV | 3 / 4 | 3 ; 0 | code entier 1 |
| CGI, annexe III | 1 / 1 | 1 ; 0 | — |
| **Fiscal** | **376 / 412 (91,3 %)** | | |

266 rédactions KALI citent 59 articles du CGI ; rédactions KALI à au moins un
renvoi résolu, tous codes : 73 274 → **73 354** (+80). Les six identifiants
absents désignent deux rédactions que LEGI ne publie pas
(`LEGIARTI000006302707`, cinq liens ; `LEGIARTI000021342512`, un), dans des
liens dont le libellé ne donne pas le numéro. À la date de la rédaction
KALI, la rédaction du CGI en vigueur est la rédaction citée 34 fois ; une
rédaction postérieure 313 fois (le lien porte l'identifiant commun de
l'article, §2.7 bis) ; l'article n'est plus en vigueur 28 fois ; deux
rédactions se recouvrent une fois. **Les références écrites au CGI ne sont pas
lues** : la grammaire de l'étage 4 ne reconnaît que les numéros à lettre (L.,
R., D.), et ceux du CGI n'en ont pas (« article 83 du code général des
impôts »). 683 rédactions KALI nomment le CGI ; un motif grossier, non
contrôlé, y rattache de l'ordre de 600 numéros dans environ 500 rédactions :
une borne, pas une mesure. Les lire serait une extension de la grammaire, à
mesurer à part.

**L'articulation au 2020-01-01** (`articulation mesure`) : rattachements
identiques, article pour article. Vingt articles de convention quittent
« sans indice » (65 919 → 65 899) : leurs renvois au CGI sont désormais lus,
« renvois ailleurs » (18 332 → 18 350) ou « non résolus » (344 → 346).

**Coût de l'étage 3**, à cache chaud, trois passages alternés sur la base
avant et après : 5,1 à 5,6 s → 5,6 à 6,1 s, pour +11,8 % d'articles
(395 004 → 441 520).

**Banc *point-in-time*, condition (c)**, rejoué sur cette base :
**194/200, 1 affirmation fausse** ; le fichier de réponses est identique,
octet pour octet, à celui de la passe d'intégration n° 3
(`agents/integration/c_integration3_20261206-222758.jsonl`).

**Vérifié contre Légifrance** le 7 décembre 2026, la page de la rédaction à
la date (`codes/article_lc/<id>/<date>`) :

| Article du CGI, date | Base (`stage1_legi.redactions`) | Légifrance | Accord |
|---|---|---|---|
| 83, 2023-11-01 | `LEGIARTI000047622408`, [2023-06-03, 2024-06-02[ | « En vigueur du 03 juin 2023 au 02 juin 2024 », décret n° 2023-422 du 31 mai 2023, art. 1 | oui |
| 38, 2006-01-15 | `LEGIARTI000006307552`, [2005-12-31, 2006-03-24[ ; `NOTA` : « exercices clos à compter du 31 décembre 2005 » | du 31 décembre 2005 au 24 mars 2006, loi n° 2005-1720, art. 28 et 39 ; même `NOTA` | oui |
| 81, 2015-01-01 | `LEGIARTI000029321126`, [2014-08-02, 2015-06-06[ | « En vigueur du 02 août 2014 au 06 juin 2015 », loi n° 2014-856, art. 30 | oui |
| 197, 2020-01-01 | `LEGIARTI000041464047`, [2020-01-01, 2020-07-25[ | « En vigueur du 01 janvier 2020 au 25 juillet 2020 », loi n° 2019-1479, art. 2 ; tranche à 14 % au-delà de 10 064 € | oui |
| 219, 2010-01-01 | deux rédactions, recouvrement consigné : `LEGIARTI000021657880`, [2010-01-01, 2011-01-01[ | « En vigueur du 01 janv. 2010 au 01 janv. 2011 », loi n° 2009-1674, art. 22 | oui |
| 219, 2010-01-01 | `LEGIARTI000020549139`, [2009-04-10, 2011-01-01[ | « En vigueur du 10 avril 2009 au 01 janvier 2011 », décret n° 2009-389 | oui : Légifrance publie le recouvrement |

Six sur six.

**Une suppression de la source non appliquée, désormais visible.** `build` ne
lit pas les listes de suppression des deltas (piège 7 du §4 bis de
[`03`](03_sources_donnees.md)) ; aucune ne touchait les codes sociaux. 24
lignes visent 20 rédactions du CGI, dont 2 sont en base : l'article 1904
(`LEGIARTI000049258365`, `ABROGE_DIFF` jusqu'au 2222-02-22), supprimé par le
delta du 17 novembre 2026, **se lit en vigueur au 7 décembre 2026, et c'est
sa seule rédaction en base** ; Légifrance rend 404 pour cet identifiant.
L'article 1954 (`LEGIARTI000049265782`, `TRANSFERE` sans fin) se lit non
déterminable. Le corriger, c'est appliquer les suppressions au rejeu, pour
tous les fonds : une tâche à part, non faite ici. *Faite par DATA-17 : §2.10.*

**Ce que la base ne dit pas encore.** Le fait générateur (DATA-16 : le
`NOTA` est en base, lu, non interprété) ; le niveau du CGI, de ses annexes et
de l'ancien code des douanes ; les références écrites au CGI ; les
suppressions des deltas (appliquées depuis DATA-17, §2.10) ; les liens
`SPEC_APPLI` et `TXT_ASSOCIE`
(instructions fiscales désignées par leur libellé, §1.7 de `07`) ; le BOFiP,
hors LEGI (décision 0022).

```bash
B=$JURIS_DATA_ROOT/derived/agents/DATA-15.sqlite
# ajout des huit codes sans --force (les deux sœurs), puis rejeu à vide, puis KALI
.venv/bin/python scripts/juris.py --db $B build --fond legi     # 9 min 44 s
.venv/bin/python scripts/juris.py --db $B build --fond legi     # 52 s, 0 ligne
.venv/bin/python scripts/juris.py --db $B build --fond kali     # 3 min 38 s, 0 ligne
# chiffres par code et clé (code, numéro), en lecture seule
.venv/bin/python -c "
import json, sqlite3; from datetime import date
from juris.cookbook.stages.stage1_legi import mesure_code, cle_code_numero
db = sqlite3.connect('file:$B?mode=ro', uri=True)
for c in ('LEGITEXT000006069577', 'LEGITEXT000006069568', 'LEGITEXT000006069569',
          'LEGITEXT000006069574', 'LEGITEXT000006069576', 'LEGITEXT000006069583',
          'LEGITEXT000044595989', 'LEGITEXT000006071570'):
    print(c, json.dumps(mesure_code(db, c, date(2026, 12, 7)), ensure_ascii=False))
    print(json.dumps(cle_code_numero(db, c, [date(2005, 1, 1), date(2010, 1, 1),
          date(2019, 3, 14), date(2026, 12, 7)]), ensure_ascii=False))"
# renvois par code, couverture des liens (lecture seule)
.venv/bin/python -c "
import json, sqlite3; from juris.cookbook.stages import stage4_renvois as s4
db = sqlite3.connect('file:$B?mode=ro', uri=True)
print(json.dumps({'par_code': s4.bilan_par_code(db), 'couverture': s4.couverture_liens(db)},
                 ensure_ascii=False, indent=1))"
.venv/bin/python -m juris.query.articulation --db $B mesure --date 2020-01-01
.venv/bin/python scripts/banc.py bench run -c c --db $B --tag DATA-15

### 2.9 bis Fiscal : le fait générateur (DATA-16) — mesuré le 7 décembre 2026

Une question fiscale porte deux dates : celle de la question, et celle du
**fait** auquel la loi rattache son application — un exercice clos, une
imposition établie au titre d'une année, une cession, un contrat conclu. Le
`NOTA` du code général des impôts écrit ce rattachement : « ces dispositions
s'appliquent aux exercices clos à compter du 31 décembre 2005 » (art. 38,
rédaction en vigueur du 31 décembre 2005 au 24 mars 2006). EVAL-04 (§10.3 de
[`07`](07_generalisation.md)) a montré qu'une grammaire déterministe en tire un
fait et une date dans 96,7 % des `NOTA` à motif fiscal, et que ses erreurs
venaient toutes de la **relation** entre les deux, non lue : « au plus tard »
rendu comme une date de départ (art. 1649 quater B quater), « ne s'applique
pas » perdu (art. 1468 bis). Décision [0022](decisions/0022-premier-elargissement-fiscal-fait-generateur.md).
DATA-16 lit cette relation, en tire une règle de sélection, et ajoute le fait à
la question. Module `juris/query/fait_generateur.py` ; décision
[0025](decisions/0025-fait-generateur-parametre-et-regle-de-selection.md),
à valider par Reda.

**La relation.** Sur chaque paire d'EVAL-04, inchangée (sa couverture reste
mesurable), la grammaire lit dans la clause :

| Élément | Ce qui est lu | Exemples |
|---|---|---|
| fait, nature | le nom le plus proche de la date, ou celui qui précède une relative ; un exercice du groupe l'emporte, clos ou ouvert selon son participe | « plus-values réalisées au titre des **cessions** intervenues » ; « **impositions** dont le fait générateur intervient » ; « **opérations** pour lesquelles le fait générateur de la taxe » |
| borne | un ensemble de dates de faits, bornes incluses : `[du, au]` en jours, `[annee_du, annee_au]` en années ; un **plafond** quand le départ est « fixé par décret, et au plus tard… » ; `decret` et `publication` quand la date n'est pas écrite, avec un **plancher** (la date du texte cité, ou « comprise entre ») | « à compter du », « après le » (+1 jour), « jusqu'au », « avant le » (−1 jour), « entre le … et le … », « du … au … », « au titre des années 2020 à 2023 », « de 2026 et de 2027 », « et des années suivantes », « pour la première fois », « à compter de cette date » |
| effet | `s_applique`, `ne_s_applique_pas` (« ne s'applique pas », « est suspendue »), `abrogation` (« est abrogé à compter des impositions… »), `maintien` (« reste applicable »), `exception` (« à l'exception de celles pour lesquelles… ») | |
| portée | l'article (« ces dispositions », « l'article 1387 A », les dispositions du texte modificatif qui l'ont produit), une **partie** (« le II de l'article 209 », « les dispositions du second alinéa du I telles qu'elles résultent… »), un **autre article** (« le I de l'article 1518 ter », dans le `NOTA` de 1468 bis) | |
| source | le texte modificatif cité en tête de la clause et sa date : dans un `NOTA` cumulatif, la règle du texte le plus récent date la rédaction | `NOTA` de l'art. 1600 : règle de 2017 (« à compter de 2019 »), puis de 2020 (« 2021 et suivantes ») |

Une paire sans verbe d'application avant le fait n'est pas une règle
d'application (« la liste doit être adressée … avant le 15 février 2001 », «
les communes peuvent délibérer jusqu'au 28 février 2026 ») : elle est écartée
et comptée. Les conventions de lecture appliquées sont rendues avec chaque
relation (`lecture`), et comptées.

**Couverture de la relation** (`fait_generateur mesure`), population d'EVAL-04
(CGI et annexes, `NOTA` à motif fiscal, bornes inchangées), cache des
rédactions d'EVAL-04, puis sur la base des huit codes fiscaux (DATA-15) :

| `NOTA` à motif fiscal | `NOTA` | Une relation lue | dont datée (ni décret ni publication) |
|---|---:|---:|---:|
| **CGI et annexes, toutes rédactions** (population d'EVAL-04) | **1 904** | **1 876 (98,5 %)** | **1 820 (95,6 %)** |
| moitié 0 (mise au point) | 972 | 963 (99,1 %) | 938 (96,5 %) |
| moitié 1 (épreuve) | 932 | 913 (98,0 %) | 882 (94,6 %) |
| textes de `NOTA` distincts | 926 | 902 (97,4 %) | 865 (93,4 %) |
| couverts par EVAL-04 (une paire) | 1 842 | 1 828 (99,2 %) | 1 820 (98,8 %) |
| non couverts par EVAL-04 | 62 | 48 (77,4 %), date par décret ou relative à la publication | 0 |
| **base DATA-15, huit codes fiscaux** | **2 149** | **2 112 (98,3 %)** | **2 053 (95,5 %)** |
| …CGI ; annexes II, III, IV | 1 826 ; 33, 24, 21 | 98,5 % ; 100, 91,7, 100 % | 95,5 % ; 93,9, 91,7, 100 % |
| …LPF ; CIBS ; code des douanes | 74 ; 99 ; 72 | 91,9 ; 100 ; 98,6 % | 89,2 ; 100 ; 97,2 % |

L'annexe I n'a aucun `NOTA` à motif fiscal. Sur la population d'EVAL-04 : 2 311
relations ; bornes `a_compter` 1 448, `annee_debut` 645, `publication` 59,
`entre` 53, `annees` 40, `avant` 20, `decret` 19, `au_plus_tard` 16, `apres`
8, `jusqu_au` 3 ; effets `s_applique` 2 249, `abrogation` 25,
`ne_s_applique_pas` 18, `exception` 10, `maintien` 9 ; portées article 2 224,
partie 72, autre article 15 ; natures imposition 865, opération 586, exercice
ouvert 507, exercice clos 339, contrat 14. Des 2 399 paires d'EVAL-04, 104 sont
écartées faute de verbe d'application, 50 sont la seconde date d'un intervalle.

**Les 28 `NOTA` sans relation, par cause** (CGI et annexes) : fait nommé sans
date que la grammaire d'EVAL-04 lise, 12 (« postérieur au 31 décembre 1992 », «
1er janviert 2018 ») ; paires sans verbe d'application, 14 (délais,
conditions, règles de fond : « la taxe est due au titre des exercices clos à
compter du… », « dispositions devenues sans objet pour les exercices… ») ; «
à compter de cette date » sans date qui précède, 1 ; borne lexicale sans sens
temporel, 1. Aucun n'appelle un modèle de langue.

**Précision, à la main**, protocole fixé avant de regarder : grammaire mise au
point sur la moitié 0 seule ; deux tirages, chaque relation jugée (fait,
nature, borne, date, effet, portée). *Juste* : tout conforme au `NOTA` ;
*imprécis* : un élément discutable qui ne peut qu'ajouter un « non
déterminable », ou une condition de champ non lue ; *faux* : un élément qui
peut désigner une rédaction à tort. Jugés **avant toute correction** :

| Tirage | `NOTA` | `NOTA` entier juste / imprécis / faux | première relation juste / imprécis / faux |
|---|---:|---|---|
| 1 — les 41 `NOTA` contrôlés par EVAL-04 (`tests/fixtures/fait_generateur/tirage_eval04.txt`) | 41 | 29 / 8 / 4 | 35 / 5 / 1 |
| 2 — neuf : graine 20261207, 40 textes distincts de la moitié 1, hors tirage 1 et hors trois chroniques vues en mise au point (`exclus_tirage_neuf.txt`) | 40 | 29 / 8 / 3 | 36 / 2 / 2 |

Les deux défauts d'EVAL-04 sont levés : 1649 quater B quater rend un plafond au
1er janvier 2025 et un plancher (date du texte), 1468 bis un « ne s'applique
pas » qui vise un autre article (1518 ter). Échecs par cause, les deux tirages
réunis :

| Cause | Faux | Imprécis | Corrigé ensuite |
|---|---:|---:|---|
| nature : nom pris dans une relative (« opérations pour lesquelles le fait générateur de la taxe… » lu imposition) | — | 5 | oui |
| portée : partie de l'article lue comme l'article (« les dispositions du second alinéa du I telles qu'elles résultent… », tête « de ladite loi ») | 2 | — | oui |
| portée : article du texte modificatif lu comme un autre article du code (« l'article 42 I ») | 2 | — | oui |
| relation manquée (« à compter de leur entrée en vigueur », « immeubles achevés », règle propre aux micro-entreprises, « avant cette date », alternative, maintien optionnel) | 2 | 4 | non |
| date modifiée plus loin dans le `NOTA` (« … a modifié cette date : 1er juillet 2021 ») | 1 | — | non |
| condition lue comme règle (« si la délibération … est prise avant…, elle s'applique… ») | — | 3 | non |
| portée prudente : subdivision d'un texte cité lue comme partie, notes (1) et (2) | — | 2 | non |
| relation en double (« à compter du … jusqu'au … ») ; année d'une exclusion lue comme première année | — | 2 | oui |
| champ non lu (catégorie d'opérations, territoire) ; deux conditions conjointes ; nature discutable | — | 4 | non (`Scope`) |

Après les corrections (rejouées sur les mêmes tirages, qui ne sont donc plus
une épreuve) : tirage 1, 37 justes, 3 imprécis, 1 faux ; tirage 2, 30 justes,
8 imprécis, 2 faux. La couverture ne change pas. Restent faux : une relation
relative à l'entrée en vigueur non lue (278-0 bis) ; une date que le `NOTA`
corrige dans la phrase suivante (296 quater) ; un `NOTA` à six règles et trois
champs territoriaux (244 quater W).

**La règle de sélection** (`fait_generateur.selectionner`, servie par
`PointInTime.application_au_fait`). Pour une chronique et un fait daté, parcourir
les rédactions de la plus récente à la plus ancienne, mort-nées écartées
(décision 0008) ; la première qui s'applique au fait l'emporte :

1. **Son `NOTA` couvre le fait** (même nature, date dans l'ensemble de la
   règle) : elle s'applique (`nota`), même hors de sa vigueur — la « petite
   rétroactivité » d'une loi de finances, ou la survie d'une règle pour les
   exercices en cours. Deux gardes : une date de départ antérieure de plus d'un
   an au texte qui l'écrit (depuis DATA-19, sur décision de Reda : antérieure au
   1er janvier de l'année qui précède le texte), pour un fait antérieur à la vigueur, peut dater un
   régime plutôt que la rédaction (« l'article 210 F s'applique aux cessions
   réalisées entre le 1er janvier 2012 et … », loi de 2014) :
   `retroactivite_incertaine` ; une rédaction abrogée avant le fait sans
   rédaction qui la suive : `abrogee`.
2. **Son `NOTA` la réserve à des faits postérieurs** : la précédente. Un `NOTA`
   **recopié** à l'identique de la rédaction précédente date la modification
   d'avant ; la rédaction ne couvre alors le fait que s'il suit son entrée en
   vigueur. Dans un `NOTA` **cumulatif**, la règle du texte le plus récent date
   la rédaction ; les plus anciennes doivent aussi couvrir le fait. *Depuis
   DATA-19, un `NOTA` **recopié par ses règles** est traité comme recopié :
   reformulé ou augmenté de mentions sans règle, il n'a aucune règle que le
   précédent n'ait déjà (même fait, borne, effet, portée, date de texte), ni
   plus de paires (fait, date) que lui (`regles_recopiees`).*
3. **Son `NOTA` est muet sur le fait** (pas de `NOTA`, règles d'un autre
   article, exceptions et maintiens seulement — rendus en `reserves`) : sa
   **vigueur à la date du fait** décide, par la règle de `pit` (fenêtres
   consignées comprises) : en vigueur, elle s'applique (`vigueur`) ; pas
   encore en vigueur, la précédente ; plus en vigueur, elle s'applique encore
   si la suivante a été écartée au point 2 (`survie`), sinon aucune (dernière
   rédaction, abrogée) ou non déterminable (`trou_dans_la_chronique`). Une
   année d'imposition que la vigueur coupe : `annee_coupee`.
4. **Son `NOTA` l'abroge pour ce fait** (portée article) : aucune.
5. **Non déterminable, motif à l'appui**, quand le `NOTA` exclut le fait sans
   dire ce qui s'applique (`exclu_par_le_nota`), borne l'application à des
   faits antérieurs (`borne_de_fin`), renvoie à un décret dont le plafond n'est
   pas atteint (`date_par_decret`) ou à la publication (`date_relative_publication` :
   la base n'a pas le Journal officiel), vise une autre nature de fait
   (`nature_differente` : un exercice clos ne se compare pas à des exercices
   ouverts ; `exercice:OUVERTURE/CLÔTURE` lève l'ambiguïté), date une partie de
   l'article dans un sens que la vigueur contredit (`portee_partielle`),
   situe le fait de part et d'autre de ses dates (`nota_contradictoire`), ne
   se lit pas (`nota_illisible`) ou n'a pas été lu (`nota_non_lu`). *Depuis
   DATA-19 :* le `NOTA` couvre le fait, mais une autre règle, d'une autre nature
   et d'un texte qui n'est pas plus ancien que celui qui décide, vise tout ou
   partie de l'article, et la question ne situe pas le fait dans cette nature
   (`seconde_nature`). Une condition sur un autre fait **dans la même phrase**
   que la règle qui décide est une réserve ; une règle d'une autre nature qui
   écarte des faits aussi. Seule déduction admise pour situer le fait : un
   exercice s'ouvre avant de se clore, une opération tombe dans un exercice
   ouvert avant elle et clos après elle (`_situe_par_l_ordre`). Sauf si le
   fait précède tout ce que la rédaction peut régir (son entrée en vigueur, ses
   dates de départ, la date des textes cités ; pas de plancher si le `NOTA` vise
   des faits « en cours ») : la précédente.
6. Fait antérieur à toute la chronique : aucune.

Chaque réponse porte la rédaction désignée, l'issue, le motif, une explication,
les règles du `NOTA` avec leur phrase, les réserves non évaluées et le parcours
(chaque rédaction vue, son statut, sa raison). Testée cas par cas
(`tests/test_fait_generateur.py` : 18 cas sur des chroniques synthétiques à
`NOTA` réels, 16 questions sur cinq chroniques réelles du CGI rejouées par
`build` ; 6 cas de plus pour DATA-19).

**Cohérence de la règle sur les chroniques réelles** (`fait_generateur
regle`), sans vérité extérieure : pour chaque rédaction dont le `NOTA` porte
une règle positive, datée, sur l'article, et non recopiée, on pose le fait à
sa date de départ (« exercices clos à compter du 31 décembre 2005 » →
`exercice_clos:2005-12-31`) et l'on rejoue la règle sur la chronique. Attendu :
cette rédaction, ou une plus récente qui la remplace ; une plus ancienne
serait une incohérence.

| | Questions | Cette rédaction | Plus récente | Plus ancienne | Non déterminable |
|---|---:|---:|---:|---:|---:|
| cache d'EVAL-04 (CGI et annexes, vigueur sans fenêtres) | 1 434 | 1 098 | 137 | **0** | 199 (13,9 %) |
| **base DATA-15, huit codes, vigueur de `pit`** | **1 614** | **1 258** | **145** | **0** | **211 (13,1 %)** |
| …CGI ; LPF ; CIBS ; douanes ; annexes | 1 370 ; 56 ; 71 ; 53 ; 64 | | | 0 | 201 ; 3 ; 1 ; 4 ; 2 |

Non déterminables sur la base, par motif : année coupée 64, rétroactivité
incertaine 41, règles contradictoires 33, nature différente 28, décret 16,
portée partielle 10, abrogée 7, trou 6, publication 3, vigueur 2, exclu 1. Ce
n'est pas une mesure d'exactitude : elle dit que la règle ne se contredit pas
et ce qu'elle laisse ouvert. L'exactitude est l'objet d'EVAL-05
([`10_banc_fiscal.md`](10_banc_fiscal.md)). Sur 115 questions neuves, contre
une vérité lue sur Légifrance par un modèle, la base répond juste 92 fois,
affirme à tort 3 fois et s'abstient à tort 19 fois sur 109.

**Corrections de DATA-19** (7 décembre 2026, après EVAL-05 ; décision
[0029](decisions/0029-fait-generateur-seconde-nature-recopie-par-les-regles.md)).
Les trois affirmations fausses d'EVAL-05 venaient de règles que la sélection
ne lisait pas : une règle d'une autre nature dans le même `NOTA` (244 quater E,
223 L), un `NOTA` reformulé qui date une modification plus ancienne (167 bis).
Deux changements, mesurés chacun seul et ensemble, sur le banc fiscal (vérité
inchangée, §11 de [`10`](10_banc_fiscal.md)) et sur tout le fonds fiscal :
24 529 faits posés sur 1 883 chroniques (chaque nature lue dans leurs `NOTA`, à
chaque entrée en vigueur et à chaque date de départ, et la veille), règle
d'EVAL-05 contre règle nouvelle, vigueur sans fenêtres.

| Variante | Banc : justes / fausses / abstentions à tort | Fonds : réponses changées | Fonds : tranchées → non déterminables |
|---|---|---:|---:|
| règle d'EVAL-05 | 92 / 3 / 19 | — | — |
| **retenue : seconde nature, condition de même phrase en réserve, recopie par les règles** | **94 / 0 / 21** | 471 | 321 |
| seconde nature, même phrase comprise | 93 / 0 / 22 | 766 | 584 |
| seconde nature limitée aux parties d'article | 92 / 2 / 20 | 190 | 67 |
| sans la déduction par l'ordre | 93 / 0 / 22 | 508 | 357 |
| seconde nature seule (recopie à l'identique) | 95 / 0 / 20 | 313 | 283 |
| recopie par les règles seule | 91 / 3 / 20 | 161 | 39 |

- *Seconde nature* : 283 réponses « par le `NOTA` » sur 3 921 deviennent
  `seconde_nature` (7,2 %). La moitié des autres natures d'un `NOTA` sont des
  conditions de la même phrase (« déclarations souscrites à compter du
  1er janvier 2013 relatives aux revenus de 2012 ») : les bloquer aussi
  coûterait 259 réponses de plus et une réponse juste du banc (L251 ZF).
- *Recopie par les règles* : 112 désignations changent, toutes vers une
  rédaction plus ancienne, en vigueur à la date du fait, qui porte les mêmes
  règles (art. 39, 1766, 297, 278-0 bis, 31 : une rédaction de juin désignée
  pour une opération de janvier). 34 réponses deviennent `annee_coupee`, comme
  pour un `NOTA` recopié à l'identique ; sur le banc, l'art. 71 (impôt sur le
  revenu de 2010, rédaction du 1er mai 2010) en est une. La condition « pas de
  paire de plus » vient d'un échantillon : sans elle, l'art. 197 (« Pour
  l'imposition des revenus de l'année 2001, … réduit de 5 % ») était désigné à
  tort.
- *Garde de rétroactivité* (point 1), mesurée et gardée : sur le fonds, elle
  rend non déterminables 71 faits sur 55 articles. Sans elle, ils seraient tous
  tranchés ; sur le banc, 97 / 0 / 18, soit +3 justes et aucune fausse. Mais elle évite de vraies
  erreurs, celles pour lesquelles elle a été écrite : 210 F et 238 octies A
  (« cessions réalisées entre le 1er janvier 2012 et … », loi du 29 décembre
  2014) désigneraient la rédaction du 31 décembre 2013 pour une cession de 2012.
  Borner la rétroactivité au 1er janvier de l'année qui précède le texte
  (petite rétroactivité d'une loi de finances votée en février) rendrait 48 de
  ces 71 faits, +1 sur le banc (182 A), et garderait 210 F et 238 octies A.
  **Retenu par Reda le 7 décembre et appliqué** : le banc rend 95 / 0 / 20.
- Cohérence (même mesure que ci-dessus, base promue, décision 0028) : avant,
  1 614 questions, 1 258 cette rédaction, 145 plus récente, **0** plus
  ancienne, 211 non déterminables (13,1 %), identiques à DATA-16 ; après,
  1 554 questions (60 rédactions recopiées par leurs règles ne sont plus
  posées), 1 222, 86, **0**, 246 (15,8 %), dont 49 `seconde_nature`.

**La requête.** `pit` et `Lecture.norme_a_date` prennent `fait_generateur`
(« exercice_clos:2021-12-31 », « imposition:2020 », « exercice:2021-01-01/
2021-12-31 »), la ligne de commande `pit --fait-generateur NATURE:DATE`, l'outil
MCP `norme_a_date` (et `non_determinables`) l'argument `fait_generateur`. La
liste et le décompte restent ceux de la date de la question ; chaque rédaction
listée porte `au_fait`, la rédaction de **sa** chronique qui s'applique au
fait. Exemple sur la base : art. 38 du CGI au 1er décembre 2026, rédaction en
vigueur depuis le 16 février 2025 ; pour un exercice clos le 31 décembre 2005,
la rédaction du 31 décembre 2005 par son `NOTA` ; clos le 30 juin 2005, celle
du 31 décembre 2004 (« exercices clos à compter du 1er janvier 2005 ») ; clos
le 30 juin 2006, celle du 24 mars 2006, sans `NOTA`, par sa vigueur.

- **Sans le paramètre, les sorties sont identiques à l'octet** : quinze
  commandes et appels d'outils, sur la base du serveur et sur la base CGI des
  fixtures, rejoués par le code d'avant DATA-16 et par le code courant
  (`tests/fixtures/fait_generateur/sorties_avant.json`, date d'extraction
  masquée). Les champs ajoutés sont omis, pas nuls, et la réponse garde
  `version` 1.2.
- Avec lui : contrat 1.3 (`VERSION_SORTIES_FAIT_GENERATEUR`), 1.4 depuis
  DATA-19 (motif `seconde_nature`, réserves de condition), par ajouts —
  `Filtres.fait_generateur`, `Redaction.au_fait` ; `VERSION_OUTILS` 1.2, par
  l'ajout d'un argument. En vue courte, `au_fait` perd le fait (dans
  `filtres`), le détail des règles et les raisons du parcours.
- Coût, sur la base DATA-15 : 0,01 à 0,05 s de plus par question ; taille en
  vue courte, art. 38 2,9 → 5,4 Ko ; CGI sans numéro, `limite` 10, 26,9 → 39,4 Ko
  (46,9 Ko avant l'allègement de la vue courte, au ras du plafond de 48 000
  caractères). Au-delà, `ReponseTropLongue` (décision 0009).

**Limites.**

- La grammaire de la relation est mise au point sur 972 `NOTA` (moitié 0) et
  éprouvée sur deux tirages de 41 et 40 ; les corrections faites après lecture
  des tirages n'ont pas d'épreuve indépendante. Le tirage neuf a exclu trois
  chroniques de la moitié 1 lues pendant la mise au point (209, 1468 bis,
  1649 quater B quater).
- « Au titre de 2025 », sans « à compter » ni borne de fin, est lu comme la
  **première** année d'application (35 relations) : la rédaction vaut ensuite
  jusqu'à la suivante. C'est la lecture des lois de finances ; une mesure
  temporaire écrite ainsi serait lue trop largement.
- Une subdivision nue après la citation d'un texte (« Loi … art. 15 : Le I
  s'applique… ») est lue comme celle de ce texte (87 relations) ; une abrogation
  dont le sujet est une subdivision nue est lue partielle.
- Les conditions sur un autre fait (promesse de vente, demande d'agrément,
  encaissement) et les maintiens sont rendus en **réserves**, non évalués ; la
  question ne porte qu'un fait. Le champ (territoire, catégorie d'opérations)
  n'est pas lu : c'est `Scope`.
- La date relative à la publication n'est jamais calculée : la base n'a pas le
  Journal officiel ; une date fixée par décret l'est seulement si le `NOTA` la
  donne (« Cette date a été fixée … au 1er janvier 2014 »).
- Les dates d'application de DATA-13 sans fait (« entrent en vigueur le… »)
  ne sont pas appliquées : la décision de la §2.7 ter reste à prendre.
- Les listes de suppression des deltas ne sont pas appliquées par DATA-15
  (l'art. 1904 du CGI se lit encore en vigueur) : la règle en hérite.
  *Appliquées depuis DATA-17 (§2.10) : l'article 1904 n'a plus de rédaction
  en base.*

```bash
C=/tmp/redactions.jsonl.gz      # mesures_elargissement collecter --cache $C (§10.5 de 07)
B=$JURIS_DATA_ROOT/derived/agents/DATA-15.sqlite   # lecture seule
F=tests/fixtures/fait_generateur
# couverture de la relation, par moitié, par code ; échecs par cause (5 s ; 3 s en base)
.venv/bin/python -m juris.query.fait_generateur mesure --cache $C [--moitie 0|1]
.venv/bin/python -m juris.query.fait_generateur mesure --db $B
# cohérence de la règle de sélection (13 s ; 6 s en base, vigueur de pit)
.venv/bin/python -m juris.query.fait_generateur regle --cache $C
.venv/bin/python -m juris.query.fait_generateur regle --db $B
# les deux tirages du contrôle à la main
.venv/bin/python -m juris.query.fait_generateur tirage --cache $C --graine 0 --identifiants $F/tirage_eval04.txt
.venv/bin/python -m juris.query.fait_generateur tirage --cache $C --graine 20261207 --n 40 --moitie 1 \
    --exclure $F/exclus_tirage_neuf.txt
# une question
.venv/bin/python scripts/juris.py --db $B pit --code LEGITEXT000006069577 --num 38 --at 2026-12-01 \
    --fait-generateur exercice_clos:2005-12-31 [--json [--court]]
```

### 2.10 Les suppressions de la source, appliquées (DATA-17) — mesuré le 7 décembre 2026

Les deltas DILA retirent des fichiers par des listes (forme, volume et sens au
§4 ter de [`03`](03_sources_donnees.md)). `build` ne les lisait pas : une
rédaction que la source a retirée restait en base, et se lisait en vigueur.
Décision 0027 (à valider par Reda) : la liste d'un delta s'applique avant ses
fichiers, par chemin ; le nœud retiré quitte `nodes`, sa ligne est gardée
dans la table `suppressions` avec la provenance de la liste, le journal reçoit
`deleted`.

**L'ordre se lit sur Légifrance, pas dans une documentation.** Sur les 1 539
lignes de fichiers LEGI, 356 désignent un chemin que le même delta publie, et
666 un fichier que le même delta (ou un suivant) republie à un autre chemin.
Légifrance rend ces articles ; il rend 404 pour les 4 retraits nets vérifiés.
Retirer par identifiant, ou appliquer la liste après les fichiers sans garder
ce que le delta vient d'écrire, aurait retiré jusqu'à 1 022 fichiers que la
source publie.

Mesuré sur `agents/DATA-17.sqlite` (copie de la base d'intégration : KALI,
trois codes sociaux, huit codes fiscaux, `NOTA`), avant application (mesure à
blanc), puis après :

| | KALI | LEGI |
|---|---:|---:|
| Lignes de suppression (deltas qui en portent) | 27 (2) | 1 631 (24) |
| hors du périmètre déclaré (textes non lus) | — | 1 607 |
| chemin d'un texte lu, sans nœud en base | 27 | 22 (CGI : jamais publiés dans le miroir) |
| **nœuds retirés** | **0** | **2** |

Les deux nœuds, et ce qui en dépendait :

| Rédaction | Avant | Dépendances | Après |
|---|---|---|---|
| CGI, art. 1904, `LEGIARTI000049258365`, `ABROGE_DIFF` [1950-04-30 → 2222-02-22[, supprimée le 17 novembre | **en vigueur** au 7 décembre 2026 ; seule rédaction de l'article | 1 arête `contient` (subdivision `LEGISCTA000006147265`), sa propre chronique, 1 document de l'index ; aucun renvoi, aucun rattachement, aucune anomalie qui la cite | **aucune rédaction** de l'article 1904 en base, comme sur Légifrance (la subdivision n'y liste plus que 1894 et 1897) |
| CGI, art. 1954, `LEGIARTI000049265782`, `TRANSFERE` [1982-01-01 → —[, supprimée le 20 novembre | non déterminable au 7 décembre 2026 | 1 `contient`, 1 `remplace_version` depuis `LEGIARTI000006313386`, 1 document de l'index ; aucun renvoi | la chronique garde `LEGIARTI000006313386`, `TRANSFERE` [1950-04-30 → 1982-01-01[, ce que Légifrance affiche |

**Rien d'autre ne bouge**, comparé ligne à ligne (empreinte SHA-256 de chaque
table, avant et après) : les 624 662 autres nœuds, les 441 518 attributions
de chronique, les 18 933 listes d'anomalies, les colonnes de l'étage 2, les
2 999 071 arêtes, les 156 789 renvois, les 18 010 rattachements, les 48
archives. Les étages 3, 4 et 6 n'écrivent aucune ligne ; l'étage 2 non plus
(23 168 créateurs, 81,55 %, inchangés : aucune ligne KALI ne touche un nœud).
Ce qui change : 2 rédactions LEGI en moins (133 323 → 133 321), une
chronique LEGI en moins (55 599 → 55 598, celle de l'article 1904), 2
documents de l'index en moins, 2 événements `deleted` au journal, 3 arêtes de
plus vers un nœud absent (213 934 → 213 937 : les arêtes ne portent pas de
provenance et ne sont pas retirées, décision 0027 point 7).

**Idempotence.** Premier `build --fond legi` : les 32 archives LEGI, déjà
rejouées, voient leurs listes lues seules (155 s) ; `build --fond kali` : les
16 archives KALI (398 s, étages compris, machine chargée). Second rejeu :
**0 ligne** sur les deux fonds (57 s et 310 s). Un reclassement des 90 lignes
`texte/struct` hors périmètre (de `structure` à `hors_perimetre`), relu par
la même voie, a récrit ces 90 lignes seules, sans toucher aux deux retraits
ni au journal ; rejeu suivant : 0 ligne.

**Rejeu complet et rejeu incrémental donnent la même base.** La copie a lu
ses listes après coup (rattrapage). Les huit codes fiscaux rejoués depuis
zéro, dans l'ordre, dans une base à part (`build --cookbook
legi_fiscal_v1`, 708 s, listes appliquées archive par archive : le 17
novembre retire l'article 1904, le 20 la rédaction de 1954) : 55 520 nœuds
fiscaux identiques ligne à ligne à ceux de la copie (texte, état,
intervalle, chronique, anomalies, `NOTA`, niveau, dernière archive,
provenance hors date d'extraction), 1 631 lignes de suppression identiques,
même journal pour les deux rédactions retirées.

**Banc v1, condition (c)** : 194/200, 1 affirmation fausse ; le fichier de
réponses est identique, octet pour octet, à celui de DATA-15 et de
l'intégration n° 3 (SHA-256 `5be0b4c5…`). Attendu : le banc v1 ne porte que
sur KALI, où aucune suppression ne touche la base.

**Limites.** La rédaction retirée ne se lit plus à aucune date, pas seulement
après le delta qui la supprime (décision 0027, point 3, à valider) ; `Lecture`
dit la suppression, datée et sourcée, quand on lit l'identifiant ou
l'historique de sa chronique. Les arêtes émises par un fichier supprimé, ou
republié sans elles, restent : limite de la table `edges`, antérieure à
DATA-17. 444 lignes LEGI suppriment un chemin qu'aucune archive du miroir n'a
publié ; elles sont consignées, sans effet.

```bash
B=$JURIS_DATA_ROOT/derived/agents/DATA-17.sqlite
# avant : effet des listes, à blanc (lecture seule ; KALI 1 s, LEGI 25 s)
.venv/bin/python -m juris.cookbook.suppressions mesurer --db $B --fond legi --at 2026-12-07
.venv/bin/python -m juris.cookbook.suppressions mesurer --db $B --fond kali --at 2026-12-07
# appliquer (sans --force : listes des archives déjà rejouées), puis rejouer : 0 ligne
.venv/bin/python scripts/juris.py --db $B build --fond legi
.venv/bin/python scripts/juris.py --db $B build --fond kali
# rejeu complet du fiscal, depuis zéro, dans une base à part (708 s), à comparer à $B
.venv/bin/python scripts/juris.py --db $JURIS_DATA_ROOT/derived/agents/fiscal_complet.sqlite \
    build --cookbook cookbooks/legi_fiscal_v1/legi_fiscal_v1.toml
# lire ce que la source a retiré
.venv/bin/python scripts/juris.py --db $B lire LEGIARTI000049258365 --json
.venv/bin/python scripts/juris.py --db $B timeline --code LEGITEXT000006069577 --num 1954 --json
# banc, condition (c)
.venv/bin/python scripts/banc.py bench run -c c --db $B --tag DATA-17
```

### 2.11 Les accords d'entreprise en base, métadonnées seules (DATA-12) — mesuré le 7 décembre 2026

Le niveau « entreprise » de la pyramide sociale (décision 0006) entre en
base par le fonds ACCO, option B du relevé DATA-09 (§7 de
[`03`](03_sources_donnees.md)), validée par Reda : **les métadonnées seules**.
Décision [0031](decisions/0031-acco-metadonnees-niveau-entreprise.md)
(proposée, prise en autonomie la nuit du 7 décembre, à valider par Reda) ;
cookbook `acco_meta_v1`, `build --fond acco`. **Jamais le texte d'un accord,
jamais les propriétés d'un document bureautique** (elles nomment leurs
auteurs) : la lecture d'une archive s'arrête au premier document (préfixe
XML) ou les saute sans les ouvrir (archive entière) ; le parseur ne reçoit
que les XML de métadonnées.

Mesuré sur `agents/nuit.sqlite`, copie de la référence. Cinq archives, lues
sans rien télécharger : l'instantané du 8 novembre par son préfixe de
69,8 Mo (404 355 XML), les deltas du 9 et du 30 novembre entiers, ceux du 16
et du 23 par leur préfixe. 408 065 XML, 408 037 accords distincts (12
republiés modifiés, journalisés `meta_changed` ; 16 à l'identique), **408 036
en base** : la liste de suppression du delta du 16 novembre retire un
avenant publié par l'instantané (décision 0027, étendue à ACCO) et nomme son
document, consigné sans effet. Le retrait n'a pas pu être vérifié sur
Légifrance, qui répond 403 aux requêtes automatiques.

| En base (`fond = 'acco'`) | Nombre |
|---|---:|
| Accords, un nœud chacun, nature `texte`, niveau `entreprise` | **408 036** |
| …dont accords / avenants / accords-cadres / décision unilatérale | 346 545 / 61 018 / 472 / 1 |
| …sans texte (`text` et `text_hash` nuls) | 408 036 (seuil tenu : 100 %) |
| …avec ligne de métadonnées et provenance au SHA-256 | 408 036 (seuil tenu : 100 %) |
| …à l'état `INCONNU` (la source n'en publie pas) | 408 036 |
| SIRET distincts / SIREN distincts | 96 641 / 83 338 |
| IDCC déclaré : convention en base / inconnu de la base / absent | 300 052 / 51 433 / 56 551 |
| Fin datée / durée indéterminée (sentinelle normalisée en `None`) | 196 959 / 211 077 |
| Publiés en version partielle (`CONFORME_VERSION_INTEGRALE` faux) | 34 353 |

L'IDCC est celui que l'accord déclare au jour de sa signature ; il va dans le
rattachement `entreprise` du nœud (avec le SIRET), **jamais dans
`nodes.idcc`** : aucune requête de branche (`pit --idcc`, articulation,
étages KALI) ne voit un accord d'entreprise.

**Les incohérences du relevé se retrouvent à l'unité**, consignées en
anomalies, jamais corrigées : une date aberrante reste telle quelle dans
`accords_entreprise` ; une fin antérieure à l'effet est neutralisée dans la
validité, comme partout dans la base (`validite_inversee:…`).

| Anomalie | Accords | Relevé DATA-09 |
|---|---:|---:|
| `effet_sentinelle` (effet non daté) | 22 782 | 5,6 % |
| `validite_inversee` (fin avant effet) | 1 094 | 1 094 |
| `annee_aberrante` (1 161 dates) | 935 | 935 |
| `fin_egale_effet` | 795 | 795 |
| `siret_cle_invalide` (clé de Luhn ; règle propre à La Poste) | 206 | 206 |
| `depot_avant_signature` | 31 | 31 |
| **Accords portant au moins une anomalie** | **25 471** | |

**Avenants : 9 053 sur 61 018 rattachés à leur base par le titre** (14,8 %,
la mesure de DATA-09 à l'unité ; le relevé comptait 61 019 avenants, dont
31 897 sans date avec plusieurs accords antérieurs : l'écart est l'avenant
retiré par la source). Étage 5, règle `titre:v1` du relevé,
recalculée sur toute la base à chaque build, écart seul écrit ; table
`acco_avenants`, une ligne par avenant, avec la méthode du lien ou le motif
de son absence. Le lien est un indice lu dans le titre, pas un lien publié :
il n'entre pas dans `edges`.

| Issue | Avenants |
|---|---:|
| date citée, accord trouvé sous le même SIRET | 6 031 |
| date citée, même SIREN | 637 |
| date citée, plusieurs candidats départagés par le titre | 2 385 |
| date citée, plusieurs candidats non départagés | 515 |
| date citée antérieure au fonds (avant le 2017-09-01) | 10 823 |
| date citée introuvable | 2 195 |
| sans date ; aucun / un / plusieurs accords antérieurs | 3 224 / 3 312 / 31 896 |

**Jamais « en vigueur ».** La source ne publie ni état, ni dénonciation, ni
révision, ni lien de version. `juris.py accords` (module `juris/query/acco.py`,
contrat à part, `VERSION_SORTIES_ACCO` 1.0 : `pit` et `Lecture` ne changent
pas) rend, pour un SIRET ou un SIREN à une date, chaque accord signé au plus
tard ce jour-là avec « conclu le…, effet le…, fin annoncée le… (ou durée
indéterminée) ; statut actuel non déterminable », sa situation sur les seules
dates publiées (`effet_a_venir`, `dans_la_periode_annoncee`,
`fin_annoncee_passee`, ou `non_determinable` avec son motif), un décompte
obligatoire et des avertissements (couverture depuis 2017 et diffusion
différée : l'absence d'un accord ne prouve pas son inexistence ;
établissement de dépôt ; rétroactivité ; fin peut-être prorogée quand un
avenant rattaché est signé après elle). Réponse en 1,2 s environ :

| Requête | Accords de l'employeur | Signés après | Dans la période annoncée | Fin annoncée passée | Non déterminables |
|---|---:|---:|---:|---:|---:|
| SIRET 33483570900034 (LYNRED), au 2024-07-01 | 35 | 6 | 17 | 12 | 0 |
| SIREN 356000000 (La Poste), au 2026-12-07 | 3 295 | 0 | 366 | 2 770 | 159 (125 effet non daté, 17 date aberrante, 17 période inversée) |

Pour La Poste, 2 451 accords déclarent un IDCC que la base n'a pas (5516
pour 1 951, 9999 pour 499, un autre), et 843 n'en déclarent aucun :
l'avertissement le dit, la base ne le traduit pas.

**Coût.** `build --fond acco` : 3 min 47 s, 560 Mo de mémoire au plus. La
base passe de 3 409 215 488 à 4 165 824 512 octets : **+0,76 Go** (+22 %,
1,85 Ko par accord). L'estimation de DATA-09, 0,2 à 0,3 Go, était trop
basse : elle ne comptait ni la provenance de chaque nœud (456 octets, la
convention de la base) ni les index.

**Rien d'autre ne bouge**, comparé table par table (empreinte SHA-256 de
chaque table hors lignes ACCO, ordonnée par clé, avant et après) : les 13
tables et le schéma hors tables ACCO (624 662 nœuds, 631 316 événements de
journal, 2 999 071 arêtes, 156 789 renvois, 18 010 rattachements, 1 658
lignes de suppression, 48 archives, les six tables de l'index plein texte,
441 518 articles, qui n'indexe aucun accord) sont **identiques**. Second
rejeu : 0 archive, 0 ligne, l'étage 5 n'écrit rien (19,6 s) ; les 16
tables, ACCO comprises, et le schéma, identiques ligne à ligne.
Les étages KALI et LEGI ne voient pas les accords : `build --fond kali` puis
`build --fond legi`, sans `--force`, sur la base qui les a, écrivent **0
ligne** à tous leurs étages (chroniques, datation, renvois, rattachements,
index ; 5 min 11 s et 1 min 14 s), et les 16 tables restent identiques. La
référence `derived/juris.sqlite` garde son SHA-256 (`d2f2ff3a…`).

**Limites.**
- **ACCO n'est que dans `nuit.sqlite`.** La référence `derived/juris.sqlite`
  n'a pas changé ; la promouvoir est une décision de Reda (0028). Le serveur
  MCP et le skill ne servent pas ACCO ; l'articulation (DATA-11) dit
  toujours `niveau_entreprise: non_ingere`. *Levée le 20 décembre par
  ACCES-05, ci-dessous.*
- Le SIRET est celui du **dépôt** : un accord déposé par le siège n'est pas
  vu sous le SIRET d'un établissement (`--siren` les liste) ; un accord de
  groupe ou d'UES déposé sous un autre SIREN n'est pas vu du tout.
- Être dans la période annoncée n'est ni être en vigueur, ni s'appliquer à
  un salarié. La source ne dit pas si le jour de fin est compris : ce jour-là
  est rendu non déterminable.
- Les codes d'unité et de signataires restent bruts (DTD non lue).

```bash
B=$JURIS_DATA_ROOT/derived/agents/nuit.sqlite
# avant : empreintes hors ACCO (49 s, lecture seule)
.venv/bin/python -m juris.cookbook.stages.stage1_acco empreintes --db $B > avant.json
# ingestion (3 min 47 s), puis second rejeu : 0 ligne
.venv/bin/python scripts/juris.py --db $B build --fond acco
.venv/bin/python scripts/juris.py --db $B build --fond acco
# après : KALI et LEGI identiques ; idempotence sur toutes les tables (--tout)
.venv/bin/python -m juris.cookbook.stages.stage1_acco empreintes --db $B > apres.json
.venv/bin/python -m juris.cookbook.stages.stage1_acco comparer avant.json apres.json
.venv/bin/python -m juris.cookbook.stages.stage1_acco empreintes --tout --db $B > tout_1.json
# les étages KALI et LEGI, rejoués sans --force : 0 ligne, tables identiques
.venv/bin/python scripts/juris.py --db $B build --fond kali
.venv/bin/python scripts/juris.py --db $B build --fond legi
.venv/bin/python -m juris.cookbook.stages.stage1_acco empreintes --tout --db $B > tout_2.json
.venv/bin/python -m juris.cookbook.stages.stage1_acco comparer tout_1.json tout_2.json
# mesures, en lecture seule (11 s)
.venv/bin/python -m juris.cookbook.stages.stage1_acco mesurer --db $B
# accords d'un employeur à une date
.venv/bin/python scripts/juris.py --db $B accords --siret 33483570900034 --at 2024-07-01
.venv/bin/python scripts/juris.py --db $B accords --siren 356000000 --at 2026-12-07 --json
```

#### ACCO servi : référence promue, outil MCP, niveau entreprise de l'articulation (ACCES-05) — mesuré le 20 décembre 2026

Ce paragraphe lève la première limite ci-dessus. Trois changements, trois
décisions :

- **Référence promue** (0033) : `derived/juris.sqlite` porte ACCO
  (`be9f5447…`, 4,17 Go). Les rejeux d'ACCO, KALI et LEGI sans `--force`
  n'ont rien écrit. Hors ACCO, les tables sont identiques à celles de
  l'ancienne référence, gardée sous `juris_2026-12-07.sqlite`. Les bancs de
  l'articulation et fiscal, en condition (c), ne bougent pas.
- **Outil MCP `accords_entreprise`** (contrat des outils 1.3) : la réponse de
  `juris.py accords --json`, à l'octet, avec 20 accords par défaut. Le plus
  gros SIREN tient alors en 37 Ko, provenance comprise.
  - Une réponse ne dit jamais « en vigueur ».
  - `lire_article` et `historique_article` refusent un accord : la vigueur
    que `pit` tirerait de sa période d'effet n'est pas affirmée (0031).
- **Niveau entreprise** (0034) : avec `siret` ou `siren`, `articulation_a_date`
  rend dans `entreprise` les accords de l'employeur conclus à la date dont un
  thème déclaré est dans une table stricte pour la matière.
  - C'est un indice, sans texte.
  - Les accords non rapportés sont comptés : sans thème, « Autre » seul,
    autres thèmes.
  - Sans ACCO, la chaîne reste en 0.4 à l'octet ; avec, elle passe en 0.5.

Au 2024-07-01, pour le plus gros SIREN (356000000, 3 295 accords) :

| IDCC, matière | Retenus | Rapportés | Sans thème | « Autre » seul | Autres thèmes |
|---|---:|---:|---:|---:|---:|
| 1486, duree_du_travail | 3 014 | 1 582 | 151 | 243 | 1 038 |
| 3043, garanties_collectives | 3 014 | 18 | 151 | 243 | 2 602 |
| 1486, salaires_minima | 3 014 | 0 | 151 | 243 | 2 620 |

La table stricte ne donne aucun correspondant à salaires_minima : « évolution
des salaires » (041) n'est pas « salaires minima hiérarchiques ». La
réponse le dit par un avertissement plutôt que de rapporter 2 620 accords
par approximation. Sur ce SIREN, la chaîne prend 1,2 s de plus. Une seule
chaîne mesurée sur douze dépasse la borne du serveur à limite 10, et passe à
limite 5.

**Limites.**
- Le thème est déclaré par le déposant ; il ne dit pas ce que l'accord
  prévoit. 35,7 % des accords ont un thème de la table stricte, 3,3 %
  aucun, 12,5 % le seul « Autre ».
- L'IDCC que déclare l'accord ne filtre pas : il est rendu, et compté quand
  il diffère de celui de la chaîne. Pour le SIREN ci-dessus, aucun des 1 582
  accords rapportés sous 1486 ne déclare 1486.
- Le module `articulation.py` ignore ACCO. Le niveau entreprise est ajouté
  par `Lecture`, avec les deux phrases du module devenues fausses sur une
  base avec ACCO (limite du régime, portée).

```bash
# niveau entreprise, sur la référence promue
.venv/bin/python scripts/juris.py articulation chaine --at 2024-07-01 --idcc 1486 \
    --matiere duree_du_travail --siren 356000000 --json --court
# sorties d'une base sans ACCO : identiques à celles de HEAD avant ACCES-05
.venv/bin/python scripts/juris.py --db …/derived/juris_2026-12-07.sqlite articulation chaine \
    --at 2024-07-01 --idcc 1486 --matiere duree_du_travail --json
# banc de l'articulation, condition (c) : identique à l'octet, 0/50 qui tranche
.venv/bin/python scripts/banc.py banc_articulation run -c c --tag acces05-promue
```

## 3. Architecture

### 3.1 Principe

```
   Fonds DILA (immuables, datés)
   instantané global + flux de deltas quotidiens
                 │
                 ▼
   ÉTAGE 0   miroir local, registre SHA-256, idempotent        [déterministe]
                 │
                 ▼
   ÉTAGE 1   XML → nœuds + arêtes typées, provenance au fichier [déterministe]
                 │
                 ▼
   ÉTAGE 2   datation de l'opposabilité (grammaire, 99,9 %)     [déterministe]
                 │
                 ▼
   ÉTAGE 3   chroniques par composantes connexes des liens      [déterministe]
                 │
                 ▼
   ÉTAGE 4   résolution des renvois, normalisation ELI/ECLI     [déterministe]
                 │
                 ▼
   ÉTAGE 5   qualification en langue : obligations, seuils,      [LLM, cadré]
             délais, conditions — sur fragment déjà daté,
             déjà situé, déjà cité, avec span obligatoire
                 │
                 ▼
   REQUÊTE   filtres exacts (IDCC, date, extension, état)
             PUIS recherche lexicale/sémantique sur le reste
```

L'ordre est le propos. Le modèle n'arrive qu'à l'étage 5, et il ne choisit
jamais *quel* texte s'applique — seulement *ce que dit* un texte qu'on lui a
déjà désigné.

### 3.2 Le schéma porte les garanties

- `Validity` — intervalle semi-ouvert obligatoire ; sentinelle `2999-01-01`
  normalisée en `None` dès l'entrée. Laisser fuiter la sentinelle produit des
  comparaisons fausses mais silencieuses (« en vigueur jusqu'en 2999 »).
- `Scope` — **séparé** de `Validity`. En vigueur ≠ applicable. Confondre les
  deux est l'erreur la plus coûteuse du domaine, parce qu'elle produit une
  réponse qui a l'air sourcée. Depuis DATA-10 (schéma v1.1.0, décision
  0010) : la population par des **rattachements typés**, chacun avec son
  origine dans la source (`conteneur`, `texte_attache`, `brochure` qui n'est
  jamais un critère, `code`, `entreprise` réservé), le territoire par `geo`,
  et le **niveau** de la norme dans la pyramide (loi, règlement, accord
  interprofessionnel, accord professionnel, branche, entreprise).
- `Provenance` — archive + chemin + SHA-256 du fichier source. Toute
  assertion est rejouable deux ans plus tard.
- `anomalies` — les incohérences de la source suivent le nœud jusqu'à la
  restitution au lieu d'être tues ou corrigées en silence.
- `NormEdge.validity` — les arêtes aussi sont datées : « A renvoie à B »
  cesse d'être vrai après une réécriture.

### 3.3 Pourquoi SQLite comme réceptacle, et l'index vectoriel en second

Les questions qui comptent sont des filtres exacts — quel IDCC, quelle date,
quel état, étendu ou non. Une base relationnelle les pose sans erreur ; un
index vectoriel ne sait pas les poser. L'embedding vient après, sur un
ensemble déjà réduit aux normes applicables, et il est reconstructible.
L'inverse ne l'est pas.

### 3.4 Accès : lecture seule, plein texte après les filtres (ACCES-01)

Mesuré le 6 décembre 2026 sur une copie de la base du 2 décembre
(308 197 articles, dernière archive `KALI_20261130-213442`).

**Lecture seule** (décision 0007). Les commandes de lecture ouvrent la base
par l'URI `mode=ro`. Sur la base de référence, SHA-256 et date de
modification du fichier sont identiques avant et après chacune d'elles ;
SQLite ne touche que l'index des lecteurs (`-shm`). `--json` rend les
modèles de `juris/query/sorties.py`, décompte obligatoire.

**Index plein texte.** FTS5 sans contenu, colonnes `texte` et `titres`
(chemin et titre de l'article), accents et casse ignorés ; forme choisie sur
mesure (décision 0007). **250,6 Mo** sur le fonds (base : 1 639,5 →
1 899,0 Mo), construit en 39,6 s par `build` ou `juris.py index`, rejoué sans
changement en 1,6 s et sans écriture.

**Entonnoir.** La requête plein texte est un filtre de plus : elle restreint
l'ensemble désigné par IDCC, date et opposabilité, et le classement BM25
n'ordonne que ce qui reste. Sur huit requêtes de sujet :

| requête | IDCC | date | texte seul | sous l'IDCC | en vigueur à la date | opposables à toute la branche | non déterminables | hors convention |
|---|---|---|---:|---:|---:|---:|---:|---:|
| « période d'essai » | 1090 | 2019-03-14 | 5 283 | 50 | 13 | 4 | 5 | 90 |
| « indemnité de licenciement » | 1261 | 2019-03-14 | 6 477 | 25 | 7 | 0 | 6 | 99 |
| « prime d'ancienneté » | 2264 | 2019-03-14 | 7 821 | 15 | 12 | 4 | 6 | 85 |
| « travail de nuit » | 1979 | 2019-03-14 | 5 624 | 55 | 40 | 7 | 32 | 259 |
| « astreinte » | 16 | 2019-03-14 | 1 016 | 3 | 2 | 1 | 1 | 39 |
| « préavis » | 2120 | 2003-01-01 | 10 782 | 16 | 7 | 0 | 6 | 303 |
| « maintien de salaire » | 1261 | 2003-01-01 | 6 502 | 63 | 4 | 0 | 4 | 85 |
| « congés payés » | 3248 | 2026-12-01 | 10 095 | 44 | 43 | 28 | 14 | 464 |

Sous l'IDCC, le filtre de date retire de 2 % (métallurgie, convention de
2022) à 94 % (« maintien de salaire » en 2003) des rédactions qui répondent :
sans lui, une recherche rend surtout des rédactions remplacées ou futures.
L'opposabilité réduit encore, et les non déterminables pèsent autant que les
opposables (32 contre 7 pour « travail de nuit »). « Hors convention » compte
les articles d'accords sans IDCC en vigueur qui répondent aussi, que `--idcc`
ne voit pas (décision 0005). Depuis DATA-05 (§2.5), la réponse les situe :
sur ces huit requêtes, un seul accord lié par brochure répond (« astreinte »,
IDCC 16 : un accord national professionnel de 1991, un article) ; de 5 à 67
accords non situés répondent, selon la requête.

Coupe avant filtre, pour comparaison : parmi les **8 premières** rédactions
classées sans aucun filtre, **aucune**, pour aucune des huit requêtes, ne
relève de l'IDCC demandé. Limite : ces requêtes nomment un sujet, pas la
convention ; le RAG du banc, dont la requête nomme la convention, retrouve la
rédaction attendue dans 62 % des cas à k = 8 (§4 de
[`06`](06_banc_point_in_time.md)).

BM25 est calculé sur tout le fonds : il ordonne, il ne sélectionne pas.
Chaque ligne se reproduit en 0,1 à 0,6 s :

```bash
.venv/bin/python scripts/juris.py recherche "période d'essai" --at 2019-03-14 --idcc 1090 --require-extension
```

**Le skill, éprouvé** (`.claude/skills/juris/SKILL.md`). Essai sur 15
questions du banc v1 (S1 à S5,
dont 6 que la condition (c) manque), protocole joué à la main par la ligne de
commande : **13 justes**, contre 9 pour (c) sur les mêmes questions. Le gain
vient de la désignation (départager les chroniques par texte, section ou
titre) et des trous et intervalles inversés lus dans la chronique. Deux
échecs, consignés :

- **S1-014**, abstention à tort : la rédaction en vigueur a une devancière de
  même chronique, `REMPLACE`, sans date de fin et à intervalle inversé, que
  `pit` déclare de vigueur indéterminée. La vérité la close par sa
  remplaçante (règle R2 du banc) ; `pit` ne le fait pas, et le skill ne
  complète pas une date à sa place.
- **S3-004**, affirmation fausse héritée de la base : extension datée du
  texte parent (2022-11-04) alors que l'avenant qui a créé la rédaction
  n'est étendu que le 2024-06-01 (DATA-07). Indice visible dans la sortie :
  l'extension précède l'entrée en vigueur de la rédaction.

Par `claude -p` (Sonnet 5.5, effort `medium`, compte claude.ai, Bash limité
aux commandes de lecture), une invocation par question : 12 questions du
banc, 15 passages, et 2 questions libres. Toutes les réponses citent
l'intervalle et la provenance (archive et fichier ; le SHA-256 manque une
fois, pour deux rédactions qui encadrent un trou) et finissent sans conseil
juridique. Échecs et corrections, dans l'ordre :

| passage | constat | suite |
|---|---|---|
| 1 (6 questions) | 6 justes ; sorties de 82 Ko (50 rédactions) à 235 Ko (200), filtres `python -c` refusés | JSON compact et `--court` (40 Ko au lieu de 81 pour 50 rédactions), `lire` pour citer |
| 2 (8 questions) | 7 justes ; S3-004 faux comme la base ; S1-014 juste, mais par un jugement hors protocole (« je la tiens pour antérieure ») | règle ajoutée : une rédaction de même chronique indécidable rend l'issue non déterminable |
| 3 (S1-014) | non déterminable, comme (c) et le passage à la main | — |
| libre, sans date ni IDCC | aucune requête de fond, les trois informations demandées | — |
| libre, « période d'essai d'un cadre », IDCC 1090, non adhérent | en tête, la seule rédaction opposable ; l'article consolidé non déterminable relégué plus bas ; décompte du mode « vigueur » | deux règles ajoutées ; repassée : les deux issues en tête, décompte de l'opposabilité (4 / 4 / 5) |

Limite : 12 questions sur 200, et un seul modèle. Le banc de la chaîne en
langue naturelle reste à faire (EVAL-02).

**Serveur MCP (ACCES-02, décision [0009](decisions/0009-serveur-mcp-stdio-bibliotheque-standard.md)).**
Six outils (`norme_a_date`, `non_determinables`, `rechercher`,
`historique_article`, `lire_article`, `etat_de_la_base`), adaptateur mince
sur `Lecture`, sorties identiques à l'octet au `--json` de la CLI. Transport
stdio en bibliothèque standard : le paquet `mcp` ajoutait 23 dépendances et
759 ms jusqu'à `initialize`, contre 211 à 270 ms pour le serveur complet.
Claude Code ne lit plus un résultat d'outil au-delà d'environ 50 000
caractères (46 869 lus, 50 234 déposés dans un fichier, 53 624 refusés) :
le serveur borne à 48 000 et rend le décompte avec la façon de resserrer.
Sur les mêmes 12 questions du banc et 2 libres, à deux passages, `claude -p`
(Sonnet) par les outils et par la CLI donne la même issue et la même
rédaction 14 fois sur 14 ; justes 10 sur 12 de chaque côté (restent S1-014,
règle R2, et S3-004, corrigée depuis dans la base par DATA-07). Par les
outils : aucune commande refusée (12 à 15 par la CLI), 13 à 15 s par
question contre 17,5 à 18.

**Fenêtres consignées, lues à la date (ACCES-03, décision 0013).** L'étage 3
consigne trous et chevauchements entre rédactions consécutives d'une
chronique (DATA-06), l'étage 1 les bornes inversées ; `pit` en fait
désormais des non déterminables à toute date de leur fenêtre semi-ouverte :
`trou_dans_la_chronique` (hors vigueur, compté une fois par trou),
`chevauchement` (en vigueur, sorti des retenus dans les deux modes),
`validite_inversee` (entre la fin et le début donnés par la source).
Mesuré le 6 décembre 2026 sur une copie de la base rebâtie avec DATA-06
(`agents/ACCES-03.sqlite`, fonds KALI) :

| date | en vigueur | dans un chevauchement | trous | bornes inversées | chroniques à ≥ 2 rédactions en vigueur | dont sans chevauchement consigné | dont couple `VIGUEUR_ETEN` / `VIGUEUR_NON_ETEN` |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1990-01-01 | 31 182 | 769 (2,5 %) | 25 | 40 | 493 | 109 | 92 |
| 2003-01-01 | 57 027 | 744 (1,3 %) | 93 | 20 | 634 | 273 | 237 |
| 2010-01-01 | 91 983 | 435 (0,5 %) | 51 | 3 | 615 | 410 | 339 |
| 2019-03-14 | 142 921 | 136 (0,1 %) | 7 | 10 | 454 | 394 | 350 |
| 2026-12-06 | 192 459 | 0 | 0 | 0 | 380 | 380 | 350 |

Un chevauchement passe en non déterminable plutôt que de rester listé avec
un signalement : 174 des 2 220 paires ont leurs deux rédactions sous des clés
(IDCC, numéro) différentes (renumérotation), si bien que sous un numéro `pit`
en rendait une seule, sans rien dire ; 129 paires seulement ont le même
texte. Les rédactions restent rendues, avec leur motif et la voisine dans
`anomalies` : rien n'est caché, rien n'est affirmé. Sur le banc v1, 8 des 10
affirmations fausses de (c) disparaissent, sans qu'aucune réponse juste ne
devienne fausse (§5 de [`06`](06_banc_point_in_time.md)).

**Limite : les chevauchements à fin ouverte ne sont pas consignés.** L'étage
3 ignore une borne absente ; une rédaction en vigueur n'a pas de fin. Les
colonnes de droite comptent les chroniques qui ont pourtant plusieurs
rédactions en vigueur à la date : 380 aujourd'hui, dont 350 couples
`VIGUEUR_ETEN` / `VIGUEUR_NON_ETEN` de même début, toutes à fins ouvertes
(sans doute la version étendue et la version signée d'un article, à faire
lire par un juriste). `pit` les liste toutes deux ; la réponse typée
l'avertit (« plusieurs rédactions listées … de la même chronique »), et le
banc s'abstient. Autre limite, prudente : un trou consigné entre deux
rédactions consécutives peut être couvert par une troisième, non consécutive
(0 à 5 chroniques selon la date) ; la base s'abstient là où la vérité R2 du
banc désignerait la troisième.

**Règle R2 en option** (`--close-by-successor`, `clore_par_remplacante`).
La vérité du banc clôt une rédaction sortie de vigueur sans date de fin par
l'entrée en vigueur de la suivante de sa chronique. Confrontée à ce que la
source date (rédactions sorties de vigueur, avec fin, suivies d'une
rédaction de début postérieur) :

| état | paires | fin = début suivant | fin après (chevauchement que R2 masquerait) | fin avant (trou : R2 prudente) |
|---|---:|---:|---:|---:|
| `REMPLACE` | 20 946 | 89,2 % | 4,2 % | 6,6 % |
| `MODIFIE` | 5 710 | 92,6 % | 1,5 % | 5,8 % |
| `ABROGE` | 585 | 36,1 % | 57,4 % | 6,5 % |
| `PERIME` | 178 | 24,7 % | 71,9 % | 3,4 % |
| `DENONCE` | 45 | 15,6 % | 66,7 % | 17,8 % |

R2 ne vaut que pour `REMPLACE` et `MODIFIE` ; pour un article abrogé, périmé
ou dénoncé, la source date le plus souvent une fin postérieure au début de
la suivante. Portée : 908 rédactions sorties de vigueur sans fin, dont 217
`REMPLACE` ou `MODIFIE` suivies d'une autre (133 à bornes inversées) ; au
14 mars 2019, 183 des 861 vigueurs indéterminées de ce type seraient closes.
Avec 4,2 % de chevauchements masqués chez `REMPLACE`, l'inférence est moins
sûre que l'extension héritée (99,4 %, décision 0004), qui n'est pas non plus
appliquée par défaut : R2 reste une option. Sur le banc, elle corrige S1-014
et ne change rien d'autre ; les six questions « sortie de vigueur sans date
de fin » ont une suivante de même début, que R2 n'utilise pas.

Correction du compte rendu d'ACCES-01 ci-dessus : pour S1-014, la vérité ne
passe pas par R2 mais par sa règle des bornes inversées (après les deux
bornes, une rédaction que son état dit sortie de vigueur l'est). En
rejouant `Truth.covers_in` sur les 200 questions, la clôture par la suivante
ne décide d'**aucune**. Les deux lectures concordent sur S1-014 parce que
758 des 908 rédactions « sorties de vigueur sans date de fin » de la base
sont des bornes inversées dont l'étage 1 a neutralisé la fin : la source
donne une fin, antérieure au début. `pit` n'applique pas la règle des bornes
inversées après les deux bornes : elle tient pour close une rédaction dont
la seule date de fin est incohérente. Autre écart, dans l'autre sens :
16 rédactions `VIGUEUR_ETEN` à bornes inversées sont en vigueur pour `pit`
depuis leur début (état actuel, fin neutralisée), non déterminables pour la
vérité ; aucune question du tirage n'en relève.

**Historique : la chronique entière.** `historique` (`timeline`) lit les
écarts dans `anomalies` dès que la base les porte, voisine comprise même hors
de la vue. Recalculés sur la vue (IDCC, numéro) comme avant, ils comptaient
49 paires que l'étage 3 ne consigne pas (une rédaction renumérotée comble
l'écart : IDCC 1261, art. 1 et « 1er », 2005-01-14 → 2008-11-19) et en
manquaient 324 sur 3 598 ; triés sans identifiant, l'ordre de 179 chroniques
dépendait de l'ordre des lignes en base. `timeline` et `chronicle` trient
désormais par début puis identifiant, comme l'étage 3.

**Fonds.** Depuis que LEGI est dans la même base (DATA-08), `pit`,
`recherche` et `timeline` filtrent `fond = 'kali'` par défaut (`--fond`,
`tous` pour lever le filtre) : sans IDCC, le Code du travail ajoutait
10 982 articles en vigueur au 14 mars 2019 (mesure de DATA-08).

**Coût.** Sous un IDCC, inchangé (9 → 12 ms ; 4 → 4 ms sous IDCC et numéro).
Sur le fonds entier sans IDCC, 0,86 → 1,28 s au 1ᵉʳ janvier 2003 et
0,79 → 1,60 s au 14 mars 2019 en mode opposable : la qualification de chaque
ligne, plus le dédoublonnage des trous. Une base qui ne porte pas les
fenêtres de l'étage 3 (la base de référence au 6 décembre) rend les réponses
d'avant, et chaque réponse typée le dit (`base.fenetres_consignees`) ;
rejouer `build` (16 s sans `--force`) suffit.

```bash
.venv/bin/python -m juris.query.mesures_fenetres --db …/juris.sqlite   # les trois tableaux, 12 s
.venv/bin/python scripts/juris.py pit --at 2007-05-26 --idcc 1518 --num 5.4 --show-undetermined
```

## 4. Une méthode transférable

La méthode ne dépend pas du domaine, et c'est le point : elle se transpose
à tout domaine régulé, où il faut dire d'où vient chaque réponse.

| Principe | Dans Lexstrata |
|---|---|
| Étages idempotents, `--force` pour refaire | cookbooks sur les archives DILA |
| Déterministe d'abord, modèle en dernier | mesuré avant d'être décidé |
| Provenance au fragment, identifiant stable | `Provenance` + `TextSpan`, `node_id` préfixé |
| Codage dans les référentiels du domaine | alignement ELI / ECLI / EuroVoc, IDCC |
| Filtre déterministe avant tout appel coûteux | grammaire d'extension avant tout LLM |
| Journal d'état comme piste d'audit | `changelog` en ajout seul |
| Enjeu réglementaire | AI Act, annexe III ; secret professionnel |

## 5. Reproduire les mesures

Le fonds complet tient hors du dépôt (`JURIS_DATA_ROOT`, par défaut
`~/.local/share/lexstrata`) : 184 Mo d'archives, 1,6 Go de base.

```bash
cd lexstrata          # le dossier du dépôt cloné
.venv/bin/python scripts/juris.py sync  --fond kali --include-global --apply
.venv/bin/python scripts/juris.py build --fond kali
.venv/bin/python scripts/juris.py stats
```

La construction complète rejoue 517 292 fichiers XML dans l'ordre de
publication : 6 min 30 s pour un rejeu forcé de toutes les archives, mesuré
le 2 décembre 2026. Elle était annoncée à une heure ; l'ancienne propagation
de l'étage 2, dont le plan relisait les articles pour chaque texte, tournait
encore au bout de dix minutes sur le fonds complet et en était sans doute
l'essentiel, sans que l'ancienne durée ait été décomposée. `build` refuse de
rejouer une archive antérieure à la plus récente déjà en base : appliquer
l'instantané global après des deltas écraserait du récent par du plus
ancien. `--force` passe outre en rejouant tout dans l'ordre ; l'état final
est juste, mais le journal `changelog` reçoit deux événements par nœud
modifié dans un delta, réécrit par l'instantané puis rétabli (1 168
événements pour 584 nœuds au rejeu du 2 décembre).

```bash
.venv/bin/python scripts/juris.py measure
.venv/bin/python scripts/juris.py timeline --idcc 1261 --num 1
.venv/bin/python scripts/juris.py pit --at 2019-03-14 --idcc 1596 --require-extension
.venv/bin/python scripts/juris.py pit --at 2003-01-01 --idcc 1261 --num 1 --show-undetermined
```

`measure` sur les 308 197 articles est long (MinHash en pur `stdlib`) ;
`--limit` échantillonne pour une vérification rapide.

Sans archive nouvelle, `build` ne rejoue que les étages 2 et 3, en une
demi-minute ; la propagation rend sa calibration (§2.6). Les rédactions à
extension héritée se listent par :

```bash
.venv/bin/python scripts/juris.py pit --at 2019-03-14 --require-extension --include-inherited
```

Le créateur des rédactions (§2.6, DATA-07) demande un étage 1 rejoué
(`build --force`) ; chaque `build` rend ensuite sa couverture (clé
`createur` de l'étage 2). La comparaison avant/après du §2.6, entre deux
bases ouvertes en lecture seule, et l'audit contre la règle R4 sans écrire
dans le répertoire du banc :

```bash
.venv/bin/python -c "
from juris.cookbook.stages.stage2_extension import opposabilite_comparee
for at in ('2019-03-14', '2003-01-01'):
    print(opposabilite_comparee('<base avant>', '<base après>', at))"
.venv/bin/python -c "
from juris.eval.audit import audit_extension
from juris.eval.corpus_xml import connect
from juris.eval.truth import Truth
print(audit_extension(Truth(connect()), '<base>')['categories'])"
```

La couverture de la grammaire d'extension (§2.2) se mesure sur les libellés
bruts de l'instantané global, sans la base, en une demi-minute :

```bash
.venv/bin/python -c "
from juris.cookbook.stages.stage2_extension import coverage, libelles_archive
libs = libelles_archive('$JURIS_DATA_ROOT/raw/kali/Freemium_kali_global_20261108-140000.tar.gz')
print(len(libs), 'textes VIGUEUR_ETEN,', libs.count(''), 'sans libellé')
print(coverage([l for l in libs if l]))"
```

Les articles sans IDCC et les accords hors convention (§2.5, DATA-05) : la
répartition, la situation par brochure, le contrôle de l'ingestion contre
les conteneurs du miroir et ce que `pit` restitue à chaque date, en lecture
seule, en 40 secondes ; puis le cas témoin :

```bash
.venv/bin/python -m juris.cookbook.rattachement --db <base> 1990-01-01 2003-01-01 2019-03-14 2026-12-02
.venv/bin/python scripts/juris.py --db <base> pit --idcc 2120 --at 1990-01-01
```

Le résultat négatif du §2.6 sur les exclusions, sur tous les textes de
l'instantané global (un passage par état, quatre minutes) :

```bash
.venv/bin/python -c "
from juris.cookbook.stages.stage2_extension import libelles_archive, reserves
arc = '$JURIS_DATA_ROOT/raw/kali/Freemium_kali_global_20261108-140000.tar.gz'
etats = ('VIGUEUR_ETEN','VIGUEUR_NON_ETEN','VIGUEUR','ABROGE','PERIME','DENONCE','REMPLACE','MODIFIE')
print(reserves([l for e in etats for l in libelles_archive(arc, etat=e)]))"
```

Étape suivante désignée par la mesure (§2.5) : ingérer **LEGI** pour
résoudre les renvois inter-fonds, qui concernent 31,2 % des articles.
