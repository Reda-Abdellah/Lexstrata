# 0033 — La base de référence porte ACCO : promue le 20 décembre

- Date : 2026-12-20
- Statut : acceptée (Reda, 2026-12-20 : « accepter 0031, fermer DATA-12, promouvoir ») ; exécutée selon la méthode de 0028

## Contexte

DATA-12 a mis en base les métadonnées des accords d'entreprise (décision
0031), mais seulement dans `derived/agents/nuit.sqlite`. La référence
`derived/juris.sqlite` (`d2f2ff3a…`, promue par 0028) n'avait pas ACCO. Or le
serveur MCP, la CLI et le skill lisent la référence. ACCES-05 sert ACCO par
un outil et par l'articulation : il faut donc une référence qui porte ACCO.

## Décision

- `derived/juris.sqlite` est désormais une copie de la base d'intégration
  après ingestion d'ACCO : sha256 `be9f5447be7c698a8e0461a7a97fe4a5f75be42ad55f4bd78728fe9ce7eaa8bd`,
  4 165 824 512 octets (KALI, LEGI social et fiscal, ACCO).
- La base d'intégration a été construite et rejouée le 20 décembre, sur le
  code du commit `3604d3d` pour tout ce que le build exécute (les fichiers
  modifiés depuis, non commités, ne servent qu'à la lecture) :
  - ingestion d'ACCO, 5 archives : 344,6 s, 560 Mo de mémoire au plus ;
    408 037 nœuds créés (et 12 dont seules les métadonnées changent d'une
    archive à l'autre) ;
  - rejeu sans `--force` d'ACCO (55,3 s), de KALI (416,8 s), puis de LEGI
    (111,5 s). Aucun n'a rien écrit : 0 fichier, 0 nœud, et le fichier n'a
    pas changé depuis l'ingestion (même date, même taille).
- Rien n'a changé hors ACCO. La comparaison table par table avec l'ancienne
  référence, lignes ACCO écartées, donne la même empreinte pour `archives`,
  `changelog`, `edges`, `nodes` (624 662), `rattachements` et `renvois`.
  L'index plein texte a les mêmes 441 518 documents : ACCO n'y est pas
  indexé. `suppressions` a deux lignes de plus, toutes deux ACCO : la liste
  de suppression du 16 novembre retire un avenant et son document
  (décision 0027). L'outil de DATA-12 (`stage1_acco empreintes`, puis
  `comparer`, entre `juris_2026-12-07.sqlite` et la nouvelle référence) dit
  de même : 14 tables comparées, identiques.
- Copie, puis empreinte vérifiée, puis renommage atomique : un processus qui
  tenait l'ancienne base continue de la lire.
- L'ancienne référence est gardée, intacte, sous
  `derived/juris_2026-12-07.sqlite` (`d2f2ff3a…`). C'est un lien dur posé
  avant le renommage, et c'est la base sur laquelle EVAL-07 mesure.
- Les bancs en condition (c) ne bougent pas. Celui de l'articulation est
  identique à l'octet au passage de DATA-23 (`c_acces05-promue` contre
  `c_data23-2apres`, 0 réponse qui tranche sur 50). Le banc fiscal donne les
  mêmes 115 réponses : seul le chemin de base noté dans `contexte` change.

## Conséquences

- Les chemins par défaut ne changent pas. Un serveur MCP démarré avant le
  renommage lit encore l'ancienne base : il faut le redémarrer (ou se
  reconnecter) pour voir ACCO.
- Sur cette base, `articulation_a_date` répond en contrat 0.5 (décision
  0034). Sur une base sans ACCO, il reste en 0.4, à l'octet.
- Pour rejouer EVAL-01, passer `--db …/derived/juris_2026-12-02.sqlite`.
  Pour les mesures de décembre faites avant ACCO, passer `--db
  …/derived/juris_2026-12-07.sqlite`.
- Revenir en arrière : renommer `juris_2026-12-07.sqlite` en `juris.sqlite`.
- Place : 4,2 Go de plus sur `/home`, 29 Go libres après la copie. Les
  `integration_n6.sqlite` (3,4 Go, sans référence) et `nuit.sqlite` (4,2 Go,
  ACCO de DATA-12) de `derived/agents/` sont libérables, si Reda le décide.
