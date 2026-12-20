"""ACCES-05 : le niveau entreprise de l'articulation (décision 0034).

Base de fixture : celle de `test_articulation.py` (LEGI, KALI), à laquelle on
ajoute les accords ACCO de `test_acco_ingestion.py` (XML réels figés). Ce que
ces tests figent :

* sur une base sans ACCO, la chaîne est celle d'avant : version 0.4,
  `non_ingere`, pas de clé `entreprise` ; un employeur demandé est une erreur ;
* avec ACCO et sans employeur : 0.5, `employeur_non_designe`, rien d'autre ;
* avec un SIRET ou un SIREN : les accords conclus à la date dont un thème
  déclaré est dans la table stricte de la matière, et le décompte de ceux qui
  ne le sont pas (sans thème, « Autre » seul, autres thèmes) ; jamais « en
  vigueur » ;
* la ligne de commande et le serveur rendent la même chose.
"""
import json
import shutil
from datetime import date

import pytest
from pydantic import ValidationError

from juris.cookbook.run import build
from juris.corpus.dila import Mirror
from juris.query.acco import SITUATIONS, THEMES_ARTICULATION, DecompteEntreprise
from juris.query.articulation_sorties import (
    AVERTISSEMENT_COURT_ENTREPRISE, VERSION_ARTICULATION, VERSION_ARTICULATION_ENTREPRISE,
    Chaine, serialiser_articulation)
from juris.query.lecture import (
    AVERTISSEMENT_SANS_EMPLOYEUR, LIMITE_ACCO, LIMITE_SANS_ACCO, PORTEE_ACCO, Lecture)
from juris.schemas.common import Fond
from test_acco_ingestion import TOUS, miroir, xml
from test_articulation import _cli, base  # noqa: F401 (fixture LEGI + KALI)

D = date.fromisoformat
#: Trois accords : deux « aménagement du temps de travail » (059, 2021), un
#: « autres dispositions durée » (060, 2024), hors table stricte.
LYNRED = "334835709"
#: Deux accords « droit syndical, IRP » (121), 2018 et 2026.
ROUSSEAU = "486580210"
#: Un avenant au seul thème « Autre, précisez » (131).
BPCE = "345155337"


@pytest.fixture(scope="module")
def bases(base, tmp_path_factory):
    """(sans ACCO, avec ACCO) : la base d'articulation, puis sa copie plus ACCO."""
    tmp = tmp_path_factory.mktemp("articulation_entreprise")
    avec = tmp / "avec.sqlite"
    shutil.copy(base, avec)
    racine = miroir(tmp, global_xml=[n for n in TOUS if n != "codes_rousseau_avenant"],
                    delta_xml=[("codes_rousseau_avenant", xml("codes_rousseau_avenant"))])
    build(fond=Fond.ACCO, db_path=avec, mirror=Mirror(racine), verbose=False)
    return base, avec


@pytest.fixture(scope="module")
def lec(bases):
    l_ = Lecture(bases[1])
    yield l_
    l_.close()


def test_base_sans_acco_inchangee(bases):
    sans = Lecture(bases[0])
    try:
        c = sans.articulation(D("2025-01-01"), "3043", matiere="duree_du_travail")
        assert c.version == VERSION_ARTICULATION == "0.4"
        assert c.decompte.niveau_entreprise == "non_ingere" and c.entreprise is None
        assert "entreprise" not in json.loads(serialiser_articulation(c))
        assert "entreprise" not in json.loads(serialiser_articulation(c, court=True))
        assert c.model_dump_json() == serialiser_articulation(c)
        with pytest.raises(ValueError, match="ACCO"):
            sans.articulation(D("2025-01-01"), "3043", matiere="duree_du_travail", siren=LYNRED)
    finally:
        sans.close()


def test_acco_en_base_sans_employeur(bases, lec):
    c = lec.articulation(D("2025-01-01"), "3043", matiere="duree_du_travail")
    assert c.version == VERSION_ARTICULATION_ENTREPRISE == "0.5"
    assert c.decompte.niveau_entreprise == "employeur_non_designe" and c.entreprise is None
    assert c.avertissements[-1] == AVERTISSEMENT_SANS_EMPLOYEUR
    assert "entreprise" not in json.loads(serialiser_articulation(c))
    # Le reste est la chaîne de la base sans ACCO.
    sans = Lecture(bases[0])
    s = sans.articulation(D("2025-01-01"), "3043", matiere="duree_du_travail")
    sans.close()
    exclu = {"version", "base", "avertissements", "decompte", "regime", "portee"}
    assert c.model_dump(exclude=exclu) == s.model_dump(exclude=exclu)
    # Deux phrases du module, fausses avec ACCO en base, remplacées ; rien d'autre.
    assert LIMITE_SANS_ACCO in s.regime.limites and LIMITE_SANS_ACCO not in c.regime.limites
    assert c.regime.limites == [LIMITE_ACCO if x == LIMITE_SANS_ACCO else x
                                for x in s.regime.limites]
    assert c.regime.model_dump(exclude={"limites"}) == s.regime.model_dump(exclude={"limites"})
    assert c.portee == PORTEE_ACCO != s.portee
    assert lec.regime_articulation(D("2025-01-01")).regime == c.regime
    assert (c.decompte.model_dump(exclude={"niveau_entreprise"})
            == s.decompte.model_dump(exclude={"niveau_entreprise"}))
    assert c.avertissements[:-1] == s.avertissements


def test_rapportes_par_la_table_stricte(lec):
    c = lec.articulation(D("2025-01-01"), "3043", matiere="duree_du_travail", siren=LYNRED)
    n = c.entreprise
    assert c.decompte.niveau_entreprise == "employeur_designe"
    assert n.siren == LYNRED and n.siret is None
    assert n.themes_acco == {"duree_du_travail": list(THEMES_ARTICULATION["duree_du_travail"])}
    d = n.decompte
    assert (d.accords_employeur, d.retenus, d.rapportes, d.autres_themes) == (3, 3, 2, 1)
    assert (d.sans_theme, d.autre_seul, d.signes_apres_la_date) == (0, 0, 0)
    assert d.rapportes_par_situation == {**{k: 0 for k in SITUATIONS},
                                         "dans_la_periode_annoncee": 2}
    assert {t.code for a in n.accords for t in a.themes_rapportes} == {"059"}
    assert d.rapportes_autre_idcc == 2 and {a.idcc for a in n.accords} == {"54"}
    assert all(a.statut.endswith("statut actuel non déterminable") for a in n.accords)
    assert all(a.provenance and a.provenance.sha256 for a in n.accords)
    assert "en_vigueur" not in n.model_dump_json()
    assert any("autre convention" in x for x in c.avertissements)
    assert any("un indice" in x and "ni qu'il s'applique" in x for x in c.avertissements)


def test_issues_non_rapportees(lec):
    # Avant la signature : rien de retenu.
    n = lec.articulation(D("2021-01-01"), "3043", matiere="duree_du_travail",
                         siren=LYNRED).entreprise
    assert (n.decompte.signes_apres_la_date, n.decompte.retenus, n.accords) == (3, 0, [])
    # « Autre, précisez » seul : compté à part.
    n = lec.articulation(D("2026-12-01"), "3043", matiere="duree_du_travail",
                         siren=BPCE).entreprise
    assert (n.decompte.autre_seul, n.decompte.rapportes) == (1, 0)
    # Une matière sans correspondant dans la table : aucun accord rapporté, et dit.
    c = lec.articulation(D("2026-12-01"), "3043", matiere="cdd_ctt", siren=ROUSSEAU)
    assert c.entreprise.themes_acco == {"cdd_ctt": []}
    assert (c.entreprise.decompte.autres_themes, c.entreprise.decompte.rapportes) == (2, 0)
    assert any("sans correspondant ACCO (cdd_ctt)" in x for x in c.avertissements)
    # La même entreprise, sur la matière de ses accords : statuts et situations à la date.
    n = lec.articulation(D("2026-12-01"), "3043", matiere="delegues_syndicaux",
                         siren=ROUSSEAU).entreprise
    assert n.decompte.rapportes == 2 and n.decompte.rapportes_autre_idcc == 2
    assert [a.a_la_date.situation for a in n.accords] == ["dans_la_periode_annoncee",
                                                          "fin_annoncee_passee"]


def test_limite_vue_courte_et_erreurs(lec):
    c = lec.articulation(D("2025-01-01"), "3043", matiere="duree_du_travail", siren=LYNRED,
                         limite=1)
    assert (len(c.entreprise.accords), c.entreprise.decompte.affiches,
            c.entreprise.decompte.rapportes) == (1, 1, 2)
    court = json.loads(serialiser_articulation(c, court=True))
    assert all("provenance" not in a for a in court["entreprise"]["accords"])
    assert AVERTISSEMENT_COURT_ENTREPRISE in court["avertissements"]
    Chaine.model_validate(json.loads(serialiser_articulation(c)))
    with pytest.raises(ValueError, match="pas les deux"):
        lec.articulation(D("2025-01-01"), "3043", matiere="duree_du_travail", siren=LYNRED,
                         siret="33483570900034")
    with pytest.raises(ValueError, match="SIREN illisible"):
        lec.articulation(D("2025-01-01"), "3043", matiere="duree_du_travail", siren="12")
    d = c.entreprise.decompte.model_dump()
    with pytest.raises(ValidationError):                  # partition fausse
        DecompteEntreprise.model_validate({**d, "autres_themes": 0})


def test_meme_reponse_par_le_serveur_et_la_ligne_de_commande(bases):
    from juris.serve.outils import Service
    srv = Service(bases[1])
    r = srv.appeler("articulation_a_date", {"date": "2025-01-01", "idcc": "3043",
                                            "matiere": "duree_du_travail", "siren": LYNRED})
    e = srv.appeler("articulation_a_date", {"date": "2025-01-01", "idcc": "3043",
                                            "matiere": "duree_du_travail", "siren": "12"})
    srv.close()
    assert not r.erreur, r.texte
    assert r.texte == _cli(bases[1], "articulation", "chaine", "--at", "2025-01-01", "--idcc",
                           "3043", "--matiere", "duree_du_travail", "--siren", LYNRED, "--json",
                           "--court")
    assert json.loads(r.texte)["entreprise"]["decompte"]["rapportes"] == 2
    assert e.erreur and json.loads(e.texte)["type"] == "ArgumentsInvalides"
    texte = _cli(bases[1], "articulation", "chaine", "--at", "2025-01-01", "--idcc", "3043",
                 "--matiere", "duree_du_travail", "--siret", "33483570900034")
    assert "entreprise (SIRET 33483570900034) : 2 accord(s) rapporté(s)" in texte
