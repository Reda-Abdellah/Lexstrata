"""Déclaration du cookbook : `build` l'exécute, et elle ne porte rien qu'il ignore.

Avant le 2 décembre 2026, `cookbooks/kali_idcc_v1/` était un YAML qu'aucun
code ne lisait : seuils non tenus, aucun build en échec, personne pour le
voir. Ces tests figent l'inverse.
"""
import pytest
from pydantic import ValidationError

from juris.corpus.dila import Mirror
from juris.cookbook.declaration import COOKBOOKS_ROOT, Cookbook, for_fond, load
from juris.cookbook.run import build
from juris.cookbook.stages.stage1_kali import KaliParser
from juris.cookbook.store import Store
from juris.schemas.common import Fond

KALI_TOML = COOKBOOKS_ROOT / "kali_idcc_v1" / "kali_idcc_v1.toml"

MINIMAL = """
[cookbook]
name = "essai"
version = "0.1.0"
fond = "legi"

[[stages]]
id = 1
name = "parsing"
llm = false
kind = "parser"
call = "juris.cookbook.stages.stage1_kali:KaliParser"

[[stages]]
id = 3
name = "chroniques"
llm = false
kind = "store"
call = "juris.cookbook.stages.stage3_chronicle:build_chronicles"

[[quality_gates]]
metric = "chroniques_avec_chevauchement"
op = "=="
value = 0
"""


def _ecrit(tmp_path, texte, nom="essai"):
    d = tmp_path / nom
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{nom}.toml"
    p.write_text(texte, encoding="utf-8")
    return p


# -- la déclaration réelle -------------------------------------------------

def test_declaration_kali_se_charge_et_designe_le_code():
    cb = for_fond(Fond.KALI)
    assert cb.cookbook.name == "kali_idcc_v1"
    assert cb.parser() is KaliParser
    assert [s.name for s in cb.store_stages()] == [
        "datation_opposabilite", "chroniques", "resolution_renvois",
        "rattachements"]   # étage 4 (DATA-03), étage 6 (DATA-10)
    assert {g.metric for g in cb.quality_gates} == {
        "extension_datee_pct", "chroniques_avec_chevauchement", "chevauchements_consignes_pct",
    }
    # Le seuil de 85 % ne s'abaisse pas en silence (décision 0003).
    ext = next(g for g in cb.quality_gates if g.metric == "extension_datee_pct")
    assert (ext.op, ext.value) == (">=", 85.0)
    ref = cb.ref()
    assert ref["path"] == str(KALI_TOML) and len(ref["sha256"]) == 64


def test_un_fonds_sans_declaration_est_refuse(tmp_path):
    with pytest.raises(LookupError, match="aucune"):
        for_fond(Fond.KALI, root=tmp_path)


def test_for_fond_choisit_par_fonds(tmp_path):
    _ecrit(tmp_path, MINIMAL)
    assert for_fond(Fond.LEGI, root=tmp_path).cookbook.name == "essai"


# -- schéma fermé : aucune valeur que le code ignore -----------------------

@pytest.mark.parametrize("ajout", [
    '\n[source]\nlicence = "Licence Ouverte 2.0"\n',                  # descriptif
    '\n[[stages]]\nid = 9\nname = "x"\nllm = false\nstatus = "a_faire"\n'
    'measured_coverage = 99.9\n',                                     # mesure figée
])
def test_cle_non_lue_refusee(tmp_path, ajout):
    with pytest.raises(ValidationError, match="Extra inputs"):
        load(_ecrit(tmp_path, MINIMAL + ajout))


def test_metrique_inconnue_refusee(tmp_path):
    texte = MINIMAL.replace("chroniques_avec_chevauchement", "anomalies_consignees")
    with pytest.raises(ValidationError, match="métrique inconnue"):
        load(_ecrit(tmp_path, texte))


def test_call_introuvable_refuse(tmp_path):
    texte = MINIMAL.replace("stage3_chronicle:build_chronicles", "stage3_chronicle:absente")
    with pytest.raises(ValidationError, match="introuvable"):
        load(_ecrit(tmp_path, texte))


def test_etage_a_faire_ne_porte_rien_d_executable(tmp_path):
    ajout = ('\n[[stages]]\nid = 4\nname = "renvois"\nllm = false\nstatus = "a_faire"\n'
             'kind = "store"\ncall = "juris.cookbook.stages.stage3_chronicle:build_chronicles"\n')
    with pytest.raises(ValidationError, match="à faire"):
        load(_ecrit(tmp_path, MINIMAL.split("[[quality_gates]]")[0] + ajout))


def test_un_seul_parseur(tmp_path):
    texte = MINIMAL.replace('kind = "store"', 'kind = "parser"')
    with pytest.raises(ValidationError, match="un seul étage `parser`"):
        load(_ecrit(tmp_path, texte))


# -- mesure des seuils -----------------------------------------------------

# node_id, chronicle_id, state, valid_start, valid_end, ext_start, anomalies
ROWS = [
    # chronique A : deux doublons d'intervalle (source), puis un raccord net
    ("a1", "a1", "REMPLACE",     "1988-01-01", "1991-09-17", None, None),
    ("a2", "a1", "MODIFIE",      "1988-01-01", "1991-09-17", None, None),
    ("a3", "a1", "VIGUEUR_ETEN", "1991-09-17", None,         "1992-01-01", None),
    # chronique B : recouvrement partiel, consigné ; puis un trou
    ("b1", "b1", "REMPLACE",     "2000-01-01", "2005-03-18", None,
     '["chevauchement:2005-03-18>2005-01-14"]'),
    ("b2", "b1", "REMPLACE",     "2005-01-14", "2010-01-01", None, None),
    ("b3", "b1", "VIGUEUR_ETEN", "2010-06-01", None,         None, None),
    # chronique C : une seule rédaction
    ("c1", "c1", "VIGUEUR_ETEN", "2001-01-01", None,         "2001-02-01", None),
]


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.sqlite")
    for node_id, chron, state, vs, ve, ext_start, anom in ROWS:
        s.db.execute(
            "INSERT INTO nodes(node_id,chronicle_id,fond,kind,num,idcc,state,valid_start,"
            "valid_end,ext_start,anomalies,first_seen,last_seen,provenance) "
            "VALUES (?,?,'kali','article','1','9999',?,?,?,?,?,'x','x','{}')",
            (node_id, chron, state, vs, ve, ext_start, anom),
        )
    s.db.commit()
    yield s
    s.close()


def test_seuils_mesures_et_rapportes_sans_decider(store):
    r = {g.metrique: g for g in for_fond(Fond.KALI).evaluate(store.db)}

    ext = r["extension_datee_pct"]
    assert ext.mesure == 66.67 and ext.tenu is False          # 2 datés sur 3 étendus
    assert ext.details == {"articles_etendus": 3, "dates": 2, "non_dates": 1}

    ch = r["chroniques_avec_chevauchement"]
    assert ch.mesure == 2 and ch.tenu is False
    assert ch.details["paires_chevauchement"] == 2
    assert ch.details["dont_intervalle_identique"] == 1
    assert ch.details["dont_recouvrement_partiel"] == 1
    assert ch.details["paires_trou"] == 1
    assert ch.details["chroniques_multi_versions"] == 2

    co = r["chevauchements_consignes_pct"]
    assert co.mesure == 50.0 and co.tenu is False             # b1 consigné, a1/a2 non
    assert co.details == {"paires_chevauchement": 2, "consignees": 1}

    assert "NON TENU" in ext.ligne() and "66.67" in ext.ligne()


def test_base_vide_non_mesurable_plutot_que_tenu(tmp_path):
    s = Store(tmp_path / "vide.sqlite")
    r = {g.metrique: g for g in for_fond(Fond.KALI).evaluate(s.db)}
    s.close()
    assert r["extension_datee_pct"].mesure is None
    assert r["extension_datee_pct"].tenu is None
    assert "non mesurable" in r["extension_datee_pct"].ligne()
    # Sans chevauchement, rien à consigner.
    assert r["chroniques_avec_chevauchement"].tenu is True
    assert r["chevauchements_consignes_pct"].mesure == 100.0


# -- build exécute la déclaration ------------------------------------------

def test_build_execute_les_etages_declares_et_rapporte_chaque_seuil(tmp_path, capsys):
    cb = load(KALI_TOML)
    out = build(cookbook=cb, db_path=tmp_path / "b.sqlite",
                mirror=Mirror(tmp_path / "data"), archives=[])
    assert {"datation_opposabilite", "chroniques", "rattachements", "store"} <= out.keys()
    assert [s["metrique"] for s in out["seuils"]] == [g.metric for g in cb.quality_gates]
    assert out["cookbook"]["sha256"] == cb.ref()["sha256"]
    assert out["cookbook"]["etages"][-2:] == [
        {"id": 5, "name": "qualification_langue", "llm": True, "status": "a_faire"},
        {"id": 6, "name": "rattachements", "llm": False, "status": "actif"},
    ]
    sortie = capsys.readouterr().out
    assert "seuils de kali_idcc_v1" in sortie and "extension_datee_pct >= 85" in sortie


def test_build_refuse_un_fonds_contraire_a_la_declaration(tmp_path):
    with pytest.raises(ValueError, match="déclare kali"):
        build(cookbook=load(KALI_TOML), fond=Fond.LEGI, db_path=tmp_path / "b.sqlite",
              mirror=Mirror(tmp_path / "data"), archives=[])


def test_build_execute_un_autre_cookbook_sans_toucher_au_code(tmp_path):
    # La forme que DATA-02 reprendra pour LEGI : une déclaration, pas de dictionnaire
    # de parseurs dans run.py. Ici, sans étage 2 : sa sortie n'apparaît pas.
    cb = load(_ecrit(tmp_path, MINIMAL))
    assert isinstance(cb, Cookbook) and cb.fond is Fond.LEGI
    out = build(cookbook=cb, db_path=tmp_path / "b.sqlite",
                mirror=Mirror(tmp_path / "data"), archives=[], verbose=False)
    assert "chroniques" in out and "datation_opposabilite" not in out
    assert [s["metrique"] for s in out["seuils"]] == ["chroniques_avec_chevauchement"]
