"""Requête point-in-time : vigueur lue sur l'intervalle, indéterminé jamais tu.

Deux défauts corrigés le 2 décembre 2026, figés ici :

* la vigueur était lue sur l'état *actuel* : une rédaction remplacée depuis
  n'était jamais rendue, quelle que soit la date demandée ;
* `require_extension` gardait les articles étendus **sans date
  d'extension**, présentés comme opposables à n'importe quelle date.

Puis l'extension héritée du texte parent par les rédactions historiques
(DATA-01, décision 0004) : une issue distincte, ni listée par défaut, ni
confondue avec l'absence d'information.

Puis le texte créateur (DATA-07) : une rédaction produite par un avenant
n'est opposable qu'à l'extension de l'avenant, pas à celle du texte qui la
range.
"""
import re
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from juris.cookbook.stages.stage1_kali import KaliParser
from juris.cookbook.stages.stage2_extension import propagate_extension, reserves
from juris.cookbook.store import SCHEMA, Store
from juris.query.pit import PointInTime
from juris.schemas.common import Fond, Provenance

# node_id, state, valid_start, valid_end, extended, ext_start, ext_source
ROWS = [
    ("histo",        "REMPLACE",         "1999-11-26", "2006-11-30", None, None,         None),
    ("courant",      "VIGUEUR_ETEN",     "2006-11-30", None,         1,    "2007-03-01", "article"),
    ("etendu_tard",  "VIGUEUR_ETEN",     "2000-01-01", None,         1,    "2010-05-01", "article"),
    ("non_date",     "VIGUEUR_ETEN",     "2000-01-01", None,         1,    None,         None),
    ("non_etendu",   "VIGUEUR_NON_ETEN", "2000-01-01", None,         0,    None,         None),
    ("abroge_fin_?", "ABROGE",           "2000-01-01", None,         None, None,         None),
    ("debut_?",      "VIGUEUR_ETEN",     None,         None,         1,    "2001-01-01", "article"),
    ("abroge_vieux", "ABROGE",           "1990-01-01", "1995-01-01", None, None,         None),
    ("herite",       "REMPLACE",         "1999-11-26", "2006-11-30", None, "2000-06-01", "texte"),
    ("herite_tard",  "ABROGE",           "1999-01-01", "2004-01-01", None, "2003-06-01", "texte"),
]


@pytest.fixture
def pit(tmp_path):
    q = PointInTime(Store(tmp_path / "t.sqlite"))   # base écrite ici : Store en écriture
    for node_id, state, vs, ve, ext, ext_start, src in ROWS:
        q.store.db.execute(
            "INSERT INTO nodes(node_id,fond,kind,num,idcc,state,valid_start,valid_end,"
            "extended,ext_start,ext_source,first_seen,last_seen,provenance) "
            "VALUES (?,'KALI','article','1','9999',?,?,?,?,?,?,'x','x','{}')",
            (node_id, state, vs, ve, ext, ext_start, src),
        )
    q.store.db.commit()
    yield q
    q.close()


def _ids(hits):
    return {h.node_id for h in hits}


def test_redaction_remplacee_rendue_a_sa_date(pit):
    assert "histo" in _ids(pit.in_force(date(2003, 1, 1)))
    assert "histo" not in _ids(pit.in_force(date(2008, 1, 1)))


def test_hors_vigueur_sans_date_de_fin_nest_pas_en_vigueur_pour_toujours(pit):
    ids = _ids(pit.in_force(date(2020, 1, 1)))
    assert "abroge_fin_?" not in ids
    assert "debut_?" not in ids
    assert "abroge_vieux" not in ids


def test_extension_non_datee_nest_pas_opposable(pit):
    ids = _ids(pit.in_force(date(2008, 1, 1), require_extension=True))
    assert ids == {"courant"}


def test_extension_posterieure_a_la_date_nest_pas_opposable(pit):
    assert "etendu_tard" not in _ids(pit.in_force(date(2008, 1, 1), require_extension=True))
    assert "etendu_tard" in _ids(pit.in_force(date(2011, 1, 1), require_extension=True))


def test_le_recensement_compte_ce_que_la_liste_ne_montre_pas(pit):
    c = pit.census(date(2003, 1, 1))
    assert c.in_force == 6     # histo, etendu_tard, non_date, non_etendu, herite, herite_tard
    assert c.by_opposability == {
        "extension_non_renseignee": 1,          # histo
        "etendu_apres": 2,                      # etendu_tard, herite_tard
        "extension_non_datee": 1,               # non_date
        "non_etendu": 1,
        "extension_heritee": 1,                 # herite
    }
    assert c.inherited == 1
    assert c.undetermined_validity == 2         # abroge_fin_?, debut_?


def test_les_indetermines_sont_restitues_avec_leur_raison(pit):
    got = {h.node_id: why for h, why in
           pit.undetermined(date(2003, 1, 1), require_extension=True)}
    assert got == {
        "histo": "extension_non_renseignee",
        "non_date": "extension_non_datee",
        "herite": "extension_heritee",
        "abroge_fin_?": "validite_indeterminee",
        "debut_?": "validite_indeterminee",
    }


# -- extension héritée du texte parent (décision 0004) ----------------------


def test_extension_heritee_nest_pas_listee_par_defaut(pit):
    at = date(2003, 1, 1)
    assert "herite" not in _ids(pit.in_force(at, require_extension=True))
    hits = {h.node_id: h for h in
            pit.in_force(at, require_extension=True, include_inherited=True)}
    assert set(hits) == {"herite"}
    assert hits["herite"].ext_source == "texte"
    assert "extension héritée du texte, 2000-06-01" in hits["herite"].cite()
    # listée, elle n'est plus rendue comme indéterminée
    und = {h.node_id for h, _ in
           pit.undetermined(at, require_extension=True, include_inherited=True)}
    assert "herite" not in und


def test_heritee_dont_le_texte_est_etendu_apres_la_date_est_ecartee(pit):
    # Le texte parent n'était pas étendu en 2003 : la rédaction non plus.
    at = date(2003, 1, 1)
    assert "herite_tard" not in _ids(
        pit.in_force(at, require_extension=True, include_inherited=True))
    assert "herite_tard" not in {h.node_id for h, _ in
                                 pit.undetermined(at, require_extension=True)}
    later = date(2003, 7, 1)
    assert "herite_tard" in _ids(
        pit.in_force(later, require_extension=True, include_inherited=True))


@pytest.mark.parametrize("include_inherited", [False, True])
@pytest.mark.parametrize("at", [date(1998, 1, 1), date(2003, 1, 1), date(2003, 7, 1),
                                date(2008, 1, 1), date(2011, 1, 1)])
def test_trois_issues_disjointes_et_completes(pit, at, include_inherited):
    # Ce qu'un client de l'API (banc EVAL-01) suppose : sous require_extension,
    # tout article en vigueur est listé, rendu indéterminé, ou écarté pour une
    # raison connue — exactement une des trois.
    en_vigueur = _ids(pit.in_force(at))
    listes = _ids(pit.in_force(at, require_extension=True,
                               include_inherited=include_inherited))
    indet = {h.node_id for h, why in pit.undetermined(
        at, require_extension=True, include_inherited=include_inherited)
        if why != "validite_indeterminee"}
    assert not listes & indet
    assert listes | indet <= en_vigueur
    c = pit.census(at)
    connus = c.by_opposability.get("etendu_apres", 0) + c.by_opposability.get("non_etendu", 0)
    assert len(en_vigueur - listes - indet) == connus


def _schema_sans_ext_source() -> str:
    return re.sub(r"\n\s*ext_source[^\n]*", "", SCHEMA)


def test_base_sans_colonne_ext_source_lue_comme_avant(tmp_path):
    # Base partagée non rejouée : la requête la lit, sans y écrire.
    path = tmp_path / "ancienne.sqlite"
    db = sqlite3.connect(path)
    db.executescript(_schema_sans_ext_source())
    db.execute(
        "INSERT INTO nodes(node_id,fond,kind,num,idcc,state,valid_start,valid_end,"
        "extended,ext_start,first_seen,last_seen,provenance) VALUES "
        "('histo','KALI','article','1','9999','REMPLACE','1999-11-26','2006-11-30',"
        "NULL,NULL,'x','x','{}')"
    )
    db.commit()
    db.close()
    q = PointInTime(path)
    at = date(2003, 1, 1)
    assert q.census(at).by_opposability == {"extension_non_renseignee": 1}
    assert [h.ext_source for h in q.in_force(at)] == [None]
    assert {r["name"] for r in q.store.query("PRAGMA table_info(nodes)")} >= {"ext_start"}
    assert "ext_source" not in {r["name"] for r in q.store.query("PRAGMA table_info(nodes)")}
    q.close()


# -- étage 2 : propagation, de bout en bout ----------------------------------

T1, T2, T3 = "kali_text:T1", "kali_text:T2", "kali_text:T3"

# node_id, state, extended, parents, valid_start, valid_end
ARTICLES = [
    ("a_conf",      "VIGUEUR_ETEN",     1,    [T1, "kali_scta:S"], "2000-01-01", None),
    ("a_hist",      "REMPLACE",         None, [T1, "kali_scta:S"], "1999-11-26", "2006-11-30"),
    ("a_hist_sans", "ABROGE",           None, [T2],                "1999-01-01", "2004-01-01"),
    ("a_non",       "VIGUEUR_NON_ETEN", 0,    [T1],                "2000-01-01", None),
    ("a_deux",      "ABROGE",           None, [T3, T1],            "2001-01-01", "2008-01-01"),
]


def _remplir(db, *, ext_t1="2000-06-01"):
    for tid, ext in ((T1, ext_t1), (T2, None), (T3, "2005-01-01")):
        db.execute(
            "INSERT INTO nodes(node_id,fond,kind,state,extended,ext_start,first_seen,"
            "last_seen,provenance) VALUES (?,'KALI','texte','VIGUEUR_ETEN',1,?,'x','x','{}')",
            (tid, ext),
        )
    for nid, state, ext, parents, vs, ve in ARTICLES:
        db.execute(
            "INSERT INTO nodes(node_id,fond,kind,num,idcc,state,valid_start,valid_end,"
            "extended,parents,first_seen,last_seen,provenance) "
            "VALUES (?,'KALI','article','1','9999',?,?,?,?,?,'x','x','{}')",
            (nid, state, vs, ve, ext, "[" + ",".join(f'"{p}"' for p in parents) + "]"),
        )
    db.commit()


def _ext(store):
    return {r["node_id"]: (r["ext_start"], r["ext_source"]) for r in store.query(
        "SELECT node_id, ext_start, ext_source FROM nodes WHERE kind='article'")}


@pytest.fixture
def base(tmp_path):
    store = Store(tmp_path / "b.sqlite")
    _remplir(store.db)
    yield store
    store.close()


def test_propagation_distingue_confirmee_et_heritee(base, tmp_path):
    out = propagate_extension(base)
    assert _ext(base) == {
        "a_conf": ("2000-06-01", "article"),
        "a_hist": ("2000-06-01", "texte"),
        "a_hist_sans": (None, None),            # texte parent sans extension datée
        "a_non": (None, None),                  # la source dit non étendu : pas d'héritage
        "a_deux": ("2000-06-01", "texte"),      # deux textes parents : le plus ancien
    }
    assert out["extension_confirmee_par_l_article"] == 1
    assert out["extension_heritee_du_texte"] == 2
    assert out["calibration"] == {
        "articles_actuels_sous_texte_date": 2, "dont_vigueur_eten": 1, "accord_pct": 50.0}

    q = PointInTime(tmp_path / "b.sqlite")
    at = date(2003, 1, 1)
    assert _ids(q.in_force(at, require_extension=True)) == {"a_conf"}
    assert _ids(q.in_force(at, require_extension=True, include_inherited=True)) == {
        "a_conf", "a_hist", "a_deux"}
    q.close()


def test_propagation_idempotente_et_rattrape_les_changements(base):
    propagate_extension(base)
    assert propagate_extension(base)["lignes_modifiees"] == 0

    # La date du texte parent change (libellé corrigé, rejeu de l'étage 1).
    base.db.execute("UPDATE nodes SET ext_start='2002-01-01' WHERE node_id=?", (T1,))
    assert propagate_extension(base)["lignes_modifiees"] == 3
    assert _ext(base)["a_hist"] == ("2002-01-01", "texte")
    assert _ext(base)["a_deux"] == ("2002-01-01", "texte")

    # Article réingéré par l'étage 1 : sa date est remise à vide, son
    # ext_source reste ; il est recalculé.
    base.db.execute("UPDATE nodes SET ext_start=NULL WHERE node_id='a_hist'")
    assert propagate_extension(base)["lignes_modifiees"] == 1
    assert _ext(base)["a_hist"] == ("2002-01-01", "texte")

    # L'article cesse d'être étendu selon la source : plus de date dérivée.
    base.db.execute(
        "UPDATE nodes SET state='VIGUEUR_NON_ETEN', extended=0, ext_start=NULL "
        "WHERE node_id='a_conf'")
    propagate_extension(base)
    assert _ext(base)["a_conf"] == (None, None)

    # Le texte d'une rédaction historique reçoit une extension datée.
    base.db.execute("UPDATE nodes SET ext_start='2001-03-01' WHERE node_id=?", (T2,))
    propagate_extension(base)
    assert _ext(base)["a_hist_sans"] == ("2001-03-01", "texte")


def test_une_date_portee_par_l_article_nest_pas_ecrasee(base):
    # DATE_DEB_EXT vaut toujours la sentinelle sur KALI ; si la source la
    # renseignait, l'étage 1 l'inscrirait sans ext_source, et elle resterait.
    base.db.execute("UPDATE nodes SET ext_start='1999-01-01' WHERE node_id='a_conf'")
    propagate_extension(base)
    assert _ext(base)["a_conf"] == ("1999-01-01", None)


def test_migration_d_une_base_anterieure(tmp_path):
    path = tmp_path / "ancienne.sqlite"
    db = sqlite3.connect(path)
    db.executescript(_schema_sans_ext_source())
    _remplir(db)
    # ce qu'avait fait l'ancienne propagation : seuls les VIGUEUR_ETEN datés
    db.execute("UPDATE nodes SET ext_start='2000-06-01' WHERE node_id='a_conf'")
    db.commit()
    db.close()
    store = Store(path)
    out = propagate_extension(store)
    assert out["colonne_ext_source_ajoutee"] is True
    assert _ext(store)["a_conf"] == ("2000-06-01", "article")
    assert _ext(store)["a_hist"] == ("2000-06-01", "texte")
    assert propagate_extension(store)["colonne_ext_source_ajoutee"] is False
    store.close()


def test_reserves_releve_exclusion_ou_reserve_dans_un_libelle():
    # Sur le fonds, aucun libellé n'en porte (docs/02 §2.6) ; la mesure doit
    # pourtant les voir s'il y en avait.
    out = reserves([
        "Etendu par arrêté du 4 février 2026 JORF 7 février 2026",
        "Etendu sous réserve, à l'exclusion de l'article 3, par arrêté du 2 mai 2001",
        "",
    ])
    assert out["libelles"] == 2
    assert out["mentionnent_exclusion_ou_reserve"] == 1


# -- texte créateur d'une rédaction (DATA-07) ---------------------------------
#
# Une rédaction créée par un avenant est rangée sous la convention ; elle
# n'est opposable qu'à l'extension de l'avenant. Un cas synthétique par
# règle, puis un cas réel du fonds relu dans ses XML.

CONV, CONV_TARD = "kali_text:CONV", "kali_text:CONV_TARD"
AV_TOT, AV, AV_RETRO, AV_SANS_DATE = (
    "kali_text:AV_TOT", "kali_text:AV", "kali_text:AV_RETRO", "kali_text:AV_SANS_DATE")

# texte, date d'extension (publication)
TEXTES = [(CONV, "2000-06-01"), (CONV_TARD, "2010-01-01"), (AV_TOT, "2004-01-01"),
          (AV, "2005-03-01"), (AV_RETRO, "2006-01-01"), (AV_SANS_DATE, None)]

# node_id, état, étendu, parent, début, fin
REDACTIONS = [
    ("r_origine",    "VIGUEUR_ETEN", 1,    CONV,         "2000-01-01", None),
    ("r_avenant",    "VIGUEUR_ETEN", 1,    CONV,         "2004-07-01", None),
    ("r_retro",      "VIGUEUR_ETEN", 1,    CONV,         "2004-01-01", None),
    ("r_signature",  "REMPLACE",     None, CONV,         "2004-07-01", "2008-01-01"),
    ("r_sans_date",  "VIGUEUR_ETEN", 1,    CONV,         "2004-07-01", None),
    ("r_parent",     "VIGUEUR_ETEN", 1,    CONV_TARD,    "2004-07-01", None),
    ("r_posterieur", "VIGUEUR_ETEN", 1,    CONV,         "2001-01-01", None),
    ("r_avant",      "REMPLACE",     None, CONV,         "1999-01-01", "2003-01-01"),
    ("r_suivante",   "VIGUEUR_ETEN", 1,    CONV,         "2003-01-01", None),
    # articles des avenants : l'élément que désigne `dst_element`
    ("a_av",         "VIGUEUR_ETEN", 1,    AV,           "2004-07-01", None),
    ("a_av_autre",   "VIGUEUR_ETEN", 1,    AV,           "2004-02-01", None),
    ("a_tot",        "VIGUEUR_ETEN", 1,    AV_TOT,       "2003-02-01", None),
    ("a_retro",      "VIGUEUR_ETEN", 1,    AV_RETRO,     "2004-01-01", None),
    ("a_sans_date",  "VIGUEUR_ETEN", 1,    AV_SANS_DATE, "2004-07-01", None),
]

# rédaction, arête, avenant, signature, article lié — tous de sens `cible`
LIENS_CIBLE = [
    ("r_avenant",    "modifie", AV,           "2004-05-01", "a_av"),        # article lié du même jour
    ("r_retro",      "modifie", AV_RETRO,     "2004-06-01", "a_retro"),     # signé après : rétroactif
    ("r_signature",  "modifie", AV_TOT,       "2003-01-01", "a_tot"),       # signé avant, écarté…
    ("r_signature",  "modifie", AV,           "2004-05-01", "a_av_autre"),  # … pour le plus récent
    ("r_sans_date",  "cree",    AV_SANS_DATE, "2004-05-01", "a_sans_date"),
    ("r_parent",     "modifie", AV_TOT,       "2003-01-01", "a_tot"),
    ("r_posterieur", "modifie", AV,           "2004-05-01", "a_av"),        # modifiée plus tard
]


def _remplir_createurs(db, *, relus=True):
    """`relus=False` : arêtes écrites par l'étage 1 d'avant DATA-07, sans type ni sens."""
    for tid, ext in TEXTES:
        db.execute(
            "INSERT INTO nodes(node_id,fond,kind,state,extended,ext_start,first_seen,"
            "last_seen,provenance) VALUES (?,'KALI','texte','VIGUEUR_ETEN',1,?,'x','x','{}')",
            (tid, ext))
    for nid, state, ext, parent, vs, ve in REDACTIONS:
        db.execute(
            "INSERT INTO nodes(node_id,fond,kind,num,idcc,state,valid_start,valid_end,"
            "extended,parents,first_seen,last_seen,provenance) "
            "VALUES (?,'KALI','article','1','9999',?,?,?,?,?,'x','x','{}')",
            (nid, state, vs, ve, ext, f'["{parent}"]'))
    for i, (src, kind, dst, sig, elem) in enumerate(LIENS_CIBLE):
        db.execute(
            "INSERT INTO edges(edge_id,src,dst,kind,valid_start,typelien,sens,signature,"
            "dst_element) VALUES (?,?,?,?,'x',?,?,?,?)",
            (f"e{i}", src, dst, kind, kind.upper() if relus else None,
             "cible" if relus else None, sig if relus else None, elem if relus else None))
    db.execute("INSERT INTO edges(edge_id,src,dst,kind) VALUES "
               "('v1','r_avant','r_suivante','remplace_version')")
    db.commit()


def _ext3(store):
    return {r["node_id"]: (r["ext_start"], r["ext_source"], r["ext_texte"]) for r in store.query(
        "SELECT node_id, ext_start, ext_source, ext_texte FROM nodes "
        "WHERE kind = 'article' AND node_id LIKE 'r!_%' ESCAPE '!'")}


@pytest.fixture
def createurs(tmp_path):
    store = Store(tmp_path / "c.sqlite")
    _remplir_createurs(store.db)
    yield store
    store.close()


def test_redaction_datee_par_l_extension_de_son_createur(createurs):
    out = propagate_extension(createurs)
    assert _ext3(createurs) == {
        # première rédaction, aucun lien créateur : le texte parent
        "r_origine": ("2000-06-01", "article", CONV),
        "r_avant": ("2000-06-01", "texte", CONV),
        # créée par l'avenant, étendu en 2005 : pas opposable avant
        "r_avenant": ("2005-03-01", "article", AV),
        # signé après le début, mais son article entre en vigueur avec elle
        "r_retro": ("2006-01-01", "article", AV_RETRO),
        # deux liens signés avant le début : le plus récent l'a créée
        "r_signature": ("2005-03-01", "texte", AV),
        # créateur sans extension datée : date inconnue, texte en cause nommé
        "r_sans_date": (None, None, AV_SANS_DATE),
        # créateur étendu avant le parent : la plus tardive, celle du parent
        "r_parent": ("2010-01-01", "article", CONV_TARD),
        # lien postérieur seulement ; rédaction suivante sans lien : indéterminées
        "r_posterieur": (None, None, None),
        "r_suivante": (None, None, None),
    }
    c = out["createur"]
    assert c["identification_active"] is True
    assert c["redactions_avec_lien_cible"] == 6
    assert c["createur_identifie"] == 5
    assert c["dont_article_lie_meme_debut"] == 3      # r_avenant, r_retro, r_sans_date
    assert c["createur_sans_extension_datee"] == 1
    assert c["createur_etendu_apres_le_parent"] == 3  # r_avenant, r_retro, r_signature
    assert c["sans_createur"] == {"lien_posterieur": 1, "redaction_suivante_sans_lien": 1,
                                  "regle": "indetermine"}
    assert c["date_du_parent"] == {"inchangee": 7, "reculee": 3, "retiree": 3}
    assert propagate_extension(createurs)["lignes_modifiees"] == 0


def test_sans_createur_identifie_la_regle_parent_garde_la_date_du_texte(createurs, monkeypatch):
    from juris.cookbook.stages import stage2_extension as s2
    monkeypatch.setattr(s2, "SANS_CREATEUR", "parent")
    out = propagate_extension(createurs)
    assert out["createur"]["sans_createur"]["regle"] == "parent"
    ext = _ext3(createurs)
    assert ext["r_posterieur"] == ("2000-06-01", "article", CONV)
    assert ext["r_suivante"] == ("2000-06-01", "article", CONV)
    assert ext["r_avenant"] == ("2005-03-01", "article", AV)   # le créateur, lui, compte


def test_redaction_d_avenant_non_opposable_avant_l_extension_de_l_avenant(createurs, tmp_path):
    propagate_extension(createurs)
    q = PointInTime(tmp_path / "c.sqlite")
    avant, apres = date(2004, 12, 1), date(2005, 6, 1)
    assert "r_avenant" not in _ids(q.in_force(avant, require_extension=True))
    assert q.census(avant, idcc="9999").by_opposability["etendu_apres"] >= 1
    assert "r_avenant" in _ids(q.in_force(apres, require_extension=True))
    # créateur non daté : rendue comme indéterminée, avec sa raison
    und = {h.node_id: why for h, why in q.undetermined(apres, require_extension=True)}
    assert und["r_sans_date"] == "extension_non_datee"
    assert und["r_suivante"] == "extension_non_datee"
    q.close()


def test_base_aux_liens_non_relus_garde_la_date_du_parent(tmp_path):
    # Étage 1 pas encore rejoué depuis DATA-07 : les liens n'ont ni type ni
    # sens, le créateur ne peut pas être lu. Rien n'est déclaré indéterminé
    # pour autant, et aucune arête n'est retirée.
    store = Store(tmp_path / "s.sqlite")
    _remplir_createurs(store.db, relus=False)
    n_aretes = store.query("SELECT COUNT(*) n FROM edges")[0]["n"]
    out = propagate_extension(store)
    assert out["createur"]["identification_active"] is False
    assert out["createur"]["articles_aux_liens_a_relire"] == 6
    assert out["aretes_de_lien_anterieures_supprimees"] == 0
    assert store.query("SELECT COUNT(*) n FROM edges")[0]["n"] == n_aretes
    ext = _ext3(store)
    assert ext["r_avenant"] == ("2000-06-01", "article", CONV)
    assert ext["r_suivante"] == ("2000-06-01", "article", CONV)
    store.close()


def test_modification_de_sens_cible_ne_designe_pas_le_createur(createurs):
    # `MODIFICATION` est rangé en `modifie` par l'étage 1, mais la règle R4 ne
    # le retient pas. Exemple du fonds : KALIARTI000023714612 (IDCC 1631),
    # article de l'avenant n° 4 de 2010, dit « modifié » par l'accord
    # prévoyance de 2004 qu'il modifie lui-même ; pris pour créateur, l'accord
    # de 2004, sans extension datée, rendait la rédaction indéterminée.
    db = createurs.db
    db.execute(
        "INSERT INTO nodes(node_id,fond,kind,num,idcc,state,valid_start,extended,parents,"
        "first_seen,last_seen,provenance) VALUES ('r_modification','KALI','article','1',"
        "'9999','VIGUEUR_ETEN','2004-07-01',1,?,'x','x','{}')", (f'["{AV}"]',))
    db.execute(
        "INSERT INTO edges(edge_id,src,dst,kind,valid_start,typelien,sens,signature,dst_element)"
        " VALUES ('m','r_modification',?,'modifie','x','MODIFICATION','cible','2003-01-01',"
        "'a_av')", (AV_SANS_DATE,))
    db.commit()
    propagate_extension(createurs)
    assert _ext3(createurs)["r_modification"] == ("2005-03-01", "article", AV)


def test_mesure_des_opposables_a_tort_avant_et_apres(tmp_path):
    # La mesure publiée au §2.6 : base d'avant DATA-07 (date du parent
    # partout), base d'après, mêmes créateurs. Au 1er décembre 2004, trois
    # rédactions étaient listées opposables alors que leur avenant ne l'était
    # pas encore, et une héritée ; après, aucune.
    from juris.cookbook.stages.stage2_extension import opposabilite_comparee
    for nom, relus in (("avant", False), ("apres", True)):
        s = Store(tmp_path / f"{nom}.sqlite")
        _remplir_createurs(s.db, relus=relus)
        propagate_extension(s)
        s.close()
    out = opposabilite_comparee(tmp_path / "avant.sqlite", tmp_path / "apres.sqlite", "2004-12-01")
    assert out["avant"]["opposable"] == {
        "articles": 7, "createur_identifie": 3, "createur_pas_encore_etendu": 3}
    assert out["avant"]["extension_heritee"]["createur_pas_encore_etendu"] == 1
    assert out["apres"]["opposable"] == {
        "articles": 2, "createur_identifie": 0, "createur_pas_encore_etendu": 0}
    assert "extension_heritee" not in out["apres"]


FIXTURES_CREATEUR = Path(__file__).parent / "fixtures" / "createur"


def _prov(path, raw):
    import hashlib
    return Provenance(fond=Fond.KALI, archive="test.tar.gz", path_in_archive=path,
                      sha256=hashlib.sha256(raw).hexdigest())


def test_cas_reels_avenants_de_l_idcc_1486(tmp_path):
    # XML réels, relus au miroir. L'avenant n° 2 du 25 septembre 2019 crée un
    # article dans l'accord « complémentaire santé » de 2015 (étendu, JORF du
    # 24 décembre 2015) ; lui n'est étendu qu'au JORF du 12 février 2020.
    # L'avenant n° 1 du 31 mars 2022 modifie l'article 1er de l'accord CPPNI
    # (étendu, JORF du 30 décembre 2018) ; étendu au JORF du 13 juillet 2022.
    parser = KaliParser(_prov)
    store = Store(tmp_path / "r.sqlite")
    for f in sorted(FIXTURES_CREATEUR.glob("*.xml")):
        nodes, edges = parser.parse(f.name, f.read_bytes())
        store.upsert_nodes(nodes, archive="test.tar.gz")
        store.upsert_edges(edges)
    out = propagate_extension(store)
    ext = {r["node_id"]: (r["ext_start"], r["ext_texte"]) for r in store.query(
        "SELECT node_id, ext_start, ext_texte FROM nodes WHERE kind = 'article'")}
    assert ext["kali_arti:KALIARTI000039793511"] == ("2020-02-12", "kali_text:KALITEXT000039748302")
    assert ext["kali_arti:KALIARTI000046052535"] == ("2022-07-13", "kali_text:KALITEXT000046033552")
    # les articles des avenants eux-mêmes : la date de leur texte, inchangée
    assert ext["kali_arti:KALIARTI000039748306"] == ("2020-02-12", "kali_text:KALITEXT000039748302")
    assert ext["kali_arti:KALIARTI000046033556"] == ("2022-07-13", "kali_text:KALITEXT000046033552")
    assert out["createur"]["createur_identifie"] == 2
    assert out["createur"]["dont_article_lie_meme_debut"] == 2
    store.close()

    q = PointInTime(tmp_path / "r.sqlite")
    # Avant DATA-07, `pit` la rendait opposable dès son entrée en vigueur.
    assert "kali_arti:KALIARTI000039793511" in _ids(q.in_force(date(2020, 1, 15)))
    assert "kali_arti:KALIARTI000039793511" not in _ids(
        q.in_force(date(2020, 1, 15), require_extension=True))
    assert "kali_arti:KALIARTI000039793511" in _ids(
        q.in_force(date(2020, 2, 12), require_extension=True))
    assert "kali_arti:KALIARTI000046052535" not in _ids(
        q.in_force(date(2022, 5, 1), require_extension=True))
    q.close()


def test_aretes_d_un_autre_fonds_ne_coupent_pas_l_identification(createurs):
    # Régression trouvée à l'intégration de DATA-07 et DATA-08 : les arêtes de
    # LEGI n'ont pas de `typelien` ; prises pour des liens KALI non relus,
    # elles désactivaient l'identification du créateur au rejeu suivant.
    db = createurs.db
    db.execute("INSERT INTO nodes(node_id,fond,kind,state,first_seen,last_seen,provenance) "
               "VALUES ('legi_arti:L1','legi','article','VIGUEUR','x','x','{}')")
    db.execute("INSERT INTO edges(edge_id,src,dst,kind,valid_start) VALUES "
               "('legi_cite','legi_arti:L1','legi_arti:L2','cite','x')")
    # source hors de la base : un texte du JORF qui modifie un article du code
    db.execute("INSERT INTO edges(edge_id,src,dst,kind,valid_start) VALUES "
               "('jorf_modifie','jorf_text:J1','legi_arti:L1','modifie','x')")
    db.commit()
    out = propagate_extension(createurs)
    assert out["createur"]["identification_active"] is True
    assert out["createur"]["articles_aux_liens_a_relire"] == 0
    assert out["createur"]["createur_identifie"] == 5
    ids = {r["edge_id"] for r in createurs.query(
        "SELECT edge_id FROM edges WHERE src LIKE 'legi%' OR src LIKE 'jorf%'")}
    assert ids == {"legi_cite", "jorf_modifie"}


def test_ancienne_arete_d_un_lien_rejoue_est_retiree(createurs):
    # Avant DATA-07, `CREE` donnait une arête `cite`, sans type ni sens.
    # Rejoué, l'étage 1 écrit `cree` sous un autre identifiant : l'ancienne,
    # doublée, part. Une vraie citation du même texte, réécrite avec son type,
    # reste ; une ancienne arête sans double (lien disparu) reste aussi.
    db = createurs.db
    db.execute("INSERT INTO edges(edge_id,src,dst,kind,valid_start) VALUES "
               "('vieux','r_sans_date',?,'cite','x')", (AV_SANS_DATE,))
    db.execute("INSERT INTO edges(edge_id,src,dst,kind,valid_start,typelien,sens) VALUES "
               "('citation','r_sans_date',?,'cite','x','CITATION','source')", (AV_SANS_DATE,))
    db.execute("INSERT INTO edges(edge_id,src,dst,kind,valid_start) VALUES "
               "('orphelin','r_sans_date',?,'cite','x')", (CONV,))
    db.commit()
    assert propagate_extension(createurs)["aretes_de_lien_anterieures_supprimees"] == 1
    ids = {r["edge_id"] for r in createurs.query("SELECT edge_id FROM edges WHERE kind='cite'")}
    assert ids == {"citation", "orphelin"}
    out = propagate_extension(createurs)
    assert out["aretes_de_lien_anterieures_supprimees"] == 0
    assert out["createur"]["identification_active"] is True   # l'orphelin ne la coupe pas
