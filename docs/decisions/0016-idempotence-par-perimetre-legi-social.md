# 0016 — Idempotence par archive et par périmètre ; les codes sociaux dans `legi_social_v1` ; renvois vers tout code en base

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par DATA-14, à valider par Reda.
  Complète les décisions 0008 (périmètre déclaré) et 0012 (renvois) ; ne
  les remplace pas.

## Contexte

Reda a décidé le 2026-12-07 la trajectoire B1 de l'étude de généralisation
(§6.4 de [`07`](../07_generalisation.md)) : ajouter le Code de la sécurité
sociale et le Code de l'action sociale et des familles au Code du travail,
pour finir la verticale sociale. Préalables mesurés (§2 et §6.1 de `07`) :

- l'idempotence était **par nom d'archive** (`Store.archive_done`) : ajouter
  un code à une base qui a rejoué LEGI ne faisait rien sans `--force`, et
  `--force` rejoue les 32 archives LEGI pour tous les textes (7 à 11 min) ;
- l'étage 4 était écrit pour le Code du travail seul : constante
  `CODE_DU_TRAVAIL`, grammaire « du code du travail », contradiction
  lien/texte vue du seul Code du travail ;
- l'articulation (DATA-11) rangeait L. 912-1 du code de la sécurité sociale
  `hors_base` et ne rattachait les articles qui le citent que par le libellé
  de leur lien (`lien_autre_code`), sans rédaction datée ;
- `_est_ancien` lisait toute partie « Annexes » comme l'ancien Code du
  travail ; le code de la sécurité sociale a une partie « Annexes » en
  vigueur (415 rédactions, relevé sur les XML).

## Décision

1. **Idempotence par (archive, unité du périmètre).** Un parseur qui déclare
   un périmètre (`LegiParser.perimetre`, les textes LEGI) le voit consigné
   par archive (`archives.perimetre`, JSON, colonne ajoutée à la première
   écriture). À `build` sans `--force`, une archive déjà rejouée est relue
   pour les seules unités qui lui manquent (`LegiParser.restreindre`) ; le
   contrôle du texte déclaré dans le XML reste celui du périmètre entier,
   pour qu'un rejeu partiel écrive exactement ce qu'un rejeu complet
   écrirait (vérifié par test : nœuds et arêtes identiques).
   - **Base antérieure** : le périmètre non consigné est déduit des textes
     dont la base porte le nœud `texte` (`Store.unites_en_base`). À
     déclaration inchangée, rien n'est rejoué, comme avant ; la déduction est
     rapportée (`perimetre.deduit_de_la_base`) et écrite au premier rejeu
     partiel.
   - **Ordre, par unité** : une unité s'ajoute à toutes les archives du fonds
     qui la manquent, dans l'ordre, ou le build refuse (archive plus récente
     qui l'a déjà lue, ou archive antérieure qui ne l'a pas lue et n'est pas
     rejouée).
   - **Retirer** un texte de la déclaration ne retire rien de la base : le
     build le rapporte (`perimetre.en_base_hors_declaration`).
   - Un fonds sans périmètre (KALI) garde l'idempotence par archive.
2. **Une déclaration, renommée** : `legi_code_travail_v1` devient
   `legi_social_v1` 1.2.0, `textes = [LEGITEXT000006072050,
   LEGITEXT000006073189, LEGITEXT000006074069]` (identifiants et titres
   relevés sur `texte/version`). Garder l'ancien nom aurait laissé un
   périmètre que le nom contredit ; aucune donnée en base ne porte le nom du
   cookbook (la sortie de `build` le porte, avec son SHA-256).
3. **Étage 4 pour tout code en base**, mêmes règles que la décision 0012 :
   - la grammaire identifie le code nommé (`Reference.code`) : le Code du
     travail, et `CODES_NOMMES` (sécurité sociale, action sociale, avec les
     variantes relevées dans le fonds) ; le nom écrit avant le numéro se lit
     en entier (« code de la sécurité sociale (art. L. 341-4) ») ; un sigle
     juste après le numéro vaut code nommé (« L. 212-4-6 CT », « L. 242-1
     CSS » : 50 et 28 occurrences) ; `rattachement` garde son sens d'avant,
     relatif au Code du travail ;
   - un lien vers un code X est contredit quand le texte rattache le numéro,
     à chaque occurrence, à un autre code nommé ; une anaphore ne l'emporte
     pas sur un lien vers un autre code ;
   - libellés et références écrites : vers chaque code en base que la
     grammaire identifie ; un nom non identifié (« code de la famille et de
     l'aide sociale », « du css » en minuscules) n'est pas attribué ;
   - l'« ancien code » reste propre au Code du travail.
4. **Niveau** des nouveaux articles : la règle de la décision 0010, une annexe
   suivant l'article qu'elle annexe aussi quand la source écrit « art. »
   (« Annexe 1 à l'art. R611-9 ») ; une annexe qui ne nomme pas d'article
   (tableaux des maladies professionnelles) reste sans niveau.
5. **Articulation** : un article cité par une matière dans un code en base
   se lit à la date comme un article du Code du travail (`resolu`, rédaction
   en vigueur) ; `lien_autre_code` ne vaut plus que pour un code hors base.

## Conséquences

Mesuré sur `agents/DATA-14.sqlite` (copie de la base d'intégration n° 3),
§2.7 bis de [`02`](../02_these_et_architecture.md) :

- **Ajout sans `--force`** : `build --fond legi` relit les 32 archives pour
  les deux textes seuls (périmètre de la base déduit : Code du travail),
  8 min 59 s, 330 Mo ; 52 861 nœuds créés, comme l'inventaire des XML ; le
  rejeu suivant écrit 0 ligne (1 min 06 s), `build --fond kali` aussi
  (étage 2 inchangé : 23 168 créateurs, 81,55 %). Le temps reste celui de la
  lecture de LEGI ; le gain est de ne rien réécrire du Code du travail.
- **En base** : sécurité sociale 40 912 nœuds, 12 234 chroniques (60,7 % à
  plusieurs rédactions) ; action sociale 11 949 nœuds, 4 670 chroniques ;
  +0,47 Go. Clé (code, numéro) : 95 numéros mêlent des chroniques (1,3 %)
  et 10 (0,4 %).
- **Couverture** des liens KALI vers un code : 83,96 % → **94,95 %** (en
  base ; 84,0 → 95,0 % sur les XML).
- **Renvois** : sécurité sociale 17 271 sur 17 560 (98,35 %), action sociale
  607 sur 616 (98,54 %), sans LLM ; échecs motivés (code entier, numéro
  absent, lien contredit). Le Code du travail gagne 25 références écrites
  (sigle « CT ») et 3 contradictions consignées, 136 085 sur 138 201.
  L'identifiant cité est l'identifiant commun de l'article (73 497 sur
  73 497), la première rédaction datée sauf pour L. 871-1 CSS (mort-née).
- **Articulation** au 2020-01-01 : 37 183 → 37 197 articles rattachés ; au 5°
  de L. 2253-1, 491 par lien → 561 par renvoi (137 gagnés, 12 perdus par la
  continuité, l'intitulé du livre ayant été renuméroté en 2006 ;
  échantillon : 20 justes sur 20).
- **Étage 3** : 5,4–6,0 s → 6,5–6,9 s (cache chaud). Pas un préalable à
  traiter à cette échelle.
- **Banc (c)** : 194/200, 1 affirmation fausse, 200 réponses identiques à
  l'intégration n° 3.

Détail et commandes : §2.7 bis de `02`.

Retour arrière :

- **Périmètre** : remettre `textes = ["LEGITEXT000006072050"]` ; pour
  retirer les deux codes de la base, supprimer les nœuds `fond = 'legi'`
  de `code` CSS et CASF, les arêtes dont une extrémité est l'un d'eux, les
  lignes de `renvois` de ces codes, et rejouer l'étage 4 ; remettre
  `archives.perimetre` à `["LEGITEXT000006072050"]`.
- **Idempotence** : la colonne `perimetre` est inerte pour un code qui ne la
  lit pas ; revenir à l'idempotence par nom, c'est ignorer la colonne.
- **Nom** : `git mv` inverse ; aucune donnée n'en dépend.
- **Étage 4** : la grammaire élargie change aussi le Code du travail, de
  peu et mesuré (sigle « CT », nom lu en entier) ; retirer `RE_SIGLE` et la
  lecture du nom entier rend les lignes d'avant.
