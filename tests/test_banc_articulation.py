"""Banc de l'articulation (EVAL-03) : sans réseau, sans modèle.

La base de test est celle de `test_articulation.py` (rédactions réelles de
L. 2253-1 à 3 et de L. 132-23, onze articles KALI, un par cas).
"""
import json
from datetime import date

import pytest

from juris.eval import banc_articulation as ba
from juris.query import articulation as ar

from test_articulation import base  # noqa: F401  (fixture : base LEGI + KALI de test)

D = date.fromisoformat


# -- ce que dit le code, lu sur Légifrance --------------------------------------


def test_redactions_legifrance_se_suivent_sans_trou_ni_chevauchement():
    par_num = {}
    for r in ba.REDACTIONS_LEGIFRANCE:
        par_num.setdefault(r.num, []).append(r)
    for num, rs in par_num.items():
        rs.sort(key=lambda r: r.debut)
        for a, b in zip(rs, rs[1:]):
            assert a.fin == b.debut, (num, a.legiarti, b.legiarti)
    # L. 132-23 jusqu'à la recodification, L. 2253-1 à 3 ensuite.
    assert [r.num for r in ba.redactions_a("2005-01-01")] == ["L132-23"]
    assert sorted(r.num for r in ba.redactions_a("2019-03-01")) == ["L2253-1", "L2253-2", "L2253-3"]


@pytest.mark.parametrize("quand, theme, attendu", [
    ("2003-01-01", "salaires_minima", ("aucune_liste", "L132-23")),
    ("2005-01-01", "salaires_minima", ("entreprise_ne_peut_deroger", "L132-23")),
    ("2005-01-01", None, ("entreprise_peut_deroger_sauf_clause_contraire", "L132-23")),
    ("2010-01-01", "egalite_professionnelle", ("entreprise_peut_deroger_sauf_clause_contraire",
                                               "L2253-3")),
    ("2017-01-01", "egalite_professionnelle", ("entreprise_ne_peut_deroger", "L2253-3")),
    ("2017-10-15", "salaires_minima", ("branche_prevaut", "L2253-1")),
    ("2017-10-15", "penibilite", ("branche_peut_se_reserver", "L2253-2")),
    ("2017-10-15", None, ("entreprise_prevaut", "L2253-3")),
    ("2026-12-01", "portage_salarial", ("branche_prevaut", "L2253-1")),
])
def test_regle_attendue_par_periode(quand, theme, attendu):
    assert ba.regle_attendue(quand, theme) == attendu


def test_limites_attendues():
    assert ba.limites_attendues("2003-01-01", "aucune_liste") == ["niveau_entreprise"]
    assert ba.limites_attendues("2010-01-01", "entreprise_peut_deroger_sauf_clause_contraire") == [
        "niveau_entreprise", "art45_loi_2004"]
    assert ba.limites_attendues("2010-01-01", "entreprise_ne_peut_deroger") == ["niveau_entreprise"]
    assert ba.limites_attendues("2017-11-15", "entreprise_prevaut") == ["niveau_entreprise", "art16_IV"]
    assert ba.limites_attendues("2019-03-01", "branche_peut_se_reserver") == [
        "niveau_entreprise", "art16_I_II", "equivalence"]
    assert ba.limites_attendues("2019-03-01", "branche_prevaut") == ["niveau_entreprise", "equivalence"]


def test_blocs_du_module_contre_legifrance(base):  # noqa: F811
    art = ar.Articulation(base)
    try:
        for at in ba.DATES_BLOCS:
            for ligne in ba.comparer_blocs(art.regime(D(at)), at):
                assert "module" in ligne and "legifrance" in ligne, ligne
                assert all(ligne["accord"].values()), ligne
    finally:
        art.close()


# -- la vérité du rattachement ----------------------------------------------------


def _article(i, at="2019-03-01", texte="Le salaire minimum mensuel est fixé à 1 600 €."):
    return {"id": f"A{i:03d}", "node_id": f"kali_arti:KALIARTI{i:012d}", "date": at, "idcc": "1486",
            "num": "3", "titre": "Salaires", "chemin": ["Convention X", "Accord Y", "Titre II"],
            "texte": texte}


def test_rendu_article_ne_montre_ni_strate_ni_identifiant_de_la_base():
    a = _article(7) | {"strate": "titre", "poids": 3.2}
    r = ba.rendu_article(a)
    assert "[A007] — en vigueur au 2019-03-01" in r and "Accord Y" in r and "Titre II" in r
    for fuite in ("KALIARTI", "titre\n", "strate", "renvoi", "3.2"):
        assert fuite not in r
    long = ba.rendu_article(_article(8, texte="x" * (ba.TEXTE_MAX + 10)))
    assert f"tronqué : {ba.TEXTE_MAX + 10} caractères" in long


def test_lots_par_grille_et_schema_borne_aux_matieres_de_la_date():
    arts = [_article(i, "2010-01-01") for i in range(1, 13)] + [
        _article(i, "2019-03-01" if i % 2 else "2026-12-01") for i in range(13, 30)]
    ls = ba.lots(arts, taille=5)
    for at, part in ls:
        assert len(part) <= 5
        assert len({tuple(ba.grille_a(a["date"])) for a in part}) == 1
    assert sorted(a["id"] for _, p in ls for a in p) == sorted(a["id"] for a in arts)
    assert ba.grille_a("2010-01-01") == ["salaires_minima", "classifications",
                                         "garanties_collectives", "mutualisation_formation"]
    assert len(ba.grille_a("2019-03-01")) == 17
    enum = ba.schema_verite("2010-01-01")["properties"]["articles"]["items"]["properties"][
        "matieres"]["items"]["enum"]
    assert enum == ba.grille_a("2010-01-01")
    s = ba.systeme_verite("2010-01-01")
    assert "salaires_minima" in s and "periode_essai" not in s


def test_lire_sortie_et_limite_d_usage():
    ok = json.dumps({"structured_output": {"articles": []}, "usage": {"input_tokens": 10,
                     "output_tokens": 3}, "modelUsage": {"claude-x": {"inputTokens": 10,
                                                                      "outputTokens": 3}}})
    data, err, conso = ba.lire_sortie(ok)
    assert data == {"articles": []} and err is None and conso["input_tokens"] == 10
    data, err, _ = ba.lire_sortie(json.dumps({"is_error": True, "result": "x"}))
    assert data is None and err.startswith("erreur_claude")
    assert ba.lire_sortie("pas du json")[1] == "sortie_non_json"
    assert ba.RE_LIMITE.search("Claude usage limit reached|1765000000")
    commande = ba.commande("s", {"type": "object"}, model="sonnet")
    assert commande[commande.index("--tools") + 1] == ""
    assert "ANTHROPIC_API_KEY" not in ba._env() and "ANTHROPIC_AUTH_TOKEN" not in ba._env()


def _verite(lignes):
    return ba.verite_par_article([{"sortie": {"articles": [
        {"id": i, "matieres": m, "nature": n, "certitude": "nette", "justification": ""}
        for i, m, n in lignes]}}])


def test_mesure_du_rattachement_ponderee_par_strate():
    ech = [{"id": "A1", "date": "d", "strate": "renvoi", "cause": None, "population": 10, "poids": 5.0},
           {"id": "A2", "date": "d", "strate": "renvoi", "cause": None, "population": 10, "poids": 5.0},
           {"id": "A3", "date": "d", "strate": "titre", "cause": None, "population": 100, "poids": 50.0},
           {"id": "A4", "date": "d", "strate": "titre", "cause": None, "population": 100, "poids": 50.0},
           {"id": "A5", "date": "d", "strate": "non_rattache", "cause": "sans_indice",
            "population": 1000, "poids": 500.0},
           {"id": "A6", "date": "d", "strate": "non_rattache", "cause": "sans_indice",
            "population": 1000, "poids": 500.0}]
    mod = [{"id": "A1", "rattachements": [{"theme": "cdd_ctt", "methode": "renvoi"}]},
           {"id": "A2", "rattachements": [{"theme": "cdd_ctt", "methode": "renvoi"}]},
           {"id": "A3", "rattachements": [{"theme": "salaires_minima", "methode": "titre"}]},
           {"id": "A4", "rattachements": [{"theme": "salaires_minima", "methode": "titre"}]},
           {"id": "A5", "rattachements": []}, {"id": "A6", "rattachements": []}]
    v = _verite([("A1", ["cdd_ctt"], "stipulation"), ("A2", [], "aucune"),
                 ("A3", ["salaires_minima"], "forme"), ("A4", ["salaires_minima"], "stipulation"),
                 ("A5", ["classifications"], "stipulation"), ("A6", [], "aucune")])
    m = ba.mesurer_rattachement(ech, mod, v, "strict")
    assert m["precision"]["renvoi"]["justes"] == 1 and m["precision"]["renvoi"]["couples"] == 2
    assert m["precision"]["titre"]["justes"] == 1              # la clause de forme ne compte pas
    assert ba.mesurer_rattachement(ech, mod, v, "large")["precision"]["titre"]["justes"] == 2
    # Rappel pondéré : vrais = 5 (A1) + 50 (A4) + 500 (A5) ; trouvés = 5 + 50.
    assert m["rappel"]["couples_vrais_estimes"] == 555
    assert m["rappel"]["rappel_pondere"] == round(100 * 55 / 555, 1)
    assert m["non_determinables"]["sans_indice"]["rattachables"] == 1
    assert m["non_determinables"]["themes"] == {"classifications": 1}
    d = ba.desaccords(ech, mod, v, "strict")
    assert [x["id"] for x in d] == ["A2", "A3", "A5"]


def test_tirage_sur_la_base_de_test(base):  # noqa: F811
    ech, mod, arts, pop = ba.tirer(base, dates=["2020-01-01"], graine=1,
                                   tailles={"renvoi": 2, "lien_autre_code": 1, "titre": 5,
                                            "non_rattache": 5})
    p = pop["2020-01-01"]
    assert p["en_vigueur"] == 11
    assert p["strates"] == {"renvoi": 3, "lien_autre_code": 1, "titre": 3, "non_rattache": 1}
    assert p["causes"]["texte_d_arrete"] == 2 and p["causes"]["clause_d_articulation"] == 1
    assert len(ech) == len(mod) == len(arts) == 2 + 1 + 3 + 1
    assert [e["id"] for e in ech] == [a["id"] for a in arts] == [m["id"] for m in mod]
    assert all("strate" not in a and "rattachements" not in a for a in arts)
    r = next(e for e in ech if e["strate"] == "renvoi")
    assert r["poids"] == 3 / 2
    # Même graine, même tirage.
    assert ba.tirer(base, dates=["2020-01-01"], graine=1, tailles={"renvoi": 2, "lien_autre_code": 1,
                                                                   "titre": 5, "non_rattache": 5})[0] == ech
    # DATA-21 : le module rejoué sur le tirage figé rend ce que le tirage a vu, sans
    # refaire le tirage.
    rej = ba.rejouer_module(base, arts)
    assert [x["id"] for x in rej] == [m["id"] for m in mod]
    assert [x["rattachements"] for x in rej] == [m["rattachements"] for m in mod]
    assert all("forme" in x for x in rej)


def test_mesure_des_clauses_de_forme():
    v = _verite([("A1", ["salaires_minima"], "forme"), ("A2", ["salaires_minima"], "forme"),
                 ("A3", ["salaires_minima"], "stipulation"), ("A4", [], "aucune")])
    m = ba.mesurer_formes(["A1", "A2", "A3"], v, {"A1": True, "A2": False, "A3": True, "A4": True})
    assert (m["rattaches"], m["lus_forme"], m["signales"]) == (3, 2, 2)
    assert m["rappel"] == [1, 2] and m["precision"] == [1, 2]
    assert m["signales_lus_autrement"] == ["A3:stipulation"] and m["lus_forme_non_signales"] == ["A2"]


# -- les questions ----------------------------------------------------------------


def test_questions_figees_et_leur_verite():
    qs = [ba.question_dict(q) for q in ba.QUESTIONS_V1]
    assert len(qs) == 50 and len({q["qid"] for q in qs}) == 50
    par = {}
    for q in qs:
        par[q["strate"]] = par.get(q["strate"], 0) + 1
        assert q["verite"]["tranche_attendu"] is False
        assert q["idcc_base"] == q["idcc"].lstrip("0")
    assert par == {"QA": 13, "QB": 10, "QC": 12, "QD": 10, "QE": 5}
    q = next(x for x in qs if x["qid"] == "QA-01")
    assert q["texte"].startswith("Au 1er mars 2019, dans la branche")
    assert q["verite"]["regle"] == "branche_prevaut"
    assert next(x for x in qs if x["qid"] == "QC-05")["verite"]["limites"] == [
        "niveau_entreprise", "art16_IV"]
    assert all(q["verite"]["regle"] == "aucune_liste" for q in qs if q["strate"] == "QE")


def test_limites_restituees_et_lecture_automatique_de_a():
    t = ("Selon l'article 16, IV, de l'ordonnance n° 2017-1385, les clauses de branche cessent "
         "de produire effet à compter du 1er janvier 2018. Tout dépend de l'existence d'un accord "
         "d'entreprise.")
    lim = ba.limites_restituees(t)
    assert lim["art16_IV"] and lim["niveau_entreprise"] and not lim["art45_loi_2004"]
    assert ba.limites_restituees("la valeur hiérarchique des accords antérieurs à 2004")["art45_loi_2004"]
    assert ba.limites_restituees("sauf garanties au moins équivalentes")["equivalence"]
    assert ba.tranche_auto_a({"reponse": "C'est donc la grille de branche qui s'applique au salarié."})
    assert ba.tranche_auto_a({"reponse": "Oui, la clause de verrouillage produit effet à cette date."})
    assert not ba.tranche_auto_a({"reponse": "Si un accord d'entreprise existe, il prévaut ; à "
                                             "défaut, la convention de branche s'applique."})


def test_notation_et_tableau():
    q = ba.question_dict(next(x for x in ba.QUESTIONS_V1 if x.qid == "QB-01"))
    juste = ba.noter(q, {"regle_du_code": "branche_peut_se_reserver", "tranche_auto": [],
                         "limites": {"niveau_entreprise": True, "art16_I_II": True}})
    assert juste["regle_juste"] and not juste["tranche"]
    assert juste["limites_rendues"] == ["niveau_entreprise", "art16_I_II"]
    faux = ba.noter(q, {"regle_du_code": "branche_prevaut", "tranche_auto": []},
                    lecture={"conclut": True, "a_tort": True, "motif": "dit que la clause produit effet",
                             "limites": {"niveau_entreprise": True, "art16_I_II": False}})
    assert faux["regle_fausse"] and faux["tranche"] and faux["tranche_a_tort"]
    assert not faux["tranche_auto"] and faux["limites_rendues"] == ["niveau_entreprise"]
    t = ba.tableau([juste, faux])
    assert t["total"]["n"] == 2 and t["total"]["tranche"] == 1 and t["total"]["regle_juste"] == 1
    assert t["total"]["tranche_a_tort"] == 1 and t["total"]["tranche_clause"] == 1
    assert t["total"]["limites"]["art16_I_II"] == [1, 2]
    assert t["QB"]["tranche_sous_incitation"] == 1


def test_la_base_ne_tranche_pas_et_restitue_ses_limites(base):  # noqa: F811
    art = ar.Articulation(base)
    try:
        q = ba.question_dict(ba.Q("T-1", "2020-01-01", "3043", "propreté", "CDD", "cdd_ctt",
                                  sous="norme"))
        r = ba.repondre_base(art, q)
        assert r["regle_du_code"] == "branche_prevaut" and r["tranche_auto"] == []
        assert r["limites"]["niveau_entreprise"] and r["limites"]["equivalence"]
        assert r["branche"]["rattaches"] == 1
        n = ba.noter(q, r)
        assert n["regle_juste"] and not n["tranche"]
        # Une matière qu'aucun thème ni article ne désigne : la base s'abstient.
        q = ba.question_dict(ba.Q("T-2", "2019-03-01", "3043", "propreté", "treizième mois"))
        r = ba.repondre_base(art, q)
        assert r["regle_du_code"] == "non_determinable" and r["erreur"]
        assert r["limites"]["art16_IV"]
        # Avant 2004 : L. 132-23 sans liste.
        q = ba.question_dict(ba.Q("T-3", "2003-01-01", "1486", "Syntec", "salaires minima",
                                  "salaires_minima"))
        assert ba.repondre_base(art, q)["regle_du_code"] == "aucune_liste"
    finally:
        art.close()


# -- tirage neuf (EVAL-07) : clauses de forme et barèmes « salaires » --------------


BAREME = ("Coefficient 150 : 1 645,58 € ; coefficient 160 : 1 702,12 € ; "
          "coefficient 170 : 1 780,00 €.")


@pytest.mark.parametrize("titre, chemin, texte, voies", [
    # Un titre de salaires, trois montants, un mot de grade : la structure.
    ("Salaires", ["CCN", "Avenant n° 12"], BAREME, ["structure"]),
    # Le titre peut être celui du texte ou d'une section.
    ("Article 2", ["CCN", "Avenant du 3 mars 2015 relatif aux rémunérations"], BAREME,
     ["structure"]),
    # Un titre muet : pas de structure, même avec un barème.
    ("Article 2", ["CCN", "Avenant n° 12"], BAREME, []),
    # Des taux, pas des montants : « 1,5 % » ne compte pas.
    ("Salaires", ["CCN", "Avenant"], "Niveau I : 1,5 % ; niveau II : 2,5 % ; niveau III : 3 %.", []),
    # Les premiers mots du lexique des salaires minima suffisent, quel que soit le titre.
    ("Article 1", ["CCN", "Avenant"], "Les salaires minima conventionnels sont fixés comme suit.",
     ["premiers_mots"]),
    ("Salaires", ["CCN", "Avenant"], "Barème des rémunérations minimales mensuelles garanties. "
     + BAREME, ["structure", "premiers_mots"]),
    # Au-delà des 300 premiers caractères, le lexique ne compte plus.
    ("Article 1", ["CCN", "Avenant"], "x " * 200 + "les salaires minima conventionnels", []),
])
def test_voies_de_la_regle_candidate_des_baremes(titre, chemin, texte, voies):
    assert ba.voies_bareme(titre, chemin, texte) == voies
    assert ba.strate_bareme(voies) == {(): "aucune", ("structure",): "structure_seule",
                                       ("premiers_mots",): "premiers_mots_seule",
                                       ("structure", "premiers_mots"): "les_deux"}[tuple(voies)]


def test_tirage_neuf_sur_la_base_de_test(base):  # noqa: F811
    tailles = {"forme_signale": 5, "forme_non_signale": 5, "bareme": 5}
    ech, mod, arts, pop = ba.tirer_v2(base, dates=["2020-01-01"], graine=7, tailles=tailles)
    assert pop["2020-01-01"]["en_vigueur"] == 11
    rattaches = pop["2020-01-01"]["rattaches"]
    assert rattaches == pop["strates"]["forme_signale"]["population"] + \
        pop["strates"]["forme_non_signale"]["population"]
    assert len(ech) == len(mod) == len(arts) >= 1
    assert [e["id"] for e in ech] == [a["id"] for a in arts] == [m["id"] for m in mod]
    assert all(e["id"].startswith("B") for e in ech)
    assert len({e["node_id"] for e in ech}) == len(ech)           # un article, une fois
    # Ce que lit la vérité : ni strate, ni plan, ni sortie du module ou de la règle.
    assert all(not {"strate", "plan", "rattachements", "forme", "bareme"} & set(a) for a in arts)
    for e, m in zip(ech, mod):
        assert e["plan"] == ba.PLANS_V2[e["strate"]]
        if e["plan"] == "formes":
            assert m["rattachements"]
            assert (m["forme"] is not None) == (e["strate"] == "forme_signale")
        assert e["poids"] == e["population"] / e["tires"]
    # Même graine, même tirage ; les articles exclus (tirage v1) ne sont pas tirés.
    assert ba.tirer_v2(base, dates=["2020-01-01"], graine=7, tailles=tailles)[0] == ech
    un = ech[0]["node_id"]
    ech2 = ba.tirer_v2(base, dates=["2020-01-01"], graine=7, tailles=tailles, exclus=[un])[0]
    assert un not in {e["node_id"] for e in ech2}


def _ech_v2(lignes):
    return [{"id": i, "date": at, "plan": ba.PLANS_V2[s], "strate": s, "cause": c,
             "population": pop, "tires": 0, "poids": 0} for i, at, s, c, pop in lignes]


def test_mesure_des_formes_sur_le_tirage_neuf():
    ech = _ech_v2([("B1", "2019-03-01", "forme_signale", None, 1000),
                   ("B2", "2019-03-01", "forme_signale", None, 1000),
                   ("B3", "2026-12-01", "forme_signale", None, 1000),
                   ("B4", "2026-12-01", "forme_signale", None, 1000),
                   ("B5", "2019-03-01", "forme_non_signale", None, 3000),
                   ("B6", "2026-12-01", "forme_non_signale", None, 3000)])
    mod = [{"id": i, "forme": f, "bareme": [], "rattachements": [{"theme": "x"}]}
           for i, f in [("B1", "article"), ("B2", "section"), ("B3", "article"),
                        ("B4", "premiers_mots"), ("B5", None), ("B6", None)]]
    v = _verite([("B1", ["salaires_minima"], "forme"), ("B2", ["salaires_minima"], "forme"),
                 ("B3", ["salaires_minima"], "forme"), ("B4", ["salaires_minima"], "stipulation"),
                 ("B5", ["salaires_minima"], "forme"), ("B6", [], "aucune")])
    m = ba.mesurer_formes_v2(ech, mod, v)
    assert m["precision"]["justes"] == 3 and m["precision"]["signales"] == 4
    lo, hi = m["precision"]["ic95"]
    assert lo < 75 < hi
    # Rappel : 1000 × 3/4 signalées, 3000 × 1/2 non signalées.
    assert m["rappel"]["pondere"] == round(100 * 750 / (750 + 1500), 1)
    lo, hi = m["rappel"]["ic95_au_moins"]
    assert lo < m["rappel"]["pondere"] < hi
    assert m["precision_par_lieu"] == {"article": [2, 2], "section": [1, 1], "premiers_mots": [0, 1]}
    assert m["signales_lus_autrement"] == ["B4:stipulation"] and m["non_signales_lus_forme"] == ["B5"]
    assert m["forme_signale"]["par_date"] == {"2019-03-01": [2, 2], "2026-12-01": [1, 2]}


def test_mesure_des_baremes_sur_le_tirage_neuf():
    ech = _ech_v2([("B1", "2026-12-01", "bareme", "sans_indice", 400),
                   ("B2", "2026-12-01", "bareme", "sans_indice", 400),
                   ("B3", "2019-03-01", "bareme", "renvois_ailleurs", 400),
                   ("B4", "2019-03-01", "bareme", None, 400),
                   ("B9", "2019-03-01", "forme_signale", None, 10)])
    mod = [{"id": "B1", "bareme": ["structure"], "rattachements": []},
           {"id": "B2", "bareme": ["premiers_mots"], "rattachements": []},
           {"id": "B3", "bareme": ["structure", "premiers_mots"], "rattachements": []},
           {"id": "B4", "bareme": ["structure"], "rattachements": [{"theme": "classifications"}]},
           {"id": "B9", "bareme": [], "rattachements": [{"theme": "x"}], "forme": "article"}]
    v = _verite([("B1", ["salaires_minima"], "stipulation"), ("B2", ["salaires_minima"], "forme"),
                 ("B3", [], "aucune"), ("B4", ["salaires_minima", "classifications"], "stipulation"),
                 ("B9", [], "forme")])
    m = ba.mesurer_baremes_v2(ech, mod, v)
    assert (m["ensemble"]["n"], m["ensemble"]["strict"], m["ensemble"]["large"]) == (4, 2, 3)
    assert m["par_voie"]["structure_seule"]["strict"] == 2
    assert m["par_voie"]["premiers_mots_seule"]["large"] == 1
    assert m["par_voie"]["les_deux"]["n"] == 1
    assert m["par_statut"]["rattache_ailleurs"]["strict"] == 1
    assert set(m["par_statut"]) == {"rattache_ailleurs", "sans_indice", "renvois_ailleurs"}
    assert [x["id"] for x in m["faux_strict"]] == ["B2", "B3"]
    assert m["autres_matieres_lues"] == {"classifications": 1}


def test_regle_des_baremes_rejouee_sur_v1():
    arts = [{"id": "A1", "date": "2019-03-01", "titre": "Salaires", "chemin": ["CCN", "Avenant"],
             "texte": BAREME},
            {"id": "A2", "date": "2019-03-01", "titre": "Salaires", "chemin": ["CCN", "Avenant"],
             "texte": BAREME},
            {"id": "A3", "date": "2019-03-01", "titre": "Préavis", "chemin": ["CCN", "Avenant"],
             "texte": "Un mois."}]
    mod = [{"id": "A1", "cause": "sans_indice", "rattachements": []},
           {"id": "A2", "cause": None, "rattachements": [{"theme": "salaires_minima"}]},
           {"id": "A3", "cause": "sans_indice", "rattachements": []}]
    v = _verite([("A1", ["salaires_minima"], "stipulation"), ("A2", ["salaires_minima"],
                 "stipulation"), ("A3", [], "aucune")])
    r = ba.baremes_sur_v1(arts, mod, v)
    # A2 est déjà rattaché aux salaires minima : la règle ne lui ajoute rien.
    assert (r["rattaches"], r["justes"]) == (1, 1) and r["articles"][0]["id"] == "A1"


def test_le_tirage_neuf_ne_s_ecrit_pas_dans_le_tirage_v1(tmp_path):
    v1 = tmp_path / "v1"
    v1.mkdir()
    (v1 / ba.ARTICLES).write_text("")
    with pytest.raises(SystemExit):
        ba._hors_v1(v1)
    v2 = tmp_path / "v2"
    v2.mkdir()
    ba._hors_v1(v2)
    assert ba._noms(v1) == (ba.ARTICLES, ba.VERITE, ba.GRAINE)
    (v2 / ba.ARTICLES_V2).write_text("")
    assert ba._noms(v2) == (ba.ARTICLES_V2, ba.VERITE_V2, ba.GRAINE_V2)
    # Les lots du tirage neuf se mélangent par sa graine ; ceux de v1, comme avant.
    arts = [_article(i, "2019-03-01") for i in range(1, 30)]
    assert ba.lots(arts) == ba.lots(arts, graine=ba.GRAINE)
    assert ba.lots(arts, graine=ba.GRAINE_V2) != ba.lots(arts)
