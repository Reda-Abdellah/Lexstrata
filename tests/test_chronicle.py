"""Chroniques : la clé (IDCC, numéro) ne doit jamais servir à dater."""
import json
from datetime import date

import pytest

from juris.corpus.dila import Mirror
from juris.cookbook.declaration import Mesures, for_fond
from juris.cookbook.run import build
from juris.cookbook.stages.stage3_chronicle import _UnionFind, build_chronicles
from juris.cookbook.store import Store
from juris.schemas.common import (
    EdgeKind, Fond, LegalState, NodeKind, Provenance, Validity,
)
from juris.schemas.norm import NormEdge, NormNode, Scope


def test_composantes_connexes():
    uf = _UnionFind()
    uf.union("a", "b")
    uf.union("b", "c")
    uf.union("x", "y")
    assert uf.find("a") == uf.find("c")
    assert uf.find("x") == uf.find("y")
    assert uf.find("a") != uf.find("x")


def test_racine_stable_entre_rejeux():
    # L'identifiant de chronique est cité dans les sorties : il doit être le
    # même d'un build à l'autre, quel que soit l'ordre d'arrivée des liens.
    a = _UnionFind(); a.union("n2", "n1"); a.union("n3", "n2")
    b = _UnionFind(); b.union("n3", "n2"); b.union("n1", "n2")
    assert a.find("n3") == b.find("n3") == "n1"


def test_noeud_isole_est_sa_propre_chronique():
    uf = _UnionFind()
    assert uf.find("seul") == "seul"


# -- consignation des chevauchements et des trous (DATA-06) ------------------
#
# La base est écrite par `Store.upsert_nodes`, comme l'étage 1 l'écrit : c'est
# ce chemin qui réécrit `anomalies` quand une archive réémet un nœud.

def _id(n: str) -> str:
    return f"kali_arti:{n}"


def _node(n, debut, fin, *, etat="REMPLACE", anomalies=()):
    return NormNode(
        node_id=_id(n), fond=Fond.KALI, kind=NodeKind.ARTICLE, num="1",
        text=f"texte de {n}", state=LegalState(etat),
        validity=Validity(
            start=date.fromisoformat(debut) if debut else None,
            end=date.fromisoformat(fin) if fin else None,
        ),
        scope=Scope(idcc="9999"), anomalies=list(anomalies),
        provenance=Provenance(
            fond=Fond.KALI, archive="essai.tar.gz", path_in_archive=f"{n}.xml",
            sha256="0" * 64,
        ),
    ).with_text_hash()


def _chaine(*ids):
    """Liens de version entre rédactions successives, comme `LIEN_ART`."""
    return [NormEdge(src=_id(a), dst=_id(b), kind=EdgeKind.REMPLACE_VERSION)
            for a, b in zip(ids, ids[1:])]


INVERSEE = "validite_inversee:2010-06-01>2009-01-01"   # étage 1, fin neutralisée

SYNTHETIQUE = [
    # A : doublon d'intervalle, puis raccord net
    _node("A1", "1988-01-01", "1991-09-17"),
    _node("A2", "1988-01-01", "1991-09-17", etat="MODIFIE"),
    _node("A3", "1991-09-17", None, etat="VIGUEUR_ETEN"),
    # B : même début, fin différente
    _node("B1", "2000-01-01", "2010-01-01"),
    _node("B2", "2000-01-01", "2005-01-01"),
    # C : recouvrement partiel, puis trou ; C3 porte une anomalie de l'étage 1
    _node("C1", "2000-01-01", "2005-03-18"),
    _node("C2", "2005-01-14", "2010-01-01"),
    _node("C3", "2010-06-01", None, etat="VIGUEUR_ETEN", anomalies=[INVERSEE]),
    # D : début inconnu (trié en tête, compté) ; fin inconnue (ignorée)
    _node("D1", None, "2003-01-01"),
    _node("D2", "2002-01-01", None),
    _node("D3", "2004-01-01", None, etat="VIGUEUR_ETEN"),
    # E, F : dates qui se recouvrent, mais deux chroniques distinctes
    _node("E1", "2000-01-01", "2001-01-01"),
    _node("F1", "2000-06-01", None, etat="VIGUEUR_ETEN"),
]
ARETES = (_chaine("A1", "A2", "A3") + _chaine("B1", "B2") + _chaine("C1", "C2", "C3")
          + _chaine("D1", "D2", "D3"))

ATTENDU = {
    "A1": ["chevauchement:1988-01-01/1991-09-17:kali_arti:A2"],
    "A2": ["chevauchement:1988-01-01/1991-09-17:kali_arti:A1"],
    "A3": None,
    "B1": ["chevauchement:2000-01-01/2005-01-01:kali_arti:B2"],
    "B2": ["chevauchement:2000-01-01/2005-01-01:kali_arti:B1"],
    "C1": ["chevauchement:2005-01-14/2005-03-18:kali_arti:C2"],
    "C2": ["chevauchement:2005-01-14/2005-03-18:kali_arti:C1",
           "trou:2010-01-01/2010-06-01:kali_arti:C3"],
    "C3": [INVERSEE, "trou:2010-01-01/2010-06-01:kali_arti:C2"],
    "D1": ["chevauchement:2002-01-01/2003-01-01:kali_arti:D2"],
    "D2": ["chevauchement:2002-01-01/2003-01-01:kali_arti:D1"],
    "D3": None,
    "E1": None,
    "F1": None,
}


def _base(path, nodes=SYNTHETIQUE, edges=ARETES) -> Store:
    s = Store(path)
    s.upsert_nodes(nodes, archive="essai.tar.gz")
    s.upsert_edges(edges)
    return s


def _anomalies(s: Store) -> dict[str, object]:
    return {
        r["node_id"].split(":", 1)[1]: json.loads(r["anomalies"]) if r["anomalies"] else None
        for r in s.query("SELECT node_id, anomalies FROM nodes ORDER BY node_id")
    }


@pytest.fixture
def base(tmp_path):
    s = _base(tmp_path / "chron.sqlite")
    yield s
    s.close()


def test_chaque_forme_est_consignee_sur_les_deux_redactions(base):
    out = build_chronicles(base)
    assert _anomalies(base) == ATTENDU
    assert out["chevauchements_consignes"] == 4
    assert out["trous_consignes"] == 1
    assert out["redactions_avec_anomalie_d_intervalle"] == 9


def test_la_mesure_et_la_consignation_ne_divergent_pas(base):
    out = build_chronicles(base)
    m = Mesures(base.db)
    pct, details = m.chevauchements_consignes_pct()
    assert pct == 100.0
    assert details == {"paires_chevauchement": out["chevauchements_consignes"],
                       "consignees": out["chevauchements_consignes"]}
    i = m._intervalles
    assert (i["dont_intervalle_identique"], i["dont_meme_debut"],
            i["dont_recouvrement_partiel"]) == (1, 1, 2)
    assert i["paires_trou"] == out["trous_consignes"]


def test_rejeu_sans_changement_n_ecrit_aucune_ligne(base):
    build_chronicles(base)
    avant, ecritures = _anomalies(base), base.db.total_changes
    out = build_chronicles(base)
    assert base.db.total_changes == ecritures
    assert out["lignes_chronique_ecrites"] == out["lignes_anomalies_ecrites"] == 0
    assert out["anomalies_ajoutees"] == out["anomalies_retirees"] == 0
    assert _anomalies(base) == avant


def test_archive_qui_reemet_un_noeud_puis_etage3_retablit(base):
    # `upsert_nodes` réécrit `anomalies` avec celles du parseur seulement :
    # entre le rejeu et l'étage 3, les anomalies d'intervalle disparaissent,
    # celles de l'étage 1 restent. L'étage 3 les rétablit à l'identique.
    build_chronicles(base)
    consigne = _anomalies(base)
    base.upsert_nodes(SYNTHETIQUE, archive="delta.tar.gz")
    efface = _anomalies(base)
    assert efface["C3"] == [INVERSEE]
    assert efface["C1"] is None
    out = build_chronicles(base)
    assert _anomalies(base) == consigne
    assert out["anomalies_retirees"] == 0


def test_anomalie_devenue_fausse_retiree_etage1_conserve(base):
    # Un delta corrige la source : C2 commence à la fin de C1.
    build_chronicles(base)
    corrige = [_node("C2", "2005-03-18", "2010-01-01")]
    base.upsert_nodes(corrige, archive="delta.tar.gz")
    out = build_chronicles(base)
    a = _anomalies(base)
    assert a["C1"] is None                    # liste vide : NULL, comme à l'ingestion
    assert a["C2"] == ["trou:2010-01-01/2010-06-01:kali_arti:C3"]
    assert a["C3"] == [INVERSEE, "trou:2010-01-01/2010-06-01:kali_arti:C2"]
    assert out["chevauchements_consignes"] == 3
    assert out["anomalies_retirees"] == 1     # celle de C1 ; C2 a été réécrit par le delta
    assert Mesures(base.db).chevauchements_consignes_pct()[0] == 100.0


def test_chronique_qui_se_forme_puis_se_defait(base):
    build_chronicles(base)
    base.upsert_edges(_chaine("E1", "F1"))
    build_chronicles(base)
    a = _anomalies(base)
    assert a["E1"] == ["chevauchement:2000-06-01/2001-01-01:kali_arti:F1"]
    assert a["F1"] == ["chevauchement:2000-06-01/2001-01-01:kali_arti:E1"]
    base.db.execute("DELETE FROM edges WHERE src = ?", (_id("E1"),))
    base.db.commit()
    out = build_chronicles(base)
    assert _anomalies(base) == ATTENDU
    assert out["anomalies_retirees"] == 2 and out["lignes_chronique_ecrites"] == 1


def test_build_rapporte_le_seuil_tenu_et_rejoue_sans_ecrire(tmp_path):
    # Le critère d'acceptation, par le chemin réel : la déclaration KALI,
    # ses étages, puis ses seuils.
    db = tmp_path / "build.sqlite"
    _base(db).close()
    cb = for_fond(Fond.KALI)
    premier = build(cookbook=cb, db_path=db, mirror=Mirror(tmp_path / "data"),
                    archives=[], verbose=False)
    seuil = {s["metrique"]: s for s in premier["seuils"]}["chevauchements_consignes_pct"]
    assert (seuil["mesure"], seuil["tenu"]) == (100.0, True)
    assert seuil["details"] == {"paires_chevauchement": 4, "consignees": 4}
    second = build(cookbook=cb, db_path=db, mirror=Mirror(tmp_path / "data"),
                   archives=[], verbose=False)
    assert second["chroniques"]["lignes_chronique_ecrites"] == 0
    assert second["chroniques"]["lignes_anomalies_ecrites"] == 0


# -- cas réels, figés sur la base complète du 6 décembre 2026 ---------------

# IDCC 1465, art. 1 : deux doublons d'intervalle (REMPLACE et MODIFIE sur les
# mêmes dates), aux textes différents. À une date de ces intervalles, `pit`
# rend deux rédactions.
IDCC_1465 = [
    ("KALIARTI000005765803", "REMPLACE", "1988-01-01", "1991-09-17"),
    ("KALIARTI000005765804", "MODIFIE", "1988-01-01", "1991-09-17"),
    ("KALIARTI000005765805", "REMPLACE", "1991-09-17", "1996-06-04"),
    ("KALIARTI000005765806", "MODIFIE", "1991-09-17", "1996-06-04"),
    ("KALIARTI000005765807", "DENONCE", "1996-06-04", "2013-09-25"),
]
ATTENDU_1465 = {
    "KALIARTI000005765803": ["chevauchement:1988-01-01/1991-09-17:kali_arti:KALIARTI000005765804"],
    "KALIARTI000005765804": ["chevauchement:1988-01-01/1991-09-17:kali_arti:KALIARTI000005765803"],
    "KALIARTI000005765805": ["chevauchement:1991-09-17/1996-06-04:kali_arti:KALIARTI000005765806"],
    "KALIARTI000005765806": ["chevauchement:1991-09-17/1996-06-04:kali_arti:KALIARTI000005765805"],
    "KALIARTI000005765807": None,
}

# IDCC 1261, art. 1 (la chronique citée dans docs/02 §2) : une rédaction
# incluse dans la précédente, et deux trous.
IDCC_1261 = [
    ("KALIARTI000005845462", "REMPLACE", "1983-06-04", "1987-04-25"),
    ("KALIARTI000005845463", "REMPLACE", "1987-04-25", "1999-11-26"),
    ("KALIARTI000005845464", "REMPLACE", "1999-11-26", "2002-06-05"),
    ("KALIARTI000005845465", "REMPLACE", "2002-10-03", "2003-03-27"),
    ("KALIARTI000005845466", "REMPLACE", "2003-03-27", "2003-06-05"),
    ("KALIARTI000005845467", "REMPLACE", "2003-06-05", "2005-03-18"),
    ("KALIARTI000005845468", "REMPLACE", "2005-01-14", "2005-03-18"),
    ("KALIARTI000005845469", "REMPLACE", "2005-03-18", "2006-11-30"),
    ("KALIARTI000028511345", "REMPLACE", "2006-11-30", "2013-11-14"),
    ("KALIARTI000028511420", "VIGUEUR_ETEN", "2014-01-01", None),
]
ATTENDU_1261 = {n: None for n, *_ in IDCC_1261} | {
    "KALIARTI000005845464": ["trou:2002-06-05/2002-10-03:kali_arti:KALIARTI000005845465"],
    "KALIARTI000005845465": ["trou:2002-06-05/2002-10-03:kali_arti:KALIARTI000005845464"],
    "KALIARTI000005845467": ["chevauchement:2005-01-14/2005-03-18:kali_arti:KALIARTI000005845468"],
    "KALIARTI000005845468": ["chevauchement:2005-01-14/2005-03-18:kali_arti:KALIARTI000005845467"],
    "KALIARTI000028511345": ["trou:2013-11-14/2014-01-01:kali_arti:KALIARTI000028511420"],
    "KALIARTI000028511420": ["trou:2013-11-14/2014-01-01:kali_arti:KALIARTI000028511345"],
}


@pytest.mark.parametrize("redactions, attendu", [
    (IDCC_1465, ATTENDU_1465),
    (IDCC_1261, ATTENDU_1261),
], ids=["1465-doublons", "1261-inclusion-et-trous"])
def test_cas_reels(tmp_path, redactions, attendu):
    nodes = [_node(n, d, f, etat=e) for n, e, d, f in redactions]
    s = _base(tmp_path / "reel.sqlite", nodes, _chaine(*(n for n, *_ in redactions)))
    build_chronicles(s)
    assert _anomalies(s) == attendu
    assert Mesures(s.db).chevauchements_consignes_pct()[0] == 100.0
    s.close()
