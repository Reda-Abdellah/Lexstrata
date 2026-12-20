"""Parsing d'XML réels du fonds LEGI (Code du travail), figés comme fixtures.

Les fichiers de `fixtures/legi/` sont tirés tels quels des deltas DILA
`LEGI_20261201-220211.tar.gz`, `LEGI_20261123-213608.tar.gz`
(`LEGIARTI000006645988`) et `LEGI_20261112-210355.tar.gz`
(`LEGIARTI000035652562`) ; seul le nom des fichiers de texte change. Le
chemin d'archive, qui porte le périmètre, est reconstitué ici.
"""
import hashlib
import io
import tarfile
from datetime import date, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from juris.corpus.dila import Archive, Mirror
from juris.cookbook.declaration import COOKBOOKS_ROOT, declarations, for_fond, load
from juris.cookbook.run import build
from juris.cookbook.stages.stage1_kali import KaliParser
from juris.cookbook.stages.stage1_legi import LegiParser, _num_forme, node_id
from juris.cookbook.store import Store
from juris.schemas.common import EdgeKind, Fond, LegalState, NodeKind, Provenance

FIXTURES = Path(__file__).parent / "fixtures"
LEGI = FIXTURES / "legi"
CDT = "LEGITEXT000006072050"
CSS = "LEGITEXT000006073189"
CASF = "LEGITEXT000006074069"
TEXT_DIR = f"legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/07/20/{CDT}"


def _chemin(nom: str) -> str:
    """Chemin d'archive d'un fixture, tel que la DILA le range sous son texte."""
    if nom.startswith("LEGIARTI"):
        return f"{TEXT_DIR}/article/LEGI/ARTI/00/00/00/00/00/{nom}"
    if nom.startswith("LEGISCTA"):
        return f"{TEXT_DIR}/section_ta/LEGI/SCTA/00/00/00/00/00/{nom}"
    kind = "struct" if "struct" in nom else "version"
    return f"{TEXT_DIR}/texte/{kind}/{CDT}.xml"


def _prov(path, raw):
    return Provenance(
        fond=Fond.LEGI, archive="test.tar.gz", path_in_archive=path,
        sha256=hashlib.sha256(raw).hexdigest(),
    )


@pytest.fixture
def parser():
    return LegiParser(_prov, textes=[CDT])


def _parse(parser, nom):
    return parser.parse(_chemin(nom), (LEGI / nom).read_bytes())


# -- identifiants ------------------------------------------------------------

def test_identifiants_regle_generale_dila():
    assert node_id("LEGIARTI000006900887") == "legi_arti:LEGIARTI000006900887"
    assert node_id("LEGISCTA000006160702") == "legi_scta:LEGISCTA000006160702"
    assert node_id(CDT) == f"legi_text:{CDT}"
    assert node_id("JORFTEXT000000465978") == "jorf_text:JORFTEXT000000465978"
    # Mêmes préfixes que la table du parseur KALI.
    assert node_id("KALIARTI000005833847") == "kali_arti:KALIARTI000005833847"
    assert node_id("KALICONT000005635191") == "kali_cont:KALICONT000005635191"
    assert node_id("Annexe") == "legi_unk:Annexe"
    assert node_id(None) is None and node_id("  ") is None


def test_forme_des_numeros():
    assert _num_forme("L1221-1") == "L_4_chiffres"
    assert _num_forme("L122-14-3") == "L_3_chiffres"
    assert _num_forme("R*241-1") == "R_3_chiffres"
    assert _num_forme("D2231-2") == "D_4_chiffres"
    assert _num_forme(None) == "absent"
    assert _num_forme("Annexe") == "autre"


# -- périmètre -------------------------------------------------------------

def test_perimetre_obligatoire():
    with pytest.raises(TypeError):
        LegiParser(_prov)                       # pas de défaut : la déclaration le donne
    with pytest.raises(ValueError, match="vide"):
        LegiParser(_prov, textes=[])
    with pytest.raises(ValueError, match="LEGITEXT"):
        LegiParser(_prov, textes=["KALITEXT000005635191"])


def test_hors_perimetre_ecarte_sur_le_chemin(parser):
    raw = (LEGI / "LEGIARTI000006900887.xml").read_bytes()
    autre = _chemin("LEGIARTI000006900887.xml").replace(CDT, "LEGITEXT000006070721")
    assert parser.parse(autre, raw) == ([], [])
    assert parser.compteurs["hors_perimetre"] == 1
    # Un autre périmètre déclaré n'ingère pas le Code du travail.
    p = LegiParser(_prov, textes=["LEGITEXT000006070721"])
    assert p.parse(_chemin("LEGIARTI000006900887.xml"), raw) == ([], [])


def test_xml_invalide_ne_fait_pas_tomber_le_pipeline(parser):
    assert parser.parse(_chemin("LEGIARTI000000000001.xml"), b"<ARTICLE><oops") == ([], [])
    assert parser.compteurs["xml_illisible"] == 1


# -- article -----------------------------------------------------------------

def test_article_porte_numero_etat_dates_et_code(parser):
    nodes, edges = _parse(parser, "LEGIARTI000006900887.xml")
    (a,) = nodes
    assert a.node_id == "legi_arti:LEGIARTI000006900887"
    assert a.fond is Fond.LEGI and a.kind is NodeKind.ARTICLE
    assert a.num == "L1225-8"
    assert a.state is LegalState.VIGUEUR
    assert a.validity.start == date(2008, 5, 1)
    assert a.validity.end is None                     # 2999-01-01 normalisée
    assert a.scope.code == CDT
    assert a.scope.idcc is None and a.scope.extended is None
    assert a.text.startswith("Lorsque la salariée reprend son travail")
    assert a.path[:3] == ["Code du travail", "Partie législative",
                          "Première partie : Les relations individuelles de travail"]
    assert a.path[-1] == "Paragraphe 1 : Nécessité médicale."
    assert a.parents == [f"legi_text:{CDT}", "legi_scta:LEGISCTA000006198525"]
    assert a.anomalies == []
    assert a.provenance.fond is Fond.LEGI and len(a.provenance.sha256) == 64


def test_liens_orientes_de_l_auteur_vers_l_objet(parser):
    _, edges = _parse(parser, "LEGIARTI000006900887.xml")
    ident = "legi_arti:LEGIARTI000006900887"
    cites = [e for e in edges if e.kind is EdgeKind.CITE]
    # sens="cible" : l'article est cité par le CGI, art. 244 quater F.
    assert [(e.src, e.dst) for e in cites] == [("legi_arti:LEGIARTI000048590114", ident)]
    # La concordance de la recodification : l'ancien L122-26 correspond à cet article.
    conc = [e for e in edges if e.kind is EdgeKind.CONCORDE]
    assert [(e.src, e.dst) for e in conc] == [("legi_arti:LEGIARTI000006646786", ident)]
    assert "L122-26" in conc[0].label
    # Son pendant CONCORDANCE vise le texte entier (« L122-26 alinéa 9 ») : pas d'arête.
    assert parser.compteurs["lien:CONCORDANCE:source"] == 1
    assert parser.compteurs["lien:CODIFICATION:source"] == 1    # compté, sans arête


def test_relation_nommee_a_rebours(parser):
    # « Modifié par la loi 91-72 » : MODIFICATION + sens="source" sur l'article,
    # ailleurs MODIFIE + sens="cible". Même arête : loi → article.
    (a,), edges = _parse(parser, "LEGIARTI000006645988.xml")
    mod = [(e.src, e.dst) for e in edges if e.kind is EdgeKind.MODIFIE]
    assert mod == [("legi_arti:LEGIARTI000006657589", a.node_id)]
    (b,), edges = _parse(parser, "LEGIARTI000037075008.xml")
    mod = [(e.src, e.dst) for e in edges if e.kind is EdgeKind.MODIFIE]
    assert mod == [("legi_arti:LEGIARTI000037051978", b.node_id)]   # ordonnance 2018-474
    # CONCORDANCE vers des articles anciens : ancien → nouveau, comme CONCORDE.
    (c,), edges = _parse(parser, "LEGIARTI000048590801.xml")
    conc = {(e.src, e.dst) for e in edges if e.kind is EdgeKind.CONCORDE}
    assert ("legi_arti:LEGIARTI000006651452", c.node_id) in conc        # L941-1 → L6122-1
    assert ("legi_arti:LEGIARTI000006651461", c.node_id) in conc        # L941-2 → L6122-1


def test_ancien_code_dans_le_meme_texte(parser):
    # L122-14-13, rédaction 1991-1999 : ancien Code du travail, même LEGITEXT.
    (a,), edges = _parse(parser, "LEGIARTI000006645988.xml")
    assert a.num == "L122-14-13" and a.scope.code == CDT
    assert a.path[1] == "Partie législative ancienne"
    assert (a.validity.start, a.validity.end) == (date(1991, 1, 20), date(1999, 12, 30))
    # Un ancien article, six nouveaux : la concordance part de l'ancien (sens="source").
    conc = sorted(e.dst for e in edges if e.kind is EdgeKind.CONCORDE)
    assert conc == [f"legi_arti:LEGIARTI000006901{i}" for i in range(179, 185)]
    assert all(e.src == a.node_id for e in edges if e.kind is EdgeKind.CONCORDE)
    assert len([e for e in edges if e.kind is EdgeKind.REMPLACE_VERSION]) == 5


def test_renumerotation_dans_le_nouveau_code(parser):
    # L243-10-1 (2018) reprend L2439-1 et passe à L243-11-1 : la concordance
    # est lue dans les deux sens du même fichier, toujours ancien → nouveau.
    (a,), edges = _parse(parser, "LEGIARTI000035652562.xml")
    assert a.num == "L243-10-1" and a.path[1] == "Partie législative"
    conc = {(e.src, e.dst) for e in edges if e.kind is EdgeKind.CONCORDE}
    assert conc == {
        ("legi_arti:LEGIARTI000030996725", a.node_id),     # L2439-1 → L243-10-1
        (a.node_id, "legi_arti:LEGIARTI000035641054"),     # L243-10-1 → L243-11-1
    }


def test_chaine_des_redactions(parser):
    nodes, edges = _parse(parser, "LEGIARTI000037075008.xml")
    (a,) = nodes
    assert a.num == "L7233-4" and a.state is LegalState.MODIFIE
    assert (a.validity.start, a.validity.end) == (date(2018, 9, 1), date(2023, 12, 20))
    chain = [e for e in edges if e.kind is EdgeKind.REMPLACE_VERSION]
    assert len(chain) == 6                            # sept rédactions
    assert chain[-1].dst == "legi_arti:LEGIARTI000048589975"
    assert chain[-1].validity.start == date(2023, 12, 20)


def test_redaction_mort_nee_jamais_en_vigueur(parser):
    # MODIFIE_MORT_NE : DATE_DEBUT 2024-01-01, DATE_FIN 2023-12-20. L'état dit
    # que la rédaction n'est jamais entrée en vigueur ; l'intervalle devient
    # vide, et les dates brutes restent dans l'anomalie.
    (a,), _ = _parse(parser, "LEGIARTI000048590801.xml")
    assert a.state is LegalState.MODIFIE_MORT_NE
    assert a.validity.start == a.validity.end == date(2024, 1, 1)
    assert not a.validity.covers(date(2024, 1, 1)) and not a.validity.covers(date(2025, 1, 1))
    assert a.anomalies == ["mort_ne:2024-01-01>2023-12-20"]


def test_mort_nee_avec_duree_consignee_sans_correction(parser):
    # Cas réel en base (L6331-7, 2008-03-01 → 2019-01-01), reproduit sur le fixture.
    raw = (LEGI / "LEGIARTI000048590801.xml").read_bytes().replace(
        b"<DATE_FIN>2023-12-20</DATE_FIN>", b"<DATE_FIN>2025-01-01</DATE_FIN>")
    (a,), _ = parser.parse(_chemin("LEGIARTI000048590801.xml"), raw)
    assert (a.validity.start, a.validity.end) == (date(2024, 1, 1), date(2025, 1, 1))
    assert a.anomalies == ["mort_ne_avec_duree:2024-01-01<2025-01-01"]


def test_vigueur_differee(parser):
    (a,), _ = _parse(parser, "LEGIARTI000055170943.xml")
    assert a.state is LegalState.VIGUEUR_DIFF and not a.state.is_in_force
    assert a.validity.start == date(2027, 1, 1) and a.validity.end is None
    assert a.anomalies == []


# -- structure -------------------------------------------------------------

def test_texte_est_le_code_du_travail(parser):
    (t,), edges = _parse(parser, "LEGITEXT000006072050_version.xml")
    assert edges == []
    assert t.node_id == f"legi_text:{CDT}" and t.kind is NodeKind.TEXTE
    assert t.title == "Code du travail" and t.state is LegalState.VIGUEUR
    assert t.validity.start == date(1973, 1, 3) and t.validity.end is None
    assert t.scope.code == CDT


def test_texte_struct_parties_datees_ancien_code_compris(parser):
    nodes, edges = _parse(parser, "LEGITEXT000006072050_struct.xml")
    assert nodes == []
    assert {e.kind for e in edges} == {EdgeKind.CONTIENT}
    parts = {e.label: e for e in edges}
    assert set(parts) == {
        "Partie législative", "Partie réglementaire", "Partie législative ancienne",
        "Partie réglementaire ancienne - Décrets en Conseil d'Etat",
        "Partie réglementaire ancienne - Décrets simples", "Annexes",
    }
    # La cible est la rédaction de la subdivision (`id`), pas son `cid`.
    ann = parts["Annexes"]
    assert ann.dst == "legi_scta:LEGISCTA000018518261"
    assert (ann.validity.start, ann.validity.end) == (date(1977, 12, 10), date(2008, 5, 1))
    assert parts["Partie législative ancienne"].validity.start == date(1973, 1, 3)


def test_section_et_son_contenu_date(parser):
    (s,), edges = _parse(parser, "LEGISCTA000006160702.xml")
    assert s.kind is NodeKind.SECTION and s.state is LegalState.SANS_OBJET
    assert s.title == "Titre Ier : Champ d'application et calcul des seuils d'effectifs"
    assert s.scope.code == CDT
    assert s.parents == [f"legi_text:{CDT}", "legi_scta:LEGISCTA000006145392"]
    assert s.path[-1] == s.title
    (e,) = edges
    assert (e.src, e.dst, e.kind) == (s.node_id, "legi_scta:LEGISCTA000006177833", EdgeKind.CONTIENT)
    assert e.validity.start == date(2008, 5, 1) and e.validity.end is None


def test_contenu_hors_perimetre_consigne(parser):
    # Un fichier rangé sous le Code du travail mais qui déclare un autre texte :
    # gardé, et l'incohérence consignée.
    raw = (LEGI / "LEGIARTI000006900887.xml").read_bytes().replace(
        b'cid="LEGITEXT000006072050"', b'cid="LEGITEXT000006070721"')
    (a,), _ = parser.parse(_chemin("LEGIARTI000006900887.xml"), raw)
    assert a.anomalies == ["texte_hors_perimetre:LEGITEXT000006070721"]


# -- déclaration -----------------------------------------------------------

def test_declaration_legi_porte_le_perimetre():
    # DATA-14 : la pyramide sociale, sous le nom `legi_social_v1` ; DATA-15 :
    # une sœur fiscale, `legi_fiscal_v1` (tests/test_legi_fiscal.py).
    assert [c.cookbook.name for c in declarations(Fond.LEGI)] == ["legi_fiscal_v1",
                                                                  "legi_social_v1"]
    cb = load(COOKBOOKS_ROOT / "legi_social_v1" / "legi_social_v1.toml")
    assert (cb.cookbook.name, cb.cookbook.version) == ("legi_social_v1", "1.3.0")
    stage = next(s for s in cb.stages if s.kind == "parser")
    assert stage.params == {"textes": [CDT, CSS, CASF]}
    p = cb.parser()(_prov)
    assert isinstance(p, LegiParser) and p.textes == (CDT, CSS, CASF) == p.perimetre
    # pas d'étage 2 ; l'étage 4 (DATA-03) recalcule les renvois après un rejeu de LEGI
    assert [s.name for s in cb.store_stages()] == ["chroniques", "resolution_renvois"]
    assert cb.ref()["etages"][0]["params"] == {"textes": [CDT, CSS, CASF]}
    # Le parseur KALI reste désigné sans paramètre, et sans périmètre.
    assert for_fond(Fond.KALI).parser() is KaliParser
    assert not hasattr(KaliParser(_prov), "perimetre")


TOML_LEGI = (COOKBOOKS_ROOT / "legi_social_v1" / "legi_social_v1.toml").read_text("utf-8")
PARAMS_LEGI = f'params = {{ textes = ["{CDT}", "{CSS}", "{CASF}"] }}'


def _ecrit(tmp_path, texte):
    d = tmp_path / "essai"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "essai.toml"
    p.write_text(texte, encoding="utf-8")
    return p


def test_parametre_non_lu_refuse(tmp_path):
    texte = TOML_LEGI.replace("params = { textes", "params = { codes")
    with pytest.raises(ValidationError, match="params"):
        load(_ecrit(tmp_path, texte))


def test_perimetre_omis_refuse(tmp_path):
    assert PARAMS_LEGI in TOML_LEGI
    texte = TOML_LEGI.replace(PARAMS_LEGI, "")
    with pytest.raises(ValidationError, match="textes"):
        load(_ecrit(tmp_path, texte))


def test_etage_a_faire_sans_parametre(tmp_path):
    # L'étage 4 est actif depuis DATA-03 : un étage à faire est ajouté.
    texte = TOML_LEGI + '\n[[stages]]\nid = 5\nname = "x"\nllm = false\nstatus = "a_faire"\n' \
        'params = { x = 1 }\n'
    with pytest.raises(ValidationError, match="à faire"):
        load(_ecrit(tmp_path, texte))


# -- build : KALI et LEGI dans la même base --------------------------------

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


@pytest.fixture
def base_mixte(tmp_path):
    """Un delta KALI du 30 novembre, puis un delta LEGI du 8 : LEGI est plus ancien."""
    mirror = Mirror(tmp_path / "data")
    kali = _archive(Fond.KALI, "KALI_20261130-213442.tar.gz", "20261130-213442")
    _tar(mirror.local_path(kali), {
        "kali/global/article/KALI/ARTI/x/article.xml": (FIXTURES / "article.xml").read_bytes(),
    })
    legi = _archive(Fond.LEGI, "LEGI_20261108-210452.tar.gz", "20261108-210452")
    noms = sorted(p.name for p in LEGI.glob("*.xml"))
    members = {f"20261108-210452/{_chemin(n)}": (LEGI / n).read_bytes() for n in noms}
    # Un fichier d'un autre texte, dans la même archive : hors périmètre.
    members[_chemin("LEGIARTI000006900887.xml").replace(CDT, "LEGITEXT000006070721")] = (
        LEGI / "LEGIARTI000006900887.xml").read_bytes()
    _tar(mirror.local_path(legi), members)
    db = tmp_path / "mixte.sqlite"
    build(fond=Fond.KALI, db_path=db, mirror=mirror, archives=[kali], verbose=False)
    return db, mirror, legi


def test_build_legi_apres_kali_dans_la_meme_base(base_mixte):
    db, mirror, legi = base_mixte
    s = Store(db)
    kali_avant = s.query("SELECT node_id, chronicle_id, state, valid_start FROM nodes ORDER BY 1")
    s.close()
    # L'ordre de rejeu se lit par fonds : le delta LEGI du 8 n'est pas refusé
    # parce qu'un delta KALI du 30 est déjà en base.
    out = build(fond=Fond.LEGI, db_path=db, mirror=mirror, archives=[legi], verbose=False)
    assert out["archives"] == 1 and out["files"] == 10
    # Les deux sœurs, rejouées en une passe (DATA-15).
    assert out["cookbook"]["name"] == "legi_fiscal_v1 + legi_social_v1"
    s = Store(db)
    q = s.query
    assert [tuple(r) for r in q(
        "SELECT node_id, chronicle_id, state, valid_start FROM nodes WHERE fond='kali' ORDER BY 1"
    )] == [tuple(r) for r in kali_avant]
    legi_nodes = {r["kind"]: r["c"] for r in q(
        "SELECT kind, COUNT(*) c FROM nodes WHERE fond='legi' GROUP BY kind")}
    assert legi_nodes == {"article": 6, "section": 1, "texte": 1}
    assert q("SELECT COUNT(*) c FROM nodes WHERE fond='legi' AND code IS NOT ?", (CDT,))[0]["c"] == 0
    assert q("SELECT COUNT(*) c FROM nodes WHERE fond='kali' AND code IS NOT NULL")[0]["c"] == 0
    # Chroniques : L6122-1 et L7233-4 rattachés à leurs rédactions par VERSIONS.
    chron = q("SELECT chronicle_id FROM nodes WHERE node_id='legi_arti:LEGIARTI000037075008'")
    assert chron[0]["chronicle_id"] == "legi_arti:LEGIARTI000006904706"
    # Vérifier un article à une date, sans `pit` : la mort-née n'est jamais en vigueur.
    from juris.cookbook.stages.stage1_legi import redactions
    (r,) = redactions(s.db, CDT, "L6122-1", date(2024, 6, 1))
    assert (r["etat"], r["issue"]) == ("MODIFIE_MORT_NE", "hors_vigueur")
    (r,) = redactions(s.db, CDT, "L7233-4", date(2020, 1, 1))
    assert r["issue"] == "en_vigueur" and len(r["sha256"]) == 64
    assert redactions(s.db, CDT, "L7233-4", date(2024, 1, 1))[0]["issue"] == "hors_vigueur"
    # Seuils mesurés sur LEGI seul, et sur le périmètre de chaque sœur : la
    # fiscale n'a ici aucun article, son NOTA n'est pas mesurable.
    social = [g for g in out["seuils"] if g["declaration"] == "legi_social_v1"]
    assert [g["metrique"] for g in social] == [
        "chroniques_avec_chevauchement", "chevauchements_consignes_pct", "nota_lu_pct"]
    assert [(g["metrique"], g["mesure"]) for g in out["seuils"]
            if g["declaration"] == "legi_fiscal_v1"][-1] == ("nota_lu_pct", None)
    # NOTA (DATA-13) : lu sur chaque rédaction LEGI, vide compris ; non lu sur KALI.
    nota = next(g for g in social if g["metrique"] == "nota_lu_pct")
    assert nota["mesure"] == 100.0 and nota["tenu"] is True
    assert (nota["details"]["avec_nota"], nota["details"]["sans_nota"]) == (3, 3)
    assert q("SELECT COUNT(*) c FROM nodes WHERE fond='kali' AND nota IS NOT NULL")[0]["c"] == 0
    assert q("SELECT nota FROM nodes WHERE node_id = 'legi_scta:LEGISCTA000006160702'")[0][0] is None
    assert q("SELECT nota FROM nodes WHERE node_id = ?", (f"legi_text:{CDT}",))[0][0] == ""
    s.close()
    # Idempotence : rien de nouveau, rien de rejoué.
    again = build(fond=Fond.LEGI, db_path=db, mirror=mirror, archives=[legi], verbose=False)
    assert again["archives"] == 0 and again["files"] == 0


def test_seuils_mesures_par_fonds(tmp_path):
    # Une chronique KALI qui se chevauche, une chronique LEGI qui se raccorde :
    # chaque déclaration ne voit que son fonds.
    s = Store(tmp_path / "f.sqlite")
    for nid, fond, vs, ve in [
        ("k1", "kali", "2000-01-01", "2005-03-18"), ("k2", "kali", "2005-01-14", None),
        ("l1", "legi", "2000-01-01", "2008-05-01"), ("l2", "legi", "2008-05-01", None),
    ]:
        s.db.execute(
            "INSERT INTO nodes(node_id,chronicle_id,fond,kind,state,valid_start,valid_end,"
            "first_seen,last_seen,provenance) VALUES (?,?,?,'article','VIGUEUR',?,?,'x','x','{}')",
            (nid, nid[0] + "1", fond, vs, ve),
        )
    s.db.commit()
    kali = {g.metrique: g for g in for_fond(Fond.KALI).evaluate(s.db)}
    legi = {g.metrique: g for g in load(COOKBOOKS_ROOT / "legi_social_v1"
                                         / "legi_social_v1.toml").evaluate(s.db)}
    s.close()
    assert kali["chroniques_avec_chevauchement"].mesure == 1
    assert kali["chroniques_avec_chevauchement"].details["chroniques_multi_versions"] == 1
    assert legi["chroniques_avec_chevauchement"].mesure == 0
    assert legi["chroniques_avec_chevauchement"].tenu is True


def test_releve_compte_la_structure(tmp_path):
    from juris.cookbook.stages.stage1_legi import releve
    noms = sorted(p.name for p in LEGI.glob("*.xml"))
    arc = tmp_path / "LEGI_essai.tar.gz"
    _tar(arc, {_chemin(n): (LEGI / n).read_bytes() for n in noms})
    r = releve(arc, [CDT])
    assert r["racine"] == {"ARTICLE": 6, "SECTION_TA": 1, "TEXTELR": 1, "TEXTE_VERSION": 1}
    assert r["etat"]["MODIFIE_MORT_NE"] == 1 and r["etat"]["VIGUEUR_DIFF"] == 1
    assert r["date_fin"]["inversee"] == 1
    assert r["partie"]["Partie législative ancienne"] == 1
    assert r["lien"]["CONCORDE:source"] == 7          # 6 depuis L122-14-13, 1 depuis L243-10-1


def test_taille_amont_sans_telecharger(monkeypatch):
    import juris.corpus.dila as dila

    class _Rep:
        headers = {"Content-Length": "1260809118"}
        def __enter__(self): return self
        def __exit__(self, *a): return False

    vus = []
    monkeypatch.setattr(dila.urllib.request, "urlopen",
                        lambda req, timeout: vus.append(req.get_method()) or _Rep())
    arc = _archive(Fond.LEGI, "Freemium_legi_global_20261108-140000.tar.gz", "20261108-140000")
    assert dila.remote_size(arc) == 1260809118
    assert vus == ["HEAD"]


def test_base_anterieure_recoit_la_colonne_code(tmp_path):
    import sqlite3
    db = tmp_path / "ancienne.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE nodes (node_id TEXT PRIMARY KEY, fond TEXT NOT NULL, kind TEXT NOT NULL,"
                " num TEXT, title TEXT, text TEXT, text_hash TEXT, state TEXT NOT NULL,"
                " valid_start TEXT, valid_end TEXT, idcc TEXT, extended INTEGER, ext_start TEXT,"
                " ext_end TEXT, ext_source TEXT, geo TEXT, path TEXT, parents TEXT, anomalies TEXT,"
                " chronicle_id TEXT, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,"
                " provenance TEXT NOT NULL)")
    con.commit()
    con.close()
    s = Store(db)
    assert "code" not in {r[1] for r in s.query("PRAGMA table_info(nodes)")}   # pas à l'ouverture
    (a,), _ = LegiParser(_prov, textes=[CDT]).parse(
        _chemin("LEGIARTI000006900887.xml"), (LEGI / "LEGIARTI000006900887.xml").read_bytes())
    s.upsert_nodes([a], archive="x")
    assert s.query("SELECT code FROM nodes")[0]["code"] == CDT
    s.close()
