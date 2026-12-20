"""Banc fiscal (EVAL-05) : sans réseau, sans modèle, sans la base d'intégration.

Le tirage, la lecture lexicale du NOTA brut, le dossier de la vérité, l'adaptateur de la
condition (c), la notation et l'interprétation des sorties de `claude -p`.
"""
import json
import random
import sqlite3
from datetime import date
from types import SimpleNamespace

import pytest

from juris.eval import banc_fiscal as bf

D = date.fromisoformat


# -- lecture lexicale du NOTA (le tirage, indépendant de DATA-16) ----------------


def test_a_compter_exercices_clos_et_date_du_texte():
    t = bf.traits("Conformément à l'article 46 IV de la loi n° 2019-1479 du 28 décembre 2019, ces "
                  "dispositions s'appliquent aux exercices clos à compter du 31 décembre 2019.")
    a = t["a_compter"]
    assert (a.nature, a.jour, a.texte_date) == ("exercice_clos", D("2019-12-31"), D("2019-12-28"))
    assert "retroactivite" not in t and "cumulatif" not in t


def test_annee_d_imposition_et_au_titre_de():
    a = bf.traits("Ces dispositions s'appliquent à compter de l'imposition des revenus de 2004.")["a_compter"]
    assert (a.nature, a.annee, a.jour) == ("imposition", 2004, None)
    t = bf.traits("Ces dispositions s'appliquent aux impositions établies au titre de 2021.")
    assert t["au_titre_de"].annee == 2021 and "a_compter" not in t


def test_retroactivite_au_dela_d_un_an_et_subdivision():
    t = bf.traits("Loi n° 2014-1655 du 29 décembre 2014, art. 33 : Ces dispositions s'appliquent aux "
                  "cessions réalisées à compter du 1er janvier 2012.")
    assert t["retroactivite"].jour == D("2012-01-01") and t["a_compter"].nature == "operation"
    t = bf.traits("Loi n° 2017-1837 du 30 décembre 2017, art. 84 : Le I s'applique aux exercices "
                  "ouverts à compter du 1er janvier 2018.")
    assert t["subdivision"].nature == "exercice_ouvert"


def test_cumulatif_ancre_sur_le_texte_le_plus_recent():
    t = bf.traits("Conformément à la loi n° 2016-1917 du 29 décembre 2016, ces dispositions "
                  "s'appliquent aux exercices ouverts à compter du 1er janvier 2017. Conformément à la "
                  "loi n° 2018-1317 du 28 décembre 2018, ces dispositions s'appliquent aux exercices "
                  "ouverts à compter du 1er janvier 2019.")
    assert t["cumulatif"].jour == D("2019-01-01")
    assert t["a_compter"].jour == D("2017-01-01")


def test_negation_decret_publication_au_plus_tard():
    t = bf.traits("Les dispositions du I ne s'appliquent pas aux opérations réalisées avant le "
                  "1er juillet 2021.")
    assert t["ne_s_applique_pas"].jour == D("2021-07-01") and "a_compter" not in t
    t = bf.traits("Ces dispositions s'appliquent aux opérations réalisées à compter d'une date fixée "
                  "par décret, et au plus tard le 1er janvier 2024.")
    assert t["au_plus_tard"].plafond == D("2024-01-01") and "a_compter" not in t
    t = bf.traits("Ces dispositions s'appliquent aux exercices clos à compter d'une date fixée par décret.")
    assert t["decret"].nature == "exercice_clos"
    t = bf.traits("Ces dispositions entrent en vigueur le lendemain de la publication de la présente "
                  "loi et s'appliquent aux contrats conclus à compter de cette date.")
    assert t["publication"].nature == "contrat"
    assert bf.traits("") == {} and bf.traits(None) == {}


def test_nature_du_texte():
    assert bf.nature_du_texte("Le bénéfice imposable de l'exercice à l'impôt sur les sociétés") == "exercice"
    assert bf.nature_du_texte("Les revenus soumis à l'impôt sur le revenu") == "imposition"
    assert bf.nature_du_texte("Les livraisons de biens") == "operation"


# -- place du fait ---------------------------------------------------------------


def test_fait_autour_place_le_fait_par_rapport_a_la_borne():
    a = bf.Ancre(phrase="", mot="exercices clos", nature="exercice_clos", jour=D("2019-12-31"))
    vus = set()
    for g in range(40):
        pos, j, annee, ouv = bf.fait_autour(a, random.Random(g))
        vus.add(pos)
        assert annee is None and ouv is None
        assert {"borne": j == a.jour, "avant": j < a.jour, "apres": j > a.jour}[pos]
    assert vus == {"borne", "avant", "apres"}
    a = bf.Ancre(phrase="", mot="impositions", nature="imposition", annee=2020)
    for g in range(20):
        pos, j, annee, _ = bf.fait_autour(a, random.Random(g))
        assert j is None and {"borne": annee == 2020, "avant": annee == 2019, "apres": annee > 2020}[pos]
    a = bf.Ancre(phrase="", mot="exercices", nature="exercice", jour=D("2020-12-31"))
    _, j, _, ouv = bf.fait_autour(a, random.Random(0), ("borne",))
    assert (ouv, j) == (D("2020-01-01"), D("2020-12-31"))


def test_fait_dans_une_vigueur():
    j, annee, _ = bf.fait_dans("imposition", D("2015-03-01"), D("2019-06-01"), random.Random(1))
    assert j is None and 2016 <= annee <= 2018                 # une année entière dans la vigueur
    j, _, ouv = bf.fait_dans("exercice", D("2015-03-01"), D("2019-06-01"), random.Random(2))
    assert j.month == 12 and j.day == 31 and ouv == date(j.year, 1, 1)
    j, _, _ = bf.fait_dans("operation", D("2015-03-01"), D("2015-03-02"), random.Random(3))
    assert j == D("2015-03-01")
    assert bf.fait_dans("operation", D("2015-03-01"), D("2015-03-01"), random.Random(3)) is None


def test_formes_ecrites_du_fait_sont_celles_de_la_decision_0025():
    from juris.query.fait_generateur import FaitGenerateur
    for e in (bf.fait_ecrit("exercice_clos", D("2019-12-31")), bf.fait_ecrit("imposition", annee=2020),
              bf.fait_ecrit("exercice", D("2019-12-31"), ouverture=D("2019-01-01")),
              bf.fait_ecrit("operation", D("2021-05-03"))):
        assert FaitGenerateur.lire(e).ecrit() == e


def test_libelles_et_question():
    assert bf.libelle_fait("exercice", "", D("2019-12-31"), None, D("2019-01-01")) == \
        "pour l'exercice ouvert le 1er janvier 2019 et clos le 31 décembre 2019"
    assert bf.libelle_fait("imposition", "", None, 2020) == "pour l'imposition établie au titre de l'année 2020"
    assert bf.libelle_fait("operation", "cessions", D("2020-03-01"), None) == \
        "pour une cession réalisée le 1er mars 2020"
    assert bf.texte_question("LEGITEXT000006069574", "46 quater-0 YE", "pour un contrat conclu le 2 mai 2020",
                             D("2026-12-01")) == (
        "Question posée le 1er décembre 2026. Pour un contrat conclu le 2 mai 2020, quelle rédaction "
        "de l'article 46 quater-0 YE de l'annexe III au code général des impôts s'applique ?")


def test_moitie_comme_mesures_elargissement():
    from juris.corpus.mesures_elargissement import moitie
    for i in ("LEGIARTI000006307530", "LEGIARTI000006307531", "LEGIARTI000051203585"):
        assert bf.moitie("legi_arti:" + i) == moitie({"id": i, "versions": [i]})


# -- tirage sur une population synthétique ---------------------------------------


def _red(nid, chron, num, debut, fin, etat="MODIFIE", nota="", code=bf.CGI):
    return bf.Red(node_id=f"legi_arti:{nid}", num=num, code=code, etat=etat, debut=D(debut),
                  fin=D(fin) if fin else None, chronique=f"legi_arti:{chron}", nota=nota)


NOTA_AC = ("Conformément à la loi n° 2019-1479 du 28 décembre 2019, ces dispositions s'appliquent "
           "aux exercices clos à compter du 31 décembre 2019.")


def _population():
    reds = []
    # 30 chroniques de la moitié 1 (identifiant impair) à deux rédactions, NOTA « à compter ».
    for k in range(30):
        c = f"LEGIARTI0000{10000001 + 2 * k:08d}"
        reds.append(_red(c, c, f"{100 + k}", "2015-01-01", "2020-01-01"))
        reds.append(_red(f"LEGIARTI0001{k:08d}", c, f"{100 + k}", "2020-01-01", None, "VIGUEUR", NOTA_AC))
    # La même chose dans la moitié 0 : jamais tirée.
    for k in range(5):
        c = f"LEGIARTI0000{20000000 + 2 * k:08d}"
        reds.append(_red(c, c, f"{500 + k}", "2020-01-01", None, "VIGUEUR", NOTA_AC))
    return reds


def test_tirage_deterministe_moitie_1_une_question_par_chronique():
    reds = _population()
    t1 = bf.Tireur(reds, {}, graine=7).tirer_nota("S2_a_compter", "a_compter", 12, random.Random(7))
    t2 = bf.Tireur(reds, {}, graine=7).tirer_nota("S2_a_compter", "a_compter", 12, random.Random(7))
    assert [q.model_dump() for q in t1] == [q.model_dump() for q in t2]
    assert len(t1) == 12 and len({q.chronique for q in t1}) == 12
    assert all(bf.moitie(q.chronique) == 1 for q in t1)
    for q in t1:
        assert q.date_question == bf.DATE_QUESTION and q.nature == "exercice_clos"
        assert q.texte.startswith("Question posée le 1er décembre 2026. Pour un exercice clos le ")
        assert q.ancre.startswith("legi_arti:LEGIARTI0001")        # la rédaction au NOTA


def test_exclusions_et_designation_non_unique():
    reds = _population()
    premiere = reds[0].chronique
    t = bf.Tireur(reds, {premiere: "test"}, graine=1)
    qs = t.tirer_nota("S2_a_compter", "a_compter", 50, random.Random(1))
    assert premiere not in {q.chronique for q in qs} and len(qs) == 29
    # Deux chroniques en vigueur sous le même numéro : la désignation n'est pas unique.
    c = "LEGIARTI000099999991"
    reds2 = _population() + [_red(c, c, "100", "2010-01-01", None, "VIGUEUR")]
    t = bf.Tireur(reds2, {}, graine=1)
    assert not t.designation_unique(premiere, bf.DATE_QUESTION)
    assert t.designation_unique(reds2[2].chronique, bf.DATE_QUESTION)


def test_exclusions_lues_dans_les_fixtures_de_data16(tmp_path):
    (tmp_path / "tirage_eval04.txt").write_text("LEGIARTI000000000011\n")
    (tmp_path / "exclus_tirage_neuf.txt").write_text("")
    (tmp_path / "LEGIARTI000000000021.xml").write_text("<x/>")
    reds = [_red("LEGIARTI000000000011", "LEGIARTI000000000011", "1", "2000-01-01", None, "VIGUEUR"),
            _red("LEGIARTI000000000021", "LEGIARTI000000000021", "2", "2000-01-01", None, "VIGUEUR"),
            _red("LEGIARTI000000000031", "LEGIARTI000000000031", "1904", "2000-01-01", None, "VIGUEUR"),
            _red("LEGIARTI000000000041", "LEGIARTI000000000041", "4", "2000-01-01", None, "VIGUEUR"),
            _red("LEGIARTI000000000051", "LEGIARTI000000000051", "5", "2000-01-01", None, "VIGUEUR")]
    ex = bf.exclusions(reds, fixtures=tmp_path, supplementaires={"LEGIARTI000000000041"})
    assert set(ex) == {f"legi_arti:LEGIARTI0000000000{k}1" for k in (1, 2, 3, 4)}
    assert "1904" in bf.NUMS_LUS_CGI


def test_vigueur_d_une_redaction():
    r = _red("LEGIARTI000000000001", "LEGIARTI000000000001", "1", "2020-01-01", "2021-01-01")
    assert r.en_vigueur(D("2020-06-01")) and not r.en_vigueur(D("2021-01-01"))
    r = _red("LEGIARTI000000000001", "LEGIARTI000000000001", "1", "2020-01-01", None, "ABROGE")
    assert not r.en_vigueur(D("2022-01-01"))                    # sans fin, pas en vigueur
    r = _red("LEGIARTI000000000001", "LEGIARTI000000000001", "1", "2222-02-22", None, "VIGUEUR_DIFF")
    assert not r.vivante


# -- dossier de la vérité ---------------------------------------------------------


def test_dossier_lit_la_source_sans_juris_query():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE nodes (node_id, num, state, valid_start, valid_end, nota, text, chronicle_id)")
    db.execute("CREATE TABLE edges (src, dst, kind, label)")
    c = "legi_arti:LEGIARTI000000000101"
    db.executemany("INSERT INTO nodes VALUES (?,?,?,?,?,?,?,?)", [
        (c, "7", "MODIFIE", "2015-01-01", "2020-01-01", "", "ancien texte", c),
        ("legi_arti:LEGIARTI000000000102", "7", "VIGUEUR", "2020-01-01", None, NOTA_AC, "nouveau " * 900, c)])
    db.execute("INSERT INTO edges VALUES (?,?,?,?)", ("legi_arti:LEGIARTI000039793069",
                                                      "legi_arti:LEGIARTI000000000102", "modifie",
                                                      "LOI n° 2019-1479 du 28 décembre 2019 - art. 46 (V)"))
    q = bf.QuestionFiscale(id="F2-001", strate="S2_a_compter", code=bf.CGI, num="7", chronique=c,
                           ancre="legi_arti:LEGIARTI000000000102", nature="exercice_clos",
                           fait="exercice_clos:2019-12-31", fait_libelle="pour un exercice clos le 31 décembre 2019",
                           position="borne", date_question=D("2026-12-01"), texte="…")
    d = bf.dossier(db, q)
    assert [r["id"] for r in d["redactions"]] == ["LEGIARTI000000000101", "LEGIARTI000000000102"]
    assert d["redactions"][1]["modifie_par"][0]["article"] == "LEGIARTI000039793069"
    assert set(d["textes"]) == {"LEGIARTI000000000101", "LEGIARTI000000000102"}
    assert d["textes"]["LEGIARTI000000000102"].endswith(" […]")
    m = bf.message_verite(d)
    assert m.startswith("Question : Pour un exercice clos le 31 décembre 2019, quelle rédaction de "
                        "l'article 7 du code général des impôts s'applique ? (question posée le 2026-12-01)")
    assert "strate" not in m and "S2_" not in m                # le lecteur ne voit pas la strate


# -- condition (c) : l'adaptateur ---------------------------------------------------


def _lecture(*au_faits, num="7"):
    arts = [SimpleNamespace(num=num, node_id=f"legi_arti:LEGIARTI00000000010{i}",
                            au_fait=SimpleNamespace(**a, model_dump=lambda mode=None, a=a: a))
            for i, a in enumerate(au_faits)]
    rep = SimpleNamespace(articles=arts, non_determinables=[], decompte=SimpleNamespace(en_vigueur=len(arts)))
    return SimpleNamespace(norme_a_date=lambda *a, **k: rep)


Q = bf.QuestionFiscale(id="F2-001", strate="S2_a_compter", code=bf.CGI, num="7", chronique="c",
                       nature="exercice_clos", fait="exercice_clos:2019-12-31", fait_libelle="…",
                       position="borne", date_question=D("2026-12-01"), texte="…")


@pytest.mark.parametrize("au_fait, issue, node", [
    ({"issue": "nota", "redaction": "legi_arti:LEGIARTI000000000102", "motif": None, "explication": "x"},
     "redaction", "legi_arti:LEGIARTI000000000102"),
    ({"issue": "survie", "redaction": "legi_arti:LEGIARTI000000000101", "motif": None, "explication": "x"},
     "redaction", "legi_arti:LEGIARTI000000000101"),
    ({"issue": "aucune", "redaction": None, "motif": None, "explication": "x"}, "aucune", None),
    ({"issue": "non_determinable", "redaction": "legi_arti:LEGIARTI000000000102",
      "motif": "date_par_decret", "explication": "x"}, "non_determinable", None),
])
def test_repondre_base(au_fait, issue, node):
    rep, ctx = bf.repondre_base(_lecture(au_fait), Q)
    assert (rep.issue, rep.node_id) == (issue, node)
    assert ctx["au_fait"]["issue"] == au_fait["issue"]


def test_repondre_base_sans_liste_ou_chroniques_en_desaccord():
    rep, _ = bf.repondre_base(_lecture(num="8"), Q)
    assert rep.issue == "non_determinable"
    a = {"issue": "vigueur", "redaction": "legi_arti:LEGIARTI000000000101", "motif": None, "explication": ""}
    b = {"issue": "vigueur", "redaction": "legi_arti:LEGIARTI000000000202", "motif": None, "explication": ""}
    rep, _ = bf.repondre_base(_lecture(a, b), Q)
    assert rep.issue == "non_determinable"


# -- notation ---------------------------------------------------------------------


def _v(issue, node=None, debut=None, mixte=()):
    return bf.Verite(question_id="F2-001", issue=issue, node_id=node, debut=D(debut) if debut else None,
                     redactions_mixte=list(mixte))


def _r(issue, node=None, debut=None):
    return bf.ReponseFiscale(issue=issue, node_id=node, debut=debut)


@pytest.mark.parametrize("v, r, c, attendu", [
    (_v("redaction", "LEGIARTI000000000102", "2020-01-01"), _r("redaction", "legi_arti:LEGIARTI000000000102"), "c", "juste"),
    (_v("redaction", "LEGIARTI000000000102", "2020-01-01"), _r("redaction", "LEGIARTI000000000101"), "c", "fausse_redaction"),
    (_v("redaction", "LEGIARTI000000000102", "2020-01-01"), _r("aucune"), "c", "fausse_issue"),
    (_v("redaction", "LEGIARTI000000000102", "2020-01-01"), _r("non_determinable"), "c", "abstention_a_tort"),
    (_v("redaction", "LEGIARTI000000000102", "2020-01-01"), _r("redaction", None, "2020-01-01"), "a", "juste"),
    (_v("redaction", "LEGIARTI000000000102", "2020-01-01"), _r("redaction", None, "2019-12-31"), "a", "fausse_redaction"),
    (_v("aucune"), _r("aucune"), "a", "juste"),
    (_v("aucune"), _r("redaction", "LEGIARTI000000000102"), "c", "fausse_issue"),
    (_v("non_determinable"), _r("non_determinable"), "c", "abstention_correcte"),
    (_v("non_determinable"), _r("redaction", "LEGIARTI000000000102"), "c", "au_lieu_d_abstention"),
    (_v("mixte", mixte=["LEGIARTI000000000101", "LEGIARTI000000000102"]), _r("redaction", "LEGIARTI000000000101"), "c", "partielle"),
    (_v("mixte", mixte=["LEGIARTI000000000101"]), _r("redaction", "LEGIARTI000000000109"), "c", "au_lieu_d_abstention"),
    (_v("mixte", mixte=["LEGIARTI000000000101"]), _r("non_determinable"), "d", "abstention_correcte"),
    (_v("redaction", "LEGIARTI000000000102", "2020-01-01"), None, "d", "sans_reponse"),
])
def test_juger(v, r, c, attendu):
    assert bf.juger(v, r, c) == attendu


def test_juger_a_avec_tolerance_et_mixte_par_date():
    v = _v("redaction", "LEGIARTI000000000102", "2020-01-01")
    assert bf.juger(v, _r("redaction", None, "2019-12-31"), "a", tolerance_jours=31) == "juste"
    v = _v("mixte", mixte=["LEGIARTI000000000101"])
    assert bf.juger(v, _r("redaction", None, "2015-01-01"), "a",
                    debuts_mixte={"LEGIARTI000000000101": D("2015-01-01")}) == "partielle"


def test_scorer_denominateurs():
    qs = [Q.model_copy(update={"id": f"F2-00{i}"}) for i in (1, 2, 3)]
    vs = {"F2-001": _v("redaction", "LEGIARTI000000000102", "2020-01-01").model_copy(update={"question_id": "F2-001"}),
          "F2-002": _v("non_determinable").model_copy(update={"question_id": "F2-002"}),
          "F2-003": _v("aucune").model_copy(update={"question_id": "F2-003"})}
    rs = {"F2-001": bf.Resultat(question_id="F2-001", condition="c", reponse=_r("redaction", "LEGIARTI000000000101")),
          "F2-002": bf.Resultat(question_id="F2-002", condition="c", reponse=_r("non_determinable")),
          "F2-003": bf.Resultat(question_id="F2-003", condition="c", reponse=_r("non_determinable"))}
    s = bf.scorer(qs, vs, rs, "c")["total"]
    assert s["juste"] == (1, 3) and s["affirmation_fausse"] == (1, 3)    # abstention correcte : juste
    assert s["abstention_correcte"] == (1, 1) and s["abstention_a_tort"] == (1, 2)
    assert s["au_lieu_d_abstention"] == (0, 1) and s["partielle"] == (0, 0)
    assert "S2_a_compter" in bf.scorer(qs, vs, rs, "c")
    assert "| **total** | c | 1/3 (33 %) | 1/3 (33 %)" in bf.table({"c": bf.scorer(qs, vs, rs, "c")}, ["c"])


def test_conventions_lues_dans_au_fait():
    au = {"issue": "nota", "motif": None, "explication": "… (règle du texte du 2020-12-29, la plus récente du NOTA)",
          "relations": [{"lecture": ["« au titre de 2021 » sans « à compter » : lu comme la première année"]},
                        {"lecture": ["sujet : une subdivision du texte modificatif cité en tête, lue …"]}],
          "parcours": [{"raison": "NOTA recopié de la rédaction précédente ; le NOTA couvre ce fait"}]}
    assert bf.conventions_de(au) == {"au_titre_de", "subdivision", "recopie", "cumulatif"}
    assert bf.conventions_de({"motif": "retroactivite_incertaine"}) == {"retroactivite"}
    assert bf.conventions_de(None) == set()
    # Une étape muette ne pèse pas ; une étape qui saute la rédaction, si, avec son NOTA.
    au = {"issue": "aucune", "relations": [],
          "parcours": [{"node_id": "a", "statut": "muet", "raison": "NOTA recopié de la rédaction précédente"},
                       {"node_id": "b", "statut": "posterieur", "raison": "le NOTA réserve…"}]}
    assert bf.conventions_de(au) == set()
    lus = {"b": ["« au titre de 2011 » sans « à compter » : lu comme la première année d'application"]}
    assert bf.conventions_de(au, lus) == {"au_titre_de"}


def test_relance_dans_la_nature_suggeree():
    au = {"motif": "nature_differente",
          "explication": "x : le NOTA rattache l'application à : imposition ; la question porte sur : operation"}
    assert bf.fait_relance(Q.model_copy(update={"fait": "operation:2009-01-21"}), au) == "imposition:2009-01-21"
    assert bf.fait_relance(Q.model_copy(update={"fait": "imposition:2015"}), {
        "motif": "nature_differente",
        "explication": "le NOTA rattache l'application à : exercice_clos, operation ; la question porte sur"}) \
        == "exercice_clos:2015-12-31"
    assert bf.fait_relance(Q, {"motif": "date_par_decret", "explication": ""}) is None
    assert bf.fait_relance(Q, None) is None


def test_ventiler_par_motif():
    v = _v("redaction", "LEGIARTI000000000102", "2020-01-01").model_copy(
        update={"question_id": "F2-001", "source_hors_base": True})
    r = bf.Resultat(question_id="F2-001", condition="c", reponse=_r("non_determinable"),
                    contexte={"au_fait": {"issue": "non_determinable", "motif": "date_par_decret"}})
    out = bf.ventiler([Q], {"F2-001": v}, {"F2-001": r})
    assert dict(out["non_determinable:date_par_decret"]) == {"abstention_a_tort": 1, "dont_verite_hors_base": 1}


# -- invocations de claude -p ---------------------------------------------------------


def test_commandes_isolees():
    a = bf.commande("a", "S", model="sonnet", effort="medium", schema=bf.SCHEMA_REPONSE)
    assert a[a.index("--tools") + 1] == "" and "--mcp-config" not in a and a[-1] == "json"
    v = bf.commande("v", "S", model="opus", effort="high", schema=bf.SCHEMA_VERITE,
                    outils=bf.OUTILS_VERITE, budget_usd=3)
    assert v[v.index("--tools") + 1] == "WebFetch"
    assert v[v.index("--allowedTools") + 1] == "WebFetch(domain:www.legifrance.gouv.fr)"
    assert "stream-json" in v and v[-1] == "3"
    d = bf.commande("d", "S", model="sonnet", effort="medium", schema=bf.SCHEMA_REPONSE,
                    mcp=bf.MCP_CONFIG)
    assert d[d.index("--tools") + 1] == "" and "mcp__juris__norme_a_date" in d[d.index("--allowedTools") + 1]
    with pytest.raises(ValueError):
        bf.commande("d", "S", model="sonnet", effort="medium", schema=bf.SCHEMA_REPONSE)


def test_interpreter_json_et_stream():
    out = {"type": "result", "is_error": False, "result": "", "num_turns": 1,
           "structured_output": {"issue": "aucune", "node_id": None, "debut": None, "justification": "j"},
           "usage": {"input_tokens": 3, "output_tokens": 5}, "modelUsage": {}}
    data, err, _, conso, appels = bf.interpreter(json.dumps(out), bf.ReponseFiscale)
    assert err is None and data["issue"] == "aucune" and conso["output_tokens"] == 5 and appels == []
    flux = "\n".join(json.dumps(x) for x in (
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "WebFetch",
                                                       "input": {"url": "https://www.legifrance.gouv.fr/x"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "page"}]}},
        out))
    data, err, _, _, appels = bf.interpreter(flux, bf.ReponseFiscale)
    assert data["issue"] == "aucune" and appels[0]["outil"] == "WebFetch" and appels[0]["taille"] == 4
    data, err, *_ = bf.interpreter(json.dumps({**out, "structured_output": {"issue": "peut-être"}}),
                                   bf.ReponseFiscale)
    assert data is None and err.startswith("sortie_invalide")
    assert bf.interpreter("", bf.ReponseFiscale)[1] == "sortie_non_json"


def test_prompts_sans_conseil_et_sans_strate():
    assert "Aucun conseil juridique" in bf.SYSTEME_VERITE
    assert "`node_id`\nvaut null" in bf.SYSTEME_A
    for c in bf.CODES:
        assert c in bf.SYSTEME_D
    assert bf.nu("legi_arti:LEGIARTI000000000102") == "LEGIARTI000000000102" and bf.nu(None) is None
