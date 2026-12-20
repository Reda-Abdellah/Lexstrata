"""Parsing d'XML réels du fonds KALI, figés comme fixtures."""
from datetime import date
from pathlib import Path

import pytest

from juris.cookbook.stages.stage1_kali import KaliParser, flatten_text, node_id
from juris.schemas.common import Fond, LegalState, NodeKind, Provenance

FIXTURES = Path(__file__).parent / "fixtures"


def _prov(path, raw):
    import hashlib
    return Provenance(
        fond=Fond.KALI, archive="test.tar.gz", path_in_archive=path,
        sha256=hashlib.sha256(raw).hexdigest(),
    )


@pytest.fixture
def parser():
    return KaliParser(_prov)


def _parse(parser, name):
    raw = (FIXTURES / name).read_bytes()
    return parser.parse(name, raw)


def test_identifiants_prefixes():
    assert node_id("KALIARTI000055028169") == "kali_arti:KALIARTI000055028169"
    assert node_id("KALICONT000005635191") == "kali_cont:KALICONT000005635191"
    assert node_id(None) is None


def test_article_porte_date_etat_et_idcc(parser):
    nodes, edges = _parse(parser, "article.xml")
    assert len(nodes) == 1
    a = nodes[0]
    assert a.kind is NodeKind.ARTICLE
    assert a.state is LegalState.VIGUEUR_NON_ETEN
    assert a.validity.start == date(2026, 7, 1)
    assert a.validity.end is None          # 2999-01-01 normalisée
    assert a.scope.idcc == "1090"
    assert a.scope.extended is False       # non étendu : pas opposable à toute la branche
    assert a.provenance.sha256


def test_article_rattache_a_son_texte(parser):
    nodes, edges = _parse(parser, "article.xml")
    assert nodes[0].parents
    assert any(e.kind.value == "contient" for e in edges)


def test_conteneur_est_un_idcc(parser):
    nodes, edges = _parse(parser, "conteneur.xml")
    c = nodes[0]
    assert c.kind is NodeKind.CONTENEUR
    assert c.num == "7024"
    assert c.state is LegalState.VIGUEUR_ETEN
    assert len(edges) > 10                 # la convention contient ses textes


def test_conteneur_porte_nature_et_brochures(parser):
    """DATA-05 : NATURE et NUMS_BROCH ingérés, sur trois conteneurs réels."""
    cas = {
        "conteneur.xml": ("IDCC", "7024", []),                     # NUMS_BROCH vide
        "conteneur_banque_2120.xml": ("IDCC", "2120", ["3161"]),
        "conteneur_ti_banques_1975.xml": ("TI", None, ["3161"]),   # banques 1975, sans IDCC
    }
    for name, (nature, idcc, brochures) in cas.items():
        c = _parse(parser, name)[0][0]
        assert (c.nature, c.scope.idcc, c.brochures) == (nature, idcc, brochures), name
        assert c.anomalies == []


def test_nature_incoherente_consignee_pas_corrigee(parser):
    raw = (FIXTURES / "conteneur_ti_banques_1975.xml").read_bytes()
    c = parser.parse("x.xml", raw.replace(b"<NUM/>", b"<NUM>9999</NUM>"))[0][0]
    assert (c.nature, c.scope.idcc) == ("TI", "9999")     # ni l'un ni l'autre réécrit
    assert c.anomalies == ["nature_ti_avec_idcc:9999"]
    c = parser.parse("x.xml", raw.replace(b"<NATURE>TI</NATURE>", b""))[0][0]
    assert c.nature is None and c.anomalies == ["nature_inconnue:"]


def test_seuls_les_conteneurs_portent_nature_et_brochures(parser):
    for name in ("article.xml", "texte.xml", "section.xml"):
        for n in _parse(parser, name)[0]:
            assert (n.nature, n.brochures) == (None, None), name


def test_texte_datant_son_extension(parser):
    nodes, _ = _parse(parser, "texte.xml")
    t = nodes[0]
    assert t.kind is NodeKind.TEXTE
    # LIBELLE_EXTENSION : « Etendu par arrêté du 24 août 2026 JORF 4 sept. 2026 ».
    # La date retenue est celle de la publication, pas celle de l'arrêté :
    # c'est la publication qui rend le texte opposable à toute la branche.
    assert t.scope.extended is True
    assert t.scope.extension_validity.start == date(2026, 9, 4)


def test_texte_struct_rattache_articles_et_sections(parser):
    # Les fichiers texte/struct ne portent pas de contenu : seulement la
    # composition du texte, datée. Les ignorer laisserait des articles
    # orphelins de leur accord.
    nodes, edges = _parse(parser, "texte_struct.xml")
    assert nodes == []
    assert len(edges) >= 5
    assert all(e.kind.value == "contient" for e in edges)
    assert any(e.validity.start == date(2026, 4, 1) for e in edges)


def test_section_na_pas_d_etat_juridique(parser):
    nodes, _ = _parse(parser, "section.xml")
    assert nodes[0].kind is NodeKind.SECTION
    assert nodes[0].state is LegalState.SANS_OBJET


def test_flatten_preserve_les_frontieres_de_blocs():
    from xml.etree import ElementTree as ET
    el = ET.fromstring("<CONTENU><p>Salaire</p><p>1 800 €</p></CONTENU>")
    out = flatten_text(el)
    # Recoller les blocs ferait lire « Salaire 1 800 € » comme une seule
    # cellule : sur une grille de salaires, c'est un contresens.
    assert "Salaire" in out and "1 800" in out
    assert "\n" in out


def test_xml_invalide_ne_fait_pas_tomber_le_pipeline(parser):
    assert parser.parse("x.xml", b"<ARTICLE><nope>") == ([], [])


# -- liens : sens, date, élément lié (DATA-07) --------------------------------
#
# Cas réels, relus au miroir (instantané global du 8 novembre 2026). IDCC
# 1486 : l'avenant n° 2 du 25 septembre 2019 crée un article dans l'accord du
# 7 octobre 2015 (complémentaire santé) ; l'avenant n° 1 du 31 mars 2022
# modifie l'article 1er de l'accord CPPNI du 14 décembre 2017. IDCC 1631 :
# deux liens de sens contraires vers un même texte.


def _liens(parser, name):
    _, edges = _parse(parser, f"createur/{name}")
    return [e for e in edges if e.kind.value not in ("contient", "remplace_version")]


def test_lien_cree_de_sens_cible_designe_l_avenant_createur(parser):
    (e,) = _liens(parser, "article_KALIARTI000039793511.xml")
    # Rangé parmi les citations avant DATA-07 : indiscernable d'un renvoi.
    assert e.kind.value == "cree"
    assert e.sens == "cible"
    assert e.dst == "kali_text:KALITEXT000039748302"          # l'avenant
    assert e.dst_element == "kali_arti:KALIARTI000039748306"  # son article 1er
    assert e.signature == date(2019, 9, 25)
    # Le suffixe n'est pas interprété : « (VNE) » alors que l'avenant est
    # étendu (arrêté du 5 février 2020) et son article `VIGUEUR_ETEN`.
    assert e.label == "Complémentaire santé - art. 1er (VNE)"


def test_l_article_de_l_avenant_porte_le_lien_reciproque(parser):
    liens = _liens(parser, "article_KALIARTI000039748306.xml")
    assert {(e.kind.value, e.sens, e.dst) for e in liens} == {
        ("cree", "source", "kali_text:KALITEXT000031964500")}
    # la date est celle du texte à l'autre bout : l'accord de 2015
    assert {e.signature for e in liens} == {date(2015, 10, 7)}


def test_lien_modifie_et_citations_gardent_sens_et_date(parser):
    liens = _liens(parser, "article_KALIARTI000046052535.xml")
    by = {(e.kind.value, e.sens): e for e in liens}
    m = by[("modifie", "cible")]
    assert m.dst == "kali_text:KALITEXT000046033552"
    assert m.dst_element == "kali_arti:KALIARTI000046033556"
    assert m.signature == date(2022, 3, 31)
    cites = [e for e in liens if e.kind.value == "cite"]
    assert {e.sens for e in cites} == {"source"}
    code = [e for e in cites if e.dst.endswith("LEGITEXT000006072050")]
    assert len(code) == 3 and all(e.signature is None for e in code)   # 2999-01-01
    # lien vers un texte entier : pas d'élément plus fin que le texte
    texte = [e for e in cites if e.dst == "kali_text:KALITEXT000023374678"]
    assert texte and texte[0].dst_element is None


def test_type_et_sens_distinguent_deux_liens_vers_le_meme_texte(parser):
    # Article 2 de l'avenant n° 4 du 14 décembre 2010 (IDCC 1631) : il
    # modifie l'accord prévoyance de 2004 (MODIFIE, `source`) et la source le dit aussi
    # « modifié » par ce même accord (MODIFICATION, `cible`). Sans type ni
    # sens dans l'identité, les deux liens ne faisaient qu'une arête, au sens
    # du dernier écrit : « cible », à l'envers de ce que dit le premier.
    liens = [e for e in _liens(parser, "article_KALIARTI000023714612.xml")
             if e.dst == "kali_text:KALITEXT000005655113"]
    assert {(e.kind.value, e.typelien, e.sens) for e in liens} == {
        ("modifie", "MODIFIE", "source"), ("modifie", "MODIFICATION", "cible")}
    assert len({e.edge_id() for e in liens}) == 2


def test_signature_hors_identite_element_lie_dedans(parser):
    (e,) = _liens(parser, "article_KALIARTI000039793511.xml")
    assert e.typelien == "CREE"
    assert e.edge_id() == e.model_copy(update={"signature": None}).edge_id()
    assert e.edge_id() != e.model_copy(update={"sens": "source"}).edge_id()
    # DATA-03 : l'élément lié entre dans l'identité (un lien, une arête)
    assert e.edge_id() != e.model_copy(update={"dst_element": None}).edge_id()


def test_chaque_article_cite_du_code_garde_son_arete(parser):
    # Trois citations du Code du travail dans le même article : même texte
    # cible, même type, même sens. Avant DATA-03, une seule arête en base,
    # la dernière lue ; l'article cité tient maintenant dans l'identité.
    liens = [e for e in _liens(parser, "article_KALIARTI000046052535.xml")
             if e.dst.endswith("LEGITEXT000006072050")]
    assert len(liens) == 3
    assert len({e.edge_id() for e in liens}) == 3
    assert all(e.dst_element.startswith("kali_unk:LEGIARTI") for e in liens)
