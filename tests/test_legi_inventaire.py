"""Inventaire du fonds LEGI entier (`juris.corpus.legi_inventaire`), sur les XML réels figés.

Les fichiers de `fixtures/legi/` sont ceux de `test_parser_legi.py` (Code du
travail). Les archives sont reconstituées ici, avec les chemins que la DILA
leur donne ; le texte non codifié est un article du code rangé sous un
répertoire `TNC`, ce qui suffit à l'inventaire, qui classe sur le chemin.
"""
import hashlib
import io
import tarfile
from datetime import datetime
from pathlib import Path

import pytest

from juris.cookbook.stages.stage1_legi import LegiParser
from juris.cookbook.store import Store
from juris.corpus.dila import Archive, Mirror
from juris.corpus.legi_inventaire import (
    ModeleTaille,
    assemblages,
    calibrer,
    classer,
    cle_chronique,
    inventorier,
    kali_vers_codes,
    liens_du_type,
    lire,
    marqueurs_article,
    notas,
    repertoire_texte,
)
from juris.schemas.common import EdgeKind, Fond, Provenance

LEGI = Path(__file__).parent / "fixtures" / "legi"
CDT = "LEGITEXT000006072050"
TEXT_DIR = f"legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/07/20/{CDT}"
TNC_DIR = ("legi/global/code_et_TNC_en_vigueur/TNC_en_vigueur/JORF/TEXT/00/00/00/00/01/"
           "JORFTEXT000000000001")
ARTICLES = sorted(p.name for p in LEGI.glob("LEGIARTI*.xml"))


def _chemin(nom: str, rep: str = TEXT_DIR) -> str:
    if nom.startswith("LEGIARTI"):
        return f"{rep}/article/LEGI/ARTI/00/00/00/00/00/{nom}"
    if nom.startswith("LEGISCTA"):
        return f"{rep}/section_ta/LEGI/SCTA/00/00/00/00/00/{nom}"
    kind = "struct" if "struct" in nom else "version"
    return f"{rep}/texte/{kind}/{CDT}.xml"


def _tar(path: Path, members: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tf:
        for name, raw in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))


def _archive(name: str, stamp: str, kind: str) -> Archive:
    return Archive(fond=Fond.LEGI, name=name, kind=kind,
                   stamp=datetime.strptime(stamp, "%Y%m%d-%H%M%S"), url=f"file://{name}")


def _prov(path, raw):
    return Provenance(fond=Fond.LEGI, archive="t.tar.gz", path_in_archive=path,
                      sha256=hashlib.sha256(raw).hexdigest())


# -- chemins -------------------------------------------------------------------

def test_classer_lit_le_texte_et_la_nature_sur_le_chemin():
    ch = classer("20261201-220211/" + _chemin("LEGIARTI000006900887.xml"))
    assert ch.cle == _chemin("LEGIARTI000006900887.xml")[:-4]      # préfixe du delta et `.xml` ôtés
    assert ch.texte == CDT and ch.nature == "article" and ch.est_code
    assert ch.categorie == "code_et_TNC_en_vigueur" and ch.sous_categorie == "code_en_vigueur"
    v = classer(_chemin("x_version.xml", TNC_DIR))
    assert v.texte == "JORFTEXT000000000001" and v.nature == "version" and not v.est_code
    assert classer(_chemin("LEGISCTA000006160702.xml")).nature == "section"
    assert classer("legi/global/eli/loi/2020/1/x.xml").nature == "hors_texte"
    assert classer("kali/global/article/x.xml") is None
    # Une ligne de suppression (sans `.xml`) donne la même clé que le fichier.
    assert classer(_chemin("LEGIARTI000006900887.xml")[:-4]).cle == ch.cle
    assert repertoire_texte(ch.cle) == TEXT_DIR
    assert repertoire_texte(TNC_DIR) == TNC_DIR


# -- fiches ----------------------------------------------------------------------

@pytest.mark.parametrize("nom", ARTICLES)
def test_aretes_comptees_comme_l_etage_1(nom):
    """L'inventaire compte les arêtes de liens que `LegiParser` émettrait, pas une approximation."""
    raw = (LEGI / nom).read_bytes()
    _, edges = LegiParser(_prov, textes=[CDT]).parse(_chemin(nom), raw)
    liens = [e for e in edges if e.kind is not EdgeKind.REMPLACE_VERSION]
    fiche = lire(classer(_chemin(nom)), raw)
    assert fiche["aretes"] == len(liens)
    versions = [e for e in edges if e.kind is EdgeKind.REMPLACE_VERSION]
    assert max(fiche["nv"] - 1, 0) >= len(versions)


def test_fiche_d_une_redaction_mort_nee():
    fiche = lire(classer(_chemin("LEGIARTI000048590801.xml")), (LEGI / "LEGIARTI000048590801.xml").read_bytes())
    assert fiche["etat"] == "MODIFIE_MORT_NE" and fiche["partie"] == "L"
    assert fiche["nv"] == 7
    assert fiche["chron"] == 6903985                     # LEGIARTI000006903985, la plus ancienne
    assert "nota_eev" in fiche["m"]                      # « ces dispositions entrent en vigueur le… »
    assert fiche["vers_codes"]["LEGITEXT000006071191|CITATION|source"] == 1   # code de l'éducation, cité
    assert fiche["vers_codes"][f"{CDT}|CITATION|cible"] >= 6        # citée par d'autres articles du code


def test_cle_de_chronique():
    assert cle_chronique("LEGIARTI000000000009", ["LEGIARTI000000000005", "LEGIARTI000000000007"]) == 5
    assert cle_chronique("LEGIARTI000000000009", []) == 9
    assert cle_chronique("JORFARTI000000000009", []) == "JORFARTI000000000009"


def test_marqueurs_lexicaux():
    m = marqueurs_article(
        "Le présent article est applicable en Nouvelle-Calédonie dans sa rédaction résultant de "
        "la loi n° 2020-1 du 1er janvier 2020. Un décret en Conseil d'Etat fixe les modalités.",
        "Ces dispositions entrent en vigueur à une date fixée par décret.",
        ["Chapitre IV : Dispositions particulières aux départements de la Moselle, du Bas-Rhin et du Haut-Rhin"],
    )
    assert {"texte_om", "texte_applicable_om", "texte_lifou", "texte_renvoi_decret",
            "nota", "nota_eev", "nota_decret", "nota_date_decret", "tm_am"} <= m
    assert "texte_am" not in m and "nota_transitoire" not in m
    assert marqueurs_article(None, None, []) == set()


# -- rejeu : instantané, puis deltas -------------------------------------------

@pytest.fixture
def miroir(tmp_path):
    mirror = Mirror(tmp_path / "data")
    glob_ = _archive("Freemium_legi_global_20261108-140000.tar.gz", "20261108-140000", "global")
    noms = sorted(p.name for p in LEGI.glob("*.xml"))
    membres = {_chemin(n): (LEGI / n).read_bytes() for n in noms}
    membres[_chemin("LEGIARTI000035652562.xml", TNC_DIR)] = (LEGI / "LEGIARTI000035652562.xml").read_bytes()
    _tar(mirror.local_path(glob_), membres)
    # Le delta remplace une rédaction (abrogée depuis), supprime un fichier et
    # le répertoire du texte non codifié.
    delta = _archive("LEGI_20261201-220211.tar.gz", "20261201-220211", "delta")
    raw = (LEGI / "LEGIARTI000006900887.xml").read_bytes()
    abroge = raw.replace(b"<ETAT>VIGUEUR</ETAT>", b"<ETAT>ABROGE</ETAT>").replace(
        b"<DATE_FIN>2999-01-01</DATE_FIN>", b"<DATE_FIN>2026-12-01</DATE_FIN>", 1)
    assert abroge != raw
    _tar(mirror.local_path(delta), {
        "20261201-220211/" + _chemin("LEGIARTI000006900887.xml"): abroge,
        "20261201-220211/liste_suppression_legi.dat": (_chemin("LEGIARTI000055170943.xml")[:-4] + "\n").encode(),
        "20261201-220211/liste_suppression_legi_dossier.dat": (TNC_DIR + "\n").encode(),
    })
    return mirror, [glob_, delta]


def test_inventaire_rejoue_les_deltas(miroir):
    mirror, arcs = miroir
    inv = inventorier(mirror, arcs)
    ct = inv["textes"][CDT]
    assert ct["articles"] == len(ARTICLES) - 1             # un supprimé par le delta
    assert ct["sections"] == 1 and ct["versions"] == 1
    assert ct["meta"]["titre_court"] == "Code du travail" and ct["meta"]["nature"] == "CODE"
    etats = inv["detail"][CDT]["etats"]
    assert etats.get("ABROGE", 0) >= 1                     # la rédaction remplacée l'est dans son dernier état
    assert "JORFTEXT000000000001" not in inv["textes"]     # répertoire supprimé
    r = inv["rejeu"]
    assert r["global_remplace_ou_supprime"] == 2 and r["global_dossier_supprime"] == 1
    assert r["suppressions_fichier"] == 1 and r["suppressions_dossier"] == 1
    assert r["touches_agreges"] == 1 and r["touches_supprimes"] == 1
    assert ct["chroniques"] >= 1 and ct["aretes_liens"] > 0 and ct["aretes_contient"] > 0


def test_inventaire_parallele_identique(miroir):
    mirror, arcs = miroir
    seq = inventorier(mirror, arcs)
    par = inventorier(mirror, arcs, travailleurs=2)
    for k in ("textes", "detail", "fichiers", "rejeu", "dates"):
        assert par[k] == seq[k]


def test_inventaire_limite_l_instantane(miroir):
    mirror, arcs = miroir
    inv = inventorier(mirror, arcs, limite=2)
    assert inv["rejeu"]["global_fichiers"] == 2 and inv["limite"] == 2


# -- taille et assemblages ---------------------------------------------------------

def test_modele_rend_la_taille_du_code_du_travail_en_base():
    """Calibrage du 2026-12-06 appliqué aux nombres du Code du travail en base (§2.7 de `docs/02`)."""
    o = ModeleTaille().octets(articles=42_326, octets_texte=33_260_875, sections=10_631, textes=1,
                              aretes=433_083)
    assert 0.29e9 < o < 0.31e9


def test_calibrer_en_lecture_seule(tmp_path):
    db = tmp_path / "b.sqlite"
    s = Store(db)
    p = LegiParser(_prov, textes=[CDT])
    for n in sorted(x.name for x in LEGI.glob("*.xml")):
        nodes, edges = p.parse(_chemin(n), (LEGI / n).read_bytes())
        s.upsert_nodes(nodes, archive="t.tar.gz")
        s.upsert_edges(edges)
    s.close()
    avant = db.stat().st_mtime_ns
    c = calibrer(db)
    assert db.stat().st_mtime_ns == avant
    m = c["modele"]
    assert m["surcout_nodes"] > 1 and m["article_hors_texte"] > 0 and m["par_arete"] > 0
    assert c["noeuds"] == len(ARTICLES) + 2                # articles, une section, le texte


def test_nota_lu_dans_l_instantane(miroir):
    mirror, arcs = miroir
    r = notas(mirror, [CDT], archive=arcs[0])
    ct = r["textes"][CDT]
    assert ct["redactions"] == len(ARTICLES)               # l'instantané seul : le delta n'est pas rejoué
    assert ct["nota"] >= 1 and ct["motifs"]["entree_en_vigueur"] >= 1
    ex = ct["exemples"]["entree_en_vigueur"]
    assert any(e["article"] == "LEGIARTI000048590801" and "vigueur" in e["extrait"] for e in ex)


def test_kali_vers_codes_rejoue_et_compte_par_code(tmp_path):
    mirror = Mirror(tmp_path / "data")
    kali = Path(__file__).parent / "fixtures" / "renvois" / "kali"
    a1 = Archive(fond=Fond.KALI, name="KALI_20261108-210452.tar.gz", kind="delta",
                 stamp=datetime(2026, 11, 8, 21, 4, 52), url="file://a1")
    a2 = Archive(fond=Fond.KALI, name="KALI_20261109-210452.tar.gz", kind="delta",
                 stamp=datetime(2026, 11, 9, 21, 4, 52), url="file://a2")
    membres = {f"kali/global/article/KALI/ARTI/x/{p.name}": p.read_bytes() for p in sorted(kali.glob("*.xml"))}
    _tar(mirror.local_path(a1), membres)
    _tar(mirror.local_path(a2), dict(list(membres.items())[:1]))   # republication : comptée une fois
    r = kali_vers_codes(mirror, [a2, a1])
    assert r["articles_kali"] == 3 and r["articles_citant_un_code"] == 3
    assert r["liens"] == {CDT: 13} and r["articles"] == {CDT: 3}


def test_liens_spec_appli_et_annotations(tmp_path):
    mirror = Mirror(tmp_path / "data")
    arc = _archive("Freemium_legi_global_20261108-140000.tar.gz", "20261108-140000", "global")
    raw = (LEGI / "LEGIARTI000006900887.xml").read_bytes().replace(
        b"</LIENS>",
        b'<LIEN cidtexte="JORFTEXT000000756730" id="JORFTEXT000000756730" naturetexte="ORDONNANCE" '
        b'sens="source" typelien="SPEC_APPLI">Ordonnance 98-774 1998-09-02 art. 15 '
        b"*champ d'application territoriale - TOM - Mayotte*</LIEN>"
        b'<LIEN sens="source" typelien="SPEC_APPLI">Code de l\'urbanisme L322-9-1</LIEN></LIENS>')
    assert raw.count(b"SPEC_APPLI") == 2
    _tar(mirror.local_path(arc), {_chemin("LEGIARTI000006900887.xml"): raw})
    r = liens_du_type(mirror, archive=arc)
    assert r["liens"] == {"code": 2} and r["fichiers"] == {"code": 1}
    a = r["annotation"]
    assert a["presente"] == 1 and a["absente"] == 1
    assert a["territorial"] == 1 and a["outre_mer"] == 1 and a["champ_d_application"] == 1


def test_assemblage_fermeture_des_citations():
    def code(titre, articles, vers):
        return ({"code": True, "sous_categorie": "code_en_vigueur", "articles": articles, "sections": 0,
                 "octets_texte": 0, "en_vigueur": 0, "chroniques": 0, "chroniques_multi": 0,
                 "aretes_liens": 0, "aretes_contient": 0, "aretes_version": 0, "versions": 1,
                 "meta": {"titre_court": titre}}, {"vers_codes": vers})
    a, da = code("A", 10, {"B|CITATION|source": 3, "C|CITATION|source": 1, "B|MODIFIE|source": 5,
                           "C|CITATION|cible": 7})
    b, db = code("B", 5, {})
    c, dc = code("C", 1, {})
    inv = {"textes": {"A": a, "B": b, "C": c}, "detail": {"A": da, "B": db, "C": dc}}
    r = assemblages(inv, definitions={"ab": ("A", "B"), "x": ("A", "Z")})
    assert r["ab"]["articles"] == 15 and r["ab"]["fermeture_pct"] == 75.0
    assert r["x"]["titres_introuvables"] == ["Z"] and r["x"]["fermeture_pct"] == 0.0
