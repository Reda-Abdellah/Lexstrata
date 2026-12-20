"""INFRA-05 : la règle unique des chemins (`juris/config.py`).

Ordre figé : la variable d'environnement, sinon `$XDG_DATA_HOME/lexstrata`,
sinon `~/.local/share/lexstrata` ; la base, `JURIS_DB`, sinon
`<racine>/derived/juris.sqlite`. Une variable vide compte comme absente.
Aucun chemin propre à une machine.
"""
from pathlib import Path

import pytest

from juris.config import base_par_defaut, racine_donnees


@pytest.fixture(autouse=True)
def _env_vide(monkeypatch, tmp_path):
    for k in ("JURIS_DATA_ROOT", "JURIS_DB", "XDG_DATA_HOME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "maison"))


def test_defaut_sous_le_dossier_des_donnees_utilisateur(tmp_path):
    racine = tmp_path / "maison" / ".local" / "share" / "lexstrata"
    assert racine_donnees() == racine
    assert base_par_defaut() == racine / "derived" / "juris.sqlite"


def test_xdg_data_home_puis_juris_data_root(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert racine_donnees() == tmp_path / "xdg" / "lexstrata"
    monkeypatch.setenv("JURIS_DATA_ROOT", str(tmp_path / "donnees"))
    assert racine_donnees() == tmp_path / "donnees"
    assert base_par_defaut() == tmp_path / "donnees" / "derived" / "juris.sqlite"


def test_juris_db_l_emporte_et_le_vide_compte_comme_absent(monkeypatch, tmp_path):
    monkeypatch.setenv("JURIS_DATA_ROOT", str(tmp_path / "donnees"))
    monkeypatch.setenv("JURIS_DB", str(tmp_path / "autre.sqlite"))
    assert base_par_defaut() == tmp_path / "autre.sqlite"
    monkeypatch.setenv("JURIS_DB", "")
    monkeypatch.setenv("JURIS_DATA_ROOT", "")
    assert base_par_defaut() == racine_donnees() / "derived" / "juris.sqlite"
    assert racine_donnees() == tmp_path / "maison" / ".local" / "share" / "lexstrata"


def test_lu_a_chaque_appel(monkeypatch, tmp_path):
    monkeypatch.setenv("JURIS_DATA_ROOT", str(tmp_path / "a"))
    avant = racine_donnees()
    monkeypatch.setenv("JURIS_DATA_ROOT", str(tmp_path / "b"))
    assert (avant, racine_donnees()) == (tmp_path / "a", tmp_path / "b")


def test_aucun_chemin_de_machine_dans_le_code():
    """Les chemins absolus d'une machine n'ont rien à faire dans le code."""
    racine = Path(__file__).resolve().parent.parent
    fichiers = [*(racine / "juris").rglob("*.py"), *(racine / "scripts").glob("*.py")]
    fautifs = [str(p.relative_to(racine)) for p in fichiers
               if "/var/lib/" in (t := p.read_text(encoding="utf-8")) or "/home/" in t]
    assert fautifs == []
