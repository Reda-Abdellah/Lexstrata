"""DATA-15 : les codes fiscaux de LEGI, par une déclaration sœur de `legi_social_v1`.

Deux parties :

* **la mécanique des sœurs** (décision 0024) : plusieurs déclarations d'un même
  fonds, périmètres disjoints, rejouées ensemble en une passe par archive ;
  idempotence sur l'union des périmètres ; étages de base une fois ; seuils
  de chacune sur son périmètre. Éprouvée sur les fixtures sociales de
  DATA-14 (`fixtures/legi`, `fixtures/legi_social`), le Code du travail dans
  une déclaration, la sécurité sociale et l'action sociale dans l'autre ;
* **les codes fiscaux** : la déclaration réelle `legi_fiscal_v1`, et des
  fichiers réels figés (`fixtures/legi_fiscal/`, tirés tels quels des
  archives DILA, chemin d'archive compris dans `chemins.json`) : rattachement
  au code, niveau (règles de la décision 0010), `NOTA`, renvoi d'une
  convention vers le CGI résolu par l'étage 4.
"""
import hashlib
import io
import json
import sqlite3
import tarfile
from datetime import date, datetime
from pathlib import Path

import pytest

from juris.corpus.dila import Archive, Mirror
from juris.cookbook.declaration import COOKBOOKS_ROOT, Mesures, declarations, load
from juris.cookbook.run import _etages_de_base, build
from juris.cookbook.stages import stage4_renvois as s4
from juris.cookbook.stages.stage1_legi import redactions
from juris.schemas.common import Fond

FIXTURES = Path(__file__).parent / "fixtures"
SOCIAL = FIXTURES / "legi_social"
FISCAL = FIXTURES / "legi_fiscal"
CDT, CSS, CASF = s4.CODE_DU_TRAVAIL, s4.CODE_SECURITE_SOCIALE, s4.CODE_ACTION_SOCIALE
RACINE = "legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/07"
DIRS = {CDT: f"{RACINE}/20/{CDT}", CSS: f"{RACINE}/31/{CSS}", CASF: f"{RACINE}/40/{CASF}"}
TOML_SOCIAL = COOKBOOKS_ROOT / "legi_social_v1" / "legi_social_v1.toml"
TOML_FISCAL = COOKBOOKS_ROOT / "legi_fiscal_v1" / "legi_fiscal_v1.toml"
PARAMS = f'params = {{ textes = ["{CDT}", "{CSS}", "{CASF}"] }}'

CGI = "LEGITEXT000006069577"
CODES_FISCAUX = [CGI, "LEGITEXT000006069568", "LEGITEXT000006069569", "LEGITEXT000006069574",
                 "LEGITEXT000006069576", "LEGITEXT000006069583", "LEGITEXT000044595989",
                 "LEGITEXT000006071570"]


# -- outils -----------------------------------------------------------------------


def _tar(path: Path, members: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tf:
        for name, raw in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))


def _archive(fond: Fond, name: str, stamp: str) -> Archive:
    return Archive(fond=fond, name=name, kind="delta",
                   stamp=datetime.strptime(stamp, "%Y%m%d-%H%M%S"), url=f"file://{name}")


def _soeur(tmp_path: Path, nom: str, textes) -> object:
    """La déclaration `legi_social_v1` sous un autre nom, périmètre remplacé."""
    texte = TOML_SOCIAL.read_text("utf-8")
    assert PARAMS in texte
    d = tmp_path / nom
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{nom}.toml"
    p.write_text(texte.replace('name = "legi_social_v1"', f'name = "{nom}"').replace(
        PARAMS, "params = { textes = [" + ", ".join(f'"{t}"' for t in textes) + "] }"), "utf-8")
    return load(p)


def _membres(code: str, fichiers) -> dict[str, bytes]:
    out = {}
    for p in fichiers:
        if p.name.startswith("LEGITEXT"):
            out[f"{DIRS[code]}/texte/version/{code}.xml"] = p.read_bytes()
        else:
            out[f"{DIRS[code]}/article/LEGI/ARTI/00/00/00/00/00/{p.name}"] = p.read_bytes()
    return out


@pytest.fixture
def miroir(tmp_path):
    """Les deux archives LEGI de `test_legi_social` : A (8 novembre) porte les
    trois codes sociaux, B (10 novembre) deux rédactions plus récentes."""
    mirror = Mirror(tmp_path / "data")
    a = _archive(Fond.LEGI, "LEGI_20261108-210452.tar.gz", "20261108-210452")
    b = _archive(Fond.LEGI, "LEGI_20261110-213159.tar.gz", "20261110-213159")
    css = sorted((SOCIAL / "css").glob("*.xml"))
    casf = sorted((SOCIAL / "casf").glob("*.xml"))
    tard = {"LEGIARTI000028392662.xml", "LEGIARTI000031727686.xml"}
    membres_a = _membres(CDT, [p for p in sorted((FIXTURES / "legi").glob("*.xml"))
                               if not p.name.endswith("struct.xml")])
    membres_a |= _membres(CSS, [SOCIAL / f"{CSS}_version.xml"]
                          + [p for p in css if p.name not in tard])
    membres_a |= _membres(CASF, [SOCIAL / f"{CASF}_version.xml"]
                          + [p for p in casf if p.name not in tard])
    membres_b = (_membres(CSS, [p for p in css if p.name in tard])
                 | _membres(CASF, [p for p in casf if p.name in tard]))
    _tar(mirror.local_path(a), membres_a)
    _tar(mirror.local_path(b), membres_b)
    return mirror, [a, b], len(membres_a) + len(membres_b)


def _lignes(db: Path, sql: str) -> list[tuple]:
    con = sqlite3.connect(db)
    try:
        return [tuple(r) for r in con.execute(sql)]
    finally:
        con.close()


def _noeuds(db):
    return _lignes(db, "SELECT node_id, fond, kind, num, text_hash, state, valid_start, valid_end, "
                       "code, niveau, nota, path, anomalies, chronicle_id, provenance FROM nodes "
                       "WHERE fond = 'legi' ORDER BY node_id")


ARETES = "SELECT edge_id, src, dst, kind, valid_start, valid_end, label FROM edges ORDER BY 1"


def _perimetres(db):
    return {n: json.loads(p) if p else None
            for n, p in _lignes(db, "SELECT name, perimetre FROM archives")}


# -- les déclarations réelles ------------------------------------------------------


def test_la_declaration_fiscale_est_une_soeur_de_la_sociale():
    fiscal, social = declarations(Fond.LEGI)
    assert (fiscal.cookbook.name, fiscal.cookbook.version) == ("legi_fiscal_v1", "1.0.0")
    assert fiscal.perimetre == tuple(CODES_FISCAUX)
    assert social.perimetre == (CDT, CSS, CASF)
    assert not set(fiscal.perimetre) & set(social.perimetre)
    # Mêmes étages de base, déclarés à l'identique : appliqués une fois.
    assert [s.name for s in fiscal.store_stages()] == ["chroniques", "resolution_renvois"]
    assert [(cb.cookbook.name, s.name) for cb, s in _etages_de_base([fiscal, social])] == [
        ("legi_fiscal_v1", "chroniques"), ("legi_fiscal_v1", "resolution_renvois")]
    assert {g.metric for g in fiscal.quality_gates} == {
        "chroniques_avec_chevauchement", "chevauchements_consignes_pct", "nota_lu_pct"}
    assert load(TOML_FISCAL).ref()["etages"][0]["params"] == {"textes": CODES_FISCAUX}


# -- la mécanique des sœurs ---------------------------------------------------------


def test_des_soeurs_qui_se_recouvrent_sont_refusees(tmp_path, miroir):
    mirror, arcs, _ = miroir
    db = tmp_path / "base.sqlite"
    a, b = _soeur(tmp_path, "soeur_a", [CDT, CSS]), _soeur(tmp_path, "soeur_b", [CSS, CASF])
    with pytest.raises(ValueError, match=f"{CSS} déclaré par soeur_a et par soeur_b"):
        build(cookbooks=[a, b], db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert not db.exists() or _lignes(db, "SELECT COUNT(*) FROM nodes") == [(0,)]
    with pytest.raises(ValueError, match="déclaration nommée deux fois"):
        build(cookbooks=[a, a], db_path=db, mirror=mirror, archives=arcs, verbose=False)
    kali = load(COOKBOOKS_ROOT / "kali_idcc_v1" / "kali_idcc_v1.toml")
    with pytest.raises(ValueError, match="fonds différents"):
        build(cookbooks=[a, kali], db_path=db, mirror=mirror, archives=arcs, verbose=False)
    with pytest.raises(ValueError, match="pas les deux"):
        build(cookbook=a, cookbooks=[b], db_path=db, mirror=mirror, archives=arcs, verbose=False)


def test_des_soeurs_se_rejouent_en_une_passe(tmp_path, miroir):
    mirror, arcs, n_fichiers = miroir
    soeurs = [_soeur(tmp_path, "soeur_a", [CDT]), _soeur(tmp_path, "soeur_b", [CSS, CASF])]
    db = tmp_path / "soeurs.sqlite"
    out = build(cookbooks=soeurs, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    # Une passe par archive : chaque fichier compté une fois, lu par le parseur de son texte.
    assert out["archives"] == 2 and out["files"] == n_fichiers
    assert out["cookbook"]["name"] == "soeur_a + soeur_b"
    assert [d["name"] for d in out["cookbook"]["declarations"]] == ["soeur_a", "soeur_b"]
    assert all(set(v) == {CDT, CSS, CASF} for v in _perimetres(db).values())
    # Les étages de base, une fois chacun.
    assert "chroniques" in out and "resolution_renvois" in out
    assert not any(k.startswith(("chroniques:", "resolution_renvois:")) for k in out)
    # Les seuils de chacune, sur son seul périmètre.
    nota = {g["declaration"]: g["details"] for g in out["seuils"] if g["metrique"] == "nota_lu_pct"}
    assert nota["soeur_a"]["articles"] == 6
    assert nota["soeur_b"]["articles"] == _lignes(
        db, f"SELECT COUNT(*) FROM nodes WHERE kind='article' AND code IN ('{CSS}', '{CASF}')")[0][0]
    # Les sœurs écrivent ce qu'une seule déclaration des trois codes écrirait.
    db1 = tmp_path / "une.sqlite"
    build(cookbook=_soeur(tmp_path, "une", [CDT, CSS, CASF]), db_path=db1, mirror=mirror,
          archives=arcs, verbose=False)
    assert _noeuds(db) == _noeuds(db1)
    assert _lignes(db, ARETES) == _lignes(db1, ARETES)
    # Rejeu : rien.
    again = build(cookbooks=soeurs, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert again["archives"] == again["files"] == again["created"] == 0
    r = again["resolution_renvois"]
    assert (r["lignes_ajoutees"], r["lignes_modifiees"], r["lignes_retirees"]) == (0, 0, 0)


def test_ajouter_une_soeur_relit_ses_seuls_textes_sans_force(tmp_path, miroir):
    mirror, arcs, _ = miroir
    a, b = _soeur(tmp_path, "soeur_a", [CDT]), _soeur(tmp_path, "soeur_b", [CSS, CASF])
    db = tmp_path / "base.sqlite"
    build(cookbooks=[a], db_path=db, mirror=mirror, archives=arcs, verbose=False)
    cdt_avant = _noeuds(db)
    deux = build(cookbooks=[a, b], db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert deux["perimetre"]["archives_partielles"] == 2
    assert deux["perimetre"]["unites_ajoutees"] == {CSS: 2, CASF: 2}
    assert deux["text_changed"] == deux["meta_changed"] == deux["unchanged"] == 0
    assert set(cdt_avant) <= set(_noeuds(db))
    db2 = tmp_path / "complet.sqlite"
    build(cookbooks=[a, b], db_path=db2, mirror=mirror, archives=arcs, verbose=False)
    assert _noeuds(db) == _noeuds(db2)
    assert _lignes(db, ARETES) == _lignes(db2, ARETES)
    trois = build(cookbooks=[a, b], db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert trois["archives"] == 0
    # Une sœur rejouée seule (`--cookbook`) ne relit rien et dit ce qu'elle ne lit pas.
    seule = build(cookbook=a, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert seule["archives"] == 0
    assert seule["perimetre"]["en_base_hors_declaration"] == [CSS, CASF]


def test_force_d_une_soeur_garde_ce_que_l_autre_a_lu(tmp_path, miroir):
    mirror, arcs, _ = miroir
    a, b = _soeur(tmp_path, "soeur_a", [CDT]), _soeur(tmp_path, "soeur_b", [CSS, CASF])
    db = tmp_path / "base.sqlite"
    build(cookbooks=[a, b], db_path=db, mirror=mirror, archives=arcs, verbose=False)
    avant = _noeuds(db)
    out = build(cookbook=a, db_path=db, mirror=mirror, archives=arcs, force=True, verbose=False)
    assert out["archives"] == 2 and out["created"] == out["text_changed"] == 0
    assert all(set(v) == {CDT, CSS, CASF} for v in _perimetres(db).values())
    assert _noeuds(db) == avant
    assert build(cookbooks=[a, b], db_path=db, mirror=mirror, archives=arcs,
                 verbose=False)["archives"] == 0


def test_mesures_sur_le_perimetre(tmp_path):
    con = sqlite3.connect(":memory:")
    with pytest.raises(ValueError, match="illisible"):
        Mesures(con, Fond.LEGI, ["LEGITEXT1' OR 1=1 --"])


# -- les codes fiscaux, sur des fichiers réels ----------------------------------------

LPF, CIBS, DOUANES, ANN3 = ("LEGITEXT000006069583", "LEGITEXT000044595989",
                            "LEGITEXT000006071570", "LEGITEXT000006069574")


@pytest.fixture
def base_fiscale(tmp_path):
    """Les fichiers de `fixtures/legi_fiscal/`, à leur chemin d'archive, dans une
    archive LEGI ; l'article KALI qui cite l'article 83 du CGI dans une archive
    KALI. Puis `build --fond legi` (les deux sœurs) et `build --fond kali`."""
    chemins = json.loads((FISCAL / "chemins.json").read_text("utf-8"))
    mirror = Mirror(tmp_path / "data")
    legi = _archive(Fond.LEGI, "LEGI_20261205-212714.tar.gz", "20261205-212714")
    kali = _archive(Fond.KALI, "KALI_20261130-213442.tar.gz", "20261130-213442")
    _tar(mirror.local_path(legi), {v["chemin"]: (FISCAL / n).read_bytes()
                                   for n, v in chemins.items() if "/legi/" in f"/{v['chemin']}"})
    _tar(mirror.local_path(kali), {v["chemin"]: (FISCAL / n).read_bytes()
                                   for n, v in chemins.items() if v["chemin"].startswith("kali/")})
    db = tmp_path / "fiscal.sqlite"
    out = build(fond=Fond.LEGI, db_path=db, mirror=mirror, archives=[legi], verbose=False)
    build(fond=Fond.KALI, db_path=db, mirror=mirror, archives=[kali], verbose=False)
    return db, out


def _ligne(db, node_id: str) -> dict:
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        return dict(con.execute("SELECT * FROM nodes WHERE node_id = ?", (node_id,)).fetchone())
    finally:
        con.close()


def test_les_fichiers_figes_sont_ceux_des_archives():
    chemins = json.loads((FISCAL / "chemins.json").read_text("utf-8"))
    assert len(chemins) == 11
    for nom, v in chemins.items():
        assert hashlib.sha256((FISCAL / nom).read_bytes()).hexdigest() == v["sha256"], nom


def test_codes_fiscaux_en_base_code_niveau_nota(base_fiscale):
    db, out = base_fiscale
    assert out["files"] == 10 and out["created"] == 10       # le texte du CGI et neuf rédactions
    par_code = dict(_lignes(db, "SELECT code, COUNT(*) FROM nodes WHERE fond = 'legi' "
                                "AND kind = 'article' GROUP BY code"))
    assert par_code == {CGI: 3, ANN3: 1, LPF: 1, CIBS: 2, DOUANES: 2}
    texte = _ligne(db, f"legi_text:{CGI}")
    assert (texte["title"], texte["code"], texte["nota"]) == ("Code général des impôts", CGI, "")
    # Le NOTA est lu sur chaque rédaction (vide compris), et le fait générateur y est.
    assert _lignes(db, "SELECT COUNT(*) FROM nodes WHERE fond = 'legi' AND kind = 'article' "
                       "AND nota IS NULL") == [(0,)]
    art38 = _ligne(db, "legi_arti:LEGIARTI000006307552")
    assert art38["nota"].startswith("NOTA : Loi n° 2005-1720 du 30 décembre 2005, art. 39 III")
    assert "exercices clos à compter du 31 décembre 2005" in art38["nota"]
    assert "exercices clos à compter du 31 décembre 2005" not in (art38["text"] or "")
    # Niveau, règles de la décision 0010 telles quelles : la lettre, sinon la partie.
    niveaux = dict(_lignes(db, "SELECT node_id, niveau FROM nodes WHERE fond = 'legi' "
                               "AND kind = 'article'"))
    assert niveaux == {
        "legi_arti:LEGIARTI000006307096": None,       # CGI, art. 83 : ni lettre ni partie
        "legi_arti:LEGIARTI000047622408": None,
        "legi_arti:LEGIARTI000006307552": None,       # CGI, art. 38
        "legi_arti:LEGIARTI000006297669": None,       # annexe III, art. 38 sexdecies E
        "legi_arti:LEGIARTI000037312533": "loi",      # LPF, L80 A
        "legi_arti:LEGIARTI000053805227": "loi",      # douanes, L111-1 (code recodifié)
        "legi_arti:LEGIARTI000047861304": None,       # douanes, ancien art. 1
        "legi_arti:LEGIARTI000053104923": "loi",      # CIBS, L211-1
        "legi_arti:LEGIARTI000054526938": "loi",
    }
    # Seuils de la sœur fiscale, sur son seul périmètre.
    nota = next(g for g in out["seuils"] if g["metrique"] == "nota_lu_pct"
                and g["declaration"] == "legi_fiscal_v1")
    assert (nota["mesure"], nota["details"]["articles"]) == (100.0, 9)
    assert next(g for g in out["seuils"] if g["metrique"] == "nota_lu_pct"
                and g["declaration"] == "legi_social_v1")["mesure"] is None


def test_dates_fiscales_lues_comme_la_source(base_fiscale):
    db, _ = base_fiscale
    con = sqlite3.connect(db)
    try:
        # Art. 83 : deux rédactions d'une même chronique (VERSIONS), celle du
        # 1er novembre 2023 vérifiée sur Légifrance (§2.9 de docs/02).
        (r,) = [x for x in redactions(con, CGI, "83", date(2023, 11, 1))
                if x["issue"] == "en_vigueur"]
        assert (r["node_id"], r["debut"], r["fin"]) == (
            "legi_arti:LEGIARTI000047622408", "2023-06-03", "2024-06-02")
        assert r["chronique"] == "legi_arti:LEGIARTI000006307096"
        # Douanes : l'ancien article 1 abrogé le 1er mai 2026, jour de la recodification.
        assert [x["issue"] for x in redactions(con, DOUANES, "1", date(2026, 12, 7))] == [
            "hors_vigueur"]
        assert [x["issue"] for x in redactions(con, DOUANES, "L111-1", date(2026, 12, 7))] == [
            "en_vigueur"]
        # CIBS, livre II : une rédaction mort-née (1er septembre 2026, remplacée le
        # 29 juillet), intervalle vide ; la suivante, à venir au 1er janvier 2027,
        # n'est pas reliée par VERSIONS : deux chroniques pour un même numéro.
        assert all(x["issue"] == "hors_vigueur"
                   for x in redactions(con, CIBS, "L211-1", date(2026, 12, 7)))
        (mn, vd) = con.execute(
            "SELECT state, valid_start, valid_end, anomalies, chronicle_id FROM nodes "
            "WHERE code = ? AND num = 'L211-1' ORDER BY valid_start", (CIBS,)).fetchall()
        assert mn[:3] == ("MODIFIE_MORT_NE", "2026-09-01", "2026-09-01")
        assert "mort_ne:2026-09-01>2026-07-29" in mn[3]
        assert vd[:3] == ("VIGUEUR_DIFF", "2027-01-01", None) and vd[4] != mn[4]
    finally:
        con.close()


def test_un_renvoi_d_une_convention_vers_le_cgi_se_resout(base_fiscale):
    db, _ = base_fiscale
    # KALIARTI000046478144 (IDCC 1686, 2023-11-01) lie l'article 83 du CGI par son
    # identifiant commun, la première rédaction (1979) : la rédaction à la date est
    # celle du 3 juin 2023. Ses liens vers le Code du travail et la sécurité
    # sociale visent des codes absents de cette base : pas de ligne.
    rows = _lignes(db, "SELECT origine, code, cite, num, methode, redaction, a_la_date, ecart "
                       "FROM renvois WHERE src = 'kali_arti:KALIARTI000046478144'")
    assert rows == [("lien", CGI, "LEGIARTI000006307096", "83", "identifiant",
                     "legi_arti:LEGIARTI000006307096", "legi_arti:LEGIARTI000047622408",
                     "citee_anterieure")]
