"""Rattachement aux conventions : lecture des conteneurs, mesure des articles sans IDCC.

Puis (DATA-05, décision 0005) : nature et brochures ingérées par l'étage 1, et
restituées par `pit --idcc` à part des articles de la convention.
"""
import hashlib
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from juris.cookbook.rattachement import (
    ConteneurMeta,
    conteneur_meta,
    controle_ingestion,
    index_brochures,
    mesure,
    metas_de_la_base,
    restitution,
)
from juris.cookbook.stages.stage1_kali import KaliParser
from juris.cookbook.store import SCHEMA, Store
from juris.query.lecture import NOTE_HORS_CONVENTION_NON_CALCULE, Lecture
from juris.query.pit import PointInTime
from juris.query.sorties import AccordLie
from juris.schemas.common import EdgeKind, Fond, LegalState, NodeKind, Provenance, Validity
from juris.schemas.norm import NormEdge, NormNode, Scope

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
BANQUE = "kali_cont:KALICONT000005635780"        # IDCC 2120, brochure 3161
BANQUES_1975 = "kali_cont:KALICONT000005635692"  # TI, brochure 3161


def _meta(name: str) -> ConteneurMeta:
    return conteneur_meta(ET.fromstring((FIXTURES / name).read_bytes()))


def test_conteneur_ti_sans_idcc_mais_avec_brochure():
    m = _meta("conteneur_ti_banques_1975.xml")
    assert (m.nature, m.idcc, m.brochures) == ("TI", None, ("3161",))
    assert m.node_id == BANQUES_1975


def test_convention_porte_idcc_et_meme_brochure():
    m = _meta("conteneur_banque_2120.xml")
    assert (m.nature, m.idcc, m.brochures) == ("IDCC", "2120", ("3161",))
    assert m.activites == ("Banque",)


def test_convention_sans_brochure():
    m = _meta("conteneur.xml")
    assert (m.nature, m.idcc, m.brochures) == ("IDCC", "7024", ())


def test_index_ne_retient_que_les_conventions():
    metas = [_meta("conteneur_banque_2120.xml"), _meta("conteneur_ti_banques_1975.xml")]
    assert index_brochures(metas) == {"3161": {"2120"}}


@pytest.fixture
def db():
    """Base minimale : un cas par catégorie de la répartition."""
    c = sqlite3.connect(":memory:")
    c.executescript(SCHEMA)

    def node(nid, kind, idcc=None, title=None, path=None, start=None, end=None, state="VIGUEUR",
             fond="kali"):
        c.execute(
            "INSERT INTO nodes(node_id,fond,kind,idcc,title,path,state,valid_start,valid_end,"
            "first_seen,last_seen,provenance) VALUES (?,?,?,?,?,?,?,?,?,'t','t','{}')",
            (nid, fond, kind, idcc, title, path, state, start, end),
        )

    def contient(src, dst):
        c.execute("INSERT INTO edges(edge_id,src,dst,kind) VALUES (?,?,?,'contient')",
                  (f"{src}>{dst}", src, dst))

    node(BANQUE, "conteneur", idcc="2120", title="Banque")
    node(BANQUES_1975, "conteneur", title="Banques 1975")
    node("kali_cont:ANI", "conteneur", title="ANI")
    node("kali_cont:C16", "conteneur", idcc="16", title="Transports")
    for t in ("T1", "T2", "T3", "T4", "T5", "T6"):
        node(f"kali_text:{t}", "texte")
    contient(BANQUES_1975, "kali_text:T1")
    contient(BANQUES_1975, "kali_text:T2")
    contient(BANQUE, "kali_text:T2")          # TI et convention
    contient(BANQUE, "kali_text:T4")          # convention seule
    contient("kali_cont:ANI", "kali_text:T5")
    contient(BANQUE, "kali_text:T6")
    contient("kali_cont:C16", "kali_text:T6")  # listé sous une autre convention

    node("kali_arti:A1", "article", start="1975-06-01", end="2000-01-01", state="ABROGE")
    node("kali_arti:A1b", "article", start="1975-06-01", state="VIGUEUR")
    node("kali_arti:A2", "article")
    node("kali_arti:A3", "article", path='["Banques 1975"]')
    node("kali_arti:A4", "article")
    node("kali_arti:A5", "article")
    node("kali_arti:A6", "article")
    node("kali_arti:A7", "article", start="2017-01-01")
    node("kali_arti:A8", "article", idcc="2120", start="2000-01-01")
    node("legi_arti:L1", "article", start="2000-01-01", fond="legi")   # hors mesure (DATA-08)
    for a, t in [("A1", "T1"), ("A1b", "T1"), ("A1b", "T5"), ("A2", "T2"), ("A3", "T3"),
                 ("A4", "T4"), ("A5", "ABSENT"), ("A7", "T5"), ("A8", "T6")]:
        contient(f"kali_text:{t}", f"kali_arti:{a}")
    return c


@pytest.fixture
def metas():
    return [
        _meta("conteneur_banque_2120.xml"),
        _meta("conteneur_ti_banques_1975.xml"),
        ConteneurMeta("ANI", "TI", None, (), ("ANI - Assurance chômage",)),
        ConteneurMeta("C16", "IDCC", "16", ("3085",), ()),
    ]


def test_repartition_exclusive_sans_double_compte(db):
    m = mesure(db)
    assert (m["articles"], m["sans_idcc"]) == (9, 8)       # l'article LEGI n'y est pas
    assert m["repartition"] == {
        "ti_seul": 3, "ti_et_convention": 1, "convention_seule": 1,
        "texte_non_liste": 1, "texte_absent": 1, "sans_texte_parent": 1,
    }
    assert sum(m["repartition"].values()) == m["sans_idcc"]
    assert m["plusieurs_textes_parents"] == 1
    assert m["texte_non_liste_contexte_ti"] == 1


def test_texte_liste_sous_une_autre_convention(db):
    assert mesure(db)["listes_sous_une_autre_convention"] == {"articles": 1, "textes": 1, "idcc": 1}


def test_nature_lue_dans_la_source_donne_la_meme_repartition(db, metas):
    m = mesure(db, metas)
    assert m["repartition"] == mesure(db)["repartition"]
    assert m["nature_x_idcc"] == {"IDCC/avec IDCC": 2, "TI/sans IDCC": 2}


def test_brochure_situe_l_ancienne_convention_pas_l_ani(db, metas):
    s = mesure(db, metas)["situation_ti_seul"]
    assert (s["articles"], s["par_brochure"], s["non_situes"]) == (3, 2, 1)


def test_a_une_date_ce_que_idcc_tait(db, metas):
    d = mesure(db, metas, [date(1990, 1, 1)])["par_date"]["1990-01-01"]
    assert (d["en_vigueur"], d["lies_par_brochure"], d["idcc_touches"]) == (2, 2, "1/1")
    assert d["accords_par_idcc"]["max"] == 1


# ---------------------------------------------------------------------------
# Ingestion par l'étage 1 et restitution par `pit --idcc` (DATA-05)
# ---------------------------------------------------------------------------

ANI = "kali_cont:KALICONT000099999999"           # TI sans brochure, synthétique
T_1975 = "kali_text:KALITEXT000005656521"         # texte de base des banques 1975 (fixture)
T_2000 = "kali_text:KALITEXT000005678018"         # convention de la banque de 2000 (fixture)
T_ANI = "kali_text:KALITEXT000099999998"


def _prov(path, raw=b""):
    return Provenance(fond=Fond.KALI, archive="test.tar.gz", path_in_archive=path,
                      sha256=hashlib.sha256(raw or path.encode()).hexdigest())


def _article(nid, texte, start, end=None, state=LegalState.VIGUEUR, idcc=None, text="",
             fond=Fond.KALI):
    return (NormNode(node_id=nid, fond=fond, kind=NodeKind.ARTICLE, text=text,
                     state=state, validity=Validity(start=start, end=end),
                     scope=Scope(idcc=idcc), parents=[texte], provenance=_prov(nid)),
            NormEdge(src=texte, dst=nid, kind=EdgeKind.CONTIENT))


def _ecrire(store: Store) -> None:
    """Conteneurs réels passés par l'étage 1 ; un ANI et des articles synthétiques."""
    p = KaliParser(_prov)
    nodes, edges = [], []
    for name in ("conteneur_banque_2120.xml", "conteneur_ti_banques_1975.xml"):
        n, e = p.parse(name, (FIXTURES / name).read_bytes())
        nodes += n
        edges += e
    nodes.append(NormNode(node_id=ANI, fond=Fond.KALI, kind=NodeKind.CONTENEUR,
                          title="Accord national interprofessionnel", state=LegalState.VIGUEUR,
                          nature="TI", brochures=[], provenance=_prov(ANI)))
    edges.append(NormEdge(src=ANI, dst=T_ANI, kind=EdgeKind.CONTIENT))
    for n, e in (
        _article("kali_arti:A1", T_1975, date(1975, 6, 1), text="Retraite des agents"),
        _article("kali_arti:A2", T_1975, date(1975, 6, 1), date(2000, 1, 1),
                 LegalState.ABROGE, text="Chômages locaux"),
        _article("kali_arti:A3", T_1975, date(1975, 6, 1), text="Droit syndical"),
        _article("kali_arti:N1", T_ANI, date(2009, 1, 1), text="Assurance chômage"),
        _article("kali_arti:C1", T_2000, date(2000, 1, 1), state=LegalState.VIGUEUR_ETEN,
                 idcc="2120", text="Retraite des salariés de la banque"),
        _article("legi_arti:L1", "legi_text:X", date(2000, 1, 1), text="Retraite",
                 fond=Fond.LEGI),
    ):
        nodes.append(n)
        edges.append(e)
    store.upsert_nodes(nodes, archive="test.tar.gz")
    store.upsert_edges(edges)


@pytest.fixture
def banques(tmp_path) -> Path:
    path = tmp_path / "juris.sqlite"
    s = Store(path)
    _ecrire(s)
    s.close()
    return path


def test_store_ecrit_nature_et_brochures_des_seuls_conteneurs(banques):
    c = sqlite3.connect(banques)
    rows = {r[0]: r[1:] for r in c.execute("SELECT node_id, nature, brochures FROM nodes")}
    assert rows[BANQUE] == ("IDCC", '["3161"]')
    assert rows[BANQUES_1975] == ("TI", '["3161"]')
    assert rows[ANI] == ("TI", "[]")                      # vide : la source n'en donne pas
    assert rows["kali_arti:A1"] == (None, None)           # NULL : sans objet


def test_rejeu_idempotent_et_migration_d_une_base_anterieure(tmp_path):
    ancien = SCHEMA.replace("    nature         TEXT,", "").replace("    brochures      TEXT,", "")
    assert "brochures" not in ancien
    path = tmp_path / "ancienne.sqlite"
    sqlite3.connect(path).executescript(ancien)
    lu = PointInTime(path)                                # lecture : rien n'est ajouté
    assert lu.outside_agreements(date(1990, 1, 1), "2120") is None
    lu.close()
    assert "brochures" not in {r[1] for r in sqlite3.connect(path).execute(
        "PRAGMA table_info(nodes)")}
    s = Store(path)
    _ecrire(s)                                            # écriture : colonnes ajoutées
    avant = s.db.execute("SELECT node_id, nature, brochures FROM nodes ORDER BY 1").fetchall()
    _ecrire(s)
    assert s.db.execute("SELECT node_id, nature, brochures FROM nodes ORDER BY 1").fetchall() \
        == avant
    assert s.db.execute("SELECT COUNT(*) FROM changelog WHERE event <> 'created'").fetchone()[0] \
        == 0
    s.close()


def test_pit_idcc_liste_a_part_l_accord_lie_par_brochure(banques):
    lec = Lecture(banques)
    r = lec.norme_a_date(date(1990, 1, 1), idcc="2120")
    assert r.articles == []                               # la convention de 2000 : rien en 1990
    h = r.hors_convention
    assert h.articles_en_vigueur == 3                     # A1, A2, A3 ; pas L1 (LEGI)
    assert h.accords_lies_par_brochure == [AccordLie(
        node_id=BANQUES_1975, lien="brochure", brochure="3161", articles_en_vigueur=3,
        titre="Convention collective nationale de travail du personnel des banques mise à "
              "jour au 1er juin 1975.")]
    assert h.accords_non_situes == 0                      # l'ANI n'est pas encore en vigueur
    assert any("partagent une brochure" in a and "2120" in a for a in r.avertissements)
    lec.close()


def test_accord_non_situe_decompte_jamais_liste(banques):
    lec = Lecture(banques)
    h = lec.norme_a_date(date(2010, 1, 1), idcc="2120").hors_convention
    assert [x.node_id for x in h.accords_lies_par_brochure] == [BANQUES_1975]
    assert h.accords_lies_par_brochure[0].articles_en_vigueur == 2
    assert (h.articles_en_vigueur, h.accords_non_situes) == (3, 1)   # A1, A3, N1 ; l'ANI
    # A2, abrogé en 2000, n'est plus compté
    # une convention sans conteneur en base : aucun lien, le décompte reste
    h = lec.norme_a_date(date(2010, 1, 1), idcc="16").hors_convention
    assert (h.accords_lies_par_brochure, h.accords_non_situes) == ([], 1)
    lec.close()


def test_filtres_de_texte_appliques_aux_accords(banques):
    lec = Lecture(banques)
    r = lec.norme_a_date(date(2010, 1, 1), idcc="2120", contient="Retraite")
    assert [a.node_id for a in r.articles] == ["kali_arti:C1"]
    h = r.hors_convention
    assert h.articles_en_vigueur == 1
    assert [(x.node_id, x.articles_en_vigueur) for x in h.accords_lies_par_brochure] == \
        [(BANQUES_1975, 1)]
    assert h.accords_non_situes == 0                      # l'ANI ne parle pas de retraite
    lec.close()


def test_brochures_lues_en_partie_non_calcule(banques):
    c = sqlite3.connect(banques)
    c.execute("UPDATE nodes SET brochures = NULL WHERE node_id = ?", (ANI,))
    c.commit()
    lec = Lecture(banques)
    h = lec.norme_a_date(date(2010, 1, 1), idcc="2120").hors_convention
    assert (h.accords_lies_par_brochure, h.accords_non_situes) == (None, None)
    assert h.note == NOTE_HORS_CONVENTION_NON_CALCULE
    assert h.articles_en_vigueur == 3                     # ce qui ne dépend pas des brochures
    lec.close()


def test_controle_d_ingestion_et_restitution(banques):
    c = sqlite3.connect(banques)
    source = [_meta("conteneur_banque_2120.xml"), _meta("conteneur_ti_banques_1975.xml")]
    r = controle_ingestion(metas_de_la_base(c), source)
    assert (r["identiques"], r["ecarts"], r["exemples"]) == (2, 1, ["KALICONT000099999999"])
    pit = PointInTime(banques)
    r = restitution(pit, [date(1990, 1, 1), date(2010, 1, 1)])
    pit.close()
    assert r["2010-01-01"]["accords_en_vigueur"] == 2
    assert r["2010-01-01"]["accords_lies_a_une_convention_au_moins"] == 1
    assert r["2010-01-01"]["accords_non_situes"] == 1
    assert r["2010-01-01"]["ecart_a_la_partition"] == 0
    assert r["1990-01-01"]["idcc_avec_accords_lies"] == "1/1"


def test_ligne_de_commande_pit_idcc_mentionne_les_accords(banques):
    p = subprocess.run([sys.executable, "scripts/juris.py", "--db", str(banques), "pit",
                        "--idcc", "2120", "--at", "1990-01-01"],
                       cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert "1 accord(s) hors convention partagent une brochure JO avec l'IDCC 2120" in p.stdout
    assert "brochure 3161 · 3 article(s) en vigueur · kali_cont:KALICONT000005635692" in p.stdout
    assert "0 accord(s) hors convention en vigueur qu'aucune brochure ne situe" in p.stdout


def test_outil_mcp_et_ligne_de_commande_a_l_octet(banques):
    from juris.serve.outils import Service

    s = Service(banques)
    r = s.appeler("norme_a_date", {"date": "2010-01-01", "idcc": "2120"})
    s.close()
    assert r.structure["hors_convention"]["accords_lies_par_brochure"][0]["brochure"] == "3161"
    p = subprocess.run([sys.executable, "scripts/juris.py", "--db", str(banques), "pit",
                        "--idcc", "2120", "--at", "2010-01-01", "--json", "--court"],
                       cwd=ROOT, capture_output=True, text=True)
    assert p.stdout.strip() == r.texte.strip()
