# 0011 — L'opposabilité d'une rédaction se date par le texte qui l'a créée ; type et sens dans l'identité des liens

- Date : 2026-12-06
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par DATA-07, à valider par Reda

## Contexte

L'étage 2 datait l'opposabilité d'un article par l'extension de son **texte
parent**. Quand un avenant modifie un article d'une convention, KALI range la
nouvelle rédaction sous la convention ; elle n'oblige toute la branche
qu'une fois **l'avenant** étendu. Audit du banc (§6 de `06`) : 5 158
rédactions rendues opposables avant la publication de l'extension qui
compte ; au 14 mars 2019, 289 opposables et 238 héritées à tort.

Relu sur les XML (§2.6 de `02`) : un `LIEN` `MODIFIE` ou `CREE` de sens
`cible` désigne le texte producteur (lien réciproque dans 24 798 cas sur
24 819) ; `datesignatexte` est la signature du texte lié ; les suffixes
`(VE)`/`(VNE)` ne disent pas l'état de l'élément lié. L'étage 1 perdait le
sens et la date du lien, rangeait `CREE` parmi les citations et fondait des
liens de sens contraires.

## Décision

1. Les arêtes de lien portent `typelien`, `sens`, `signature` et
   `dst_element` ; le type et le sens entrent dans leur identité ; `CREE`
   devient l'arête `cree`.
2. Le créateur d'une rédaction est le texte d'un lien `MODIFIE`/`CREE` de
   sens `cible` vers un autre texte que le parent : d'abord celui dont
   l'article lié entre en vigueur le même jour, à défaut le lien signé au
   plus tard au début de la rédaction (règle R4 du banc). Couverture :
   23 166 sur 23 366 (99,1 %).
3. Date d'opposabilité = la plus tardive de celle du parent et de celle des
   créateurs ; la colonne `ext_texte` nomme le texte qui la fournit.
   `ext_source` garde son sens (décision 0004) ; `pit` n'est pas modifié.
4. Créateur identifié mais non étendu ou non daté : la rédaction est **non
   déterminable**, pas « non opposable » (2 014 rédactions).
5. Créateur non identifié pour une rédaction qui suit une autre dans sa
   chronique : **non déterminable** (`SANS_CREATEUR = "indetermine"` ;
   `"parent"` rend l'état d'avant, par un build sans `--force`).

## Conséquences

- Au 14 mars 2019, opposables à tort 289 → 0, héritées à tort 238 → 0 ;
  audit R4 « base plus tôt » 5 158 → 13 ; banc (c) 185 → 186/200.
- Opposables au 14 mars 2019 : 52 738 → 51 974 ; part d'articles étendus
  datés 81,93 % → 81,55 % : le prix de ne plus affirmer trop tôt.
- Les anciennes arêtes de lien sont retirées par l'étage 2 au même build,
  seulement si leur réécriture existe ; un `build --force` est nécessaire
  pour en profiter.
- Non faits, mesurés : libellés `MODIFICATION` sans cible (463 avec une
  extension datée), `EXTENSION` jamais rangé en `etend`, 17 contradictions
  de la source (créateur `VIGUEUR_NON_ETEN` d'un article `VIGUEUR_ETEN`) non
  consignées en anomalie.
