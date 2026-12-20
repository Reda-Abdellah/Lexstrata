"""Articulation loi, branche, entreprise à une date (DATA-11).

Fixtures réelles figées, tirées telles quelles des archives DILA :

* `fixtures/articulation/legi/` : toutes les rédactions de L. 2253-1 à
  L. 2253-3 et de l'ancien L. 132-23 ; les rédactions des articles que les
  matières citent, en vigueur aux dates des tests ; quelques rédactions de
  L. 212-15-3 (ancien code, forfait) et de L. 3121-44 (instantané LEGI du
  8 novembre 2026 et deltas jusqu'au 4 décembre) ;
* `fixtures/articulation/kali/` : onze articles KALI, un par cas
  (`Freemium_kali_global_20261108-140000.tar.gz`) ;
* le texte du code, `fixtures/legi/LEGITEXT000006072050_version.xml`.

Les conteneurs des banques (IDCC 2120 et accord TI de 1975, même brochure)
sont ceux de DATA-05 ; les articles qu'on leur ajoute sont synthétiques et
le disent.
"""
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from datetime import date, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from juris.cookbook.run import build
from juris.cookbook.stages import stage4_renvois as s4
from juris.cookbook.stages.stage1_kali import KaliParser
from juris.cookbook.store import Store
from juris.corpus.dila import Archive, Mirror
from juris.query import articulation as ar
from juris.query.articulation_sorties import CAUSES_NON_RATTACHE, RAISONS_ECARTE, DecompteArticulation
from juris.schemas.common import EdgeKind, Fond, LegalState, NodeKind, Provenance, Validity
from juris.schemas.norm import NormEdge, NormNode, Scope

FIXTURES = Path(__file__).parent / "fixtures"
ART = FIXTURES / "articulation"
CDT = "LEGITEXT000006072050"
TEXT_DIR = f"legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/07/20/{CDT}"
D = date.fromisoformat

L2253_1_2018 = "legi_arti:LEGIARTI000036761771"
L2253_2_2018 = "legi_arti:LEGIARTI000036761762"
L2253_3_2017 = "legi_arti:LEGIARTI000036262236"
L2253_3_2008 = "legi_arti:LEGIARTI000006901776"
L2253_3_2016 = "legi_arti:LEGIARTI000033023203"
L132_23_2004 = "legi_arti:LEGIARTI000006646417"
L132_23_1982 = "legi_arti:LEGIARTI000006646416"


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


@pytest.fixture(scope="module")
def base(tmp_path_factory) -> Path:
    """LEGI (les articles d'articulation et ce que leurs matières citent), puis KALI."""
    tmp = tmp_path_factory.mktemp("articulation")
    mirror = Mirror(tmp / "data")
    legi = _archive(Fond.LEGI, "LEGI_20261108-210452.tar.gz", "20261108-210452")
    members = {f"{TEXT_DIR}/article/LEGI/ARTI/00/00/00/00/00/{p.name}": p.read_bytes()
               for p in sorted((ART / "legi").glob("*.xml"))}
    members[f"{TEXT_DIR}/texte/version/{CDT}.xml"] = (
        FIXTURES / "legi" / f"{CDT}_version.xml").read_bytes()
    _tar(mirror.local_path(legi), members)
    kali = _archive(Fond.KALI, "KALI_20261130-213442.tar.gz", "20261130-213442")
    _tar(mirror.local_path(kali), {f"kali/global/article/KALI/ARTI/x/{p.name}": p.read_bytes()
                                   for p in sorted((ART / "kali").glob("*.xml"))})
    db = tmp / "articulation.sqlite"
    build(fond=Fond.LEGI, db_path=db, mirror=mirror, archives=[legi], verbose=False)
    build(fond=Fond.KALI, db_path=db, mirror=mirror, archives=[kali], verbose=False)
    return db


@pytest.fixture(scope="module")
def art(base):
    a = ar.Articulation(base)
    yield a
    a.close()


def _texte(art, node_id):
    return art.db.execute("SELECT text FROM nodes WHERE node_id = ?", (node_id,)).fetchone()[0]


# -- lecture des blocs, sur les rédactions réelles -----------------------------


def test_l2253_1_depuis_2018_une_liste_de_treize_matieres_ou_la_branche_prevaut(art):
    texte = _texte(art, L2253_1_2018)
    blocs, autres = ar.lire_blocs(texte)
    assert autres == []
    (b,) = blocs
    assert (b.forme, b.regle) == ("liste", "branche_prevaut")
    assert "prévalent sur la convention d'entreprise" in b.indice
    assert [m.numero for m in b.matieres] == list(range(1, 14))
    assert [m.theme for m in b.matieres][:2] == ["salaires_minima", "classifications"]
    # Chaque libellé se relit dans la rédaction par son empan.
    for m in b.matieres:
        assert texte[m.debut:m.fin] == m.libelle
    six = b.matieres[5]
    assert [r.num for r in six.references] == [
        "L3121-14", "L3121-44", "L3122-16", "L3123-19", "L3123-21", "L3123-22"]
    # Le 5° cite un autre code, nommé : pas le Code du travail.
    assert [(r.num, r.rattachement) for r in b.matieres[4].references] == [("L912-1", "autre_code")]
    # La clause est l'alinéa qui introduit la liste et celui qui la suit.
    assert any(texte[d:f].startswith("Dans les matières énumérées au 1° à 13°") for d, f in b.alineas)


def test_l2253_2_et_l2253_3_depuis_2017(art):
    (b,) = ar.lire_blocs(_texte(art, L2253_2_2018))[0]
    assert (b.forme, b.regle, len(b.matieres)) == ("liste", "branche_peut_se_reserver", 4)
    assert b.matieres[3].theme == "primes_travaux_dangereux"
    # L'alinéa sur l'équivalence des garanties suit la liste : il est dans la clause.
    assert len(b.alineas) == 2
    (r,) = ar.lire_blocs(_texte(art, L2253_3_2017))[0]
    assert (r.forme, r.regle, r.matieres) == ("residuel", "entreprise_prevaut", [])
    assert r.renvoie_a == ["L2253-1", "L2253-2"]


def test_avant_2017_une_enumeration_et_un_alinea_residuel(art):
    # L. 2253-3 recodifié (2008) : « En matière de salaires minima, de
    # classifications, de garanties collectives complémentaires … et de
    # mutualisation des fonds de la formation professionnelle, … ne peut
    # comporter des clauses dérogeant » ; puis « Dans les autres matières ».
    liste, residuel = ar.lire_blocs(_texte(art, L2253_3_2008))[0]
    assert (liste.forme, liste.regle) == ("liste", "entreprise_ne_peut_deroger")
    assert [m.libelle for m in liste.matieres][:2] == ["salaires minima", "classifications"]
    assert [m.numero for m in liste.matieres] == [None] * 4
    assert (residuel.forme, residuel.regle) == (
        "residuel", "entreprise_peut_deroger_sauf_clause_contraire")
    # 2016 : la pénibilité (une subdivision citée, non dépliée) et l'égalité professionnelle.
    liste16 = ar.lire_blocs(_texte(art, L2253_3_2016))[0][0]
    assert [m.theme for m in liste16.matieres] == [
        "salaires_minima", "classifications", "garanties_collectives", "penibilite",
        "egalite_professionnelle", "mutualisation_formation"]
    assert liste16.matieres[3].subdivisions == ["titre VI du livre Ier de la quatrième partie"]
    assert [r.num for r in liste16.matieres[4].references] == ["L2241-3"]
    # Ancien L. 132-23 (2004) : la même forme, troisième alinéa.
    liste04 = ar.lire_blocs(_texte(art, L132_23_2004))[0][0]
    assert [m.alinea for m in liste04.matieres] == [3] * 4
    assert liste04.matieres[3].theme == "mutualisation_formation"     # « livre IX du présent code »


def test_sans_liste_avant_2004_et_entre_2008_et_2017(art):
    blocs, autres = ar.lire_blocs(_texte(art, L132_23_1982))
    assert blocs == [] and len(autres) == 2
    assert ar.lire_blocs(_texte(art, "legi_arti:LEGIARTI000006901774"))[0] == []


def test_role_de_la_citation_dans_la_matiere():
    onze = ("Les modalités selon lesquelles la poursuite des contrats de travail est organisée "
            "entre deux entreprises lorsque les conditions d'application de l'article L. 1224-1 ne "
            "sont pas réunies ;")
    assert ar.role_de_la_citation(onze, 0, onze.index("L. 1224-1")) == "condition"
    dix = ("Les conditions et les durées de renouvellement de la période d'essai mentionnées à "
           "l'article L. 1221-21 du code du travail ;")
    assert ar.role_de_la_citation(dix, 0, dix.index("L. 1221-21")) == "objet"


# -- régime à une date --------------------------------------------------------


@pytest.mark.parametrize("quand, attendu", [
    ("2003-01-01", {"L132-23": []}),
    ("2005-01-01", {"L132-23": [("liste", 4), ("residuel", 0)]}),
    ("2010-01-01", {"L2253-1": [], "L2253-2": [], "L2253-3": [("liste", 4), ("residuel", 0)]}),
    ("2017-01-01", {"L2253-1": [], "L2253-2": [], "L2253-3": [("liste", 6), ("residuel", 0)]}),
    ("2018-01-01", {"L2253-1": [("liste", 13)], "L2253-2": [("liste", 4)],
                    "L2253-3": [("residuel", 0)]}),
    ("2020-01-01", {"L2253-1": [("liste", 13)], "L2253-2": [("liste", 4)],
                    "L2253-3": [("residuel", 0)]}),
])
def test_les_blocs_se_lisent_a_la_date(art, quand, attendu):
    r = art.regime(D(quand))
    assert {a.num: [(b.forme, len(b.matieres)) for b in a.blocs] for a in r.articles} == attendu


def test_regime_porte_provenance_nota_et_limites(art):
    r = art.regime(D("2020-01-01"))
    l1 = next(a for a in r.articles if a.num == "L2253-1")
    assert l1.redaction.node_id == L2253_1_2018
    assert l1.redaction.provenance.sha256 and l1.redaction.provenance.archive
    assert l1.redaction.niveau == "loi"
    assert l1.redaction.a_la_date.vigueur == "en_vigueur"
    assert r.articles_hors_vigueur == ["L132-23"]
    m = l1.blocs[0].matieres[0]
    assert (m.cle, m.numero, m.span.node_id) == ("L2253-1:1", 1, L2253_1_2018)
    l2 = next(a for a in r.articles if a.num == "L2253-2")
    assert "1er janvier 2019" in l2.nota.texte          # NOTA lu en base (DATA-13)
    assert l2.nota.provenance and l2.nota.provenance.sha256
    l3 = next(a for a in r.articles if a.num == "L2253-3")
    assert "1er janvier 2018" in l3.nota.texte
    assert l3.nota.date_application == date(2018, 1, 1)
    assert l3.nota.application_differee is True          # en vigueur le 2017-12-22, appliquée en 2018
    assert any("ordonnance n° 2017-1385" in x for x in r.limites)
    assert ar.LIMITE_ORDONNANCE_2017 not in art.regime(D("2010-01-01")).limites


@pytest.mark.parametrize("quand, attendu", [
    ("2003-01-01", False), ("2004-05-04", False), ("2004-05-05", True), ("2010-01-01", True),
    ("2017-09-23", True), ("2017-09-24", False), ("2020-01-01", False)])
def test_article_45_de_la_loi_de_2004_dans_les_limites(art, quand, attendu):
    # DATA-21 : du 5 mai 2004 au 23 septembre 2017, l'article 45 de la loi n° 2004-391
    # (hors du code) ; ensuite, sa suite est le II de l'article 16 de l'ordonnance,
    # dans le NOTA de L. 2253-2.
    lim = art.regime(D(quand)).limites
    assert (ar.LIMITE_LOI_2004_ART45 in lim) is attendu
    if attendu:
        assert ar.LIMITE_ORDONNANCE_2017 not in lim
        assert "valeur hiérarchique" in lim[0] and "ne dit pas" in lim[0]


def test_articles_cites_lus_a_la_date(art):
    l1 = next(a for a in art.regime(D("2020-01-01")).articles if a.num == "L2253-1")
    cites = {m.cle: m.articles_cites for m in l1.blocs[0].matieres}
    (css,) = cites["L2253-1:5"]
    assert (css.num, css.code, css.statut, css.code_nomme) == (
        "L912-1", ar.CODE_SECURITE_SOCIALE, "hors_base", "autre_code")
    l3121_44 = next(c for c in cites["L2253-1:6"] if c.num == "L3121-44")
    assert (l3121_44.statut, l3121_44.redaction, l3121_44.code_nomme) == (
        "resolu", "legi_arti:LEGIARTI000033020295", "present_code")
    (l1224,) = cites["L2253-1:11"]
    assert l1224.role == "condition"
    # En 2017, le 7° citait L. 1242-13 ; depuis le 22 décembre 2017, L. 1243-13.
    l1_2017 = next(a for a in art.regime(D("2017-10-01")).articles if a.num == "L2253-1")
    sept = {m.cle: m for m in l1_2017.blocs[0].matieres}["L2253-1:7"]
    assert "L1242-13" in [c.num for c in sept.articles_cites]


# -- rattachement -------------------------------------------------------------


@pytest.fixture(scope="module")
def rattaches(art):
    res = art.rattacher(art._articles_en_vigueur("2020-01-01"), "2020-01-01")
    return {nid.split(":")[1]: r for nid, r in res.items()}


def _m(r):
    return sorted((x.matiere, x.methode) for x in r.rattachements)


def test_renvoi_meme_redaction(rattaches):
    # Propreté (3043), accord du 19 septembre 2018 : délai de carence entre CDD.
    r = rattaches["KALIARTI000038184147"]
    assert ("L2253-1:7", "renvoi") in _m(r)
    x = next(x for x in r.rattachements if x.matiere == "L2253-1:7")
    assert (x.via, x.continuite, x.article_de_la_matiere) == ("chronique", "meme_redaction", x.num_cite)
    assert x.redaction_visee == x.redaction_de_la_matiere


def test_renvoi_dans_une_note_d_extension(rattaches):
    # Sport (3090), art. 8.10 : « (1) Alinéa étendu sous réserve qu'un accord … la
    # période de référence mentionnée à l'article L. 3121-44 ».
    (x,) = rattaches["KALIARTI000038665863"].rattachements
    assert (x.matiere, x.methode, x.num_cite, x.dans_note_d_extension) == (
        "L2253-1:6", "renvoi", "L3121-44", True)
    assert x.span is not None


def test_renvoi_rompu_numero_reemploye(rattaches):
    # Syntec (1486), accord du 22 juin 1999 : cite l'ancien L. 212-15-3 (forfait),
    # repris par L. 3121-44, qui depuis 2016 règle autre chose (aménagement sur une
    # période supérieure à la semaine) dans une autre subdivision.
    r = rattaches["KALIARTI000005851638"]
    assert (r.rattachements, r.cause) == ([], "renvoi_rompu")


def test_ecartes_pour_raison_connue(rattaches):
    assert rattaches["KALIARTI000005851873"].cause == "texte_d_arrete"   # arrêté (Syntec)
    assert rattaches["KALIARTI000005816799"].cause == "texte_d_arrete"
    # « Verrouillage de l'accord dans le cadre de l'article L. 2253-2 » (2148) :
    # clause d'articulation, jamais rattachée par renvoi ; son accord (« … gestion
    # des parcours des porteurs de mandat ») la rattache par le titre au 3° de L. 2253-2.
    v = rattaches["KALIARTI000038418146"]
    assert v.clause_d_articulation
    assert _m(v) == [("L2253-2:3", "titre")]
    # CPPNI (2075) : ses renvois touchent au moins trois matières, sans citer L. 2253-x.
    assert rattaches["KALIARTI000039218852"].cause == "clause_d_articulation"


def test_lien_vers_un_autre_code_et_titres(rattaches):
    # « Désignation des organismes assureurs » (1486) : lien de la source vers
    # L. 912-1 du code de la sécurité sociale, que cite le 5°.
    assert _m(rattaches["KALIARTI000027757131"]) == [("L2253-1:5", "lien_autre_code")]
    # Titre du texte : « Accord du 5 avril 2018 relatif aux salaires minima garantis… ».
    (x,) = rattaches["KALIARTI000037433696"].rattachements
    assert (x.matiere, x.methode, x.ou) == ("L2253-1:1", "titre", "texte")
    # Titre de l'article : « … changement de prestataire (ex-annexe VII) » (propreté).
    (x,) = rattaches["KALIARTI000027172504"].rattachements
    assert (x.matiere, x.methode, x.ou) == ("L2253-1:11", "titre", "article")
    # Un renvoi l'emporte sur le titre pour la même matière : un seul rattachement.
    assert _m(rattaches["KALIARTI000036915958"]) == [("L2253-1:6", "renvoi")]


def test_lexique_et_expressions():
    assert ar.themes_du_titre("Accord du 15 avril 2019 relatif aux salaires minima") == {
        "salaires_minima": r"salaires? minim(?:a|um|aux|ums)\b"}
    assert "periode_essai" in ar.themes_du_titre("Renouvellement de la période d'essai")
    assert ar.themes_du_titre("Période d'essai") == {}            # le 10° ne vise que le renouvellement
    # Faux positifs relevés à l'échantillon, écartés.
    assert ar.themes_du_titre("Négociation dans les entreprises dépourvues de délégués "
                              "syndicaux") == {}
    assert ar.themes_du_titre("Avis d'interprétation relatif au délai de carence en cas de "
                              "maladie") == {}
    assert ar.themes_du_titre("Prime de salissure et de décrassage") == {}
    assert ar.themes_du_titre("Travail de nuit") == {}
    assert ar.est_article_de_forme("Dépôt et extension")
    assert not ar.est_article_de_forme("Salaires minima conventionnels")
    assert ar.expression_de_primaute("Le présent avenant a un caractère impératif. Il ne peut "
                                     "pas y être dérogé")[2].endswith("caractère impératif")
    assert ar.expression_de_primaute("procéder au verrouillage des systèmes de sécurité") is None
    assert ar.expression_de_primaute("absences motivées par des obligations de caractère "
                                     "impératif") is None
    # ACCES-04 : le niveau se lit en base (`nodes.niveau`), plus sur la lettre du numéro.
    assert not hasattr(ar, "niveau_du_code")


CCN = "Convention collective nationale de test"


def test_mutualisation_seule_exige_un_contexte_de_formation(art):
    # DATA-21 : « mutualisation » seul désigne surtout celle des risques de prévoyance ;
    # le 4° de L. 2253-1 ne vise que celle des fonds de la formation professionnelle.
    # Titres réels du fonds (EVAL-03, A019, A129, A139 ; §2.8 de docs/02).
    arts = [
        ar._Article("t:prev", "Réexamen des conditions d'organisation de la mutualisation",
                    [CCN, "Avenant n° 23 du 28 juin 2006 relatif à la prévoyance"], "…"),
        ar._Article("t:inapt", None, [CCN, "Accord du 25 juin 2025 relatif à la cotisation "
                    "patronale destinée à financer un fonds de mutualisation de l'inaptitude"], "…"),
        ar._Article("t:form", "Mutualisation des fonds collectés",
                    [CCN, "Accord du 26 mars 2012 relatif à la formation professionnelle tout au "
                          "long de la vie"], "…"),
        ar._Article("t:opca", None, [CCN, "Accord du 7 juin 2006 relatif au protocole de "
                    "fonctionnement OPCAREG", "TITRE III : Les règles de mutualisation et de "
                    "détermination des fonds affectés aux entreprises"], "…"),
        ar._Article("t:info", "Information préalable", [CCN, "Protocole relatif à "
                    "l'instauration d'un mécanisme de mutualisation financière entre le régime "
                    "de prévoyance et le régime de frais de santé"], "…"),
    ]

    def themes(a):
        return {nid: sorted({x.theme for x in r.rattachements}) for nid, r in
                a.rattacher(arts, "2020-01-01").items()}

    assert themes(art) == {"t:prev": ["garanties_collectives"], "t:inapt": [],
                           "t:form": ["mutualisation_formation"],
                           "t:opca": ["mutualisation_formation"],
                           "t:info": ["garanties_collectives"]}   # « information » n'est pas « formation »
    # Le lexique d'avant DATA-21, pour la mesure : le motif seul rattachait tout.
    avant = ar.Articulation(art.pit, contexte_requis={})
    assert themes(avant) == {"t:prev": ["garanties_collectives", "mutualisation_formation"],
                             "t:inapt": ["mutualisation_formation"],
                             "t:form": ["mutualisation_formation"],
                             "t:opca": ["mutualisation_formation"],
                             "t:info": ["garanties_collectives", "mutualisation_formation"]}
    # Un motif propre à la formation n'a pas besoin de contexte.
    assert ar.themes_du_titre("Adhésion à l'OPCO") == {"mutualisation_formation": r"\bopco\b"}


@pytest.mark.parametrize("titre, chemin, texte, attendu", [
    ("Dépôt et extension", [], None, "article"),
    ("Révision et dénonciation", [], None, "article"),
    ("Article 3 : Durée de l'accord", [], None, "article"),
    ("Durée d'application", [], None, "article"),
    ("Mise en œuvre de l'accord", [], None, "article"),
    ("Champ d'application territorial", [], None, "article"),
    # Ambigus : la matière, pas la procédure de l'accord (vérité du banc, fonds).
    ("Durée hebdomadaire de travail des salariés à temps partiel", [], None, None),
    ("Révision du choix de l'organisme assureur", [], None, None),
    ("Révision du barème des salaires minima garantis", [], None, None),
    ("Mise en place d'un fonds de solidarité", [], None, None),
    ("Adhésion du salarié", [], None, None),
    ("Extension de la garantie frais de santé aux ayants droit du salarié", [], None, None),
    # Sans titre : la section la plus proche.
    (None, [CCN, "Avenant du 2 avril 2002 relatif aux classifications", "Préambule"], "Les "
     "organisations signataires constatent que la grille n'est plus adaptée", "section"),
    (None, [CCN, "Accord", "Titre VIII Date d'effet, durée, révision, dénonciation"], "…",
     "section"),
    (None, [CCN, "Accord", "4. Dénonciation"], "…", "section"),
    ("Modification du tableau des garanties frais de santé", [CCN, "Avenant", "Préambule"],
     "Le tableau figurant à l'article 6.4 est remplacé", None),
    (None, [CCN, "Accord", "Titre II : Durée et aménagement du temps de travail"],
     "La durée hebdomadaire est fixée à 35 heures.", None),
    # Sans titre ni section : les premiers mots.
    (None, [CCN, "Lorraine Avenant du 23 janvier 2008 relatif aux salaires minima"],
     "Les parties signataires demandent l'extension du présent accord.", "premiers_mots"),
    (None, [CCN, "Accord"], "Le présent accord sera déposé, en deux exemplaires…",
     "premiers_mots"),
    (None, [CCN, "Accord"], "Les dispositions du présent avenant prendront effet le 1er "
     "janvier 2014.", "premiers_mots"),
    (None, [CCN, "Avenant"], "Vu le code de la sécurité sociale, notamment l'article L. 912-1 ;",
     "premiers_mots"),
    ("Article 2", [CCN, "Accord"], "Toute organisation syndicale non signataire du présent "
     "accord pourra y adhérer.", "premiers_mots"),
    (None, [CCN, "Accord relatif aux salaires"], "Les salaires minima sont fixés comme suit, "
     "à compter du 1er janvier 2020.", None),
])
def test_clause_de_forme_par_titre_section_ou_premiers_mots(titre, chemin, texte, attendu):
    f = ar.forme_de_l_article(titre, chemin, texte)
    assert (f[0] if f else None) == attendu


def test_concorde_avec_cibles_a_la_date(art, rattaches):
    # La lecture à la date de l'étage 4 et celle du rattachement désignent le même article.
    x = next(x for x in rattaches["KALIARTI000038665863"].rattachements)
    cibles = s4.cibles_a_la_date(art.db, "kali_arti:KALIARTI000038665863", "2020-01-01")
    assert any(x.redaction_de_la_matiere in c["en_vigueur"] for c in cibles)


# -- la chaîne ----------------------------------------------------------------


def test_chaine_par_matiere(art):
    c = art.chaine(D("2020-01-01"), "3043", matiere="L2253-1:7")
    assert [m.cle for m in c.matieres] == ["L2253-1:7"]
    assert [(b.article, b.regle) for b in c.blocs] == [("L2253-1", "branche_prevaut")]
    assert [x.num for x in c.loi] == ["L1242-8", "L1243-13", "L1244-3", "L1244-4", "L1251-12",
                                      "L1251-35", "L1251-36", "L1251-37"]
    (b,) = c.branche
    assert b.node_id == "kali_arti:KALIARTI000038184147"
    assert b.a_la_date.vigueur == "en_vigueur" and b.a_la_date.opposabilite is not None
    assert b.provenance.sha256
    # ACCES-04 : niveau lu en base, lien à la convention dit (son propre IDCC).
    assert b.niveau == "branche"
    assert (b.rattachement.type, b.rattachement.idcc, b.rattachement.origine) == (
        "conteneur", "3043", "CONTEXTE/CONTENEUR@cid")
    assert b.rattachement.critere_application is True
    d = c.decompte
    assert (d.articles_en_vigueur, d.rattaches, d.rattaches_a_d_autres_matieres) == (2, 1, 1)
    assert d.en_vigueur_par_rattachement == {"conteneur": 2, "texte_attache": 0}
    assert d.rattaches_par_rattachement == {"conteneur": 1, "texte_attache": 0}
    assert (d.clauses_listees, d.clauses_affichees) == (len(c.clauses_d_articulation),) * 2
    assert set(d.non_rattaches) == set(CAUSES_NON_RATTACHE)
    assert d.niveau_entreprise == "non_ingere"
    assert c.accords_ti is None and d.accords_ti_lies is None      # base sans conteneurs
    assert "Pas de conseil juridique" in c.portee


def test_chaine_par_article_du_code(art):
    c = art.chaine(D("2020-01-01"), "1486", article="L. 3121-44")
    assert [m.cle for m in c.matieres] == ["L2253-1:6"]
    assert [x.node_id for x in c.loi] == ["legi_arti:LEGIARTI000033020295"]
    assert c.branche == []
    d = c.decompte
    assert d.rattaches_a_d_autres_matieres is None
    assert (d.non_rattaches["renvoi_rompu"], d.ecartes["texte_d_arrete"]) == (1, 1)
    # La clause de désignation (lien vers L. 912-1 CSS) n'est pas une clause d'articulation.
    assert c.clauses_d_articulation == []


def test_chaine_par_theme_et_matiere_absente_a_la_date(art):
    c = art.chaine(D("2010-01-01"), "3043", matiere="salaires_minima")
    assert [m.cle for m in c.matieres] == ["L2253-3:al1.1"]
    assert c.blocs[0].regle == "entreprise_ne_peut_deroger"
    c = art.chaine(D("2010-01-01"), "3043", matiere="duree_du_travail")
    assert c.matieres == [] and [b.forme for b in c.blocs] == ["residuel"]
    assert any("aucun article d'articulation ne liste" in a for a in c.avertissements)


def test_chaine_refuse_une_demande_mal_formee(art):
    with pytest.raises(ValueError):
        art.chaine(D("2020-01-01"), "3043")
    with pytest.raises(ValueError):
        art.chaine(D("2020-01-01"), "3043", matiere="L2253-1:6", article="L3121-44")
    with pytest.raises(ValueError, match="L2253-1:13"):
        art.chaine(D("2020-01-01"), "3043", matiere="L2253-1:14")
    with pytest.raises(ValueError):
        art.chaine(D("2020-01-01"), "3043", article="L9999-99")
    # Un autre code (L. 912-1 de la sécurité sociale, DATA-14) se nomme ; absent de
    # cette base de fixture, il rend une erreur qui le dit, jamais une liste vide.
    with pytest.raises(ValueError, match="absent de la base"):
        art.chaine(D("2020-01-01"), "1486", article="L912-1", code="LEGITEXT000006073189")
    with pytest.raises(ValueError, match="dans le code LEGITEXT000006072050"):
        art.chaine(D("2020-01-01"), "1486", article="L912-1")
    with pytest.raises(ValueError, match="`code` ne vaut qu'avec `article`"):
        art.chaine(D("2020-01-01"), "1486", matiere="L2253-1:5", code="LEGITEXT000006072050")


def test_decompte_refuse_une_partition_fausse():
    champs = dict(date=D("2020-01-01"), articles_en_vigueur=10, rattaches=2,
                  rattaches_vigueur_non_determinable=0, affiches=2, par_methode={},
                  rattaches_a_d_autres_matieres=3,
                  ecartes={k: 0 for k in RAISONS_ECARTE},
                  non_rattaches={k: 1 for k in CAUSES_NON_RATTACHE},
                  vigueur_non_determinable={"chevauchement": 1}, opposabilite_non_determinable=0,
                  articles_cites_non_resolus=0, accords_ti_lies=None, accords_ti_non_situes=None,
                  niveau_entreprise="non_ingere")
    DecompteArticulation(**champs)                                      # 2 + 3 + 4 + 1 = 10
    with pytest.raises(ValidationError):
        DecompteArticulation(**{**champs, "rattaches": 3})
    with pytest.raises(ValidationError):
        DecompteArticulation(**{**champs, "non_rattaches": {"sans_indice": 4}})


def test_mesure_reste_executable(art):
    m = art.mesure([D("2020-01-01")])["2020-01-01"]
    assert (m["articles_en_vigueur"], m["rattaches"]) == (11, 7)
    assert m["ecartes"] == {"texte_d_arrete": 2, "clause_d_articulation": 1}
    assert m["non_rattaches"] == {"renvoi_rompu": 1, "renvois_ailleurs": 0,
                                  "renvois_non_resolus": 0, "sans_indice": 0}
    assert m["par_methode_exclusif"] == {"renvoi": 3, "lien_autre_code": 1, "titre": 3}
    assert m["renvois_continuite"] == {"chronique:meme_redaction": 5}
    # Partition : rattachés + écartés + non rattachés = en vigueur.
    assert m["rattaches"] + sum(m["ecartes"].values()) + sum(m["non_rattaches"].values()) == 11
    # DATA-21 : la mesure du motif à contexte reste exécutable (aucun titre de
    # mutualisation dans la base de test).
    mm = art.mesure_motif([D("2020-01-01")])["2020-01-01"]
    assert (mm["motif_seul_avant"], mm["motif_seul_ecartes"], mm["autres_perdus"]) == (0, 0, 0)
    with pytest.raises(ValueError):
        art.mesure_motif([D("2020-01-01")], theme="salaires_minima")


def test_lecture_seule(base):
    avant = base.read_bytes()
    a = ar.Articulation(base)
    a.chaine(D("2020-01-01"), "3043", matiere="cdd_ctt")
    a.close()
    assert base.read_bytes() == avant


def test_ligne_de_commande(base, capsys):
    assert ar.main(["--db", str(base), "regime", "--date", "2018-01-01"]) == 0
    assert "L2253-1:13" in capsys.readouterr().out
    assert ar.main(["--db", str(base), "chaine", "--date", "2020-01-01", "--idcc", "3043",
                    "--matiere", "L2253-1:7", "--json"]) == 0
    assert '"niveau_entreprise": "non_ingere"' in capsys.readouterr().out
    assert ar.main(["--db", str(base), "chaine", "--date", "2020-01-01", "--idcc", "3043",
                    "--matiere", "inconnue", "--json"]) == 2


# -- accords hors convention liés par brochure (décision 0005) -----------------

BANQUE = "kali_cont:KALICONT000005635780"        # IDCC 2120, brochure 3161
BANQUES_1975 = "kali_cont:KALICONT000005635692"  # TI, brochure 3161
T_1975 = "kali_text:KALITEXT000005656521"
T_2000 = "kali_text:KALITEXT000005678018"


def _prov(path, raw=b""):
    return Provenance(fond=Fond.KALI, archive="test.tar.gz", path_in_archive=path,
                      sha256=hashlib.sha256(raw or path.encode()).hexdigest())


def test_accord_ti_lie_par_brochure_et_rattache(base, tmp_path):
    """Conteneurs réels des banques ; deux articles synthétiques, l'un sous la
    convention (2120), l'autre sous l'accord TI de 1975, titrés « salaires minima »."""
    db = tmp_path / "banques.sqlite"
    db.write_bytes(base.read_bytes())
    s = Store(db)
    p = KaliParser(_prov)
    nodes, edges = [], []
    for name in ("conteneur_banque_2120.xml", "conteneur_ti_banques_1975.xml"):
        n, e = p.parse(name, (FIXTURES / name).read_bytes())
        nodes += n
        edges += e
    for nid, texte, idcc, chemin in (
        ("kali_arti:SYNTH2120", T_2000, "2120", ["Banque", "Accord du 1er mars 2019 relatif aux "
                                                 "salaires minima conventionnels"]),
        ("kali_arti:SYNTH1975", T_1975, None, ["Banques 1975", "Accord du 2 mars 2019 relatif "
                                               "aux salaires minima de la profession"]),
    ):
        nodes.append(NormNode(node_id=nid, fond=Fond.KALI, kind=NodeKind.ARTICLE, text="Barème.",
                              state=LegalState.VIGUEUR, validity=Validity(start=D("2019-03-01")),
                              scope=Scope(idcc=idcc), parents=[texte], path=chemin,
                              provenance=_prov(nid)))
        edges.append(NormEdge(src=texte, dst=nid, kind=EdgeKind.CONTIENT))
    s.upsert_nodes(nodes, archive="test.tar.gz")
    s.upsert_edges(edges)
    s.close()
    a = ar.Articulation(db)
    c = a.chaine(D("2020-01-01"), "2120", matiere="salaires_minima")
    # `limite` borne l'ensemble des articles listés sous les accords, jamais leur total.
    zero = a.chaine(D("2020-01-01"), "2120", matiere="salaires_minima", limite=0)
    a.close()
    assert [(t.rattaches, t.articles) for t in zero.accords_ti] == [(1, [])]
    assert [b.node_id for b in c.branche] == ["kali_arti:SYNTH2120"]
    (ti,) = c.accords_ti
    assert (ti.conteneur, ti.brochure) == (BANQUES_1975, "3161")
    assert [x.node_id for x in ti.articles] == ["kali_arti:SYNTH1975"]
    assert ti.articles[0].rattachements[0].methode == "titre"
    assert c.decompte.accords_ti_lies == 1
    assert any("pas un critère d'application" in x for x in c.avertissements)
    # ACCES-04 : l'article de l'accord dit d'où vient son lien à 2120 : la brochure,
    # jamais un critère d'application (décision 0005).
    lien = ti.articles[0].rattachement
    assert (lien.type, lien.idcc, lien.brochure, lien.critere_application) == (
        "brochure", "2120", "3161", False)
    assert ti.rattaches == 1
    assert c.branche[0].rattachement.type == "conteneur"


# -- exposition : niveau, textes attachés, limite, vue courte (ACCES-04) -------

ATTACHE = "kali_arti:SYNTHATTACHE"


def test_niveau_lu_en_base_pas_recalcule(base, tmp_path):
    """`RedactionLegi.niveau` est `nodes.niveau` (DATA-10) : changé en base, il
    change dans la sortie ; rien ne le recalcule sur la lettre du numéro."""
    db = tmp_path / "niveau.sqlite"
    db.write_bytes(base.read_bytes())
    s = Store(db)
    s.db.execute("UPDATE nodes SET niveau = 'reglement' WHERE node_id = ?", (L2253_1_2018,))
    s.db.execute("UPDATE nodes SET niveau = NULL WHERE node_id = ?", (L2253_2_2018,))
    s.db.commit()
    s.close()
    a = ar.Articulation(db)
    r = a.regime(D("2020-01-01"))
    c = a.chaine(D("2020-01-01"), "3043", matiere="L2253-1:7")
    a.close()
    niveaux = {x.num: x.redaction.niveau for x in r.articles}
    assert niveaux == {"L2253-1": "reglement", "L2253-2": None, "L2253-3": "loi"}
    assert {x.niveau for x in c.loi} == {"loi"}


@pytest.fixture(scope="module")
def base_attachee(base, tmp_path_factory) -> Path:
    """La base de fixture, plus un article synthétique rangé sous l'IDCC 9999
    dont le texte figure dans le conteneur de 3043 (rattachement `texte_attache`
    de l'étage 6, écrit ici à la main), titré sur les CDD, d'un accord régional."""
    db = tmp_path_factory.mktemp("attachee") / "attachee.sqlite"
    db.write_bytes(base.read_bytes())
    s = Store(db)
    s.upsert_nodes([NormNode(
        node_id=ATTACHE, fond=Fond.KALI, kind=NodeKind.ARTICLE, num="3",
        title="Renouvellement des contrats à durée déterminée", text="Deux renouvellements.",
        state=LegalState.VIGUEUR, validity=Validity(start=D("2019-01-01")),
        scope=Scope(idcc="9999", geo="REGIONAL BRETAGNE"), parents=["kali_text:SYNTH"],
        path=["Convention 9999", "Accord régional du 2 janvier 2019"],
        provenance=_prov(ATTACHE))], archive="test.tar.gz")
    s.db.execute(
        "INSERT INTO rattachements(rid, node_id, type, idcc, conteneur, texte, rubrique, origine) "
        "VALUES ('synth', ?, 'texte_attache', '3043', 'kali_cont:SYNTH3043', 'kali_text:SYNTH', "
        "'Textes Attachés', 'STRUCTURE_TXT/TM/LIEN_TXT')", (ATTACHE,))
    s.db.commit()
    s.close()
    return db


def test_textes_attaches_dans_la_population_et_le_decompte(base_attachee):
    a = ar.Articulation(base_attachee)
    c = a.chaine(D("2020-01-01"), "3043", matiere="L2253-1:7")
    sans = a.chaine(D("2020-01-01"), "3043", matiere="L2253-1:7", textes_attaches=False)
    a.close()
    par_id = {b.node_id: b for b in c.branche}
    att = par_id[ATTACHE]
    assert (att.idcc, att.rattachement.type, att.rattachement.idcc) == ("9999", "texte_attache",
                                                                        "3043")
    assert att.rattachement.rubrique == "Textes Attachés" and att.territoire == "REGIONAL BRETAGNE"
    assert att.rattachements[0].methode == "titre"
    assert par_id["kali_arti:KALIARTI000038184147"].rattachement.type == "conteneur"
    d = c.decompte
    assert d.en_vigueur_par_rattachement == {"conteneur": 2, "texte_attache": 1}
    assert d.rattaches_par_rattachement == {"conteneur": 1, "texte_attache": 1}
    assert c.demande.textes_attaches is True
    assert any("texte attaché" in x and "dont 1 rattaché" in x for x in c.avertissements)
    # Réponses d'avant DATA-10 : son propre IDCC seulement.
    assert ATTACHE not in {b.node_id for b in sans.branche}
    assert sans.decompte.en_vigueur_par_rattachement == {"conteneur": 2}
    assert sans.demande.textes_attaches is False


def test_limite_coupe_les_listes_jamais_le_decompte(base_attachee):
    a = ar.Articulation(base_attachee)
    c = a.chaine(D("2020-01-01"), "3043", matiere="L2253-1:7", limite=1)
    a.close()
    assert len(c.branche) == 1 and c.decompte.affiches == 1
    assert c.decompte.rattaches == 2
    assert any("Listes coupées" in x for x in c.avertissements)
    with pytest.raises(ValidationError):                      # plus d'affichés que de rattachés
        c.decompte.model_validate({**c.decompte.model_dump(), "affiches": 3})


def test_vue_courte(base_attachee):
    from juris.query.articulation_sorties import (
        AVERTISSEMENT_COURT, Chaine, schema_sortie_court, serialiser_articulation)
    a = ar.Articulation(base_attachee)
    c = a.chaine(D("2020-01-01"), "3043", matiere="L2253-1:7")
    a.close()
    complet = json.loads(serialiser_articulation(c))
    assert complet == json.loads(c.model_dump_json())
    court = json.loads(serialiser_articulation(c, court=True))
    assert all("blocs" not in x and "provenance" not in x["redaction"]
               for x in court["regime"]["articles"])
    assert all("articles_cites" not in m for b in court["blocs"] for m in b["matieres"])
    assert court["matieres"][0]["articles_cites"]                # la matière demandée, entière
    assert all("provenance" not in x for x in court["branche"] + court["loi"])
    assert all(x["rattachement"]["type"] for x in court["branche"])
    assert court["avertissements"][-1] == AVERTISSEMENT_COURT
    assert court["decompte"] == complet["decompte"]
    # Le schéma de sortie admet la vue courte.
    s = schema_sortie_court(Chaine)
    assert "provenance" not in s["$defs"]["ArticleBranche"]["required"]
    assert "blocs" not in s["$defs"]["ArticleDArticulation"]["required"]
    assert "decompte" in s["required"]


def test_lecture_articulation_et_regime(base_attachee):
    from juris.query.lecture import Lecture
    lec = Lecture(base_attachee)
    c = lec.articulation(D("2020-01-01"), "3043", matiere="cdd_ctt", limite=5)
    r = lec.regime_articulation(D("2020-01-01"))
    lec.close()
    assert c.base is not None and c.base.rattachements is True
    assert [m.cle for m in c.matieres] == ["L2253-1:7"]
    assert c.decompte.rattaches == 2 and c.portee.endswith("Pas de conseil juridique.")
    assert r.base is not None and [x.num for x in r.regime.articles] == [
        "L2253-1", "L2253-2", "L2253-3"]
    assert "Pas de conseil juridique" in r.portee


def _cli(db: Path, *args: str) -> str:
    p = subprocess.run([sys.executable, "scripts/juris.py", "--db", str(db), *args],
                       cwd=Path(__file__).resolve().parent.parent, capture_output=True,
                       text=True, timeout=120)
    return p.stdout.strip()


@pytest.mark.parametrize("outil, arguments, cli", [
    ("regime_articulation", {"date": "2018-01-01"},
     ["articulation", "regime", "--at", "2018-01-01", "--json"]),
    ("articulation_a_date", {"date": "2020-01-01", "idcc": "3043", "matiere": "L2253-1:7",
                             "limite": 10},
     ["articulation", "chaine", "--at", "2020-01-01", "--idcc", "3043", "--matiere",
      "L2253-1:7", "--limit", "10", "--json", "--court"]),
    ("articulation_a_date", {"date": "2020-01-01", "idcc": "1486", "article": "L3121-44",
                             "limite": 1, "court": False, "textes_attaches": False},
     ["articulation", "chaine", "--at", "2020-01-01", "--idcc", "1486", "--article",
      "L3121-44", "--limit", "1", "--json", "--sans-textes-attaches"]),
])
def test_memes_reponses_par_le_serveur_et_la_ligne_de_commande(base_attachee, outil, arguments,
                                                               cli):
    from juris.serve.outils import Service
    from juris.serve.stdio import Serveur
    srv = Serveur(Service(base_attachee))
    rep = srv.traiter({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": outil, "arguments": arguments}})
    srv.service.close()
    res = rep["result"]
    assert res["isError"] is False, res["content"][0]["text"]
    assert res["content"][0]["text"] == _cli(base_attachee, *cli)
    assert json.loads(res["content"][0]["text"]) == res["structuredContent"]


def test_articulation_par_le_serveur_erreurs_et_borne(base_attachee):
    from juris.serve.outils import Service
    srv = Service(base_attachee)
    r = srv.appeler("articulation_a_date", {"date": "2020-01-01", "idcc": "3043"})
    assert r.erreur and "l'un ou l'autre" in json.loads(r.texte)["erreur"]
    r = srv.appeler("articulation_a_date", {"date": "2020-01-01", "matiere": "L2253-1:7"})
    assert r.erreur and json.loads(r.texte)["type"] == "ArgumentsInvalides"
    srv.close()
    petit = Service(base_attachee, taille_max=3000)
    r = petit.appeler("articulation_a_date", {"date": "2020-01-01", "idcc": "3043",
                                              "matiere": "L2253-1:7"})
    petit.close()
    e = json.loads(r.texte)
    assert r.erreur and e["type"] == "ReponseTropLongue"
    assert e["decompte"]["rattaches"] == 2 and e["decompte"]["niveau_entreprise"] == "non_ingere"


def test_articulation_en_lecture_seule_par_la_ligne_de_commande(base_attachee):
    avant = base_attachee.read_bytes()
    assert '"niveau_entreprise":"non_ingere"' in _cli(
        base_attachee, "articulation", "chaine", "--at", "2020-01-01", "--idcc", "3043",
        "--matiere", "cdd_ctt", "--json")
    m = json.loads(_cli(base_attachee, "articulation", "mesure", "--at", "2020-01-01",
                        "--idcc", "3043"))
    assert m["2020-01-01"]["articles_en_vigueur"] == 2
    assert "L2253-1:13" in _cli(base_attachee, "articulation", "regime", "--at", "2018-01-01")
    assert base_attachee.read_bytes() == avant
