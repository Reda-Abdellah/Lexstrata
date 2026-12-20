"""DATA-14 : sécurité sociale et action sociale en base ; idempotence par périmètre.

Fixtures réelles figées (`fixtures/legi_social/`), tirées telles quelles des
archives DILA (instantané LEGI du 8 novembre 2026, deltas des 20 novembre et
4 décembre ; `texte/version` du delta du 5 décembre) :

* `css/` : les trois rédactions de L. 912-1 du code de la sécurité sociale
  (1994, 2006, 2013), et l'« Annexe 1 à l'art. R611-9 » ;
* `casf/` : la première et la dernière rédaction de L. 232-7 et de L. 245-12
  du code de l'action sociale et des familles ;
* `kali/KALIARTI000052482964.xml` (instantané KALI du 8 novembre) : cite
  L. 232-7 et L. 245-12 du CASF, et L. 3142-18 du Code du travail par son
  sigle « CT ».

Le Code du travail est celui de `fixtures/legi/` ; les articles
d'articulation et KALIARTI000027757131 (lien vers L. 912-1) ceux de
`fixtures/articulation/`. Le chemin d'archive, qui porte le périmètre, est
reconstitué ici.
"""
import io
import json
import sqlite3
import tarfile
from datetime import datetime
from pathlib import Path

import pytest

from juris.corpus.dila import Archive, Mirror
from juris.cookbook.declaration import COOKBOOKS_ROOT, load
from juris.cookbook.rattachement import niveau_code
from juris.cookbook.run import build
from juris.cookbook.stages import stage4_renvois as s4
from juris.cookbook.stages.stage1_legi import LegiParser
from juris.cookbook.store import Store
from juris.query import articulation as ar
from juris.schemas.common import Fond, Provenance

FIXTURES = Path(__file__).parent / "fixtures"
SOCIAL = FIXTURES / "legi_social"
CDT, CSS, CASF = s4.CODE_DU_TRAVAIL, s4.CODE_SECURITE_SOCIALE, s4.CODE_ACTION_SOCIALE
RACINE = "legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/07"
DIRS = {CDT: f"{RACINE}/20/{CDT}", CSS: f"{RACINE}/31/{CSS}", CASF: f"{RACINE}/40/{CASF}"}
TOML = (COOKBOOKS_ROOT / "legi_social_v1" / "legi_social_v1.toml").read_text("utf-8")
PARAMS = f'params = {{ textes = ["{CDT}", "{CSS}", "{CASF}"] }}'


def _membres(code: str, fichiers) -> dict[str, bytes]:
    out = {}
    for p in fichiers:
        if p.name.startswith("LEGITEXT"):
            out[f"{DIRS[code]}/texte/version/{code}.xml"] = p.read_bytes()
        else:
            out[f"{DIRS[code]}/article/LEGI/ARTI/00/00/00/00/00/{p.name}"] = p.read_bytes()
    return out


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


def _declaration(tmp_path: Path, textes) -> object:
    """La déclaration `legi_social_v1`, périmètre remplacé : seul `params.textes` change."""
    assert PARAMS in TOML
    d = tmp_path / ("decl_" + "_".join(t[-4:] for t in textes))
    d.mkdir(parents=True, exist_ok=True)
    p = d / "essai.toml"
    p.write_text(TOML.replace(
        PARAMS, "params = { textes = [" + ", ".join(f'"{t}"' for t in textes) + "] }"), "utf-8")
    return load(p)


@pytest.fixture
def miroir(tmp_path):
    """Deux archives LEGI : A (8 novembre) porte les trois codes, B (10 novembre)
    la rédaction de 2013 de L. 912-1 et la dernière de L. 232-7."""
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
    _tar(mirror.local_path(a), membres_a)
    _tar(mirror.local_path(b), _membres(CSS, [p for p in css if p.name in tard])
         | _membres(CASF, [p for p in casf if p.name in tard]))
    return mirror, [a, b]


def _lignes(db: Path, sql: str) -> list[tuple]:
    con = sqlite3.connect(db)
    try:
        return [tuple(r) for r in con.execute(sql)]
    finally:
        con.close()


def _noeuds(db, code=None):
    w = "" if code is None else f" AND code = '{code}'"
    return _lignes(db, "SELECT node_id, fond, kind, num, text_hash, state, valid_start, valid_end, "
                       "code, niveau, path, anomalies, chronicle_id, first_seen, last_seen, "
                       f"provenance FROM nodes WHERE fond = 'legi'{w} ORDER BY node_id")


def _perimetres(db):
    return {n: json.loads(p) if p else None
            for n, p in _lignes(db, "SELECT name, perimetre FROM archives")}


# -- périmètre du parseur ----------------------------------------------------


def _prov(path, raw):
    return Provenance(fond=Fond.LEGI, archive="t.tar.gz", path_in_archive=path, sha256="0" * 64)


def test_restreindre_lit_moins_sans_changer_le_controle_du_texte():
    p = LegiParser(_prov, textes=[CDT, CSS])
    assert p.perimetre == (CDT, CSS)
    p.restreindre([CSS])
    assert not p.in_scope(f"{DIRS[CDT]}/article/x.xml") and p.in_scope(f"{DIRS[CSS]}/article/x.xml")
    # Un fichier rangé sous la sécurité sociale qui déclare le Code du travail
    # n'est pas « hors périmètre » : le contrôle reste celui du périmètre entier.
    raw = (SOCIAL / "css" / "LEGIARTI000006745473.xml").read_bytes().replace(
        f'cid="{CSS}"'.encode(), f'cid="{CDT}"'.encode())
    (n,), _ = p.parse(f"{DIRS[CSS]}/article/LEGIARTI000006745473.xml", raw)
    assert n.anomalies == []
    with pytest.raises(ValueError, match="hors du périmètre"):
        p.restreindre([CASF])


# -- idempotence par (archive, périmètre) ----------------------------------------


def test_ajouter_un_code_sans_force_relit_ce_texte_seul(tmp_path, miroir):
    mirror, arcs = miroir
    db = tmp_path / "base.sqlite"
    un = build(cookbook=_declaration(tmp_path, [CDT]), db_path=db, mirror=mirror,
               archives=arcs, verbose=False)
    assert un["archives"] == 2 and un["perimetre"]["archives_partielles"] == 0
    assert all(v == [CDT] for v in _perimetres(db).values())
    cdt_avant = _noeuds(db, CDT)
    assert _noeuds(db, CSS) == []
    # Élargir la déclaration : les deux archives sont relues pour la sécurité
    # sociale seule, sans `--force`.
    deux = build(cookbook=_declaration(tmp_path, [CDT, CSS]), db_path=db, mirror=mirror,
                 archives=arcs, verbose=False)
    assert deux["archives"] == 2
    assert deux["perimetre"]["archives_partielles"] == 2
    assert deux["perimetre"]["unites_ajoutees"] == {CSS: 2}
    assert deux["perimetre"]["deduit_de_la_base"] is None
    assert deux["created"] == 5 and deux["text_changed"] == deux["unchanged"] == 0
    assert all(v == [CDT, CSS] for v in _perimetres(db).values())
    assert _noeuds(db, CDT) == cdt_avant
    assert len(_noeuds(db, CSS)) == 5 and _noeuds(db, CASF) == []
    # Rejeu suivant : rien.
    trois = build(cookbook=_declaration(tmp_path, [CDT, CSS]), db_path=db, mirror=mirror,
                  archives=arcs, verbose=False)
    assert trois["archives"] == 0 and trois["files"] == 0 and trois["created"] == 0
    # Le rejeu partiel écrit ce qu'un rejeu complet écrirait.
    db2 = tmp_path / "complet.sqlite"
    build(cookbook=_declaration(tmp_path, [CDT, CSS]), db_path=db2, mirror=mirror,
          archives=arcs, verbose=False)
    assert _noeuds(db) == _noeuds(db2)
    aretes = "SELECT edge_id, src, dst, kind, valid_start, valid_end, label FROM edges ORDER BY 1"
    assert _lignes(db, aretes) == _lignes(db2, aretes)


def test_base_anterieure_perimetre_deduit_de_ses_textes(tmp_path, miroir):
    mirror, arcs = miroir
    db = tmp_path / "base.sqlite"
    build(cookbook=_declaration(tmp_path, [CDT]), db_path=db, mirror=mirror, archives=arcs,
          verbose=False)
    # Une base d'avant DATA-14 : la colonne n'existe pas.
    con = sqlite3.connect(db)
    con.execute("ALTER TABLE archives DROP COLUMN perimetre")
    con.commit()
    con.close()
    meme = build(cookbook=_declaration(tmp_path, [CDT]), db_path=db, mirror=mirror,
                 archives=arcs, verbose=False)
    assert meme["archives"] == 0                     # comme avant : rien à rejouer
    assert meme["perimetre"]["deduit_de_la_base"] == [CDT]
    plus = build(cookbook=_declaration(tmp_path, [CDT, CASF]), db_path=db, mirror=mirror,
                 archives=arcs, verbose=False)
    assert plus["perimetre"]["unites_ajoutees"] == {CASF: 2}
    assert plus["created"] == 5                      # texte et quatre rédactions
    assert all(v == [CDT, CASF] for v in _perimetres(db).values())


def test_un_texte_s_ajoute_dans_l_ordre_ou_pas_du_tout(tmp_path, miroir):
    mirror, (a, b) = miroir
    db = tmp_path / "base.sqlite"
    build(cookbook=_declaration(tmp_path, [CDT]), db_path=db, mirror=mirror, archives=[a, b],
          verbose=False)
    # Lire le delta du 10 pour la sécurité sociale sans l'archive du 8 : refusé.
    with pytest.raises(RuntimeError, match=f"hors ordre pour {CSS}"):
        build(cookbook=_declaration(tmp_path, [CDT, CSS]), db_path=db, mirror=mirror,
              archives=[b], verbose=False)
    assert _noeuds(db, CSS) == []


def test_retirer_un_texte_ne_retire_rien_et_le_dit(tmp_path, miroir):
    mirror, arcs = miroir
    db = tmp_path / "base.sqlite"
    build(cookbook=_declaration(tmp_path, [CDT, CSS]), db_path=db, mirror=mirror, archives=arcs,
          verbose=False)
    out = build(cookbook=_declaration(tmp_path, [CDT]), db_path=db, mirror=mirror,
                archives=arcs, verbose=False)
    assert out["archives"] == 0
    assert out["perimetre"]["en_base_hors_declaration"] == [CSS]
    assert len(_noeuds(db, CSS)) == 5


# -- niveau ---------------------------------------------------------------------


def test_niveau_des_articles_de_la_securite_sociale_et_de_l_action_sociale(tmp_path, miroir):
    mirror, arcs = miroir
    db = tmp_path / "base.sqlite"
    build(cookbook=_declaration(tmp_path, [CDT, CSS, CASF]), db_path=db, mirror=mirror,
          archives=arcs, verbose=False)
    niv = dict(_lignes(db, "SELECT num, niveau FROM nodes WHERE kind = 'article' "
                           f"AND code IN ('{CSS}', '{CASF}')"))
    assert niv == {"L912-1": "loi", "L232-7": "loi", "L245-12": "loi",
                   # l'annexe suit l'article qu'elle annexe, écrit « art. »
                   "Annexe 1 à l'art. R611-9": "reglement"}
    # Les chiffres d'un code en base (§2.7 bis de docs/02).
    from datetime import date
    from juris.cookbook.stages.stage1_legi import mesure_code
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    m = mesure_code(con, CSS, date(2020, 1, 1))
    con.close()
    assert m["noeuds"] == {"article": 4, "texte": 1}
    assert (m["en_vigueur"], m["chroniques"], m["chroniques_multi_redactions"]) == (1, 2, 1)
    assert m["niveau"] == {"loi": 3, "reglement": 1}
    # Une annexe qui ne nomme pas d'article, rangée dans « Annexes » : non déterminé.
    assert niveau_code("Annexe II : Tableau n° 79", "Annexes") == (None, None)
    assert niveau_code("Annexe 1 à l'art. R611-9", "Annexes") == ("reglement", None)
    assert niveau_code("A115-1", "Partie réglementaire - Arrêtés") == ("reglement", None)


# -- étage 4 et articulation, avec la sécurité sociale en base ----------------------


@pytest.fixture(scope="module")
def base_sociale(tmp_path_factory):
    """LEGI : articles d'articulation (Code du travail), L. 912-1 (sécurité sociale),
    L. 232-7 et L. 245-12 (action sociale) ; puis KALI."""
    tmp = tmp_path_factory.mktemp("sociale")
    mirror = Mirror(tmp / "data")
    legi = _archive(Fond.LEGI, "LEGI_20261108-210452.tar.gz", "20261108-210452")
    m = _membres(CDT, sorted((FIXTURES / "articulation" / "legi").glob("*.xml"))
                 + [FIXTURES / "legi" / f"{CDT}_version.xml"])
    m |= _membres(CSS, [SOCIAL / f"{CSS}_version.xml"] + sorted((SOCIAL / "css").glob("*.xml")))
    m |= _membres(CASF, [SOCIAL / f"{CASF}_version.xml"] + sorted((SOCIAL / "casf").glob("*.xml")))
    _tar(mirror.local_path(legi), m)
    kali = _archive(Fond.KALI, "KALI_20261130-213442.tar.gz", "20261130-213442")
    _tar(mirror.local_path(kali), {
        f"kali/global/article/KALI/ARTI/x/{p.name}": p.read_bytes()
        for p in sorted((FIXTURES / "articulation" / "kali").glob("*.xml"))
        + sorted((SOCIAL / "kali").glob("*.xml"))})
    db = tmp / "sociale.sqlite"
    build(fond=Fond.LEGI, db_path=db, mirror=mirror, archives=[legi], verbose=False)
    out = build(fond=Fond.KALI, db_path=db, mirror=mirror, archives=[kali], verbose=False)
    return db, out


def _renvois(db, src):
    s = Store(db, readonly=True)
    rows = [dict(r) for r in s.query("SELECT * FROM renvois WHERE src = ? ORDER BY code, num",
                                     (f"kali_arti:{src}",))]
    s.close()
    return rows


def test_renvois_vers_la_securite_sociale_et_l_action_sociale(base_sociale):
    db, out = base_sociale
    # Désignation des organismes assureurs (1486, 2013) : lien vers L. 912-1,
    # sous la première rédaction (1994) ; à la date de l'accord, celle de 2006.
    (r,) = [x for x in _renvois(db, "KALIARTI000027757131") if x["code"] == CSS]
    assert (r["origine"], r["num"], r["methode"], r["cite"]) == (
        "lien", "L912-1", "identifiant", "LEGIARTI000006745472")
    assert r["a_la_date"] == "legi_arti:LEGIARTI000006745473" and r["ecart"] == "citee_anterieure"
    assert r["ancien_code"] == 0 and r["concordance"] is None
    # Aide à domicile (2026) : deux articles du CASF par lien ; L. 3142-18 « CT »
    # est déjà porté par un lien, pas de référence écrite en double.
    rows = _renvois(db, "KALIARTI000052482964")
    casf = {x["num"]: x for x in rows if x["code"] == CASF}
    assert casf["L232-7"]["a_la_date"] == "legi_arti:LEGIARTI000031727686"
    assert casf["L245-12"]["a_la_date"] == "legi_arti:LEGIARTI000041394848"
    assert {x["methode"] for x in casf.values()} == {"identifiant"}
    # Les deux liens vers la sécurité sociale visent des subdivisions, absentes
    # de la base miniature.
    assert {x["cause"] for x in rows if x["code"] == CSS and x["origine"] == "lien"} == {
        "subdivision_absente"}
    assert not [x for x in rows if x["origine"] == "texte" and x["code"] == CDT]
    par_code = out["resolution_renvois"]["resolution_par_code"]
    assert set(par_code) == {CDT, CSS, CASF}
    assert par_code[CASF]["ensemble"]["resolus"] == 2


def test_couverture_des_liens_vers_un_code_en_base(base_sociale):
    db, _ = base_sociale
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    c = s4.couverture_liens(con)
    con.close()
    assert c["codes_en_base"] == [CDT, CSS, CASF]
    # 16 liens vers un code : 15 vers les trois codes en base, un vers le code
    # de l'organisation judiciaire (CPPNI, 2075).
    assert (c["liens_vers_un_code"], c["liens_vers_un_code_en_base"]) == (16, 15)
    assert c["part_des_liens_vers_un_code_pct"] == 93.75
    assert c["par_code"]["LEGITEXT000006071164"]["en_base"] is False


def test_l912_1_lu_en_base_et_rattache_par_renvoi(base_sociale):
    db, _ = base_sociale
    art = ar.Articulation(db)
    try:
        l1 = next(a for a in art.regime(ar.date(2020, 1, 1)).articles if a.num == "L2253-1")
        (css,) = {m.cle: m for m in l1.blocs[0].matieres}["L2253-1:5"].articles_cites
        assert (css.num, css.code, css.statut, css.code_nomme, css.redaction) == (
            "L912-1", CSS, "resolu", "autre_code", "legi_arti:LEGIARTI000028392662")
        res = art.rattacher(art._articles_en_vigueur("2020-01-01"), "2020-01-01")
        (x,) = res["kali_arti:KALIARTI000027757131"].rattachements
        # Le lien de la source, résolu à l'étage 4 : rattaché par renvoi, et non
        # plus par `lien_autre_code`, avec la continuité de la rédaction.
        assert (x.matiere, x.methode, x.num_cite, x.via) == ("L2253-1:5", "renvoi", "L912-1",
                                                             "chronique")
        assert x.continuite == "meme_subdivision"
        assert x.redaction_visee == "legi_arti:LEGIARTI000006745473"
    finally:
        art.close()
