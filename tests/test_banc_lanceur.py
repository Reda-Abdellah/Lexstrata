"""Lanceur des bancs (`scripts/banc.py`, INFRA-04)."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
LANCEUR = RACINE / "scripts" / "banc.py"

sys.path.insert(0, str(RACINE / "scripts"))
import banc  # noqa: E402


def _lancer(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(LANCEUR), *args],
                          capture_output=True, text=True, cwd=RACINE, timeout=120)


def test_la_liste_suit_le_paquet():
    """Tout module de juris/eval qui définit `main` est lançable, et rien d'autre."""
    avec_main = {p.stem for p in (RACINE / "juris" / "eval").glob("*.py")
                 if re.search(r"^def main\(", p.read_text(encoding="utf-8"), re.M)}
    assert set(banc.BANCS) == avec_main


@pytest.mark.parametrize("nom", banc.BANCS)
def test_aide_de_chaque_banc(nom):
    r = _lancer(nom, "--help")
    assert r.returncode == 0, r.stderr
    assert f"scripts/banc.py {nom}" in r.stdout


def test_banc_inconnu():
    r = _lancer("inconnu")
    assert r.returncode == 2
    assert "banc inconnu" in r.stderr


def test_sans_argument():
    r = _lancer()
    assert r.returncode == 2
    assert "bancs :" in r.stdout

