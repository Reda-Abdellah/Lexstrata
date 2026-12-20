# 0023 — Archive BOFiP : sonder les emplacements, garder chaque stock mensuel, budget et timer du jeudi

- Date : 2026-12-07
- Statut : acceptée (Reda, 2026-12-07, validée en bloc avec les décisions proposées 0007 à 0025)
- Proposée à l'origine (prise en autonomie, à valider par Reda ; INFRA-03)

## Contexte

Recommandation 4 de `07` (§6.4) : le jeu ouvert `bofip-impots` ne donne que
la version en vigueur ; archiver ce qu'il publie, à mesure, est la seule
façon d'avoir plus tard l'historique daté qu'exige l'art. L. 80 A du LPF.

Mesuré le 2026-12-07 (§8 de `03`) :

- le serveur sert des **emplacements tournants** : `flux/<n>` est la semaine
  ISO de la date de fin, `stock/<n>` le mois ; un emplacement est réécrit
  l'année suivante. Il garde ainsi un an : 11 stocks mensuels (depuis le
  2025-12-24) et 49 flux hebdomadaires ;
- le **catalogue** Opendatasoft n'en annonce que 7 : le stock du
  2025-12-24, présenté comme le stock courant, et les six derniers flux ;
- chaque fichier a une **empreinte MD5** publiée ; le serveur ne donne pas
  de `Content-Length` ;
- un stock pèse 117 Mo (234 Mo en juillet 2026), un flux de 3 Ko à 0,5 Mo ;
- les flux ont des trous (4 périodes, 6 semaines sur un an) et ne disent pas
  ce qui est retiré : un document rapporté disparaît seulement du stock
  suivant.

## Décision

1. **Lister par le catalogue et par sondage des emplacements** (`flux/1` à
   `flux/53`, `stock/1` à `stock/12`), dédoublonnés. Le catalogue seul
   laisserait 54 des 61 ressources ; il aurait fallu passer au moins toutes
   les six semaines pour ne perdre aucun flux, alors qu'avec le sondage
   l'emplacement donne un an.
2. **Identité d'une version publiée : (nom de fichier, MD5 publié)**. Le
   registre est indexé par chemin local, une entrée par version. Une
   version archivée n'est jamais réécrite (lien dur sur une cible absente,
   puis lecture seule) ; si un nom revient avec un autre contenu, la
   nouvelle version s'écrit à côté, datée par son `Last-Modified`.
3. **Garder chaque stock mensuel**, pas seulement le premier : ils seuls
   montrent un retrait, et ils recouvrent les semaines sans flux. Coût :
   ≈ 1,4 Go par an.
4. **Budget de 2 Go par défaut sur `raw/bofip/`, qui ne coupe que les
   stocks** ; les flux passent toujours (9 Mo par an). Marge de 5 Go libres
   sur le disque, pour tout. Une ressource sautée est journalisée et la
   passe rend 3 : l'unité systemd passe en échec, visible dans
   `systemctl --user --failed`. Au rythme mesuré, le budget arrête les
   stocks après quatre ou cinq stocks de plus, vers avril ou mai 2027
   (estimation : 1,29 Go, plus 118 Mo par mois, plus une réserve égale au
   plus gros stock archivé, 234 Mo) ; le relever est une ligne
   (`Environment=JURIS_BOFIP_BUDGET_GO=` dans l'unité, ou `--budget-go`).
5. **Timer utilisateur hebdomadaire**, le jeudi à 10 h (Europe/Paris),
   `Persistent=true`. Pas quotidien : les flux sont hebdomadaires, publiés
   le jeudi vers 01 h 30 UTC, et un emplacement vit un an ; une publication
   en retard est prise le jeudi suivant.
6. **Hors archive** : `bofip-vigueur` (le même contenu que le stock, en
   CSV : 194 890 359 octets par export hebdomadaire, ≈ 10 Go par an) et le
   JSON du catalogue (sa description `contenu` est recopiée au registre).

## Conséquences

- La première passe a pris tout ce que le serveur gardait : l'archive
  commence le 2026-12-07 mais remonte, par les stocks, au 2025-12-24.
- Le stock de juin 2026 (vide) et celui de juillet 2026 (arborescence
  doublée sous un chemin absolu) sont archivés tels quels, avec leur
  anomalie au registre.
- Le budget est un choix de prudence pour `/var` (22 Go libres), pas une
  limite de la méthode : Reda le relève ou déplace `raw/bofip/`.
- Revenir en arrière : `infra/install-bofip-timer.sh --desinstaller`, puis
  supprimer `raw/bofip/` si on renonce à l'archive (ce qui est passé
  ne se retrouvera pas).
