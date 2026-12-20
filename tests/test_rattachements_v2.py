"""`Scope` v2 (DATA-10, décision 0010) : rattachements typés, niveau, filtre `code`.

Fixtures réelles, tirées telles quelles du miroir KALI (instantané du 8
novembre 2026 et deltas jusqu'au 30) sous `fixtures/rattachements/` :

* `KALIARTI000050130562`, article 1er d'un avenant territorial (Côte-d'Or,
  Nièvre, Yonne, ex-IDCC 8262) que son `CONTEXTE` range sous l'IDCC 7025
  (`KALICONT000043169441`) ; le conteneur de l'IDCC 7024 (`conteneur.xml`)
  liste aussi son texte, rubrique « Textes Attachés ». Le cas `texte_attache`.
* `KALIARTI000023950442`, adhésion de l'OTRE à l'accord OPCA Transport : un
  article sans IDCC, d'un conteneur `TI` (`KALICONT000005635976`), dont le
  texte figure aussi dans le conteneur de l'IDCC 16 (`KALICONT000005635624`).
  L'un des 113 articles hors convention listés sous une convention (DATA-05).

Et les fixtures LEGI de DATA-08 pour le filtre `code` et le niveau.
"""
import hashlib
import json
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from juris.cookbook.rattachement import niveau_code, niveau_conteneur, visibles_par_idcc
from juris.cookbook.stages.stage1_kali import KaliParser
from juris.cookbook.stages.stage1_legi import LegiParser
from juris.cookbook.stages.stage6_rattachements import deriver
from juris.cookbook.store import SCHEMA, Store
from juris.query.lecture import Lecture
from juris.query.pit import PointInTime, link_agreements
from juris.query.sorties import VERSION_SORTIES, ReponseNorme
from juris.schemas.common import Fond, Provenance
from juris.schemas.norm import Niveau, Rattachement, Scope, TypeRattachement

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).parent / "fixtures"
RATT = FIX / "rattachements"

ART_7025 = "kali_arti:KALIARTI000050130562"
TXT_7025 = "kali_text:KALITEXT000050130559"
CONT_7024 = "kali_cont:KALICONT000043036630"
CONT_7025 = "kali_cont:KALICONT000043169441"
ART_TI = "kali_arti:KALIARTI000023950442"
TXT_TI = "kali_text:KALITEXT000023950439"
CONT_TI = "kali_cont:KALICONT000005635976"
CONT_16 = "kali_cont:KALICONT000005635624"
CDT = "LEGITEXT000006072050"
TEXT_DIR = f"legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/07/20/{CDT}"

KALI = [FIX / "conteneur.xml"] + [RATT / n for n in (
    "KALICONT000043169441.xml", "KALIARTI000050130562.xml",
    "texte_version_KALITEXT000050130559.xml", "texte_struct_KALITEXT000050130559.xml",
    "KALICONT000005635976.xml", "KALICONT000005635624.xml", "KALIARTI000023950442.xml",
    "texte_version_KALITEXT000023950439.xml", "texte_struct_KALITEXT000023950439.xml",
)]
LEGI = ["LEGIARTI000006900887.xml", "LEGIARTI000006645988.xml"]


def _prov(fond):
    def f(path, raw=b""):
        return Provenance(fond=fond, archive="test.tar.gz", path_in_archive=path,
                          sha256=hashlib.sha256(raw or path.encode()).hexdigest())
    return f


def _parse_kali(path: Path):
    return KaliParser(_prov(Fond.KALI)).parse(path.name, path.read_bytes())


def _parse_legi(nom: str):
    p = LegiParser(_prov(Fond.LEGI), textes=[CDT])
    return p.parse(f"{TEXT_DIR}/article/LEGI/ARTI/00/00/00/00/00/{nom}",
                   (FIX / "legi" / nom).read_bytes())


def _ecrire(store: Store, *, legi: bool = True) -> None:
    nodes, edges = [], []
    for p in KALI:
        n, e = _parse_kali(p)
        nodes += n
        edges += e
    if legi:
        for nom in LEGI:
            n, e = _parse_legi(nom)
            nodes += n
            edges += e
    store.upsert_nodes(nodes, archive="test.tar.gz")
    store.upsert_edges(edges)


@pytest.fixture
def base(tmp_path) -> Path:
    path = tmp_path / "juris.sqlite"
    s = Store(path)
    _ecrire(s)
    deriver(s)
    s.close()
    return path


# -- étage 1 : rattachement principal et niveau, lus dans le XML de la norme ------


def test_article_lit_son_conteneur_hors_des_parents():
    (n,), edges = _parse_kali(RATT / "KALIARTI000050130562.xml")
    assert n.scope.idcc == "7025" and n.scope.niveau is Niveau.BRANCHE
    assert n.scope.rattachements == [Rattachement(
        type=TypeRattachement.CONTENEUR, idcc="7025", conteneur=CONT_7025,
        origine="CONTEXTE/CONTENEUR@cid")]
    # DATA-07 : les parents fondent l'identification du créateur, ils ne changent pas.
    assert n.parents == [TXT_7025]
    assert n.scope.principal().conteneur == CONT_7025


def test_article_hors_convention_lit_son_accord_ti():
    (n,), _ = _parse_kali(RATT / "KALIARTI000023950442.xml")
    assert n.scope.idcc is None
    assert n.scope.principal().conteneur == CONT_TI
    assert n.scope.niveau is Niveau.ACCORD_PROFESSIONNEL      # « Accord du 28 décembre 1994… »


def test_niveau_des_conteneurs():
    (c,), _ = _parse_kali(FIX / "conteneur.xml")
    assert c.scope.niveau is Niveau.BRANCHE
    (ti,), _ = _parse_kali(FIX / "conteneur_ti_banques_1975.xml")
    assert ti.nature == "TI" and ti.scope.niveau is Niveau.BRANCHE   # ancienne convention


def test_regle_de_niveau_kali_sur_des_titres_reels():
    assert niveau_conteneur("IDCC", "Convention collective nationale …") == "branche"
    assert niveau_conteneur("TI", "Accord national interprofessionnel du 17 novembre 2017 "
                                  "relatif à la prévoyance des cadres") == "accord_interprofessionnel"
    assert niveau_conteneur("TI", "Accord interprofessionnel du 14 décembre 2010 relatif à la "
                                  "prévoyance …") == "accord_interprofessionnel"
    # Un protocole qui adapte un ANI n'est pas un ANI.
    assert niveau_conteneur("TI", "Protocole d'accord du 10 octobre 1984 portant adaptation de "
                                  "l'accord national interprofessionnel …") == "accord_professionnel"
    assert niveau_conteneur("TI", "Convention collective nationale de travail du personnel des "
                                  "banques mise à jour au 1er juin 1975.") == "branche"
    # Limite publiée : un texte interprofessionnel titré autrement passe pour professionnel.
    assert niveau_conteneur("TI", "Convention du 15 novembre 2024 relative à l'assurance "
                                  "chômage") == "accord_professionnel"
    assert niveau_conteneur(None, "x") is None


def test_regle_de_niveau_legi():
    assert niveau_code("L1225-8", "Partie législative") == ("loi", None)
    assert niveau_code("L122-14-13", "Partie législative ancienne") == ("loi", None)
    assert niveau_code("R*241-1", "Partie réglementaire ancienne - Décrets en Conseil d'Etat") \
        == ("reglement", None)
    assert niveau_code("Annexe I à l'article R4312-1", "Partie réglementaire") == ("reglement", None)
    assert niveau_code("Annexe", "Partie réglementaire") == ("reglement", None)
    assert niveau_code("Annexe", "Annexes") == (None, None)
    # Relevé sur le fonds : un D. rangé en partie législative. La lettre l'emporte, consignée.
    n, an = niveau_code("D5424-6-1", "Partie législative")
    assert n == "reglement" and an == "niveau_contredit_par_la_partie:D5424-6-1:Partie législative"


def test_article_legi_porte_son_code_et_son_niveau():
    (n,), _ = _parse_legi("LEGIARTI000006900887.xml")
    assert n.scope.code == CDT and n.scope.niveau is Niveau.LOI
    assert n.scope.rattachements == [Rattachement(
        type=TypeRattachement.CODE, code=CDT, origine="CONTEXTE/TEXTE@cid")]
    assert not any(a.startswith("niveau_") for a in n.anomalies)


def test_scope_refuse_un_principal_qui_contredit_idcc():
    r = Rattachement(type=TypeRattachement.CONTENEUR, idcc="7025", conteneur=CONT_7025,
                     origine="CONTEXTE/CONTENEUR@cid")
    with pytest.raises(ValueError, match="IDCC"):
        Scope(idcc="7024", rattachements=[r])
    with pytest.raises(ValueError, match="requis"):
        Rattachement(type=TypeRattachement.TEXTE_ATTACHE, idcc="7024", origine="x")
    b = Rattachement(type=TypeRattachement.BROCHURE, idcc="16", brochure="3085", origine="x")
    assert not b.critere_application
    s = Scope(idcc="7025", rattachements=[r, b])
    assert s.idcc_vises() == {"7025"} and s.idcc_vises(editoriaux=True) == {"7025", "16"}


# -- étage 6 : rattachements dérivés ----------------------------------------------


def _table(path: Path) -> list[tuple]:
    c = sqlite3.connect(path)
    return sorted(c.execute("SELECT node_id, type, idcc, conteneur, texte, rubrique, brochure, "
                            "origine FROM rattachements").fetchall())


def test_etage_6_derive_texte_attache_et_brochure(base):
    assert _table(base) == [
        (ART_TI, "texte_attache", "16", CONT_16, TXT_TI, "Textes Attachés", None,
         "STRUCTURE_TXT/TM/LIEN_TXT"),
        (ART_7025, "texte_attache", "7024", CONT_7024, TXT_7025, "Textes Attachés", None,
         "STRUCTURE_TXT/TM/LIEN_TXT"),
        # L'accord OPCA Transport porte la brochure 3085 de la convention 16 (décision 0005).
        (CONT_TI, "brochure", "16", CONT_16, None, None, "3085", "NUMS_BROCH"),
    ]
    c = sqlite3.connect(base)
    rows = dict(c.execute("SELECT node_id, conteneur FROM nodes WHERE kind='article'"))
    assert rows[ART_7025] == CONT_7025 and rows[ART_TI] == CONT_TI
    assert dict(c.execute("SELECT node_id, niveau FROM nodes WHERE node_id IN (?, ?)",
                          (ART_7025, "legi_arti:LEGIARTI000006900887"))) == {
        ART_7025: "branche", "legi_arti:LEGIARTI000006900887": "loi"}


def test_etage_6_idempotent_et_rejeu_de_l_etage_1(base):
    s = Store(base)
    avant = _table(base)
    out = deriver(s)
    assert (out["ajoutees"], out["retirees"], out["lignes"]) == (0, 0, 3)
    assert out["principal"] == {"lu": True, "concordant": 2}
    _ecrire(s)                                        # rejeu de l'étage 1 : rien ne bouge
    assert deriver(s)["ajoutees"] == 0
    # Un texte retiré du conteneur de 7024 : la ligne disparaît, et elle seule.
    s.db.execute("DELETE FROM edges WHERE src = ? AND dst = ?", (CONT_7024, TXT_7025))
    s.db.commit()
    out = deriver(s)
    assert (out["ajoutees"], out["retirees"]) == (0, 1)
    assert _table(base) == [r for r in avant if r[0] != ART_7025]
    s.close()


def test_brochures_identiques_a_link_agreements(base):
    """La table dérive la brochure par la même règle que `pit` (décision 0014)."""
    pit = PointInTime(base)
    conts = pit.containers()
    tous = {c: 1 for c, r in conts.items() if r["nature"] == "TI"}
    attendu = sorted((x.node_id, i, x.brochure) for i in ("16", "7024", "7025")
                     for x in link_agreements(conts, tous, i).linked)
    pit.close()
    table = sorted((r[0], r[2], r[6]) for r in _table(base) if r[1] == "brochure")
    assert table == attendu == [(CONT_TI, "16", "3085")]


# -- requête : `pit --idcc` voit les textes attachés, en disant d'où vient le lien ---


def test_pit_idcc_voit_le_texte_attache_apres_les_siens(base):
    pit = PointInTime(base)
    at = date(2025, 1, 1)
    hits = pit.in_force(at, idcc="7024")
    assert [h.node_id for h in hits] == [ART_7025]
    h = hits[0]
    assert h.idcc == "7025" and h.rattachement["type"] == "texte_attache"
    assert (h.rattachement["conteneur"], h.rattachement["rubrique"]) == (CONT_7024,
                                                                         "Textes Attachés")
    assert h.territoire == "DEPARTEMENTAL COTE-D'OR, NIEVRE, YONNE"     # APPLI_GEO du texte
    assert pit.in_force(at, idcc="7024", textes_attaches=False) == []
    c = pit.census(at, idcc="7024")
    assert c.in_force == 1 and c.by_rattachement == {"conteneur": 0, "texte_attache": 1}
    # Sous sa propre convention, l'article répond par son rattachement principal.
    (h,) = pit.in_force(at, idcc="7025")
    assert h.rattachement is None
    assert pit.census(at, idcc="7025").by_rattachement == {"conteneur": 1, "texte_attache": 0}
    # La brochure n'est jamais un critère : l'article TI ne répond à 16 que par son texte.
    (t,) = pit.in_force(date(2012, 1, 1), idcc="16")
    assert t.node_id == ART_TI and t.idcc is None and t.rattachement["type"] == "texte_attache"
    pit.close()


def test_timeline_et_count_matching_suivent_le_meme_filtre(base):
    pit = PointInTime(base)
    assert [h.node_id for h in pit.timeline(idcc="7024", num="1er")] == [ART_7025]
    assert pit.timeline(idcc="7024", num="1er", textes_attaches=False) == []
    assert pit.count_matching(idcc="7024") == 1
    assert pit.count_matching(idcc="7024", textes_attaches=False) == 0
    pit.close()


def test_lecture_dit_d_ou_vient_le_lien(base):
    lec = Lecture(base)
    r = lec.norme_a_date(date(2025, 1, 1), idcc="7024")
    assert r.version == VERSION_SORTIES == "1.2"
    (a,) = r.articles
    assert a.rattachement.type == "texte_attache" and a.rattachement.critere_application
    assert (a.idcc, a.niveau, a.territoire) == ("7025", "branche",
                                                "DEPARTEMENTAL COTE-D'OR, NIEVRE, YONNE")
    assert r.filtres.textes_attaches is True and r.base.rattachements is True
    assert r.decompte.par_rattachement == {"conteneur": 0, "texte_attache": 1}
    assert any("par un texte attaché" in w and "Textes Attachés" in w and "7025" in w
               for w in r.avertissements)
    r0 = lec.norme_a_date(date(2025, 1, 1), idcc="7024", textes_attaches=False)
    assert (r0.articles, r0.filtres.textes_attaches) == ([], False)
    assert r0.decompte.par_rattachement == {"conteneur": 0}
    lec.close()


def test_lire_article_rend_tous_les_rattachements(base):
    lec = Lecture(base)
    a = lec.lire_article("KALIARTI000050130562").article
    assert [(r.type, r.idcc, r.origine) for r in a.rattachements] == [
        ("conteneur", "7025", "CONTEXTE/CONTENEUR@cid"),
        ("texte_attache", "7024", "STRUCTURE_TXT/TM/LIEN_TXT")]
    r = lec.lire_article("KALIARTI000023950442")
    assert [(x.type, x.idcc, x.critere_application) for x in r.article.rattachements] == [
        ("conteneur", None, True), ("texte_attache", "16", True), ("brochure", "16", False)]
    assert any("brochure" in w and "jamais un critère" in w for w in r.avertissements)
    lec.close()


def test_historique_sous_idcc_et_sous_code(base):
    lec = Lecture(base)
    h = lec.historique_article(idcc="7024", num="1er")
    assert h.textes_attaches is True
    assert [x.rattachement.type for c in h.chroniques for x in c.redactions] == ["texte_attache"]
    h = lec.historique_article(code=CDT, num="L1225-8")
    assert h.code == CDT and h.chroniques[0].redactions[0].code == CDT
    lec.close()


# -- filtre `code` (LEGI) -----------------------------------------------------------


def test_pit_code_sert_le_code_du_travail(base):
    lec = Lecture(base)
    r = lec.norme_a_date(date(2019, 3, 14), code=CDT)
    assert [a.num for a in r.articles] == ["L1225-8"]          # L122-14-13 : abrogé en 1999
    a = r.articles[0]
    assert (a.fond, a.code, a.niveau, a.idcc, a.rattachement) == ("legi", CDT, "loi", None, None)
    assert a.citation.startswith(f"{CDT} · art. L1225-8")
    assert r.filtres.fond is None and r.filtres.code == CDT    # le code désigne son fonds
    assert r.decompte.par_rattachement == {"code": 1}
    assert r.hors_convention is None
    assert lec.norme_a_date(date(1995, 1, 1), code=f"legi_text:{CDT}").articles[0].num \
        == "L122-14-13"
    # Le défaut reste KALI : sans `code`, LEGI n'est pas mêlé.
    assert lec.norme_a_date(date(2019, 3, 14), num="L1225-8").articles == []
    lec.close()


# -- base antérieure : lisible, jamais écrite à la lecture -----------------------------


def test_base_anterieure_lue_sans_etre_ecrite(tmp_path):
    ancien = SCHEMA.replace("    code           TEXT,               -- Scope.code : texte LEGI "
                            "d'appartenance (DATA-08)\n", "")
    path = tmp_path / "ancienne.sqlite"
    c = sqlite3.connect(path)
    c.executescript(ancien)
    c.execute("INSERT INTO nodes(node_id,fond,kind,idcc,num,state,valid_start,parents,"
              "first_seen,last_seen,provenance) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
              (ART_7025, "kali", "article", "7025", "1er", "VIGUEUR", "2024-10-01",
               json.dumps([TXT_7025]), "t", "t", "{}"))
    c.commit()
    c.close()
    lec = Lecture(path)
    r = lec.norme_a_date(date(2025, 1, 1), idcc="7025")
    assert [a.node_id for a in r.articles] == [ART_7025]
    assert (r.articles[0].niveau, r.articles[0].rattachement) == (None, None)
    assert r.filtres.textes_attaches is False and r.base.rattachements is False
    assert any("étage 6" in w for w in r.avertissements)
    assert lec.lire_article(ART_7025).article.rattachements[0].origine == "CONTEXTE/CONTENEUR@num"
    with pytest.raises(ValueError, match="aucun"):
        lec.norme_a_date(date(2025, 1, 1), code=CDT)
    lec.close()
    c = sqlite3.connect(path)
    cols = {r[1] for r in c.execute("PRAGMA table_info(nodes)")}
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert not {"conteneur", "niveau", "code"} & cols and "rattachements" not in tables


# -- contrat : CLI et MCP à l'octet, mesure ---------------------------------------------


def test_outil_mcp_et_ligne_de_commande_a_l_octet(base):
    from juris.serve.outils import Service

    s = Service(base)
    for args, cli in (
        ({"date": "2025-01-01", "idcc": "7024"}, ["--idcc", "7024", "--at", "2025-01-01"]),
        ({"date": "2025-01-01", "idcc": "7024", "textes_attaches": False},
         ["--idcc", "7024", "--at", "2025-01-01", "--sans-textes-attaches"]),
        ({"date": "2019-03-14", "code": CDT}, ["--code", CDT, "--at", "2019-03-14"]),
    ):
        r = s.appeler("norme_a_date", args)
        assert not r.erreur, r.texte
        assert r.structure["version"] == "1.2"
        ReponseNorme.model_validate(s.appeler("norme_a_date", {**args, "court": False}).structure)
        p = subprocess.run([sys.executable, "scripts/juris.py", "--db", str(base), "pit", *cli,
                            "--json", "--court"], cwd=ROOT, capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
        assert p.stdout.strip() == r.texte.strip()
    s.close()


def test_vue_courte_omet_les_rattachements_vides(base):
    from juris.serve.outils import Service

    s = Service(base)
    (a,) = s.appeler("norme_a_date", {"date": "2025-01-01", "idcc": "7024"}).structure["articles"]
    assert a["rattachement"]["type"] == "texte_attache" and "rattachements" not in a
    (a,) = s.appeler("norme_a_date", {"date": "2025-01-01", "idcc": "7025"}).structure["articles"]
    assert "rattachement" not in a and a["niveau"] == "branche"      # absent : None
    (a,) = s.appeler("norme_a_date", {"date": "2025-01-01", "idcc": "7025",
                                      "court": False}).structure["articles"]
    assert a["rattachement"] is None
    s.close()


def test_ligne_de_commande_dit_le_lien(base):
    p = subprocess.run([sys.executable, "scripts/juris.py", "--db", str(base), "pit",
                        "--idcc", "7024", "--at", "2025-01-01"],
                       cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert "dont 1 en vigueur par un texte attaché à l'IDCC 7024" in p.stdout
    assert "↳ texte attaché : listé sous l'IDCC 7024 (« Textes Attachés »)" in p.stdout


def test_mesure_des_articles_visibles_par_idcc(base):
    pit = PointInTime(base)
    m = visibles_par_idcc(pit, [date(2025, 1, 1)])
    pit.close()
    d = m["2025-01-01"]
    assert m["conventions"] == 3 and m["rattachements_en_base"] is True
    assert (d["avant"], d["apres"], d["ajouts"], d["articles_distincts_ajoutes"]) == (1, 3, 2, 2)
    assert d["dont_sans_idcc"] == 1 and d["idcc_touches"] == "2/3"
    assert d["par_idcc"] == {"16": [0, 1], "7024": [0, 1], "7025": [1, 0]}
