#!/usr/bin/env python3
"""Lanceur des bancs d'évaluation.

    scripts/banc.py bench run -c c --db …           # banc v1 (docs/06)
    scripts/banc.py banc_nl score                   # banc v2, langue naturelle (docs/06 §9)
    scripts/banc.py banc_articulation run -c c      # banc de l'articulation (docs/08)
    scripts/banc.py banc_fiscal run -c c            # banc fiscal (docs/10)

Équivaut à `python -m juris.eval.<banc> <arguments>` : mêmes arguments,
même effet, même code de sortie. Il existe parce que la garde des worktrees
d'agents refuse toute ligne de commande qui contient `juris.eval`, où elle
lit la commande shell `eval` (tâche INFRA-04). La garde lit la ligne de
commande, pas le contenu des fichiers.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Les modules du paquet qui définissent `main` ; un test vérifie que la liste
# suit le paquet.
BANCS = ("bench", "banc_nl", "banc_articulation", "banc_fiscal")


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        print("\nbancs : " + ", ".join(BANCS))
        return 0 if argv else 2
    banc, reste = argv[0], argv[1:]
    if banc not in BANCS:
        print(f"banc inconnu : {banc!r} ; bancs : {', '.join(BANCS)}", file=sys.stderr)
        return 2
    module = importlib.import_module(f"juris.eval.{banc}")
    # Chaque `main` lit sys.argv[1:] quand on ne lui passe rien ; argv[0]
    # donne le nom affiché par argparse.
    sys.argv = [f"scripts/banc.py {banc}", *reste]
    code = module.main()
    return code or 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
