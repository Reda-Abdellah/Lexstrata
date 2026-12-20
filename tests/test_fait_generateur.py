"""Le fait générateur (DATA-16) : relation fait-date du NOTA fiscal, règle de sélection, requête.

Fixtures réelles figées, `fixtures/fait_generateur/` : toutes les rédactions de
cinq articles du code général des impôts, telles que le miroir LEGI les publie
(instantané du 2026-11-08 et deltas jusqu'au 2026-12-05, dernier état de chaque
fichier, chemin d'archive dans `chemins.json`) — 72 D ter (exercices ouverts,
puis clos, puis ouverts), 1387 A (abrogé à compter des impositions de 2010,
recréé pour 2015, NOTA recopié), 1609 nonies G (cessions, NOTA recopié trois
fois, exception sur la promesse de vente), 210 F (régime temporaire, cessions
« entre le … et le … »), 223 VK (exercices ouverts puis clos, date relative à
la publication) — et le `texte/version` du CGI. Les NOTA cités en clair dans
les tests de grammaire sont copiés de rédactions réelles (identifiant en
commentaire).

Ce que ces tests figent : la grammaire de la relation (borne, effet, portée),
la règle de sélection cas par cas (§2.9 bis de `docs/02`), le paramètre
`fait_generateur` de `pit`, `Lecture`, la ligne de commande et l'outil MCP, et
des réponses **identiques à l'octet** sans lui (`fixtures/fait_generateur/
sorties_avant.json`, produites par le code d'avant DATA-16).
"""
import json
import re
import subprocess
import sys
import tarfile
import io
from datetime import date, datetime
from pathlib import Path

import pytest

from juris.cookbook.declaration import COOKBOOKS_ROOT, load
from juris.cookbook.run import build
from juris.corpus.dila import Archive, Mirror
from juris.query import fait_generateur as fg
from juris.query.fait_generateur import FaitGenerateur, RedactionChronique, relations, selectionner
from juris.query.lecture import Lecture
from juris.query.pit import PointInTime
from juris.query.sorties import VERSION_SORTIES, VERSION_SORTIES_FAIT_GENERATEUR, ReponseNorme
from juris.schemas.common import Fond
from juris.serve.outils import ArgsNorme, Service

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).parent / "fixtures" / "fait_generateur"
CGI = "LEGITEXT000006069577"
D = date.fromisoformat


# -- bases de test -------------------------------------------------------------------


def _tar(path: Path, membres: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tf:
        for name, raw in membres.items():
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))


def construire_base_cgi(dossier: Path) -> Path:
    """Les fixtures CGI rejouées par `build`, comme `test_articulation.py`, avec la
    déclaration LEGI dont le périmètre est réduit au CGI. Une seule archive : chaque XML à
    son chemin d'archive (préfixe de delta retiré)."""
    chemins: dict[str, str] = json.loads((FIX / "chemins.json").read_text("utf-8"))
    membres = {}
    for ident, ou in chemins.items():
        chemin = ou.split("::", 1)[1]
        chemin = re.sub(r"^\d{8}-\d{6}/", "", chemin)
        membres[chemin] = (FIX / f"{ident}.xml").read_bytes()
    mirror = Mirror(dossier / "data")
    arc = Archive(fond=Fond.LEGI, name="LEGI_20261205-220000.tar.gz", kind="delta",
                  stamp=datetime(2026, 12, 5, 22), url="file://cgi")
    _tar(mirror.local_path(arc), membres)
    toml = (COOKBOOKS_ROOT / "legi_social_v1" / "legi_social_v1.toml").read_text("utf-8")
    toml = re.sub(r"textes\s*=\s*\[[^\]]*\]", f'textes = ["{CGI}"]', toml, count=1)
    decl = dossier / "legi_cgi.toml"
    decl.write_text(toml, "utf-8")
    db = dossier / "cgi.sqlite"
    build(cookbook=load(decl), db_path=db, mirror=mirror, archives=[arc], verbose=False)
    return db


def construire_base_serveur(chemin: Path) -> Path:
    """La base de `test_serveur_mcp.py` (KALI et un article LEGI, provenance fixe)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_serveur", Path(__file__).parent / "test_serveur_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m._base(chemin)


def masquer(sortie: str) -> str:
    """La date d'extraction de la provenance (`build` du jour) ne fait pas partie de la réponse
    qu'on compare."""
    return re.sub(r'"extracted_at":\s*"\d{4}-\d{2}-\d{2}"', '"extracted_at":"…"', sortie)


#: Commandes rejouées par le code d'avant DATA-16 (`sorties_avant.json`) et par le code
#: courant, sans fait générateur : les sorties doivent être identiques à l'octet.
COMMANDES_AVANT = [
    ("pit_cle_court", "serveur", ["pit", "--idcc", "9999", "--num", "1", "--at", "2003-01-01",
                                  "--json", "--court"]),
    ("pit_opposable", "serveur", ["pit", "--idcc", "9999", "--at", "2010-01-01",
                                  "--require-extension", "--limit", "50", "--json"]),
    ("pit_tous_fonds", "serveur", ["pit", "--at", "2010-01-01", "--fond", "tous", "--json"]),
    ("pit_texte", "serveur", ["pit", "--idcc", "9999", "--at", "2010-01-01"]),
    ("lire", "serveur", ["lire", "kali_arti:COURANT", "--at", "2010-01-01", "--json"]),
    ("timeline", "serveur", ["timeline", "--idcc", "9999", "--num", "1", "--json"]),
    ("recherche", "serveur", ["recherche", "période d'essai", "--at", "2010-01-01", "--idcc", "9999",
                              "--json", "--court"]),
    ("cgi_pit", "cgi", ["pit", "--code", CGI, "--at", "2015-06-01", "--json"]),
    ("cgi_pit_num_court", "cgi", ["pit", "--code", CGI, "--num", "72 D ter", "--at", "2014-01-01",
                                  "--json", "--court"]),
    ("cgi_pit_texte", "cgi", ["pit", "--code", CGI, "--at", "2024-06-01", "--show-undetermined"]),
    ("cgi_timeline", "cgi", ["timeline", "--code", CGI, "--num", "1387 A", "--json"]),
    ("cgi_lire", "cgi", ["lire", "legi_arti:LEGIARTI000048803786", "--at", "2024-06-01", "--json"]),
]
OUTILS_AVANT = [
    ("mcp_norme_cgi", "cgi", "norme_a_date", {"date": "2025-06-01", "code": CGI, "limite": 50}),
    ("mcp_non_det_cgi", "cgi", "non_determinables", {"date": "2010-06-01", "code": CGI}),
    ("mcp_norme_kali", "serveur", "norme_a_date", {"date": "2010-01-01", "idcc": "9999",
                                                   "opposable_branche": True}),
]


@pytest.fixture(scope="module")
def base_cgi(tmp_path_factory) -> Path:
    return construire_base_cgi(tmp_path_factory.mktemp("fait_generateur"))


@pytest.fixture(scope="module")
def base_serveur(tmp_path_factory) -> Path:
    return construire_base_serveur(tmp_path_factory.mktemp("serveur") / "juris.sqlite")


@pytest.fixture(scope="module")
def lec(base_cgi):
    lecture = Lecture(base_cgi)
    yield lecture
    lecture.close()


def _cli(base: Path, *args: str, racine: Path = ROOT) -> str:
    p = subprocess.run([sys.executable, "scripts/juris.py", "--db", str(base), *args],
                       cwd=racine, capture_output=True, text=True, timeout=120)
    return p.stdout.strip()


# -- le paramètre : forme écrite --------------------------------------------------------


@pytest.mark.parametrize("ecrit, attendu", [
    ("exercice_clos:2021-12-31", ("exercice_clos", D("2021-12-31"), None, None)),
    ("exercice_ouvert:2021-01-01", ("exercice_ouvert", D("2021-01-01"), None, None)),
    ("exercice:2021-01-01/2021-12-31", ("exercice", D("2021-12-31"), None, D("2021-01-01"))),
    ("imposition:2020", ("imposition", None, 2020, None)),
    ("imposition:2020-05-15", ("imposition", D("2020-05-15"), None, None)),
    ("operation:2024-03-01", ("operation", D("2024-03-01"), None, None)),
    ("contrat:2019-06-30", ("contrat", D("2019-06-30"), None, None)),
])
def test_fait_generateur_ecrit(ecrit, attendu):
    f = FaitGenerateur.lire(ecrit)
    assert (f.nature, f.date, f.annee, f.ouverture) == attendu
    assert f.ecrit() == ecrit


@pytest.mark.parametrize("ecrit", [
    "2021-12-31", "cession:2021-12-31", "exercice_clos:2021", "exercice_clos:2021-02-30",
    "imposition:2020-01-01/2020-12-31", "exercice:2021-12-31/2021-01-01", "exercice_clos:",
])
def test_fait_generateur_illisible_est_une_erreur_qui_dit_la_forme(ecrit):
    with pytest.raises(ValueError, match="fait générateur"):
        FaitGenerateur.lire(ecrit)


def test_intervalle_selon_la_nature_de_la_relation():
    ex = FaitGenerateur.lire("exercice:2021-01-01/2021-12-31")
    assert ex.intervalle("exercice_clos") == (D("2021-12-31"),) * 2
    assert ex.intervalle("exercice_ouvert") == (D("2021-01-01"),) * 2
    clos = FaitGenerateur.lire("exercice_clos:2021-12-31")
    assert clos.intervalle("exercice_ouvert") is None          # l'ouverture ne se déduit pas
    assert clos.intervalle("imposition") is None
    assert FaitGenerateur.lire("imposition:2020").intervalle("imposition") == (D("2020-01-01"),
                                                                               D("2020-12-31"))


# -- la relation : grammaire ----------------------------------------------------------
#
# NOTA réels (rédaction en commentaire), copiés tels quels.

# 1649 quater B quater, LEGIARTI000042911177 : l'erreur « au plus tard » d'EVAL-04 (§10.3 de 07).
NOTA_AU_PLUS_TARD = (
    "Conformément au V de l’article 166 de la loi n° 2019-1479 du 28 décembre 2019 dans sa rédaction "
    "issue de l'article 80 de la loi n° 2022-1726 du 30 décembre 2022, les dispositions de l'article "
    "1649 quater B quater telles qu'elles résultent du 4° du II dudit article s'appliquent à compter "
    "d'une date fixée par décret, et au plus tard aux impositions dont le fait générateur intervient "
    "à compter du 1er janvier 2025.")
# 1468 bis, LEGIARTI000053545884 : le « sens perdu » d'EVAL-04, et un autre article.
NOTA_NE_S_APPLIQUE_PAS = (
    "Conformément au A du V de l'article 106 de la loi n° 2026-103 du 19 février 2026 de finances "
    "pour 2026, le I de l'article 1518 ter du code général des impôts ne s'applique pas à "
    "l'établissement des bases d'imposition de l'année 2027.")
# 1586 nonies, LEGIARTI000042159984
NOTA_ANNEES = ("Conformément au II de l’article 110 de la loi n° 2019-1479 du 29 décembre 2019, ces "
               "dispositions s'appliquent aux impositions établies au titre des années 2020 à 2023.")
# 1586 quater, LEGIARTI000048860944 (second paragraphe)
NOTA_DEUX_ANNEES = ("Conformément au A du VI de l'article 62 de la LOI n° 2025-127 du 14 février 2025 "
                    "de finances pour 2025, ces dispositions s'appliquent aux impositions dues au titre "
                    "de 2026 et de 2027.")
# 238 quaterdecies, LEGIARTI000006304103
NOTA_ENTRE_SANS_ANNEE = ("Nota : Loi 2004-1485 2004-12-30 art. 52 II : Ces dispositions s'appliquent "
                         "aux cessions intervenues entre le 1er janvier et le 31 décembre 2005.")
# 125 C, LEGIARTI000023377910 (deux premiers éléments)
NOTA_LISTE = (
    "Loi n° 2010-1657 du 29 décembre 2010, article 6 VII : Le présent article est applicable :\n"
    "a) A compter de l'imposition des revenus de l'année 2010 pour la majoration de taux mentionnée "
    "au I ;\nb) Aux revenus perçus ainsi qu'aux gains et profits réalisés à compter du 1er janvier "
    "2011 et aux plus-values réalisées au titre des cessions intervenues à compter du 1er janvier "
    "2011 pour la majoration du taux de 18 % prévue au II ;")
# 279, LEGIARTI000026978741 (premier paragraphe)
NOTA_DATE_FIXEE = (
    "(1) Loi n° 2012-1510 du 29 décembre 2012 de finances rectificative pour 2012, article 63 II : les "
    "dispositions du b sexies seront abrogées pour les opérations dont le fait générateur "
    "interviendra à une date fixée par décret et au plus tard au 31 décembre 2014. Cette date a été "
    "fixée par l'article 1 du décret n° 2013-1006 du 12 novembre 2013 au 1er janvier 2014.")
# 220 X (rédaction de 2007)
NOTA_RENVOI_DECRET = (
    "NOTA : Ces dispositions entrent en vigueur à une date fixée par décret et au plus tard le 1er "
    "janvier 2008. Il est applicable aux dépenses exposées au cours des exercices clos après cette "
    "date d'entrée en vigueur.")
# 279-0 bis A, LEGIARTI000028452964 (tronqué après la première condition)
NOTA_MAINTIEN = (
    "Loi n° 2013-1278 du 29 décembre 2013 de finances pour 2014, art. 73 IV : Ces dispositions "
    "s'appliquent aux opérations pour lesquelles l'ouverture du chantier est intervenue à compter du "
    "1er janvier 2014.\nLOI n° 2013-1279 du 29 décembre 2013 de finances rectificative pour 2013 art. "
    "21 I : Le taux de 7 % de la taxe sur la valeur ajoutée reste applicable aux travaux mentionnés "
    "aux 1 et 3 de l'article 279-0 bis du code général des impôts ayant fait l'objet d'un devis daté "
    "et accepté avant le 1er janvier 2014.")
# 797, LEGIARTI000028417042
NOTA_PUBLICATION = (
    "Loi n° 2013-1278 du 29 décembre 2013 de finances pour 2014, art. 11 II : Ces dispositions "
    "s'appliquent aux successions ouvertes et aux donations consenties à compter de la date de "
    "publication de la présente loi.")
# 1600, LEGIARTI000048861233 ; LEGIARTI000042908122 (cumulatif)
NOTA_AU_TITRE_DE = ("Conformément au F du IV de l'article 79 de la loi n° 2023-1322 du 29 décembre "
                    "2023, ces dispositions s'appliquent aux impositions établies au titre de 2025.")
NOTA_CUMULATIF = (
    "Conformément à l'article 97 III de la loi n° 2017-1837 du 30 décembre 2017 de finances pour "
    "2018, les présentes dispositions s'appliquent à compter des impositions établies au titre de "
    "2019.\nConformément au C du VI de l’article 8 de la loi n° 2020-1721 du 29 décembre 2020 de "
    "finances pour 2021, ces dispositions s'appliquent aux impositions établies au titre de 2021 et "
    "des années suivantes.")
# 1382 J, LEGIARTI000053513000 environ : un délai de délibération, pas une règle d'application.
NOTA_DELAI = (
    "Conformément au II de l'article 111 de la loi n° 2026-103 du 19 février 2026, par dérogation au I "
    "de l'article 1639 A bis du code général des impôts, pour les impositions établies au titre de "
    "2026, les communes et les établissements publics de coopération intercommunale à fiscalité "
    "propre peuvent délibérer jusqu'au 28 février 2026 pour instituer l'exonération mentionnée au "
    "présent article.")
# 209 (rédaction de 2005) : une partie de l'article.
NOTA_PARTIE = ("NOTA : Loi 2005-1719 2005-12-30 art. 113 VIII Finances pour 2006 :\nLes dispositions "
               "du II de l'article 209 s'appliquent aux exercices ouverts à compter du 1er janvier 2007.")


def _une(nota: str, num: str) -> fg.Relation:
    (r,) = relations(nota, num=num).relations
    return r


def test_au_plus_tard_est_un_plafond_pas_une_date_de_depart():
    r = _une(NOTA_AU_PLUS_TARD, "1649 quater B quater")
    assert (r.borne, r.du, r.plafond, r.effet, r.portee) == (
        "au_plus_tard", None, D("2025-01-01"), "s_applique", "article")
    assert (r.nature, r.source_date) == ("imposition", D("2022-12-30"))   # le texte le plus récent


def test_ne_s_applique_pas_est_lu_et_vise_un_autre_article():
    r = _une(NOTA_NE_S_APPLIQUE_PAS, "1468 bis")
    assert (r.effet, r.portee, r.annee_du, r.nature) == ("ne_s_applique_pas", "autre_article", 2027,
                                                         "imposition")


@pytest.mark.parametrize("nota, num, attendu", [
    (NOTA_ANNEES, "1586 nonies", ("annees", 2020, 2023)),
    (NOTA_DEUX_ANNEES, "1586 quater", ("annees", 2026, 2027)),        # deux paires, une relation
    (NOTA_AU_TITRE_DE, "1600", ("annee_debut", 2025, None)),
])
def test_annees(nota, num, attendu):
    r = _une(nota, num)
    assert (r.borne, r.annee_du, r.annee_au) == attendu


def test_au_titre_de_sans_a_compter_est_une_convention_dite():
    r = _une(NOTA_AU_TITRE_DE, "1600")
    assert any("première année d'application" in x for x in r.lecture)
    assert not _une(NOTA_ANNEES, "1586 nonies").lecture


def test_intervalle_dont_la_premiere_date_n_a_pas_d_annee():
    r = _une(NOTA_ENTRE_SANS_ANNEE, "238 quaterdecies")
    assert (r.borne, r.du, r.au, r.nature) == ("entre", D("2005-01-01"), D("2005-12-31"), "operation")


def test_elements_d_une_liste_prennent_le_verbe_de_l_introduction():
    rs = relations(NOTA_LISTE, num="125 C").relations
    assert [(r.nature, r.borne, r.du, r.annee_du) for r in rs] == [
        ("imposition", "annee_debut", None, 2010),
        ("imposition", "a_compter", D("2011-01-01"), None),
        ("operation", "a_compter", D("2011-01-01"), None)]       # « des cessions intervenues »
    assert all(r.sujet == "Le présent article" and r.portee == "article" for r in rs)


def test_date_fixee_par_decret_que_le_nota_donne_et_abrogation_partielle():
    r = _une(NOTA_DATE_FIXEE, "279")
    assert (r.borne, r.du, r.effet) == ("a_compter", D("2014-01-01"), "abrogation")
    # « les dispositions du b sexies seront abrogées » : une partie, pas l'article.
    assert r.portee == "partie"


def test_cette_date_renvoie_au_decret_et_a_son_plafond():
    r = _une(NOTA_RENVOI_DECRET, "220 X")
    assert (r.borne, r.plafond, r.nature) == ("au_plus_tard", D("2008-01-01"), "exercice_clos")


def test_maintien_de_l_ancienne_regle():
    a, m = relations(NOTA_MAINTIEN, num="279-0 bis A").relations
    assert (a.effet, a.du) == ("s_applique", D("2014-01-01"))
    assert (m.effet, m.borne, m.au) == ("maintien", "avant", D("2013-12-31"))


def test_date_relative_a_la_publication():
    r = _une(NOTA_PUBLICATION, "797")
    assert (r.borne, r.du, r.plancher, r.nature) == ("publication", None, D("2013-12-29"), "operation")


def test_delai_sans_verbe_d_application_n_est_pas_une_relation():
    lu = relations(NOTA_DELAI, num="1382 J")
    assert lu.relations == [] and lu.paires == 2 and lu.motif_fiscal
    assert list(lu.ecartees.values()) == [2]


def test_partie_de_l_article():
    r = _une(NOTA_PARTIE, "209")
    assert (r.portee, r.nature, r.du) == ("partie", "exercice_ouvert", D("2007-01-01"))


def test_nota_cumulatif_chaque_regle_avec_son_texte():
    a, b = relations(NOTA_CUMULATIF, num="1600").relations
    assert (a.annee_du, a.source_date) == (2019, D("2017-12-30"))
    assert (b.annee_du, b.source_date) == (2021, D("2020-12-29"))


def test_exception_sur_un_autre_fait(lec):
    # 1609 nonies G : « … à compter du 1er janvier 2013, à l'exception de celles pour lesquelles une
    # promesse de vente a acquis date certaine avant le 7 décembre 2012. »
    nota = lec.pit.store.query("SELECT nota FROM nodes WHERE node_id = ?",
                               ("legi_arti:LEGIARTI000026897314",))[0][0]
    rs = relations(nota, num="1609 nonies G").relations
    assert [(r.effet, r.du or r.au) for r in rs] == [("s_applique", D("2013-01-01")),
                                                     ("exception", D("2012-12-06"))]
    assert rs[0].nature == "operation"          # « au titre des cessions intervenues »


# -- règle de sélection, cas par cas (§2.9 bis de docs/02) ----------------------------------


def _r(ident: str, debut: str, fin: str | None, nota: str = "", etat: str = "MODIFIE",
       num: str = "999") -> RedactionChronique:
    return RedactionChronique(node_id=ident, num=num, fond="legi", etat=etat, debut=D(debut),
                              fin=D(fin) if fin else None, nota=nota)


NOTA_CLOS_2021 = ("Conformément au II de l'article 7 de la loi n° 2020-1721 du 29 décembre 2020, ces "
                  "dispositions s'appliquent aux exercices clos à compter du 31 décembre 2021.")


def _sel(chron, fait: str):
    return selectionner(chron, FaitGenerateur.lire(fait))


def test_regle_nota_qui_couvre_le_fait_meme_avant_la_vigueur():
    chron = [_r("A", "2010-01-01", "2021-01-01"), _r("B", "2021-01-01", None, NOTA_CLOS_2021, "VIGUEUR")]
    a = _sel(chron, "exercice_clos:2022-03-31")
    assert (a.issue, a.redaction) == ("nota", "B")
    assert a.relations[0].du == D("2021-12-31")


def test_regle_survie_de_l_ancienne_redaction():
    chron = [_r("A", "2010-01-01", "2021-01-01"), _r("B", "2021-01-01", None, NOTA_CLOS_2021, "VIGUEUR")]
    a = _sel(chron, "exercice_clos:2021-06-30")
    # B n'est entrée en vigueur qu'en janvier ; son NOTA la réserve aux exercices clos à compter
    # du 31 décembre 2021 : A, sortie de vigueur, régit encore cet exercice.
    assert (a.issue, a.redaction) == ("survie", "A")
    assert [e.statut for e in a.parcours] == ["posterieur", "muet"]


def test_regle_vigueur_sans_nota():
    chron = [_r("A", "2010-01-01", "2015-01-01"), _r("B", "2015-01-01", None, etat="VIGUEUR")]
    assert (_sel(chron, "operation:2012-05-01").redaction, _sel(chron, "operation:2016-05-01").redaction) \
        == ("A", "B")
    assert _sel(chron, "operation:2012-05-01").issue == "vigueur"


def test_regle_aucune_avant_la_premiere_et_apres_l_abrogation():
    chron = [_r("A", "2010-01-01", "2015-01-01", etat="ABROGE")]
    assert _sel(chron, "operation:2009-05-01").issue == "aucune"
    assert (_sel(chron, "operation:2016-05-01").issue, _sel(chron, "operation:2016-05-01").redaction) \
        == ("aucune", None)


def test_regle_trou_dans_la_chronique():
    chron = [_r("A", "2010-01-01", "2012-01-01"), _r("B", "2013-01-01", None, etat="VIGUEUR")]
    a = _sel(chron, "operation:2012-06-01")
    assert (a.issue, a.motif) == ("non_determinable", "trou_dans_la_chronique")


def test_regle_annee_coupee_par_la_vigueur():
    chron = [_r("A", "2010-01-01", "2020-07-01"), _r("B", "2020-07-01", None, etat="VIGUEUR")]
    a = _sel(chron, "imposition:2020")
    assert (a.issue, a.motif) == ("non_determinable", "annee_coupee")
    assert _sel(chron, "imposition:2021").redaction == "B"


def test_regle_redaction_mort_nee_ecartee():
    chron = [_r("A", "2010-01-01", None, etat="VIGUEUR"),
             _r("M", "2025-01-01", "2023-12-31", NOTA_AU_PLUS_TARD, "MODIFIE_MORT_NE")]
    a = _sel(chron, "imposition:2026-03-01")
    assert (a.redaction, [e.node_id for e in a.parcours]) == ("A", ["A"])


def test_regle_au_plus_tard_plafond_atteint_ou_non():
    chron = [_r("A", "2015-01-01", "2020-01-01", num="1649 quater B quater"),
             _r("B", "2020-01-01", None, NOTA_AU_PLUS_TARD, "VIGUEUR", num="1649 quater B quater")]
    a = _sel(chron, "imposition:2025-03-01")
    assert (a.issue, a.redaction) == ("nota", "B")
    a = _sel(chron, "imposition:2023-03-01")
    assert (a.issue, a.motif, a.redaction) == ("non_determinable", "date_par_decret", "B")
    # Avant le texte qui renvoie au décret (2019), B ne peut rien régir : A, par sa vigueur.
    assert _sel(chron, "imposition:2016-03-01").redaction == "A"


def test_regle_date_relative_a_la_publication():
    chron = [_r("A", "2010-01-01", "2013-12-30"), _r("B", "2013-12-30", None, NOTA_PUBLICATION, "VIGUEUR")]
    a = _sel(chron, "operation:2014-06-01")
    assert (a.issue, a.motif) == ("non_determinable", "date_relative_publication")
    assert _sel(chron, "operation:2012-06-01").redaction == "A"   # avant la loi : plancher


def test_regle_nature_differente_et_exercice_a_deux_dates():
    ouverts = ("Conformément au A du IV de l’article 33 de la loi n° 2023-1322 du 29 décembre 2023, "
               "ces dispositions s'appliquent aux exercices ouverts à compter du 31 décembre 2023.")
    chron = [_r("A", "2010-01-01", "2023-12-31"), _r("B", "2023-12-31", None, ouverts, "VIGUEUR")]
    a = _sel(chron, "exercice_clos:2024-12-31")
    assert (a.issue, a.motif) == ("non_determinable", "nature_differente")
    assert "exercice_ouvert" in a.explication
    assert _sel(chron, "exercice:2024-01-01/2024-12-31").redaction == "B"
    assert _sel(chron, "exercice:2023-01-01/2023-12-31").issue == "survie"


def test_regle_ne_s_applique_pas_a_ce_fait():
    nota = ("Conformément au A du V de l'article 106 de la loi n° 2026-103 du 19 février 2026, ces "
            "dispositions ne s'appliquent pas à l'établissement des bases d'imposition de l'année 2027.")
    chron = [_r("A", "2010-01-01", "2027-01-01"), _r("B", "2027-01-01", None, nota, "VIGUEUR_DIFF")]
    a = _sel(chron, "imposition:2027")
    assert (a.issue, a.motif) == ("non_determinable", "exclu_par_le_nota")
    assert _sel(chron, "imposition:2028").redaction == "B"


def test_regle_autre_article_ignore():
    chron = [_r("A", "2021-01-01", "2027-01-01", num="1468 bis"),
             _r("B", "2027-01-01", None, NOTA_NE_S_APPLIQUE_PAS, "VIGUEUR_DIFF", num="1468 bis")]
    a = _sel(chron, "imposition:2027")
    assert (a.issue, a.redaction) == ("vigueur", "B")


def test_regle_borne_de_fin():
    chron = [_r("A", "2013-01-01", None, NOTA_ENTRE_SANS_ANNEE, "VIGUEUR", num="238 quaterdecies")]
    a = _sel(chron, "operation:2006-03-01")
    assert (a.issue, a.motif) == ("non_determinable", "borne_de_fin")


def test_regle_nota_contradictoire():
    nota = ("Conformément au II de l'article 5 de la loi n° 2013-504 du 14 juin 2013, ces dispositions "
            "s'appliquent aux contrats conclus à compter du 1er juin 2014 et aux contrats renouvelés à "
            "compter du 1er juin 2015.")
    chron = [_r("A", "2010-01-01", "2014-06-01"), _r("B", "2014-06-01", None, nota, "VIGUEUR")]
    a = _sel(chron, "contrat:2014-09-01")
    assert (a.issue, a.motif) == ("non_determinable", "nota_contradictoire")
    assert _sel(chron, "contrat:2015-09-01").redaction == "B"


def test_regle_nota_cumulatif_le_texte_le_plus_recent_date_la_redaction():
    nota_2019 = NOTA_CUMULATIF.split("\n")[0]
    chron = [_r("A", "2019-01-01", "2020-12-31", nota_2019, num="1600"),
             _r("B", "2020-12-31", None, NOTA_CUMULATIF, "VIGUEUR", num="1600")]
    assert _sel(chron, "imposition:2020").redaction == "A"       # la règle de 2021 écarte B
    assert _sel(chron, "imposition:2022").redaction == "B"


def test_regle_partie_de_l_article():
    chron = [_r("A", "2004-01-01", "2005-12-31"), _r("B", "2005-12-31", None, NOTA_PARTIE, "VIGUEUR", num="209")]
    # Exercice ouvert en 2006 : B en vigueur, mais son II ne s'applique qu'aux exercices ouverts à
    # compter de 2007 : le reste de B s'applique, pas le II.
    a = _sel(chron, "exercice_ouvert:2006-06-01")
    assert (a.issue, a.motif) == ("non_determinable", "portee_partielle")
    assert _sel(chron, "exercice_ouvert:2007-06-01").issue == "nota"
    assert _sel(chron, "exercice_ouvert:2005-06-01").redaction == "A"


def test_regle_maintien_de_l_ancienne_regle():
    chron = [_r("A", "2012-01-01", "2014-01-01"), _r("B", "2014-01-01", None, NOTA_MAINTIEN, "VIGUEUR",
                                                  num="279-0 bis A")]
    a = _sel(chron, "operation:2013-11-01")
    assert (a.issue, a.redaction, a.parcours[0].statut) == ("vigueur", "A", "posterieur")
    # Le maintien vise des travaux définis par d'autres conditions (devis accepté avant le 1er
    # janvier 2014, acompte encaissé…) que la question ne porte pas : une réserve, rendue, pas
    # une règle qui écarte B.
    a = _sel(chron, "operation:2014-03-01")
    assert (a.issue, a.redaction) == ("nota", "B")
    assert len(a.reserves) == 1 and "reste applicable" in a.reserves[0]


# -- DATA-19 : seconde règle d'une autre nature, NOTA recopié par ses règles --------------------

NOTA_244_QUATER_E = (
    "Conformément au II de l'article 152 de la loi n° 2018-1317 du 28 décembre 2018 de finances pour "
    "2019, les dispositions des 1° et 3° bis telles qu'elles résultent du I dudit article s'appliquent "
    "aux exercices clos à compter du 31 décembre 2019.\n\n"
    "Conformément au II de l'article 22 de la loi n° 2018-1317 du 28 décembre 2018, les dispositions de "
    "l'article 244 quater E telles qu'elles résultent du I dudit article s'appliquent aux "
    "investissements réalisés à compter du 1er janvier 2019. elles ne s'appliquent pas aux "
    "investissements que le contribuable justifie avoir pris l'engagement de réaliser avant le "
    "31 décembre 2018, et dès lors que ces investissements sont achevés au 31 décembre 2020.")


def test_regle_seconde_nature_sur_une_partie_de_l_article():
    """EVAL-05, F4-007 : la règle des investissements couvre le fait, mais les 1° et 3° bis
    valent pour les exercices clos à compter du 31 décembre 2019, que la question ne donne pas."""
    chron = [_r("A", "2018-12-31", "2019-01-01", num="244 quater E"),
             _r("B", "2019-01-01", None, NOTA_244_QUATER_E, "VIGUEUR", num="244 quater E")]
    a = _sel(chron, "operation:2019-05-30")
    assert (a.issue, a.motif, a.redaction) == ("non_determinable", "seconde_nature", "B")
    assert "exercice_clos" in a.explication and len(a.relations) == 2
    # L'engagement pris avant le 31 décembre 2018 : un autre fait, une réserve.
    assert any("engagement" in r for r in a.reserves)


def test_regle_seconde_nature_situee_par_l_ordre_des_dates():
    """Un investissement du 1er mars 2020 tombe dans un exercice clos au plus tôt ce jour-là,
    donc à compter du 31 décembre 2019 : les deux règles le couvrent."""
    chron = [_r("A", "2018-12-31", "2019-01-01", num="244 quater E"),
             _r("B", "2019-01-01", None, NOTA_244_QUATER_E, "VIGUEUR", num="244 quater E")]
    a = _sel(chron, "operation:2020-03-01")
    assert (a.issue, a.redaction) == ("nota", "B")
    x = fg.Relation(fait="exercice", nature="exercice_ouvert", nom="exercices", borne="avant",
                    au=D("2020-12-31"), effet="s_applique", portee="article", debut=0, fin=1,
                    extrait="…")
    assert fg._situe_par_l_ordre(FaitGenerateur.lire("exercice_clos:2020-06-30"), x)
    assert not fg._situe_par_l_ordre(FaitGenerateur.lire("exercice_clos:2021-06-30"), x)
    assert not fg._situe_par_l_ordre(FaitGenerateur.lire("imposition:2020"), x)


def test_regle_seconde_nature_condition_de_la_meme_phrase_en_reserve():
    """EVAL-05, F2-011 : une seule phrase pose la demande (opération) et les revenus ou
    exercices visés ; la condition sur l'autre fait est une réserve, la règle décide."""
    nota = ("Conformément au II de l'article 130 de la loi n° 2018-1317 du 28 décembre 2018, le "
            "chapitre IV du titre III de la première partie du livre des procédures fiscales, dans sa "
            "rédaction résultant du I dudit article, s'applique aux demandes d'ouverture d'une "
            "procédure introduites auprès de l'administration fiscale française à compter du "
            "1er juillet 2019 portant sur des différends relatifs à des revenus ou capitaux perçus à "
            "compter du 1er janvier 2018, pour les particuliers, et à des exercices fiscaux ouverts à "
            "compter du 1er janvier 2018 pour les entreprises.")
    chron = [_r("A", "2019-01-01", None, nota, "VIGUEUR", num="L251 ZF")]
    a = _sel(chron, "operation:2020-08-04")
    assert (a.issue, a.redaction) == ("nota", "A")
    assert any(r.startswith("condition sur un fait d'une autre nature") for r in a.reserves)


def test_regle_seconde_nature_d_un_texte_plus_ancien_n_est_pas_opposee():
    """NOTA cumulatif : la règle d'un texte plus ancien, d'une autre nature, date le contenu
    hérité ; elle ne rend pas non déterminable la règle du texte qui date la rédaction."""
    nota = ("Loi n° 2008-1443 du 30 décembre 2008 de finances rectificative pour 2008 art. 91 III : "
            "Le présent article s'applique aux exercices ouverts à compter du 1er janvier 2009.\n"
            "Loi n° 2009-1674 du 30 décembre 2009 article 33 XIII : Ces dispositions s'appliquent aux "
            "exercices clos à compter du 31 décembre 2009.")
    chron = [_r("A", "2009-04-10", "2010-01-01", num="223 L"),
             _r("B", "2010-01-01", None, nota, "VIGUEUR", num="223 L")]
    a = _sel(chron, "exercice_clos:2010-06-30")
    assert (a.issue, a.redaction) == ("nota", "B")


NOTA_167_BIS_2014 = (
    "Aux termes de l'article 17 III de la loi n° 2013-1278 du 29 décembre 2013, les modifications "
    "apportées par le M du I dudit article s'appliquent aux gains réalisés et aux distributions "
    "perçues à compter du 1er janvier 2013.")
NOTA_167_BIS_2016 = (
    "Les modifications apportées par le M du I de l'article 17 de la loi n° 2013-1278 du 29 décembre "
    "2013 de finances pour 2014, s'appliquent aux gains réalisés et aux distributions perçues à "
    "compter du 1er janvier 2013.")


def test_regle_nota_recopie_par_ses_regles():
    """EVAL-05, F4-011 : le NOTA de 2016 reformule la règle de 2013 sans en ajouter : il date la
    modification d'avant, et la rédaction de 2016 n'entre en vigueur qu'après l'année 2015."""
    chron = [_r("A", "2014-01-01", "2014-05-30", NOTA_167_BIS_2014, num="167 bis"),
             _r("B", "2014-05-30", "2016-01-01", NOTA_167_BIS_2014, num="167 bis"),
             _r("C", "2016-01-01", None, NOTA_167_BIS_2016, "VIGUEUR", num="167 bis")]
    assert fg.regles_recopiees(NOTA_167_BIS_2016, NOTA_167_BIS_2014, num="167 bis")
    a = _sel(chron, "imposition:2015")
    assert (a.issue, a.redaction) == ("nota", "B")
    assert a.parcours[0].statut == "pas_encore" and "par ses règles" in a.parcours[0].raison
    assert _sel(chron, "imposition:2016").redaction == "C"


def test_regle_nota_recopie_avec_une_regle_ou_une_paire_nouvelle_date_la_redaction():
    """Une règle nouvelle (NOTA cumulatif), ou une paire (fait, date) que la grammaire ne lit
    pas en règle (« … est réduit de 5 % », art. 197), peut dater la rédaction : pas recopié."""
    regle = NOTA_167_BIS_2016 + ("\n\nConformément à l'article 17 III de la loi n° 2015-1785 du "
                                 "29 décembre 2015, ces dispositions s'appliquent à compter de "
                                 "l'imposition des revenus de 2015.")
    assert not fg.regles_recopiees(regle, NOTA_167_BIS_2014, num="167 bis")
    bareme = "(1) Barème applicable pour l'établissement de l'impôt dû au titre des revenus de l'année 2001."
    reduit = bareme + (" Pour l'imposition des revenus de l'année 2001, le montant de l'impôt "
                       "résultant de l'application des dispositions des 1 à 4 est réduit de 5 %.")
    assert not fg.regles_recopiees(reduit, bareme, num="197")
    chron = [_r("A", "2002-03-31", "2002-08-31", bareme, num="197"),
             _r("B", "2002-08-31", "2002-12-31", reduit, num="197")]
    assert _sel(chron, "imposition:2001").redaction == "B"


def test_regle_nota_illisible_et_nota_non_lu():
    chron = [_r("A", "2010-01-01", "2026-02-19"), _r("B", "2026-02-19", None, NOTA_DELAI, "VIGUEUR")]
    a = _sel(chron, "imposition:2026")
    assert (a.issue, a.motif) == ("non_determinable", "nota_illisible")
    non_lu = [RedactionChronique(node_id="X", fond="legi", etat="VIGUEUR", debut=D("2010-01-01"),
                                 nota=None)]
    assert _sel(non_lu, "imposition:2020").motif == "nota_non_lu"
    kali = [RedactionChronique(node_id="K", fond="kali", etat="VIGUEUR", debut=D("2010-01-01"), nota=None)]
    assert _sel(kali, "imposition:2020").issue == "vigueur"     # KALI n'a pas de NOTA à part


# -- en base : pit, Lecture, ligne de commande, outil MCP ------------------------------------


@pytest.mark.parametrize("node_id, fait, attendu", [
    # 72 D ter : exercices ouverts (2005, 2006), clos (2012), ouverts (2015).
    ("LEGIARTI000030062232", "exercice_ouvert:2015-03-01", ("nota", "LEGIARTI000030062232", None)),
    ("LEGIARTI000030062232", "exercice_ouvert:2014-06-01", ("vigueur", "LEGIARTI000027518399", None)),
    ("LEGIARTI000030062232", "exercice_ouvert:2005-06-01", ("nota", "LEGIARTI000006302501", None)),
    # 1387 A : abrogé à compter des impositions de 2010, recréé pour 2015 (NOTA recopié deux fois).
    ("LEGIARTI000030023386", "imposition:2014", ("aucune", None, None)),
    ("LEGIARTI000030023386", "imposition:2015", ("nota", "LEGIARTI000030023386", None)),
    # 2009 commence dans le trou que l'étage 3 consigne entre 1991 et le 6 août 2009 : la vigueur
    # est celle de `pit` (fenêtres consignées comprises).
    ("LEGIARTI000030023386", "imposition:2009", ("non_determinable", "LEGIARTI000020951479",
                                                 "trou_dans_la_chronique")),
    ("LEGIARTI000030023386", "imposition:2010", ("aucune", None, None)),
    # 1609 nonies G : cessions ; NOTA recopié sur trois rédactions, la vigueur départage.
    ("LEGIARTI000048806252", "operation:2014-05-01", ("nota", "LEGIARTI000027517574", None)),
    ("LEGIARTI000048806252", "operation:2023-02-01", ("vigueur", "LEGIARTI000044991388", None)),
    ("LEGIARTI000048806252", "operation:2012-10-01", ("aucune", None, None)),
    # 223 VK : exercices ouverts, puis clos ; date relative à la publication.
    ("LEGIARTI000048803786", "exercice_clos:2024-06-30", ("non_determinable", "LEGIARTI000048803786",
                                                          "nature_differente")),
    ("LEGIARTI000048803786", "exercice_clos:2025-06-30", ("nota", "LEGIARTI000051215558", None)),
    # La loi de 2026 vaut en partie pour les exercices ouverts depuis le 31 décembre 2023, en
    # partie pour les exercices clos après sa publication : l'exercice 2024 est des deux côtés.
    ("LEGIARTI000048803786", "exercice:2024-01-01/2024-12-31", ("non_determinable",
                                                                 "LEGIARTI000054373422",
                                                                 "nota_contradictoire")),
    ("LEGIARTI000048803786", "exercice_clos:2026-12-31", ("non_determinable", "LEGIARTI000054373422",
                                                          "date_relative_publication")),
    # 210 F : régime temporaire ; une date de départ restituée par une loi postérieure.
    ("LEGIARTI000048833709", "operation:2026-05-01", ("nota", "LEGIARTI000048833709", None)),
    ("LEGIARTI000048833709", "operation:2012-10-01", ("non_determinable", "LEGIARTI000028448235",
                                                      "retroactivite_incertaine")),
])
def test_pit_application_au_fait_sur_des_chroniques_reelles(base_cgi, node_id, fait, attendu):
    pit = PointInTime(base_cgi)
    try:
        a = pit.application_au_fait(node_id, FaitGenerateur.lire(fait))
    finally:
        pit.close()
    red = a.redaction.split(":", 1)[1] if a.redaction else None
    assert (a.issue, red, a.motif) == attendu, a.explication
    assert a.explication and a.parcours
    if a.issue == "nota":
        assert a.relations and all(r.extrait for r in a.relations)


def test_pit_noeud_absent(base_cgi):
    pit = PointInTime(base_cgi)
    try:
        assert pit.application_au_fait("LEGIARTI999", FaitGenerateur.lire("imposition:2020")) is None
    finally:
        pit.close()


def test_lecture_norme_a_date_avec_fait_generateur(lec):
    rep = lec.norme_a_date(D("2015-06-01"), code=CGI, num="1387 A", fait_generateur="imposition:2014")
    assert rep.version == VERSION_SORTIES_FAIT_GENERATEUR == "1.4"
    assert rep.filtres.fait_generateur == FaitGenerateur.lire("imposition:2014")
    (art,) = rep.articles
    assert art.node_id == "legi_arti:LEGIARTI000030023386"           # la liste reste celle de `at`
    assert (art.au_fait.issue, art.au_fait.redaction) == ("aucune", None)
    assert any(a.startswith("fait générateur imposition:2014") for a in rep.avertissements)
    # Le décompte ne change pas : il porte sur la date de la question.
    sans = lec.norme_a_date(D("2015-06-01"), code=CGI, num="1387 A")
    assert rep.decompte == sans.decompte
    assert sans.version == VERSION_SORTIES == "1.2" and sans.articles[0].au_fait is None
    assert "au_fait" not in sans.model_dump(mode="json")["articles"][0]
    assert "fait_generateur" not in sans.model_dump(mode="json")["filtres"]


def test_lecture_fait_illisible_est_une_erreur(lec):
    with pytest.raises(ValueError, match="fait générateur"):
        lec.norme_a_date(D("2015-06-01"), code=CGI, fait_generateur="exercice:2021")


def test_ligne_de_commande_et_outil_mcp_rendent_la_meme_reponse(base_cgi):
    cli = _cli(base_cgi, "pit", "--code", CGI, "--at", "2024-06-01", "--json", "--court",
               "--fait-generateur", "operation:2014-05-01")
    srv = Service(base_cgi)
    try:
        r = srv.appeler("norme_a_date", {"date": "2024-06-01", "code": CGI,
                                         "fait_generateur": "operation:2014-05-01"})
        nd = srv.appeler("non_determinables", {"date": "2024-06-01", "code": CGI,
                                               "fait_generateur": "operation:2014-05-01"})
    finally:
        srv.close()
    assert not r.erreur and r.texte == cli
    data = json.loads(cli)
    assert data["version"] == "1.4" and data["filtres"]["fait_generateur"]["nature"] == "operation"
    au = {a["node_id"]: a["au_fait"] for a in data["articles"]}
    assert au["legi_arti:LEGIARTI000048806252"]["redaction"] == "legi_arti:LEGIARTI000027517574"
    assert json.loads(nd.texte)["articles"] == []


def test_vue_courte_allege_au_fait_et_le_schema_l_admet(base_cgi):
    from juris.serve.outils import schema_sortie
    cli = json.loads(_cli(base_cgi, "pit", "--code", CGI, "--at", "2024-06-01", "--json", "--court",
                          "--fait-generateur", "operation:2014-05-01"))
    complet = json.loads(_cli(base_cgi, "pit", "--code", CGI, "--at", "2024-06-01", "--json",
                              "--fait-generateur", "operation:2014-05-01"))
    au_c, au = cli["articles"][0]["au_fait"], complet["articles"][0]["au_fait"]
    assert "fait" not in au_c and au["fait"] == complet["filtres"]["fait_generateur"]
    assert [e["statut"] for e in au_c["parcours"]] == [e["statut"] for e in au["parcours"]]
    assert all("raison" not in e for e in au_c["parcours"])
    assert any("`au_fait` sans le fait" in a for a in cli["avertissements"])
    defs = schema_sortie(ReponseNorme)["$defs"]
    for art in cli["articles"]:
        a = art["au_fait"]
        assert set(defs["ApplicationAuFait"]["required"]) <= set(a)
        for r in a["relations"]:
            assert set(defs["Relation"]["required"]) <= set(r)
        for e in a["parcours"]:
            assert set(defs["Etape"]["required"]) <= set(e)


def test_ligne_de_commande_texte_et_erreur(base_cgi):
    out = _cli(base_cgi, "pit", "--code", CGI, "--num", "1387 A", "--at", "2015-06-01",
               "--fait-generateur", "imposition:2014")
    assert "↳ au fait imposition:2014" in out and "aucune ne s'applique" in out
    p = subprocess.run([sys.executable, "scripts/juris.py", "--db", str(base_cgi), "pit", "--code", CGI,
                        "--at", "2015-06-01", "--json", "--fait-generateur", "cession:2014"],
                       cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert p.returncode == 2 and json.loads(p.stdout)["type"] == "ValueError"


def test_outil_mcp_refuse_une_forme_illisible(base_cgi):
    srv = Service(base_cgi)
    try:
        r = srv.appeler("norme_a_date", {"date": "2024-06-01", "fait_generateur": "2021-12-31"})
        assert r.erreur and json.loads(r.texte)["type"] == "ArgumentsInvalides"
        r = srv.appeler("norme_a_date", {"date": "2024-06-01", "code": CGI,
                                         "fait_generateur": "cession:2021-12-31"})
        assert r.erreur and "fait générateur" in json.loads(r.texte)["erreur"]
    finally:
        srv.close()
    assert "fait_generateur" in ArgsNorme.model_fields


# -- sans fait générateur : les réponses d'avant DATA-16, à l'octet ------------------------


@pytest.fixture(scope="module")
def sorties_avant() -> dict[str, str]:
    return json.loads((FIX / "sorties_avant.json").read_text("utf-8"))


@pytest.mark.parametrize("nom, base, args", COMMANDES_AVANT, ids=[c[0] for c in COMMANDES_AVANT])
def test_sans_fait_generateur_ligne_de_commande_identique_a_l_octet(sorties_avant, base_cgi,
                                                                    base_serveur, nom, base, args):
    db = base_cgi if base == "cgi" else base_serveur
    assert masquer(_cli(db, *args)) == sorties_avant[nom]


@pytest.mark.parametrize("nom, base, outil, arguments", OUTILS_AVANT, ids=[c[0] for c in OUTILS_AVANT])
def test_sans_fait_generateur_outil_mcp_identique_a_l_octet(sorties_avant, base_cgi, base_serveur,
                                                            nom, base, outil, arguments):
    srv = Service(base_cgi if base == "cgi" else base_serveur)
    try:
        r = srv.appeler(outil, arguments)
    finally:
        srv.close()
    assert masquer(r.texte) == sorties_avant[nom]


# -- mesure ---------------------------------------------------------------------------------


def _fiches_fixtures() -> list[dict]:
    from juris.corpus.mesures_elargissement import lire_redaction
    return [lire_redaction(p.read_bytes(), complet=True) for p in sorted(FIX.glob("LEGIARTI*.xml"))]


def test_mesure_sur_les_fixtures():
    fiches = _fiches_fixtures()
    out = fg.mesurer(fiches)
    pop = out["population"]
    assert pop["notas"] == len(fg.population(fiches)) > 0
    assert pop["avec_relation"] + sum(pop["causes"].values()) == pop["notas"]
    assert sum(m["notas"] for m in out["par_moitie"].values()) == pop["notas"]


def test_tirage_deterministe_et_exclusions():
    fiches = _fiches_fixtures()
    a = fg.tirage(fiches, graine=20261207, n=3, moities=(0, 1))
    assert a == fg.tirage(fiches, graine=20261207, n=3, moities=(0, 1))
    exclus = [x["id"] for x in a]
    b = fg.tirage(fiches, graine=20261207, n=50, moities=(0, 1), exclure=exclus)
    assert not {x["nota"] for x in a} & {x["nota"] for x in b}
    donnes = fg.tirage(fiches, graine=0, identifiants=exclus)
    assert [x["id"] for x in donnes] == exclus

