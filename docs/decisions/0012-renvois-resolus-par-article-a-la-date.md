# 0012 — Renvois au Code du travail : un lien par arête, l'article plutôt que la rédaction citée, une table `renvois`

- Date : 2026-12-06
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine — prise en autonomie par DATA-03, à valider par Reda

## Contexte

DATA-08 a montré que les « 96 144 renvois non résolus » étaient surtout des
liens de provenance, et que les vraies citations du Code du travail (83 316
`LIEN` dans les XML KALI) étaient réduites à 46 305 arêtes, l'article cité
perdu (§2.7 de `docs/02`). DATA-03 les résout à l'étage 4. Mesuré sur la
base (§2.5 de `docs/02`) :

- l'identifiant `LEGIARTI` qu'un lien KALI donne est, dans **100 %** des
  64 485 citations d'article résolues par identifiant, celui de la
  **première** rédaction de la chronique ; Légifrance le lie en
  `categorieLien=cid`. Il désigne l'article, pas la rédaction en vigueur au
  moment du renvoi ; 1 002 de ces identifiants n'existent plus nulle part ;
- la résolution par numéro, à la date de la rédaction qui renvoie, retrouve
  la même chronique que l'identifiant dans 64 477 cas sur 64 483 (les 6
  autres : date inconnue ou numéro ambigu), et jamais une autre ;
- les textes des conventions citent le code en clair bien au-delà des liens
  de la source : 47 278 références écrites, nommant le code, qu'aucun lien de
  la même rédaction ne porte ;
- la source se contredit 60 fois : un lien vers le Code du travail là où le
  texte écrit « du code de la sécurité sociale » (ou rural, de la
  construction…).

## Décision

1. **Un lien de la source, une arête.** L'élément lié (`dst_element`), à
   défaut de cible le libellé, entre dans l'identité des arêtes de lien
   (`identite_arete`). Les arêtes écrites sous l'identité de DATA-07 sont
   retirées par l'étage 2 une fois réécrites, exactement : identifiant
   différent de celui que leur propre contenu donne, et réécriture présente
   (`purger_liens_reidentifies`).
2. **Le renvoi désigne l'article (la chronique)** ; la rédaction est lue à
   une date. La table garde la rédaction citée (`redaction`), la chronique
   (`chronique`), la rédaction en vigueur au début de la rédaction qui
   renvoie (`a_la_date`) et l'écart entre les deux (`ecart`).
3. **Ordre de résolution** : identifiant ; à défaut numéro à la date
   (`numero_date`) ; à défaut, si une seule chronique porte ce numéro dans
   tout le code, l'article sans rédaction datée (`numero`). Plusieurs
   chroniques : non résolu.
4. **Grammaire des références écrites, code nommé seulement** (« du code du
   travail », « C. trav. », « du même code » quand le dernier code nommé est
   le Code du travail). Un numéro sans code nommé n'est pas attribué : la
   santé publique, les collectivités territoriales, les transports numérotent
   aussi en L. 1234-5. « du présent code » n'est pas attribué.
5. **Le texte fait foi contre le lien** : un lien que le texte de la même
   rédaction rattache, à chaque occurrence, à un autre code nommé n'est pas
   résolu (`contredit_par_le_texte`), et la contradiction est consignée dans
   `anomalies` (`renvoi_contredit:<numéro>:<identifiant>`), sans rien
   corriger dans `edges`.
6. **Concordance** : la liste des chroniques qui reprennent l'article cité,
   par les arêtes `concorde`, transitivement (ancien code, recodification,
   renumérotations du nouveau code). La lecture à une date retient celles qui
   ont une rédaction en vigueur.
7. **Une table `renvois`, pas des arêtes** : un renvoi porte plusieurs faits
   qu'une arête ne tient pas, et une arête sans `typelien` partant de KALI
   serait prise par l'étage 2 pour un lien non relu.
8. Le compteur `renvois_non_resolus` de `Store.stats()` devient
   `liens_sans_cible` (même définition, nom juste) ; les renvois au code et
   leurs échecs sont comptés à part (`renvois`).

## Conséquences

- Résolution des liens de la source : 0 en base avant (aucun étage 4),
  98,7 % après (82 310 sur 83 364) ; avec les libellés et le texte, 136 063
  renvois résolus sur 138 176. Chiffres et causes au §2.5 de `docs/02`.
- Un `build --force` de KALI est nécessaire pour réécrire les arêtes de lien
  (262 962 retirées, 1 544 189 → 1 640 558 arêtes) ; l'étage 2 n'en est
  presque pas touché (+2 créateurs identifiés, 23 166 → 23 168).
- L'étage 4 est déclaré dans les deux cookbooks (KALI et LEGI) : un rejeu de
  l'un ou de l'autre recalcule la table, qui n'écrit que ce qui change.
- Revenir en arrière : remettre l'étage 4 `a_faire` dans les deux
  déclarations, `DROP TABLE renvois`, retirer les anomalies
  `renvoi_contredit:…` ; pour l'identité des arêtes, retirer l'élément lié de
  `identite_arete` et rejouer KALI avec `--force` (la purge, symétrique,
  retire alors les arêtes de DATA-03 doublées). Pour ne garder que les
  liens de la source, filtrer `origine = 'lien'`.
- La requête (`pit`, `lire`) n'expose pas encore les renvois : besoin
  rapporté à ACCES-03. `cibles_a_la_date` et `citants_a_la_date` sont les
  lectures dont DATA-11 a besoin.
