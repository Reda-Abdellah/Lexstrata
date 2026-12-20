"""Banc point-in-time : règles de vérité, désignation à la date, notation.

Tout est synthétique : aucun test ne dépend de `JURIS_DATA_ROOT`. Chaque cas
fige une règle de `juris/eval/truth.py` ou une correction faite pendant la
vérification de la vérité (EVAL-01, 2 décembre 2026).
"""
import json
import sqlite3
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from juris.eval.corpus_xml import SCHEMA, norm_hash, parse_article
from juris.eval.schemas import Attendu, Designation, Question, Reponse, Resultat
from juris.eval.scoring import score
from juris.eval.truth import Truth, Version, article_reserve, parse_extension

FIX = Path(__file__).parent / "fixtures"


# -- grammaire des libellés ---------------------------------------------------

@pytest.mark.parametrize("lib, arrete, jorf", [
    ("Etendu par arrêté du 4 février 2026 JORF 7 février 2026", "2026-02-04", "2026-02-07"),
    # l'étage 2 ne lisait pas « JO du » et retombait sur la date de l'arrêté
    ("Etendu par arrêté du 3 décembre 2008, JO du 11 décembre 2008", "2008-12-03", "2008-12-11"),
    ("étendu par arrêté du 5 avril 1982 JONC 29 avril 1982", "1982-04-05", "1982-04-29"),
    ("Etendue par arrêté du 1er mars 1988 JORF 11 mars 1988", "1988-03-01", "1988-03-11"),
])
def test_libelle_extension(lib, arrete, jorf):
    e = parse_extension(lib, None)
    assert (e.arrete, e.jorf, e.source) == (arrete, jorf, "libelle")


def test_titre_puis_lien_a_defaut_de_libelle():
    titre = "Convention collective nationale du 4 juin 1983. Etendue par arrêté du 22 janvier 1987 JORF 12 février 1987."
    assert parse_extension(None, titre).source == "titre"
    lien = "Accord national 1982-02-12 étendu par arrêté du 5 avril 1982 JONC 29 avril 1982"
    assert parse_extension("", None, lien).jorf == "1982-04-29"
    assert parse_extension(None, "Avenant n° 3 du 2 mai 2001") is None


def test_arrete_le_plus_ancien_et_reserves():
    e = parse_extension("Etendu par arrêté du 2 mai 2005 JORF 9 mai 2005 ; étendu par arrêté "
                        "du 1er mars 2001 JORF 10 mars 2001, à l'exclusion de l'article 5", None)
    assert e.arrete == "2001-03-01" and e.reserves


def test_exclusion_signalee_dans_l_article():
    assert article_reserve("… le salarié. NOTA. (1) Terme exclu de l'extension.")
    assert article_reserve("Les alinéas 2 et 3 sont étendus sous réserve de l'application de l'article L. 3121-19.")
    assert not article_reserve("sous réserve de remplir les conditions d'ancienneté")


# -- vigueur (R2) ---------------------------------------------------------------

def V(i, debut, fin, etat="REMPLACE"):
    return Version(i, debut, fin, etat, True)


def test_une_seule_redaction_couvre_la_date():
    vs = [V("a", "2000-01-01", "2010-01-01"), V("b", "2010-01-01", None, "VIGUEUR_ETEN")]
    assert Truth.in_force(vs, "2005-06-01")[0].id == "a"
    assert Truth.in_force(vs, "2010-01-01")[0].id == "b"


def test_trou_et_chevauchement_ne_sont_pas_des_reponses():
    trou = [V("a", "1983-06-04", "2015-07-15"), V("b", "2016-01-01", None, "VIGUEUR_ETEN")]
    assert Truth.in_force(trou, "2015-10-01") == (None, "trou_dans_la_chronique")
    chev = [V("a", "1973-02-23", "1993-11-20"), V("b", "1993-06-28", "2008-02-01", "ABROGE")]
    assert Truth.in_force(chev, "1993-07-28") == (None, "chevauchement_de_redactions")
    assert Truth.in_force(trou, "1980-01-01") == (None, "hors_vigueur")


def test_remplacee_sans_fin_close_par_son_successeur():
    vs = [V("a", "1963-07-05", None), V("b", "1968-07-05", "2021-09-01")]
    assert Truth.in_force(vs, "2007-09-26")[0].id == "b"
    # sans successeur entré en vigueur, la question reste ouverte
    assert Truth.in_force(vs, "1965-01-01") == (None, "sortie_de_vigueur_sans_date_de_fin")


def test_intervalle_inverse_indecidable_seulement_entre_ses_bornes():
    v = V("a", "2016-07-01", "2016-02-19", "MODIFIE")
    assert v.covers("2015-01-01") is False
    assert v.covers("2016-04-01") is None
    assert v.covers("2025-07-01") is False


# -- corpus synthétique : désignation (R1) et opposabilité (R4) --------------------

def _art(db, ident, *, num, etat, debut, fin, texte="KALITEXT1", idcc="9999", versions=(),
         liens=(), sections=None, text="Texte de l'article."):
    db.execute(
        "INSERT INTO articles(id,num,etat,debut,fin,idcc,cont_titre,texte_cid,texte_titre,sections,"
        "versions,liens,text,archive,path,sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'a','p','s')",
        (ident, num, etat, debut, fin, idcc, "CCN test", texte, "Texte test",
         json.dumps(sections or [[{"id": "S1", "titre": "Chapitre I", "debut": "1990-01-01", "fin": None}]]),
         json.dumps([{"id": v[0], "debut": v[1], "fin": v[2], "etat": v[3], "num": num} for v in versions]),
         json.dumps(list(liens)), text),
    )


def _txt(db, ident, libelle=None, titre=None):
    db.execute("INSERT INTO textes(id,cid,titrefull,libelle_extension,archive,path,sha256) "
               "VALUES (?,?,?,?,'a','p','s')", (ident, ident, titre, libelle))


@pytest.fixture
def truth():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    chron = [("A1", "1983-06-04", "2015-07-15", "REMPLACE"), ("A2", "2016-01-01", None, "VIGUEUR_ETEN")]
    _txt(db, "KALITEXT1", titre="Convention test. Etendue par arrêté du 22 janvier 1987 JORF 12 février 1987.")
    _txt(db, "KALITEXT_AV", libelle="Etendu par arrêté du 28 avril 2017 JORF 10 mai 2017")
    _art(db, "A1", num="1", etat="REMPLACE", debut="1983-06-04", fin="2015-07-15", versions=chron)
    _art(db, "A2", num="1er", etat="VIGUEUR_ETEN", debut="2016-01-01", fin=None, versions=chron,
         liens=[{"type": "MODIFIE", "sens": "cible", "cidtexte": "KALITEXT_AV", "date": "2015-07-15"}])
    _art(db, "B1", num="2", etat="VIGUEUR_NON_ETEN", debut="2000-01-01", fin=None)
    _art(db, "C1", num="3", etat="VIGUEUR_ETEN", debut="1990-01-01", fin=None,
         text="NOTA. (1) Terme exclu de l'extension.")
    yield Truth(db)


def test_avenant_etendu_apres_la_date_n_est_pas_opposable(truth):
    # La convention est étendue depuis 1987, mais la rédaction de 2016 vient
    # d'un avenant étendu en 2017 : c'est son extension qui compte.
    r = truth.resolve(["A1", "A2"], "2017-01-01", adherent=False)
    assert (r.issue, r.node_id) == ("non_opposable", "A2")
    assert truth.resolve(["A1", "A2"], "2017-06-01", adherent=False).issue == "applicable"
    assert truth.resolve(["A1", "A2"], "2017-01-01", adherent=True).issue == "applicable"


def test_redaction_historique_non_determinable_avec_reponse_alternative(truth):
    r = truth.resolve(["A1", "A2"], "2003-01-01", adherent=False)
    assert (r.issue, r.raison, r.node_id) == ("non_determinable", "redaction_historique", "A1")
    assert r.alt.issue == "applicable"          # règle du texte : CCN étendue en 1987


def test_non_etendu_et_exclusion_dans_l_article(truth):
    assert truth.resolve(["B1"], "2010-01-01", adherent=False).issue == "non_opposable"
    r = truth.resolve(["C1"], "2010-01-01", adherent=False)
    assert r.issue == "non_determinable" and r.raison.startswith("extension_avec_reserves (article")


def test_designation_a_la_date_suit_la_renumerotation(truth):
    vs = truth.versions_of(["A1", "A2"])
    assert truth.designating(vs, "2003-01-01").id == "A1"       # « 1 » en 2003, « 1er » ensuite
    assert truth.designating(vs, "2020-01-01").id == "A2"
    assert not truth.ambiguous_at(truth.article("A1"), "2003-01-01")


def test_designation_ambigue_a_la_date(truth):
    _art(truth.db, "D1", num="1", etat="VIGUEUR", debut="2000-01-01", fin=None)
    assert truth.ambiguous_at(truth.article("A1"), "2003-01-01")
    assert not truth.ambiguous_at(truth.article("A1"), "1995-01-01")


# -- lecture XML -------------------------------------------------------------

def test_parse_article_fixture_et_sentinelle():
    rec = parse_article(ET.fromstring((FIX / "article.xml").read_bytes()))
    assert rec["id"] == "KALIARTI000055028169"
    assert rec["idcc"] == "1090" and rec["etat"] == "VIGUEUR_NON_ETEN"
    assert rec["debut"] == "2026-07-01" and rec["fin"] is None      # 2999-01-01 → None
    assert json.loads(rec["sections"])[0][0]["titre"] == "Annexe"


def test_empreinte_normalisee():
    t = " ".join(["mot"] * 30)
    assert norm_hash(t + " Été.") == norm_hash(t.upper() + " ete")
    assert norm_hash("trop court") is None


# -- notation ------------------------------------------------------------------

def _q(qid, issue, node, adherent, strate="S3_extension_apres"):
    d = Designation(idcc="1", conteneur_titre=None, texte_cid="T", texte_titre=None, num="1")
    return Question(id=qid, strate=strate, date="2020-01-01", adherent=adherent, designation=d,
                    texte="", chronique=[], attendu=Attendu(issue=issue, node_id=node, debut="2019-01-01",
                                                            raison="", regle="R4"))


def test_notation():
    qs = [_q("q1", "non_opposable", "N1", False), _q("q2", "non_determinable", None, True),
          _q("q3", "applicable", "N3", True)]
    rs = [
        Resultat(question_id="q1", condition="c", reponse=Reponse(issue="applicable", node_id="kali_arti:N1")),
        Resultat(question_id="q2", condition="c", reponse=Reponse(issue="non_en_vigueur")),
        Resultat(question_id="q3", condition="c", reponse=None, erreur="refus"),
    ]
    s = score(qs, rs)["total"]
    assert s["issue_exacte"] == (0, 3)
    assert s["redaction_exacte"] == (1, 2)               # préfixe de la base ignoré
    assert s["opposabilite_exacte"] == (0, 1)
    assert s["reponse_au_lieu_d_abstention"] == (1, 1)
    assert s["abstention_a_tort"] == (1, 2)              # pas de réponse = abstention
    assert s["sans_reponse"] == (1, 3)
    assert s["reponse_juste"] == (0, 3)
    assert s["affirmation_fausse"] == (2, 3)            # q1 opposable à tort, q2 « aucune rédaction »
    assert s["reponse_incomplete"] == (0, 3)


# -- exécution par Claude Code (sans appel) -----------------------------------------

from juris.eval.llm import claude_command, parse_claude_output  # noqa: E402


def test_invocation_isolee():
    cmd = claude_command("système", model="sonnet", effort="medium")
    assert cmd[:2] == ["claude", "-p"]
    assert cmd[cmd.index("--tools") + 1] == ""                    # aucun outil
    assert cmd[cmd.index("--setting-sources") + 1] == ""          # aucun réglage
    assert {"--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"} <= set(cmd)


def test_lecture_de_la_sortie_claude():
    sortie = json.dumps({
        "is_error": False, "num_turns": 2, "total_cost_usd": 0.0145, "duration_ms": 5151,
        "structured_output": {"issue": "applicable", "node_id": None, "debut": None, "justification": "x"},
        "usage": {"input_tokens": 2, "cache_creation_input_tokens": 2371, "output_tokens": 488,
                  "output_tokens_details": {"thinking_tokens": 234}},
        "modelUsage": {"claude-sonnet-5-5": {"inputTokens": 2, "cacheCreationInputTokens": 2371,
                                             "outputTokens": 488}},
    })
    rep, err, _, conso = parse_claude_output(sortie)
    assert err is None and rep.issue == "applicable"
    assert conso["input_tokens"] == 2373 and conso["modeles"]["claude-sonnet-5-5"]["out"] == 488
    rep, err, _, _ = parse_claude_output(json.dumps({"is_error": True, "subtype": "error_max_turns"}))
    assert rep is None and err.startswith("erreur_claude")
    assert parse_claude_output("pas du json")[1] == "sortie_non_json"
    bad = json.dumps({"is_error": False, "structured_output": {"issue": "peut-etre"}})
    assert parse_claude_output(bad)[1].startswith("sortie_invalide")
