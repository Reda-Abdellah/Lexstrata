"""DATA-22 : « en vigueur, pas encore applicable », d'après la date d'application du NOTA.

Un avertissement seulement (décision de Reda, 7 décembre 2026 ; décision 0032) :
la rédaction désignée, les listes, le décompte et l'opposabilité ne changent
pas. Ce que ces tests figent :

* la règle (`nota.application_a_la_date`) sur des NOTA réels, copiés de la base
  de référence (identifiant en commentaire) : avertie, et chaque cas où elle se
  tait (plusieurs dates, forme non datée, fin de vigueur, texte cité postérieur
  à la date, maintien, décret) ;
* l'avertissement servi par `PointInTime`, `Lecture`, la ligne de commande et
  l'outil MCP, sur les rédactions réelles de L. 2253-3 (en vigueur le
  22 décembre 2017, appliquée aux clauses de branche le 1er janvier 2018) et de
  72 D ter du CGI ;
* une réponse avec rédaction concernée : celle d'avant, plus les ajouts ;
* une réponse sans rédaction concernée : identique à l'octet
  (`fixtures/fait_generateur/sorties_avant.json`, commandes de
  `test_fait_generateur.py`).
"""
import copy
import importlib.util
import json
from datetime import date
from pathlib import Path

import pytest

from juris.corpus.dila import Mirror
from juris.cookbook.run import build
from juris.query import nota as nt
from juris.query.lecture import Lecture
from juris.query.nota import Nota, application_a_la_date, texte_cite_le_plus_recent
from juris.query.pit import PointInTime
from juris.query.sorties import VERSION_SORTIES, VERSION_SORTIES_APPLICATION, serialiser
from juris.schemas.common import Fond
from juris.serve.outils import Service

D = date.fromisoformat
ICI = Path(__file__).parent


def _module(nom: str):
    spec = importlib.util.spec_from_file_location(f"_{nom}", ICI / f"{nom}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


TN = _module("test_nota")
FG = _module("test_fait_generateur")
CDT, CGI = TN.CDT, FG.CGI
L2253_3 = "legi_arti:LEGIARTI000036262236"       # en vigueur depuis le 2017-12-22
L2253_3_V1 = "legi_arti:LEGIARTI000035627416"    # 2017-09-24 → 2017-12-22
D72_TER = "legi_arti:LEGIARTI000030062232"      # 2014-12-30 → 2018-12-31, exercices ouverts 2015


def _n(texte: str, du: str, au: str = None, statut: str = "lu") -> Nota:
    fl = nt.lire(texte)
    unique, debuts = nt._synthese(fl)
    return Nota(node_id="legi_arti:X", statut=statut, en_vigueur_du=D(du),
                en_vigueur_au=D(au) if au else None, texte=texte, formes=fl,
                date_application=unique, dates_de_debut=debuts)


# -- la règle, sur des NOTA réels ----------------------------------------------------

#: D. 161-2-21 CSS, LEGIARTI000055052636, en vigueur depuis le 2026-11-04.
PENSIONS = ("Conformément à l'article 6 du décret n° 2026-1017 du 2 novembre 2026, ces "
            "dispositions, dans leur rédaction résultant dudit décret, s'appliquent aux pensions "
            "prenant effet à compter du 1er janvier 2027.")
#: L. 6232-9 C. trav., LEGIARTI000028699049, 2014-03-07 → 2020-01-01 : NOTA ajouté en 2018.
CFA = ("Conformément à l’article 24 X de la loi n° 2018-771 du 5 septembre 2018, l’article "
       "L6232-9 dans sa rédaction antérieure à la présente loi est applicable aux centres de "
       "formations d'apprentis et aux sections d'apprentissage créés entre le 1er janvier 2019 et "
       "le 31 décembre 2019.")
#: R. 1233-6 C. trav., LEGIARTI000027647678, en vigueur depuis le 2013-06-29.
ARRETE = ("Conformément à l'article 4 de l'arrêté du 21 octobre 2019 relatif à la "
          "dématérialisation des procédures de licenciement collectif pour motif économique et "
          "de rupture conventionnelle collective (NOR : MTRD1927861A), les dispositions dudit "
          "arrêté entrent en application à compter du 1er janvier 2020 pour les licenciements "
          "mentionnés à l'article R. 1233-6 du code du travail.")
#: L. 133-6-7-2 CSS, LEGIARTI000029109125, 2015-01-01 → 2018-01-01 : un plafond, lu comme un début
#: avant DATA-23, comme un plafond depuis.
PLAFOND = ("Conformément à la loi n° 2014-626 du 18 juin 2014, article 26, les dispositions du 1° "
           "du III et le V de l'article L. 133-6-7-2, s'appliquent aux cotisations et aux "
           "contributions de sécurité sociale dues au titre des périodes courant à compter d'une "
           "date fixée par décret et, au plus tard, à compter du 1er janvier 2016.")
#: L. 4614-13 C. trav., LEGIARTI000027566173, 2013-07-01 → 2016-08-10.
QPC = ("Dans sa décision n° 2015-500 QPC du 27 novembre 2015 (NOR: CSCX1529075S), le Conseil "
       "constitutionnel a déclaré le premier alinéa et la première phrase du deuxième alinéa de "
       "l'article L. 4614-13 du code du travail contraires à la Constitution. La déclaration "
       "d'inconstitutionnalité prend effet à compter du 1er janvier 2017 dans les conditions "
       "fixées au considérant 12.")
#: L. 138-10 CSS, LEGIARTI000053282712, 2025-12-31 → 2027-01-01 (dernier paragraphe).
MODIFIE = ("À compter du 1er janvier 2027, le présent article sera modifié par les dispositions "
           "résultant de l’article 28 de la loi n° 2023-1250 du 26 décembre 2023 modifiée.")
#: L. 911-8 CSS, LEGIARTI000027549338, en vigueur depuis le 2013-06-17.
DEUX_DATES = ("LOI n° 2013-504 du 14 juin 2013 art. 1 X : L'article L. 911-8 du code de la "
              "sécurité sociale entre en vigueur :\n\n1° Au titre des garanties liées aux risques "
              "portant atteinte à l'intégrité physique de la personne ou liés à la maternité, à "
              "compter du 1er juin 2014 ;\n\n2° Au titre des garanties liées au risque décès ou aux "
              "risques d'incapacité de travail ou d'invalidité, à compter du 1er juin 2015.")


def test_avertie_quand_le_nota_fixe_une_date_unique_posterieure():
    issue, x = application_a_la_date(_n(PENSIONS, "2026-11-04"), D("2026-12-07"))
    assert issue == "pas_encore_applicable"
    assert (x.date_application, x.forme.value, x.objet) == (D("2027-01-01"), "faits",
                                                            "pensions prenant effet")
    assert x.extrait == PENSIONS and (x.debut, x.fin) == (0, len(PENSIONS))
    assert x.source.endswith("décret n° 2026-1017 du 2 novembre 2026")
    assert x.element == "NOTA/CONTENU"
    # Le jour même, et après : déjà applicable ; avant son début : hors vigueur.
    assert application_a_la_date(_n(PENSIONS, "2026-11-04"), D("2027-01-01")) == (
        "deja_applicable", None)
    assert application_a_la_date(_n(PENSIONS, "2026-11-04"), D("2026-11-01"))[0] == "hors_vigueur"


@pytest.mark.parametrize("texte, du, au, at, attendu", [
    # Le texte cité n'existait pas à la date : il n'en différait pas l'application.
    (CFA, "2014-03-07", "2020-01-01", "2015-01-01", "texte_posterieur"),
    (ARRETE, "2013-06-29", None, "2015-01-01", "texte_posterieur"),
    # Le texte existe : la phrase maintient l'ancienne règle, pas l'application de celle-ci.
    (CFA, "2014-03-07", "2020-01-01", "2018-10-01", "maintien"),
    # L'arrêté existe ; la phrase dit sa portée (« pour les licenciements… »).
    (ARRETE, "2013-06-29", None, "2019-11-01", "pas_encore_applicable"),
    # L'application attend un décret dont la date n'est que le plafond : rien de daté
    # (DATA-23 ; avant, « et, au plus tard, à compter du » était lu comme un début : `decret`).
    (PLAFOND, "2015-01-01", "2018-01-01", "2015-01-01", "non_datee"),
    # Un décret et une date de début dans la même phrase : la condition 6 se tait toujours.
    ("Ces dispositions entrent en vigueur à une date fixée par décret, et au plus tôt le "
     "1er janvier 2016.", "2015-01-01", None, "2015-06-01", "decret"),
    # Après la fin de la vigueur : une décision d'inconstitutionnalité à effet différé.
    (QPC, "2013-07-01", "2016-08-10", "2015-01-01", "apres_la_fin"),
    # À la fin de la vigueur : la date de ce qui clôt la rédaction.
    (MODIFIE, "2025-12-31", "2027-01-01", "2026-12-07", "fin_de_vigueur"),
    # Plusieurs dates de début, même toutes postérieures : rien, sans deviner.
    (DEUX_DATES, "2013-06-17", None, "2014-01-01", "plusieurs_dates"),
    ("Ces dispositions entrent en vigueur à une date fixée par décret.", "2020-01-01", None,
     "2020-06-01", "non_datee"),
    ("Code de la sécurité sociale D712-8 : champ d'application.", "2020-01-01", None,
     "2020-06-01", "sans_forme"),
])
def test_les_cas_ou_l_avertissement_se_tait(texte, du, au, at, attendu):
    issue, x = application_a_la_date(_n(texte, du, au), D(at))
    assert issue == attendu
    assert (x is not None) == (attendu == "pas_encore_applicable")


def test_sans_nota_lu_rien():
    for statut in ("sans_nota", "non_lu", "absent"):
        n = Nota(node_id="legi_arti:X", statut=statut, en_vigueur_du=D("2020-01-01"))
        assert application_a_la_date(n, D("2020-06-01")) == (None, None)


@pytest.mark.parametrize("texte, attendu", [
    ("au IV de l'article 16 de l'ordonnance n° 2017-1385 du 22 septembre 2017", "2017-09-22"),
    ("l'arrêté du 21 octobre 2019 relatif à la dématérialisation", "2019-10-21"),
    ("Loi 99-1140 1999-12-29 art. 38 II", "1999-12-29"),
    ("Décret n°2014-1163 du 9 octobre 2014 art. 3", "2014-10-09"),
    # Sans date écrite : le 1er janvier de l'année du numéro, borne basse.
    ("Conformément au XI de l'article 102 de la loi n° 2025-1403, cet article", "2025-01-01"),
    ("Décret 92-332 art. 5", "1992-01-01"),
    # Le texte le plus récent : une rédaction réécrite par un texte postérieur.
    ("l'article 49 de l'ordonnance n° 2025-1247 du 17 décembre 2025 dans sa rédaction résultant "
     "de l'article 17 de l'ordonnance n° 2026-671 du 27 juillet 2026", "2026-07-27"),
    # Une date qui ne suit pas le nom du texte n'est pas la sienne.
    ("régies par le décret mentionné à l'article L. 311-39, à compter du 1er janvier 2027", None),
    ("Le présent article s'applique aux contrats conclus à compter du 1er janvier 2024.", None),
])
def test_texte_cite_le_plus_recent(texte, attendu):
    assert texte_cite_le_plus_recent(texte) == (D(attendu) if attendu else None)


# -- servi : L. 2253-3 en base --------------------------------------------------------


@pytest.fixture(scope="module")
def base(tmp_path_factory) -> Path:
    """L. 2253-1 à 3 et L. 132-23 (toutes leurs rédactions, LEGI), et un article KALI."""
    tmp = tmp_path_factory.mktemp("application")
    mirror = Mirror(tmp / "data")
    legi = TN._archive(Fond.LEGI, "LEGI_20261108-210452.tar.gz", "20261108-210452")
    fichiers = sorted((TN.FIXTURES / "articulation" / "legi").glob("*.xml")) + [
        TN.FIXTURES / "legi" / f"{CDT}_version.xml"]
    TN._tar(mirror.local_path(legi), TN._membres(CDT, fichiers))
    kali = TN._archive(Fond.KALI, "KALI_20261130-213442.tar.gz", "20261130-213442")
    TN._tar(mirror.local_path(kali), {
        "kali/global/article/KALI/ARTI/x/article.xml": (TN.FIXTURES / "article.xml").read_bytes()})
    db = tmp / "application.sqlite"
    build(fond=Fond.LEGI, db_path=db, mirror=mirror, archives=[legi], verbose=False)
    build(fond=Fond.KALI, db_path=db, mirror=mirror, archives=[kali], verbose=False)
    return db


@pytest.fixture
def sans_avertissement(monkeypatch):
    """Le code d'avant DATA-22 : `pit` ne lit pas le NOTA à la date."""
    def couper():
        monkeypatch.setattr(PointInTime, "pas_encore_applicable", lambda self, nid, at: None)
    return couper


AJOUTS = ("en vigueur au ", "seule une date d'application unique",
          "vue courte : `a_la_date.pas_encore_applicable`")


def retirer_ajouts(data: dict, version: str) -> dict:
    """La réponse sans les ajouts de DATA-22 : champ, avertissements, version."""
    d = copy.deepcopy(data)

    def nettoyer(x):
        if isinstance(x, dict):
            x.pop("pas_encore_applicable", None)
            for v in x.values():
                nettoyer(v)
        elif isinstance(x, list):
            for v in x:
                nettoyer(v)

    nettoyer(d)
    d["avertissements"] = [w for w in d["avertissements"] if not w.startswith(AJOUTS)]
    d["version"] = version
    return d


def _compact(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def test_pit_avertit_dans_la_fenetre_seulement(base):
    q = PointInTime(base)
    try:
        x = q.pas_encore_applicable(L2253_3, D("2017-12-25"))
        assert x.date_application == D("2018-01-01") and x.forme.value == "date"
        assert x.source == "IV de l'article 16 de l'ordonnance n° 2017-1385 du 22 septembre 2017"
        assert x.extrait.endswith("à compter du 1er janvier 2018.")
        # Le jour de l'application, et avant l'entrée en vigueur : rien.
        assert q.pas_encore_applicable(L2253_3, D("2018-01-01")) is None
        assert q.pas_encore_applicable(L2253_3, D("2017-12-21")) is None
        # La première rédaction finit avant le 1er janvier 2018 : rien (après la fin).
        assert q.pas_encore_applicable(L2253_3_V1, D("2017-10-01")) is None
        # Un filtre, jamais : la liste est la même.
        ids = [h.node_id for h in q.in_force(D("2017-12-25"), code=CDT, num="L2253-3")]
        assert ids == [L2253_3]
        kali = q.store.query("SELECT node_id FROM nodes WHERE fond = 'kali' AND kind = 'article'")
        assert q.pas_encore_applicable(kali[0]["node_id"], D("2010-01-01")) is None
    finally:
        q.close()


def test_lecture_avertit_et_ne_change_rien_d_autre(base, sans_avertissement):
    lec = Lecture(base)
    avec = lec.norme_a_date(D("2017-12-25"), code=CDT, num="L2253-3")
    lec.close()
    (a,) = avec.articles
    x = a.a_la_date.pas_encore_applicable
    assert (a.node_id, x.date_application) == (L2253_3, D("2018-01-01"))
    assert avec.version == VERSION_SORTIES_APPLICATION == "1.5"
    (w, silence) = [w for w in avec.avertissements if w.startswith(AJOUTS)]
    assert w.startswith("en vigueur au 2017-12-25, pas encore applicable d'après son NOTA : "
                        "application au 2018-01-01")
    # La date, la phrase et la provenance de la rédaction.
    assert x.extrait in w and L2253_3 in w
    assert a.provenance.sha256 in w and a.provenance.path_in_archive in w
    assert "plusieurs dates" in silence
    # Retirés les ajouts, la réponse est celle d'avant, à l'octet.
    sans_avertissement()
    lec = Lecture(base)
    sans = lec.norme_a_date(D("2017-12-25"), code=CDT, num="L2253-3")
    lec.close()
    assert sans.version == VERSION_SORTIES and sans.articles[0].a_la_date.pas_encore_applicable is None
    assert _compact(retirer_ajouts(json.loads(avec.model_dump_json()), VERSION_SORTIES)) == \
        _compact(json.loads(sans.model_dump_json()))
    assert avec.decompte == sans.decompte


def test_lecture_le_lendemain_de_l_application_rien(base):
    lec = Lecture(base)
    r = lec.norme_a_date(D("2018-01-01"), code=CDT, num="L2253-3")
    lec.close()
    assert r.version == VERSION_SORTIES
    assert "pas_encore_applicable" not in r.model_dump_json()
    assert not [w for w in r.avertissements if w.startswith(AJOUTS)]


def test_lire_article_historique_et_non_determinables(base):
    lec = Lecture(base)
    try:
        r = lec.lire_article(L2253_3, at=D("2017-12-25"))
        assert r.article.a_la_date.pas_encore_applicable.date_application == D("2018-01-01")
        assert r.version == VERSION_SORTIES_APPLICATION
        assert sum(w.startswith("en vigueur au ") for w in r.avertissements) == 1
        assert lec.lire_article(L2253_3).version == VERSION_SORTIES     # sans date : rien
        h = lec.historique_article(node_id=L2253_3, at=D("2017-12-25"))
        assert h.version == VERSION_SORTIES_APPLICATION
        averties = [x.node_id for c in h.chroniques for x in c.redactions
                    if x.a_la_date and x.a_la_date.pas_encore_applicable]
        assert averties == [L2253_3]
        n = lec.non_determinables(D("2017-12-25"), code=CDT, num="L2253-3")
        assert n.articles == [] and n.version == VERSION_SORTIES_APPLICATION
    finally:
        lec.close()


def test_ligne_de_commande_et_outil_mcp(base):
    args = ["pit", "--code", CDT, "--num", "L2253-3", "--at", "2017-12-25"]
    texte = FG._cli(base, *args)
    assert "⚠ en vigueur, pas encore applicable : application au 2018-01-01 d'après son NOTA" in texte
    assert "provenance : LEGI_20261108-210452.tar.gz" in texte
    court = json.loads(FG._cli(base, *args, "--json", "--court"))
    assert court["version"] == "1.5"
    # Vue courte : la date et la forme ; la phrase et la provenance, dans l'avertissement.
    assert court["articles"][0]["a_la_date"]["pas_encore_applicable"] == {
        "date_application": "2018-01-01", "forme": "date"}
    assert any(w.startswith("vue courte : `a_la_date.pas_encore_applicable`")
               for w in court["avertissements"])
    from juris.serve.outils import schema_sortie
    from juris.query.sorties import ReponseNorme
    requis = schema_sortie(ReponseNorme)["$defs"]["PasEncoreApplicable"]["required"]
    assert set(requis) <= set(court["articles"][0]["a_la_date"]["pas_encore_applicable"])
    complet = json.loads(FG._cli(base, *args, "--json"))
    assert complet["articles"][0]["a_la_date"]["pas_encore_applicable"]["extrait"].startswith(
        "Conformément au IV de l'article 16 de l'ordonnance n° 2017-1385")
    srv = Service(base)
    try:
        r = srv.appeler("norme_a_date", {"date": "2017-12-25", "code": CDT, "num": "L2253-3"})
    finally:
        srv.close()
    assert not r.erreur
    # L'outil rend la réponse de la ligne de commande `--json --court`, à l'octet.
    assert FG.masquer(r.texte) == FG.masquer(FG._cli(base, *args, "--json", "--court"))
    lire = FG._cli(base, "lire", L2253_3, "--at", "2017-12-25")
    assert "⚠ en vigueur, pas encore applicable : application au 2018-01-01" in lire


# -- servi : 72 D ter du CGI, et les sorties d'avant ------------------------------------


@pytest.fixture(scope="module")
def base_cgi(tmp_path_factory) -> Path:
    return FG.construire_base_cgi(tmp_path_factory.mktemp("application_cgi"))


@pytest.fixture(scope="module")
def base_serveur(tmp_path_factory) -> Path:
    return FG.construire_base_serveur(tmp_path_factory.mktemp("application_srv") / "juris.sqlite")


def test_cgi_72_d_ter_exercices_ouverts(base_cgi, sans_avertissement):
    """72 D ter, rédaction du 30 décembre 2014 : « s'appliquent aux exercices ouverts à
    compter du 1er janvier 2015 ». Avertie les 30 et 31 décembre 2014, puis plus."""
    args = ["pit", "--code", CGI, "--num", "72 D ter", "--at", "2014-12-31", "--json", "--court"]
    avec = json.loads(FG._cli(base_cgi, *args))
    (a,) = [x for x in avec["articles"] if x["node_id"] == D72_TER]
    x = a["a_la_date"]["pas_encore_applicable"]
    assert (x["date_application"], x["forme"], x["objet"]) == ("2015-01-01", "faits",
                                                               "exercices ouverts")
    assert avec["version"] == "1.5"
    jour = json.loads(FG._cli(base_cgi, *args[:-3], "2015-01-01", "--json", "--court"))
    assert jour["version"] == VERSION_SORTIES and "pas_encore" not in json.dumps(jour)
    # Avec un fait générateur, la même réponse porte `au_fait` en plus ; version 1.5.
    fait = json.loads(FG._cli(base_cgi, *args, "--fait-generateur", "exercice_clos:2015-12-31"))
    assert fait["version"] == "1.5" and fait["articles"][0]["au_fait"]
    # Retirés les ajouts : la réponse du code d'avant (même sérialisation que la commande).
    sans_avertissement()
    lec = Lecture(base_cgi)
    sans = serialiser(lec.norme_a_date(D("2014-12-31"), code=CGI, num="72 D ter"), court=True)
    lec.close()
    assert FG.masquer(_compact(retirer_ajouts(avec, VERSION_SORTIES))) == FG.masquer(sans)


def test_sorties_sans_redaction_concernee_identiques_a_l_octet(base_cgi, base_serveur):
    """Critère de DATA-22 : les commandes et outils de `sorties_avant.json` (code d'avant
    DATA-16) ne touchent aucune rédaction concernée, et rendent le même octet."""
    avant = json.loads((FG.FIX / "sorties_avant.json").read_text("utf-8"))
    vus = set()
    for nom, quelle, args in FG.COMMANDES_AVANT:
        sortie = FG.masquer(FG._cli(base_cgi if quelle == "cgi" else base_serveur, *args))
        assert "pas encore applicable" not in sortie and "pas_encore" not in sortie, nom
        assert sortie == avant[nom], nom
        vus.add(nom)
    for nom, quelle, outil, arguments in FG.OUTILS_AVANT:
        srv = Service(base_cgi if quelle == "cgi" else base_serveur)
        try:
            r = srv.appeler(outil, arguments)
        finally:
            srv.close()
        assert "pas_encore" not in r.texte, nom
        assert FG.masquer(r.texte) == avant[nom], nom
        vus.add(nom)
    assert vus == set(avant)


def test_mesure_par_code_et_par_date(base_cgi):
    import sqlite3
    con = sqlite3.connect(base_cgi.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        m = nt.mesure_avertissement(con, [D("2014-12-31"), D("2015-06-01")], exemples=-1)
    finally:
        con.close()
    a, b = m[CGI]["dates"]["2014-12-31"], m[CGI]["dates"]["2015-06-01"]
    assert m[CGI]["titre"] == "Code général des impôts"
    assert a["averties"] == 1 and a["exemples"][0]["node_id"] == D72_TER
    assert a["en_vigueur"] >= a["avec_nota"] >= sum(a["par_issue"].values())
    assert b["averties"] == 0 and "pas_encore_applicable" not in b["par_issue"]
