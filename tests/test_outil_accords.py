"""ACCES-05 : les accords d'entreprise servis par l'outil MCP `accords_entreprise`.

Sur la base ACCO de fixture de `test_acco_ingestion.py` (XML réels figés du
relevé DATA-09), éprouvée par le client stdio de `test_serveur_mcp.py`. Ce que
ces tests figent :

* l'outil rend la réponse de `juris.py accords --json`, à l'octet près ;
* aucune réponse ne dit un accord « en vigueur » : `lire_article` et
  `historique_article` refusent un accord (la vigueur que `pit` tirerait de sa
  période d'effet n'est jamais affirmée, décision 0031) ;
* une base sans ACCO, des arguments faux : erreurs d'outil, lues par le modèle.
"""
import json
from datetime import date

import pytest

from juris.query.acco import SITUATIONS, ReponseAccords
from juris.query.lecture import Lecture
from test_acco_ingestion import TOUS, miroir, xml
from test_serveur_mcp import Client, _base, _cli, _structure

from juris.cookbook.run import build
from juris.corpus.dila import Mirror
from juris.schemas.common import Fond

#: L'accord de base (2018) et son avenant (2026) d'un même SIREN, dans la fixture.
SIREN = "486580210"
ACCORD = "acco_text:ACCOTEXT000037806798"


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("outil_accords")
    racine = miroir(tmp, global_xml=[n for n in TOUS if n != "codes_rousseau_avenant"],
                    delta_xml=[("codes_rousseau_avenant", xml("codes_rousseau_avenant"))])
    db = tmp / "b.sqlite"
    build(fond=Fond.ACCO, db_path=db, mirror=Mirror(racine), verbose=False)
    return db


@pytest.fixture(scope="module")
def client(base):
    c = Client(base)
    c.ouvrir()
    yield c
    c.fermer()


def test_meme_reponse_que_la_ligne_de_commande(client, base):
    res = client.appeler("accords_entreprise", date="2026-12-01", siren=SIREN)
    s = _structure(res)
    rep = ReponseAccords.model_validate(s)
    assert rep.version == "1.0" and rep.decompte.retenus == 2
    assert rep.decompte.statut_actuel_non_determinable == 2
    assert rep.filtres.limite == 20                       # défaut de l'outil
    assert res["content"][0]["text"] == _cli(base, "accords", "--siren", SIREN, "--at",
                                             "2026-12-01", "--limit", "20", "--json")
    # Thème et SIRET passent tels quels.
    res = client.appeler("accords_entreprise", date="2023-06-01", siret="48658021000053",
                         theme="041", limite=5)
    assert res["content"][0]["text"] == _cli(base, "accords", "--siret", "48658021000053",
                                             "--at", "2023-06-01", "--theme", "041",
                                             "--limit", "5", "--json")


@pytest.mark.parametrize("jour", ["2017-01-01", "2019-06-01", "2022-12-31", "2026-12-01"])
def test_aucune_reponse_ne_dit_un_accord_en_vigueur(client, jour):
    s = _structure(client.appeler("accords_entreprise", date=jour, siren=SIREN))
    for a in s["accords"]:
        assert a["statut_actuel"] == "non_determinable"
        assert a["statut"].endswith("statut actuel non déterminable")
        assert a["a_la_date"]["situation"] in SITUATIONS
    assert "en_vigueur" not in json.dumps(s)
    assert set(s["decompte"]["par_situation"]) == set(SITUATIONS)


def test_un_accord_ne_se_lit_pas_comme_une_redaction(client, base):
    for outil, args in (("lire_article", {"node_id": ACCORD, "date": "2020-01-01"}),
                        ("lire_article", {"node_id": ACCORD}),
                        ("historique_article", {"node_id": ACCORD, "date": "2020-01-01"})):
        res = client.appeler(outil, **args)
        assert res["isError"] is True, outil
        texte = json.loads(res["content"][0]["text"])
        assert texte["type"] == "ValueError" and "accords_entreprise" in texte["erreur"]
        assert "en_vigueur" not in res["content"][0]["text"]
    # La ligne de commande refuse de même (erreur, code 2), et la lecture directe aussi.
    with pytest.raises(ValueError, match="accord d'entreprise"):
        Lecture(base).lire_article(ACCORD, at=date(2020, 1, 1))


def test_arguments_faux_et_base_sans_acco(client, tmp_path):
    for args in ({"date": "2024-01-01"},                                  # ni SIRET ni SIREN
                 {"date": "2024-01-01", "siren": SIREN, "siret": "48658021000053"}):
        res = client.appeler("accords_entreprise", **args)
        assert res["isError"] is True
        assert "un SIRET ou un SIREN" in json.loads(res["content"][0]["text"])["erreur"]
    res = client.appeler("accords_entreprise", date="2024-01-01", siren="48658")
    assert res["isError"] is True
    assert json.loads(res["content"][0]["text"])["type"] == "ArgumentsInvalides"
    # Une base sans les accords : erreur d'outil qui dit comment les ingérer.
    c = Client(_base(tmp_path / "sans_acco.sqlite"))
    c.ouvrir()
    res = c.appeler("accords_entreprise", date="2024-01-01", siren=SIREN)
    c.fermer()
    assert res["isError"] is True
    assert "ne porte pas les accords" in json.loads(res["content"][0]["text"])["erreur"]
