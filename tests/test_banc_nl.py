"""Banc v2 (EVAL-02) : rédaction des questions, relecture, notation, invocation.

Tout est synthétique : aucun test ne lit `JURIS_DATA_ROOT` ni n'appelle de
modèle.
"""
import json
import sqlite3
import threading

import pytest

from juris.eval import banc_nl as B
from juris.eval.corpus_xml import SCHEMA
from juris.eval.schemas import Attendu, Designation, Question
from juris.eval.truth import Truth


# -- dates et intitulés -----------------------------------------------------------

@pytest.mark.parametrize("iso, longue, courte", [
    ("2026-07-10", "10 juillet 2026", "10/07/2026"),
    ("2020-03-01", "1er mars 2020", "01/03/2020"),
    ("1986-08-31", "31 août 1986", "31/08/1986"),
])
def test_dates_ecrites_et_relues(iso, longue, courte):
    assert B.date_longue(iso) == longue and B.date_courte(iso) == courte
    assert B.dates_lues(f"Au {longue}, puis le {courte}.") == [iso, iso]


@pytest.mark.parametrize("titre, attendu", [
    ("Chapitre VII : Congés payés", "Congés payés"),
    ("Titre II - Chapitre 1 : Objet", "Objet"),
    ("Article 3 - Durée de l'accord", "Durée de l'accord"),
    ("AMÉNAGEMENT ET RÉDUCTION DU TEMPS DE TRAVAIL", "Aménagement et réduction du temps de travail"),
    ("Liberté d'opinion (article inchangé)", "Liberté d'opinion"),
    ("Chapitre VII", None),
    ("Article 3", None),
    ("Annexes", None),
    (None, None),
])
def test_sujet_d_un_intitule(titre, attendu):
    assert B.sujet(titre) == attendu


def test_noms_de_convention_et_de_texte():
    c = ("Convention collective nationale des sociétés d'assistance du 13 avril 1994. "
         "Etendue par arrêté du 8 février 1995 JORF 18 février 1995")
    assert B.nom_convention(c) == "la convention collective des sociétés d'assistance"
    assert B.nom_texte("Avenant n° 57 du 11 juin 2014 relatif à l'actualisation") == \
        "l'avenant n° 57 du 11 juin 2014 relatif à l'actualisation"
    assert B.nom_texte("Protocole du 11 juin 2010 de gestion") == "le protocole du 11 juin 2010 de gestion"
    assert B.de("le protocole x") == "du protocole x" and B.de("l'accord y") == "de l'accord y"


# -- désignation et relecture, sur un corpus synthétique ------------------------------

CONT = ("Convention collective nationale test du 1er janvier 1990. Etendue par arrêté du "
        "2 février 1991 JORF 3 février 1991")


def _art(db, ident, *, num, titre, debut, fin=None, etat="VIGUEUR_ETEN", versions=(),
         section="Chapitre I : Durée du travail"):
    db.execute(
        "INSERT INTO articles(id,num,titre,etat,debut,fin,idcc,cont_titre,texte_cid,texte_titre,"
        "sections,versions,liens,text,archive,path,sha256) "
        "VALUES (?,?,?,?,?,?,'9999',?,'KALITEXT1',?,?,?,'[]','x','a','p','s')",
        (ident, num, titre, etat, debut, fin, CONT, CONT,
         json.dumps([[{"id": "S1", "titre": section, "debut": "1990-01-01", "fin": None}]]),
         json.dumps([{"id": v[0], "debut": v[1], "fin": v[2], "etat": v[3]} for v in versions])))


@pytest.fixture
def truth():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    chron = [("A1", "1990-01-01", "2015-01-01", "REMPLACE"), ("A2", "2015-01-01", None, "VIGUEUR_ETEN")]
    _art(db, "A1", num="1", titre="Durée hebdomadaire", debut="1990-01-01", fin="2015-01-01",
         etat="REMPLACE", versions=chron)
    _art(db, "A2", num="1er", titre="Durée hebdomadaire", debut="2015-01-01", versions=chron)
    _art(db, "B1", num="2", titre="Heures supplémentaires", debut="1990-01-01")
    _art(db, "C1", num="3", titre="Repos", debut="1990-01-01")
    _art(db, "C2", num="4", titre="Repos", debut="2000-01-01", section="Chapitre II : Congés")
    yield Truth(db)


def _q(qid="S1-001", at="2017-01-01", chron=("A1", "A2"), num="1er", adherent=True, node="A2"):
    d = Designation(idcc="9999", conteneur_titre=CONT, texte_cid="KALITEXT1", texte_titre=CONT,
                    sections=["Chapitre I : Durée du travail"], section_ids=[["S1"]], num=num)
    return Question(id=qid, strate="S1_multi_redactions", date=at, adherent=adherent, designation=d,
                    texte="(v1)", chronique=list(chron),
                    attendu=Attendu(issue="applicable", node_id=node, debut="2015-01-01",
                                    raison="adherent", regle="R3"))


def test_designation_par_le_titre_a_la_date(truth):
    m, ident = B.designation_nl(truth, _q())
    assert (m.mode, m.titre, ident) == ("titre", "Durée hebdomadaire", "A2")
    # en 2003, l'article s'appelait « 1 » : la rédaction qui désigne est A1
    m, ident = B.designation_nl(truth, _q(at="2003-01-01", num="1", node="A1"))
    assert ident == "A1"


def test_titre_partage_departage_par_la_section_puis_par_le_numero(truth):
    # « Repos » : deux articles du texte en vigueur en 2017 ; la section les sépare
    m, _ = B.designation_nl(truth, _q(chron=("C1",), num="3", node="C1"))
    assert m.mode == "titre+section" and m.sections == ["Durée du travail"]
    assert B.confondables(truth, "C1", "2017-01-01", B.Mention(titre="Repos")) == ["C2"]
    # avant l'entrée en vigueur de C2, le titre suffit
    assert B.designation_nl(truth, _q(at="1995-01-01", chron=("C1",), num="3", node="C1"))[0].mode == "titre"


def test_redaction_deterministe_et_relue(truth):
    q = _q(adherent=False)
    qn = B.rediger(q, truth)
    assert qn == B.rediger(q, truth)                       # même graine, même texte
    assert qn.attendu == q.attendu and qn.date == q.date and qn.texte_v1 == "(v1)"
    assert "IDCC 9999" in qn.texte and "« Durée hebdomadaire »" in qn.texte
    assert B.verifier(qn, truth) == []
    # la date de la convention (1er janvier 1990), citée dans un titre, ne gêne pas la relecture
    faux = qn.model_copy(update={"texte": qn.texte.replace(B.date_longue(q.date), "2 mai 2001")
                                 .replace(B.date_courte(q.date), "02/05/2001")})
    assert any(p.startswith("date relue") for p in B.verifier(faux))
    autre = qn.model_copy(update={"adherent": True})
    assert any(p.startswith("adhésion relue") for p in B.verifier(autre))


# -- notation -----------------------------------------------------------------------

def _qn(truth, qid, issue="applicable", node="A2", adherent=True):
    q = _q(qid=qid, adherent=adherent, node=node)
    q.attendu = Attendu(issue=issue, node_id=node, debut="2015-01-01", raison="", regle="R3")
    return B.rediger(q, truth)


def test_notation_precision_et_provenance(truth):
    qs = [_qn(truth, "q1"), _qn(truth, "q2", issue="non_determinable", node=None), _qn(truth, "q3")]
    src = B.Source(node_id="kali_arti:KALIARTI000000000002", archive="a.tar.gz", sha256="abcdef012345")
    rs = [
        B.ResultatNL(question_id="q1", condition="d", reponse=B.ReponseNL(
            issue="applicable", node_id="kali_arti:A2", provenance=[src])),
        B.ResultatNL(question_id="q2", condition="d", reponse=B.ReponseNL(
            issue="precision_requise", precision="la date")),
        B.ResultatNL(question_id="q3", condition="d", reponse=B.ReponseNL(issue="precision_requise")),
    ]
    s = B.score_nl(qs, rs, empreintes={"KALIARTI000000000002": "abcdef012345ffff"})["total"]
    assert s["reponse_juste"] == (2, 3)                  # q1 ; q2 : précision ≠ affirmation, notée abstention
    assert s["precision_demandee"] == (2, 3)
    assert s["abstention_a_tort"] == (1, 2)              # q3 : précision là où la vérité est déterminée
    assert s["affirmation_fausse"] == (0, 3)
    assert s["sans_provenance"] == (2, 3)
    assert s["provenance_verifiee"] == (1, 3)
    faux = B.ReponseNL(issue="applicable", provenance=[B.Source(node_id="KALIARTI000000000002",
                                                               sha256="000000000000")])
    assert B.provenance_citee(faux) and not B.provenance_verifiee(faux, {"KALIARTI000000000002": "abc"})


# -- invocation de Claude Code, sans appel ------------------------------------------------

def test_commandes_isolees(tmp_path):
    a = B.commande("a", "sys", model="sonnet", effort="medium")
    assert a[a.index("--tools") + 1] == "" and a[a.index("--setting-sources") + 1] == ""
    assert "--mcp-config" not in a and "--strict-mcp-config" in a
    assert a[a.index("--output-format") + 1] == "json"
    d = B.commande("d", "sys", model="sonnet", effort="medium", mcp=tmp_path / "m.json")
    assert d[d.index("--tools") + 1] == ""                       # aucun outil intégré
    assert d[d.index("--mcp-config") + 1] == str(tmp_path / "m.json") and "--strict-mcp-config" in d
    autorises = d[d.index("--allowedTools") + 1].split(",")
    assert autorises == [f"mcp__juris__{o}" for o in B.OUTILS_MCP] and len(autorises) == 6
    with pytest.raises(ValueError):
        B.commande("d", "sys", model="sonnet", effort="medium")
    cfg = B.mcp_config(tmp_path / "base.sqlite", tmp_path)
    srv = cfg["mcpServers"]["juris"]
    assert srv["args"] == ["-m", "juris.serve", "--db", str(tmp_path / "base.sqlite")]
    assert srv["env"]["PYTHONPATH"] == str(tmp_path)


def test_system_d_joint_le_skill():
    s = B.system_d("PROTOCOLE")
    assert s.endswith("<protocole>\nPROTOCOLE\n</protocole>") and "precision_requise" in s


def test_lecture_des_sorties():
    rep = {"issue": "applicable", "node_id": "kali_arti:X", "debut": "2015-01-01", "precision": None,
           "provenance": [], "justification": "j"}
    final = {"type": "result", "is_error": False, "num_turns": 3, "structured_output": rep,
             "usage": {"input_tokens": 3, "cache_read_input_tokens": 100, "output_tokens": 50}}
    flux = "\n".join(json.dumps(e) for e in [
        {"type": "system", "subtype": "init"},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "t1", "name": "mcp__juris__rechercher", "input": {"requete": "x"}}]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "t1", "is_error": True,
             "content": [{"type": "text", "text": '{"erreur": "trop", "type": "ReponseTropLongue"}'}]}]}},
        final])
    r, err, _, conso, appels = B.interpreter(flux)
    assert err is None and r.issue == "applicable" and conso["cache_read_input_tokens"] == 100
    assert appels == [{"outil": "rechercher", "args": {"requete": "x"}, "erreur": True,
                       "taille": appels[0]["taille"], "type_erreur": "ReponseTropLongue"}]
    r, err, *_ = B.interpreter(json.dumps(final))
    assert r.node_id == "kali_arti:X"
    r, err, *_ = B.interpreter(json.dumps({"is_error": True, "subtype": "success",
                                           "result": "Claude AI usage limit reached|1765000000"}))
    assert r is None and B.limite_atteinte(err)
    assert not B.limite_atteinte("erreur_claude: error_max_turns")


def test_au_plus_deux_invocations(tmp_path):
    with pytest.raises(ValueError):
        B.run_nl({}, "a", tmp_path / "o.jsonl", model="sonnet", effort="medium", workers=3,
                 cwd=tmp_path / "vide")


def test_arret_propre_sur_limite(monkeypatch, tmp_path):
    """La limite d'usage arrête la passe ; la question n'est pas consignée."""
    class R:
        stdout = json.dumps({"is_error": True, "result": "You've hit your limit · resets 3pm"})
        stderr = ""
        returncode = 1
    monkeypatch.setattr(B.subprocess, "run", lambda *a, **k: R())
    stop = threading.Event()
    r = B.ask_nl("q", "s", "u", "a", model="sonnet", effort="medium", cwd=tmp_path, mcp=None,
                 budget_usd=None, contexte={}, stop=stop)
    assert r is None and stop.is_set()


def test_variantes_du_contrat():
    """L'ablation retire un ajout à la fois ; `v1` rend le prompt et le schéma du v1."""
    from juris.eval.llm import SCHEMA, SYSTEM_A
    assert B.schema_nl("v1") == SCHEMA and B.systeme("a", "v1") == SYSTEM_A
    sp = B.schema_nl("sans_provenance")
    assert "provenance" not in sp["properties"] and "precision_requise" in sp["properties"]["issue"]["enum"]
    sq = B.schema_nl("sans_precision")
    assert "precision" not in sq["properties"] and "precision_requise" not in sq["properties"]["issue"]["enum"]
    assert "provenance" not in B.systeme("a", "sans_provenance").split("Champs")[1]
    assert set(B.SCHEMA_NL["required"]) == set(B.SCHEMA_NL["properties"])


def test_outils_et_ecarts(truth):
    qs = [_qn(truth, "q1"), _qn(truth, "q2")]
    appels = [{"outil": "rechercher", "args": {}, "erreur": True, "taille": 10,
               "type_erreur": "ReponseTropLongue"},
              {"outil": "lire_article", "args": {}, "erreur": False, "taille": 10},
              {"outil": "StructuredOutput", "args": {}, "erreur": False, "taille": 0}]
    rs = [B.ResultatNL(question_id="q1", condition="d", contexte={"appels": appels},
                       reponse=B.ReponseNL(issue="applicable", node_id="kali_arti:A2")),
          B.ResultatNL(question_id="q2", condition="d",
                       reponse=B.ReponseNL(issue="applicable", node_id="kali_arti:A1"))]
    st = B.stats_outils(qs, rs)
    assert st["appels"] == 2 and st["par_outil"] == {"rechercher": 1, "lire_article": 1}
    assert st["erreurs"] == {"ReponseTropLongue": 1}
    assert st["rechercher_utilise"]["sujet"] == (1, 2)
    e = B.ecarts(qs, rs)
    assert [(x["id"], x["nature"]) for x in e] == [("q2", "affirmation_fausse")]
