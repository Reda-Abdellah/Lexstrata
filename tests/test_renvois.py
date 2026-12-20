"""Étage 4 (DATA-03) : renvois des conventions collectives vers le Code du travail.

Fixtures réelles figées, tirées telles quelles des instantanés DILA du
8 novembre 2026 :

* `fixtures/renvois/kali/` : trois rédactions d'articles KALI
  (`Freemium_kali_global_20261108-140000.tar.gz`) ;
* `fixtures/renvois/legi/` : les rédactions du Code du travail qu'elles
  citent, et les articles qui reprennent ceux de l'ancien code
  (`Freemium_legi_global_20261108-140000.tar.gz`) ;
* le texte du code, `fixtures/legi/LEGITEXT000006072050_version.xml`.

Les phrases de la grammaire sont copiées des textes du fonds ; l'article
d'où chacune vient est nommé.
"""
import io
import json
import tarfile
from datetime import datetime
from pathlib import Path

import pytest

from juris.corpus.dila import Archive, Mirror
from juris.cookbook.run import build
from juris.cookbook.stages import stage4_renvois as s4
from juris.cookbook.stages.stage2_extension import purger_liens_reidentifies
from juris.cookbook.stages.stage3_chronicle import build_chronicles
from juris.cookbook.store import Store
from juris.schemas.common import Fond, Validity
from juris.schemas.norm import identite_arete

FIXTURES = Path(__file__).parent / "fixtures"
RENVOIS = FIXTURES / "renvois"
CDT = "LEGITEXT000006072050"
TEXT_DIR = f"legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/07/20/{CDT}"


def _refs(texte):
    return [(r.num, r.rattachement) for r in s4.references(texte)]


# -- numéros ---------------------------------------------------------------


def test_numero_normalise():
    assert s4.normaliser_numero("L. 1234-5") == "L1234-5"
    assert s4.normaliser_numero("R*3231-1") == "R3231-1"        # forme LEGI
    assert s4.normaliser_numero("L7112-1 bis") == "L7112-1BIS"
    assert s4.numero_du_libelle("Code du travail - art. L212-1 (Ab)") == "L212-1"
    assert s4.numero_du_libelle("Code du travail - art. L3123-19") == "L3123-19"
    assert s4.numero_du_libelle("Code du travail (V)") is None


# -- grammaire des références écrites ---------------------------------------


def test_enumeration_rattachee_au_code_nomme_apres():
    # KALIARTI000005830117
    t = ("telles que définies par les articles L. 212-1, 2e alinéa, D. 212-16 et "
         "L. 212-7 du code du travail et les textes pris pour leur application")
    assert _refs(t) == [("L212-1", "code_du_travail"), ("D212-16", "code_du_travail"),
                        ("L212-7", "code_du_travail")]
    # Qualificatifs entre le numéro et le code, relevés dans le fonds.
    t = ("Alinéa étendu sous réserve de l'application des articles L. 212-7-1, L. 212-8 et "
         "L. 212-9 (paragraphe II) du code du travail")
    assert {r for _, r in _refs(t)} == {"code_du_travail"}
    assert _refs("des articles L. 3324-5 et D. 3324-10 modifiés du code du travail.") == [
        ("L3324-5", "code_du_travail"), ("D3324-10", "code_du_travail")]
    assert _refs("l'article L. 212-8 nouveau du code du travail") == [("L212-8", "code_du_travail")]


def test_autre_code_nomme_n_est_pas_le_code_du_travail():
    # KALIARTI000005833834 : la source y lie pourtant R351-3… au Code du travail.
    t = ("au sens des articles R. 351-3, R. 351-4, R. 351-12 et R. 351-15 du code de "
         "la sécurité sociale")
    assert {r for _, r in _refs(t)} == {"autre_code"}
    assert _refs("l'article L. 742-1 du code du travail maritime") == [("L742-1", "autre_code")]


def test_numero_sans_code_nomme_n_est_pas_attribue():
    # KALIARTI000005830143 : la source le lie au Code du travail d'après le
    # contexte ; la grammaire ne l'attribue pas.
    t = "dans le cadre du DIF prévu à l'article L. 933-1, soit de l'employeur"
    assert _refs(t) == [("L933-1", "non_precise")]


def test_code_nomme_avant_et_parentheses():
    # KALIARTI000053041781 : le code rural ne gouverne pas L. 3121-23.
    t = "(code du travail, article L. 3121-23 et code rural, article R. 713-14)"
    assert _refs(t) == [("L3121-23", "code_du_travail"), ("R713-14", "autre_code")]
    # KALIARTI000039748521 : la parenthèse se ferme avant le code pénal.
    t = "du code du travail (art. L. 1131-1 et suivants) et du code pénal (art. 225-1)"
    assert _refs(t) == [("L1131-1", "code_du_travail")]
    # Libellé d'un lien sans cible.
    assert _refs("Code du travail L951-1, L952-1") == [
        ("L951-1", "code_du_travail"), ("L952-1", "code_du_travail")]


def test_anaphore_et_fautes_de_frappe():
    # KALIARTI000046559839
    t = ("l'article L. 2231-5 du code du travail, et dépôt, dans les conditions prévues à "
         "l'article L. 2231-6 du même code")
    assert _refs(t) == [("L2231-5", "code_du_travail"), ("L2231-6", "anaphore")]
    # KALIARTI000043875438 : « du présent code » cite L. 2253-1 ; le dernier code
    # nommé est la sécurité sociale. Non attribué plutôt que faux.
    t = ("à l'article L. 912-1 du code de la sécurité sociale ; 6. Les mesures énoncées au "
         "premier alinéa de l'article L. 3123-19 du présent code")
    assert _refs(t)[-1] == ("L3123-19", "non_precise")
    # KALIARTI000005851761 : « code du trayail » n'est pas un autre code.
    assert _refs("prévues à l'article L. 934-4 du code du trayail.") == [("L934-4", "non_precise")]
    # KALIARTI000050700376 : le droit local est dans le Code du travail.
    t = ("des articles L. 1226-23 et L. 1226-24 du code du travail applicables aux salariés "
         "relevant des départements du Bas-Rhin")
    assert {r for _, r in _refs(t)} == {"code_du_travail"}


# -- grammaire : les autres codes en base (DATA-14) -------------------------

CSS = s4.CODE_SECURITE_SOCIALE
CASF = s4.CODE_ACTION_SOCIALE


def _codes(texte):
    return [(r.num, r.rattachement, r.code) for r in s4.references(texte)]


def test_securite_sociale_et_action_sociale_identifiees():
    # Le rattachement se lit toujours par rapport au Code du travail ; `code`
    # dit lequel. KALIARTI000027757131 (désignation, 1486) :
    t = "dans les conditions prévues à l'article L. 912-1 du code de la sécurité sociale"
    assert _codes(t) == [("L912-1", "autre_code", CSS)]
    # KALIARTI000052482964 : deux articles du CASF, puis un du Code du travail
    # désigné par son sigle, entre parenthèses.
    t = ("dans les conditions prévues au deuxième alinéa des articles L. 232-7 ou L. 245-12 du "
         "code de l'action sociale et des familles (art. L. 3142-18 CT).")
    assert _codes(t) == [("L232-7", "autre_code", CASF), ("L245-12", "autre_code", CASF),
                         ("L3142-18", "code_du_travail", s4.CODE_DU_TRAVAIL)]
    # Variantes relevées dans le fonds.
    assert _codes("l'article L. 861-1 du code de la sécurité social et")[0][2] == CSS
    # KALIARTI000005793666 : la faute n'en fait pas un autre code, et le lien de
    # la source vers L. 912-1 n'est pas « contredit par le texte ».
    assert _codes("Conformément à l'article L. 912-1 du code de la sécrité sociale, la")[0][2] == CSS
    assert _codes("l'article L. 114-1 du code de la sécurité intérieure")[0][2] is None
    assert _codes("conformément à l'article L. 242-1CSS.") == [("L242-1", "autre_code", CSS)]
    assert _codes("code d'action sociale et des familles, article L. 312-1") == [
        ("L312-1", "autre_code", CASF)]
    # Un code nommé que la grammaire n'identifie pas reste un autre code, sans
    # identifiant ; l'ancien code de la famille et de l'aide sociale n'est pas le CASF.
    assert _codes("l'article L. 312-1 du code de la famille et de l'aide sociale") == [
        ("L312-1", "autre_code", None)]
    assert _codes("article L. 912-1 du css") == [("L912-1", "autre_code", None)]


def test_code_nomme_avant_lu_en_entier_et_anaphore_d_un_autre_code():
    # KALIARTI000005795775 : « … du code de la sécurité sociale (art. L. 341-4) ».
    # Avant DATA-14, seul « code de la sécurité » était lu, et le numéro restait
    # non attribué ; la source le lie au Code du travail.
    t = ("invalidité au sens de la 2e ou 3e catégorie du code de la sécurité sociale "
         "(art. L. 341-4), reconnue par décision de la COTOREP")
    assert _codes(t) == [("L341-4", "autre_code", CSS)]
    t = ("l'article L. 911-1 du code de la sécurité sociale et l'article L. 912-1 du même code")
    assert _codes(t) == [("L911-1", "autre_code", CSS), ("L912-1", "anaphore_autre_code", CSS)]


# -- identité des arêtes de lien et purge -----------------------------------


def _arete(db, eid, elem, ref=None):
    db.execute(
        "INSERT INTO edges(edge_id,src,dst,kind,valid_start,valid_end,typelien,sens,dst_element,"
        "unresolved) VALUES (?, 'kali_arti:A', 'kali_unk:LEGITEXT1', 'cite', '2001-05-29', NULL, "
        "'CITATION', 'source', ?, ?)", (eid, elem, ref))


def test_arete_reidentifiee_purgee_une_fois_reecrite(tmp_path):
    s = Store(tmp_path / "p.sqlite")
    v = Validity.libelle("2001-05-29", None)
    nouvelle = identite_arete("kali_arti:A", "kali_unk:LEGITEXT1", "cite", v, "CITATION",
                              "source", "kali_unk:LEGIARTI2", None)
    ancienne = identite_arete("kali_arti:A", "kali_unk:LEGITEXT1", "cite", v, "CITATION",
                              "source", None, None)   # identité de DATA-07, sans l'élément
    assert nouvelle != ancienne
    # Base non rejouée : l'ancienne arête est seule, elle reste.
    _arete(s.db, ancienne, "kali_unk:LEGIARTI2")
    assert purger_liens_reidentifies(s.db) == 0
    # Rejouée : sa réécriture existe, l'ancienne part ; une autre citation reste.
    _arete(s.db, nouvelle, "kali_unk:LEGIARTI2")
    autre = identite_arete("kali_arti:A", "kali_unk:LEGITEXT1", "cite", v, "CITATION",
                           "source", "kali_unk:LEGIARTI3", None)
    _arete(s.db, autre, "kali_unk:LEGIARTI3")
    assert purger_liens_reidentifies(s.db) == 1
    assert {r[0] for r in s.db.execute("SELECT edge_id FROM edges")} == {nouvelle, autre}
    assert purger_liens_reidentifies(s.db) == 0
    s.close()


# -- résolution sur une base réelle miniature -------------------------------


def _tar(path: Path, members: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tf:
        for name, raw in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))


def _archive(fond: Fond, name: str, stamp: str) -> Archive:
    return Archive(fond=fond, name=name, kind="delta",
                   stamp=datetime.strptime(stamp, "%Y%m%d-%H%M%S"), url=f"file://{name}")


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    """LEGI (les rédactions citées, le texte du code), puis KALI (les articles qui citent)."""
    tmp = tmp_path_factory.mktemp("renvois")
    mirror = Mirror(tmp / "data")
    legi = _archive(Fond.LEGI, "LEGI_20261108-210452.tar.gz", "20261108-210452")
    members = {
        f"{TEXT_DIR}/article/LEGI/ARTI/00/00/00/00/00/{p.name}": p.read_bytes()
        for p in sorted((RENVOIS / "legi").glob("*.xml"))
    }
    members[f"{TEXT_DIR}/texte/version/{CDT}.xml"] = (
        FIXTURES / "legi" / f"{CDT}_version.xml").read_bytes()
    _tar(mirror.local_path(legi), members)
    kali = _archive(Fond.KALI, "KALI_20261130-213442.tar.gz", "20261130-213442")
    _tar(mirror.local_path(kali), {
        f"kali/global/article/KALI/ARTI/x/{p.name}": p.read_bytes()
        for p in sorted((RENVOIS / "kali").glob("*.xml"))
    })
    db = tmp / "renvois.sqlite"
    build(fond=Fond.LEGI, db_path=db, mirror=mirror, archives=[legi], verbose=False)
    out = build(fond=Fond.KALI, db_path=db, mirror=mirror, archives=[kali], verbose=False)
    return db, out


def _renvois(db, src, **filtre):
    s = Store(db, readonly=True)
    rows = [dict(r) for r in s.query("SELECT * FROM renvois WHERE src = ? ORDER BY num, origine",
                                     (f"kali_arti:{src}",))]
    s.close()
    return [r for r in rows if all(r[k] == v for k, v in filtre.items())]


def test_lien_designe_l_article_par_sa_premiere_redaction(base):
    # KALIARTI000005830143 (accord du 25 novembre 2004) cite L. 323-3 sous
    # LEGIARTI000006648646 : la première rédaction (1973), pas celle de 2004.
    # Légifrance lie de même (`idArticle=LEGIARTI000006648646&categorieLien=cid`).
    db, _ = base
    (r,) = _renvois(db, "KALIARTI000005830143", num="L323-3")
    assert (r["origine"], r["methode"], r["cite"]) == ("lien", "identifiant", "LEGIARTI000006648646")
    assert r["redaction"] == r["chronique"] == "legi_arti:LEGIARTI000006648646"
    # en vigueur le 25 novembre 2004 : la rédaction [1992-01-03, 2006-01-01[
    assert r["a_la_date"] == "legi_arti:LEGIARTI000006648648"
    assert r["ecart"] == "citee_anterieure"
    # ancien code : repris par L. 5212-13 à la recodification
    assert r["ancien_code"] == 1
    assert json.loads(r["concordance"]) == ["legi_arti:LEGIARTI000006903694"]


def test_reference_ecrite_sans_lien_resolue_par_numero_et_date(base):
    # « Conformément à l'article L. 982-1 du code du travail » : ni la source
    # ni Légifrance ne le lient.
    db, _ = base
    (r,) = _renvois(db, "KALIARTI000005830143", origine="texte")
    assert (r["num"], r["methode"], r["cause"]) == ("L982-1", "numero_date", None)
    assert r["redaction"] == r["a_la_date"] == "legi_arti:LEGIARTI000006651697"
    assert r["chronique"] == "legi_arti:LEGIARTI000006651695"
    s = Store(db, readonly=True)
    texte = s.query("SELECT text FROM nodes WHERE node_id = 'kali_arti:KALIARTI000005830143'")[0][0]
    s.close()
    assert texte[r["debut"]:r["fin"]] == "L. 982-1"
    # « l'article L. 933-1 », sans code nommé, n'est pas une référence écrite
    # de plus : le lien de la source le porte déjà.
    assert {x["num"] for x in _renvois(db, "KALIARTI000005830143", origine="lien")} == {
        "L323-3", "L931-1", "L933-1"}


def test_identifiant_absent_resolu_par_numero_a_la_date(base):
    # LEGIARTI000018485207 (D. 2231-2), cité 4 295 fois par KALI, n'existe
    # nulle part dans LEGI ni sur Légifrance (404). Le numéro, le 30 juin 2022,
    # désigne une seule rédaction.
    db, _ = base
    (r,) = _renvois(db, "KALIARTI000046477800", num="D2231-2")
    assert (r["methode"], r["cause"]) == ("numero_date", "identifiant_absent")
    assert r["a_la_date"] == "legi_arti:LEGIARTI000036920600"
    assert r["chronique"] == "legi_arti:LEGIARTI000018535743"
    assert r["ancien_code"] == 0 and r["concordance"] is None
    # Les rédactions absentes de la base miniature restent non résolues, motif dit.
    (x,) = _renvois(db, "KALIARTI000046477800", num="L2231-1")
    assert x["methode"] is None and x["cause"] == "identifiant_absent,numero_absent_du_code"


def test_lien_contredit_par_le_texte_non_resolu_et_consigne(base):
    # KALIARTI000005833834 : la source lie R. 351-3, -4, -12, -15 au Code du
    # travail ; le texte dit « du code de la sécurité sociale ». Le texte fait
    # foi : non résolu, et la contradiction est consignée sur la rédaction.
    db, out = base
    rows = _renvois(db, "KALIARTI000005833834")
    assert {r["num"] for r in rows} == {"R351-3", "R351-4", "R351-12", "R351-15"}
    assert {(r["methode"], r["cause"]) for r in rows} == {(None, "contredit_par_le_texte")}
    s = Store(db, readonly=True)
    an = json.loads(s.query(
        "SELECT anomalies FROM nodes WHERE node_id = 'kali_arti:KALIARTI000005833834'")[0][0])
    s.close()
    assert "renvoi_contredit:R351-4:LEGIARTI000006809679" in an
    assert out["resolution_renvois"]["anomalies"]["redactions_contredites"] == 1


def test_rejeu_n_ecrit_rien_et_l_ordre_des_anomalies_tient(base):
    db, _ = base
    s = Store(db)
    avant = [tuple(r) for r in s.query("SELECT * FROM renvois ORDER BY renvoi_id")]
    out = s4.resoudre_renvois(s)
    assert (out["lignes_ajoutees"], out["lignes_modifiees"], out["lignes_retirees"]) == (0, 0, 0)
    assert out["anomalies"]["lignes_anomalies_ecrites"] == 0
    # L'étage 3, rejoué après, retrouve aussi sa liste : pas de va-et-vient.
    assert build_chronicles(s)["lignes_anomalies_ecrites"] == 0
    assert s4.resoudre_renvois(s)["anomalies"]["lignes_anomalies_ecrites"] == 0
    assert [tuple(r) for r in s.query("SELECT * FROM renvois ORDER BY renvoi_id")] == avant
    s.close()


def test_cibles_et_citants_a_une_date(base):
    db, _ = base
    s = Store(db, readonly=True)
    src = "kali_arti:KALIARTI000005830143"
    # Le jour de l'accord : la rédaction de chaque article cité en vigueur.
    par_num = {c["num"]: c for c in s4.cibles_a_la_date(s.db, src, "2004-11-25")}
    assert par_num["L323-3"]["en_vigueur"] == ["legi_arti:LEGIARTI000006648648"]
    assert par_num["L982-1"]["via"] == "chronique"
    # En 2009, L. 982-1 est abrogé : ce qui le reprend, par concordance.
    c = {c["num"]: c for c in s4.cibles_a_la_date(s.db, src, "2009-01-01")}["L982-1"]
    assert c["via"] == "concordance"
    assert c["en_vigueur"] == ["legi_arti:LEGIARTI000006904243", "legi_arti:LEGIARTI000006904244"]
    # Dans l'autre sens : qui, dans la branche, cite L. 6324-1 en 2009 ?
    (x,) = s4.citants_a_la_date(s.db, "legi_arti:LEGIARTI000006904243", "2009-01-01")
    assert (x["src"], x["via"]) == (src, "concordance")
    assert s4.citants_a_la_date(s.db, "legi_arti:LEGIARTI000006904243", "2003-01-01") == []
    s.close()


def test_mesure_reste_executable(base):
    # La mesure du §2.5 de docs/02, sur la base miniature.
    db, _ = base
    s = Store(db, readonly=True)
    m = s4.mesure(s.db)
    s.close()
    assert m["identifiant_cite"] == {"premiere_de_sa_chronique": 1}       # L. 323-3
    assert m["numero_date_contre_identifiant"] == {"meme_chronique": 1}
    assert m["ancien_code"]["lien"] == {"repris_dans_le_nouveau_code": 1}
    assert m["grammaire_contre_liens"]["source:code_du_travail"]["autre_code"] == 4


def test_stats_nomment_les_liens_sans_cible(base):
    db, _ = base
    s = Store(db, readonly=True)
    st = s.stats()
    s.close()
    assert "renvois_non_resolus" not in st and "liens_sans_cible" in st
    # 13 liens : L. 323-3 et D. 2231-2 résolus ; les autres citent des
    # articles absents de la base miniature, ou sont contredits par le texte.
    assert st["renvois"]["lien"] == {"renvois": 13, "non_resolus": 11}
    assert st["renvois"]["texte"] == {"renvois": 1, "non_resolus": 0}
