"""Serveur MCP en lecture seule sur la base (ACCES-02).

Deux modules, et aucune règle de sélection dans l'un ou l'autre :

* `outils` : le contrat des six outils (arguments typés, descriptions,
  schémas) et leur appel, qui délègue à `juris.query.lecture.Lecture` ; les
  sorties sont les modèles de `juris.query.sorties`, sérialisés comme
  `juris.py … --json` ;
* `stdio` : le transport, JSON-RPC 2.0 sur l'entrée et la sortie standard,
  réduit à ce qu'un serveur d'outils doit parler (décision 0009).

Lancer : `.venv/bin/python -m juris.serve [--db chemin]`, depuis la racine
du dépôt ; Claude Code le lance seul par `.mcp.json`.
"""
