"""Fenêtres consignées lues par `pit` : trou, chevauchement, bornes inversées (ACCES-03).

La base est écrite comme en production : rédactions en base, puis l'étage 3
(`consigner_intervalles`) consigne trous et chevauchements. `pit` doit en
faire des non déterminables à toute date de leur fenêtre, sans rompre
l'invariant de la décision 0004 : sous `require_extension`, tout article en
vigueur est dans une et une seule issue. Plus la règle R2 en option, le
filtre de fonds (LEGI dans la même base, DATA-08) et l'ordre stable des
chroniques.
"""
import json
from datetime import date

import pytest

from juris.cookbook.stages.stage3_chronicle import consigner_intervalles
from juris.cookbook.store import Store
from juris.query.lecture import Lecture
from juris.query.pit import INTERVAL_REASONS, PointInTime
from juris.query.sorties import Decompte

PROV = json.dumps({
    "fond": "kali", "archive": "KALI_20261117-212708.tar.gz", "archive_date": "2026-11-17",
    "path_in_archive": "kali/global/article/X.xml", "sha256": "b" * 64,
})

# node_id, num, chronique, état, début, fin, étendu, date d'extension, anomalies
# de l'étage 1, texte. Insérés dans le désordre : l'ordre vient des requêtes.
ROWS = [
    # T : trou [2005-01-01, 2006-01-01[ entre T1 et T2
    ("T2", "1", "T", "VIGUEUR_ETEN", "2006-01-01", None, 1, "2006-06-01", None, "deux semaines"),
    ("T1", "1", "T", "REMPLACE", "2000-01-01", "2005-01-01", None, None, None, "une semaine"),
    # C : chevauchement [2003-01-01, 2004-01-01[ ; C2 renuméroté « 2 bis »
    ("C1", "2", "C", "REMPLACE", "2000-01-01", "2004-01-01", None, None, None, "un mois"),
    ("C2", "2 bis", "C", "VIGUEUR_ETEN", "2003-01-01", None, 1, "2003-06-01", None, "deux mois"),
    # I : bornes inversées par la source, fin neutralisée par l'étage 1
    ("I1", "3", "I", "PERIME", "2001-01-01", None, None, None,
     ["validite_inversee:2001-01-01>1999-01-01"], "prime"),
    # R : remplacée sans date de fin, remplaçante en vigueur le 2002-01-01
    ("R1", "4", "R", "REMPLACE", "2000-01-01", None, None, None, None, "préavis court"),
    ("R2", "4", "R", "VIGUEUR_NON_ETEN", "2002-01-01", None, 0, None, None, "préavis long"),
    # S : remplacée sans fin, suivante de même début (R2 ne s'applique pas)
    ("S2", "5", "S", "ABROGE", "2000-01-01", "2010-01-01", None, None, None, "indemnité b"),
    ("S1", "5", "S", "REMPLACE", "2000-01-01", None, None, None, None, "indemnité a"),
    # A : abrogée sans fin, suivie d'une autre (R2 réservée à REMPLACE/MODIFIE)
    ("A1", "6", "A", "ABROGE", "2000-01-01", None, None, None, None, "congé a"),
    ("A2", "6", "A", "VIGUEUR_ETEN", "2004-01-01", None, 1, "2004-06-01", None, "congé b"),
    # N : sans histoire
    ("N1", "7", "N", "VIGUEUR_ETEN", "1990-01-01", None, 1, "1991-01-01", None, "durée"),
]


def _inserer(store: Store, nid, num, chron, state, vs, ve, ext, ext_start, anom, text,
             *, fond="kali", idcc="9999") -> None:
    store.db.execute(
        "INSERT INTO nodes(node_id,fond,kind,num,title,text,text_hash,state,valid_start,"
        "valid_end,idcc,extended,ext_start,ext_source,path,parents,anomalies,chronicle_id,"
        "first_seen,last_seen,provenance) VALUES "
        "(?,?,'article',?,NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,'x','x',?)",
        (f"{fond}_arti:{nid}", fond, num, text, nid, state, vs, ve, idcc, ext, ext_start,
         "article" if ext_start else None, json.dumps(["CCN de l'essai"]),
         json.dumps(["kali_text:T", "kali_scta:S"]), json.dumps(anom) if anom else None,
         f"{fond}_arti:{chron}1", PROV))


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "fenetres.sqlite"
    s = Store(p)
    for r in ROWS:
        _inserer(s, *r)
    # Code du travail dans la même base (DATA-08) : sans IDCC, autre fonds.
    _inserer(s, "L1", "L1221-19", "L", "VIGUEUR", "1990-01-01", None, None, None, None,
             "période d'essai", fond="legi", idcc=None)
    consigner_intervalles(s.db)          # étage 3 (DATA-06)
    s.db.commit()
    s.close()
    return p


@pytest.fixture
def pit(path):
    q = PointInTime(path)
    yield q
    q.close()


def _ids(hits):
    return [h.node_id.split(":")[1] for h in hits]


def _und(rows):
    return [(h.node_id.split(":")[1], m) for h, m in rows]


D = date.fromisoformat


# -- l'étage 3 a bien consigné ce que la suite lit ----------------------------


def test_etage3_consigne_les_fenetres(pit):
    t1 = pit.article("kali_arti:T1")
    c2 = pit.article("kali_arti:C2")
    assert t1.anomalies == ["trou:2005-01-01/2006-01-01:kali_arti:T2"]
    assert c2.anomalies == ["chevauchement:2003-01-01/2004-01-01:kali_arti:C1"]
    assert pit.has_interval_anomalies()


# -- trou -----------------------------------------------------------------------


def test_trou_non_determinable_une_fois_par_paire(pit):
    at = D("2005-06-01")
    assert _ids(pit.in_force(at, idcc="9999", num="1")) == []
    # une seule entrée pour la paire : la rédaction qui précède le trou
    assert _und(pit.undetermined(at, idcc="9999", num="1")) == [("T1", "trou_dans_la_chronique")]
    c = pit.census(at, idcc="9999", num="1")
    assert (c.in_force, c.by_interval["trou_dans_la_chronique"]) == (0, 1)
    # hors de la fenêtre, rien ne change
    assert _ids(pit.in_force(D("2004-06-01"), idcc="9999", num="1")) == ["T1"]
    assert _ids(pit.in_force(D("2006-01-01"), idcc="9999", num="1")) == ["T2"]
    assert pit.census(D("2006-01-01"), idcc="9999", num="1").by_interval[
        "trou_dans_la_chronique"] == 0


def test_trou_rendu_par_la_seule_redaction_que_les_filtres_designent(pit):
    # le filtre de texte ne désigne que T2 : c'est elle qui porte le trou
    rows = pit.undetermined(D("2005-06-01"), idcc="9999", contains="deux semaines")
    assert _und(rows) == [("T2", "trou_dans_la_chronique")]


# -- chevauchement ----------------------------------------------------------------


def test_chevauchement_non_determinable_et_compte_en_vigueur(pit):
    at = D("2003-06-01")
    listed = _ids(pit.in_force(at, idcc="9999", limit=100))
    assert "C1" not in listed and "C2" not in listed
    und = _und(pit.undetermined(at, idcc="9999", limit=100))
    assert sorted(x for x in und if x[1] == "chevauchement") == [
        ("C1", "chevauchement"), ("C2", "chevauchement")]
    c = pit.census(at, idcc="9999")
    assert c.by_interval["chevauchement"] == 2
    assert c.in_force == sum(c.by_opposability.values()) + 2 == len(listed) + 2


def test_chevauchement_dont_une_seule_redaction_est_designee(pit):
    # C2 a été renumérotée : sous « 2 », seule C1 est visible. Avant
    # ACCES-03, `pit` la rendait seule, sans rien dire : une affirmation.
    at = D("2003-06-01")
    assert _ids(pit.in_force(at, idcc="9999", num="2")) == []
    assert _und(pit.undetermined(at, idcc="9999", num="2")) == [("C1", "chevauchement")]
    ancien = PointInTime(pit.store.path, read_anomalies=False)
    assert _ids(ancien.in_force(at, idcc="9999", num="2")) == ["C1"]
    assert ancien.census(at, idcc="9999").by_interval == {}
    ancien.close()


# -- bornes inversées -------------------------------------------------------------


def test_bornes_inversees_non_determinables_entre_les_bornes(pit):
    assert _und(pit.undetermined(D("2000-01-01"), idcc="9999", num="3")) == [
        ("I1", "validite_inversee")]
    assert pit.census(D("2000-01-01"), idcc="9999", num="3").by_interval[
        "validite_inversee"] == 1
    assert pit.undetermined(D("1998-12-31"), idcc="9999", num="3") == []
    # après la date de début : fin neutralisée, état sorti de vigueur, comme avant
    assert _und(pit.undetermined(D("2002-01-01"), idcc="9999", num="3")) == [
        ("I1", "validite_indeterminee")]


# -- invariant de la décision 0004 ------------------------------------------------


@pytest.mark.parametrize("at", ["1999-06-01", "2000-06-01", "2002-06-01", "2003-06-01",
                                "2005-06-01", "2006-03-01", "2008-01-01"])
def test_une_et_une_seule_issue(pit, at):
    at = D(at)
    big = dict(idcc="9999", limit=1000)
    for inherited in (False, True):
        listed = {h.node_id for h in pit.in_force(at, require_extension=True,
                                                  include_inherited=inherited, **big)}
        und = pit.undetermined(at, require_extension=True, include_inherited=inherited, **big)
        en_vigueur_und = {h.node_id for h, m in und
                          if m not in ("validite_indeterminee", "trou_dans_la_chronique",
                                       "validite_inversee")}
        c = pit.census(at, idcc="9999")
        ecartes = c.by_opposability.get("etendu_apres", 0) + c.by_opposability.get("non_etendu", 0)
        assert not listed & en_vigueur_und
        assert len(listed) + len(en_vigueur_und) + ecartes == c.in_force
    # sans opposabilité : listé, ou non déterminable pour chevauchement
    listed = pit.in_force(at, **big)
    chev = [h for h, m in pit.undetermined(at, **big) if m == "chevauchement"]
    assert len(listed) + len(chev) == pit.census(at, idcc="9999").in_force
    # et le décompte typé tombe juste dans les deux modes (sinon il lève)
    lec = Lecture(pit)
    for opp in (False, True):
        d = lec.norme_a_date(at, idcc="9999", opposable_branche=opp, limite=1000).decompte
        assert set(INTERVAL_REASONS) <= set(d.non_determinables)


# -- règle R2, en option ----------------------------------------------------------


def test_r2_non_appliquee_par_defaut(pit):
    assert _und(pit.undetermined(D("2003-01-01"), idcc="9999", num="4")) == [
        ("R1", "validite_indeterminee")]


def test_r2_close_une_remplacee_par_sa_remplacante(path):
    q = PointInTime(path, close_by_successor=True)
    assert _ids(q.in_force(D("2003-01-01"), idcc="9999", num="4")) == ["R2"]
    assert q.undetermined(D("2003-01-01"), idcc="9999", num="4") == []
    assert q.qualify("kali_arti:R1", D("2003-01-01"))[0] == "hors_vigueur"
    # avant l'entrée en vigueur de la remplaçante, toujours indécidable
    assert q.qualify("kali_arti:R1", D("2001-01-01"))[0] == "indeterminee"
    # suivante de même début : rien ne la clôt
    assert q.qualify("kali_arti:S1", D("2005-01-01"))[0] == "indeterminee"
    # ABROGE : la source date trop souvent une fin postérieure (57 % mesurés)
    assert q.qualify("kali_arti:A1", D("2005-01-01"))[0] == "indeterminee"
    lec = Lecture(path, clore_par_remplacante=True)
    assert lec.norme_a_date(D("2003-01-01"), idcc="9999").filtres.clore_par_remplacante
    lec.close()
    q.close()


# -- fonds (DATA-08) --------------------------------------------------------------


def test_le_code_du_travail_n_entre_pas_dans_le_decompte_par_defaut(pit):
    at = D("2000-06-01")
    kali = pit.census(at)
    tous = pit.census(at, fond=None)
    assert tous.in_force == kali.in_force + 1
    assert "legi_arti:L1" not in {h.node_id for h in pit.in_force(at, limit=100)}
    assert _ids(pit.in_force(at, fond="legi")) == ["L1"]
    lec = Lecture(pit)
    r = lec.norme_a_date(at, limite=100)
    assert r.filtres.fond == "kali" and r.decompte.en_vigueur == kali.in_force
    assert all(a.fond == "kali" for a in r.articles + r.non_determinables)
    assert lec.norme_a_date(at, fond=None, limite=100).decompte.en_vigueur == tous.in_force
    h = lec.historique_article(num="L1221-19", fond="legi")
    assert [x.node_id for c in h.chroniques for x in c.redactions] == ["legi_arti:L1"]


# -- sorties typées -----------------------------------------------------------------


def test_lecture_motif_a_la_date_et_decompte(path):
    lec = Lecture(path)
    at = D("2003-06-01")
    r = lec.norme_a_date(at, idcc="9999", num="2")
    d = r.decompte
    assert (d.en_vigueur, d.retenus, d.non_determinables["chevauchement"]) == (1, 0, 1)
    [c1] = r.non_determinables
    assert c1.motif == "chevauchement" and c1.a_la_date.motif == "chevauchement"
    assert "kali_arti:C2" in c1.a_la_date.explication
    t = lec.lire_article("T2", at=D("2005-06-01"))
    assert t.article.a_la_date.motif == "trou_dans_la_chronique"
    assert any("non déterminable" in w for w in t.avertissements)
    assert lec.lire_article("T2", at=D("2007-01-01")).article.a_la_date.motif is None
    lec.close()


def test_decompte_sans_opposabilite():
    base = dict(date=date(2003, 1, 1), opposable_branche=False, inclut_extension_heritee=False,
                affiches=0, ecartes_raison_connue={}, par_opposabilite={}, libelles={})
    Decompte(**base, en_vigueur=3, retenus=1,
             non_determinables={"validite_indeterminee": 4, "chevauchement": 2,
                                "trou_dans_la_chronique": 1}, total_non_determinables=7)
    with pytest.raises(ValueError):        # le chevauchement doit sortir des retenus
        Decompte(**base, en_vigueur=3, retenus=3,
                 non_determinables={"chevauchement": 2}, total_non_determinables=2)
    with pytest.raises(ValueError):        # pas de motif d'opposabilité sans elle
        Decompte(**base, en_vigueur=3, retenus=2,
                 non_determinables={"extension_non_datee": 1}, total_non_determinables=1)


# -- chroniques : ordre stable, écarts lus dans l'étage 3 -----------------------------


def test_ordre_stable_a_debut_egal(pit):
    # S2 insérée avant S1, même début : l'identifiant départage, comme l'étage 3
    assert _ids(pit.timeline(idcc="9999", num="5")) == ["S1", "S2"]
    assert _ids(pit.chronicle("kali_arti:S2")) == ["S1", "S2"]


def test_historique_lit_la_paire_meme_si_la_voisine_est_renumerotee(path):
    lec = Lecture(path)
    r = lec.historique_article(idcc="9999", num="2")
    [e] = r.ecarts
    assert (e.type, e.redactions) == ("chevauchement", ["kali_arti:C1", "kali_arti:C2"])
    assert (str(e.fenetre.debut), str(e.fenetre.fin)) == ("2003-01-01", "2004-01-01")
    assert (str(e.fin_precedente), str(e.debut_suivante)) == ("2004-01-01", "2003-01-01")
    lec.close()


def test_le_banc_passe_par_pit(path):
    # La condition (c) du banc (EVAL-01) interroge `pit` par son API : un trou
    # consigné y devient « non déterminable » ; sans lecture, l'ancienne réponse.
    from juris.eval.base_pit import BaseCondition
    from juris.eval.schemas import Attendu, Designation, Question
    q = Question(
        id="T-1", strate="S5_non_determinable", date="2005-06-01", adherent=True,
        designation=Designation(idcc="9999", conteneur_titre=None, texte_cid="T",
                                texte_titre=None, section_ids=[["S"]], num="1"),
        texte="", chronique=["T1", "T2"],
        attendu=Attendu(issue="non_determinable", raison="trou_dans_la_chronique", regle="R2"))
    bc = BaseCondition(path)
    r = bc.answer(q)
    assert (r.reponse.issue, r.contexte["indetermines"]) == (
        "non_determinable", [["T1", "trou_dans_la_chronique"]])
    bc.close()
    bc = BaseCondition(path, read_anomalies=False, close_by_successor=True)
    assert bc.mode == "defaut+sans_fenetres_consignees+r2_remplacante"
    assert bc.answer(q).reponse.issue == "non_en_vigueur"
    bc.close()


def test_base_sans_etage3_le_dit(tmp_path):
    p = tmp_path / "sans.sqlite"
    s = Store(p)
    for r in ROWS:
        _inserer(s, *r)
    s.db.commit()
    s.close()
    lec = Lecture(p)
    r = lec.norme_a_date(D("2003-06-01"), idcc="9999", num="2")
    assert r.base.fenetres_consignees is False
    assert any("DATA-06 non rejoué" in w for w in r.avertissements)
    assert [a.node_id for a in r.articles] == ["kali_arti:C1"]     # comme avant ACCES-03
    lec.close()
