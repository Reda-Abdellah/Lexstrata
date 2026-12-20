"""Où vivent les données : une seule règle pour tout le paquet (INFRA-05).

* Racine des données (`raw/`, `eval/`, `derived/`) : `JURIS_DATA_ROOT` s'il
  est défini, sinon `$XDG_DATA_HOME/lexstrata`, c'est-à-dire
  `~/.local/share/lexstrata` par défaut. Absolue, elle ne dépend pas du
  dossier courant : la ligne de commande, le serveur MCP et les worktrees
  trouvent la même base.
* Base servie : `JURIS_DB` si elle est définie, sinon
  `<racine>/derived/juris.sqlite`.

Une machine dont les données vivent ailleurs pose un lien symbolique depuis
la racine par défaut, ou définit `JURIS_DATA_ROOT`. Une variable vide compte
comme absente.
"""
from __future__ import annotations

import os
from pathlib import Path

NOM = "lexstrata"


def racine_donnees() -> Path:
    """Racine des données, lue dans l'environnement à chaque appel."""
    if v := os.environ.get("JURIS_DATA_ROOT"):
        return Path(v)
    xdg = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(xdg) / NOM


def base_par_defaut() -> Path:
    """Base SQLite servie quand aucune n'est donnée : `JURIS_DB`, sinon la référence."""
    if v := os.environ.get("JURIS_DB"):
        return Path(v)
    return racine_donnees() / "derived" / "juris.sqlite"
