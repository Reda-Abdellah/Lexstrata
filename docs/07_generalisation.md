# Généraliser au-delà du droit du travail : ce que demande la largeur, mesuré

*Étude du 2026-12-06, sur l'état intégré `f6cdf3f` (KALI complet, Code du
travail, étages 1 à 4). Question de Reda : « étudier l'éventualité de
généraliser au-delà de la loi en lien avec le travail : qu'est-ce qui est
nécessaire pour couvrir beaucoup plus de domaines ? ». Rien n'est décidé ici :
les seuils sont des indicateurs, Reda tranche. Chaque chiffre porte sa
commande (§8) ; chaque fait externe porte sa source (§9), marqué ✅ vérifié
sur la source primaire le 2026-12-06, 🟡 source secondaire ou mesure faite
par un agent de vérification, ❌ cherché et non trouvé.*

**Sommaire** —
[0. En une page](#0-en-une-page) ·
[1. LEGI entier, mesuré](#1-legi-entier-mesuré) ·
[2. Audit de généricité du code](#2-audit-de-généricité-du-code) ·
[3. Ce que « applicable » veut dire hors du droit du travail](#3-ce-que--applicable--veut-dire-hors-du-droit-du-travail) ·
[4. Les autres fonds](#4-les-autres-fonds) ·
[5. Concurrence](#5-concurrence--où-la-largeur-est-déjà-couverte) ·
[6. Ce qui est nécessaire, trois trajectoires](#6-ce-qui-est-nécessaire-trois-trajectoires) ·
[7. Ce qui n'a pas pu être vérifié](#7-ce-qui-na-pas-pu-être-vérifié) ·
[8. Reproduire](#8-reproduire) ·
[9. Sources](#9-sources) ·
[10. Mesures d'élargissement](#10-mesures-délargissement-eval-04) ·
[Annexe A. Décision proposée](#annexe-a--décision-proposée-à-numéroter-non-enregistrée)

---

## 0. En une page

1. **LEGI entier, c'est 1 849 992 rédactions d'articles dans 151 218
   textes**, dont 108 codes (527 129 rédactions) et 151 110 textes non
   codifiés (arrêtés, décrets, lois). Base estimée : **11,7 Go** (12,1 Go en
   corrigeant le biais mesuré du modèle), soit **38 fois le Code du travail**
   (0,31 Go). Ajouté à la base actuelle, ≈ 13,8 Go : presque tout ce que
   `/var` a de libre (15 à 17,6 Go selon l'heure), et plus aucune place pour
   la copie de base qu'a chaque agent (décision 0006). Les textes non
   codifiés en font les deux tiers (7,5 Go).
2. **Le modèle de taille est validé hors échantillon** : un build réel du
   Code de la sécurité sociale et du Code de l'action sociale et des
   familles donne 476 Mo pour 459 Mo prédits (−3,5 %), et le même nombre de
   nœuds et de chroniques que l'inventaire, à l'unité.
3. **Le piège qui fonde le projet ne se transpose pas tel quel.** Dans
   LEGI, l'entrée en vigueur est dans les données (`DATE_DEBUT`,
   `VIGUEUR_DIFF`) ; la clé (code, numéro) est fiable à une date sur le Code
   du travail (0,7 % de numéros qui mêlent deux articles, contre 76,2 % pour
   (IDCC, numéro) dans KALI). Les chroniques à plusieurs rédactions sont
   la règle (45,2 % dans les codes en vigueur, 75,8 % dans le CGI, jusqu'à
   102 rédactions pour un article du Code de procédure pénale) ; c'est du
   volume, pas un trou : d'autres le servent déjà (§5).
4. **Il existe des dimensions d'applicabilité comparables à l'extension,
   absentes du texte de l'article, mais une par domaine** : la rédaction
   applicable outre-mer (compteur « Lifou » : 6 829 rédactions de codes en
   portent un, 14,2 % des rédactions en vigueur du Code monétaire et
   financier) ; le fait générateur en fiscal (« exercices clos à compter
   du… » : 750 rédactions du CGI) ; l'entrée en vigueur « à une date fixée
   par décret » (5 020 rédactions de codes, 614 rédactions datées 2222-02-22
   faute de date connue). **La doctrine fiscale opposable (L. 80 A) demande
   l'historique du BOFiP, qui n'est pas en données ouvertes** : le jeu ouvert
   ne donne que la version en vigueur (vérifié sur l'API).
5. **Les assemblages ne sont pas fermés** : des citations qu'un code fait vers
   un *autre* code, 36,1 % restent dans l'assemblage « social complet »,
   27,7 % dans le fiscal, 22,0 % dans « commerce et sociétés ». En revanche,
   les codes citent surtout des codes (83,4 % de leurs citations) ; 11,4 %
   seulement visent des lois, décrets, ordonnances ou arrêtés non codifiés.
6. **Ce que KALI cite de LEGI** : 99 176 liens vers 50 codes ; le Code du
   travail en reçoit 84,0 %, le Code de la sécurité sociale 10,5 %. Ajouter
   la sécurité sociale et l'action sociale porte la couverture à 95,0 %.
7. **Le code est générique là où l'avantage ne l'est pas** : miroir,
   schémas, cookbook, étage 3, FTS, accès en lecture seule se transposent ;
   étage 2, opposabilité de `pit` et vérité du banc, non ; `Scope` v2
   (DATA-10, intégré depuis) dit le niveau et des rattachements typés, mais
   le territoire y reste une chaîne (`geo`). Deux
   défauts bloquent avant toute largeur : l'idempotence par nom d'archive
   (on ne peut pas ajouter un code à une base sans rejouer LEGI) et l'étage 3
   qui recalcule toute la base à chaque build.

**Recommandation, en indicateurs** (§6.4) : ne pas ingérer LEGI entier ;
fermer la verticale sociale par l'assemblage « social complet » (mesuré :
+0,48 Go, +11 min de build, couverture des liens KALI vers les codes de
84,0 à 95,0 %) ; avant toute autre largeur, deux mesures sans ingestion,
une session chacune : la résolution des compteurs Lifou, et le fait
générateur fiscal. Le fiscal « avec BOFiP » n'est pas faisable pour le passé
depuis les données ouvertes.

---

## 1. LEGI entier, mesuré

### 1.1 Méthode

`juris/corpus/legi_inventaire.py` lit les 32 archives LEGI du miroir
(instantané du 2026-11-08, 31 deltas jusqu'au 2026-12-05) **en flux, sans
extraction ni base**, par `Mirror.iter_members`. Rejeu : les deltas d'abord,
en gardant le dernier état de chaque chemin touché et leurs listes de
suppression (1 539 fichiers, 92 répertoires), puis l'instantané, en sautant ce
que les deltas remplacent (44 535 fichiers) ou suppriment (536 fichiers sous
un répertoire supprimé). Chaque fichier compte une fois, dans son dernier
état publié. Les arêtes sont comptées par les règles de `LegiParser`
(test : égalité sur chaque fixture), les chroniques par le plus petit
identifiant de `VERSIONS/LIEN_ART`.

Un passage : **733 s** puis **557 s** (deux passages, machine plus ou moins
chargée ; mêmes nombres à l'unité), six processus de lecture, **1,17 Go** de
mémoire au plus ; 2 822 056 fichiers de l'instantané et 81 524 des deltas ;
10,1 Go de XML décompressé (hors `eli/`, 415 119 fichiers d'alias ELI, non
lus). Le second passage ajoute le sens des liens de citation (§1.5).

**Contrôle sur ce que la base connaît déjà.** Pour le Code du travail,
l'inventaire rend exactement les nombres de la base d'intégration (§2.7 de
[`02`](02_these_et_architecture.md)) : 42 326 rédactions, 10 631
subdivisions, 21 914 chroniques, 10 632 à plusieurs rédactions, 23 pour la
plus longue, 11 602 en vigueur au 2026-12-06. Les arêtes sont surestimées de
1,6 % (439 962 contre 433 083 : les doublons que la base fusionne).

### 1.2 Le fonds en chiffres

| Famille (nature du texte) | Textes | Rédactions d'articles | En vigueur au 2026-12-06 | Chroniques | …à plusieurs rédactions | Subdivisions | Texte | Arêtes (est.) | Base estimée |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| codes en vigueur | 76 | 509 887 | 165 405 | 252 659 | 114 261 (45,2 %) | 107 082 | 631 Mo | 5 245 881 | 4 050 Mo |
| codes abrogés (`code_non_vigueur`) | 32 | 17 242 | 0 | 11 371 | 3 675 | 4 220 | 12 Mo | 88 504 | 93 Mo |
| arrêtés | 90 261 | 656 865 | 317 870 | 547 768 | 64 898 (11,8 %) | 68 191 | 974 Mo | 1 985 098 | 4 004 Mo |
| décrets | 55 398 | 535 922 | 176 772 | 433 659 | 60 057 (13,8 %) | 53 157 | 430 Mo | 2 240 510 | 2 764 Mo |
| lois | 3 668 | 99 224 | 27 378 | 81 243 | 9 235 | 12 503 | 94 Mo | 608 806 | 592 Mo |
| ordonnances | 1 458 | 26 813 | 9 019 | 22 651 | 2 218 | 4 684 | 19 Mo | 179 008 | 156 Mo |
| autres (lois organiques, délibérations, Constitution…) | 325 | 4 039 | 1 505 | 3 452 | 359 | 504 | 5 Mo | 20 317 | 25 Mo |
| **total** | **151 218** | **1 849 992** | **697 949** | **1 352 803** | **254 703 (18,8 %)** | **250 341** | **2 164 Mo** | **10 368 124** | **11 685 Mo** |

À noter dans la source, sans le corriger :

- **243 351 rédactions de textes non codifiés n'ont pas d'`ETAT`** (18,4 %
  d'entre elles) ; leur vigueur ne se lit que sur les dates.
- 108 codes au total ; trois répertoires de code portent deux fichiers
  `texte/version` (Code rural, Code des pensions militaires d'invalidité,
  Code de la Légion d'honneur).
- Les rédactions qui entrent en vigueur après le 2026-12-06 : 8 251 dans les
  codes, 2 489 dans les textes non codifiés ; **614 sont datées
  `2222-02-22`**, la date que la source donne quand l'entrée en vigueur n'est
  pas encore fixée (270 dans les codes).
- États (codes) : `MODIFIE` 245 375, `VIGUEUR` 160 193, `ABROGE` 87 236,
  `TRANSFERE` 12 632, `VIGUEUR_DIFF` 7 930, `MODIFIE_MORT_NE` 6 131,
  `ABROGE_DIFF` 5 196, `PERIME` 2 122, `ANNULE` 215, et deux états absents
  de `LegalState` : `DISJOINT` 84, `DEPLACE` 14.

### 1.3 Les codes

Les 25 plus gros codes, et ceux des assemblages (§1.6). « % multi » : part des
chroniques à plusieurs rédactions. Base estimée par le modèle du §1.6.

| Code | `LEGITEXT` | Rédactions | En vigueur | Chroniques | % multi | Plus longue | Premier début | Arêtes | Base (Mo) |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|
| Code de la santé publique | 000006072665 | 48 330 | 13 679 | 23 332 | 52,1 | 27 | 1953-10-07 | 487 081 | 355 |
| Code du travail | 000006072050 | 42 326 | 11 602 | 21 914 | 48,5 | 23 | 1973-01-03 | 439 962 | 306 |
| Code de la sécurité sociale | 000006073189 | 34 204 | 7 419 | 12 234 | 60,7 | 50 | 1961-01-12 | 601 686 | 358 |
| Code rural et de la pêche maritime | 000006071367 | 33 729 | 9 826 | 16 062 | 52,2 | 21 | 1979-12-01 | 242 938 | 216 |
| Code général des impôts | 000006069577 | 23 355 | 2 405 | 4 552 | **75,8** | **98** | 1950-04-30 | 458 740 | 338 |
| Code de l'environnement | 000006074220 | 19 469 | 7 276 | 9 549 | 49,9 | 40 | 2000-09-21 | 225 531 | 173 |
| Code de procédure pénale | 000006071154 | 19 431 | 4 635 | 10 448 | 33,8 | 102 | 1957-12-31 | 159 537 | 132 |
| Code général des collectivités territoriales | 000006070633 | 18 670 | 6 610 | 9 095 | 45,8 | 33 | 1996-02-24 | 173 613 | 145 |
| Code monétaire et financier | 000006072026 | 18 429 | 5 323 | 7 197 | 56,6 | 35 | 2001-01-01 | 279 318 | 191 |
| Code de commerce | 000005634379 | 18 058 | 7 277 | 8 898 | 49,1 | 91 | 2000-09-21 | 174 144 | 146 |
| Code des transports | 000023086525 | 14 481 | 9 273 | 9 958 | 28,7 | 20 | 2010-12-01 | 97 680 | 91 |
| Code de la construction et de l'habitation | 000006074096 | 14 331 | 4 122 | 6 447 | 51,0 | 27 | 1977-03-10 | 161 944 | 125 |
| Code de l'éducation | 000006071191 | 13 014 | 5 055 | 6 325 | 48,6 | 59 | 2000-06-22 | 168 297 | 121 |
| Code de l'urbanisme | 000006074075 | 10 311 | 2 458 | 4 462 | 51,7 | 28 | 1973-01-03 | 110 109 | 80 |
| Code de l'action sociale et des familles | 000006074069 | 10 277 | 3 692 | 4 670 | 54,8 | 28 | 2000-12-23 | 155 778 | 101 |
| Code des assurances | 000006073984 | 8 782 | 2 389 | 3 684 | 52,2 | 33 | 1976-07-11 | 89 148 | 71 |
| Code de la défense | 000006071307 | 8 433 | 3 435 | 4 467 | 45,5 | 23 | 2004-12-21 | 73 898 | 61 |
| Code de la sécurité intérieure | 000025503132 | 7 003 | 2 929 | 3 195 | 47,7 | 46 | 2012-05-01 | 72 580 | 61 |
| Code de l'entrée et du séjour des étrangers… | 000006070158 | 6 703 | 2 498 | 3 999 | 34,9 | 14 | 2005-01-19 | 50 446 | 50 |
| Code civil | 000006070721 | 6 395 | 2 899 | 3 540 | 51,4 | 11 | 1803-03-27 | 44 809 | 34 |
| Code de la consommation | 000006069565 | 6 371 | 2 092 | 3 790 | 39,0 | 22 | 1993-07-27 | 55 340 | 45 |
| Code de l'énergie | 000023983208 | 6 255 | 3 226 | 3 750 | 36,2 | 25 | 2011-06-01 | 53 221 | 45 |
| Code général des impôts, annexe III | 000006069574 | 5 082 | 1 109 | 2 205 | 51,1 | 30 | 1950-04-30 | 25 534 | 32 |
| Code des impositions sur les biens et services | 000044595989 | 4 777 | 1 785 | 3 919 | 14,9 | 13 | 2022-01-01 | 21 677 | 24 |
| Code des douanes | 000006071570 | 3 489 | 1 428 | 2 229 | 20,8 | 33 | 1949-01-01 | 43 852 | 33 |
| Livre des procédures fiscales | 000006069583 | 3 423 | 919 | 1 219 | 60,0 | 27 | 1938-06-01 | 29 917 | 25 |

Les 108 codes sont dans `rapport` (§8). Pour mémoire, KALI : 7,0 % de
chroniques à plusieurs rédactions (§2.3 de `02`).

**Lecture.** Le versionnement est plus dense hors du travail qu'en droit du
travail, et beaucoup plus que dans KALI : trois chroniques du CGI sur quatre
ont plusieurs rédactions. Mais LEGI les publie datées et liées : c'est une
affaire de volume, que l'étage 3 traite sans changement (vérifié sur deux
codes, §1.6), pas un trou de la source.

### 1.4 La clé (code, numéro)

Mesurée sur le seul Code du travail (§2.7 de `02`) : 78 numéros sur 10 628
(0,7 %) mêlent plusieurs articles, la clé est fiable à une date et se rompt
le 2008-05-01 (recodification), que les concordances de la source relient.
**Elle n'est pas mesurée ici pour les autres codes** : la mesure demande la
base (`cle_code_numero`), et aucun autre code n'y est. Les recodifications
connues (CGI et ses annexes, ancien et nouveau Code forestier, Code minier,
Code de la consommation de 2016) feraient la même rupture ; c'est à mesurer à
l'ingestion, pas à supposer.

> Mesurée depuis, à l'ingestion (DATA-14, §2.7 bis de `02`) : 95 numéros sur
> 7 407 (1,3 %) mêlent des chroniques pour la sécurité sociale, 10 sur 2 584
> (0,4 %) pour l'action sociale ; aucune rupture comparable au 1er mai 2008.

### 1.5 Liens entre codes, et ce que KALI cite

Un lien `CITATION` d'une rédaction porte un sens : `source`, elle cite le
texte lié ; `cible`, elle en est citée (vérifié sur la fixture de
l'art. L. 6122-1 : son texte cite l'art. L. 214-13 du code de l'éducation, et
le lien vers lui est `source`). Seules les citations `source` sont des
renvois à résoudre ; les chiffres ci-dessous ne comptent qu'elles. Une
première version de ce paragraphe mêlait les deux sens et concluait qu'« un
tiers des citations des codes sort vers des textes non codifiés » : c'était
faux, la part venait surtout des arrêtés et décrets qui citent les codes.

**Les codes citent surtout des codes.** Les 76 codes en vigueur font
938 067 citations (toutes rédactions) : 83,4 % vers un code, 5,4 % vers un
décret, 4,6 % vers une loi, 1,3 % vers une ordonnance, 0,1 % vers un arrêté,
5,2 % sans nature (lien sans cible). Le Code du travail : 94,9 % vers un
code ; le CGI : 64,9 % vers un code, 10,6 % vers une loi, 21,9 % sans
nature. En sens inverse, les codes sont cités 2 645 872 fois, dont 34,0 % par
des arrêtés et des décrets. **Une base des seuls codes résoudrait donc
l'essentiel des renvois des codes** ; les textes non codifiés (les deux tiers
de LEGI, §1.2) servent surtout à savoir qui applique un code, pas ce qu'il
dit.

Paires de codes les plus liées (citations faites par le premier) :

| De | Vers | Citations |
|---|---|---:|
| Code de la sécurité sociale | Code du travail | 5 810 |
| Code de procédure pénale | Code pénal | 5 090 |
| Code de la sécurité sociale | Code de la santé publique | 4 558 |
| CGI, annexe III | Code général des impôts | 3 921 |
| Code rural et de la pêche maritime | Code de la sécurité sociale | 3 260 |
| Code général des impôts | Code monétaire et financier | 3 036 |
| Code général des impôts | Code du travail | 2 809 |
| Code général des impôts | Code de la sécurité sociale | 2 595 |
| Code général des impôts | Code de la construction et de l'habitation | 2 553 |
| Code monétaire et financier | Code de commerce | 2 464 |

**Fermeture des assemblages.** Part des citations faites par un code de
l'assemblage vers un *autre* code qui restent dans l'assemblage (les
citations d'un code vers lui-même, majoritaires, sont à part) :

| Assemblage | Citations d'un code vers lui-même | vers un autre code de l'assemblage | vers un code hors de l'assemblage | Fermeture |
|---|---:|---:|---:|---:|
| social complet (travail, sécurité sociale, action sociale) | 130 089 | 12 662 | 22 384 | **36,1 %** |
| fiscal (CGI et annexes, LPF, CIBS, douanes) | 41 871 | 11 166 | 29 168 | **27,7 %** |
| commerce et sociétés (commerce, monétaire et financier) | 72 657 | 3 061 | 10 851 | **22,0 %** |
| urbanisme et construction | 32 987 | 1 437 | 9 410 | **13,2 %** |
| consommation ; santé publique ; environnement (un code chacun) | 6 974 ; 57 537 ; 26 448 | 0 | 2 540 ; 8 264 ; 6 429 | 0 % |

Les citations internes dominent (78,8 % pour le social complet, en comptant
toutes les citations vers un code) ; mais un assemblage de quelques codes ne
résout pas lui-même la plupart de ses renvois vers **d'autres** codes : la
sécurité sociale renvoie presque autant à la santé publique (4 558) qu'au
travail (5 810). Ce n'est pas un défaut de l'idée d'assemblage, c'est sa
limite mesurée : un renvoi hors assemblage doit être **dit non résolu**,
comme l'étage 4 le fait.

**Ce que KALI cite de LEGI.** Dans les XML KALI (308 197 articles, dernier
état), 53 359 articles (17,3 %) portent 99 176 liens vers **50 codes** :

| Code cité par les conventions | Liens | Articles KALI | Part des liens |
|---|---:|---:|---:|
| Code du travail | 83 316 | 46 280 | 84,0 % |
| Code de la sécurité sociale | 10 424 | 6 857 | 10,5 % |
| Code civil | 599 | — | 0,6 % |
| Code monétaire et financier | 495 | — | 0,5 % |
| Code de l'action sociale et des familles | 428 | 392 | 0,4 % |
| Code général des impôts | 407 | — | 0,4 % |
| 44 autres codes | 3 507 | — | 3,5 % |

Avec la sécurité sociale et l'action sociale, la base couvrirait **95,0 %**
des liens KALI vers un code (84,0 % aujourd'hui) ; le reste s'éparpille sur
47 codes.

### 1.6 Taille de base : modèle, validation, budget disque

**Modèle.** `ModeleTaille` additionne, par unité, ce qu'occupent les tables et
les index de la base (`store.py`, FTS compris), avec des coefficients lus par
`calibrer()` sur la base d'intégration (2 413 568 000 octets, 516 281 nœuds,
1 640 558 arêtes ; `dbstat`, en lecture seule) :

| Coefficient | Valeur | Lu sur |
|---|---:|---|
| pages de `nodes` / octets des lignes | 1,277 | table `nodes` entière |
| ligne d'une rédaction LEGI hors texte (provenance, chemin, parents…) | 1 229 octets | 42 326 rédactions du Code du travail ; dont 564 de provenance JSON |
| ligne d'une subdivision LEGI | 1 188 octets | 10 631 subdivisions |
| index de `nodes`, `changelog` et son index, par nœud | 377 octets | base entière |
| table `edges` et ses trois index, par arête | 325 octets | base entière |
| index plein texte, par octet de texte d'article | 0,546 | base entière |

Appliqué au Code du travail, il rend 306 Mo : c'est l'étalon (§2.7 de `02`,
52 958 nœuds, ≈ 0,3 Go). Dans LEGI entier, le poids se répartit à peu près
en tiers : texte et son index (3,9 Go), structure des nœuds (4,4 Go, dont la
provenance JSON répétée sur chaque nœud), arêtes (3,4 Go).

**Validation hors échantillon.** Build réel, dans une base jetable sous le
scratchpad, d'une déclaration limitée au Code de la sécurité sociale et au
Code de l'action sociale et des familles (même étages que
`legi_code_travail_v1`) :

| | Inventaire et modèle | Build réel | Écart |
|---|---:|---:|---:|
| nœuds | 52 861 | 52 861 | 0 |
| chroniques ; à plusieurs rédactions | 16 904 ; 9 979 | 16 904 ; 9 979 | 0 |
| arêtes | 757 464 | 744 423 | +1,75 % |
| base | 459,0 Mo | 475,9 Mo | **−3,5 %** |
| durée | — | 658 s (dont la lecture de LEGI entier ; en concurrence avec l'inventaire) | — |
| chroniques qui se chevauchent (seuil `== 0`) | — | 189, non tenu ; 100 % consignées | — |

Le modèle sous-estime d'environ 3,5 % ; les estimations ci-dessous sont
données telles que le modèle les rend, la borne haute en plus quand elle
compte.

**Tailles estimées.**

| Périmètre | Rédactions | En vigueur | Base estimée |
|---|---:|---:|---:|
| Code du travail (en base) | 42 326 | 11 602 | 0,31 Go |
| social complet : + sécurité sociale + action sociale | 86 807 | 22 713 | 0,77 Go (**+0,48 Go mesuré**) |
| fiscal : CGI et annexes I à IV, LPF, CIBS, douanes | 46 514 | 8 870 | 0,49 Go |
| commerce et sociétés : commerce, monétaire et financier | 36 487 | 12 600 | 0,34 Go |
| consommation | 6 371 | 2 092 | 0,04 Go |
| santé publique | 48 330 | 13 679 | 0,36 Go |
| environnement | 19 469 | 7 276 | 0,17 Go |
| urbanisme et construction | 24 642 | 6 580 | 0,20 Go |
| **les sept assemblages ensemble** | 268 620 | 73 810 | **2,4 Go** |
| tous les codes (108) | 527 129 | 165 405 | 4,1 Go |
| textes non codifiés | 1 322 863 | 532 544 | 7,5 Go |
| **LEGI entier** | 1 849 992 | 697 949 | **11,7 Go (12,1 Go borne haute)** |

**Budget disque, le 2026-12-06.** `/var` : 15 à 17,6 Go libres selon l'heure
(`df`). À 22 h 25, `derived/` pèse 6,47 Go : base de référence 1,64 Go, base
d'intégration 2,42 Go, copie de DATA-11 2,41 Go (celle de DATA-10, 2,32 Go,
avait disparu) ; archives : 2,11 Go (`raw/`). LEGI entier ajouté à la base d'intégration la
porterait à **≈ 13,8 Go** (14,2 en borne haute) : une seule base occuperait
presque tout `/var`, et le mode de travail de la décision 0006 (une copie de
la base par agent) deviendrait impossible. `/home` a 349 Go libres (`df`) :
la règle de `CLAUDE.md` (« `/home` est saturé ») date d'un état où il
l'était ; déplacer `derived/` est une décision à prendre, pas une contrainte
physique. Les sept assemblages (2,4 Go) tiennent sur `/var`, copies
comprises si l'on n'en garde que deux.

**Temps de build.** Mesurés : le passage de l'inventaire sur LEGI entier
(lecture et analyse de tous les XML, sans écriture) 733 s ; le build du Code
du travail 7 min 05 s (§2.7 de `02`) ; celui de la sécurité sociale et de
l'action sociale 658 s, machine chargée. Le build de LEGI entier n'est
**pas mesuré** ; par proportion au build complet de KALI (6 min 30 s pour
463 323 nœuds et 1 093 384 arêtes, `CLAUDE.md`), il prendrait de 30 min
(proportion des nœuds, ×4,9) à 60 min (proportion des arêtes, ×9,5), plus
l'étage 3 qui, à chaque delta quotidien, recalcule les chroniques de toute
la base (§2).

### 1.7 Marqueurs d'applicabilité dans les codes

Bornes lexicales (`MARQUEURS` de `legi_inventaire.py`), sur les rédactions
des 76 codes en vigueur ; « en vigueur » : au 2026-12-06. Un marqueur dit où chercher,
pas ce qui s'applique.

| Marqueur | Ce qu'il repère | Rédactions | …en vigueur |
|---|---|---:|---:|
| `tm_om` | rangée sous une subdivision dont l'intitulé nomme l'outre-mer ou une collectivité | 44 283 | 14 354 |
| `texte_om` | le texte nomme l'outre-mer ou une collectivité | 43 958 | 12 534 |
| `texte_applicable_om` | « est applicable en Nouvelle-Calédonie… » : mention expresse | 12 471 | 2 300 |
| `texte_lifou` | « dans sa rédaction résultant de… » : compteur Lifou | 6 829 | 1 662 |
| `texte_am`, `tm_am` | Alsace, Moselle, Bas-Rhin, Haut-Rhin (texte ; intitulé) | 2 534 ; 1 590 | 552 ; 646 |
| `texte_corse` | Corse | 4 352 | 915 |
| `nota` | un `NOTA` non vide | 96 167 | 40 411 |
| `nota_eev` | le `NOTA` parle d'entrée en vigueur ou de prise d'effet | 61 761 | 30 664 |
| `nota_date_decret` | « à une date fixée par décret », décret d'application | 5 020 | 2 104 |
| `nota_transitoire` | « demeure applicable », « transitoire »… | 1 661 | 499 |
| `texte_renvoi_decret` | « un décret en Conseil d'État fixe… » | 63 645 | 15 998 |
| `texte_ue` | directive, règlement (UE), Parlement européen | 13 115 | 4 334 |

Par code, la dimension territoriale est très inégale : 756 des 5 323
rédactions en vigueur du Code monétaire et financier (14,2 %) portent un
compteur Lifou, contre 3 sur 11 602 pour le Code du travail et 2 sur 2 405
pour le CGI. Inversement, le Code du travail a 175 rédactions sous une
subdivision Alsace-Moselle (art. L. 3134-1 et suivants), la sécurité sociale
253 (régime local).

LEGI porte aussi des liens typés que l'étage 1 ignore : `SPEC_APPLI`
(« champ d'application spécifique », 87 087 liens), `TXT_ASSOCIE` (46 590,
dont des instructions fiscales désignées par leur seul libellé),
`PILOTE_SUIVEUR` (4 891 : un article de code qui reproduit celui d'un autre
code), `APPLICATION` (424 seulement : le lien décret → loi vit dans le JORF,
§4).

`SPEC_APPLI` est le plus proche, dans la source, d'une métadonnée
d'applicabilité : il pointe de l'article vers la disposition qui règle sa
date d'effet ou son champ (« Ordonnance 98-774 1998-09-02 art. 15 *champ
d'application territoriale - TOM - Mayotte* »). Lu sur l'instantané (`liens`,
387 s) : 88 767 liens, 36 032 dans 23 320 fichiers de codes, 52 735 dans
29 958 fichiers de textes non codifiés. **Seuls 7 108 (8,0 %) portent une
annotation**, en texte libre : « date d'effet » 1 017, « champ
d'application » 617, « dispositions non applicables aux communes des
départements de la Guadeloupe… » 330, « … de la Moselle, du Bas-Rhin… »
175 ; au total 1 641 annotations nomment l'outre-mer, 204 l'Alsace-Moselle.
Le lien dit où lire l'applicabilité, pas ce qu'elle est.

**Le fait générateur, dans le `NOTA`** (instantané du 2026-11-08,
`nota`, onze codes) :

| Code | Rédactions | à `NOTA` | « exercices clos/ouverts » | « au titre de » (année, imposition) | fait générateur, opérations, cessions | contrats ou instances en cours | date fixée par décret |
|---|---:|---:|---:|---:|---:|---:|---:|
| Code général des impôts | 23 355 | 8 025 (34,4 %) | **750** (261 en vigueur) | **598** (86) | **495** (64) | 13 | 244 (33) |
| Livre des procédures fiscales | 3 419 | 894 | 16 | 19 | 32 | 7 | 26 |
| Code des impositions sur les biens et services | 4 772 | 3 225 | 0 | 0 | 99 (80) | 0 | 32 |
| Code de commerce | 18 039 | 3 764 | 271 (74) | 2 | 42 | **320** (230) | 167 |
| Code de la consommation | 6 371 | 1 140 | 0 | 0 | 0 | **231** (91) | 16 |
| Code du travail | 42 305 | 7 897 | 37 | 13 | 11 | 126 (55) | 277 (134) |
| Code de la sécurité sociale | 34 198 | 6 888 | 15 | 1 | 21 | 70 | 439 (149) |
| Code de la santé publique | 48 310 | 5 535 | 0 | 0 | 86 | 33 | 636 (226) |

Exemple (CGI, art. 38, `NOTA`) : « Loi n° 2005-1720 du 30 décembre 2005,
art. 39 III : Ces dispositions s'appliquent aux opérations réalisées au titre
des exercices clos à compter du 31 décembre 2005. » La règle applicable à une
opération dépend de l'exercice qui la porte, pas de la date de la question :
c'est la forme fiscale de « en vigueur n'est pas applicable ». L'union des
trois motifs fiscaux n'est pas comptée (entre 750 et 1 843 rédactions du CGI).

---

## 2. Audit de généricité du code

Question : si l'on ajoutait demain la sécurité sociale, ou le fiscal, qu'est-ce
qui marcherait sans changement ? Lu dans le code intégré (`f6cdf3f`), et
éprouvé par le build réel de deux codes (§1.6), qui a tourné avec la
déclaration de `legi_code_travail_v1` où seul `params.textes` changeait.
**DATA-10 a été intégré au dépôt principal pendant l'étude** (décision
0010, proposée) : `Scope` v2 avec `nodes.niveau`, rattachements typés et
sourcés (`conteneur`, `texte_attache`, `brochure`, `code`, `entreprise`
réservé), `pit --code`, `code` servi par les outils MCP ; relu en lecture
seule dans le dépôt principal le 2026-12-07. Les lignes concernées en
tiennent compte ; le reste du tableau décrit `f6cdf3f`.

| Composant | Fichiers | Générique ? | Propre au travail ou à KALI | À changer pour la largeur |
|---|---|---|---|---|
| Miroir, registre SHA-256, lecture en flux | `juris/corpus/dila.py` | **oui, pour la DILA** | rien ; `BASE_URL` et les noms d'archives sont ceux de la DILA | une source hors DILA (BOFiP, EUR-Lex, GPU) demande un autre acquéreur ; `Fond` n'a ni `ACCO`, ni `DOLE`, ni `BOFIP` (`acco_releve.py` contourne par `FondHorsSchema`) |
| `Validity`, `Provenance`, `anomalies`, `TextSpan`, `LegalState` | `juris/schemas/common.py` | **oui** | `LegalState.is_extended` | `DISJOINT`, `DEPLACE` (98 rédactions de codes) tombent en `INCONNU` ; `EdgeKind` n'a pas d'`APPLICATION` |
| `Scope` | `juris/schemas/norm.py` | **en partie, depuis DATA-10 (intégré)** | v1 : `idcc`, `extended`, `extension_validity`. v2 : niveau de la norme (`niveau_kali`, `niveau_legi`), rattachements typés et sourcés, dont `code` pour LEGI ; l'extension reste propre à KALI | le territoire reste `geo`, une chaîne (`APPLI_GEO` : `NATIONAL`, `REGIONAL…`). Pour la largeur, il faut un **territoire typé** (métropole, Alsace-Moselle, chaque DROM, chaque COM, Nouvelle-Calédonie) et une applicabilité par territoire **qui a sa propre rédaction et sa propre validité** (compteur Lifou, §3) : un type de rattachement de plus, daté |
| `NormNode` hors `Scope` | `juris/schemas/norm.py` | presque | `nature`, `brochures` ; `citation()` affiche « (étendu) » | rien de bloquant |
| Colonnes de `nodes` | `juris/cookbook/store.py` | en partie | huit colonnes KALI (`idcc`, `extended`, `ext_start`, `ext_end`, `ext_source`, `ext_texte`, `nature`, `brochures`), `idx_nodes_idcc` | les rattachements de DATA-10 (intégré) évitent une colonne par dimension ; la provenance JSON répétée par nœud pèse 564 octets par rédaction LEGI, un tiers de la base de LEGI entier avec le chemin et les parents (§1.6) |
| Déclaration de cookbook | `juris/cookbook/declaration.py`, `cookbooks/*/` | **oui** | — | `for_fond` exige une seule déclaration par fonds : les assemblages passent par `build --cookbook` |
| Rejeu et idempotence | `juris/cookbook/run.py`, `Store.archive_done` | **oui, à périmètre constant** | — | **l'idempotence est par nom d'archive, pas par (archive, périmètre)** : ajouter un code à une base qui a rejoué LEGI ne fait rien sans `--force`, c'est-à-dire sans rejouer les 32 archives. Préalable à tout assemblage qu'on enrichit |
| Étage 1 KALI | `stages/stage1_kali.py` | non | tout | — |
| Étage 1 LEGI | `stages/stage1_legi.py` | **oui, pour quelques textes** : aucun code nommé en dur | `_num_forme` (mesures du Code du travail) | `in_scope` teste chaque répertoire déclaré par sous-chaîne, linéaire en nombre de textes : impraticable pour 151 218 textes, il faut une table ou un mode « tout le fonds ». `NOTA` non ingéré ; `SPEC_APPLI`, `CREE`, `CODIFICATION`, `TRANSFERT`, `PILOTE_SUIVEUR` sans arête |
| Étage 2 : opposabilité datée | `stages/stage2_extension.py` | **non : c'est l'étage de KALI** | libellés d'extension, arrêtés, JORF | ne se transpose pas ; ce qui en tient lieu ailleurs est une autre dimension (§3) |
| Étage 3 : chroniques | `stages/stage3_chronicle.py` | **oui**, éprouvé sur trois codes | la mesure de contrôle compte la clé `(idcc, num)` | recalcule **toute la base** à chaque build (union-find en mémoire sur toutes les arêtes `remplace_version`) : le coût d'un delta quotidien croîtrait avec LEGI entier |
| Étage 4 : renvois | `stages/stage4_renvois.py` | **non, aujourd'hui** | `CODE_DU_TRAVAIL` en constante, sources `kali_%`, grammaire « du code du travail », « C. trav. » | une table nom de code → `LEGITEXT`, des sources LEGI → LEGI, la même règle (l'article plutôt que la rédaction citée, résolu à la date) ; KALI cite 50 codes (§1.5) |
| Rattachement par brochure | `cookbook/rattachement.py` | non | tout | — |
| Index plein texte | `juris/query/fts.py` | **oui** : tous les articles, tous fonds | — | sa taille suit le texte (0,55 octet par octet de texte) |
| Requête *point-in-time* | `juris/query/pit.py` | **à moitié** | filtre `idcc`, `_OPPOSABILITY` = extension, `Census` par IDCC ; `pit --code` depuis DATA-10 (intégré) | la vigueur (intervalle, fenêtres d'anomalies, FTS après les filtres) est générique ; l'opposabilité doit devenir une fonction de la dimension du domaine |
| Lecture, sorties typées | `juris/query/lecture.py`, `sorties.py` | à moitié | `Extension`, `HorsConvention`, `AccordLie` ; `code` servi depuis DATA-10 (intégré) | une sortie qui dise la dimension d'applicabilité du domaine, comme `Extension` le fait pour KALI |
| Contrat d'outils MCP | `juris/serve/outils.py` | **a survécu à DATA-10** : `code` servi (exclusif d'`idcc`), `textes_attaches` ajouté sans changer `VERSION_OUTILS` | les descriptions parlent de conventions | un argument de territoire, et de date du fait générateur en fiscal ; `VERSION_OUTILS` change alors |
| Skill | `.claude/skills/juris/SKILL.md` | non | KALI, IDCC, adhésion | une skill par domaine, ou une skill à sections |
| Banc *point-in-time* | `juris/eval/` (`corpus_xml.py`, `truth.py`, `questions.py`) | **non** | vérité relue dans les XML KALI, règles d'extension et d'adhésion, strates par IDCC | la méthode se transpose (vérité relue dans les XML, sans la base) ; les règles non : un banc par domaine et par dimension |
| Ligne de commande | `scripts/juris.py` | à moitié | `--idcc`, `pit --fond kali` | suit `Lecture` |

> Levées depuis : l'idempotence par nom d'archive (DATA-14, décision 0016 :
> par archive et par texte) ; une seule déclaration par fonds (DATA-15,
> décision 0024 : des déclarations **sœurs**, périmètres disjoints, rejouées
> ensemble en une passe par archive ; `legi_fiscal_v1` à côté de
> `legi_social_v1`). Mesures au §2.9 de `02`.

**Lecture.** Le socle est générique ; ce qui ne l'est pas est exactement ce
qui fait l'avantage mesuré : l'étage 2, la dimension d'applicabilité de
`Scope` (DATA-10 a généralisé le niveau et les rattachements, pas le
territoire ni le fait générateur), l'opposabilité de `pit` et la vérité du
banc. Généraliser, c'est réécrire ces quatre pièces **par
domaine**, pas une fois.

---

## 3. Ce que « applicable » veut dire hors du droit du travail

### 3.1 Le critère

L'avantage du projet tient à des métadonnées d'applicabilité absentes du
texte : la date d'extension (0 sur 151 201 articles étendus dans le champ
prévu), le champ d'une convention, une clé de version fausse dans 76,2 % des
cas ambigus (§2.1 et §2.3 de `02`). Une dimension vaut d'être construite dans
un domaine si :

1. **elle change la réponse** : une norme en vigueur ne s'applique pas au cas,
   ou s'y applique dans une autre rédaction ;
2. **elle est absente du texte de l'article et des champs structurés** : elle
   vit dans un autre acte, un autre article, un champ de texte libre ;
3. **elle se reconstruit de façon déterministe depuis une source ouverte**,
   au moins en grande partie. Sans cette condition, le projet ne peut que
   dire « non déterminable ».

### 3.2 Dimension par dimension

| Dimension | Où vit l'information | Absente du texte de l'article ? | Ouverte ? | Mesuré dans LEGI (codes) | Verdict au regard du critère |
|---|---|---|---|---|---|
| **Outre-mer : rédaction applicable** (spécialité législative, art. 74 de la Constitution ; Nouvelle-Calédonie, art. 6-2 de la loi organique 99-209 : « mention expresse » ✅) | dans **un autre article** : la mention d'applicabilité et le **compteur Lifou** (« applicable en Polynésie française dans sa rédaction résultant de la loi n° … », Guide de légistique, fiche 3.6.1 ✅ ; tableaux « dispositions applicables / dans leur rédaction résultant de », art. L. 950-1 du code de commerce ✅) | **oui** : l'article modifié ne dit pas qu'il ne s'applique pas, dans sa nouvelle rédaction, à Wallis-et-Futuna | oui (LEGI) ; mais les délibérations locales qui modifient un article de code ne sont pas signalées par Légifrance (Sénat, rapport 759, 2025 ✅) | 6 829 rédactions à compteur (1 662 en vigueur) ; 12 471 mentions expresses (2 300) ; 44 283 sous une subdivision outre-mer (14 354) ; Code monétaire et financier : 14,2 % des rédactions en vigueur | **remplit les trois conditions**, sous réserve de la troisième : la résolution « rédaction résultant de la loi n° X » par les liens `MODIFIE` de LEGI (qui portent `numtexte`) **n'est pas mesurée**. Analogue direct de l'étage 2 : une date (ici une rédaction) écrite en texte libre ailleurs que sur l'article. Personne ne l'expose ❌ ; Légifrance ne rend pas les compteurs lisibles (Sénat 2025 ✅) |
| **Alsace-Moselle** | dans les intitulés de subdivision et le texte (« Les dispositions du présent chapitre s'appliquent dans les départements de la Moselle, du Bas-Rhin et du Haut-Rhin », art. L. 3134-1 du code du travail ✅) ; le droit local antérieur à 1918 dans des traductions « purement documentaires » publiées aux recueils des préfectures (Guide de légistique, fiche 3.7.1 ✅) | **non** pour les dispositions codifiées : la subdivision le dit ; oui pour le droit local non consolidé | oui (LEGI) pour le codifié ; aucun jeu ouvert ne balise le droit local ❌ ; le Code du droit local de l'IDL est payant 🟡 | 2 534 rédactions de codes le nomment (552 en vigueur), 1 590 sous une subdivision dédiée (646) ; 590 textes de LEGI le nomment dans leur titre | **ne remplit pas la condition 2** pour le codifié : un filtre par subdivision suffit (comme la brochure situe un accord, décision 0005). Le droit local non consolidé n'est nulle part en données ouvertes |
| **Entrée en vigueur différée** | `DATE_DEBUT` et l'état `VIGUEUR_DIFF` (dans les données) ; « à une date fixée par décret » dans le `NOTA` ; la date `2222-02-22` quand la source ne la connaît pas | **non**, sauf le cas « fixée par décret » | oui ; l'échéancier des décrets d'application est dans DOLE ✅ (« Lorsque des décrets d'application sont prévus, un échéancier permet d'en suivre la programmation et la publication ») | `VIGUEUR_DIFF` 7 930 rédactions de codes ; 8 251 débutent après le 2026-12-06 ; `nota_date_decret` 5 020 (2 104 en vigueur) ; 614 datées `2222-02-22` | **la source date déjà** l'essentiel. Le reste (« fixée par décret ») est un renvoi vers un acte du JORF que DOLE suit : une grammaire du `NOTA` plus un lien DOLE, petite affaire mesurable |
| **Dispositions transitoires, fait générateur** | dans le `NOTA`, en texte libre (« s'appliquent aux exercices clos à compter du… », « aux contrats conclus à compter du… ») | **oui** : la règle applicable dépend d'un fait (exercice, contrat, cession), pas de la date de la question | oui (LEGI) | CGI : 750 « exercices », 598 « au titre de », 495 « opérations, cessions » ; code de commerce : 320 « contrats en cours » ; consommation : 231 | **remplit les trois conditions en fiscal**, si une grammaire du `NOTA` couvre l'essentiel (non mesuré). Elle demande à la question un paramètre de plus : la date du fait générateur, distincte de la date des faits |
| **Doctrine administrative opposable** (fiscal) | BOFiP-Impôts ; art. L. 80 A, 3e alinéa, du LPF : « l'interprétation que l'administration avait fait connaître par ses instructions ou circulaires publiées et qu'elle n'avait pas rapportée à la date des opérations en cause » ✅ ; depuis le 12 septembre 2012, « seuls les commentaires publiés au Bulletin officiel des finances publiques – impôts sont opposables » (BOI 13 A-2-12 ✅) | **oui** : hors de la loi | **en partie** : le jeu ouvert (`bofip-impots`, Licence Ouverte 2.0 ✅) ne contient que la version en cours (« Contenu doctrinal en vigueur au 24/12/2025 », un stock et six flux hebdomadaires en ligne, lus sur l'API le 2026-12-06 ✅) ; `bofip-vigueur` : 9 182 documents, avec `debut_de_validite` de la seule version en vigueur ✅. Les versions passées ne sont que sur le site (« Version en vigueur du 12/09/2012 au 04/03/2020 » ✅) et, avant 2012, sur `bofip-archives` ✅ | — | **la condition 3 manque** : « non rapportée à la date des opérations » exige l'historique, que l'open data ne donne pas. On peut le constituer à partir d'aujourd'hui en cumulant les flux hebdomadaires ; pour le passé, il faudrait lire le site page à page. Personne n'expose cet historique ❌ |
| **Normes locales : PLU** | Géoportail de l'urbanisme : le PLU est publié sur le portail national (art. L. 153-23, I ✅) et exécutoire après publication et transmission au préfet, ou un mois après selon qu'un SCoT est approuvé (II, en vigueur depuis le 2023-01-01 ✅) ; 12 820 documents d'urbanisme (page d'accueil, non datée ✅) ; API Carto, « licence ouverte » ✅ | **oui** : la parcelle et le document applicable ne sont pas dans le code de l'urbanisme | oui, mais en données géographiques et en PDF | `tm`/`texte` : sans objet | **hors du moteur** : une applicabilité géographique, à la parcelle, sur des documents non structurés en articles. Pas de prise pour la méthode actuelle |
| **Droit de l'Union** | EUR-Lex/Cellar (SPARQL, API, data dump avec compte EU Login ✅ ; décision 2011/833/UE, CC BY 4.0 ✅) ; versions consolidées « no legal effect » ✅ ; mesures nationales de transposition, fournies par les États ✅ | en partie : un règlement s'applique directement, une directive par sa transposition | oui | `texte_ue` 13 115 rédactions (4 334 en vigueur) | **déjà couvert** pour les versions datées (OpenLegi les sert ✅) ; l'articulation directive → mesure française passe par les MNE, d'une fiabilité que la Commission ne garantit pas (« Les États membres sont seuls responsables ») |

### 3.3 Lecture

**Résultat négatif à garder.** Hors de KALI, la dimension « quand »
(vigueur) est le plus souvent **dans** les données LEGI : `DATE_DEBUT`,
`VIGUEUR_DIFF`, les liens de version, les concordances. Le trou de départ
du projet (une date absente de la source, 0 sur 151 201) n'a pas
d'équivalent général dans LEGI. Il en a deux équivalents **partiels**, qui
vivent en texte libre ailleurs que sur l'article, comme `LIBELLE_EXTENSION` :
le compteur Lifou (territoire) et le `NOTA` fiscal (fait générateur). Le
troisième candidat, la doctrine fiscale datée, bute sur la source.

---

## 4. Les autres fonds

Tailles lues le 2026-12-06 sur l'index du serveur DILA (`Content-Length`) 🟡
(relevé par l'agent de vérification) ; contenus d'après les fiches
data.gouv.fr et DILA ✅. Tous les instantanés datent du 2026-11-08, et le
serveur ne garde que les deltas postérieurs.

| Fonds | Instantané | Deltas | Contenu | Apport à « quelle norme s'applique à qui, à quelle date » | Coût, risque | Ordre |
|---|---:|---:|---|---|---|---|
| **DOLE** | 19,8 Mo | 19 | dossiers législatifs depuis juin 2002 ✅, avec un `<ECHEANCIER>` des décrets d'application 🟡 | dit si un article « entrant en vigueur à une date fixée par décret » a reçu son décret, et lequel (§3.2) | minime ; un parseur ; lois depuis 2002 seulement | **1** |
| **JORF** | 1 754 Mo | 55 | lois et décrets en texte intégral depuis 1990 ✅ ; liens `APPLICATION` d'un décret vers l'article de loi qu'il applique (1 853 dans un delta de 3 769 XML 🟡 ; vu dans un décret de 2012 : `sens="source"`, vers la loi 84-16, art. 16) | les arrêtés d'extension (pour les 3 510 textes KALI étendus sans libellé, seuil non tenu de `kali_idcc_v1`) ; les liens d'application que LEGI n'a pas (424 liens `APPLICATION` dans tout LEGI, §1.7) | 1,75 Go d'archive, plus que LEGI ; recoupe LEGI. N'ingérer que ce qu'il ajoute | **2**, ciblé |
| **CONSTIT** | 13,5 Mo | 1 | DC depuis 1958, QPC depuis 2010 ✅ | abrogation à effet différé, réserves d'interprétation : une dimension temporelle réelle, déjà en partie portée par LEGI (`ANNULE`, `NOTA` : « la déclaration d'inconstitutionnalité … prend effet dans les conditions fixées… », CGI art. 151 septies) | petit | 3 |
| **CASS** (+ **INCA**) | 264 + 696 Mo | 8 + 7 | Bulletin depuis 1960 (civil), 1963 (criminel) ; inédits depuis 1989 ✅ | l'interprétation, pas l'applicabilité. Utile seulement par les visas : quelle rédaction un arrêt a appliquée à des faits datés. **Aucun traitement par magistrat** : art. L. 111-13 COJ (art. 33 de la loi 2019-222), « … d'évaluer, d'analyser, de comparer ou de prédire leurs pratiques professionnelles réelles ou supposées », peines de l'art. 226-18 du code pénal (5 ans, 300 000 €) ✅ | Doctrine, Lexis, Lefebvre ont vingt ans d'avance ; droit-francais-skill sert déjà CASS et INCA | 4, visas seulement |
| **CAPP** | 292 Mo | **0** | décisions d'appel depuis 1997 ✅ ; plus récente : 2023-12-22 🟡 | idem | **fonds arrêté** ; Judilibre (API PISTE, Licence Ouverte 2.0) le remplace : ≈ 1,3 million de décisions en juillet 2025 ✅ ; prud'hommes à partir du 2026-09-30 selon l'arrêté du 28 avril 2021 modifié ✅ | non |
| **JADE** | 1 322 Mo | 22 | Conseil d'État, CAA, Tribunal des conflits ✅ | idem ; plus utile au fiscal et à l'urbanisme | 1,3 Go | non, sauf banc qui le demande |
| **CNIL** | 19,6 Mo | 7 | délibérations depuis 1979 ✅ | doctrine d'une autorité, opposabilité incertaine ; le RGPD est dans EUR-Lex | petit | non |
| **EUR-Lex** (hors DILA) | data dump (EU Login) ; Cellar ≈ 40 To (page non datée) ✅ | — | actes, versions consolidées datées, MNE ✅ | l'articulation directive → transposition | autre format, autres identifiants (CELEX, ELI) ; déjà servi par OpenLegi | non |

**Lecture.** Les fonds de jurisprudence sont les plus gros et les plus
éloignés de la thèse : ils disent comment un texte a été interprété, pas à
qui il s'applique. Les deux fonds qui la servent sont petits : DOLE, qui
suit les décrets d'application, et, plus cher, les liens d'application et les
arrêtés d'extension du JORF. L'ordre logique est l'inverse de l'ordre des
tailles.

---

## 5. Concurrence : où la largeur est déjà couverte

Revu le 2026-12-06 sur les dépôts et les documentations (✅ sauf mention ;
complète §10.2 et §10.3 de [`01`](01_etat_de_l_art.md)).

| Acteur | Ce qu'il couvre | Versions datées | Ce qu'il ne fait pas |
|---|---|---|---|
| **droit-francais-skill** (MIT ; hébergé 4,99 €/mois ; commit 2026-11-17) | **LEGI entier**, JORF, KALI, JADE, CASS, INCA, CAPP, CONSTIT, CNIL, EUR-Lex ; ≈ 30 à 33 Go de bases | **oui** : « toutes les versions datées », lecture à une date | extension, chronique reconstruite, territoire, fait générateur : rien de documenté |
| **OpenLegi** (Normatic, propriétaire ; doc du 30 mars 2026) | 15 sources annoncées : codes, LODA, JORF, jurisprudences, CONSTIT, CNIL, KALI, juridictions financières, BODACC, **BOFiP**, Judilibre, EUR-Lex, RNE | FR : « Versions historiques / droit transitoire ❌ Non accessible » ; UE : oui ; BOFiP : rien sur un historique ❌ | filtres `etendu`, `en_vigueur` seulement |
| **muchiny/mcp-legifrance** (Apache-2.0, v1.9.0, commit 2026-12-04) | API PISTE : LODA, codes, jurisprudences, CONSTIT, CNIL, KALI, ACCO, BOFiP, Service-Public, Judilibre ; hors ligne : LEGI | oui, **déléguée** à Légifrance (`fr_resolve` à une date) ; BOFiP : « aucune version passée n'est servie » | `fr_compute_deadline` connaît les jours fériés d'Alsace-Moselle et d'outre-mer : un calendrier, pas l'applicabilité des normes |
| **legalize-fr** (commit 2026-06-23) | codes et Constitution en vigueur, un commit par version | oui | rien hors codes |
| **French-law-mcp**, **mcp-fr-legal** | ≈ 3 950 textes LEGI, un instantané | non | — |

**Cherché et non trouvé** le 2026-12-06 ❌ : un outil qui expose l'historique
daté du BOFiP ; la rédaction d'un article applicable dans une collectivité
d'outre-mer ; le droit local d'Alsace-Moselle comme filtre.

**Lecture.** La largeur « textes consolidés, datés, interrogeables » est prise :
droit-francais-skill sert LEGI entier avec ses versions, Légifrance date à
travers l'API. Ingérer LEGI entier n'ajouterait que la provenance rejouable
et la méthode, sur un terrain où l'on arriverait second. Les trous
mesurables sont **par dimension**, pas par volume : outre-mer, fait
générateur, doctrine datée (celui-là sans source ouverte).

---

## 6. Ce qui est nécessaire, trois trajectoires

### 6.1 Préalables communs, quelle que soit la trajectoire

| Préalable | Pourquoi (mesuré) | Coût estimé |
|---|---|---|
| idempotence par (archive, périmètre) | aujourd'hui, ajouter un code ne fait rien sans `--force`, soit 7 à 11 min de rejeu de LEGI (§1.6, §2) | ½ session |
| étage 3 borné au fonds ou incrémental | recalcule toute la base à chaque build ; LEGI entier multiplierait les rédactions par 6 | ½ session, après mesure de son temps sur la base d'intégration |
| `in_scope` par table | linéaire en nombre de textes déclarés | dans la tâche d'ingestion |
| territoire typé dans `Scope` v2 | DATA-10 (intégré) a le niveau et les rattachements typés ; le territoire y est `geo`, une chaîne. L'outre-mer demande un rattachement territorial qui porte sa rédaction et sa validité | ½ à 1 session, sur le modèle des rattachements de DATA-10 |
| étage 4 généralisé | KALI cite 50 codes ; constante `CODE_DU_TRAVAIL` | 1 session |
| emplacement de `derived/` | `/var` : 15 à 17,6 Go libres ; LEGI entier en prendrait 12 ; `/home` : 349 Go | une décision, pas du code |
| un banc par domaine | la vérité du banc v1 est propre à KALI (§2) | 1 à 2 sessions par domaine |

> **Fait par DATA-14 (2026-12-07)**, pour la trajectoire B1 : l'idempotence
> par (archive, périmètre) et l'étage 4 généralisé ; l'étage 3 mesuré
> (5,4 à 6,0 s sans les deux codes, 6,5 à 6,9 s avec, cache chaud), donc
> laissé tel quel. Chiffres au §2.7 bis de `02`, décision 0016.

### 6.2 Les trajectoires

| | **A. LEGI entier, sans applicabilité fine** | **B. Assemblages, avec la dimension propre à chacun** | **C. Fiscal d'abord, avec BOFiP** |
|---|---|---|---|
| Périmètre | 151 218 textes, 1 849 992 rédactions | B1 : social complet (+ sécurité sociale, action sociale) ; B2 : outre-mer (compteurs Lifou) sur les codes qui en portent ; B3 : urbanisme, écarté (§3.2) | CGI et annexes, LPF, CIBS, douanes ; BOFiP ; `NOTA` fiscal |
| Base | **+11,7 Go** (12,1 en borne haute) ; ≈ 13,8 Go avec KALI : `/var` ne suffit plus | B1 : **+0,48 Go mesuré** ; B2 : selon les codes retenus, de 0,2 Go (monétaire et financier) à 4,1 Go (tous les codes) | 0,49 Go pour LEGI ; BOFiP : 9 182 documents en vigueur, taille non mesurée |
| Build | 30 à 60 min estimés (non mesuré), puis l'étage 3 sur toute la base chaque jour | B1 : 658 s mesurés (lecture de LEGI comprise) | une lecture de LEGI (≈ 10 min) ; BOFiP hors DILA |
| Sessions (estimation) | 4 à 6 : préalables, ingestion, étage 4, banc générique | B1 : 2 à 3 (préalables d'idempotence, étage 4, banc élargi) ; B2 : 1 de mesure, puis 2 à 3 (grammaire, `Scope` territorial, banc) | 5 à 6 : acquéreur BOFiP, parseur, grammaire du `NOTA`, banc fiscal |
| Apport mesuré | les 99 176 liens KALI vers 50 codes, au lieu de 84,0 % ; les 11,4 % de citations des codes vers des textes non codifiés ; aucune dimension d'applicabilité nouvelle | B1 : 95,0 % des liens KALI vers un code (au lieu de 84,0 %) ; la pyramide sociale complète. B2 : une dimension que personne n'expose (❌), sur 6 829 rédactions à compteur | le fait générateur sur 750 à 1 843 rédactions du CGI ; une doctrine datée que personne n'expose (❌) |
| Risque | arriver second sur un terrain servi (§5) ; disque ; maintenance quotidienne | B1 : faible, mais pas de nouvelle dimension : c'est la profondeur, pas la largeur. B2 : sémantique difficile (adaptations « les mots … sont remplacés par … »), délibérations locales absentes de LEGI, marché étroit | l'historique du BOFiP n'est pas en données ouvertes : l'opposabilité L. 80 A ne se reconstruit pas pour le passé |
| Ce qui la ferait échouer | un banc LEGI où la base ne fait pas mieux que Légifrance daté par l'API | B2 : une résolution des compteurs sous le seuil fixé avant la mesure | une grammaire du `NOTA` qui couvre mal ; un historique BOFiP qu'on ne peut obtenir qu'en lisant le site page à page |

### 6.3 Indicateurs proposés, à fixer avant de mesurer

À la manière de `quality_gates` (rapportés, pas appliqués ; décision 0003) :

- **B2, compteurs Lifou** : part des entrées de compteur (article cité,
  texte cité) résolues à une seule rédaction par les liens de LEGI, sur le
  Code monétaire et financier et le Code général des collectivités
  territoriales. Indicateur proposé : **≥ 90 %**, avec les non résolus
  motivés. Sous 70 %, la dimension coûte plus qu'elle ne rapporte.
- **C, fait générateur** : part des `NOTA` du CGI à motif fiscal dont une
  grammaire tire un fait et une date (« exercices clos à compter du
  31 décembre 2005 »). Indicateur proposé : **≥ 95 %**, à l'image de
  l'étage 2 (99,9 %).
- **C, BOFiP** : nombre de documents dont l'historique s'obtient sans lire le
  site, et sous quelle licence. Tant qu'il est nul, C se limite au
  `NOTA`.

> Mesurés depuis (EVAL-04, §10) : B2 **90,2 %** (tenu de 0,2 point ;
> 89,5 % par le seul numéro du texte cité, 76,1 % pour le CGCT seul) ;
> C, fait générateur, **96,7 %** (tenu ; 94,2 % sur les rédactions en
> vigueur). L'indicateur BOFiP n'a pas été mesuré.

### 6.4 Recommandation, pour décision

1. **Pas A.** Le volume est servi par d'autres (§5), coûte 12 Go et une
   maintenance quotidienne, et n'apporte aucune dimension nouvelle.
2. **B1 comme fin de la verticale sociale**, après DATA-11 (DATA-10 est
   intégré, et sert déjà `pit --code`) :
   d'abord l'idempotence par périmètre et l'étage 4 généralisé, puis
   l'ingestion de la sécurité sociale et de l'action sociale. C'est la
   suite de la décision 0006, pas encore la largeur.
3. **Deux mesures sans ingestion, une session chacune, avant d'ouvrir un
   domaine** : la résolution des compteurs Lifou (B2), le fait générateur
   du `NOTA` fiscal (C). Chacune avec son indicateur fixé d'avance (§6.3).
   Le domaine qui passe son indicateur devient la première largeur ; si
   aucun ne passe, le résultat se publie et la largeur attend.
4. **Le fiscal « avec BOFiP » n'est pas faisable pour le passé** depuis les
   données ouvertes. Commencer à archiver les flux hebdomadaires dès
   maintenant ne coûte presque rien et rendrait l'historique disponible pour
   l'avenir ; c'est la seule action sur BOFiP qui ne se regrette pas.
5. Décider de l'emplacement de `derived/` avant toute trajectoire qui
   dépasse quelques gigaoctets.

---

## 7. Ce qui n'a pas pu être vérifié

- **Mesuré par proportion, pas par build** : la durée d'un build de LEGI
  entier, et le temps de l'étage 3 sur une base de cette taille.
- **La clé (code, numéro) hors du Code du travail** : elle demande la base.
- **La résolution des compteurs Lifou** et la couverture d'une grammaire du
  `NOTA` fiscal : ce sont les mesures recommandées (§6.3). *Mesurées depuis,
  au §10 (EVAL-04).*
- **Les marqueurs sont lexicaux** : ni rappel ni précision mesurés. Les
  chiffres du §1.7 bornent des phénomènes ; ils ne les comptent pas
  exactement.
- **L'union des motifs fiscaux** du `NOTA` n'est pas comptée.
- Les tailles des fonds DILA autres que LEGI et KALI, le dernier delta de
  CAPP, la date de la décision la plus récente de CAPP et les 1 853 liens
  `APPLICATION` d'un delta JORF ont été relevés par un agent de vérification,
  pas par un module du dépôt 🟡 ; le contenu réel des `<ECHEANCIER>` de DOLE
  n'a pas été lu.
- La liste officielle des états LEGI et la sémantique de `SPEC_APPLI`,
  `PILOTE_SUIVEUR`, `TXT_ASSOCIE` : la DTD (`DTD_LEGIFRANCE_20181017.7z`) n'a
  pas été ouverte (pas d'outil 7z), et aucune documentation lisible n'a été
  trouvée ❌. Les sens donnés ici viennent des libellés lus.
- L'entrée effective des décisions de prud'hommes dans Judilibre en 2026.
- Un outil commercial qui traiterait l'outre-mer ou l'Alsace-Moselle : rien
  trouvé, recherche limitée.
- Le nombre de communes couvertes par le Géoportail de l'urbanisme.

---

## 8. Reproduire

Depuis la racine du dépôt, archives au miroir (`JURIS_DATA_ROOT`) ; rien
n'est écrit en base.

```bash
# inventaire de LEGI entier (557 à 733 s, 1,17 Go de mémoire au plus, six processus)
.venv/bin/python -m juris.corpus.legi_inventaire mesurer --travailleurs 6 --sortie inv.json
.venv/bin/python -m juris.corpus.legi_inventaire rapport inv.json --top 120   # tables des §1.2, 1.3, 1.5, 1.7
# un échantillon d'abord : les deltas entiers, 60 000 fichiers de l'instantané (180 s)
.venv/bin/python -m juris.corpus.legi_inventaire mesurer --limite 60000 --sortie echantillon.json

# coefficients du modèle de taille, lus en lecture seule (immutable=1) sur la base d'intégration
.venv/bin/python -m juris.corpus.legi_inventaire calibrer \
    --db $JURIS_DATA_ROOT/derived/agents/integration.sqlite

# liens des articles KALI vers chaque code (86 s)
.venv/bin/python -m juris.corpus.legi_inventaire kali

# motifs du NOTA, onze codes, instantané (470 s)
.venv/bin/python -m juris.corpus.legi_inventaire nota LEGITEXT000006069577 LEGITEXT000006069583 \
    LEGITEXT000044595989 LEGITEXT000006072050 LEGITEXT000006073189 LEGITEXT000005634379 \
    LEGITEXT000006072026 LEGITEXT000006074075 LEGITEXT000006072665 LEGITEXT000006074220 \
    LEGITEXT000006069565

# liens SPEC_APPLI et leurs annotations, instantané
.venv/bin/python -m juris.corpus.legi_inventaire liens --type SPEC_APPLI
```

Fermetures des assemblages et natures citées : `assemblages(inv)`,
`matrice_codes(inv)` et `natures_citees(inv, groupes, sens="source")` de
`legi_inventaire.py` (le `rapport` donne les deux premières tables). Validation du modèle (§1.6) : une copie de
`cookbooks/legi_code_travail_v1/legi_code_travail_v1.toml` (devenu `legi_social_v1`, DATA-14) où seuls `name` et
`params.textes` changent (`["LEGITEXT000006073189", "LEGITEXT000006074069"]`),
construite par `scripts/juris.py build --cookbook <copie>` avec `JURIS_DB`
vers une base jetable hors de `derived/`. Données BOFiP :
`https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/bofip-impots/records`
et `…/bofip-vigueur/records`.

---

## 9. Sources

Lues le 2026-12-06.

**Textes et documents officiels.**
[Constitution, art. 73 et 74](https://www.conseil-constitutionnel.fr/le-bloc-de-constitutionnalite/texte-integral-de-la-constitution-du-4-octobre-1958-en-vigueur) ·
[Loi organique 99-209, art. 6-2](https://www.legifrance.gouv.fr/loda/article_lc/LEGIARTI000023783777) ·
[Guide de légistique 2026 (SGG, Conseil d'État), fiches 1.2.3, 3.6.1, 3.7.1](https://www.legifrance.gouv.fr/contenu/Media/files/autour-de-la-loi/guide-de-legistique/guide_legistique_2026.pdf) ·
[Code de commerce, art. L. 950-1, version du 21 juillet 2019 (tableau Lifou)](https://www.legifrance.gouv.fr/codes/id/LEGIARTI000038799147/2019-07-21) ·
[Code du travail, art. L. 3134-1](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000033021075) ·
[Conseil constitutionnel, 2011-157 QPC](https://www.conseil-constitutionnel.fr/decision/2011/2011157QPC.htm) ·
[LPF, art. L. 80 A](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000037312533) ·
[LPF, art. L. 80 B](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000047620657) ·
[BOI 13 A-2-12 du 7 septembre 2012](https://bofip-archives.impots.gouv.fr/export/pdf/348220) ·
[Code de l'urbanisme, art. L. 133-1](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000043978398) ·
[Code de l'urbanisme, art. L. 153-23](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000044190577) ·
[Loi 2019-222, art. 33](https://www.legifrance.gouv.fr/jorf/article_jo/JORFARTI000038261761) ·
[Arrêté du 28 avril 2021 (calendrier de l'open data des décisions)](https://www.legifrance.gouv.fr/loda/id/JORFTEXT000043426865) ·
[Sénat, rapport n° 759 (2024-2025), *Codification(s) et droit(s) des outre-mer*, 19 juin 2025](https://www.senat.fr/rap/r24-759/r24-759_mono.html) ·
[Légifrance, application des lois (échéanciers)](https://www.legifrance.gouv.fr/contenu/menu/autour-de-la-loi/legislatif-et-reglementaire/application-des-lois)

**Données.**
[Serveur DILA](https://echanges.dila.gouv.fr/OPENDATA/) ·
[DOLE, fiche DILA (2018)](https://echanges.dila.gouv.fr/OPENDATA/DOLE/DILA_DOLE_Presentation_20181018.pdf) ·
[LEGI, data.gouv.fr](https://www.data.gouv.fr/datasets/legi-codes-lois-et-reglements-consolides) ·
[JORF, data.gouv.fr](https://www.data.gouv.fr/datasets/jorf-les-donnees-de-l-edition-lois-et-decrets-du-journal-officiel) ·
[CASS](https://www.data.gouv.fr/datasets/cass) · [INCA](https://www.data.gouv.fr/datasets/inca) ·
[CAPP](https://www.data.gouv.fr/datasets/capp) · [JADE](https://www.data.gouv.fr/datasets/jade) ·
[CONSTIT](https://www.data.gouv.fr/datasets/constit-les-decisions-du-conseil-constitutionnel) ·
[CNIL](https://www.data.gouv.fr/datasets/les-deliberations-de-la-cnil) ·
[API Judilibre](https://www.data.gouv.fr/datasets/api-judilibre) ·
[Rapport ODDJ, juillet 2025](https://www.justice.gouv.fr/sites/default/files/2025-08/rapport_oddj_2025.pdf) ·
[BOFiP-Impôts, data.gouv.fr](https://www.data.gouv.fr/datasets/bulletin-officiel-des-finances-publiques-impots) ·
[BOFiP, documentation technique DGFiP (2020)](https://www.data.economie.gouv.fr/api/datasets/1.0/bofip-impots/attachments/bofip_documentation_pdf) ·
[BOFiP, une page et ses versions](https://bofip.impots.gouv.fr/bofip/616-PGP.html/identifiant=BOI-SJ-RES-10-10-20-20200304) ·
[Géoportail de l'urbanisme](https://www.geoportail-urbanisme.gouv.fr/) ·
[API Carto, module GPU](https://www.data.gouv.fr/dataservices/api-carto-module-geoportail-de-lurbanisme-gpu) ·
[EUR-Lex, réutilisation](https://eur-lex.europa.eu/content/help/data-reuse/reuse-contents-eurlex-details.html) ·
[EUR-Lex, avis juridique](https://eur-lex.europa.eu/content/legal-notice/legal-notice.html) ·
[Décision 2011/833/UE](https://eur-lex.europa.eu/eli/dec/2011/833/oj) ·
[EUR-Lex, versions consolidées](https://www.eur-lex.europa.eu/collection/eu-law/consleg.html) ·
[EUR-Lex, mesures nationales de transposition](https://eur-lex.europa.eu/collection/n-law/mne.html?locale=fr) ·
[Cellar, architecture](https://op.europa.eu/en/web/cellar/architecture) ·
[Institut du droit local](https://idl-am.org/)

**Concurrents.**
[droit-francais-skill](https://github.com/JohnJackHouzi/droit-francais-skill) ·
[OpenLegi](https://www.openlegi.fr/) et [`llms-full.txt`](https://auth.openlegi.fr/llms-full.txt) ·
[muchiny/mcp-legifrance](https://github.com/muchiny/mcp-legifrance) ·
[legalize-fr](https://github.com/legalize-dev/legalize-fr) ·
[French-law-mcp](https://github.com/pepe57/French-law-mcp) ·
[mcp-fr-legal](https://github.com/matematicsolutions/mcp-fr-legal) ·
[Archéo Lex](https://github.com/Legilibre/Archeo-Lex)

> Méthode : les faits marqués ✅ ont été lus en source primaire le
> 2026-12-06, par deux agents de vérification (WebSearch, WebFetch, `curl`)
> et, pour l'API BOFiP, L. 153-23 et le rapport du Sénat, relus par
> l'auteur de l'étude. Les chiffres sans marque viennent des modules du
> dépôt et des commandes du §8.

---

## 10. Mesures d'élargissement (EVAL-04)

*Mesures du 2026-12-07 (tâche EVAL-04), les deux recommandées au §6.4,
point 3. Sans ingestion : les 32 archives LEGI du miroir (instantané du
2026-11-08, 31 deltas jusqu'au 2026-12-05) sont lues en flux et rejouées
comme au §1.1 ; rien n'est écrit en base. Module
`juris/corpus/mesures_elargissement.py`, commandes au §10.5. Les
indicateurs sont ceux du §6.3, fixés avant la mesure ; ils sont rapportés,
pas appliqués. Reda tranche.*

**En bref.** Les deux indicateurs sont **tenus sur leur unité de
référence, chacun de peu** : compteurs outre-mer **90,2 %** (seuil 90 %),
fait générateur fiscal **96,7 %** (seuil 95 %). Chacun a une variante
sous son seuil, donnée ci-dessous avec la même mise en avant : la lecture
des compteurs par le seul numéro du texte cité donne 89,5 %, et le Code
général des collectivités territoriales seul 76,1 % ; les `NOTA` fiscaux des
rédactions en vigueur donnent 94,2 %.

### 10.1 Protocole, fixé avant la mesure

**Lecture commune.** Une passe sur les archives garde les 527 129
rédactions d'articles des codes, dans leur dernier état publié (le nombre
du §1.2, à l'unité) : celles du Code monétaire et financier (CMF), du Code
général des collectivités territoriales (CGCT), du CGI et de ses annexes I à
IV avec leur texte, leurs tableaux et leur `NOTA` ; les autres réduites à
leur numéro, leurs dates et leurs liens d'historique, pour résoudre un
compteur qui cite un autre code.

**Mise au point et épreuve.** Les rédactions sont partagées en deux moitiés
par leur chronique (parité du plus petit identifiant de `VERSIONS` : les
rédactions d'un même article tombent du même côté). Les grammaires ont été
mises au point en ne regardant que les échecs de la moitié 0 ; la moitié 1
les éprouve. Les deux moitiés et leur réunion sont rapportées. Limite : un
même `NOTA` ou un même tableau peut figurer dans des articles des deux
moitiés ; l'épreuve n'est donc pas tout à fait indépendante.

**Compteurs.** La forme est celle du Guide de légistique 2026, fiche 3.6.1
(p. 472 à 476), lue sur la source ✅ : « La présente loi … est applicable en
Polynésie française dans sa rédaction résultant de … (référence du texte
modificatif sans mention de son intitulé) », et, pour un code, un tableau
« dispositions applicables / dans leur rédaction » (exemple de l'article
L. 5611-3 du code général de la propriété des personnes publiques).

- *Mention* : « dans sa (leur) rédaction résultant de (issue de) », en prose
  ou dans un tableau dont l'en-tête de droite parle de rédaction. Les autres
  façons de figer une rédaction sont hors du périmètre, comptées à part :
  « dans leur rédaction antérieure à » (578 occurrences), « en vigueur au… »
  (62), « applicable… » (57).
- *Entrée* : (article ou plage cités, texte cité). Une phrase rattache à sa
  formule les articles qui la précèdent, ou, s'il n'y en a pas, ceux qui
  suivent le texte cité (« Sont applicables, dans leur rédaction résultant
  de…, les articles… ») ; les articles d'une clause « à l'exception de »,
  « sous réserve de » sont exclus ; un code nommé après une énumération
  (« … du code de commerce ») vaut pour elle. Une ligne de tableau dont la
  cellule de droite porte plusieurs textes s'apparie paragraphe à
  paragraphe, sinon elle est dite ambiguë.
- *Paire*, l'unité de l'indicateur : (code, article, texte cité), plages
  dépliées (articles du code entre les bornes, de même préfixe ou de la même
  famille R/D si les bornes diffèrent, en vigueur au début de la rédaction
  qui porte le compteur ou produits par le texte cité ; bornes toujours
  gardées), dédoublonnée sur toutes les rédactions des deux codes. Une
  mention que la grammaire ne lit pas compte pour une paire non résolue.
- *Périmètre de l'indicateur* : les compteurs **outre-mer** (rédaction
  porteuse qui nomme l'outre-mer ou est rangée sous une subdivision qui le
  nomme : 2 887 des 2 895 rédactions porteuses), **toutes rédactions** (le
  projet répond à une date).
- *Résolue* : une et une seule rédaction de l'article cité porte un lien
  qui la dit **produite** par le texte cité, reconnu par son `numtexte`.
  Liens producteurs : `MODIFIE` et `CREE` (sens cible : « Modifié par »,
  « Créé par ») ; `MODIFICATION` et `CREATION` (sens source : la même
  relation lue à rebours ; vérifié sur le CMF, le texte lié est daté au plus
  tard du début de la rédaction) ; `DEPLACE`, `RECTIFICATION` ; `CODIFICATION`
  seulement pour une rédaction qu'aucun autre lien ne dit produite (il est
  recopié sur toutes les rédactions d'un article codifié).
- Deux règles auxiliaires, posées pendant la mise au point (moitié 0) et
  comptées à part : une rédaction **mort-née** produite par le même texte est
  écartée quand une autre demeure (décision 0008 : elle n'a jamais été en
  vigueur) ; un numéro cité **inconnu de tout le code** (coquille : « loi
  n° 96-42 du 21 février 1996 » pour 96-142) est lu par la date de
  signature, à condition qu'un seul texte de cette nature, signé ce jour-là,
  ait produit des rédactions du code. La variante sans elles est rapportée.

**Fait générateur.** *Population* : les rédactions du CGI et de ses annexes
I à IV dont le `NOTA` porte l'un des quatre motifs fiscaux de `MOTIFS_NOTA`
(« exercices clos/ouverts », « au titre de », fait générateur, opérations et
cessions, contrats en cours), bornes de l'étude (§1.7) **non retouchées**.
*Couvert*, au sens de l'indicateur : la grammaire tire au moins une paire
(fait, date). Une date est un jour (« à compter du 1er janvier 2018 »,
« clos le … », « du … au … ») ou une année (« au titre de 2020 », « de
l'année 2021 »), hors des références de textes (« loi n° … du … », « JORF
du … », intitulé « de finances pour 2020 ») ; « à compter de cette date »
prend la dernière date de jour qui précède. Elle se rattache aux noms de
fait qui la précèdent dans la phrase (quatre listes de noms de tête :
exercice, imposition, opération, contrat), du premier nom introduit (« aux
opérations », « et aux donations ») jusqu'à elle ; le fait est un exercice
si un exercice y figure, sinon le type du premier nom. *Couverture
stricte*, rapportée aussi : chaque occurrence d'un motif tombe dans une
paire.

### 10.2 Compteurs outre-mer : 90,2 %, tenu de 0,2 point

| Paires (code, article, texte cité) | Paires | Résolues | Part |
|---|---:|---:|---:|
| **Indicateur** : compteurs outre-mer, CMF et CGCT, toutes rédactions | **5 939** | **5 356** | **90,2 %** |
| moitié 0 (mise au point) | 3 558 | 3 210 | 90,2 % |
| moitié 1 (épreuve) | 4 580 | 4 279 | 93,4 % |
| variante stricte : numéro seul, sans les deux règles auxiliaires | 5 939 | 5 313 | **89,5 %** |
| Code monétaire et financier seul | 4 931 | 4 589 | 93,1 % |
| Code général des collectivités territoriales seul | 1 008 | 767 | **76,1 %** |
| compteurs des rédactions en vigueur au 2026-12-06 | 3 770 | 3 657 | 97,0 % |
| entrées telles qu'écrites (une plage résolue si tous ses articles le sont) | 4 341 | 4 062 | 93,6 % |
| toutes les mentions, outre-mer ou non | 5 957 | 5 357 | 89,9 % |
| *hors indicateur* : en ajoutant la rédaction que donnerait la date du texte cité | 5 939 | 5 769 | 97,1 % |

Les 2 895 rédactions porteuses : 2 732 dans le CMF, 163 dans le CGCT ; 819 en
vigueur. Liens qui résolvent : `MODIFIE` 3 142, `CREE` 1 409, `MODIFICATION`
327, `CREATION` 277, `CODIFICATION` 186, `DEPLACE` 15. Règles auxiliaires :
33 paires résolues en écartant une rédaction mort-née, 6 par la date d'un
numéro inconnu du code, 4 par nature et date (texte cité sans numéro).
Anomalies relevées, non corrigées : 46 paires où le numéro concorde mais pas
la date de signature (« décret n° 2005-1007 du 25 août 2005 » pour le
2 août).

**Les 583 paires non résolues, par cause** :

| Cause | Paires | Part des échecs | Lecture |
|---|---:|---:|---|
| le texte cité n'a produit aucune rédaction de cet article, mais d'autres de la même mention | 371 | 63,6 % | **compteur posé sur un ensemble** : le Guide l'admet « par commodité » pour des dispositions « dont une ou plusieurs seulement sont modifiées par un texte » (p. 475) ; la rédaction visée est alors celle en vigueur à ce moment, qu'aucun lien ne nomme |
| plusieurs rédactions produites par le texte cité | 123 | 21,1 % | entrée en vigueur échelonnée : un même texte a produit deux rédactions ou plus de l'article ; « la rédaction résultant de » ne dit pas laquelle |
| le texte cité n'a produit aucune rédaction de cet article (seul de sa mention) | 39 | 6,7 % | texte d'extension cité à la place du texte modificatif, ou lien absent de LEGI ; non départagé |
| texte cité non lu | 24 | 4,1 % | coquilles de la source (« la oi n° 2014-1 », « de la l'ordonnance », « n° 2020-1544 / du 9 décembre 2020 » sur deux paragraphes) |
| article absent de LEGI sous ce numéro | 10 | 1,7 % | article cité qu'aucune rédaction du code ne porte (« L. 750-2 », « L. 541-5-1 », « R. 214-234-2 ») |
| article cité non lu | 6 | 1,0 % | « L. 214.191 », « L. 612 35-1 », « R. 512 58 » ; une formule employée pour une adaptation |
| plage mal formée dans la source | 4 | 0,7 % | « L. 522-10-1 à L. 5211-11-1 », « L. 424-4 à L. 421-7-5 », « D. 621-27 au L. 621-29-1 » : comptées pour une paire chacune, non dépliées |
| texte cité absent des liens du code | 4 | 0,7 % | aucun article du code n'est dit produit par ce texte |
| subdivision citée (« le chapitre V du titre Ier du livre III ») | 1 | 0,2 % | |
| plusieurs textes sur une ligne, appariement ambigu | 1 | 0,2 % | |

Pour 413 des 583, une règle de date (rédaction en vigueur à la date de
signature du texte cité, sinon la première après) désignerait une seule
rédaction. Cette règle n'entre pas dans l'indicateur : elle est une
interprétation, et le Guide prévient que le tableau « ne précise pas en
revanche à partir de quand la rédaction trouve à s'appliquer » (p. 474) ; la
date à retenir (signature, publication, entrée en vigueur) est une décision,
pas une mesure.

**Vérifié sur Légifrance** le 2026-12-07 (WebFetch, pages d'article) :

| Compteur | Paire | Rédaction résolue | Légifrance |
|---|---|---|---|
| CMF L. 774-8 | L. 512-105, loi n° 2016-1691 | `LEGIARTI000033612915` | ligne « L. 512-105 \| la loi n° 2016-1691 du 9 décembre 2016 » sur L. 774-8 ; la rédaction : « Modifié par LOI n°2016-1691 du 9 décembre 2016 - art. 113 » ✅ |
| CMF L. 775-36 | L. 561-29, ordonnance n° 2020-115 | `LEGIARTI000041578061` | « Modifié par Ordonnance n°2020-115 du 12 février 2020 - art. 5 » ✅ |
| CMF L. 732-3 | L. 133-35, loi n° 2013-100 | `LEGIARTI000027010028` (lien `CREE`) | « Création LOI n°2013-100 du 28 janvier 2013 - art. 2 » ✅ |
| CGCT L. 2573-5 | L. 2121-22, loi n° 2013-403 | `LEGIARTI000027433901` | ligne « L. 2121-22 \| la loi n° 2013-403 du 17 mai 2013 » ; la rédaction : « Modifié par LOI n°2013-403 du 17 mai 2013 - art. 29 » ✅ |
| CGCT R. 1872-2 | R. 1613-18, décret n° 2015-693 | `LEGIARTI000030757828` | « Création DÉCRET n°2015-693 du 18 juin 2015 - art. 1 » ✅ |
| CGCT D. 2573-8 (rédaction 2016) | R. 2123-1, décret n° 2015-1400 — **non résolue** (ensemble) | — | le compteur cite bien « R. 2123-1 à R. 2123-7 … dans leur rédaction issue du décret » de 2015 ; R. 2123-1 : « Création Décret 2000-318 », en vigueur du 9 avril 2000 au 20 août 2026, aucun « Modifié par » : le décret de 2015 ne l'a pas touché ✅ |

Les cinq rédactions résolues sont celles que Légifrance dit produites par
le texte cité ; l'échec vérifié n'est pas un trou de LEGI mais la pratique
du compteur posé sur un ensemble. Une page Légifrance sans date redirige
vers la rédaction en vigueur : pour une rédaction passée, il faut l'URL
datée (`…/LEGIARTI…/2016-01-01`).

### 10.3 Fait générateur fiscal : 96,7 %, tenu de 1,7 point

| `NOTA` à motif fiscal, CGI et annexes I à IV | `NOTA` | Couverts | Part |
|---|---:|---:|---:|
| **Indicateur** : toutes rédactions | **1 904** | **1 842** | **96,7 %** |
| moitié 0 (mise au point) | 972 | 946 | 97,3 % |
| moitié 1 (épreuve) | 932 | 896 | 96,1 % |
| couverture stricte (chaque motif dans une paire) | 1 904 | 1 791 | 94,1 % |
| rédactions en vigueur au 2026-12-06 | 451 | 425 | **94,2 %** |
| textes de `NOTA` distincts | 926 | 883 | 95,4 % |
| CGI seul ; annexes II, III, IV (l'annexe I n'en a pas) | 1 826 ; 33, 24, 21 | 1 766 ; 31, 24, 21 | 96,7 % ; 93,9, 100, 100 % |

Population : 1 904 rédactions sur 34 825 (les cinq codes) et 9 775 à
`NOTA` ; motifs : « exercices » 763, « au titre de » 608, fait
générateur, opérations et cessions 550, contrats 13. Premier fait
tiré : imposition 746, exercice 691, opération 392, contrat
13 ; date au jour 1 221, à l'année 621 ; 101 dates prises par
renvoi (« à compter de cette date »).

**Les 62 `NOTA` non couverts, par cause** :

| Cause | `NOTA` | Exemple |
|---|---:|---|
| date relative à un autre événement | 38 | « aux successions ouvertes et aux donations consenties à compter de la date de publication de la présente loi » (art. 776 A) ; « aux exercices clos à compter du lendemain de la publication de ladite loi » (loi de finances pour 2026, art. 223 VW et suivants) |
| fait nommé, mais sans date que la grammaire lise | 12 | « postérieur au 31 décembre 1992 » (art. 1723 octies : introducteur non prévu) ; « aides octroyées » (art. 1460 : nom non prévu) ; « 1er janviert 2018 » (art. 1600-0 S : coquille) |
| date fixée par décret | 10 | « aux exercices ouverts à compter d'une date fixée par décret » (art. 212 bis) |
| renvoi « à compter de cette date » sans date qui précède | 1 | « à compter de leur entrée en vigueur, à l'exception des acomptes versés avant cette date » (art. 278-0 bis A) |
| la borne lexicale n'a pas ici de sens fiscal daté | 1 | « s'appliquent aux procédures en cours dès la publication » (art. 163 quinquies A) |

Aucun des échecs n'appelle un modèle de langue : une date relative à la
publication de la loi se lit dans la date de publication de cette loi (une
recherche de plus, dans LEGI ou le JORF) ; une date « fixée par décret » se
suit dans DOLE (§4) ; le reste est une coquille ou une liste de noms à
compléter.

**Contrôle à la main.** 30 `NOTA` couverts, tirés au sort parmi les textes
distincts de la moitié d'épreuve (graine 2026). La correction de lecture
(NFC, §10.6) a déplacé le tirage : 30 `NOTA` avant elle, 30 après, dont 19
communs ; **les 41 `NOTA` distincts ont été lus**, en jugeant la première
paire (fait et date tels que le `NOTA` les énonce) :

| Verdict | `NOTA` | Exemples |
|---|---:|---|
| juste | 39 | « exercices clos à compter du 31 décembre 2020 » (art. 209) ; « impositions établies au titre de 2005 » (art. 1647 C) ; « opérations pour lesquelles le fait générateur de la taxe d'aménagement intervient à compter de cette date » → 2023-01-01, date dite plus haut (art. 1635 quater J) ; « versements effectués au cours des exercices clos à compter du 31 décembre 2020 » (art. 238 bis AB) |
| fait et date justes, **sens perdu** | 1 | « ne s'applique pas à l'établissement des bases d'imposition de l'année 2027 » (art. 1468 bis) : une exclusion, rendue comme une paire ordinaire |
| **faux** | 1 | « à compter d'une date fixée par décret, et au plus tard aux impositions dont le fait générateur intervient à compter du 1er janvier 2025 » (art. 1649 quater B quater) : le plafond est rendu comme date de départ |

Le tirage d'après la correction, celui que rend la commande, est juste
30 fois sur 30 ; les deux défauts viennent du premier. Défauts secondaires,
sur des paires autres que la première : une date rattachée au mauvais nom
(« heures de formation effectuées à compter de cette même date » rangé sous
« exercices », art. 244 quater M) ; un type discutable (« plus-values
réalisées au titre des cessions » typé imposition, art. 244 bis A). **La
grammaire tire bien un fait et une date ; elle ne tire pas la relation entre
eux**, et c'est là que sont ses erreurs.

### 10.4 Ce qui en découle pour l'ordre des domaines

Les deux domaines passent leur indicateur sur l'unité fixée d'avance ; le
§6.4 (point 3) ne dit pas lequel ouvrir quand les deux passent. Ce que les
chiffres départagent :

| | Compteurs outre-mer (B2) | Fait générateur fiscal (C) |
|---|---|---|
| Indicateur | 90,2 % pour ≥ 90 % : **+0,2 point** | 96,7 % pour ≥ 95 % : **+1,7 point** |
| Moitié d'épreuve | 93,4 % | 96,1 % |
| Variantes sous le seuil | numéro seul 89,5 % ; CGCT seul 76,1 % | rédactions en vigueur 94,2 % ; couverture stricte 94,1 % |
| Ce qui manque pour passer de la mesure au service | une règle pour les compteurs posés sur un ensemble (avec une règle de date : 97,1 %, mais c'est une décision de droit, §10.2) ; un territoire typé dans `Scope` (§6.1) | la relation de la date au fait (« à compter du », « jusqu'au », « au plus tard », « ne s'applique pas ») : le contrôle à la main y trouve ses deux défauts ; un paramètre de plus à la question, la date du fait générateur |
| Volume | 2 895 rédactions porteuses, 5 939 paires ; le CMF seul, 4 931 paires à 93,1 % | 1 904 rédactions du CGI et annexes (926 textes de `NOTA` distincts), sur 34 825 |
| Ce que personne ne sert (§5) | la rédaction applicable outre-mer ❌ | le fait générateur ; la doctrine datée (BOFiP) reste hors d'atteinte pour le passé (§3.2) |

**Proposition, pour décision.** Ouvrir le **fiscal d'abord, limité au `NOTA`**
(sans BOFiP) : son indicateur tient avec plus de marge, sur la moitié
d'épreuve comme sur l'ensemble, et sa précision est mesurée ; la première
tâche serait de tirer la relation avec la date, puis de faire porter à la
question une date de fait générateur. Les **compteurs outre-mer en second,
sur le CMF seul**, après une décision sur la lecture des compteurs posés sur
un ensemble ; le CGCT (76,1 %) n'entre pas tant que cette décision n'est pas
prise. Reda tranche ; rien de ceci n'est enregistré comme décision.

### 10.5 Reproduire

```bash
# une passe sur LEGI : rédactions des codes vers un cache (5 min 30 s à 6 min 15 s,
# 4 processus, 374 Mo pour le processus principal ; 44 Mo compressés, hors dépôt)
.venv/bin/python -m juris.corpus.mesures_elargissement collecter --cache /tmp/redactions.jsonl.gz
# compteurs outre-mer (77 à 83 s, 0,55 Go) ; --moitie 0 ou 1 pour la mise au point ou l'épreuve
.venv/bin/python -m juris.corpus.mesures_elargissement compteurs --cache /tmp/redactions.jsonl.gz
# fait générateur fiscal (6 s)
.venv/bin/python -m juris.corpus.mesures_elargissement fait-generateur --cache /tmp/redactions.jsonl.gz
```

Sans `--cache`, chaque mesure relit le miroir. Tests :
`tests/test_mesures_elargissement.py`, sur 25 rédactions réelles figées
(`tests/fixtures/elargissement/`, avec leur chemin d'archive).

### 10.6 Limites

- **Épreuve imparfaite.** Les grammaires ont été mises au point sur la
  moitié 0 ; mais un même `NOTA` (926 textes distincts pour 1 904
  rédactions) ou un même tableau de compteur se répète d'un article à
  l'autre, donc d'une moitié à l'autre.
- **Une correction de lecture après la première mesure.** 13 rédactions du
  CGI, venues des deltas, écrivent « à » en deux caractères (a + accent
  combinant) ; la lecture normalise désormais en NFC. Avant la correction :
  compteurs inchangés (aucune dans le CMF ni le CGCT) ; fait générateur
  96,6 % (épreuve 95,9 %, en vigueur 94,2 %). Les chiffres du §10 sont ceux
  d'après.
- **Précision de l'extraction des compteurs** non tirée au sort : 25 paires
  lues pendant la mise au point, toutes justes, et 6 cas vérifiés sur
  Légifrance. Une paire mal lue qui se résoudrait quand même passerait pour
  juste.
- **L'unité « paire »** pèse les grandes plages ; l'unité « entrée telle
  qu'écrite » (93,6 %) le compense. La règle de date (413 paires) est un
  diagnostic, non vérifié.
- **Les liens de LEGI sont pris pour vrais** ; Légifrance concorde sur les
  six cas vérifiés. Les délibérations locales qui modifient un code (Sénat,
  rapport 759, 2025) ne sont pas dans LEGI : non mesurable ici.
- **Hors périmètre** : les autres façons de figer une rédaction
  (« antérieure à » : 578 occurrences, surtout dans le CGCT)
  et les codes autres que le CMF et le CGCT (6 829 rédactions de codes à
  compteur, §1.7).
- **Fait générateur** : la population est la borne lexicale de l'étude ; un
  faux positif y compte comme échec (« procédures en cours dès la
  publication »). La paire ne porte ni la relation à la date ni la partie
  de l'article visée (« les dispositions du I bis »).

---

## Annexe A — Décision proposée (à numéroter, non enregistrée)

> Rédigée par l'étude, **non écrite** dans `docs/decisions/` : Reda tranche.
> Numéro à attribuer (0010 est celle de DATA-10 ; après celles de DATA-11).

### 00NN — Élargir par dimension d'applicabilité, pas par volume de texte

- Date : 2026-12-06
- Statut : proposée par l'étude `07`, à valider par Reda

#### Contexte

La décision 0001 (non publiée : généraliser en profondeur avant la largeur)
prévoit des secteurs comme assemblages, chacun justifié par un trou mesuré.
L'étude `07` a mesuré LEGI entier, la concurrence et les dimensions
d'applicabilité. La largeur brute est servie ailleurs ; LEGI entier coûterait
≈ 12 Go de base, plus que ce que `/var` peut porter avec les copies d'agents ;
et l'avantage du projet vient d'une dimension absente du texte, qui prend
une forme différente dans chaque domaine (compteur Lifou, fait générateur du
`NOTA`, doctrine datée), quand elle existe.

#### Décision

1. Un domaine n'entre que **par une dimension d'applicabilité** qui remplit
   les trois conditions du §3.1 de `07` (elle change la réponse, elle est
   absente du texte, elle se reconstruit depuis une source ouverte),
   **mesurée avant** toute ingestion de masse, avec un indicateur de
   couverture fixé avant la mesure.
2. Pas d'ingestion de LEGI entier tant qu'aucune dimension ne la demande.
   Les codes s'ajoutent par assemblage déclaré (`params.textes`), une fois
   l'idempotence du rejeu rendue sensible au périmètre.
3. Chaque domaine a son banc *point-in-time*, dont la vérité est relue dans
   les XML sans passer par la base, comme EVAL-01.

#### Conséquences

- Préalables techniques communs : idempotence par (archive, périmètre) ;
  étage 3 borné au fonds rejoué ; un rattachement territorial typé et daté,
  sur le modèle des rattachements de `Scope` v2 (décision 0010).
- Première largeur candidate : celle des deux mesures recommandées (compteurs
  Lifou, fait générateur fiscal) qui tient son indicateur.
- Ce qui ferait réviser : un client ou un financeur dans un domaine précis
  (décision 0001), ou une mesure qui montre qu'aucune dimension ne se
  reconstruit au seuil fixé.
