# 0035 — Une seule règle pour les chemins des données, et aucun chemin de machine dans le code

- Date : 2026-12-20
- Statut : acceptée (Reda, 2026-12-20)
- Tâche : INFRA-05, dans l'ouverture du projet (EPIC-OUVERTURE)

## Contexte

Dix emplacements du code fixaient chacun leur valeur par défaut, un chemin
absolu propre à la machine de travail ; certains lisaient `JURIS_DATA_ROOT`
ou `JURIS_DB`, d'autres non. Le dépôt public ne peut porter aucun chemin de
machine : le premier export en comptait 38, dans le code, la configuration
MCP, le skill et les documents.

Un défaut relatif au dossier courant (`./data`) aurait été plus court, mais
il casse dans les worktrees d'agents, qui n'ont pas ce lien, et quand le
serveur MCP est lancé depuis un autre dossier.

## Décision

- Une seule règle, dans `juris/config.py` :
  - racine des données (`raw/`, `eval/`, `derived/`) : `JURIS_DATA_ROOT`,
    sinon `$XDG_DATA_HOME/lexstrata`, soit `~/.local/share/lexstrata` ;
  - base servie : `JURIS_DB`, sinon `<racine>/derived/juris.sqlite` ;
  - une variable vide compte comme absente ; les deux se lisent à l'appel.
- Tout le code passe par elle : `scripts/juris.py`, le serveur MCP, la
  ligne de commande de l'articulation, les bancs, les relevés. Les constantes
  de module (`DEFAULT_DATA_ROOT`, `DEFAULT_DB`…) restent, calculées par la
  règle, pour les modules qui les importent.
- `.mcp.json` ne fixe aucun chemin : le serveur prend son défaut, et
  `JURIS_DB` reste possible.
- Les documents écrivent `$JURIS_DATA_ROOT/...`.
- Une machine dont les données vivent ailleurs pose un lien symbolique depuis
  la racine par défaut, ou définit `JURIS_DATA_ROOT`. La machine de travail
  pose un tel lien : rien n'a changé pour elle.

## Conséquences

- `tests/test_config.py` fige l'ordre de la règle et refuse tout chemin
  absolu de machine dans `juris/` et `scripts/`.
- L'export public trouve 0 fuite au lieu de 38 ; ses 825 tests passent sans
  données, dans un dossier où `JURIS_DATA_ROOT` est vide.
- Le dossier par défaut porte le nom du projet, Lexstrata ; le paquet Python
  reste `juris`.
- Complète la décision 0017 (bases dérivées sur un autre disque, atteintes
  par un lien depuis `derived/`), qui reste valable sous la nouvelle racine.
