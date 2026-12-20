"""DATA-13 : le NOTA des rédactions LEGI, en base avec sa provenance, et sa grammaire.

Fixtures réelles figées, déjà au dépôt, tirées telles quelles des archives
DILA (voir `test_articulation.py`, `test_legi_social.py`, `test_parser_legi.py`) :

* `fixtures/articulation/legi/` : toutes les rédactions de L. 2253-1 à
  L. 2253-3 et de L. 132-23 ; six portent un NOTA, celles que
  `articulation.NOTA_RELEVES` recopiait en dur ;
* `fixtures/legi/` : L. 6122-1 (« entrent en vigueur le 1er janvier 2024 »),
  L. 7233-4 (« s'appliquent aux cotisations… dues pour les périodes courant à
  compter du… »), L. 5132-18 ;
* `fixtures/legi_social/` : L. 912-1 CSS (décision du Conseil
  constitutionnel ; « accords conclus à compter du 1er janvier 2014 »),
  L. 232-7 et L. 245-12 CASF ;
* `fixtures/renvois/legi/` : D. 2231-2 (« conventions et accords conclus à
  compter du 1er septembre 2017 »).

Le chemin d'archive, qui porte le périmètre, est reconstitué ici.
"""
import hashlib
import io
import sqlite3
import tarfile
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path

import pytest

from juris.corpus.dila import Archive, Mirror
from juris.cookbook.declaration import COOKBOOKS_ROOT, Mesures, load
from juris.cookbook.run import build
from juris.cookbook.stages.stage1_legi import LegiParser, lire_nota
from juris.cookbook.store import Store
from juris.query import nota as nt
from juris.query.nota import Forme, lire, nota_de
from juris.schemas.common import Fond, Provenance

FIXTURES = Path(__file__).parent / "fixtures"
CDT, CSS, CASF = "LEGITEXT000006072050", "LEGITEXT000006073189", "LEGITEXT000006074069"
RACINE = "legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/07"
DIRS = {CDT: f"{RACINE}/20/{CDT}", CSS: f"{RACINE}/31/{CSS}", CASF: f"{RACINE}/40/{CASF}"}

#: Les rédactions dont `articulation.NOTA_RELEVES` recopiait le NOTA (DATA-11).
RELEVES = {
    "legi_arti:LEGIARTI000035627424": "L2253-2", "legi_arti:LEGIARTI000036262246": "L2253-2",
    "legi_arti:LEGIARTI000036761762": "L2253-2", "legi_arti:LEGIARTI000035627416": "L2253-3",
    "legi_arti:LEGIARTI000036262236": "L2253-3", "legi_arti:LEGIARTI000006646417": "L132-23",
}


def _xml(rel: str) -> ET.Element:
    return ET.fromstring((FIXTURES / rel).read_bytes())


def _nota(rel: str) -> str:
    return lire_nota(_xml(rel))


# -- étage 1 : le NOTA lu sur la rédaction ---------------------------------------


def _prov(path, raw):
    return Provenance(fond=Fond.LEGI, archive="t.tar.gz", path_in_archive=path,
                      sha256=hashlib.sha256(raw).hexdigest())


def test_etage1_garde_le_nota_normalise_sur_la_redaction():
    p = LegiParser(_prov, textes=[CDT])
    raw = (FIXTURES / "articulation/legi/LEGIARTI000035627416.xml").read_bytes()
    chemin = f"{DIRS[CDT]}/article/LEGI/ARTI/00/00/00/00/00/LEGIARTI000035627416.xml"
    (n,), _ = p.parse(chemin, raw)
    assert n.nota.startswith("Conformément au IV de l'article 16 de l'ordonnance n° 2017-1385")
    assert n.nota.endswith("à compter du 1er janvier 2018.")
    # Même fichier, même provenance : le NOTA n'a pas de provenance à part.
    assert n.provenance.sha256 == hashlib.sha256(raw).hexdigest()
    # Le texte de l'article ne contient pas le NOTA.
    assert "ordonnance n° 2017-1385" not in (n.text or "")


def test_nota_vide_lu_comme_vide_et_subdivision_non_lue():
    # L. 2253-1 (2017) : un NOTA fait de <br/> et d'un paragraphe vide.
    assert _nota("articulation/legi/LEGIARTI000035627428.xml") == ""
    assert _nota("legi/LEGITEXT000006072050_version.xml") == ""
    p = LegiParser(_prov, textes=[CDT])
    raw = (FIXTURES / "legi/LEGISCTA000006160702.xml").read_bytes()
    (s,), _ = p.parse(f"{DIRS[CDT]}/section_ta/LEGI/SCTA/00/00/00/00/00/x.xml", raw)
    assert s.nota is None


# -- grammaire, sur les NOTA réels --------------------------------------------------


def _formes(rel: str):
    return [(f.forme.value, f.date, f.borne) for f in lire(_nota(rel))]


def test_l2253_3_date_d_application_hors_du_texte():
    (f,) = lire(_nota("articulation/legi/LEGIARTI000035627416.xml"))
    assert (f.forme, f.date, f.borne) == (Forme.DATE, date(2018, 1, 1), "debut")
    assert f.source == "IV de l'article 16 de l'ordonnance n° 2017-1385 du 22 septembre 2017"
    # La date du texte source n'est pas une date d'application.
    assert date(2017, 9, 22) not in {x.date for x in lire(_nota(
        "articulation/legi/LEGIARTI000035627416.xml"))}


def test_l2253_2_maintien_borne_par_l_avenant():
    fl = lire(_nota("articulation/legi/LEGIARTI000035627424.xml"))
    assert [(f.forme, f.date, f.borne) for f in fl] == [
        (Forme.MAINTIEN, date(2019, 1, 1), "fin")] * 2


def test_l132_23_decret_borne_puis_date_de_la_loi():
    fl = lire(_nota("articulation/legi/LEGIARTI000006646417.xml"))
    assert [(f.forme, f.date, f.borne) for f in fl] == [
        (Forme.DECRET, date(2008, 3, 1), "au_plus_tard"),
        (Forme.DATE, date(2008, 5, 1), "debut")]       # « mai » : un mois de trois lettres
    assert fl[0].source == "Ordonnance 2007-329 2007-03-12 art. 14"
    assert fl[1].source == "La loi n° 2008-67 du 21 janvier 2008 dans son article 2 X"
    # L'empan désigne la phrase lue, dans le NOTA.
    texte = _nota("articulation/legi/LEGIARTI000006646417.xml")
    assert texte[fl[1].debut:fl[1].fin].strip() == fl[1].extrait
    assert fl[1].extrait.endswith("au 1er mai 2008.")


@pytest.mark.parametrize("rel, attendu", [
    ("legi/LEGIARTI000048590801.xml", [("date", date(2024, 1, 1), "debut")]),
    ("legi/LEGIARTI000037075008.xml", [("faits", date(2018, 9, 1), "debut")]),
    ("legi_social/css/LEGIARTI000028392662.xml", [("faits", date(2014, 1, 1), "debut")]),
    ("legi_social/casf/LEGIARTI000041394848.xml", [("faits", date(2019, 1, 1), "debut")]),
    ("renvois/legi/LEGIARTI000036920600.xml", [("faits", date(2017, 9, 1), "debut")]),
    # Décision du Conseil constitutionnel : à compter de sa publication.
    ("legi_social/css/LEGIARTI000006745473.xml", [("publication", None, None)]),
    # « postérieurement à la publication de ladite ordonnance »
    ("articulation/legi/LEGIARTI000035639131.xml", [("publication", None, None)]),
    # « dans leur rédaction antérieure à la publication de la présente loi restent en vigueur »
    ("articulation/legi/LEGIARTI000019356909.xml", [("maintien", None, None),
                                                   ("publication", None, None)]),
    ("legi_social/casf/LEGIARTI000006796974.xml", [("maintien", None, None),
                                                   ("publication", None, None)]),
    ("articulation/legi/LEGIARTI000031087454.xml", [("faits", None, None)]),   # contrats en cours
    # Une dérogation sans date, une note de renvoi pénal : rien à lire.
    ("articulation/legi/LEGIARTI000031086913.xml", []),
    ("renvois/legi/LEGIARTI000018514355.xml", []),
])
def test_formes_lues_sur_des_nota_reels(rel, attendu):
    assert _formes(rel) == attendu


def test_objet_des_faits_tel_qu_ecrit():
    (f,) = lire(_nota("legi_social/css/LEGIARTI000028392662.xml"))
    assert f.objet == "accords conclus"
    (f,) = lire(_nota("legi/LEGIARTI000037075008.xml"))
    assert f.objet == "cotisations et contributions dues pour les périodes courant"


def test_formes_synthetiques():
    # Plafond d'un décret, année seule, événement, renvoi.
    (f,) = lire("Ces dispositions entrent en vigueur à une date fixée par décret et au plus "
                "tard le 30 juin 2022.")
    assert (f.forme, f.date, f.borne) == (Forme.DECRET, date(2022, 6, 30), "au_plus_tard")
    (f,) = lire("Les présentes dispositions s'appliquent à compter de l'imposition des revenus "
                "de l'année 2006.")
    assert (f.forme, f.date, f.annee) == (Forme.FAITS, None, 2006)
    (f,) = lire("Ces dispositions entrent en vigueur à la rentrée scolaire 2020.")
    assert f.forme is Forme.EVENEMENT
    (f,) = lire("Se reporter aux conditions d'application prévues à l'article 2 du décret.")
    assert f.forme is Forme.RENVOI
    assert lire("Loi n° 2008-67 du 21 janvier 2008.") == []
    assert lire(None) == [] and lire("") == []


# DATA-23 : « au plus tard » entre virgules, ou avant « du », est un plafond, pas un
# début. Phrases réelles de NOTA en base (identifiant de la rédaction en commentaire).
_PLAFONDS = [
    # L. 8221-6 C. trav., LEGIARTI000029109243 : « et, au plus tard, le », avec un décret.
    ("Conformément au 27 VI de la loi n° 2014-626 du 18 juin 2014, les présentes dispositions "
     "entrent en vigueur à une date fixée par décret et, au plus tard, le 19 décembre 2014.",
     [(Forme.DECRET, date(2014, 12, 19), "au_plus_tard")]),
    # LEGIARTI000018519055 : entre parenthèses, « (au plus tard, au… ».
    ("conformément à l'article 22 II du décret n° 2015-918 du 27 juillet 2015, les articles "
     "R. 742-1 à R. 742-6 du code du travail sont abrogés à la date d'installation de la "
     "Commission nationale de la négociation collective maritime si celle-ci intervient avant "
     "la date mentionnée au I, ou, à défaut, à compter de l'entrée en vigueur du présent décret "
     "(au plus tard, au 1er octobre 2015).",
     [(Forme.DATE, date(2015, 10, 1), "au_plus_tard")]),
    # L. 133-6-7-2 CSS, LEGIARTI000029109125 : « et, au plus tard, à compter du », des faits.
    ("Conformément à la loi n° 2014-626 du 18 juin 2014, article 26, les dispositions du 1° "
     "du III et le V de l'article L. 133-6-7-2, s'appliquent aux cotisations et aux "
     "contributions de sécurité sociale dues au titre des périodes courant à compter d'une "
     "date fixée par décret et, au plus tard, à compter du 1er janvier 2016.",
     [(Forme.DECRET, date(2016, 1, 1), "au_plus_tard")]),
    # LEGIARTI000048685879 : sans virgule, « et au plus tard du ».
    ("Conformément au IV de l'article 64 de la loi n° 2023-1250 du 26 décembre 2023, ces "
     "dispositions sont applicables aux arrêts de travail prescrits à compter d'une date "
     "prévue par décret, et au plus tard du 1er juillet 2024.",
     [(Forme.DECRET, date(2024, 7, 1), "au_plus_tard")]),
    # LEGIARTI000024679209 : virgule après « tard » seulement ; le début lu reste.
    ("Conformément à l'article 16 II du décret n° 2011-1302 du 14 octobre 2011, ces "
     "dispositions entrent en vigueur le 1er octobre 2011, y compris pour les procédures en "
     "cours à cette date, à l'exception de celles portant sur des créances étrangères à "
     "l'impôt et au domaine recouvrées comme en matière d'impôts directs pour lesquelles la "
     "date d'entrée en vigueur est fixée conformément au J du I de l'article 55 de la loi "
     "n° 2010-1658 du 29 décembre 2010 de finances rectificative pour 2010, c'est-à-dire par "
     "décret, et au plus tard, le 31 décembre 2012.",
     [(Forme.DATE, date(2011, 10, 1), "debut"), (Forme.DATE, date(2012, 12, 31), "au_plus_tard")]),
    # LEGIARTI000051217560 : « ou, au plus tard, jusqu'au », comme sans virgule.
    ("Il appartient aux juridictions saisies de surseoir à statuer jusqu'à l'entrée en vigueur "
     "de la nouvelle loi ou, au plus tard, jusqu'au 31 octobre 2027 dans les procédures en "
     "cours ou à venir dont l'issue dépend de l'application des dispositions déclarées "
     "inconstitutionnelles.",
     [(Forme.DATE, date(2027, 10, 31), "au_plus_tard")]),
]


@pytest.mark.parametrize("texte, attendu", _PLAFONDS)
def test_au_plus_tard_entre_virgules_est_un_plafond(texte, attendu):
    fl = lire(texte)
    assert [(f.forme, f.date, f.borne) for f in fl] == attendu
    # Un plafond n'est pas une date d'application : seule la date de début compte.
    debuts = [d for (_, d, b) in attendu if b == "debut"]
    assert nt._synthese(fl) == (debuts[0] if len(debuts) == 1 else None, debuts)


def test_date_avant_au_plus_tard_inchangee():
    # LEGIARTI000049865137 : la date précède « au plus tard, » ; c'est la fin d'un maintien.
    (f,) = lire("II. - Les candidats engagés, à la date d'entrée en vigueur du présent décret, "
                "dans une formation préparant au diplôme d'Etat de technicien de l'intervention "
                "sociale et familiale dans les conditions prévues aux articles D. 451-81 à "
                "D. 451-87 du code de l'action sociale et des familles dans leur rédaction "
                "antérieure à l'entrée en vigueur du présent décret, demeurent soumis jusqu'au "
                "31 juillet 2025 au plus tard, aux modalités de certification du diplôme préparé.")
    assert (f.forme, f.date, f.borne) == (Forme.MAINTIEN, date(2025, 7, 31), "fin")


# -- lecture en base ---------------------------------------------------------------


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


def _membres(code: str, fichiers) -> dict[str, bytes]:
    out = {}
    for p in fichiers:
        if p.name.startswith("LEGITEXT"):
            out[f"{DIRS[code]}/texte/version/{code}.xml"] = p.read_bytes()
        else:
            out[f"{DIRS[code]}/article/LEGI/ARTI/00/00/00/00/00/{p.name}"] = p.read_bytes()
    return out


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    """LEGI (articulation, Code du travail de `legi/`, sécurité sociale, action
    sociale), puis un article KALI."""
    tmp = tmp_path_factory.mktemp("nota")
    mirror = Mirror(tmp / "data")
    legi = _archive(Fond.LEGI, "LEGI_20261108-210452.tar.gz", "20261108-210452")
    ct = sorted((FIXTURES / "articulation" / "legi").glob("*.xml")) + [
        p for p in sorted((FIXTURES / "legi").glob("LEGIARTI*.xml"))] + [
        FIXTURES / "legi" / f"{CDT}_version.xml"]
    m = _membres(CDT, ct)
    m |= _membres(CSS, [FIXTURES / "legi_social" / f"{CSS}_version.xml"]
                  + sorted((FIXTURES / "legi_social" / "css").glob("*.xml")))
    m |= _membres(CASF, [FIXTURES / "legi_social" / f"{CASF}_version.xml"]
                  + sorted((FIXTURES / "legi_social" / "casf").glob("*.xml")))
    _tar(mirror.local_path(legi), m)
    kali = _archive(Fond.KALI, "KALI_20261130-213442.tar.gz", "20261130-213442")
    _tar(mirror.local_path(kali), {
        "kali/global/article/KALI/ARTI/x/article.xml": (FIXTURES / "article.xml").read_bytes()})
    db = tmp / "nota.sqlite"
    out = build(fond=Fond.LEGI, db_path=db, mirror=mirror, archives=[legi], verbose=False)
    build(fond=Fond.KALI, db_path=db, mirror=mirror, archives=[kali], verbose=False)
    return db, mirror, legi, m, out


def _ro(db: Path) -> sqlite3.Connection:
    return sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)


def test_nota_de_rend_le_nota_et_sa_provenance(base):
    db, _, _, membres, _ = base
    con = _ro(db)
    # L. 2253-3, rédaction en vigueur depuis le 22 décembre 2017 : appliquée aux
    # clauses de branche le 1er janvier 2018 (art. 16 IV de l'ordonnance 2017-1385).
    n = nota_de(con, "legi_arti:LEGIARTI000036262236")
    assert (n.statut, n.num, n.code) == ("lu", "L2253-3", CDT)
    assert (n.en_vigueur_du, n.en_vigueur_au, n.date_application) == (
        date(2017, 12, 22), None, date(2018, 1, 1))
    assert (n.rapport_a_la_vigueur, n.application_differee) == ("differee", True)
    # La première rédaction (24 septembre – 22 décembre 2017) a pris fin avant.
    n = nota_de(con, "legi_arti:LEGIARTI000035627416")
    assert (n.en_vigueur_au, n.rapport_a_la_vigueur, n.application_differee) == (
        date(2017, 12, 22), "apres_la_fin", False)
    assert n.element == "NOTA/CONTENU"
    # Provenance : l'octet exact du fichier qui porte le NOTA.
    chemin = n.provenance.path_in_archive
    assert n.provenance.archive == "LEGI_20261108-210452.tar.gz"
    assert n.provenance.sha256 == hashlib.sha256(membres[chemin]).hexdigest()
    # L. 132-23 : un plafond de décret et une date de loi, une seule date de début.
    n = nota_de(con, "legi_arti:LEGIARTI000006646417")
    assert (n.date_application, n.dates_de_debut) == (date(2008, 5, 1), [date(2008, 5, 1)])
    # Ancien code : la date lue est celle du nouveau, qui clôt la rédaction.
    assert (n.rapport_a_la_vigueur, n.application_differee) == ("fin_de_vigueur", False)
    con.close()


def test_nota_de_remplace_les_nota_releves_a_la_main(base):
    """Les six rédactions que DATA-11 recopiait en dur ont leur NOTA en base ; les
    autres rédactions de L. 2253-1 à 3 et de L. 132-23 n'en ont pas."""
    db = base[0]
    con = _ro(db)
    rows = con.execute(
        "SELECT node_id, num, nota FROM nodes WHERE fond = 'legi' AND kind = 'article' "
        "AND num IN ('L2253-1', 'L2253-2', 'L2253-3', 'L132-23')").fetchall()
    assert len(rows) == 14
    avec = {nid: num for nid, num, nota in rows if nota}
    assert avec == RELEVES
    assert all(nota == "" for nid, _, nota in rows if nid not in RELEVES)
    for nid in RELEVES:
        assert nota_de(con, nid).statut == "lu"
    assert nota_de(con, "legi_arti:LEGIARTI000035627428").statut == "sans_nota"
    # L. 2253-2 : le maintien jusqu'à l'avenant, pas de date de début.
    n = nota_de(con, "legi_arti:LEGIARTI000036761762")
    assert n.date_application is None and n.formes[0].forme is Forme.MAINTIEN
    con.close()


def test_statuts_non_lu_et_absent(base):
    db = base[0]
    con = _ro(db)
    kali = con.execute("SELECT node_id FROM nodes WHERE fond = 'kali' AND kind = 'article'"
                       ).fetchone()[0]
    assert nota_de(con, kali).statut == "non_lu"
    assert nota_de(con, "legi_arti:INCONNU").statut == "absent"
    con.close()


def test_base_anterieure_lue_sans_etre_modifiee(tmp_path):
    """Une base sans colonne `nota` (LEGI rejoué avant DATA-13) : `nota_de` dit
    `non_lu`, la mesure le rapporte ; ni la lecture, ni la mesure, ni l'ouverture
    en écriture ne créent la colonne : la première écriture de nœuds le fait."""
    db = tmp_path / "ancienne.sqlite"
    s = Store(db)              # schéma courant : `nota` n'y est pas (première écriture)
    s.db.execute("INSERT INTO nodes(node_id, fond, kind, num, code, state, valid_start, "
                 "first_seen, last_seen, provenance) VALUES ('legi_arti:A', 'legi', 'article', "
                 "'L1', ?, 'VIGUEUR', '2017-09-24', 'x', 'x', '{}')", (CDT,))
    s.db.commit()
    s.close()

    def colonnes():
        con = sqlite3.connect(db)
        try:
            return {r[1] for r in con.execute("PRAGMA table_info(nodes)")}
        finally:
            con.close()

    con = _ro(db)
    assert nota_de(con, "legi_arti:A").statut == "non_lu"
    assert "erreur" in nt.mesure(con)
    val, det = Mesures(con, Fond.LEGI).nota_lu_pct()
    assert (val, det["colonne_absente"]) == (0.0, True)
    con.close()
    s = Store(db)
    s.close()
    assert "nota" not in colonnes()
    # Première écriture de nœuds : la colonne vient, vide pour ce qui n'a pas été relu.
    p = LegiParser(_prov, textes=[CDT])
    raw = (FIXTURES / "legi/LEGIARTI000048590801.xml").read_bytes()
    (n,), _ = p.parse(f"{DIRS[CDT]}/article/LEGI/ARTI/00/00/00/00/00/x.xml", raw)
    s = Store(db)
    s.upsert_nodes([n], archive="LEGI_20261108-210452.tar.gz")
    s.close()
    assert "nota" in colonnes()
    con = _ro(db)
    assert nota_de(con, "legi_arti:A").statut == "non_lu"
    assert nota_de(con, n.node_id).date_application == date(2024, 1, 1)
    val, det = Mesures(con, Fond.LEGI).nota_lu_pct()
    assert (val, det["non_lus"]) == (50.0, 1)
    con.close()


def test_rejeu_force_remplit_le_nota_sans_journal_ni_changement(base, tmp_path):
    """Une base où le NOTA n'a pas été lu (colonne vidée) : `--force` le remplit,
    sans ligne de journal ; le rejeu suivant n'écrit rien."""
    db0, mirror, legi, _, _ = base
    db = tmp_path / "copie.sqlite"
    src = sqlite3.connect(db0)
    dst = sqlite3.connect(db)
    src.backup(dst)
    src.close()
    dst.execute("UPDATE nodes SET nota = NULL")
    dst.commit()
    avant = dst.execute("SELECT COUNT(*) FROM changelog").fetchone()[0]
    dst.close()
    social = load(COOKBOOKS_ROOT / "legi_social_v1" / "legi_social_v1.toml")
    g = {r.metrique: r for r in social.evaluate(sqlite3.connect(db))}["nota_lu_pct"]
    assert g.tenu is False and g.mesure == 0.0
    out = build(fond=Fond.LEGI, db_path=db, mirror=mirror, archives=[legi], force=True,
                verbose=False)
    assert out["created"] == out["text_changed"] == out["meta_changed"] == 0
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM changelog").fetchone()[0] == avant
    assert con.execute("SELECT COUNT(*) FROM nodes WHERE fond = 'legi' AND kind = 'article' "
                       "AND nota IS NULL").fetchone()[0] == 0
    con.close()
    g = next(x for x in out["seuils"] if x["metrique"] == "nota_lu_pct"
             and x["declaration"] == "legi_social_v1")
    assert (g["mesure"], g["tenu"]) == (100.0, True)
    again = build(fond=Fond.LEGI, db_path=db, mirror=mirror, archives=[legi], verbose=False)
    assert again["archives"] == 0 and again["files"] == 0


def test_mesure_couverture_et_causes(base):
    db = base[0]
    con = _ro(db)
    m = nt.mesure(con, at=date(2026, 12, 7))
    ct = m[CDT]
    assert ct["non_lus"] == 0
    assert ct["avec_nota"] == ct["couverts"] + sum(ct["echecs_par_cause"].values())
    # L. 4161-1 (dérogation), L. 2253-1… : des NOTA sans forme, classés.
    assert ct["couverts"] < ct["avec_nota"]
    assert ct["couverture_pct"] == round(100 * ct["couverts"] / ct["avec_nota"], 2)
    assert m[CSS]["par_forme"]["faits"] >= 1 and m[CSS]["par_forme"]["publication"] >= 1
    ech = nt.echantillon(con, 5)
    assert ech and all(e["date"] for e in ech)
    con.close()


def test_rapport_a_la_vigueur():
    d = date
    assert nt.rapport(d(2018, 1, 1), d(2017, 12, 22), None) == "differee"
    assert nt.rapport(d(2018, 1, 1), d(2018, 1, 1), None) == "meme_jour"
    assert nt.rapport(d(2008, 5, 1), d(2004, 5, 5), d(2008, 5, 1)) == "fin_de_vigueur"
    assert nt.rapport(d(2018, 1, 1), d(2017, 9, 24), d(2017, 12, 22)) == "apres_la_fin"
    assert nt.rapport(d(2019, 1, 1), d(2029, 3, 1), None) == "anterieure"
    assert nt.rapport(None, d(2017, 1, 1), None) is None


def test_cause_d_un_echec():
    assert nt.cause("Code de l'action sociale et des familles L542-4 : les dispositions du "
                    "présent article sont applicables à Mayotte.") == "territoire"
    assert nt.cause("Selon la réserve énoncée par le Conseil constitutionnel dans sa décision "
                    "n° 2019-816 QPC du 29 novembre 2019") == "juridiction"
    assert nt.cause("Code du travail R. 365-1 : sanction pénale. *") == "editoriale"
    assert nt.cause("Code de la sécurité sociale D712-8 : champ d'application.") == "champ"
    assert nt.cause(".") == "sans_contenu"
    assert nt.cause("Décret 92-332 du 31 mars 1992 art. 5 : les dispositions du présent article "
                    "ne sont pas applicables aux opérations antérieures au 1er janvier 1993.") == "exclusion"
