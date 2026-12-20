"""DATA-17 : les listes de suppression des deltas DILA, appliquées au rejeu (décision 0027).

Fichiers réels figés sous `fixtures/suppressions/`, tirés tels quels des
archives du miroir (archive et chemin dans `chemins.json`) :

* l'article 1904 du CGI (`LEGIARTI000049258365`, `ABROGE_DIFF` jusqu'au
  2222-02-22), lu dans l'instantané du 8 novembre 2026 et supprimé par le delta
  du 17 novembre ; Légifrance rend 404 ;
* l'article 1954 du CGI : sa rédaction `LEGIARTI000049265782` (`TRANSFERE`, sans
  fin), supprimée le 20 novembre, et sa rédaction précédente
  `LEGIARTI000006313386`, republiée par ce même delta ;
* les listes réelles de ces deux deltas (`liste_suppression_legi.dat`, et la
  liste de dossiers du 17), et celle du delta KALI du 24 novembre.

Les archives des tests sont composées de ces fichiers, à leur chemin réel.
"""
import hashlib
import io
import json
import sqlite3
import tarfile
from datetime import date, datetime
from pathlib import Path

import pytest

from juris.cookbook import suppressions as supp
from juris.cookbook.declaration import COOKBOOKS_ROOT, load
from juris.cookbook.run import build
from juris.corpus.dila import Archive, Mirror
from juris.query.lecture import Lecture
from juris.query.pit import PointInTime
from juris.schemas.common import Fond

FIXTURES = Path(__file__).parent / "fixtures"
SUPP = FIXTURES / "suppressions"
CHEMINS = json.loads((SUPP / "chemins.json").read_text("utf-8"))
FISCAL = load(COOKBOOKS_ROOT / "legi_fiscal_v1" / "legi_fiscal_v1.toml")
SOCIAL = load(COOKBOOKS_ROOT / "legi_social_v1" / "legi_social_v1.toml")
KALI = load(COOKBOOKS_ROOT / "kali_idcc_v1" / "kali_idcc_v1.toml")

A1904 = "legi_arti:LEGIARTI000049258365"
A1954 = "legi_arti:LEGIARTI000049265782"
A1954_AVANT = "legi_arti:LEGIARTI000006313386"


def _tar(path: Path, members: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tf:
        for name, raw in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))


def _archive(fond: Fond, name: str, kind: str = "delta") -> Archive:
    stamp = name.split("_")[-1][:15]
    return Archive(fond=fond, name=name, kind=kind,
                   stamp=datetime.strptime(stamp, "%Y%m%d-%H%M%S"), url=f"file://{name}")


def _chemin(fichier: str) -> str:
    """Chemin du fichier dans le fonds, sans l'horodatage du delta qui le portait."""
    c = CHEMINS[fichier]["chemin"]
    return c[c.index("legi/global/"):]


def _brut(fichier: str) -> bytes:
    return (SUPP / fichier).read_bytes()


G = "Freemium_legi_global_20261108-140000.tar.gz"
D17 = "LEGI_20261117-212708.tar.gz"
D20 = "LEGI_20261120-222218.tar.gz"
D21 = "LEGI_20261121-212437.tar.gz"
L17 = "20261117-212708/liste_suppression_legi.dat"
L17D = "20261117-212708/liste_suppression_legi_dossier.dat"
L20 = "20261120-222218/liste_suppression_legi.dat"


def _miroir(tmp_path: Path, *, d17_publie_1904: bool = False, d21_republie_1904: bool = False,
            d17_deplace_1904: bool = False):
    """Instantané : les deux rédactions supprimées ; delta du 17 : ses listes réelles ;
    delta du 20 : la rédaction 1954 précédente, republiée, et sa liste réelle."""
    mirror = Mirror(tmp_path / "data")
    g, d17, d20 = _archive(Fond.LEGI, G, "global"), _archive(Fond.LEGI, D17), _archive(Fond.LEGI, D20)
    _tar(mirror.local_path(g), {
        _chemin("LEGIARTI000049258365.xml"): _brut("LEGIARTI000049258365.xml"),
        _chemin("LEGIARTI000049265782.xml"): _brut("LEGIARTI000049265782.xml"),
    })
    m17 = {L17: _brut("liste_suppression_legi_20261117.dat"),
           L17D: _brut("liste_suppression_legi_dossier_20261117.dat")}
    if d17_publie_1904:
        m17["20261117-212708/" + _chemin("LEGIARTI000049258365.xml")] = _brut("LEGIARTI000049258365.xml")
    if d17_deplace_1904:
        ailleurs = _chemin("LEGIARTI000049258365.xml").replace("/code_en_vigueur/", "/code_non_vigueur/") \
            .replace("code_et_TNC_en_vigueur", "code_et_TNC_non_vigueur")
        m17["20261117-212708/" + ailleurs] = _brut("LEGIARTI000049258365.xml")
    _tar(mirror.local_path(d17), m17)
    _tar(mirror.local_path(d20), {
        CHEMINS["LEGIARTI000006313386.xml"]["chemin"]: _brut("LEGIARTI000006313386.xml"),
        L20: _brut("liste_suppression_legi_20261120.dat"),
    })
    arcs = [g, d17, d20]
    if d21_republie_1904:
        d21 = _archive(Fond.LEGI, D21)
        _tar(mirror.local_path(d21), {
            "20261121-212437/" + _chemin("LEGIARTI000049258365.xml"): _brut("LEGIARTI000049258365.xml")})
        arcs.append(d21)
    return mirror, arcs


def _q(db, sql, p=()):
    con = sqlite3.connect(db)
    try:
        return [tuple(r) for r in con.execute(sql, p)]
    finally:
        con.close()


def _noeuds(db):
    return _q(db, "SELECT node_id, kind, num, text_hash, state, valid_start, valid_end, code, "
                  "chronicle_id, anomalies, last_seen FROM nodes ORDER BY node_id")


def _suppressions(db):
    return _q(db, "SELECT archive, archive_date, liste, ligne, sha256, fond, cle, nature, node_id, "
                  "effet, noeud IS NOT NULL FROM suppressions ORDER BY archive, liste, ligne, node_id")


def _journal(db, nid):
    return _q(db, "SELECT archive, event FROM changelog WHERE node_id = ? ORDER BY seq", (nid,))


# -- lecture des listes réelles -------------------------------------------------------


def test_les_fixtures_sont_les_fichiers_des_archives():
    for nom, v in CHEMINS.items():
        assert hashlib.sha256(_brut(nom)).hexdigest() == v["sha256"], nom


def test_une_liste_reelle_se_lit_chemin_par_chemin():
    raw = _brut("liste_suppression_legi_20261117.dat")
    entrees = supp.lire_liste(L17, raw, Fond.LEGI)
    assert len(entrees) == 50 == len(raw.decode().split())
    e = next(x for x in entrees if x.identifiant == "LEGIARTI000049258365")
    assert e.ligne == 10 and e.nature == "article" and not e.dossier
    assert e.node_id == A1904
    assert e.cle == _chemin("LEGIARTI000049258365.xml")[:-4]
    assert e.sha256 == hashlib.sha256(raw).hexdigest()
    # Une ligne est un chemin : la clé du fichier d'archive et celle de la ligne coïncident.
    assert supp.cle("20261117-212708/" + _chemin("LEGIARTI000049258365.xml"), Fond.LEGI) == e.cle
    # Liste de dossiers : un répertoire de texte suivi du drapeau « D ».
    d = supp.lire_liste(L17D, _brut("liste_suppression_legi_dossier_20261117.dat"), Fond.LEGI)
    assert len(d) == 2 and all(x.dossier and x.nature == "dossier" and x.node_id is None for x in d)
    assert all(x.identifiant.startswith("JORFTEXT") and not x.cle.endswith(" D") for x in d)
    # KALI : la même forme, sur son fonds.
    k = supp.lire_liste("20261124-221545/liste_suppression_kali.dat",
                        _brut("liste_suppression_kali_20261124.dat"), Fond.KALI)
    assert len(k) == 7 and {x.nature for x in k} == {"article"}
    assert all(x.node_id.startswith("kali_arti:KALIARTI") for x in k)
    assert supp.est_liste(L17D) and not supp.est_liste("20261117-212708/x/LEGIARTI1.xml")


# -- rejeu complet --------------------------------------------------------------------


def test_le_rejeu_retire_ce_que_la_source_supprime_et_le_consigne(tmp_path):
    mirror, arcs = _miroir(tmp_path)
    db = tmp_path / "base.sqlite"
    out = build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    s = out["suppressions"]
    assert s["archives_appliquees"] == 3 and s["noeuds_retires"] == 2
    assert s["entrees"] == 50 + 2 + 59
    ids = {r[0] for r in _noeuds(db)}
    assert A1904 not in ids and A1954 not in ids and A1954_AVANT in ids
    # La ligne retirée, gardée avec sa provenance : archive, date, liste, ligne, SHA-256.
    rows = _q(db, "SELECT archive, archive_date, liste, ligne, sha256, effet, noeud FROM suppressions "
                  "WHERE node_id = ?", (A1904,))
    assert len(rows) == 1
    arc, jour, liste, ligne, sha, effet, noeud = rows[0]
    assert (arc, jour, liste, ligne, effet) == (D17, "2026-11-17", L17, 10, "retire")
    assert sha == CHEMINS["liste_suppression_legi_20261117.dat"]["sha256"]
    n = json.loads(noeud)
    assert (n["num"], n["state"], n["valid_start"], n["valid_end"]) == (
        "1904", "ABROGE_DIFF", "1950-04-30", "2222-02-22")
    assert json.loads(n["provenance"])["archive"] == G
    # Le journal : apparu dans l'instantané, supprimé par le delta du 17.
    assert _journal(db, A1904) == [(G, "created"), (D17, "deleted")]
    assert _journal(db, A1954) == [(G, "created"), (D20, "deleted")]
    # Chaque ligne est consignée, avec ce qui l'explique.
    effets = dict(_q(db, "SELECT effet, COUNT(*) FROM suppressions GROUP BY 1"))
    assert effets["retire"] == 2 and sum(effets.values()) == 50 + 2 + 59
    assert effets.get("hors_perimetre", 0) > 0 and effets.get("absent", 0) > 0
    # La chronique de l'article 1954 garde sa rédaction précédente.
    assert _q(db, "SELECT chronicle_id FROM nodes WHERE node_id = ?", (A1954_AVANT,)) == [(A1954_AVANT,)]
    assert out["store"]["suppressions"] == {"legi": effets}


def test_une_redaction_supprimee_n_est_plus_rendue(tmp_path):
    mirror, arcs = _miroir(tmp_path)
    db = tmp_path / "base.sqlite"
    build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    pit = PointInTime(db)
    try:
        cgi = "LEGITEXT000006069577"
        for at in (date(2026, 12, 7), date(2000, 1, 1)):
            assert pit.in_force(at, idcc=None, code=cgi, num="1904", limit=10, fond=None) == []
        assert pit.article("LEGIARTI000049258365") is None
        assert [s["date"] for s in pit.suppressions_de("LEGIARTI000049258365")] == ["2026-11-17"]
    finally:
        pit.close()
    lec = Lecture(db)
    try:
        rep = lec.lire_article("LEGIARTI000049258365")
        assert not rep.trouve
        assert any("supprimée par la source le 2026-11-17" in a and "ABROGE_DIFF" in a
                   for a in rep.avertissements)
        hist = lec.historique_article(node_id="LEGIARTI000006313386")
        assert any(A1954 in a and "2026-11-20" in a for a in hist.avertissements)
    finally:
        lec.close()


def test_rejouer_n_ecrit_rien(tmp_path):
    mirror, arcs = _miroir(tmp_path)
    db = tmp_path / "base.sqlite"
    build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    avant = (_noeuds(db), _suppressions(db), _q(db, "SELECT COUNT(*) FROM changelog"))
    again = build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert again["archives"] == 0
    s = again["suppressions"]
    assert s["archives_appliquees"] == s["archives_rattrapees"] == s["lignes_ecrites"] == 0
    assert again["chroniques"]["lignes_chronique_ecrites"] == 0
    assert again["index_plein_texte"]["statut"] == "à jour"
    assert (_noeuds(db), _suppressions(db), _q(db, "SELECT COUNT(*) FROM changelog")) == avant
    # `--force` refait sans rien journaliser de plus : ni création, ni suppression.
    force = build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, force=True, verbose=False)
    assert force["suppressions"]["noeuds_retires"] == 2 and force["created"] == 0
    assert (_noeuds(db), _suppressions(db), _q(db, "SELECT COUNT(*) FROM changelog")) == avant


# -- rejeu incrémental : une base rejouée avant DATA-17 --------------------------------


def _base_d_avant(tmp_path, mirror, arcs, cookbook=FISCAL, nom="avant.sqlite"):
    """Une base rejouée sans les listes, comme avant DATA-17 : `archives.suppressions` à NULL."""
    db = tmp_path / nom
    import juris.cookbook.run as run
    vrai = run.supp.appliquer
    run.supp.appliquer = lambda store, arc, listes, perimetre=None: {
        "entrees": 0, "par_effet": {}, "noeuds_retires": 0, "lignes_ecrites": 0}
    try:
        build(cookbook=cookbook, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    finally:
        run.supp.appliquer = vrai
    con = sqlite3.connect(db)
    con.execute("UPDATE archives SET suppressions = NULL")
    con.commit()
    con.close()
    return db


def test_une_base_d_avant_lit_ses_listes_sans_force(tmp_path):
    mirror, arcs = _miroir(tmp_path)
    db = _base_d_avant(tmp_path, mirror, arcs)
    assert A1904 in {r[0] for r in _noeuds(db)}
    out = build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    s = out["suppressions"]
    assert out["archives"] == 0 and s["archives_rattrapees"] == 3 and s["noeuds_retires"] == 2
    # Même base qu'un rejeu complet : nœuds, lignes consignées, journal.
    complet = tmp_path / "complet.sqlite"
    build(cookbook=FISCAL, db_path=complet, mirror=mirror, archives=arcs, verbose=False)
    assert _noeuds(db) == _noeuds(complet)
    assert _suppressions(db) == _suppressions(complet)
    assert _journal(db, A1904) == _journal(complet, A1904)
    # Puis plus rien.
    again = build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert again["suppressions"]["archives_rattrapees"] == 0
    assert again["suppressions"]["lignes_ecrites"] == 0


def test_une_soeur_ajoutee_applique_les_suppressions_de_ses_textes(tmp_path):
    mirror, arcs = _miroir(tmp_path)
    db = tmp_path / "base.sqlite"
    build(cookbook=SOCIAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    # Le CGI hors du périmètre social : la ligne de l'article 1904 n'y retire rien.
    assert _q(db, "SELECT effet FROM suppressions WHERE node_id = ?", (A1904,)) == [("hors_perimetre",)]
    out = build(cookbooks=[FISCAL, SOCIAL], db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert out["perimetre"]["archives_partielles"] == 3
    assert out["suppressions"]["noeuds_retires"] == 2
    assert _q(db, "SELECT effet FROM suppressions WHERE node_id = ?", (A1904,)) == [("retire",)]
    complet = tmp_path / "complet.sqlite"
    build(cookbooks=[FISCAL, SOCIAL], db_path=complet, mirror=mirror, archives=arcs, verbose=False)
    assert _noeuds(db) == _noeuds(complet)
    assert _suppressions(db) == _suppressions(complet)


# -- ce qu'une ligne ne retire pas ------------------------------------------------------


def test_un_delta_qui_publie_le_chemin_supprime_le_remplace(tmp_path):
    """356 lignes LEGI désignent un chemin que le même delta publie : Légifrance rend
    ces articles. La liste vaut avant les fichiers de son delta."""
    mirror, arcs = _miroir(tmp_path, d17_publie_1904=True)
    db = tmp_path / "base.sqlite"
    build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert A1904 in {r[0] for r in _noeuds(db)}
    assert _q(db, "SELECT effet FROM suppressions WHERE node_id = ?", (A1904,)) == [("republie_meme_delta",)]
    assert _journal(db, A1904) == [(G, "created")]
    # Une base d'avant y arrive de même.
    db2 = _base_d_avant(tmp_path, mirror, arcs)
    build(cookbook=FISCAL, db_path=db2, mirror=mirror, archives=arcs, verbose=False)
    assert _noeuds(db2) == _noeuds(db) and _suppressions(db2) == _suppressions(db)


def test_un_fichier_deplace_n_est_pas_retire(tmp_path):
    """Un texte change de répertoire (`…_en_vigueur` → `…_non_vigueur`) : le delta publie
    le nouveau chemin et supprime l'ancien. Le nœud, lu au nouveau chemin, reste."""
    mirror, arcs = _miroir(tmp_path, d17_deplace_1904=True)
    db = tmp_path / "base.sqlite"
    build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert A1904 in {r[0] for r in _noeuds(db)}
    assert _q(db, "SELECT effet FROM suppressions WHERE node_id = ?", (A1904,)) == [("autre_chemin",)]


def test_une_redaction_republiee_revient_et_le_journal_le_dit(tmp_path):
    mirror, arcs = _miroir(tmp_path, d21_republie_1904=True)
    db = tmp_path / "base.sqlite"
    out = build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    assert out["restored"] == 1
    assert A1904 in {r[0] for r in _noeuds(db)}
    assert _journal(db, A1904) == [(G, "created"), (D17, "deleted"), (D21, "restored")]
    # La ligne garde ce qu'elle a fait : le retrait a eu lieu le 17.
    assert _q(db, "SELECT archive, effet FROM suppressions WHERE node_id = ?", (A1904,)) == [(D17, "retire")]
    avant = (_noeuds(db), _q(db, "SELECT COUNT(*) FROM changelog"))
    force = build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, force=True, verbose=False)
    assert force["restored"] == 0 and force["created"] == 0
    assert (_noeuds(db), _q(db, "SELECT COUNT(*) FROM changelog")) == avant
    # Une base d'avant ne retire rien : la rédaction a été republiée depuis.
    db2 = _base_d_avant(tmp_path, mirror, arcs)
    build(cookbook=FISCAL, db_path=db2, mirror=mirror, archives=arcs, verbose=False)
    assert [r[0] for r in _noeuds(db2)] == [r[0] for r in _noeuds(db)]
    assert _q(db2, "SELECT effet FROM suppressions WHERE node_id = ?", (A1904,)) == [("republie_depuis",)]


def test_le_releve_sur_les_archives_classe_chaque_ligne(tmp_path):
    """Le relevé du §4 ter de `docs/03`, sans base : remplacement, déplacement,
    retrait net, chemin jamais publié."""
    mirror, arcs = _miroir(tmp_path, d17_publie_1904=True)
    r = supp.releve(mirror, Fond.LEGI, archives=arcs)
    assert r["lignes"] == 111 and r["fichiers_non_xml_des_instantanes"] == {}
    assert r["lignes_de_fichiers"]["republie_meme_delta"] == 1          # 1904, publié par le delta du 17
    assert r["lignes_de_fichiers"]["retrait_net"] == 1                  # 1954, supprimé le 20
    assert r["lignes_de_fichiers"]["jamais_publie_avant"] == 109 - 2
    assert r["dossiers"] == {"lignes": 2, "publie_avant": 0, "publie_meme_delta_ou_apres": 0}
    mirror, arcs = _miroir(tmp_path / "deplace", d17_deplace_1904=True)
    assert supp.releve(mirror, Fond.LEGI, archives=arcs)["lignes_de_fichiers"]["deplace"] == 1


# -- KALI ---------------------------------------------------------------------------------


def test_kali_la_liste_reelle_ne_touche_rien_une_ligne_qui_vise_un_article_le_retire(tmp_path):
    mirror = Mirror(tmp_path / "data")
    g = _archive(Fond.KALI, "Freemium_kali_global_20261108-140000.tar.gz", "global")
    d = _archive(Fond.KALI, "KALI_20261124-221545.tar.gz")
    chemin = "kali/global/article/KALI/ARTI/00/00/55/02/81/KALIARTI000055028169"
    _tar(mirror.local_path(g), {
        chemin + ".xml": (FIXTURES / "article.xml").read_bytes(),
        "kali/global/texte/version/KALI/TEXT/00/00/55/02/81/KALITEXT000055028149.xml":
            (FIXTURES / "texte.xml").read_bytes()})
    reelle = _brut("liste_suppression_kali_20261124.dat")
    _tar(mirror.local_path(d), {"20261124-221545/liste_suppression_kali.dat": reelle + (chemin + "\n").encode()})
    db = tmp_path / "kali.sqlite"
    out = build(cookbook=KALI, db_path=db, mirror=mirror, archives=[g, d], verbose=False)
    assert out["suppressions"]["par_effet"] == {"absent": 7, "retire": 1}
    ids = {r[0] for r in _noeuds(db)}
    assert "kali_arti:KALIARTI000055028169" not in ids and "kali_text:KALITEXT000055028149" in ids
    assert _journal(db, "kali_arti:KALIARTI000055028169")[-1] == (d.name, "deleted")
    assert build(cookbook=KALI, db_path=db, mirror=mirror, archives=[g, d],
                 verbose=False)["suppressions"]["lignes_ecrites"] == 0


# -- mesure -------------------------------------------------------------------------------


def test_la_mesure_a_blanc_annonce_ce_que_le_rejeu_fait(tmp_path):
    mirror, arcs = _miroir(tmp_path)
    db = _base_d_avant(tmp_path, mirror, arcs)
    avant = supp.mesurer(db, Fond.LEGI, mirror=mirror, archives=arcs, perimetre=FISCAL.perimetre,
                         at=date(2026, 12, 7))
    assert not avant["deja_appliquees"]
    assert avant["entrees"] == 111 and avant["par_liste"] == {
        "liste_suppression_legi.dat": 109, "liste_suppression_legi_dossier.dat": 2}
    assert set(avant["noeuds"]) == {A1904, A1954}
    n = avant["noeuds"][A1904]
    assert (n["date"], n["state"], n["vigueur_au_2026-12-07"]) == ("2026-11-17", "ABROGE_DIFF", "en_vigueur")
    assert avant["noeuds"][A1954]["dependances"]["chronique"] == A1954_AVANT
    build(cookbook=FISCAL, db_path=db, mirror=mirror, archives=arcs, verbose=False)
    apres = supp.mesurer(db, Fond.LEGI, mirror=mirror, archives=arcs, perimetre=FISCAL.perimetre,
                         at=date(2026, 12, 7))
    assert apres["deja_appliquees"] and apres["par_effet"] == avant["par_effet"]
    assert set(apres["noeuds"]) == {A1904, A1954}
    assert apres["noeuds"][A1904]["vigueur_au_2026-12-07"] == "en_vigueur"   # ce qu'elle disait
