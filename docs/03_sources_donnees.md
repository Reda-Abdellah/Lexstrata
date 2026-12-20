# Sources de données — relevé vérifié

Relevé effectué le **30 novembre 2026** directement sur
`https://echanges.dila.gouv.fr/OPENDATA/` (HTTP 200). Les tailles sont celles
annoncées par l'index du serveur.

## 1. Modèle de publication DILA

Chaque fonds est publié sous deux formes, et c'est ce qui en fait un support
naturel de base de connaissance évolutive :

- **instantané global** — `Freemium_<fond>_global_<horodatage>.tar.gz`,
  régénéré périodiquement (dernier en date : `20261108-140000`) ;
- **flux de deltas quotidiens** — `<FOND>_<AAAAMMJJ-HHMMSS>.tar.gz`, publiés
  en fin de journée, de quelques kilo-octets à une quinzaine de méga-octets.

Un état initial puis un journal d'événements : la base n'est jamais
reconstruite, elle est **rejouée**. L'historique est le produit, pas un
sous-produit.

## 2. Volumétrie relevée

| Fonds | Contenu | Instantané global (2026-11-08) | Deltas en ligne |
|---|---|---:|---:|
| **LEGI** | codes et textes consolidés | 1,2 Go | 26 |
| **KALI** | conventions collectives | **184 Mo** | 15 |
| **JORF** | Journal officiel | 1,6 Go | 43 |
| **CASS** | Cour de cassation | 251 Mo | 4 |
| **CAPP** | cours d'appel | 279 Mo | 0 |
| **JADE** | juridictions administratives | 1,2 Go | 17 |
| **CNIL** | délibérations | 19 Mo | 6 |
| **CONSTIT** | Conseil constitutionnel | 13 Mo | 1 |

Autres répertoires présents : `BOCC`, `BODACC`, `BALO`, `BOAMP`,
`CIRCULAIRES`, `DOLE`, `DEBATS`, `ACCO`, `AMF`, `INCA`, `SARDE`,
`RAPPORTS_PUBLICS`, `SERVICE-PUBLIC`, `FORMULAIRES_CERFA`, `DTD_LEGIFRANCE`,
`ASSOCIATIONS`, `QUESTIONS-REPONSES`, …

**Lecture.** KALI est le plus petit fonds réellement normatif tout en
concentrant les trois difficultés du domaine (temps, champ d'application,
hiérarchie). C'est le bon corpus pilote : la méthode s'y éprouve pour
184 Mo, puis se transpose à LEGI sans changer de schéma.

## 3. Licence et conditions

- Réutilisation libre, y compris commerciale, sous **Licence Ouverte 2.0
  (Etalab)**, conformément à l'arrêté du 24 juin 2014.
- L'**API PISTE** est gratuite après inscription, soumise aux CGU PISTE, aux
  CGU de l'API Légifrance et à des **quotas**. Version stable depuis le
  4 avril 2023 ; la bêta a été fermée le 6 juin 2023.
- La DILA présente explicitement les **fichiers XML du serveur d'échanges**
  comme l'alternative à l'API pour la récupération en masse. Ce projet
  n'utilise que cette voie : pas de clé, pas de quota, pas de dépendance à un
  compte.
- **Judilibre** (jurisprudence judiciaire) est également en Licence Ouverte
  2.0 mais requiert une application OAuth2 distincte sur PISTE.
- Les DTD des fonds sont regroupées dans `DTD_LEGIFRANCE/`.

## 4. Structure du fonds KALI

```
kali/global/
├── conteneur/KALI/CONT/…/KALICONT<20 chiffres>.xml   une convention (IDCC) ou un accord hors convention (TI)
├── texte/version/KALI/TEXT/…/KALITEXT<…>.xml         un accord, un avenant
├── section_ta/KALI/SCTA/…/KALISCTA<…>.xml            une subdivision
└── article/KALI/ARTI/…/KALIARTI<…>.xml               l'unité normative
```

Champs structurants relevés sur les fichiers réels :

| Élément | Où | Remarque |
|---|---|---|
| `ETAT` | article, texte, conteneur | `VIGUEUR_ETEN`, `VIGUEUR_NON_ETEN`, `ABROGE`, `MODIFIE`, `REMPLACE`, `PERIME`… |
| `DATE_DEBUT` / `DATE_FIN` | article, texte | `2999-01-01` = borne ouverte |
| `DATE_DEB_EXT` / `DATE_FIN_EXT` | article | **toujours la sentinelle** — voir [`02`](02_these_et_architecture.md) §2.1 |
| `LIBELLE_EXTENSION` | texte | la vraie date d'extension, en texte libre |
| `CONTEXTE/CONTENEUR@num` | article | le numéro IDCC |
| `META_COMMUN/NATURE` | conteneur | `IDCC` (420, une convention) ou `TI` (974, accord hors convention, sans IDCC) ; ingéré depuis DATA-05 |
| `NUMS_BROCH/NUM_BROCH` | conteneur | brochures du Journal officiel (364 conventions, 755 accords `TI`) : situent un accord par rapport aux conventions, sans le rendre applicable (décision 0005) ; ingérées depuis DATA-05 |
| `VERSIONS/LIEN_ART` | article | **les liens de version — la seule clé de chronique fiable** |
| `APPLI_GEO` | texte | `NATIONAL`, `REGIONAL BRETAGNE…` |
| `LIENS/LIEN` | article | renvois et liens typés ; vers un code : `cidtexte` (le code), `id` (l'article), `num`, libellé « Code du travail - art. L212-1 (Ab) » |

Pièges relevés, et traités dans le code :

1. `DATE_DEB_EXT` toujours sentinelle → datation reportée sur le texte parent.
2. Intervalles inversés réels (`DATE_DEBUT` > `DATE_FIN`) → consignés en
   anomalie, borne de fin neutralisée, nœud conservé.
3. 311 articles sur 5 925 sans IDCC rattaché dans le corpus incrémental ;
   44 466 sur le fonds complet, tous d'un conteneur `TI` → restitués à part
   par `pit --idcc`, situés par brochure (décision 0005, `02` §2.5).
4. Un même numéro d'article désigne plusieurs articles distincts au sein
   d'une même convention.
5. **Un `LIEN` vers un code désigne l'article, pas une rédaction** (DATA-03,
   §2.5 de [`02`](02_these_et_architecture.md)) : son `id` est, pour les
   64 485 citations résolues par identifiant, celui de la **première**
   rédaction de l'article dans LEGI, et Légifrance le lie en
   `categorieLien=cid`. 1 002 de ces identifiants ne sont plus publiés
   (404 sur Légifrance) : le numéro (`num`, repris dans le libellé) les
   retrouve à une date. Le suffixe du libellé (`Ab`, `V`, `M`, `T`…) est un
   état de l'article cité, pas celui de la rédaction que l'`id` nomme
   (3 135 « (V) » sur une première rédaction `MODIFIE`). Plusieurs liens d'un
   même article vers le même code ne diffèrent que par `id` : jusqu'à
   DATA-03, la base n'en gardait qu'un.
6. **La source se trompe parfois de code** : 60 liens vers le Code du
   travail pour des numéros que le texte rattache explicitement à un autre
   code (« articles R. 351-3, R. 351-4… du code de la sécurité sociale »,
   KALIARTI000005833834 ; Légifrance affiche le même lien). Consignés en
   anomalie `renvoi_contredit`, non résolus.

## 4 bis. Structure du fonds LEGI : le Code du travail

Relevé le **6 décembre 2026** sur les XML (DATA-08), en flux, sans
extraction : l'instantané `Freemium_legi_global_20261108-140000.tar.gz` et
les 31 deltas du 8 novembre au 5 décembre 2026. Les mesures faites sur la
base sont au §2.7 de [`02`](02_these_et_architecture.md).

**Volume.** 32 archives, **1 408 127 602 octets** : 1 260 809 118 pour
l'instantané, 147 318 484 pour les deltas (`Content-Length` par requête
`HEAD`, `dila.remote_size`, égal au registre après téléchargement).
L'instantané compte **2 822 056 fichiers** ; un passage complet en flux prend
de 7 à 10 minutes sur cette machine chargée. Le fonds se télécharge entier :
l'archive est immuable et sert de provenance, on ne la découpe pas.

```
legi/global/
├── code_et_TNC_en_vigueur/
│   ├── code_en_vigueur/LEGI/TEXT/…/LEGITEXT<id>/        616 825 fichiers
│   └── TNC_en_vigueur/{JORF,LEGI}/TEXT/…                1 301 034
├── code_et_TNC_non_vigueur/
│   ├── code_non_vigueur/LEGI/TEXT/…                      21 526
│   └── TNC_non_vigueur/{JORF,LEGI}/TEXT/…                467 552
└── eli/<nature>/<année>/…, et autres                     415 119 (par différence)

…/LEGITEXT000006072050/                                   le Code du travail
├── texte/version/LEGITEXT000006072050.xml                titre, état, dates
├── texte/struct/LEGITEXT000006072050.xml                 subdivisions de 1er niveau, datées
├── section_ta/LEGI/SCTA/…/LEGISCTA<id>.xml               10 620 subdivisions
└── article/LEGI/ARTI/…/LEGIARTI<id>.xml                  42 305 rédactions d'articles
```

**Le Code du travail est `LEGITEXT000006072050`** (`ANCIEN_ID` `CTRAVAIL`,
« Code du travail », `VIGUEUR` depuis le 3 janvier 1973), vérifié sur
`texte/version`. Parmi les 110 textes de nature `CODE`, deux autres portent
« travail » dans leur titre : le Code du travail applicable à Mayotte
(`LEGITEXT000006072052`, rangé sous `code_non_vigueur`) et le Code du travail
maritime (`LEGITEXT000006072051`). Tout fichier d'article ou de subdivision
est **rangé sous le répertoire de son texte**, et les 52 925 fichiers
d'articles et de subdivisions du répertoire déclarent bien ce texte dans leur
`CONTEXTE` : le périmètre se lit sur le chemin.

**L'ancien Code du travail n'est pas un autre texte.** Il est publié dans le
même `LEGITEXT000006072050`, sous trois subdivisions de premier niveau que
`texte/struct` date encore comme ouvertes :

| Subdivision de premier niveau | Début | Rédactions d'articles |
|---|---|---:|
| Partie législative | 2008-05-01 | 10 570 |
| Partie réglementaire | 2008-05-01 | 16 601 |
| Partie législative ancienne | 1973-01-03 | 5 937 |
| Partie réglementaire ancienne - Décrets en Conseil d'Etat | 1973-11-15 | 7 684 |
| Partie réglementaire ancienne - Décrets simples | 1973-08-04 | 1 470 |
| Annexes | 1977-12-10, close au 2008-05-01 | 43 |

Champs relevés sur les 42 305 rédactions d'articles de l'instantané :

| Élément | Relevé |
|---|---|
| `ETAT` | `MODIFIE` 18 493, `VIGUEUR` 11 479, `ABROGE` 10 231, `TRANSFERE` 1 335, `MODIFIE_MORT_NE` 435, `ABROGE_DIFF` 116, `PERIME` 111, `VIGUEUR_DIFF` 96, `ANNULE` 9 |
| `DATE_DEBUT` | toujours datée, jamais la sentinelle |
| `DATE_FIN` | `2999-01-01` (borne ouverte) pour 11 570 : les 11 479 `VIGUEUR`, 90 `VIGUEUR_DIFF`, **1 `MODIFIE`** ; datée pour 30 735, dont 533 égales au début et **358 antérieures au début** |
| `VERSIONS/LIEN_ART` | 1 rédaction listée : 11 272 ; 2 : 11 200 ; 3 : 7 941 ; 10 ou plus : 750. Deux rédactions de même début dans 2 766 fichiers |
| `CONTEXTE/TEXTE/TM` | chemin des subdivisions, de 2 à 9 niveaux ; **16 726 articles (39,5 %)** ont un niveau à plusieurs intitulés datés (`TITRE_TM` successifs) |
| `NUM` | quatre chiffres avant le tiret (nouveau code, `L1221-1`) : 27 081 ; trois (`L122-14-3`) : 15 061 ; autre : 163 |
| `TYPE` | `AUTONOME` partout |
| `NOTA` | non vide pour 7 897 articles (18,7 %) : entrée en vigueur, dispositions transitoires. Non ingéré au relevé ; **ingéré depuis DATA-13** (`nodes.nota`, ci-dessous) |
| `LIENS/LIEN` | `typelien:sens` — `CITATION:cible` 209 621, `CITATION:source` 60 863, `CONCORDANCE:source` 30 975, `CODIFICATION:source` 20 150, `CONCORDE:source` 19 747, `TXT_SOURCE:cible` 12 434, `MODIFIE:cible` 12 029, `CONCORDE:cible` 11 949, `CREE:cible` 11 517, `CONCORDANCE:cible` 9 815, `MODIFICATION:source` 8 422, `ABROGE:cible` 6 612, `CREATION:source` 4 005, `ABROGATION:source` 3 548, puis 15 types de moins de 4 000 |

Pièges relevés, et traités dans le code (`stage1_legi.py`) :

1. **Le périmètre ne se déduit pas du numéro.** Trois chiffres signalent
   d'ordinaire l'ancien code, mais `L243-10-1` (2018) est rangé dans la
   Partie législative nouvelle. L'appartenance se lit sur `CONTEXTE/TM`, et
   `path` la restitue à chaque article.
2. **Une relation, deux noms.** « Modifié par l'ordonnance X » s'écrit tantôt
   `MODIFIE` + `sens="cible"`, tantôt `MODIFICATION` + `sens="source"` ; de
   même `ABROGE` / `ABROGATION`, `CREE` / `CREATION`, `TRANSFERE` /
   `TRANSFERT`, `CONCORDE` / `CONCORDANCE` (vérifié sur des exemples de
   chaque paire). Lire `sens` seul retourne une arête sur deux. Sont
   ingérés : citations, modifications, abrogations, concordances ; les
   autres types sont comptés, sans arête (`EdgeKind` n'a ni création ni
   transfert).
3. **Rédactions mort-nées** : `MODIFIE_MORT_NE`, remplacées avant d'entrer en
   vigueur, et écrites avec une fin antérieure au début. Intervalle vide
   (jamais en vigueur) plutôt que fin neutralisée, dates brutes consignées en
   anomalie `mort_ne`.
4. **États absents du vocabulaire KALI** : `VIGUEUR_DIFF`, `MODIFIE_MORT_NE`,
   `ANNULE`, ajoutés à `LegalState` ; aucun n'est « en vigueur ».
5. **Une subdivision n'est pas datée dans son fichier** : ses bornes sont sur
   le lien qui la rattache à son parent (`LIEN_SECTION_TA@debut/fin`) ; elles
   vont sur l'arête `contient`. La cible d'un lien est la rédaction (`id`),
   pas l'identifiant commun (`cid`) : seule la première a un fichier.
6. **Concordances** : `CONCORDE` relie un ancien article à celui qui le
   reprend (recodification de 2008, renumérotations suivantes), un ancien
   pouvant en donner plusieurs. `CONCORDANCE` vise souvent le texte entier
   (« Code du travail L122-26 alinéa 9 ») et ne désigne alors aucun article.
7. **Suppressions** : un delta porte `liste_suppression_legi.dat` (1 539
   chemins sur les 31 deltas) et `liste_suppression_legi_dossier.dat` (92) ;
   aucun ne concerne le Code du travail. `build` ne lit que les `.xml`, sur
   KALI comme sur LEGI : une suppression future ne serait pas appliquée.
   *Appliquées depuis DATA-17 : §4 ter.*

Reproduction du relevé (un passage de l'instantané) :

```bash
.venv/bin/python -c "
import json
from juris.cookbook.stages.stage1_legi import releve
arc = '$JURIS_DATA_ROOT/raw/legi/Freemium_legi_global_20261108-140000.tar.gz'
print(json.dumps(releve(arc, ['LEGITEXT000006072050']), ensure_ascii=False, indent=1))"
```

**La sécurité sociale et l'action sociale** (relevé du 7 décembre 2026,
DATA-14, un passage de l'instantané en 311 s ; mesures en base au §2.7 bis
de [`02`](02_these_et_architecture.md)) :

| | Code de la sécurité sociale | Code de l'action sociale et des familles |
|---|---|---|
| Identifiant (`texte/version`, `ID`) | `LEGITEXT000006073189`, « Code de la sécurité sociale », `VIGUEUR` depuis le 1958-10-16 | `LEGITEXT000006074069`, « Code de l'action sociale et des familles », `VIGUEUR` depuis le 2000-12-23 |
| Répertoire | `…/TEXT/00/00/06/07/31/LEGITEXT000006073189/` | `…/TEXT/00/00/06/07/40/LEGITEXT000006074069/` |
| Fichiers de l'instantané | 34 198 articles, 6 706 subdivisions, un `texte/version`, un `texte/struct` | 10 273 articles, 1 671 subdivisions, idem |
| `CONTEXTE/TEXTE@cid` conforme au répertoire | tous les articles et subdivisions | idem |
| Parties de premier niveau (articles) | réglementaire, décrets en Conseil d'État 14 271 ; législative 11 558 ; réglementaire, décrets simples 7 615 ; « Annexes » 415 ; réglementaire, arrêtés 339 | réglementaire 6 740 ; législative 3 434 ; « Annexe » 99 |
| Lettre du numéro | R 14 261, L 11 558, D 7 620, A 728 (arrêtés et annexes), T 30 (tableaux) | R 4 385, L 3 434, D 2 355, A 99 (annexes) |
| `ETAT` | `MODIFIE` 20 549, `VIGUEUR` 7 338, `ABROGE` 4 533, `TRANSFERE` 1 150, `MODIFIE_MORT_NE` 305, `VIGUEUR_DIFF` 133, `PERIME` 91, `ABROGE_DIFF` 79, `ANNULE` 19, `DEPLACE` 1 | `MODIFIE` 5 265, `VIGUEUR` 3 660, `ABROGE` 836, `TRANSFERE` 353, `MODIFIE_MORT_NE` 74, `VIGUEUR_DIFF` 43, `ABROGE_DIFF` 31, `DEPLACE` 6, `ANNULE` 4, `PERIME` 1 |

Pièges relevés : aucun des deux codes n'a d'« ancien code » ; les « Annexes »
de la sécurité sociale sont en vigueur (tableaux des maladies
professionnelles, annexes « à l'art. R… »), à ne pas confondre avec les
Annexes du Code du travail closes en 2008 ; `DEPLACE` n'est pas dans le
vocabulaire (`INCONNU`, consigné `etat_inconnu`) ; l'ancien « Code de la
famille et de l'aide sociale » est un autre texte (`LEGITEXT000006072637`,
cité 26 fois par KALI). Les listes de suppression des 31 deltas (1 631
lignes) ne touchent aucun des trois codes.

**Les codes fiscaux** (relevé du 7 décembre 2026, DATA-15 : `texte/version`
de l'instantané en un passage de 295 s, puis la base après les 31 deltas ;
mesures au §2.9 de [`02`](02_these_et_architecture.md)). Tous de nature
`CODE`, `VIGUEUR`, rangés sous `code_en_vigueur` ; tout fichier d'article ou de
subdivision déclare dans son `CONTEXTE` le texte de son répertoire.

| Code | Identifiant, `ANCIEN_ID` | Répertoire | Rédactions | Premier niveau | Lettre du numéro |
|---|---|---|---:|---|---|
| Code général des impôts | `LEGITEXT000006069577`, `CGIMPO00` | `…/TEXT/00/00/06/06/95/` | 23 357 | « Livre premier : Assiette et liquidation de l'impôt », « Livre II : Recouvrement de l'impôt » (intitulés anciens en capitales) | aucune (« 83 », « 1649 quater-0 B bis ») |
| CGI, annexes I, II, III, IV | `…069568` `CGIMPO10`, `…069569` `CGIMPO20`, `…069574` `CGIMPO30`, `…069576` `CGIMPO40` | idem | 388, 3 532, 5 082, 2 468 | les mêmes livres | aucune |
| Livre des procédures fiscales | `LEGITEXT000006069583`, `CGLIVPFL` | idem | 3 423 | partie législative 2 238 ; réglementaire, décrets en Conseil d'État 1 087 ; réglementaire, arrêtés 98 | L, R, A |
| Code des impositions sur les biens et services | `LEGITEXT000044595989`, — | `…/TEXT/00/00/44/59/59/` | 4 777 | « PARTIE LÉGISLATIVE » 4 147, « PARTIE RÉGLEMENTAIRE » 630 | L 4 147, D 319, A 293, R 17 |
| Code des douanes | `LEGITEXT000006071570`, `CDYANES0` | `…/TEXT/00/00/06/07/15/` | 3 489 | avant le 1er mai 2026, des titres (« Titre X : Taxes diverses perçues par la douane ») ; depuis, « Partie législative » 986, « Partie réglementaire » 483, « Partie Arrêtés » 107 | sans lettre 1 913 ; L 986, R 390, A 107, D 93 |

`ETAT` au CGI : `MODIFIE` 17 885, `VIGUEUR` 2 030, `ABROGE` 1 600,
`MODIFIE_MORT_NE` 564, `ABROGE_DIFF` 375, `TRANSFERE` 357, `PERIME` 349,
`VIGUEUR_DIFF` 168, `DISJOINT` 29.

Pièges relevés :

1. **Pas de lettre, pas de partie** au CGI et à ses annexes : la règle de
   niveau de la décision 0010 n'y lit rien (§2.9 de `02`). Les intitulés des
   livres ont changé (capitales anciennes), `CONTEXTE/TM` les date.
2. **`DISJOINT`**, absent du vocabulaire : les 84 rédactions de LEGI qui le
   portent sont toutes fiscales (CGI 29, annexe II 36, III 10, IV 5, LPF 4) ;
   lues `INCONNU`, consignées.
3. **Le 2222-02-22** : date que la DILA écrit pour un événement non encore
   fixé. En fin, une abrogation différée (`ABROGE_DIFF` : 118 rédactions du
   CGI) ; en début, une entrée en vigueur à venir (33 rédactions fiscales,
   15 sociales). Lue comme une date : jamais atteinte.
4. **Recodification des douanes le 1er mai 2026** : l'ancien code numéroté
   abrogé ce jour-là (aucune de ses rédactions n'est en vigueur au 7 décembre
   2026), le nouveau en parties législative, réglementaire et « Arrêtés »,
   reliés par 1 381 concordances.
5. **CIBS, livre II (TVA)** : créé pour le 1er septembre 2026, remplacé le
   29 juillet 2026 avant d'entrer en vigueur (1 012 mort-nées), republié pour
   le 1er janvier 2027 (1 309 `VIGUEUR_DIFF`) sans lien `VERSIONS` entre les
   deux.
6. **Suppressions** : 24 lignes des listes de suppression des 31 deltas
   (1 631 lignes en tout) visent 20 rédactions du CGI. 18 ne sont dans aucune
   archive lue ; **2 sont en base**, que `build` ne retire pas (piège 7
   ci-dessus) : l'article 1904 (`LEGIARTI000049258365`, `ABROGE_DIFF` jusqu'au
   2222-02-22, supprimé par le delta du 17 novembre 2026) se lit **en vigueur**
   au 7 décembre 2026 alors que Légifrance rend 404 pour cet identifiant ;
   l'article 1954 (`LEGIARTI000049265782`, `TRANSFERE` sans fin) se lit non
   déterminable. Aucune autre ligne ne touche un code en base. *Retirées
   depuis DATA-17 : §4 ter.*

**Le `NOTA`, champ de la rédaction** (DATA-13, relevé du 7 décembre 2026 sur
les XML et en base ; mesures et grammaire au §2.7 ter de
[`02`](02_these_et_architecture.md)) :

| Élément | Relevé |
|---|---|
| Place | `ARTICLE/NOTA/CONTENU`, entre `VERSIONS` et `BLOC_TEXTUEL` ; aussi `TEXTE_VERSION/NOTA/CONTENU` (vide pour les trois codes). Une subdivision (`SECTION_TA`) n'en a pas |
| Forme | le même HTML que le texte (`<p>`, `<br/>`), normalisé de même (`flatten_text`) ; vide sous plusieurs formes : `<CONTENU/>`, des `<br/>` seuls, un `<p><br clear="none"/></p>` (L. 2253-1, `LEGIARTI000035627428`) |
| Volume en base, après les deltas | Code du travail 7 907 rédactions sur 42 326 (1 454 textes distincts) ; sécurité sociale 6 893 sur 34 204 (2 483) ; action sociale 1 531 sur 10 277 (459) |
| Tête | « Conformément au IV de l'article 16 de l'ordonnance n° … » (Code du travail 3 181, sécurité sociale 3 694) ; le texte et l'article en tête, puis deux-points (« Ordonnance 2007-329 du 12 mars 2007 art. 14 : », « Loi 99-1140 1999-12-29 art. 38 II : », 3 702 et 1 179) ; ancienne convention éditoriale entre crochets ou astérisques (« [*Nota - … *] », 265 et 334), préfixe « Nota : » (399 et 1 198), appel de note « (1) » (76 et 81) |
| Taille | médiane 357 caractères au Code du travail, 210 à la sécurité sociale ; jusqu'à 6 446 ; près de la moitié des `NOTA` du Code du travail (3 893) ont plusieurs paragraphes |

Ce que le `NOTA` est, et ce qu'il n'est pas :

1. **Une note de l'éditeur, pas la norme.** Il recopie le plus souvent une
   disposition d'un texte non codifié (le IV de l'article 16 de l'ordonnance
   n° 2017-1385 n'est dans aucun code) : c'est là que la source écrit une
   date d'application que `DATE_DEBUT` n'a pas. Il n'entre pas dans `text`,
   ni dans `text_hash`.
2. **Recopié.** Un même `NOTA` passe d'une rédaction à la suivante (sa date
   peut alors précéder le début de la rédaction), et couvre tous les
   articles d'un texte : l'article 14 de l'ordonnance n° 2007-329
   (recodification) est sur 2 813 rédactions du Code du travail,
   ancien comme nouveau. Sur l'ancien code, la date qu'il donne
   (1er mai 2008) est celle qui clôt la rédaction.
3. **Partiel.** Il vise souvent une partie de l'article (« le I de
   l'article », « le dernier alinéa », « les termes … »), parfois un autre
   article.
4. **Pas seulement temporel.** Champ (« dispositions applicables aux
   travailleurs indépendants »), territoire (Mayotte, Alsace-Moselle),
   décisions du Conseil constitutionnel et du Conseil d'État, erratum,
   codification, transfert.
5. **Fautes de la source**, conservées : « à comper du 1er août 2016 »,
   « décret décret ».

En base : `nodes.nota`, colonne ajoutée à la première écriture de nœuds, jamais
à la lecture ; `NULL` non lu, `''` lu et vide, sinon le texte normalisé.
Écrit avec la ligne du nœud, il a sa provenance (archive, chemin, SHA-256 du
fichier) ; hors du journal des changements, comme `niveau`. Une base rejouée
avant DATA-13 n'a pas la colonne : `build --fond legi --force` (10 min), que
le seuil `nota_lu_pct` de `legi_social_v1` rapporte.

## 4 ter. Suppressions : les listes des deltas, tous fonds (DATA-17)

Relevé le **7 décembre 2026** sur les archives du miroir, en flux (les deux
instantanés du 8 novembre, 15 deltas KALI, 31 deltas LEGI) ; appliqué en base
depuis DATA-17 (décision 0027, mesures au §2.10 de
[`02`](02_these_et_architecture.md)).

**Forme.** Un delta porte, à sa racine, zéro, une ou deux listes :

```
20261117-212708/liste_suppression_legi.dat           un chemin de fichier par ligne
20261117-212708/liste_suppression_legi_dossier.dat   un répertoire de texte par ligne, suivi de « D »
20261124-221545/liste_suppression_kali.dat           un chemin de fichier par ligne
```

Une ligne est un **chemin**, pas un identifiant : le chemin du fichier dans
l'arborescence du fonds, sans `.xml`, préfixé de `<fonds>/global/`
(`legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/06/95/LEGITEXT000006069577/article/LEGI/ARTI/00/00/49/25/83/LEGIARTI000049258365`),
le même que celui du fichier dans l'archive, l'horodatage du delta en moins.
Une liste `_dossier` désigne le répertoire d'un texte entier. Les
**instantanés n'en portent pas** : aucun fichier non XML parmi les 507 416
fichiers de KALI et les 2 822 056 de LEGI. Dans une archive, la liste peut
précéder les fichiers ou les suivre (delta LEGI du 20 novembre : avant).

**Volume.**

| Fonds | Deltas avec liste | Lignes | Ce qu'elles désignent |
|---|---:|---:|---|
| KALI | 2 sur 15 (17 et 24 novembre) | 27 | 24 articles, 3 subdivisions |
| LEGI, fichiers | 24 sur 31 | 1 539 | 1 126 rédactions d'articles, 233 subdivisions, 90 `texte/version`, 90 `texte/struct` |
| LEGI, dossiers | (mêmes deltas) | 92 | 92 répertoires de textes non codifiés (`JORFTEXT…`) : 69 sous `TNC_en_vigueur`, 23 sous `TNC_non_vigueur` ; aucun code |

Le plus gros delta en porte 341 (LEGI du 1er décembre). Deux chemins du CGI
sont listés par trois deltas.

**Ce qu'une ligne veut dire**, lu sur toutes les archives du miroir (le
fonds entier, pas seulement la base) : pour chacune des 1 539 lignes de
fichiers LEGI, le chemin et l'identifiant sont cherchés dans l'instantané et
dans chaque delta.

| Cas | Lignes | Lecture |
|---|---:|---|
| identifiant republié **à un autre chemin**, par le même delta ou un suivant | 666 | **déplacement** : un texte passé de `TNC_en_vigueur` à `TNC_non_vigueur` (une abrogation) ; le nouveau chemin est publié, l'ancien supprimé |
| chemin jamais publié dans le miroir | 444 | fichier publié avant l'instantané, ou jamais ; rien à retirer |
| chemin **publié par le même delta** | 356 | **remplacement** : le delta supprime et republie |
| chemin publié avant, ni republié ni déplacé | 71 | **retrait net** : 26 rédactions d'articles, 45 subdivisions |
| identifiant présent aussi à un autre chemin, avant | 2 | doublon de la source |

Sur KALI, les 27 chemins sont absents de l'instantané et de tous les deltas :
le relevé du banc (§7 de [`06`](06_banc_point_in_time.md)) le disait déjà.
Des 92 répertoires, 91 ont été publiés avant leur suppression (84 dans
l'instantané), aucun n'est republié ensuite.

**Vérifié sur Légifrance** (pages article, le 7 décembre 2026) :

| Identifiant | Cas | Légifrance |
|---|---|---|
| `LEGIARTI000049258365` (CGI, art. 1904) | retrait net, delta du 17 novembre | 404 |
| `LEGIARTI000049265782` (CGI, art. 1954) | retrait net, delta du 20 novembre | 404 |
| `LEGIARTI000050735028` | retrait net, delta du 23 novembre | 404 |
| `LEGIARTI000055139417` | retrait net, delta du 26 novembre | 404 |
| `KALIARTI000055126739` | KALI, delta du 24 novembre | « Pas de contenu disponible » |
| `LEGIARTI000053674048` | remplacement, delta du 23 novembre | rendu (article 1 d'un arrêté) |
| `LEGIARTI000043280962` | remplacement, delta du 13 novembre | rendu, en vigueur depuis le 15 novembre 2026 |
| `LEGIARTI000054042681` | déplacement, delta du 9 novembre | rendu, « abrogé depuis le 09/11/2026 » |
| `LEGIARTI000006368527` | déplacement, delta du 3 décembre | rendu (décret n° 84-346, art. 10, abrogé) |

La section du CGI qui contenait l'article 1904 (`LEGISCTA000006147265`,
« Poursuites et instances ») ne liste plus que les articles 1894 et 1897.

Pièges, et ce que `build` en fait depuis DATA-17 :

1. **Une liste vaut avant les fichiers de son delta.** Les 356 remplacements
   sont rendus par Légifrance : appliquer la liste après les fichiers, sans
   précaution, retirerait ce que le delta vient de publier. `build` lit la
   liste avec les fichiers et l'applique après eux, en gardant un nœud que ce
   delta a écrit.
2. **Un chemin, pas un identifiant.** Retirer par identifiant retirerait les
   666 textes déplacés, que le même delta republie ailleurs. Un nœud n'est
   retiré que s'il a été lu à ce chemin (sa provenance).
3. **`texte/struct` n'a pas de nœud** : la base n'en tire que des arêtes, sans
   provenance ; une suppression ne les retire pas (décision 0027, point 7).
4. **Une suppression n'est pas une abrogation.** La rédaction retirée ne
   cesse pas de s'appliquer à une date : la source la retire. La base ne la
   rend plus, à aucune date, et garde sa ligne (table `suppressions`).

En base (copie d'intégration, KALI et onze codes LEGI) : **2 nœuds retirés**,
les articles 1904 et 1954 du CGI ; les 27 lignes KALI ne touchent rien.

```bash
# sens des lignes, sur toutes les archives du miroir, sans base (KALI 27 s ; LEGI 394 s, machine chargée)
.venv/bin/python -m juris.cookbook.suppressions releve --fond legi
.venv/bin/python -m juris.cookbook.suppressions releve --fond kali
# effet en base, avant comme après application (lecture seule ; à blanc si non appliquées)
.venv/bin/python -m juris.cookbook.suppressions mesurer --db $B --fond legi --at 2026-12-07
.venv/bin/python -m juris.cookbook.suppressions mesurer --db $B --fond kali
```

## 5. Sources européennes (non encore ingérées)

| Source | Accès | Intérêt |
|---|---|---|
| **EUR-Lex / Cellar** | SPARQL, RDF, ELI | droit de l'Union, multilingue |
| **EuroVoc** | RDF/SKOS | thésaurus d'indexation |
| **ECLI** | identifiants | jurisprudence européenne et nationale |
| **CURIA** | web | jurisprudence CJUE |

## 6. Emplacement local et discipline disque

Les fonds bruts ne vivent **pas** dans le dépôt :

```
$JURIS_DATA_ROOT/      défaut : ~/.local/share/lexstrata
├── raw/<fond>/        archives DILA + ledger.json (SHA-256, taille, date)
├── eval/              banc : questions, vérité, passes
└── derived/           bases dérivées ; peut être un lien vers un autre disque
    ├── juris.sqlite             base de référence (figée, sha256 d2f2ff3a…, décision 0028)
    ├── juris_2026-12-02.sqlite  ancienne référence, KALI seul (sha256 f6917534…, EVAL-01)
    └── agents/                  bases d'intégration et copies des agents
```

Une seule règle, dans `juris/config.py` : la racine est `JURIS_DATA_ROOT`,
à défaut `$XDG_DATA_HOME/lexstrata`, soit `~/.local/share/lexstrata` ;
la base servie est `JURIS_DB`, à défaut `derived/juris.sqlite` sous la racine.
Une machine dont les données vivent ailleurs pose un lien symbolique depuis la
racine par défaut, ou définit `JURIS_DATA_ROOT`. Le dépôt ne contient que du
code, de la documentation et des mesures ; `data/` peut y être un lien
symbolique de confort vers la racine (ignoré par git).

**Tailles.** Archives brutes : 2 Go ; banc : 4,1 Go ; LEGI entier ferait
environ 12 Go de base (§1.6 de `07`), et chaque agent travaille sur sa propre
copie. `derived/` peut donc vivre sur un autre disque que `raw/`, atteint par
un lien symbolique : SQLite suit le lien, ses fichiers `-wal` et `-shm` se
créent à côté de la vraie base (vérifié), et les chemins par défaut ne
changent pas.

## 7. Fonds ACCO : accords d'entreprise (relevé du 2026-12-06, DATA-09)

Mesure seule, sans écriture en base. L'ingestion des métadonnées (option
B, validée par Reda) est faite depuis par DATA-12 (§7.12). Module `juris/corpus/acco_releve.py`,
testé sur des fichiers réels figés (`tests/fixtures/acco/`). La base KALI
de référence n'est ouverte qu'en lecture seule, pour savoir si l'IDCC d'un
accord y existe. Notice du producteur : `ACCO/ DILA_ACCO_Presentation_20171212.pdf`
(le nom commence par une espace) ; la DTD (`DTD_LEGIFRANCE_20181017.7z`) n'a
pas été ouverte, faute d'outil 7z sur la machine.

### 7.1 Publication, et ce qui a été lu

| Archive (index du serveur, 2026-12-06) | Taille | Lu comment | XML |
|---|---:|---|---:|
| `Freemium_acco_global_20261108-140000.tar.gz` | 63,3 Go | préfixe XML, en flux | 404 355 |
| `ACCO_20261109-064222.tar.gz` | 175 Mo | complet | 684 |
| `ACCO_20261116-064625.tar.gz` | 241 Mo | préfixe XML | 903 |
| `ACCO_20261123-064732.tar.gz` | 272 Mo | préfixe XML | 1 025 |
| `ACCO_20261130-064915.tar.gz` | 261 Mo | complet | 1 098 |
| instantané, ses 2 000 premiers documents bureautiques | ≈ 280 Mo lus | en flux, rien d'écrit | — |

Deltas **hebdomadaires**, pas quotidiens. Aucune liste de suppression dans
les deux deltas lus en entier, alors que la notice annonce la diffusion des
suppressions. *Le delta du 16 novembre, lu par son préfixe, en porte une,
avant ses documents : relevé par DATA-12 (§7.12).*

**Le stock est lisible sans être téléchargé.** Dans une archive ACCO, tous
les XML de métadonnées précèdent tous les fichiers bureautiques. Les
métadonnées des 404 355 accords de l'instantané tiennent dans ses
**69,8 Mo** de tête (0,11 % de l'archive), lus en 31 s ;
`acquerir_prefixe` s'arrête au premier fichier bureautique et garde ces
octets exacts, avec leur SHA-256, dans `raw/acco/prefixes.json`, à part du
`ledger.json` des archives entières.

**Représentativité.** Les mesures de métadonnées portent sur le **fonds
publié entier** (instantané et quatre deltas, 408 037 accords distincts) :
ce n'est pas un échantillon. Les mesures de texte portent sur **deux
bornes** : les 1 782 documents des deux deltas complets (à 86 % signés en
2026), et les 2 000 premiers documents de l'instantané, que son arborescence
range par date (signés du 2017-09-01 au 2017-10-19), lus en flux sans être
écrits. Les années 2018 à 2025 n'ont pas de mesure de texte. Les deux bornes
diffèrent déjà (§7.8), et le flux diffère du stock jusque dans les
métadonnées : IDCC absent pour 2,5 % des accords des deltas contre 13,9 % du
stock ; avenants rattachés, 1,0 % sur les deltas seuls contre 14,8 % sur le
stock. C'est la leçon du §2.4 de [`02`](02_these_et_architecture.md) : un
corpus incrémental n'est pas un échantillon du stock.

### 7.2 Structure

```
acco/global/
├── ACCO/TEXT/…/ACCOTEXT<12 chiffres>.xml        métadonnées d'un accord (TEXTE_ACCO)
└── bureautique/AAAA/MM/JJ/<NUMERO>-<SIRET>.docx  texte intégral (ou .odt)
```

Un accord, c'est un XML de 1,5 Ko et un document bureautique. Le XML ne
contient **aucun texte**, aucun article, aucun état (`ETAT`), aucun lien de
version. `ANCIEN_ID` n'est jamais renseigné.

| Élément | Présence (stock) | Remarque |
|---|---:|---|
| `NATURE` | 100 % | `ACCORD` 84,9 %, `AVENANT` 15,0 %, `ACCORD_CADRE` 472, `DECISION_UNILATERALE_DE_LEMPLOYEUR` 1 |
| `SIRET` | 100 % | clé de Luhn juste à 99,9 % (206 fautives) ; 83 338 SIREN, 96 641 SIRET |
| `CODE_IDCC` | 86,1 % | vide pour 13,9 % ; voir §7.4 |
| `CODE_UNITE_SIGNATAIRE` | 100 % | non documenté ; décodé au §7.6 |
| `SIGNATAIRES/SIGNATAIRE` | 100 % | un code, jamais un nom ; deux nomenclatures (§7.6) |
| `SYNDICATS` | — | libellés de confédérations (CFDT dans 42,6 % des accords) |
| `THEMES` | 96,7 % | code, libellé, groupe ; « Autre, précisez » dans 22,5 % |
| `DATE_TEXTE`, `DATE_DEPOT`, `DATE_DIFFUSION`, `DATE_MAJ` | 100 % | |
| `DATE_EFFET` | 94,4 % | 5,6 % valent la sentinelle `2999-01-01` |
| `DATE_FIN` | 48,3 % | 51,7 % valent la sentinelle : durée indéterminée |
| `CONFORME_VERSION_INTEGRALE` | 100 % | `false` pour 8,4 % : publication partielle |
| `ADRESSES_POSTALES` | 9,4 % | |
| `DOCUMENT_BUREAUTIQUE` | 100 % | docx 98,7 %, odt 1,3 % |

### 7.3 Volume

| Année de signature | Accords | | Année de signature | Accords |
|---|---:|---|---|---:|
| 2017 (dès septembre) | 10 186 | | 2022 | 52 077 |
| 2018 | 36 286 | | 2023 | 51 172 |
| 2019 | 50 028 | | 2024 | 46 031 |
| 2020 | 46 598 | | 2025 | 42 961 |
| 2021 | 46 890 | | 2026 (au 2026-11-30) | 25 808 |

Aucune signature antérieure au 2017-09-01, comme l'annonce la notice. Le
flux des quatre semaines : 684, 903, 1 025 et 1 098 XML, dont 3 682
nouveaux, 12 modifiés (`DATE_MAJ`, une fois le titre, les thèmes ou la
conformité) et 16 republiés à l'identique. La diffusion traîne : la moitié
des accords seulement paraît dans les 30 jours du dépôt, 6,6 % plus d'un an
après. Les années récentes du stock sont donc incomplètes, et 2025 grossira
encore.

### 7.4 Rattachement à la branche

| IDCC de l'accord | Accords | Part |
|---|---:|---:|
| présent et connu de la base KALI | 300 053 | 73,5 % |
| …dont la convention a un conteneur en vigueur | 261 277 | 64,0 % |
| présent, inconnu de KALI | 51 433 | 12,6 % |
| absent | 56 551 | 13,9 % |

864 valeurs distinctes d'IDCC, contre 420 IDCC en base. Hors KALI, les plus
fréquents : `9999` (15 602 ; employé par des employeurs sans convention,
comme le BRGM ou La Poste en fixture ; la DSN lui donne le sens « sans
convention collective », non vérifié ici),
des codes de statut ou de convention d'entreprise (`5516` : 2 190, presque
tous dans les activités de poste ; `7501` : 1 963, intermédiation monétaire ;
`5001` : 1 362, électricité), et des IDCC usuels absents de la base (`1059`,
`1967`, `878`, `1369`, `714`, `2221`, `1578`), aux signataires
métallurgiques : vraisemblablement des conventions territoriales de la
métallurgie, absorbées par l'IDCC 3248 au 2024-01-01. Ces lectures se fondent
sur le secteur d'activité des signataires ; elles n'ont pas été vérifiées
une à une.

L'IDCC d'un accord est celui du jour de sa signature : 13,0 % des avenants
rattachés (§7.7) portent un autre IDCC que leur base (LYNRED, en fixture :
`54` pour l'accord de 2021, `3248` pour l'avenant de 2024).

### 7.5 Dates et sentinelles

- **Fin.** 51,7 % des accords portent la sentinelle : durée indéterminée.
  Des 48,3 % datés, 59,8 % durent moins d'un an (les NAO annuelles), 24,4 %
  de un à trois ans, 15,1 % de trois à cinq ans.
- **Effet.** 20,9 % prennent effet avant leur signature : c'est licite
  (une augmentation de salaire au 1er janvier, signée en mars), pas une
  incohérence. 25,5 % le
  jour même, 47,9 % après. 5,6 % n'ont pas de date d'effet (sentinelle).
- **Incohérences**, à consigner en anomalie sans les corriger :
  fin avant effet, 1 094 ; année aberrante hors sentinelle, 935, dont des
  années tronquées (`0020-12-31` pour 2020 : fixture Stryker) ; fin égale à
  l'effet, 795 ; dépôt avant signature, 31.
- **Ce qui manque.** Aucune date de dénonciation, de révision ni
  d'abrogation. Une fin datée n'est pas une fin sûre : 12,4 % des avenants
  rattachés sont signés **après la fin annoncée de leur base** (Codes
  Rousseau, en fixture : accord « fini » le 2022-12-31, modifié en 2026).

### 7.6 Codes non documentés, décodés sur le texte

Faute de DTD lue, les codes ont été rapprochés de familles de mots du texte
intégral (part des documents où la famille apparaît). Deux nomenclatures de
signataires se succèdent : `01` à `14` pour les accords diffusés de 2017 à
2019 (72 516), `91` à `97` ensuite.

| Code | Documents | délégué syndical | CSE, élus | mandaté | ratification, deux tiers | Lecture |
|---|---:|---:|---:|---:|---:|---|
| `91` (flux 2026) | 1 215 | **71,9 %** | 54,8 % | 16,5 % | 6,6 % | délégués syndicaux |
| `93` (flux 2026) | 277 | 19,5 % | **96,0 %** | 24,9 % | 6,1 % | élus du CSE |
| `92` (flux 2026) | 90 | 17,8 % | **88,9 %** | 21,1 % | 14,4 % | élus du CSE, non distingué de `93` |
| `94` (flux 2026) | 194 | 33,5 % | 31,4 % | 3,1 % | **91,8 %** | ratification par les salariés |
| `01` (2017) | 1 729 | **55,0 %** | 8,8 % | 19,4 % | 5,0 % | délégués syndicaux |
| `07` (2017) | 57 | 22,8 % | 0 % | 8,8 % | **91,2 %** | ratification par les salariés |
| `03` (2017) | 15 | 13,3 % | 0 % | **80,0 %** | 46,7 % | salarié mandaté |
| `09` (2017) | 41 | 14,6 % | **46,3 %** | 22,0 % | 12,2 % | élus |

Pour l'unité signataire, la famille la plus fréquente dans les 1 500
premiers caractères du texte : `05`, aucune (entreprise, 74,3 % du stock) ;
`01`, établissement (64,1 % en 2017, 39,1 % en 2026) ; `02`, unité
économique et sociale (96,2 % en 2026) ; `07`, groupe (78,3 %) ; `08`,
inter-entreprises (83,3 % sur 12 cas en 2017). Ce sont des **indicateurs**,
pas des définitions : `97`, `05`, `06` et les codes rares restent ouverts.

### 7.7 Avenants et accords de base

Aucun lien structuré : le titre seul dit quel accord un avenant modifie,
quand il le dit. `rattacher` lit les dates du titre (grammaire déterministe,
`dates_citees`), écarte celles qui ne précèdent pas la signature de
l'avenant, et cherche un accord du même SIRET, puis du même SIREN, signé ce
jour-là. Si plusieurs accords conviennent, il retient celui dont le titre
partage le plus de mots porteurs, s'il est seul en tête ; sinon, il ne
tranche pas.

| Sur les 61 019 avenants du stock, par le titre | Avenants | Part |
|---|---:|---:|
| date citée, accord trouvé, même SIRET | 6 031 | 9,9 % |
| date citée, accord trouvé, même SIREN | 637 | 1,0 % |
| date citée, plusieurs accords ce jour-là, départagés par le titre | 2 385 | 3,9 % |
| date citée, plusieurs accords, non départagés | 515 | 0,8 % |
| date citée **antérieure au fonds** (avant le 2017-09-01) | 10 823 | 17,7 % |
| date citée, aucun accord ce jour-là | 2 195 | 3,6 % |
| sans date ; l'entreprise n'a aucun accord antérieur dans le fonds | 3 224 | 5,3 % |
| sans date ; un seul accord antérieur | 3 312 | 5,4 % |
| sans date ; plusieurs accords antérieurs | 31 897 | 52,3 % |

**14,8 % des avenants se rattachent par le titre seul** (9 053), 63 % ne
citent pas de date. Pour 17,7 %, la base est antérieure à septembre 2017 :
elle n'est **nulle part** en open data, et aucun traitement ne la
retrouvera.

Le texte fait mieux que le titre. Sur les 295 avenants des deux deltas
complets, confrontés au stock entier : par le titre seul, 18,6 % se
rattachent (55) ; en cherchant, à défaut de date dans le titre, les dates
des 3 000 premiers caractères du texte, **54,9 %** (162 : 92 même SIRET, 14
même SIREN, 56 départagés par le titre). Restent 20,3 % de dates
introuvables (le texte cite aussi des lois et des avenants antérieurs),
10,8 % de bases antérieures au fonds, 5,8 % de candidats non départagés.
Sur les 401 avenants de l'automne 2017, la base est antérieure au fonds
dans 84,0 % des cas : au démarrage du fonds, presque rien n'est rattachable.

Relecture humaine des titres de paires tirées au hasard : 39 plausibles sur
40 par le titre (15 même SIRET, 10 même SIREN dont un douteux, 15
départagées) ; par le texte, 19 sur 20, dont 5 renvoient à l'avenant
précédent de la chaîne plutôt qu'à l'accord initial, et une fausse. Petits
échantillons, sans vérité indépendante.

### 7.8 Texte intégral, aux deux bornes

| | Automne 2017 (instantané) | Flux 2026 (deltas) |
|---|---:|---:|
| documents lus | 2 000 | 1 782 |
| lisibles par la bibliothèque standard (`zipfile`, XML) | 100 % | 100 % |
| odt | 0,1 % | 3,1 % |
| caractères, médiane (9e décile) | 8 438 (27 484) | 11 233 (35 247) |
| mots par document, moyenne | 2 010 | 2 548 |
| moins de 200 caractères et une image : scan probable | 0,2 % | 1,3 % |
| au moins deux intitulés « Article N » : découpable par article | 74,1 % | 80,7 % |
| images incorporées (logos, signatures, scans) | 47,8 % | 60,7 % |
| marque d'occultation (`XXX`, `***`, « version anonymisée ») | 25,2 % | 48,6 % |
| civilité suivie d'un nom, hors `M. XXX` (borne haute) | 7,8 % | 6,1 % |
| **auteur nommé dans les propriétés du fichier** | **0,3 %** | **91,6 %** |
| modifications suivies ou commentaires signés (`w:author`) | 1,5 % | 1,0 % |
| débit d'extraction, un processus | 36 doc/s | 54 doc/s |

Le texte publié est la version anonymisée déposée par les parties : noms
remplacés par `XXX` ou `xxxx`, signatures « supprimées pour publication ».
Mais en 2026, 91,6 % des fichiers nomment un auteur dans `docProps/core.xml`
ou `meta.xml` (`creator`, `lastModifiedBy`, `initial-creator`), et 85,0 %
sous la forme d'un prénom et d'un nom. En 2017, 0,3 %. Les propriétés
étaient nettoyées en 2017, elles ne le sont plus en 2026 ; quand cela a
cessé n'est pas mesuré. Une ingestion ne lit jamais ces propriétés. Les deux documents figés en fixture ont été réduits pour cette
raison : propriétés d'auteur vidées, texte intact.

Ce texte est lisible sans dépendance, et le plus souvent découpable par
article. Mais il ne dit pas toujours tout : 8,4 % des accords du stock sont
publiés en version partielle (`CONFORME_VERSION_INTEGRALE` à `false`).

### 7.9 Dater et situer un accord comme on le fait pour la branche

| Ce que la branche a | Ce qu'ACCO donne | Conséquence |
|---|---|---|
| versions d'article liées (`VERSIONS/LIEN_ART`) | rien : un document par accord, sans article ni version | pas de chronique ; découpage en articles à faire sur le texte (§7.8) |
| `ETAT` (en vigueur, abrogé, modifié…) | rien | « en vigueur » non déterminable ; seulement « conclu, effet le…, fin annoncée le… » |
| `DATE_DEBUT` / `DATE_FIN` d'article | `DATE_EFFET` (94,4 %), `DATE_FIN` (48,3 %) au niveau de l'accord | `Validity` d'accord possible, avec anomalies ; une fin datée peut être prorogée par avenant |
| modifications intégrées au texte consolidé | avenants séparés, rattachables à 14,8 % par le titre | pas de texte consolidé ; une chaîne d'avenants partielle |
| extension, opposabilité erga omnes | sans objet : l'accord s'applique aux salariés de l'unité signataire | `Scope` = SIRET ou SIREN, et périmètre (`CODE_UNITE_SIGNATAIRE`) |
| IDCC du conteneur | `CODE_IDCC` (73,5 % connus de KALI) | lien vers la branche, à la date de signature |

### 7.10 Recommandation (à valider par Reda)

*Option B validée par Reda le 2026-12-07, appliquée par DATA-12 dans une
copie de la base (§7.12). La base mesurée gagne 0,76 Go, pas les 0,2 à
0,3 Go estimés ci-dessous.*

Le choix est de périmètre ; rien n'est appliqué. Ordres de grandeur : le
texte du stock fait 5,2 à 6,6 milliards de caractères (404 355 accords, à
13 000 ou 16 400 caractères en moyenne selon la borne), **11 à 15 fois le
texte de KALI** (456 millions de caractères pour une base de 1,64 Go, soit
3,6 octets de base par caractère). Pour lire un seul document de
l'instantané, il faut en lire le flux jusqu'à lui : 63,3 Go, 3,3 à 7,9 h
aux débits mesurés (5,4 et 2,2 Mo/s), qu'on ne peut pas garder (23 Go
libres sur `/var`, partagés).

| Option | Coût mesuré ou estimé | Apport |
|---|---|---|
| **A. Ne rien ingérer** | nul | la base s'arrête à la branche ; une question sur un employeur reste « non couverte » |
| **B. Métadonnées seules, stock entier, puis chaque semaine** | développement : un cookbook ACCO et ses étages, `Fond.ACCO`, DATA-10 ; exécution : 70 Mo lus en 31 s, 83 s de traitement, puis ≈ 1 000 accords par semaine ; 408 037 nœuds sans texte, de l'ordre de 0,2 à 0,3 Go (estimation, à mesurer) | pour un SIRET ou un SIREN : les accords conclus depuis septembre 2017, datés (effet 94,4 %, fin 48,3 %), thématisés (96,7 %), reliés à leur branche (73,5 %), et 14,8 % des avenants chaînés à leur base |
| **C. B, plus le texte d'un sous-ensemble** | une lecture du flux de 63,3 Go (3,3 à 7,9 h), extraction 2 à 3 h de calcul ; stockage selon le sous-ensemble, ci-dessous | le contenu, découpable par article (74 à 81 %), et 55 % des avenants récents rattachés au lieu de 19 % |
| **D. Tout le texte** | 19 à 24 Go de base à l'échelle de KALI : plus que le disque libre | le fonds complet ; le coût excède la machine |

Sous-ensembles pour C (nombres exacts ; tailles estimées à l'échelle de
KALI). « Non échu » veut dire sans fin datée ou fin postérieure au
2026-11-08 selon les métadonnées. Ce n'est pas « en vigueur » : aucune
dénonciation n'est publiée.

| Sous-ensemble | Accords | Base estimée |
|---|---:|---:|
| non échus, IDCC connu de KALI, signés depuis 2024 | 76 138 | 3,5 à 4,5 Go |
| non échus, IDCC connu de KALI, rémunération ou temps de travail | 105 404 | 5 à 6 Go |
| non échus, IDCC connu de KALI | 185 331 | 8,5 à 11 Go |
| non échus | 247 193 | 11,5 à 14,5 Go |

**Recommandation : B, après DATA-10 ; C plus tard, sur demande d'un
banc ; ni A ni D.**

- **B** s'exécute en deux minutes, une fois le cookbook écrit, et donne ce
  qu'aucune autre source ouverte ne donne : l'existence datée et située des
  accords d'un employeur, reliée à sa branche. Pour DATA-11, cela permet de
  signaler, à une date, qu'un accord d'entreprise existe sur un thème du
  bloc où l'entreprise prime, sans en restituer le contenu et sans
  conseil. B demande `Fond.ACCO` et un `Scope` qui sache dire « salariés de
  l'unité signataire » (DATA-10). La
  réponse honnête sur le statut d'un accord : « conclu le…, effet le…, fin
  annoncée le… ou durée indéterminée ; statut actuel non déterminable ».
  « En vigueur » ne s'affirme jamais.
- **C** seulement quand un banc (EVAL-02, puis le banc de l'articulation)
  pose une question que les métadonnées ne tranchent pas, et sur le plus
  petit sous-ensemble qui y répond : 76 138 accords pour commencer. Avant
  C, mesurer le texte de 2018 à 2025, qui n'a pas de mesure.
- Dans tous les cas : ne jamais lire les propriétés de fichier ; garder
  `CONFORME_VERSION_INTEGRALE` comme réserve sur toute citation ; consigner
  en anomalie, sans corriger, les sentinelles d'effet (5,6 %), les
  intervalles inversés et les années aberrantes ; ne rien chercher pour les
  bases antérieures au 2017-09-01 (17,7 % des avenants).

### 7.11 Reproduire

```bash
# réseau (hors sandbox) : liste, deux deltas complets, préfixes XML
python -m juris.corpus.acco_releve lister
python -m juris.corpus.acco_releve telecharger ACCO_20261109-064222.tar.gz ACCO_20261130-064915.tar.gz
python -m juris.corpus.acco_releve prefixe Freemium_acco_global_20261108-140000.tar.gz \
    ACCO_20261116-064625.tar.gz ACCO_20261123-064732.tar.gz
# hors réseau, sur JURIS_DATA_ROOT/raw/acco
python -m juris.corpus.acco_releve structure <archive ou préfixe>
python -m juris.corpus.acco_releve mesurer                 # stock + deltas, 83 s, 1,3 Go de mémoire
python -m juris.corpus.acco_releve mesurer --deltas-seuls  # le biais du corpus incrémental
python -m juris.corpus.acco_releve texte                   # deltas complets, 103 s, 1,5 Go de mémoire
python -m juris.corpus.acco_releve flux                    # nouveaux et modifiés, archive par archive, 60 s
# réseau : les 2 000 plus anciens documents de l'instantané, en flux, rien d'écrit (104 s)
python -m juris.corpus.acco_releve texte --stock 2000
```

Empreintes des préfixes, dans `raw/acco/prefixes.json` : instantané
`f4d53a1b…`, 69 816 320 octets ; deltas du 2026-11-16 (`8a67fff6…`) et du
2026-11-23 (`d4c1011c…`). Disque consommé sous `raw/acco/` : 506 Mo.

### 7.12 Ingestion des métadonnées (DATA-12, 2026-12-07)

Option B appliquée : `build --fond acco` (cookbook `acco_meta_v1`, décision
[0031](decisions/0031-acco-metadonnees-niveau-entreprise.md), proposée), dans
`derived/agents/nuit.sqlite`, copie de la référence ; la référence n'a pas
ACCO (décision 0028). Mesures au §2.11 de [`02`](02_these_et_architecture.md).

- Les archives se lisent par les supports du §7.1, sans rien télécharger :
  préfixe XML (instantané, deltas du 16 et du 23), archive entière (deltas
  du 9 et du 30). Aucun document bureautique n'est ouvert.
- 408 065 XML, 408 037 accords distincts (12 republiés modifiés, 16 à
  l'identique), **408 036 en base** : la liste de suppression du delta du
  16 novembre (`liste_suppression_acco.dat`, 2 lignes, avant les documents)
  retire un avenant de BCM Cosmétique publié par l'instantané, et nomme son
  document, consigné sans effet. Non vérifié sur Légifrance, qui répond 403
  aux requêtes automatiques.
- Les mesures du relevé se retrouvent à l'unité : 1 094 intervalles inversés,
  935 accords à année aberrante, 795 fins égales à l'effet, 31 dépôts avant
  signature, 206 clés de SIRET fausses, consignés en anomalies, avec 22 782
  effets à la sentinelle (5,6 %, §7.5) ; 9 053 avenants rattachés par le
  titre, sur 61 018 (61 019 au §7.7, moins l'avenant retiré).
- **0,76 Go** ajoutés (1,85 Ko par accord), pour 0,2 à 0,3 Go estimés au
  §7.10 : la provenance de chaque nœud (456 octets, la convention de la
  base) et les index n'étaient pas comptés.
- Les codes d'unité et de signataires (§7.6) restent bruts : DTD non lue.

```bash
.venv/bin/python scripts/juris.py --db <copie> build --fond acco          # 3 min 47 s
.venv/bin/python scripts/juris.py --db <copie> accords --siret 33483570900034 --at 2024-07-01
.venv/bin/python -m juris.cookbook.stages.stage1_acco mesurer --db <copie>
```

## 8. BOFiP : archive à partir du 2026-12-07 (INFRA-03)

Relevé du 2026-12-07 sur l'API Opendatasoft de `data.economie.gouv.fr` et
sur le serveur `bofip.impots.gouv.fr/opendata/`, puis première passe de
l'archiveur `juris/corpus/bofip.py` (décision
[0023](decisions/0023-archive-bofip-emplacements-stocks-mensuels.md), prise
en autonomie, à valider par Reda). Pourquoi archiver : §3.2 et §6.4 de `07`.

### 8.1 Source et licence

- Jeu **`bofip-impots`** de la DGFiP : **Licence Ouverte v2.0 (Etalab)**,
  périodicité déclarée « Hebdomadaire », créé le 2021-04-28, modifié le
  2026-12-03. Un second jeu, `bofip-vigueur` (9 182 publications en vigueur,
  même licence), donne le même contenu en table ; il n'est pas archivé
  (§8.5).
- La documentation technique de la DGFiP (v1.1 du 15 juin 2020, pièce
  jointe du jeu) : un **stock** `bofip_stock_live_AAAAMMJJ`, « extrait une
  fois par mois », qui contient « l'intégralité des données du référentiel
  BOFiP (dans leur version en cours) » ; un **flux**
  `bofip_flux_live_AAAAMMJJ_BBBBNNKK`, « extrait toutes les semaines », des
  données « émises depuis le dernier fichier flux (dans leur version en
  cours) » ; pour chacun, « un fichier de contrôle MD5 ».
- Dans le tar : `BOFiP/documents/<branche>/…/<identifiant>/<date de
  publication>/document.xml` (métadonnées Dublin Core et BOFiP) et
  `data.html` ; branches `Contenu`, `Attachment` (la documentation dit
  `Fichier`), `Image`, `PlanClassement` ; `BOFiP/infos/` porte les DTD.
  La date de publication est dans le chemin : c'est elle qui datera
  l'historique.

### 8.2 Ce que le serveur garde, et ce que le catalogue en annonce

| | Catalogue (`records`) | Serveur (emplacements sondés) |
|---|---|---|
| Stocks | 1 : `stock/12`, celui du 2025-12-24 | **11**, un par mois, `stock/1` à `stock/12` ; février absent |
| Flux | 6 : `flux/44` à `flux/49` | **49**, `flux/1` à `flux/52` ; 26, 29 et 50 absents |

- Les URL sont des **emplacements tournants**. `flux/<n>` est la semaine
  ISO de la date de fin : `flux/49` va du 2026-11-26 au 2026-12-02,
  `flux/1` du 2025-12-25 au 2025-12-31. `stock/<n>` est le mois. Un
  emplacement est réécrit l'année suivante : `flux/45` et `flux/46` portent
  encore les semaines du 2025-10-30 et du 2025-11-06, faute d'avoir été
  réécrits en 2026. `flux/0` et `stock/0` sont des alias. Une même URL
  change donc de contenu : l'archive identifie une version par son nom et
  son MD5 publié (`/opendata/empreinte/<type>/<n>`), jamais par l'URL.
- Le catalogue présente comme le stock courant celui du 2025-12-24
  (« Contenu doctrinal en vigueur au 24/12/2025 ») ; le serveur sert celui
  du 2026-11-25. Qui se fie au catalogue rate 54 des 61 ressources.
- Publication, d'après `Last-Modified` : le flux le jeudi vers 01 h 30 UTC
  (semaine du jeudi au mercredi) ; le stock le jeudi qui suit sa
  constitution, entre le 18 et le 29 du mois. Retards vus : le flux du 2026-05-14 au
  2026-05-20 publié le vendredi 22 à 10 h 28 UTC ; les flux des semaines 27,
  28, 30 et 31 publiés ensemble le 2026-08-06.
- Le serveur ne donne pas de `Content-Length` : la taille a été mesurée
  avant tout téléchargement, par requêtes `Range` d'un octet (dichotomie)
  pour les stocks et en lecture vers `/dev/null` pour les flux.
- La fiche `data.gouv.fr` moissonne encore 106 ressources de 2021-2022
  (53 archives, de `bofip_flux_live_20210401_20210407.tgz` au flux du
  2022-01-19, et leurs 53 empreintes) : aucune ne se télécharge, 95
  répondent 404 et 11 répondent 403.

### 8.3 Volume

| | Ressources | Octets | Unité |
|---|---:|---:|---|
| Stocks | 11 | 1 283 640 301 | 116 à 117 Mo ; 7 434 à 7 566 documents ; juin et juillet 2026 à part (§8.4) |
| Flux | 49 | 8 722 159 | 3 481 à 518 449 octets ; 616 documents en tout |
| Documentation | 1 | 226 051 | PDF de la DGFiP |
| **Total** | **61** | **1 292 588 511** | 1,29 Go sous `raw/bofip/`, budget 2 Go |

Passe initiale : 61 téléchargées, MD5 conforme 60 fois sur 60 (la
documentation n'a pas d'empreinte), 193 s, 40 Mo de mémoire. Elle a été
faite deux fois, la seconde pour consigner l'arborescence du stock de
juillet (§8.4) : les deux téléchargements ont les mêmes SHA-256, 61 fois
sur 61. Rejeu : 61 déjà archivées, 0 téléchargement, registre identique
octet pour octet, 15 s (le listage : 72 petites requêtes) ; 25 s sous
systemd, en priorité basse. Croissance attendue : un stock de ≈ 117 Mo par
mois et ≈ 9 Mo de flux par an, soit ≈ 1,4 Go par an.

### 8.4 Anomalies de la source, consignées au registre sans correction

- **Stock du 2026-06-18** : 35 octets, un tar vide ; MD5 conforme, c'est
  bien ce qui a été publié (le 2026-07-10).
- **Stock du 2026-07-29** : 233 873 918 octets, 30 052 fichiers :
  l'arborescence normale (15 026) plus sa copie sous un **chemin absolu**,
  `/tmp/export_reutilisateurs3UT93S/…`. Un `tar -x` naïf écrit hors du
  répertoire courant : ce stock se lit en flux, comme le fait l'archiveur,
  ou s'extrait avec un filtre.
- **Semaines sans flux** : du 2026-06-18 au 2026-06-24, du 2026-07-09 au
  2026-07-15, du 2026-10-29 au 2026-11-11 (deux semaines : les emplacements
  45 et 46 n'ont pas été réécrits). Les stocks qui les encadrent donnent
  l'état ; une version publiée puis remplacée dans le trou est perdue.
- Les flux ne disent pas ce qui est retiré : un document rapporté disparaît
  seulement du stock suivant. C'est pourquoi chaque stock mensuel est gardé.

### 8.5 Ce que l'archive permettra, ce qu'elle ne rattrapera jamais

**Permettra.** L'historique daté de la doctrine, à partir de maintenant :
chaque nouvelle version d'un document, avec sa date de publication, par
les flux de la semaine ; chaque retrait, au mois près, par différence entre
deux stocks. Pour l'art. L. 80 A du LPF, savoir quelle interprétation
n'était « pas rapportée à la date des opérations » devient possible pour
des opérations postérieures au 2025-12-24. La première passe a pris tout
ce que le serveur gardait encore : l'archive démarre le 2026-12-07 mais
remonte au stock du 2025-12-24 et aux flux depuis le 2025-12-11 (plus deux
flux isolés d'octobre-novembre 2025). Rien n'est encore lu ni ingéré : le
parseur et la grammaire viendront avec la trajectoire C de `07`, si elle
est retenue.

**Ne rattrapera jamais.**

- Le passé antérieur à décembre 2025 : les emplacements ont été réécrits,
  et les fichiers de 2021-2022 encore listés sur `data.gouv.fr` répondent
  404. Pour ce passé, seules les pages du site donnent les versions
  successives (« Version en vigueur du 12/09/2012 au 04/03/2020 ») et, avant
  le 12 septembre 2012, `bofip-archives`. Il faudrait les lire page à page.
- Une version publiée puis remplacée dans la même semaine : le flux ne
  porte que la version en cours à son extraction.
- Ce qu'une semaine sans flux a publié puis remplacé avant le stock suivant
  (§8.4).
- `bofip-vigueur` n'est pas archivé : le même contenu que le stock, en CSV,
  194 890 359 octets par export hebdomadaire, soit ≈ 10 Go par an.

### 8.6 Disposition, commandes, désactivation

```
JURIS_DATA_ROOT/raw/bofip/
├── ledger.json     une entrée par version : nom, emplacement, MD5 publié et calculé,
│                   SHA-256, octets, Last-Modified, date de récupération, documents, anomalies
├── journal.log     une ligne par fichier archivé, par anomalie, par passe
├── stock/          bofip_stock_live_AAAAMMJJ.tgz
├── flux/           bofip_flux_live_AAAAMMJJ_AAAAMMJJ.tgz
└── documentation/  bofip_documentation.pdf
```

Les fichiers sont en lecture seule (0444). Si un nom revient avec un autre
contenu, la nouvelle version s'écrit à côté :
`<nom>.<Last-Modified UTC, AAAAMMJJTHHMMSSZ>.tgz`.

```bash
# réseau (hors sandbox)
python -m juris.corpus.bofip archiver --dry-run   # ce qui manque ; n'écrit que le journal (16 s)
python -m juris.corpus.bofip archiver             # télécharge ce qui manque ; rejoué : 0
# hors réseau
python -m juris.corpus.bofip etat                 # stocks, flux, semaines manquantes, anomalies

# planification : timer systemd utilisateur, chaque jeudi à 10 h, rattrapé au démarrage
infra/install-bofip-timer.sh                      # installe ou met à jour (idempotent)
systemctl --user list-timers juris-bofip.timer    # prochaine exécution
journalctl --user -u juris-bofip.service          # sorties des passes (et raw/bofip/journal.log)
systemctl --user disable --now juris-bofip.timer  # suspendre
infra/install-bofip-timer.sh --desinstaller       # retirer les unités ; l'archive reste
```

Statut de sortie : 0, rien à signaler ; 1, erreur réseau (une requête
courte est refaite une fois après 10 s ; un emplacement ni vide, 404, ni
lisible est une erreur, pas un silence ; au troisième échec de suite la
passe s'arrête) ; 3, une ressource sautée pour le budget ou la marge
disque. Non nul, l'unité passe en échec (`systemctl --user --failed`). Le
budget (`--budget-go`, ou `JURIS_BOFIP_BUDGET_GO` dans l'unité ; 2 par
défaut) ne coupe que les stocks : au rythme mesuré, vers avril ou mai 2027.
Les unités pointent vers le dépôt d'où le script a été lancé : après un
déplacement, le relancer.

**Sources** (lues le 2026-12-07) :
[métadonnées du jeu](https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/bofip-impots) ·
[catalogue des fichiers](https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/bofip-impots/records) ·
[documentation technique DGFiP](https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/bofip-impots/attachments/bofip_documentation_pdf) ·
emplacements `https://bofip.impots.gouv.fr/opendata/{stock,flux}/<n>` et empreintes
`https://bofip.impots.gouv.fr/opendata/empreinte/{stock,flux}/<n>` ·
[fiche data.gouv.fr (API)](https://www.data.gouv.fr/api/1/datasets/bulletin-officiel-des-finances-publiques-impots/) ·
[`bofip-vigueur`](https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/bofip-vigueur) ·
[Licence Ouverte v2.0](https://www.etalab.gouv.fr/wp-content/uploads/2017/04/ETALAB-Licence-Ouverte-v2.0.pdf).
