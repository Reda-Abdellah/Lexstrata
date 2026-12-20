# 0024 — Plusieurs déclarations par fonds : des sœurs à périmètres disjoints, rejouées en une passe ; le fiscal dans `legi_fiscal_v1`

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par DATA-15, à valider par Reda.
  Complète les décisions 0003 (déclaration), 0008 (périmètre déclaré) et
  0016 (idempotence par périmètre) ; ne les remplace pas.

## Contexte

La décision 0022 ouvre le fiscal : CGI et annexes I à IV, LPF, CIBS, code
des douanes. `declaration.for_fond` exigeait **une seule déclaration par
fonds** (§2 de [`07`](../07_generalisation.md)) : les huit codes devaient
entrer dans `legi_social_v1`, dont le nom ne conviendrait plus, ou dans une
déclaration sœur, ce que `build --fond legi` refusait. Mesuré avant de
choisir (DATA-15, §2.9 de [`02`](../02_these_et_architecture.md)) :

- **la lecture domine** : une passe sur l'instantané LEGI coûte 295 s
  (2,8 millions de fichiers, rien d'écrit), une passe sur un delta quotidien
  0,2 à 1,4 s (1 108 à 6 986 fichiers pour les plus gros) ; le rejeu à vide
  de `build --fond legi` (aucune archive lue) 52 à 85 s, dont les étages de
  base 44 à 52 s (étage 3 : 5,6 à 6,3 s ; étage 4 : 35 à 43 s ; index : 2,4 à
  2,8 s) ;
- les étages de base (chroniques, renvois) recalculent toute la base, quel
  que soit le code qui a changé ;
- les seuils d'une déclaration se mesuraient sur **tout le fonds** : ceux de
  `legi_social_v1` auraient compté le CGI.

Trois options :

| | A. élargir `legi_social_v1` | B1. sœurs, une passe chacune | B2. sœurs, une passe commune |
|---|---|---|---|
| Code | aucun ; renommer la déclaration (second renommage en un jour) | `for_fond` → liste, `build` en boucle | `build` lit l'union des périmètres, un parseur par sœur |
| Lecture | une passe | une passe **par sœur** : +295 s par rejeu complet ou `--force`, jusqu'à +1,4 s par delta | une passe |
| Étages de base | une fois | une fois par sœur (+44 à 52 s par build), sauf à dédoublonner | une fois (dédoublonnés) |
| Seuils | mêlés (social et fiscal) | par sœur | par sœur, sur son périmètre |
| Version, README, source | une pour tout | une par domaine | une par domaine |
| `--force` d'un domaine seul | non | oui (`--cookbook`) | oui (`--cookbook`) |

## Décision

1. **Des déclarations sœurs.** Un fonds peut avoir plusieurs déclarations
   (`declaration.declarations(fond)`, dans l'ordre des chemins) ; `for_fond`
   garde son contrat (une seule, sinon erreur) pour KALI et les appelants qui
   l'attendent. Des sœurs déclarent chacune un périmètre (`Cookbook.perimetre`,
   lu sur le parseur), **disjoints** : un texte déclaré deux fois, des
   déclarations de fonds différents, un nom répété ou une sœur sans
   périmètre sont refusés avant toute écriture (`run._soeurs`).
2. **Une passe par archive (option B2).** `build --fond legi` rejoue les
   sœurs ensemble : un parseur par sœur, chacun ne lisant que les fichiers
   de son périmètre (lu sur le chemin) ; l'idempotence par (archive, unité)
   de la décision 0016 se lit sur **l'union** des périmètres, sans
   changement ; un rejeu partiel ne crée de parseur que pour les sœurs à qui
   il manque une unité. Un étage `store` déclaré à l'identique par deux sœurs
   (même `call`, mêmes `params`) s'applique **une fois**, dans l'ordre des
   identifiants.
3. **Seuils par sœur, sur son périmètre.** `Mesures` reçoit les unités du
   périmètre (`nodes.code IN …`, identifiants vérifiés avant d'entrer dans la
   requête) ; chaque résultat porte sa `declaration`. Une déclaration sans
   périmètre (KALI) se mesure sur son fonds, comme avant.
4. **Sortie** : `cookbook` est la référence de la déclaration quand il n'y en
   a qu'une (inchangé pour KALI) ; pour des sœurs, `{"name": "a + b",
   "fond", "declarations": [références]}`. `seuils` reste une liste, chaque
   entrée avec sa `declaration`.
5. **`--force` d'une sœur seule** (`--cookbook`) garde dans
   `archives.perimetre` les unités que l'autre avait lues : leurs nœuds sont
   en base et rien ne les a retirés ; sans cela, le build suivant relirait
   toutes les archives pour elles. Rejouée seule, une sœur rapporte les
   textes de l'autre dans `perimetre.en_base_hors_declaration`.
6. **Le fiscal dans `legi_fiscal_v1` 1.0.0** : les huit `LEGITEXT` relevés
   sur `texte/version`, les étages 1, 3 et 4 de `legi_social_v1` à
   l'identique, ses trois seuils. `legi_social_v1` ne change pas (1.3.0).

## Conséquences

Mesuré sur `agents/DATA-15.sqlite` (copie de la base la plus complète : KALI,
trois codes sociaux, `NOTA` lus), §2.9 de
[`02`](../02_these_et_architecture.md) :

- **Ajout sans `--force`** : `build --fond legi` relit les 32 archives pour
  les huit codes seuls, 9 min 44 s, 385 Mo ; **55 522 nœuds** créés
  (46 516 rédactions, 8 998 subdivisions, 8 textes : l'inventaire des XML à
  deux rédactions près) ; étage 4 : +412 renvois ; base +0,50 Go. Rejeu
  suivant : **0 ligne** (52 s) ; `build --fond kali` : 0 ligne, étage 2
  inchangé (23 168 créateurs, 81,55 %).
- **Le social intact**, ligne à ligne contre la base d'avant : nœuds KALI et
  sociaux, arêtes, renvois sociaux, rattachements, chroniques identiques ;
  seuils de `legi_social_v1` inchangés (273, 100 %, 100 %), mesurés
  désormais sur ses trois codes ; banc (c) : 194/200, fichier de réponses
  identique octet pour octet à l'intégration n° 3.
- **Seuils de `legi_fiscal_v1`** : 402 chroniques se chevauchent (546 paires,
  toutes consignées), `NOTA` lu à 100 % (15 774 rédactions à `NOTA`).
- **Couverture** des liens KALI vers un code en base : 94,95 % → 95,36 % ;
  renvois vers le CGI résolus 372 sur 407 (91,4 %), sans changer l'étage 4.
- **Coût évité** par la passe commune (B2 plutôt que B1) : une relecture de
  LEGI par sœur (295 s sur l'instantané, 0,2 à 1,4 s par delta) et les
  étages de base répétés (44 à 52 s par build).
- Tests : `tests/test_legi_fiscal.py` (sœurs refusées si elles se
  recouvrent, une passe, ajout d'une sœur sans `--force` égal à un rejeu
  complet, `--force` d'une sœur seule, fichiers fiscaux réels).
- Un code ajouté plus tard (commerce, santé publique…) prend la même voie :
  une déclaration par assemblage, sans toucher au code.

Retour arrière :

- **Le fiscal** : retirer `cookbooks/legi_fiscal_v1/` ; `build --fond legi`
  rapporte alors les huit codes dans `en_base_hors_declaration`, sans y
  toucher. Pour les retirer de la base : supprimer les nœuds `fond = 'legi'`
  de ces `code`, les arêtes dont une extrémité est l'un d'eux, les lignes de
  `renvois` de ces codes, puis rejouer l'étage 4 ; ôter ces identifiants de
  `archives.perimetre`.
- **Les sœurs** : revenir à une seule déclaration par fonds, c'est remettre
  `for_fond` dans `run.build` ; le code des sœurs se réduit à une liste d'un
  élément, et les sorties d'une déclaration seule sont celles d'avant, au
  champ `declaration` des seuils près.
- **Option A** reste possible sans perte : fusionner les deux `textes` dans
  une déclaration renommée ; les données ne portent pas le nom du cookbook.
