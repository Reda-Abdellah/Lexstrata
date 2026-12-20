"""Mesures d'élargissement (`juris.corpus.mesures_elargissement`, EVAL-04), sur des XML réels figés.

`fixtures/elargissement/` : rédactions lues dans l'instantané LEGI du
2026-11-08, avec leur chemin d'archive (`chemins.json`) :

- compteurs du Code monétaire et financier : R. 773-16 (prose, « L'article
  R. 526-1 est applicable … dans sa rédaction résultant du décret
  n° 2017-1313 ») et L. 763-10-1 (tableau, « L. 342-1 à L. 342-3 » /
  « Résultant de la loi n° 2003-706 »), et les rédactions qu'ils citent ;
- un compteur du CGCT posé sur un ensemble : D. 2573-8, rédaction du
  2016-01-01 (« R. 2123-1 à R. 2123-7 … dans leur rédaction issue du décret
  n° 2015-1400 »), avec R. 2123-1 (que ce décret n'a pas modifié, vérifié sur
  Légifrance) et R. 2123-11-4 (qu'il a modifié) ;
- des `NOTA` du CGI : art. 270, 995, 1417, 1635 quater J, 1649 quater B
  quater, 776 A.
"""
import io
import json
import tarfile
from datetime import datetime
from pathlib import Path

import pytest

from juris.corpus.dila import Archive, Mirror
from juris.corpus.mesures_elargissement import (
    CAUSE_ABSENT,
    CAUSE_ENSEMBLE,
    CAUSE_PLAGE,
    CGCT,
    CGI,
    CMF,
    CODES_COMPTEURS,
    CODES_FISCAUX,
    Index,
    RE_TEXTE,
    TexteCite,
    _texte_en_tete,
    classer_nota,
    collecter,
    ecrire_cache,
    entrees,
    faits_dates,
    lire_cache,
    lire_redaction,
    lire_texte,
    main,
    mesurer_compteurs,
    mesurer_fait_generateur,
    num_norme,
    paires_compteurs,
    plage_plausible,
    references,
    resoudre,
)
from juris.schemas.common import Fond

FIX = Path(__file__).parent / "fixtures" / "elargissement"
CHEMINS: dict[str, str] = json.loads((FIX / "chemins.json").read_text("utf-8"))


def _raw(ident: str) -> bytes:
    return (FIX / f"{ident}.xml").read_bytes()


def _fiche(ident: str) -> dict:
    return lire_redaction(_raw(ident), complet=True)


def _toutes() -> list[dict]:
    return [_fiche(i) for i in sorted(CHEMINS)]


def _index() -> Index:
    index = Index()
    for f in _toutes():
        index.ajouter(f)
    return index


# -- lecture ---------------------------------------------------------------------

def test_lecture_d_un_compteur_en_tableau():
    f = _fiche("LEGIARTI000036602617")                    # CMF, L. 763-10-1
    assert (f["code"], f["num"], f["etat"]) == (CMF, "L763-10-1", "ABROGE")
    assert f["debut"] == "2018-02-16" and f["fin"] == "2022-02-26"
    assert f["tableaux"] == [[
        ["ARTICLES APPLICABLES", "DANS LEUR RÉDACTION"],
        ["L. 342-1 à L. 342-3", "Résultant de la loi n° 2003-706 du 1er août 2003"],
        ["L. 353-6", "Résultant de la loi n° 2003-706 du 1er août 2003"],
    ]]
    assert "TABLE" not in f["prose"] and "342-1" not in f["prose"]      # le tableau n'est pas lu deux fois
    assert any("outre-mer" in t.lower() or "Polynésie" in t for t in f["tm"])
    # « Créé par » l'ordonnance n° 2018-95 : lien `CREE`, sens cible.
    assert ["CREE", "cible", "2018-95", "2018-02-14", "ORDONNANCE"] in [l[:5] for l in f["liens"]]


def test_lecture_sans_texte_hors_des_codes_mesures():
    f = lire_redaction(_raw("LEGIARTI000006652235"), complet=False)
    assert "prose" not in f and "nota" not in f
    # Deux liens `MODIFICATION` (sens source) vers la même loi : « Modifié par », lu à rebours.
    assert [l[:3] for l in f["liens"] if l[0] == "MODIFICATION"] == [["MODIFICATION", "source", "2003-706"]] * 2


def test_nfc_a_la_lecture():
    """13 rédactions du CGI (deltas de novembre 2026) écrivent « à » en a + accent combinant."""
    raw = _raw("LEGIARTI000041467136").replace("à compter".encode(), "à compter".encode())
    assert "à".encode() in raw
    f = lire_redaction(raw, complet=True)
    assert "à compter du 1er janvier 2019" in f["nota"]
    assert [(p.fait, p.date) for p in faits_dates(f["nota"])] == [("contrat", "2019-01-01")]


# -- grammaire des compteurs --------------------------------------------------------

def test_entrees_de_compteur_prose_et_tableau():
    (e,) = entrees(_fiche("LEGIARTI000046633388"))         # R. 773-16
    assert e.forme == "prose" and e.cause is None
    assert (e.reference.debut, e.reference.fin, e.reference.code) == ("R526-1", None, CMF)
    assert (e.texte.nature, e.texte.num, e.texte.date) == ("DECRET", "2017-1313", "2017-08-31")
    es = entrees(_fiche("LEGIARTI000036602617"))
    assert [(e.forme, e.reference.debut, e.reference.fin, e.texte.cle()) for e in es] == [
        ("tableau", "L342-1", "L342-3", "2003-706"), ("tableau", "L353-6", None, "2003-706")]


def test_compteur_sur_un_ensemble_de_plages():
    es = entrees(_fiche("LEGIARTI000031423959"))           # D. 2573-8, rédaction de 2016
    assert [(e.reference.debut, e.reference.fin) for e in es] == [
        ("R2123-1", "R2123-7"), ("R2123-9", "D2123-22-4"), ("D2123-22-6", None)]
    assert {e.texte.cle() for e in es} == {"2015-1400"}


def test_references_exclusions_et_autres_codes():
    # Formes relevées dans les compteurs du CMF et du CGCT.
    r = references("L. 214-1, L. 214-24 à l'exception du 3° du II, L. 214-24-3 à L. 214-24-6, "
                   "le premier alinéa de l'article L. 214-24-7", code_courant=CMF)
    assert [(x.debut, x.fin) for x in r] == [("L214-1", None), ("L214-24", None), ("L214-24-3", "L214-24-6"),
                                             ("L214-24-7", None)]
    r = references("les articles L. 511-1 à L. 511-5 et l'article L. 511-6, à l'exception du V, "
                   "du code de la construction et de l'habitation sont applicables", code_courant=CGCT)
    assert {x.code for x in r} == {"LEGITEXT000006074096"}
    r = references("Les articles L. 111-1 à L. 111-10, à l'exception de l'article L. 111-5, sont applicables",
                   code_courant=CMF)
    assert [(x.debut, x.fin, x.sauf) for x in r] == [("L111-1", "L111-10", ("L111-5",))]
    assert num_norme("L. 213-1-A") == num_norme("L213-1 A") == "L213-1A"


def test_textes_cites_et_coquilles_de_la_source():
    def lu(s, nature=None):
        return _texte_en_tete(s, nature)[0]
    assert lu("la loi n° 2016-1691 du 9 décembre 2016 relative à").cle() == "2016-1691"
    assert lu("ordonnance n° NOR ECOT1917860R. du 21 octobre 2019") == TexteCite(
        "ORDONNANCE", None, "2019-10-21", "ordonnance n° NOR ECOT1917860R. du 21 octobre 2019")
    assert lu("décret n° du 2021-1113 du 23 août 2021").num == "2021-1113"
    assert lu("n° 2008 1263 du 4 décembre 2008", "inconnue").num == "2008-1263"
    assert lu("2014-373 du 27 mars 2014", "décret").nature == "DECRET"
    assert _texte_en_tete("la même loi")[1].startswith("texte cité par renvoi")
    assert lire_texte(RE_TEXTE.match("loi du 24 juillet 1966")).cle() == "LOI:1966-07-24"


def test_plages_plausibles():
    assert plage_plausible("R2123-9", "D2123-22-4")                  # famille réglementaire
    assert not plage_plausible("L522-10-1", "L5211-11-1")            # coquille de la source (L. 765-8-1)
    assert not plage_plausible("L424-4", "L421-7-5")                 # bornes à rebours (L. 744-3)


# -- résolution -------------------------------------------------------------------

def test_resolution_par_les_liens_producteurs():
    index = _index()
    r = resoudre(index, CMF, "R526-1", TexteCite("DECRET", "2017-1313", "2017-08-31", ""))
    assert (r.statut, r.redaction, r.lien, r.regle) == ("résolue", "LEGIARTI000035492971", "CREE", "numéro")
    r = resoudre(index, CMF, "L342-2", TexteCite("LOI", "2003-706", "2003-08-01", ""))
    assert (r.redaction, r.lien) == ("LEGIARTI000006652235", "MODIFICATION")
    # La codification ne compte que pour la rédaction qu'aucun autre texte n'a produite.
    r = resoudre(index, CMF, "L342-1", TexteCite("ORDONNANCE", "2000-1223", "2000-12-14", ""))
    assert (r.redaction, r.lien) == ("LEGIARTI000006652230", "CODIFICATION")
    assert resoudre(index, CMF, "L342-9", TexteCite("LOI", "2003-706", None, "")).cause == CAUSE_ABSENT


def test_numero_coquille_lu_par_la_date_seulement_s_il_est_inconnu_du_code():
    index = _index()
    # « loi n° 96-42 du 21 février 1996 » pour 96-142 : ici, 2003-706 tapé 2003-76.
    r = resoudre(index, CMF, "L353-6", TexteCite("LOI", "2003-76", "2003-08-01", ""))
    assert (r.statut, r.redaction, r.regle) == ("résolue", "LEGIARTI000006652318", "date, numéro divergent")
    # Un numéro connu du code n'est jamais remplacé par la date.
    r = resoudre(index, CMF, "L353-6", TexteCite("LOI", "2005-648", "2003-08-01", ""))
    assert r.statut == "non résolue"


def test_redaction_mort_nee_ecartee():
    index = Index()
    lien = ("2021-596", "2021-05-14", "DECRET", "MODIFIE")
    index.par_num[(CGCT, "D2573-8")] = [
        ("LEGIARTI000043507766", "2021-05-17", "2022-01-01", "MODIFIE", (lien,)),
        ("LEGIARTI000043508315", "2022-01-01", "2021-12-20", "MODIFIE_MORT_NE", (lien,)),
    ]
    r = resoudre(index, CGCT, "D2573-8", TexteCite("DECRET", "2021-596", "2021-05-14", ""))
    assert (r.redaction, r.mort_nee_ecartee) == ("LEGIARTI000043507766", True)


def test_paires_d_un_compteur_pose_sur_un_ensemble():
    paires, annexes = paires_compteurs(_toutes())
    assert annexes["redactions_porteuses"] == 3 and annexes["porteuses_outre_mer"] == 3
    par_cle = {p.cle: p.resolution for p in paires}
    assert par_cle[(CMF, "R526-1", "2017-1313")].redaction == "LEGIARTI000035492971"
    assert [par_cle[(CMF, n, "2003-706")].redaction for n in ("L342-1", "L342-2", "L342-3", "L353-6")] == [
        "LEGIARTI000006652231", "LEGIARTI000006652235", "LEGIARTI000006652238", "LEGIARTI000006652318"]
    # D. 2573-8 : 2015-1400 a produit R. 2123-11-4, pas R. 2123-1 ; la date dirait la rédaction de 2000.
    assert par_cle[(CGCT, "R2123-11-4", "2015-1400")].redaction == "LEGIARTI000031423947"
    r = par_cle[(CGCT, "R2123-1", "2015-1400")]
    assert (r.cause, r.par_date) == (CAUSE_ENSEMBLE, "LEGIARTI000006395765")
    assert par_cle[(CGCT, "R2123-7", "2015-1400")].cause == CAUSE_ABSENT     # hors des fixtures


def test_mesure_des_compteurs_sur_les_fixtures():
    out = mesurer_compteurs(_toutes())
    ind = out["indicateur"]
    assert (ind["paires"], ind["resolues"]) == (11, 6)
    assert ind["causes"] == {CAUSE_ABSENT: 4, CAUSE_ENSEMBLE: 1}
    assert ind["non_resolues_qu_une_date_donnerait"] == 1
    assert out["par_code"][CMF]["taux_pct"] == 100.0
    assert set(out["exemples_non_resolues"]) == {CAUSE_ABSENT, CAUSE_ENSEMBLE}
    assert CAUSE_PLAGE not in ind["causes"]


# -- fait générateur --------------------------------------------------------------

@pytest.mark.parametrize("ident, attendu", [
    ("LEGIARTI000041465142", [("imposition", None, 2020, False)]),          # 1417 : « au titre de 2020 »
    ("LEGIARTI000036426584", [("opération", "2018-01-01", None, False)]),   # 270 : fait générateur TVA
    ("LEGIARTI000041467136", [("contrat", "2019-01-01", None, False)]),     # 995 : contrats conclus
    ("LEGIARTI000046869248", [("opération", "2023-01-01", None, True)]),    # 1635 quater J : « cette date »
])
def test_faits_dates_des_nota(ident, attendu):
    nota = _fiche(ident)["nota"]
    assert [(p.fait, p.date, p.annee, p.renvoi) for p in faits_dates(nota)] == attendu
    assert "loi n°" not in " ".join(p.extrait for p in faits_dates(nota))       # dates de textes masquées


def test_nota_sans_date_absolue():
    c = classer_nota(_fiche("LEGIARTI000026292574")["nota"])                     # 776 A
    assert not c["couvert"] and c["motifs"] == 2
    assert c["cause"].startswith("date relative")


def test_limite_connue_au_plus_tard():
    """1649 quater B quater : « à compter d'une date fixée par décret, et au plus tard aux
    impositions dont le fait générateur intervient à compter du 1er janvier 2025 ». La
    grammaire rend 2025-01-01 sans dire que c'est un plafond : l'erreur du contrôle à la main."""
    (p,) = faits_dates(_fiche("LEGIARTI000042911177")["nota"])
    assert (p.fait, p.date) == ("imposition", "2025-01-01")


def test_mesure_du_fait_generateur_sur_les_fixtures():
    out = mesurer_fait_generateur(_toutes(), echantillon=3)
    ind = out["indicateur"]
    assert out["redactions"] == 6 and (ind["notas"], ind["couverts"]) == (6, 5)
    assert ind["causes"] == {"date relative à un autre événement (publication, année suivante…)": 1}
    assert out["par_code"][CGI]["notas"] == 6 and len(out["echantillon"]) == 3


# -- lecture en flux et rejeu -------------------------------------------------------

def _tar(path: Path, membres: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tf:
        for name, raw in membres.items():
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))


@pytest.fixture
def miroir(tmp_path):
    mirror = Mirror(tmp_path / "data")
    glob_ = Archive(fond=Fond.LEGI, name="Freemium_legi_global_20261108-140000.tar.gz", kind="global",
                    stamp=datetime(2026, 11, 8, 14), url="file://g")
    _tar(mirror.local_path(glob_), {CHEMINS[i]: _raw(i) for i in sorted(CHEMINS)})
    delta = Archive(fond=Fond.LEGI, name="LEGI_20261201-220211.tar.gz", kind="delta",
                    stamp=datetime(2026, 12, 1, 22, 2, 11), url="file://d")
    abroge = _raw("LEGIARTI000035492971").replace(b"<ETAT>VIGUEUR</ETAT>", b"<ETAT>ABROGE</ETAT>")
    assert abroge != _raw("LEGIARTI000035492971")
    _tar(mirror.local_path(delta), {
        "20261201-220211/" + CHEMINS["LEGIARTI000035492971"]: abroge,
        "20261201-220211/liste_suppression_legi.dat": (CHEMINS["LEGIARTI000054714250"][:-4] + "\n").encode(),
    })
    return mirror, [glob_, delta]


def test_collecte_rejoue_les_deltas(miroir):
    mirror, arcs = miroir
    fiches = {f["id"]: f for f in collecter(mirror, CODES_COMPTEURS + CODES_FISCAUX, archives=arcs)}
    assert len(fiches) == len(CHEMINS) - 1                                     # une suppression
    assert "LEGIARTI000054714250" not in fiches
    assert fiches["LEGIARTI000035492971"]["etat"] == "ABROGE"                  # dernier état publié
    assert all("prose" in f for f in fiches.values())
    # Hors des codes mesurés, la fiche est réduite à l'historique.
    reduites = list(collecter(mirror, (CGI,), archives=arcs))
    assert {("prose" in f) for f in reduites if f["code"] != CGI} == {False}
    assert sorted(f["id"] for f in collecter(mirror, CODES_COMPTEURS, archives=arcs, travailleurs=2)) == sorted(fiches)


def test_cache_et_ligne_de_commande(tmp_path, capsys):
    cache = tmp_path / "r.jsonl.gz"
    assert ecrire_cache(_toutes(), cache) == len(CHEMINS)
    assert {f["code"] for f in lire_cache(cache, codes=CODES_FISCAUX)} == {CGI}
    assert main(["compteurs", "--cache", str(cache)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["indicateur"]["resolues"] == 6
    assert main(["fait-generateur", "--cache", str(cache), "--moitie", "1"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["indicateur"]["notas"] + mesurer_fait_generateur(lire_cache(cache), moities=(0,))[
        "indicateur"]["notas"] == 6
