"""Lecture seule, index plein texte, sorties typées (ACCES-01).

Ce que ces tests figent :

* aucune commande de lecture n'écrit la base : ni l'API (`PointInTime`,
  `Lecture`), ni la ligne de commande — empreinte SHA-256 et date de
  modification du fichier identiques avant et après ;
* l'index FTS5 est idempotent, suit les changements de `nodes`, et n'est
  interrogé qu'**après** les filtres exacts : aucune coupe avant eux ;
* chaque sortie porte son décompte, juste, et l'inconnu y reste `None`.
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from juris.cookbook.store import Store
from juris.query import fts
from juris.query.lecture import Lecture, anomalie
from juris.query.pit import PointInTime
from juris.query.sorties import Decompte, ReponseNorme, serialiser

ROOT = Path(__file__).resolve().parent.parent

PROV = json.dumps({
    "fond": "kali", "archive": "KALI_20261117-212708.tar.gz", "archive_date": "2026-11-17",
    "path_in_archive": "kali/global/article/X.xml", "sha256": "a" * 64,
})
CONV = "Convention collective nationale de l'essai"

# node_id, fond, idcc, num, chron, state, valid_start, valid_end, extended,
# ext_start, ext_source, text, anomalies
ROWS = [
    ("kali_arti:HISTO", "kali", "9999", "1", "C1", "REMPLACE", "1999-11-26", "2006-11-30",
     None, None, None, "La période d'essai est fixée à un mois.", None),
    ("kali_arti:COURANT", "kali", "9999", "1", "C1", "VIGUEUR_ETEN", "2006-11-30", None,
     1, "2007-03-01", "article", "La période d'essai est fixée à deux mois.",
     ["validite_inversee:2007-01-01>2006-01-01", "trou:2006-11-30/2006-12-01:kali_arti:HISTO"]),
    ("kali_arti:TARD", "kali", "9999", "2", "C2", "VIGUEUR_ETEN", "2000-01-01", None,
     1, "2010-05-01", "article", "Le préavis de démission est d'un mois.", None),
    ("kali_arti:NONDATE", "kali", "9999", "3", "C3", "VIGUEUR_ETEN", "2000-01-01", None,
     1, None, None, "Indemnité de licenciement : un cinquième de mois.", None),
    ("kali_arti:NONETEN", "kali", "9999", "4", "C4", "VIGUEUR_NON_ETEN", "2000-01-01", None,
     0, None, None, "Prime d'ancienneté versée chaque mois.", None),
    ("kali_arti:DEBUT", "kali", "9999", "5", "C5", "VIGUEUR_ETEN", None, None,
     1, "2001-01-01", "article", "Congés payés supplémentaires.", None),
    ("kali_arti:HERITE", "kali", "9999", "6", "C6", "REMPLACE", "1999-11-26", "2006-11-30",
     None, "2000-06-01", "texte", "Durée du travail hebdomadaire.", None),
    # même sujet, autre convention : un meilleur score BM25 que tout l'IDCC 9999
    ("kali_arti:AUTRE", "kali", "1111", "1", "C7", "VIGUEUR_ETEN", "2000-01-01", None,
     1, "2001-01-01", "article", "Période d'essai. Période d'essai. Période d'essai.", None),
    # accord hors convention (TI), et un article d'un autre fonds sans IDCC
    ("kali_arti:TI", "kali", None, "1", "C8", "VIGUEUR", "2000-01-01", None,
     None, None, None, "Accord interprofessionnel sur la période d'essai.", None),
    ("legi_arti:L1", "legi", None, "L1221-19", "C9", "VIGUEUR", "2000-01-01", None,
     None, None, None, "Le contrat de travail peut comporter une période d'essai.", None),
]


def _remplir(store: Store) -> None:
    for (nid, fond, idcc, num, chron, state, vs, ve, ext, ext_start, src, text,
         anom) in ROWS:
        store.db.execute(
            "INSERT INTO nodes(node_id,fond,kind,num,title,text,text_hash,state,valid_start,"
            "valid_end,idcc,extended,ext_start,ext_source,path,parents,anomalies,chronicle_id,"
            "first_seen,last_seen,provenance) VALUES "
            "(?,?,'article',?,NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,'x','x',?)",
            (nid, fond, num, text, hashlib.sha256(text.encode()).hexdigest()[:16], state, vs, ve,
             idcc, ext, ext_start, src,
             json.dumps([CONV, "Avenant n° 1", "Titre II : Contrat de travail"]),
             json.dumps(["kali_text:T1", "kali_scta:S1"]),
             json.dumps(anom) if anom else None, f"kali_arti:{chron}", PROV),
        )
    store.db.execute(
        "INSERT INTO archives VALUES ('KALI_20261130-213442.tar.gz','kali','delta',"
        "'2026-11-30T21:34:42',1,1,0,'x')")
    store.db.commit()


@pytest.fixture
def base(tmp_path) -> Path:
    path = tmp_path / "juris.sqlite"
    s = Store(path)
    _remplir(s)
    fts.indexer(s)
    s.close()
    return path


@pytest.fixture
def lec(base):
    lec = Lecture(base)
    yield lec
    lec.close()


def _empreinte(path: Path) -> tuple[str, int]:
    return hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns


# -- lecture seule ------------------------------------------------------------


def test_base_absente_est_une_erreur_et_n_est_pas_creee(tmp_path):
    path = tmp_path / "sous" / "absente.sqlite"
    with pytest.raises(FileNotFoundError):
        Store(path, readonly=True)
    with pytest.raises(FileNotFoundError):
        PointInTime(path)
    assert not path.exists() and not path.parent.exists()


def test_lecture_ne_cree_ni_schema_ni_wal(tmp_path):
    # Une base minimale, en journal classique : la lire ne doit ni créer les
    # tables du schéma ni passer la base en WAL.
    path = tmp_path / "minimale.sqlite"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE nodes (node_id TEXT PRIMARY KEY, kind TEXT, idcc TEXT, num TEXT,"
               " chronicle_id TEXT, title TEXT, state TEXT, valid_start TEXT, valid_end TEXT,"
               " extended INTEGER, ext_start TEXT, ext_end TEXT, path TEXT, text TEXT,"
               " fond TEXT, geo TEXT, parents TEXT, anomalies TEXT, provenance TEXT)")
    db.execute("CREATE TABLE archives (name TEXT, stamp TEXT)")
    db.commit()
    db.close()
    avant = _empreinte(path)
    q = PointInTime(path)
    q.census(date(2003, 1, 1), idcc="1")
    q.close()
    assert _empreinte(path) == avant
    db = sqlite3.connect(path)
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    assert {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")} == {
        "nodes", "archives"}
    db.close()


def test_ecriture_refusee_par_la_connexion_de_lecture(base):
    q = PointInTime(base)
    with pytest.raises(sqlite3.OperationalError):
        q.store.db.execute("UPDATE nodes SET num = 'x'")
    with pytest.raises(PermissionError):
        fts.indexer(q.store)
    q.close()


def test_api_de_lecture_n_ecrit_pas(base):
    avant = _empreinte(base)
    lec = Lecture(base)
    for at in (date(2003, 1, 1), date(2008, 1, 1)):
        lec.norme_a_date(at, idcc="9999", opposable_branche=True)
        lec.rechercher("période d'essai", at, idcc="9999")
    lec.lire_article("COURANT", at=date(2008, 1, 1))
    lec.historique_article(idcc="9999", num="1")
    lec.etat_de_la_base()
    lec.close()
    assert _empreinte(base) == avant


CLI_LECTURE = [
    ["stats"], ["stats", "--json"],
    ["pit", "--at", "2003-01-01", "--idcc", "9999", "--require-extension", "--show-undetermined"],
    ["pit", "--at", "2003-01-01", "--idcc", "9999", "--json"],
    ["recherche", "période d'essai", "--at", "2008-01-01", "--idcc", "9999", "--json"],
    ["recherche", "essai", "--at", "2008-01-01"],
    ["lire", "COURANT", "--at", "2008-01-01", "--json"], ["lire", "kali_arti:HISTO"],
    ["timeline", "--idcc", "9999", "--num", "1", "--json"], ["timeline", "--node", "HISTO"],
    ["timeline", "--idcc", "9999", "--num", "1"],
    ["pit", "--at", "2003-01-01", "--idcc", "9999", "--json", "--court"],
    ["timeline", "--node", "HISTO", "--at", "2003-01-01", "--json", "--court"],
]


def test_aucune_commande_de_lecture_n_ecrit_la_base(base):
    avant = _empreinte(base)
    env = {k: v for k, v in os.environ.items() if k != "JURIS_DB"}
    for args in CLI_LECTURE:
        p = subprocess.run([sys.executable, "scripts/juris.py", "--db", str(base), *args],
                           cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        assert p.returncode == 0, (args, p.stderr)
        if "--json" in args:
            json.loads(p.stdout)
    assert _empreinte(base) == avant
    wal = base.with_name(base.name + "-wal")
    assert not wal.exists() or wal.stat().st_size == 0


def test_erreur_json_et_code_2(base, tmp_path):
    absente = tmp_path / "absente.sqlite"
    for args, attendu in (
        (["--db", str(absente), "pit", "--at", "2003-01-01", "--json"], "FileNotFoundError"),
        (["--db", str(base), "recherche", "« » !", "--at", "2003-01-01", "--json"], "ValueError"),
    ):
        p = subprocess.run([sys.executable, "scripts/juris.py", *args], cwd=ROOT,
                           capture_output=True, text=True, timeout=60)
        assert p.returncode == 2
        assert json.loads(p.stdout)["type"] == attendu
    assert not absente.exists()


# -- index plein texte : construction ---------------------------------------


def test_index_idempotent(base):
    s = Store(base)
    avant = s.db.total_changes
    out = fts.indexer(s)
    assert out["statut"] == "à jour" and out["ajoutes"] == out["retires"] == 0
    assert s.db.total_changes == avant          # aucune écriture
    assert fts.etat(s)["documents"] == len(ROWS)
    s.close()


def test_index_suit_les_changements_de_nodes(base):
    s = Store(base)
    q = PointInTime(s)
    expr = fts.expression

    # texte modifié (rejeu d'une archive) : seul cet article est réindexé
    s.db.execute("UPDATE nodes SET text = 'Période probatoire de trois mois.', text_hash = 'h2' "
                 "WHERE node_id = 'kali_arti:COURANT'")
    out = fts.indexer(s)
    assert (out["retires"], out["ajoutes"], out["statut"]) == (1, 1, "mis à jour")
    assert q.count_matching(requete=expr("probatoire")) == 1
    assert q.count_matching(requete=expr("deux mois")) == 0

    # titres modifiés (section renommée) : réindexé aussi
    s.db.execute("UPDATE nodes SET title = 'Préavis' WHERE node_id = 'kali_arti:TARD'")
    assert fts.indexer(s)["ajoutes"] == 1
    assert q.count_matching(requete=expr("préavis", champ="titres")) == 1

    # article nouveau, article disparu
    s.db.execute("INSERT INTO nodes(node_id,fond,kind,state,text,text_hash,first_seen,last_seen,"
                 "provenance) VALUES ('kali_arti:NEUF','kali','article','VIGUEUR',"
                 "'Astreinte de nuit.','h3','x','x','{}')")
    s.db.execute("DELETE FROM nodes WHERE node_id = 'kali_arti:HERITE'")
    out = fts.indexer(s)
    assert (out["retires"], out["ajoutes"]) == (1, 1)
    assert q.count_matching(requete=expr("astreinte")) == 1
    assert q.count_matching(requete=expr("hebdomadaire")) == 0
    assert fts.indexer(s)["statut"] == "à jour"
    s.close()


def test_index_force_et_changement_de_version(base, monkeypatch):
    s = Store(base)
    assert fts.indexer(s, force=True)["statut"] == "reconstruit"
    monkeypatch.setattr(fts, "VERSION", "99")
    out = fts.indexer(s)
    assert out["statut"] == "reconstruit" and out["ajoutes"] == len(ROWS)
    assert fts.etat(s)["version"] == "99"
    s.close()


def test_recherche_sans_index_est_une_erreur(tmp_path):
    path = tmp_path / "sans_index.sqlite"
    s = Store(path)
    _remplir(s)
    s.close()
    lec = Lecture(path)
    with pytest.raises(fts.IndexAbsent):
        lec.rechercher("essai", date(2008, 1, 1))
    assert lec.norme_a_date(date(2008, 1, 1)).base.index_plein_texte is False
    lec.close()


# -- index plein texte : requête --------------------------------------------


@pytest.mark.parametrize("texte, attendu", [
    ("période d'essai", '"période" "d essai"'),
    ('"période d\'essai" cadre*', '"période d essai" "cadre"*'),
    ("licenci* OU démission", '"licenci"* OR "démission"'),
    ("L.1234-5", '"L 1234 5"'),
    ("OU essai OU", '"essai"'),
    ("a ET b", '"a" "b"'),
])
def test_expression(texte, attendu):
    assert fts.expression(texte) == attendu


@pytest.mark.parametrize("texte", [
    'NEAR(essai mois)', "texte:essai", '"non fermé', "-essai", "essai*mois", "^essai",
    "essai AND NOT mois", "(essai", "essai)", "{texte}: essai", "essai\x00", "*",
])
def test_aucune_syntaxe_fts5_ne_passe(base, texte):
    # Ce qu'un modèle peut écrire ne lève jamais d'erreur de syntaxe FTS5.
    try:
        e = fts.expression(texte)
    except ValueError:
        return                                   # requête vide : refusée proprement
    q = PointInTime(base)
    q.count_matching(requete=e)
    q.close()


def test_expression_vide_ou_champ_inconnu():
    with pytest.raises(ValueError):
        fts.expression("  ' - !")
    with pytest.raises(ValueError):
        fts.expression("essai", champ="idcc")


def test_accents_et_casse_ignores(base):
    q = PointInTime(base)
    assert q.count_matching(requete=fts.expression("PERIODE d'ESSAI")) == \
        q.count_matching(requete=fts.expression("période d'essai")) == 5
    q.close()


def test_extrait_autour_du_terme():
    texte = "Préambule. " * 40 + "La PÉRIODE d'essai est fixée à deux mois. " + "Suite. " * 40
    out = fts.extrait(texte, "periode d'essai", largeur=80)
    assert "PÉRIODE d'essai" in out and out.startswith("… ") and out.endswith(" …")
    assert fts.extrait(None, "essai") == ""


# -- filtre exact d'abord, classement ensuite -------------------------------


def test_le_classement_ne_coupe_rien_avant_les_filtres(lec):
    # AUTRE (IDCC 1111) a le meilleur score sur « période d'essai » ; TI et
    # LEGI répondent aussi. Sous IDCC 9999 en 2008, seul COURANT est rendu,
    # même avec une limite de 1 : la coupe vient après le filtre.
    r = lec.rechercher("période d'essai", date(2008, 1, 1), idcc="9999", limite=1)
    assert [a.node_id for a in r.articles] == ["kali_arti:COURANT"]
    assert r.entonnoir.texte_seul == 5                     # HISTO COURANT AUTRE TI L1
    assert r.entonnoir.apres_idcc_et_numero == 2           # HISTO COURANT
    assert (r.entonnoir.en_vigueur_a_la_date, r.entonnoir.retenus) == (1, 1)
    assert r.articles[0].score is not None and "période d'essai" in r.articles[0].extrait

    sans_filtre = lec.rechercher("période d'essai", date(2008, 1, 1), limite=1)
    assert sans_filtre.articles[0].node_id == "kali_arti:AUTRE"


def test_recherche_a_une_date_rend_la_redaction_de_cette_date(lec):
    r = lec.rechercher("période d'essai", date(2003, 1, 1), idcc="9999")
    assert [a.node_id for a in r.articles] == ["kali_arti:HISTO"]
    assert r.articles[0].a_la_date.vigueur == "en_vigueur"
    # 1998 : rien en vigueur, et le décompte le dit
    r = lec.rechercher("période d'essai", date(1998, 1, 1), idcc="9999")
    assert r.articles == [] and r.decompte.en_vigueur == 0 and r.entonnoir.texte_seul == 5


def test_recherche_opposable_branche(lec):
    r = lec.rechercher("mois", date(2008, 1, 1), idcc="9999", opposable_branche=True)
    assert [a.node_id for a in r.articles] == ["kali_arti:COURANT"]
    assert r.decompte.ecartes_raison_connue == {"etendu_apres": 1, "non_etendu": 1}
    assert {a.node_id: a.motif for a in r.non_determinables} == {
        "kali_arti:NONDATE": "extension_non_datee"}


# -- sorties typées ----------------------------------------------------------


def test_decompte_trois_issues(lec):
    r = lec.norme_a_date(date(2003, 1, 1), idcc="9999", opposable_branche=True)
    d = r.decompte
    assert (d.en_vigueur, d.retenus, d.affiches) == (5, 0, 0)
    assert d.ecartes_raison_connue == {"etendu_apres": 1, "non_etendu": 1}
    assert d.non_determinables == {
        "validite_indeterminee": 1, "extension_non_datee": 1,
        "extension_non_renseignee": 1, "extension_heritee": 1,
        # fenêtres consignées (ACCES-03), à zéro compris
        "trou_dans_la_chronique": 0, "validite_inversee": 0, "chevauchement": 0}
    assert d.total_non_determinables == 4 and set(d.libelles) == set(d.non_determinables)
    assert {a.node_id: a.motif for a in r.non_determinables} == {
        "kali_arti:HISTO": "extension_non_renseignee", "kali_arti:NONDATE": "extension_non_datee",
        "kali_arti:HERITE": "extension_heritee", "kali_arti:DEBUT": "validite_indeterminee"}

    r = lec.norme_a_date(date(2003, 1, 1), idcc="9999", opposable_branche=True,
                         inclut_extension_heritee=True)
    assert [a.node_id for a in r.articles] == ["kali_arti:HERITE"]
    assert "extension_heritee" not in r.decompte.non_determinables
    assert r.articles[0].extension.source == "texte"
    assert r.articles[0].a_la_date.opposabilite == "extension_heritee"


def test_decompte_toujours_present_meme_a_zero(lec):
    r = lec.norme_a_date(date(1990, 1, 1), idcc="9999")
    d = json.loads(r.model_dump_json())["decompte"]
    assert d["en_vigueur"] == 0 and d["non_determinables"] == {
        "validite_indeterminee": 1, "trou_dans_la_chronique": 0, "validite_inversee": 0,
        "chevauchement": 0}
    assert "decompte" in ReponseNorme.model_json_schema()["required"]


def test_decompte_faux_refuse():
    with pytest.raises(ValueError):
        Decompte(date=date(2003, 1, 1), opposable_branche=True, inclut_extension_heritee=False,
                 en_vigueur=5, retenus=1, affiches=1, ecartes_raison_connue={},
                 non_determinables={"validite_indeterminee": 0}, total_non_determinables=0,
                 par_opposabilite={}, libelles={})


def test_vue_courte_garde_le_decompte_et_lire_garde_la_provenance(lec):
    r = lec.norme_a_date(date(2003, 1, 1), idcc="9999", opposable_branche=True)
    court, plein = json.loads(serialiser(r, court=True)), json.loads(serialiser(r))
    assert court["decompte"] == plein["decompte"]
    assert all("provenance" not in a and "citation" not in a
               for a in court["articles"] + court["non_determinables"])
    assert all(a["provenance"] for a in plein["non_determinables"])
    assert any("vue courte" in w for w in court["avertissements"])
    h = json.loads(serialiser(lec.historique_article(node_id="HISTO"), court=True))
    assert all("provenance" not in x for c in h["chroniques"] for x in c["redactions"])
    art = json.loads(serialiser(lec.lire_article("COURANT"), court=True))
    assert art["article"]["provenance"]["sha256"] == "a" * 64


def test_vue_courte_compacte_et_lire_article_nomme(lec):
    # ACCES-02 : même séparateurs que `model_dump_json`, outil nommé
    s = serialiser(lec.norme_a_date(date(2003, 1, 1), idcc="9999"), court=True)
    assert s == json.dumps(json.loads(s), ensure_ascii=False, separators=(",", ":"))
    assert any("lire_article" in w for w in json.loads(s)["avertissements"])


def test_etat_de_la_base_porte_un_decompte(lec):
    # ACCES-02 : décompte sans filtre, opposable, à la date de la dernière archive
    e = lec.etat_de_la_base()
    assert e.decompte is not None and str(e.decompte.date) == "2026-11-30"
    assert e.decompte.opposable_branche and e.decompte.affiches == 0
    # COURANT TARD NONDATE NONETEN AUTRE TI ; DEBUT indécidable ; L1 hors du fonds kali
    assert e.decompte.en_vigueur == 6 and e.decompte.non_determinables["validite_indeterminee"] == 1
    assert any("non déterminables" in w or "ne peut pas conclure" in w for w in e.avertissements)
    assert list(json.loads(serialiser(e)))[:4] == ["version", "base", "statistiques",
                                                   "index_plein_texte"]


def test_hors_convention_compte_les_accords_sans_idcc_du_seul_fonds_kali(lec):
    r = lec.norme_a_date(date(2003, 1, 1), idcc="9999")
    assert r.hors_convention.articles_en_vigueur == 1            # TI, pas legi_arti:L1
    # Base sans conteneurs : brochures absentes, « non calculé », pas « aucun »
    # (DATA-05 ; base avec conteneurs : tests/test_rattachement.py).
    assert r.hors_convention.accords_lies_par_brochure is None
    assert r.hors_convention.accords_non_situes is None
    assert "non calculés" in r.hors_convention.note
    assert lec.norme_a_date(date(2003, 1, 1)).hors_convention is None


def test_avertissement_cle_ambigue(lec):
    r = lec.norme_a_date(date(2003, 1, 1), num="1")
    assert any("articles différents" in w for w in r.avertissements)
    assert any("aucun filtre de convention" in w for w in r.avertissements)


def test_filtre_code_servi_exclusif_d_idcc_et_connu_de_la_base(lec):
    # DATA-10 : le filtre est servi ; un code absent est une erreur, pas une liste vide.
    with pytest.raises(ValueError, match="absent de la base"):
        lec.norme_a_date(date(2003, 1, 1), code="travail")
    with pytest.raises(ValueError, match="DATA-11"):
        lec.norme_a_date(date(2003, 1, 1), idcc="9999", code="LEGITEXT000006072050")


def test_lire_article(lec):
    r = lec.lire_article("COURANT", at=date(2008, 1, 1))
    a = r.article
    assert r.trouve and a.node_id == "kali_arti:COURANT"
    assert a.texte == "La période d'essai est fixée à deux mois."
    assert (str(a.validite.debut), a.validite.fin) == ("2006-11-30", None)
    assert a.provenance.archive == "KALI_20261117-212708.tar.gz" and a.provenance.sha256 == "a" * 64
    assert a.a_la_date.opposabilite == "opposable" and "2007-03-01" in a.a_la_date.explication
    assert a.chemin[0] == CONV and a.parents == ["kali_text:T1", "kali_scta:S1"]
    assert [x.node_id for x in r.chronique] == ["kali_arti:HISTO", "kali_arti:COURANT"]
    assert r.chronique[0].texte is None and r.chronique[0].a_la_date.vigueur == "hors_vigueur"
    # anomalies de l'étage 1 puis de l'étage 3 (DATA-06), lues sans être corrigées
    assert [(x.forme, x.voisine) for x in a.anomalies] == [
        ("validite_inversee", None), ("trou", "kali_arti:HISTO")]
    # en 2008, hors de toute fenêtre : déterminable, mais la fenêtre est signalée
    assert a.a_la_date.motif is None
    assert any("à toute date de la fenêtre" in w for w in r.avertissements)


def test_lire_article_absent(lec):
    r = lec.lire_article("KALIARTI999")
    assert not r.trouve and r.article is None and r.decompte.redactions == 0


def test_anomalies_formes():
    a = anomalie("chevauchement:2005-01-14/2005-03-18:kali_arti:KALIARTI000005845462")
    assert (a.forme, str(a.debut), str(a.fin), a.voisine) == (
        "chevauchement", "2005-01-14", "2005-03-18", "kali_arti:KALIARTI000005845462")
    a = anomalie("validite_inversee:1972-05-21>1971-06-23")
    assert (str(a.debut), str(a.fin)) == ("1972-05-21", "1971-06-23")
    a = anomalie("forme_inconnue")
    assert (a.forme, a.debut, a.brut) == ("forme_inconnue", None, "forme_inconnue")


def test_historique(lec, base):
    r = lec.historique_article(idcc="9999", num="1")
    assert r.decompte.redactions == 2 and r.decompte.chroniques == 1
    assert [x.node_id for x in r.chroniques[0].redactions] == [
        "kali_arti:HISTO", "kali_arti:COURANT"]
    # Les écarts sont lus dans `anomalies` (étage 3) dès que la base en porte
    # (ACCES-03) : ici le trou consigné sur COURANT, que les dates seules ne
    # montrent pas ; recalculés, ils seraient vides.
    assert [(e.type, e.redactions, str(e.fenetre.debut), str(e.fenetre.fin))
            for e in r.ecarts] == [
        ("trou", ["kali_arti:HISTO", "kali_arti:COURANT"], "2006-11-30", "2006-12-01")]
    assert r.decompte.avec_anomalie == 1 and r.base.fenetres_consignees is True
    sans = Lecture(base, fenetres_consignees=False)
    assert sans.historique_article(idcc="9999", num="1").ecarts == []
    sans.close()
    r = lec.historique_article(node_id="DEBUT")
    assert r.decompte.debut_absent == 1 and r.decompte.non_determinables == 1
    with pytest.raises(ValueError):
        lec.historique_article(idcc="9999")


def test_identifiant_brut_resolu(base):
    q = PointInTime(base)
    assert q.resolve_id("HISTO") == "kali_arti:HISTO"
    assert q.resolve_id("kali_arti:HISTO") == "kali_arti:HISTO"
    assert q.resolve_id("L1") == "legi_arti:L1"
    assert q.resolve_id("kali_arti:ABSENT") is None
    q.close()
