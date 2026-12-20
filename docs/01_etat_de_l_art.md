# État de l'art — l'IA appliquée au droit, cadre européen et français

**Partie I — le paysage** : [1. Pourquoi ce domaine](#1-pourquoi-ce-domaine) ·
[2. Le marché](#2-le-marché) · [3. Recherche et évaluation](#3-recherche-et-évaluation) ·
[4. Standards](#4-standards-de-représentation) · [5. Cadre réglementaire](#5-cadre-réglementaire) ·
[6. Données ouvertes](#6-données-ouvertes-disponibles) · [7. Synthèse](#7-synthèse--où-est-la-place-libre)

**Partie II — l'angle d'attaque** : [8. Problématiques du domaine](#8-les-problématiques-du-domaine) ·
[9. Ce que personne ne traite](#9-ce-que-personne-ne-traite) ·
[10. Concurrents et positionnement](#10-concurrents-et-positionnement) —
dont [la couche MCP](#102-la-couche-daccès--serveurs-mcp-et-api-sur-les-données-publiques)
et [OpenLegi](#103-openlegi-en-particulier)

*Rédigé le 30 novembre 2026, §10.2–10.3 ajoutés le 1er décembre 2026. Les affirmations sont marquées ✅ (vérifiée
pendant la rédaction), 🟡 (source secondaire, à confirmer sur source
primaire) ou 🔵 (connaissance générale, non revérifiée ici).*

---

## 1. Pourquoi ce domaine

Le droit réunit trois propriétés qui en font un terrain d'épreuve inhabituel
pour les LLM, et c'est précisément ce qui le rend intéressant :

1. **La vérité y est datée.** Un article de loi n'est pas vrai ou faux, il
   est en vigueur sur un intervalle. La même question posée pour des faits
   de 2019 et de 2026 appelle deux textes différents.
2. **La vérité y est située.** Une norme s'applique à une population définie
   — une branche professionnelle, un ressort, une catégorie de salariés.
   Un texte parfaitement exact pour une convention collective est faux pour
   la voisine.
3. **Le coût de l'erreur est asymétrique.** Une réponse plausible et fausse,
   correctement formatée et accompagnée d'une citation inventée, est pire
   qu'une absence de réponse. La profession l'a appris publiquement avec
   l'affaire *Mata v. Avianca* (2023, S.D.N.Y.), où des citations fabriquées
   par un LLM ont valu des sanctions aux avocats qui les avaient reprises. 🔵

Les LLM sont excellents sur la langue juridique — registre, structure
argumentative, reformulation — et structurellement faibles sur ces trois
points, qui ne relèvent pas de la langue mais de la **tenue d'un référentiel**.

---

## 2. Le marché

### 2.1 France

| Acteur | Positionnement | Note |
|---|---|---|
| **Doctrine** | moteur de recherche juridique + IA générative | Offre d'acquisition par **RELX** (maison mère de LexisNexis) annoncée le 28 avril 2026, finalisée le 3 septembre 2026 ✅ (communiqué LexisNexis, relu le 2026-12-07) |
| **GenIA-L** (Lefebvre Dalloz) | IA intégrée au fonds éditorial | 2ᵉ en usage déclaré 🟡 |
| **Lexis+ avec Protégé** | ex-Lexis+ AI, renommé mai 2026 ; modèles Mistral annoncés pour l'offre française | 🟡 |
| **Harvey** | cabinets d'affaires, bureau parisien ouvert mai 2026 | 🟡 |
| **Ordalie**, **Jurisprudence.io**, divers | pure players français récents | 🟡 |

Enquête CNB/Viavoice 2025 (n≈3 023, réponses multiples), citée par plusieurs
comparatifs : Doctrine 30 %, GenIA-L 27 %, Lexis+ AI 13 %, Harvey 2 %. 🟡
*Chiffre à reprendre sur la publication CNB elle-même avant toute citation.*

**Lecture.** Le marché se consolide autour des éditeurs historiques, qui
possèdent le fonds documentaire. L'avantage défendable n'est pas le modèle —
tout le monde appelle les mêmes — mais **le corpus et sa structuration**.
C'est exactement l'hypothèse de travail de ce projet.

### 2.2 Europe

Luminance, Robin AI (contrats), Jus Mundi (arbitrage international), Legora,
plus les offres des éditeurs paneuropéens (Wolters Kluwer, Thomson Reuters).
La tendance 2026 : partenariats avec des modèles européens (Mistral) pour
répondre à la demande de souveraineté et de secret professionnel. 🟡

### 2.3 Secteur public français

- **Judilibre** (Cour de cassation) : API publique via PISTE, gratuite après
  inscription ✅. ~480 000 décisions en 2021 ; un rapport de mission 2025
  évoque plus de 1,3 million de décisions tous niveaux confondus 🟡.
- **Open data de la jurisprudence** : calendrier décalé à plusieurs
  reprises ; les conseils de prud'hommes sont passés du 30 juin 2023 au
  30 septembre 2025 puis au 30 septembre 2026 🟡.
- **DataJust** : référentiel d'indemnisation par apprentissage automatique,
  décret n° 2020-356, **abandonné en 2022** avant tout déploiement. 🔵
  Précédent utile : l'échec n'était pas technique mais d'acceptabilité et de
  qualité de données.

---

## 3. Recherche et évaluation

### 3.1 Ce que mesurent les benchmarks existants

| Jeu | Portée | Intérêt / limite |
|---|---|---|
| **LegalBench** | raisonnement juridique, common law, EN | référence de fait ; très anglo-saxon 🔵 |
| **LexGLUE** | classification/NLU juridique EN | antérieur aux LLM génératifs 🔵 |
| **CUAD** | extraction de clauses contractuelles EN | tâche bien posée, domaine étroit 🔵 |
| **BSARD** | recherche d'articles statutaires, droit belge **FR** | rare ressource francophone 🔵 |
| **LLeQA** | questions-réponses longues sur le droit belge, **FR**, annoté par des experts | 🟡 |
| **LegalBench-RAG** | précision de la *récupération* sur questions contractuelles | sépare enfin récupération et génération 🟡 |
| **ClaimRAG-LAW** | RAG évalué **affirmation par affirmation**, FR + EN | granularité la plus proche d'un usage réel 🟡 |
| Benchmark « misgrounding temporel », droit fiscal **français**, corpus versionné | mesure l'erreur de version | 🟡 — le plus proche du problème traité ici |

### 3.2 Le résultat qui structure le domaine

L'étude de Stanford (RegLab / HAI, Magesh *et al.*, 2024) sur les outils
commerciaux de recherche juridique — Lexis+ AI, Westlaw AI-Assisted Research
— conclut que ces systèmes, pourtant adossés à un RAG propriétaire,
hallucinent dans une proportion élevée des cas (ordre de 17 à 33 % selon
l'outil et la définition retenue). 🔵

Ce que cela dit : **le RAG ne suffit pas**. Récupérer un passage pertinent
n'empêche ni de le mal dater, ni de l'attribuer au mauvais champ
d'application, ni d'en tirer une conclusion non soutenue par le texte. D'où
le déplacement visible dans la littérature 2026 : de « le modèle a-t-il
halluciné ? » vers « l'affirmation est-elle **garantie** par la source
citée ? » (*legal warrant*). 🟡

### 3.3 Angle mort

Les benchmarks francophones existants portent surtout sur la **loi
nationale** et sur des questions-réponses. Très peu portent sur :

- la résolution **à une date donnée** (hors le benchmark fiscal précité) ;
- le **champ d'application** (quelle convention, quel ressort, étendu ou non) ;
- le **droit conventionnel** (conventions collectives), pourtant la source
  quotidienne du droit du travail pour ~15 millions de salariés. 🔵

C'est l'espace que ce projet occupe.

---

## 4. Standards de représentation

Le domaine dispose d'une pile normative mûre, peu exploitée par les offres IA :

- **ELI** (European Legislation Identifier) — identifiants et métadonnées de
  la législation ; **gère la version datée par composant d'URI** ✅.
- **ECLI** (European Case Law Identifier) — identifiants de jurisprudence ✅.
- **Akoma Ntoso / LegalDocML** — vocabulaire XML de structure ; standard
  OASIS depuis 2018 ✅. Attributs `date`, `start`, `end` pour la période
  d'application ✅. Limite documentée : les états « à une date » sont
  matérialisés comme documents consolidés séparés, ce qui laisse
  l'historique **par composant** implicite ✅.
- **LegalRuleML** — modélisation des normes ; logique défaisable temporelle ✅.
- **EuroVoc** — thésaurus multilingue, disponible en RDF ✅.
- Travaux récents sur la modélisation **diachronique** des normes (approche
  LRMoo, événementielle, au niveau du composant) : exactement le problème que
  pose un article modifié par avenants successifs. 🟡

**Conséquence pour le projet** : ne rien réinventer sur l'identification et
la structure. Aligner les identifiants sur ELI/ECLI, emprunter à Akoma Ntoso
sa granularité temporelle — et combler le point faible signalé par la
littérature : rendre l'historique **explicite au niveau de l'article**, pas
seulement au niveau du document consolidé.

---

## 5. Cadre réglementaire

### 5.1 Règlement (UE) 2024/1689 — AI Act

- Les systèmes d'IA destinés aux autorités judiciaires pour la recherche et
  l'interprétation des faits et du droit relèvent de l'**Annexe III**
  (haut risque). 🔵
- Le **Digital Omnibus on AI**, règlement (UE) 2026/1744, entré en vigueur le
  27 juillet 2026, reporte l'application des obligations Annexe III du
  2 août 2026 au **2 décembre 2027** 🟡 ; Annexe I (produits réglementés)
  au 2 août 2028 🟡.
- **Non reportés** : interdictions de l'article 5 (février 2025) et
  obligations GPAI (août 2025) 🟡. Les sources consultées se contredisent sur
  l'article 50 (transparence) — à trancher sur le JOUE. 🟡

**Ce que cela change pour un projet comme celui-ci.** Un outil destiné aux
juridictions serait haut risque ; un outil destiné à un professionnel ou à
une direction juridique ne l'est en principe pas. Mais les obligations
Annexe III — documentation technique, gestion des risques, traçabilité,
qualité des données, contrôle humain — décrivent assez exactement ce qu'il
faut construire **de toute façon** pour que le produit soit fiable. Les
traiter comme architecture plutôt que comme conformité tardive est le
choix retenu ici, et c'est aussi le seul transférable d'un domaine régulé
à un autre.

### 5.2 Spécificités françaises

- **Article 33 de la loi n° 2019-222 du 23 mars 2019** : interdiction, sous
  peine pénale, de réutiliser les données d'identité des magistrats et
  greffiers pour évaluer, analyser, comparer ou prédire leurs pratiques
  professionnelles. 🔵 La « justice prédictive » au sens américain est donc
  illégale en France — contrainte structurante, souvent ignorée des
  comparatifs.
- **Secret professionnel de l'avocat** : tout traitement par un tiers de
  pièces couvertes par le secret est un sujet en soi ; c'est le ressort du
  discours sur la souveraineté et l'hébergement. 🔵
- **Charte éthique européenne de la CEPEJ** (déc. 2018) sur l'usage de l'IA
  dans les systèmes judiciaires : cinq principes, dont la maîtrise par
  l'utilisateur et la transparence des méthodes. 🔵
- **RGPD** : les décisions de justice en open data sont pseudonymisées ; la
  réidentification est un risque juridique propre au domaine. 🔵

---

## 6. Données ouvertes disponibles

Vérifié en direct le 30 novembre 2026 sur `echanges.dila.gouv.fr/OPENDATA/`
(HTTP 200) ✅ — détail chiffré dans [`03_sources_donnees.md`](03_sources_donnees.md).

Fonds présents : `LEGI` (codes et textes consolidés), `KALI` (conventions
collectives), `JORF`, `CASS`, `CAPP`, `JADE`, `CNIL`, `CONSTIT`, `BOCC`,
`CIRCULAIRES`, `DOLE`, `BODACC`, `BALO`, `BOAMP`, … ✅

Deux voies d'accès, documentées par la DILA : **API** via le portail PISTE
(gratuite, inscription, quotas) et **fichiers XML** sur le serveur
d'échanges, présenté comme l'alternative pour la récupération en masse ✅.
Licence Ouverte 2.0 (Etalab), réutilisation commerciale permise ✅.

Au niveau européen : EUR-Lex et son point d'accès Cellar (SPARQL, RDF),
identifiants ELI/ECLI, thésaurus EuroVoc. 🔵

---

## 7. Synthèse : où est la place libre

| Ce que fait le marché | Ce qui reste mal traité |
|---|---|
| Recherche sémantique sur fonds propriétaire | Résolution **à une date donnée** |
| Résumé et rédaction assistée | **Champ d'application** (branche, extension, ressort) |
| Citation de la source | **Garantie** de la source : l'affirmation est-elle soutenue par le passage cité ? |
| Mise à jour du fonds | **Traçabilité du changement** : qu'est-ce qui a bougé, quand, et qu'est-ce que ça invalide |
| Conformité AI Act envisagée comme couche | Conformité comme **propriété du schéma de données** |

Le projet se place sur les quatre dernières lignes, sur un corpus où elles
sont toutes simultanément nécessaires : le **droit conventionnel français**
(conventions collectives, fonds KALI), articulé au Code du travail (LEGI).

---

## Sources

Marché et legaltech :
[Artificial Lawyer — consolidation 2026](https://www.artificiallawyer.com/2026/08/05/is-this-the-great-legal-tech-consolidation/) ·
[RELX / Doctrine](https://finance.yahoo.com/sectors/technology/articles/relx-group-enters-agreement-acquire-122000514.html) ·
[AlphaDeep — outils IA des avocats français 2026](https://www.alphadeep.fr/en/ai-tools-french-lawyers-2026) ·
[Comparatif Zevra](https://zevra.tech/en/blog/comparatif-ia-juridiques)

Recherche :
[ClaimRAG-LAW](https://arxiv.org/pdf/2605.21071) ·
[How Much Do Legal RAG Systems Still Hallucinate?](https://arxiv.org/pdf/2608.14210) ·
[Temporal Misgrounding in Legal RAG — droit fiscal français](https://arxiv.org/pdf/2608.09393) ·
[Legal LLM Hallucination as Failure of Legal Warrant](https://arxiv.org/pdf/2609.17546) ·
[A Grammar of French Civil Cassation](https://arxiv.org/pdf/2610.31116) ·
[BenGER (droit allemand)](https://arxiv.org/pdf/2605.28183)

Standards :
[ELI ↔ Akoma Ntoso, interopérabilité sémantique (ACM)](https://dl.acm.org/doi/fullHtml/10.1145/3614321.3614327) ·
[The linked legal data landscape (AI & Law)](https://link.springer.com/article/10.1007/s10506-021-09282-8) ·
[Modélisation diachronique des normes (LRMoo)](https://arxiv.org/pdf/2506.07853) ·
[Knowledge Graphs for Analyzing and Searching Legal Data (thèse Filtz)](https://aic.ai.wu.ac.at/~polleres/supervised_theses/Erwin_Filtz_PhD_2021.pdf)

Données et accès :
[Open data et API — Légifrance](https://www.legifrance.gouv.fr/contenu/pied-de-page/open-data-et-api) ·
[DILA — open data et API](https://www.dila.gouv.fr/home/open-data-et-api) ·
[API Légifrance sur data.gouv.fr](https://www.data.gouv.fr/dataservices/legifrance) ·
[API Judilibre](https://www.data.gouv.fr/dataservices/api-judilibre) ·
[CGU open data PISTE (V8)](https://piste.gouv.fr/images/cgu/CGU_open_data_V8.pdf) ·
[Ordre des avocats de Paris — où en est l'open data de la jurisprudence](https://www.avocatparis.org/actualites/ou-en-est-lopen-data-de-la-jurisprudence)

AI Act :
[Digital Omnibus — report Annexe III](https://www.aiacto.eu/en/blog/digital-omnibus-ai-act-report-2027) ·
[Calendrier AI Act 2026-2027](https://alicelabs.ai/en/insights/eu-ai-act-timeline-2026) ·
[CSA — high-risk deadline deferred, not cancelled](https://labs.cloudsecurityalliance.org/research/csa-research-note-eu-ai-act-high-risk-deadline-omnibus-20260/)

---
---

# Partie II — Problématiques, trous, concurrence

*Ajoutée le 30 novembre 2026, à la demande explicite d'un cadrage
concurrentiel. Même convention de marquage : ✅ vérifiée pendant la
rédaction, 🟡 source secondaire, 🔵 connaissance générale.*

## 8. Les problématiques du domaine

Sept difficultés, classées par ce qu'elles coûtent quand on les ignore.
Pour chacune : ce qu'elle est, pourquoi un LLM la traite mal, et où en est
l'état de l'art.

### 8.1 Temporalité — « quelle rédaction, à quelle date »

Un article n'est pas vrai, il est en vigueur sur un intervalle. Un litige
porte sur des faits datés ; la réponse doit l'être aussi.

*Pourquoi le LLM échoue.* Les rédactions successives d'un article sont
quasi identiques : elles se ressemblent davantage entre elles qu'elles ne
ressemblent à la question. Un index vectoriel les voit interchangeables et
en renvoie une — souvent la plus récente, parce que c'est elle qui domine
les données d'entraînement. Le poids des paramètres favorise structurellement
le présent.

*État de l'art.* Akoma Ntoso porte des attributs `date`/`start`/`end` ✅,
ELI gère la version par composant d'URI ✅, mais la littérature relève que
les états « à une date » sont matérialisés comme documents consolidés
séparés, l'historique par composant restant implicite ✅. Un seul benchmark
identifié mesure explicitement l'erreur de version, sur le droit fiscal
français 🟡.

### 8.2 Opposabilité — « applicable à qui »

En vigueur ≠ applicable. Un accord de branche non étendu n'oblige que les
employeurs adhérents d'une organisation signataire ; l'arrêté d'extension
le rend opposable à toute la branche.

*Pourquoi le LLM échoue.* Rien dans le texte de l'article ne dit à qui il
s'applique. L'information est une **métadonnée externe**, portée par un acte
distinct (un arrêté publié au JO). Aucun modèle de langue, si bon soit-il,
ne peut la déduire de la formulation.

*État de l'art.* Non traité, à notre connaissance, par les offres du
marché : les comparatifs recensent la recherche, le résumé et la rédaction,
jamais la qualification du champ d'application 🟡.

### 8.3 Hiérarchie des normes et principe de faveur

Règlement UE > loi > décret > arrêté ; et en droit du travail, un jeu
particulier : ordre public absolu, champ de la négociation, dispositions
supplétives. Depuis les ordonnances de 2017, la primauté de l'accord
d'entreprise est devenue la règle dans de larges domaines, avec des blocs
réservés à la branche. 🔵

*Pourquoi le LLM échoue.* C'est un calcul de priorité entre sources, pas
une question de sens. Le modèle produit une synthèse pondérée par la
fréquence des formulations, là où le droit demande une règle de conflit
appliquée dans l'ordre.

*État de l'art.* LegalRuleML modélise les normes et la défaisabilité
temporelle ✅ ; les implémentations restent académiques. Côté terrain, le
**Code du travail numérique** encode des règles en `publicodes` ✅ — mais
convention par convention, à la main : **47 conventions modélisées** sur
environ 700 au 30 novembre 2026 ✅.

### 8.4 Renvois et incomplétude du texte

« Dans les conditions prévues à l'article L. 1234-5 » : le texte récupéré
est syntaxiquement complet et juridiquement incomplet.

*Pourquoi le LLM échoue.* Il comble le renvoi avec ce qu'il croit savoir du
contenu de la cible, au lieu d'aller le chercher. C'est le mécanisme
d'hallucination le plus discret, parce que la phrase produite reste
plausible.

*État de l'art.* La résolution de citations est un objet d'étude ancien en
common law 🔵 ; peu d'outils publics la font sur le droit conventionnel
français. Dans ce projet, le taux de renvois non résolus est un indicateur
de qualité suivi, pas un détail d'implémentation.

### 8.5 Hallucination et garantie

L'affaire *Mata v. Avianca* (2023) a rendu le risque public 🔵. L'étude de
Stanford RegLab (Magesh *et al.*, 2024) a montré que les outils commerciaux
adossés à un RAG propriétaire hallucinent encore dans une proportion élevée
(ordre de 17 à 33 %) 🔵.

*Déplacement en cours.* La littérature 2026 passe de « le modèle
a-t-il halluciné ? » à « l'affirmation est-elle **garantie** par le passage
cité ? » (*legal warrant*) 🟡, et de l'évaluation par réponse à l'évaluation
**par affirmation** (ClaimRAG-LAW, FR + EN) 🟡. C'est le bon niveau : une
réponse de dix lignes peut être exacte sur neuf et fausse sur la dixième,
qui est celle qui engage.

### 8.6 Provenance et auditabilité

Une citation d'article n'est pas une preuve de provenance. Il faut pouvoir
dire : ce fragment vient de ce fichier, de cette archive, à cet empreinte,
et voici ce qui a changé depuis.

*Pourquoi c'est structurant.* Les obligations Annexe III de l'AI Act
— documentation technique, traçabilité, qualité des données, contrôle
humain 🔵 — ne se rattrapent pas par une couche de conformité. Elles se
décident dans le schéma de données.

### 8.7 Contraintes françaises propres

- **Article 33 de la loi n° 2019-222** : interdiction pénalement sanctionnée
  de réutiliser les données d'identité des magistrats pour évaluer, comparer
  ou prédire leurs pratiques 🔵. La « justice prédictive » américaine est
  illégale ici.
- **Secret professionnel de l'avocat** : contrainte d'hébergement et de
  traitement, moteur du discours de souveraineté 🔵.
- **Pseudonymisation** des décisions en open data, et risque de
  réidentification 🔵.
- **Précédent DataJust** : référentiel d'indemnisation par apprentissage,
  abandonné en 2022 avant déploiement 🔵. L'échec portait sur
  l'acceptabilité et la qualité des données, pas sur le modèle.

## 9. Ce que personne ne traite

Croisement de ce qui précède avec l'offre réelle. Quatre trous, du plus
franc au plus discutable.

### 9.1 La requête datée et située n'existe pas comme primitive

Aucune offre recensée n'expose « à la date *D*, pour la branche *X*, pour un
employeur non adhérent ». On peut chercher un texte, le résumer, le
comparer — pas le **qualifier** pour un cas. Les trois contraintes sont
pourtant déterministes et bon marché à vérifier.

*Pourquoi ça reste libre.* Ça n'est pas un problème de modèle, donc ça
n'intéresse ni les laboratoires ni les démonstrations commerciales. C'est un
problème d'ingénierie de référentiel : peu spectaculaire, et exactement ce
qui décide de la justesse.

### 9.2 Le droit conventionnel est sous-traité par la recherche

Les benchmarks francophones portent sur la loi nationale et le format
question-réponse (BSARD, LLeQA — droit belge) 🔵🟡. Le droit conventionnel,
source quotidienne du droit du travail pour une quinzaine de millions de
salariés 🔵, n'a **aucun benchmark public identifié**. C'est pourtant là que
les trois difficultés — temps, champ d'application, hiérarchie — sont
simultanément présentes.

Le projet en a construit un premier, interne et non publié, le 2 décembre
2026 : 200 questions datées et situées, avec une vérité tirée directement des
XML de la DILA et vérifiée par sondage sur Légifrance
([`06`](06_banc_point_in_time.md)).

### 9.3 Les outils publics s'arrêtent où commence l'échelle

Le Code du travail numérique encode finement des règles en `publicodes`,
mais convention par convention : 47 dossiers d'IDCC dans
`src/modeles/conventions`, et ce sont des **calculs** (indemnité de
licenciement par tranches d'ancienneté, plafonds) plutôt que des textes ✅.
Le projet est bien vivant — dernier commit le 27 novembre 2026, release
4.254.0 le 25 novembre ✅ — la limite n'est donc pas l'abandon mais le coût
unitaire de l'encodage manuel. Les projets de versionnement git du droit
français (Archéo Lex et successeurs) ont la bonne intuition temporelle mais
sont **non maintenus** ✅ et couvrent les codes, pas les conventions.

*Le trou.* Entre « tout à la main, très juste, peu couvrant » et « tout
automatique, très couvrant, peu juste », il n'y a rien. Une base structurée
automatiquement **et** auditable, qui dit ce qu'elle ignore, occupe cet
espace.

### 9.4 La mesure de qualité du corpus n'est pas un livrable

Les offres communiquent sur la couverture (« 311 conventions », « mise à
jour quotidienne ») 🟡, jamais sur les défauts : renvois non résolus,
chroniques trouées, incohérences de la source, métadonnées manquantes.
Or un utilisateur ne peut calibrer sa confiance qu'avec ces chiffres.

*Réserve honnête.* C'est un trou réel mais peu vendable : personne n'achète
une liste de défauts. Il devient un argument lorsqu'il est présenté comme
contrôle qualité — et il le devient pour de bon avec l'AI Act, dont les
exigences de qualité des données le rendent exigible 🔵.

## 10. Concurrents et positionnement

### 10.1 Tableau comparatif

| Acteur | Nature | Sources | Ce qu'il fait bien | Limite au regard de §8 | Position de Lexstrata |
|---|---|---|---|---|---|
| **Doctrine** (RELX/LexisNexis ✅🟡) | commercial FR | jurisprudence, codes, actes | recherche et couverture jurisprudentielle | pas de requête datée/située exposée 🟡 | complémentaire : en amont, le référentiel daté |
| **GenIA-L** (Lefebvre Dalloz) | commercial FR | fonds éditorial propriétaire | qualité doctrinale | fonds fermé, non auditable 🟡 | ouvert, reproductible, sourcé |
| **Lexis+ avec Protégé** | commercial FR/intl | fonds LexisNexis | intégration workflow | hallucination mesurée sur la gamme 🔵 | garantie au span, pas à la réponse |
| **Harvey** | commercial intl | documents du cabinet | rédaction, diligence | centré cabinet, pas référentiel public 🟡 | aval possible, pas concurrent direct |
| **vLex Vincent** | commercial intl | 100+ juridictions (chiffres divergents 🟡) | couverture internationale | profondeur FR conventionnelle non démontrée 🟡 | spécialisation verticale |
| **CoCounsel** (Thomson Reuters) | commercial intl | Westlaw | recherche adossée au fonds | périmètre US/UK 🟡 | droit français conventionnel |
| **Legora, Luminance, Robin AI** | commercial intl | contrats clients | revue contractuelle en volume | objet différent (contrat ≠ norme) 🟡 | pas concurrents |
| **Éditions Tissot** | éditeur FR | 311 conventions, màj quotidienne 🟡 | fraîcheur, indexation thématique | consultation humaine, pas base interrogeable | API et structure plutôt que lecture |
| **LégiSocial** | éditeur FR | conventions + IA conversationnelle 🟡 | réponses citées, veille éditoriale | citation ≠ garantie ; datation non exposée 🟡 | le plus proche fonctionnellement — se distingue par le *point-in-time* et l'opposabilité |
| **Code du travail numérique** (SocialGouv) | public, Apache-2.0 ✅, actif (nov. 2026) ✅ | KALI + LEGI ✅ | règles `publicodes` justes et lisibles ; calculs d'indemnités ✅ | 47 IDCC modélisés sur ~700 ✅ ; des calculs, pas des textes | automatique et exhaustif sur le texte ; **complémentaire, pas rival** |
| **Archéo Lex / legalize-fr** | libre FR | LEGI | bonne intuition : versionner le droit sous git ✅ | non maintenu depuis 2019 ✅ ; codes seulement | même intuition, portée aux conventions, avec opposabilité |
| **pyLegifrance** | libre FR | API Légifrance 🟡 | accès programmatique | client d'API, pas base de connaissance | construit la base au-dessus |
| **SaulLM / Equall** | modèle ouvert (MIT ✅) | 30 Md tokens juridiques ✅ | modèle spécialisé, bon sur LegalBench ✅ | corpus anglophone ✅ ; checkpoints figés depuis 2024 🟡 | orthogonal : un modèle, pas un référentiel — utilisable à l'étage 5 |
| **LegalBench / LexGLUE / BSARD / LLeQA** | académique | variés | évaluation standardisée | rien sur la date ni l'opposabilité 🔵🟡 | le banc manquant est à construire |

### 10.2 La couche d'accès : serveurs MCP et API sur les données publiques

Famille apparue en 2025-2026, absente des panoramas classiques : des
serveurs **MCP** qui branchent un LLM sur Légifrance ou sur les dumps DILA.
C'est le voisinage technique immédiat de Lexstrata. Le critère qui
les sépare n'est ni la couverture ni le nombre d'outils, mais une seule
question : **reconstruisent-ils l'historique des versions, ou interrogent-ils
l'état du jour ?**

| Acteur | Licence / modèle | Accès aux données | Temporalité | KALI / extension | Limite au regard de §8 | Position de Lexstrata |
|---|---|---|---|---|---|---|
| **OpenLegi** (Normatic) | propriétaire 🟡 ; gratuit en clés partagées, offres payantes ✅ | PISTE en direct, « n'héberge aucune copie » ✅ — **sauf KALI et EUR-Lex**, normalisés en base propre, BM25 + sémantique ✅ | FR : *« Versions historiques / droit transitoire ❌ Non accessible »*, « versions antérieures à 2016 inaccessibles » ✅. UE : versions datées et diff ✅ | 7 outils KALI ; filtres `idcc`, `en_vigueur`, `etendu` ✅ ; prévient que état ≠ extension ≠ date d'effet ✅ | la date d'extension n'est pas exposée ; pas de *point-in-time* FR ; fonds non auditable | **le plus proche sur KALI** — se distingue par la rédaction datée et la date d'extension reconstruite |
| **droit-francais-skill** (Studjoow) | code MIT ✅ ; hébergé 4,99–19 €/mois ✅ | dumps DILA → SQLite, incréments nocturnes ✅ ; 30–33 Go ✅ | **oui** : « toutes les versions datées de chaque article », `lire_article` prend une date ✅ | KALI par IDCC ✅ ; extension non documentée 🟡 | couverture large mais extension et chronique non traitées ; CAPP arrêté fin 2023 ✅ | **le rival réel sur la temporalité** — se distingue par l'opposabilité et la chronique reconstruite |
| **muchiny/mcp-legifrance** | Apache-2.0 ✅ ; très actif (872 commits, nov. 2026) ✅ | PISTE en direct ; index `tantivy` LEGI optionnel (3,6 Go) 🟡 | **déléguée** : `fr_get_act`, `fr_resolve` à une date, `fr_diff_article` entre deux dates ✅ — mais c'est Légifrance qui date, pas lui | KALI comme fonds de recherche ✅ | aucun historique local ; dépend d'un quota tiers | base locale rejouable vs appel en direct |
| **mcp-fr-legal** (MateMatic) | MIT ✅ | instantané SQLite FTS5, 303 Mo ✅, hors ligne, sans clé ✅ | **non** : état de l'instantané ; `staleness_advisory` au-delà de 365 j ✅ | aucun ✅ | codes et lois seulement ; pas de date | même rigueur (échec fermé), portée aux conventions et au temps |
| **French-law-mcp** (Ansvar) | Apache-2.0 ✅ | SQLite 335 Mo ✅ ; 193 793 dispositions ✅ | **non** : « versions historiques » en feuille de route, non cochée ✅ | aucun ✅ | pas de KALI, pas d'historique ; dernier commit avr. 2026 ✅ | le trou qu'ils annoncent est notre objet |
| **droit-francais-mcp** (jmtanguy) | MIT ✅ ; 39 étoiles ✅ | PISTE en direct ✅ | **non** : seulement des filtres de recherche `date_debut`/`date_fin` ✅ | KALI comme fonds ✅ | dernier commit nov. 2025 ✅ (> 1 an) | filtre de recherche ≠ rédaction applicable |
| **Ktulu-Analog/mcp-legifrance** | AGPL-3.0 ; **archivé** 🟡 | PISTE ; 62 outils 🟡 | non documentée 🟡 | — | abandonné par son auteur 🟡 | — |
| **JusticeLibre** | MIT 🟡 | bulks DILA + Judilibre, sans clé 🟡 | non documentée 🟡 | — 🟡 | non vérifié en source primaire 🟡 | à réexaminer |
| **mcp-server-legifrance** (pylegifrance) | MIT 🟡 | passerelle `lab.dassignies.law`, 10 req/s, sans cache 🟡 | non documentée 🟡 | — 🟡 | « expérimental » selon ses auteurs 🟡 | — |

### 10.3 OpenLegi en particulier

**Ce que c'est.** Un serveur MCP — endpoints `mcp.openlegi.fr/legifrance`,
`/rne`, `/bofip`, `/bodacc`, `/eurlex` — édité par **Normatic** ✅, que le
seul comparatif indépendant trouvé attribue à Raphaël d'Assignies, avocat 🟡
(cohérent : son blog annonce le serveur). Il annonce **15 sources**, **75 codes**
(73 dans sa propre FAQ — incohérence ✅) et **2,5 M+ décisions** ✅. Une API
REST est annoncée comme « en préparation » et explicitement commerciale ✅.
Aucune licence ni dépôt dans sa documentation ✅ ; l'organisation GitHub
`legalmcp` n'a aucun dépôt public ✅.

**L'architecture est le point intéressant.** Pour Légifrance, OpenLegi est
une passerelle : *« chaque requête part vers la source »*, rien n'est
stocké ✅. Mais pour **KALI et EUR-Lex**, ils font exactement le geste de ce
projet — *« le moteur télécharge les archives DILA, les normalise, les
conserve dans sa propre base, indexe les articles »* ✅. Le recoupement avec
Lexstrata est donc réel, et circonscrit à un fonds : les conventions
collectives.

**Et c'est là que l'écart est net.** Leur propre tableau de périmètre
classe les *« versions historiques / droit transitoire »* en **❌ non
accessible**, avec la mention « versions antérieures à 2016 inaccessibles » ✅.
Ils formulent le principe sans détour : *« Ils le sont exactement autant que
Légifrance, ni plus ni moins »* ✅. Ils savent pourtant faire : côté EUR-Lex
ils exposent `eurlex_historique_document`, `eurlex_lire_version` (`/version/{date}`)
et `eurlex_comparer_versions` ✅. La temporalité n'est donc pas hors de leur
portée technique — elle est hors du périmètre qu'ils se sont donné sur le
droit français. Une fonctionnalité « graphe » en *preview* annonce « droit
applicable à la date demandée » ✅, sans outil ni paramètre documenté à ce
jour.

**Sur l'extension, ils exposent le symptôme et préviennent.** `kali_rechercher`
offre un filtre booléen `etendu` ✅, et la documentation avertit — correctement —
que *« la date d'effet, la date de signature, l'état et l'extension sont
distincts : ne les déduisez pas les uns des autres »* ✅. C'est le bon
avertissement. Ce n'est pas une réponse : la date à partir de laquelle un
article étendu est opposable **n'est dans aucune des deux sources** — mesuré ici
à **0 sur 151 201** articles `VIGUEUR_ETEN` du fonds complet, et reconstruite
par analyse du libellé d'extension du texte parent pour **123 874** d'entre eux
(81,9 %), les 27 327 restants étant déclarés non datés plutôt que devinés.

**Le risque qu'aucun des deux ne documente.** Résoudre « IDCC 1486, article 1 »
par la clé naïve `(IDCC, numéro)` fusionne des textes distincts : sur le fonds
complet, **14 664 des 19 250 groupes multi-versions (76,2 %) mélangent
plusieurs chroniques** — un même numéro d'article porté par des accords
différents. Lexstrata reconstruit la chronique par union-find sur les
liens `VERSIONS/LIEN_ART` avant de répondre. Je n'ai pas testé le comportement
réel d'OpenLegi sur ce point : la mesure dit que le piège existe dans la
donnée, pas qu'ils y tombent.

**Verdict : complément et brique réutilisable, pas menace.** Trois raisons.
C'est une **passerelle propriétaire** là où ce projet est un **référentiel
rejouable** — on ne peut ni auditer leur base ni rejouer leur état au 3 mars
2019. Ils **excluent explicitement** de leur périmètre français ce qui est
l'objet même de ce projet. Et leur couche d'accès MCP est, à terme, un bon
véhicule de diffusion : rien n'empêche d'exposer la base Lexstrata
derrière les mêmes conventions d'outils. Le vrai rival sur la substance
n'est pas OpenLegi mais **droit-francais-skill**, qui reconstruit bien les
versions datées depuis les dumps DILA — et qui ne traite ni l'extension ni
la chronique.

### 10.4 Lecture

**Trois familles, un espace vide au centre.** Les offres commerciales :
fonds riches, interfaces abouties, une métrique implicite — la pertinence.
Les projets publics et libres : justes, auditables, limités par le travail
manuel ou l'abandon. Et désormais la couche MCP : accès programmatique
rapide à monter, mais qui **hérite de la temporalité de sa source** au lieu
de la construire. Le milieu — **automatique, exhaustif, auditable, et qui
expose la date et l'opposabilité comme des filtres** — reste inoccupé.

**Le concurrent le plus sérieux n'est pas commercial.** C'est le Code du
travail numérique : même source, même domaine, service public, open source,
et une approche par règles qui est *plus* juste que la nôtre là où elle
existe. La différence est de nature, pas de qualité : leur unité de travail
est la règle encodée à la main — 47 conventions, des calculs d'indemnités
très justes — la nôtre est le fragment normatif daté extrait en masse sur
l'ensemble du fonds. Les deux se composent bien — une base versionnée
alimenterait leurs modèles `publicodes` plutôt que de les concurrencer.
Le dire ainsi est plus solide que de prétendre les dépasser.

**Ce que ce projet ne prétend pas faire.** Ni un meilleur modèle (SaulLM
existe, sous licence MIT), ni une meilleure interface, ni une couverture
jurisprudentielle (Doctrine a vingt ans d'avance). Une seule chose, et de
façon mesurable : **rendre une norme citable avec sa date et son champ
d'application**, et dire ce qu'on ne sait pas.

### 10.5 Sources de la partie II

[Code du travail numérique — dépôt (Apache-2.0)](https://github.com/SocialGouv/code-du-travail-numerique) ·
[SocialGouv/legi-data](https://github.com/SocialGouv/legi-data) ·
[conventions-collectives en publicodes (npm)](https://www.npmjs.com/package/conventions-collectives) ·
[Conventions collectives par SIRET (data.gouv)](https://www.data.gouv.fr/datasets/liste-des-conventions-collectives-par-entreprise-siret) ·
[Archéo Lex](https://github.com/Legilibre/Archeo-Lex) ·
[archeo-lex.fr](https://archeo-lex.fr/) ·
[legalize-fr](https://github.com/legalize-dev/legalize-fr) ·
[awesome-droit-francais](https://github.com/GitByHossam/awesome-droit-francais) ·
[SaulLM-7B (arXiv)](https://arxiv.org/pdf/2403.03883) ·
[Equall — famille Saul 54B/141B](https://www.hpcwire.com/bigdatawire/this-just-in/equall-introduces-expanded-saul-family-of-legal-llms-with-54b-and-141b-models/) ·
[Éditions Tissot — comparatif des bases de conventions collectives](https://www.editions-tissot.fr/actualite/droit-du-travail/comparatif-des-bases-de-conventions-collectives-quelle-solution-choisir) ·
[LégiSocial — conventions collectives](https://legisocial.fr/conventions-collectives-nationales) ·
[Comparatif legal AI 2026 (vLex, CoCounsel, Legora…)](https://ttlab.hopto.org/blog/culture/2026-05-16-ai-legal-tech-2026-harvey-cocounsel-spellbook-robin-ai-casetext-vlex-vincent-relativity-aire-deep-dive?lang=en)

**Couche MCP / API (§10.2–10.3)** ·
[OpenLegi](https://www.openlegi.fr/) ·
[OpenLegi — documentation](https://www.openlegi.fr/documentation/) ·
[OpenLegi — documentation complète (`llms-full.txt`)](https://auth.openlegi.fr/llms-full.txt) ·
[Melvin Breton — comparatif des 3 serveurs MCP Légifrance (25 juil. 2026)](https://melvin-breton.fr/ressources/legifrance-claude-mcp) ·
[dassignies.law — API Légifrance et serveur MCP](https://dassignies.law/blog/utilisation-de-lapi-legifrance/) ·
[JohnJackHouzi/droit-francais-skill](https://github.com/JohnJackHouzi/droit-francais-skill) ·
[muchiny/mcp-legifrance](https://github.com/muchiny/mcp-legifrance) ·
[matematicsolutions/mcp-fr-legal](https://github.com/matematicsolutions/mcp-fr-legal) ·
[pepe57/French-law-mcp](https://github.com/pepe57/French-law-mcp) ·
[jmtanguy/droit-francais-mcp](https://github.com/jmtanguy/droit-francais-mcp) ·
[Ktulu-Analog/mcp-legifrance](https://github.com/Ktulu-Analog/mcp-legifrance) ·
[pylegifrance](https://github.com/rdassignies/pylegifrance)

> Méthode : les pages d'OpenLegi et les dépôts GitHub ont été lus en source
> primaire le 1er décembre 2026. ✅ = vérifié sur la source primaire ;
> 🟡 = une seule source ou information non confirmée ; 🔵 = connaissance
> générale, non revérifiée ici (même convention que l'en-tête).
> Les chiffres de Lexstrata cités dans cette partie proviennent de la
> construction du fonds KALI complet (instantané du 8 nov. 2026 + 15 deltas),
> détaillée dans [`02_these_et_architecture.md`](02_these_et_architecture.md).
