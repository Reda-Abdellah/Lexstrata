"""Ingestion des métadonnées ACCO (DATA-12) : étage 1, étage 5, build, requête
« accords d'un employeur à une date ».

Sur les XML réels figés du relevé DATA-09 (`tests/fixtures/acco/`), rangés
dans des archives au format ACCO (tous les XML, puis les fichiers
bureautiques) : un instantané lu par son préfixe, un delta entier. Aucun
accès réseau ; aucun fichier bureautique n'est jamais ouvert.
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
from datetime import date, datetime
from pathlib import Path

import pytest

from juris.cookbook.declaration import for_fond
from juris.cookbook.run import build
from juris.cookbook.stages import stage1_acco as S1
from juris.cookbook.stages.stage5_avenants_acco import REGLE, rattacher_avenants
from juris.cookbook.store import Store
from juris.corpus import acco_releve as R
from juris.corpus.dila import Archive, Mirror
from juris.query import acco as Q
from juris.query import fts
from juris.schemas.common import Fond, LegalState, NodeKind, Provenance
from juris.schemas.norm import Niveau, TypeRattachement

FIX = Path(__file__).parent / "fixtures" / "acco"
ROOT = Path(__file__).resolve().parents[1]

GLOBAL = "Freemium_acco_global_20261108-140000.tar.gz"
DELTA = "ACCO_20261109-064222.tar.gz"
DELTA2 = "ACCO_20261116-064625.tar.gz"


def xml(nom: str) -> bytes:
    return (FIX / f"{nom}.xml").read_bytes()


def prov(path: str = "acco/global/ACCO/TEXT/x.xml", raw: bytes = b"") -> Provenance:
    return Provenance(fond=Fond.ACCO, archive=GLOBAL, path_in_archive=path,
                      sha256=hashlib.sha256(raw).hexdigest())


def noeud(nom: str, b: bytes | None = None):
    b = xml(nom) if b is None else b
    return S1.noeud_accord(R.lire_accord(b), prov(raw=b))


def _membre(tf, nom, donnees):
    info = tarfile.TarInfo(nom)
    info.size = len(donnees)
    tf.addfile(info, io.BytesIO(donnees))


def _archive(chemin: Path, xmls: list[tuple[str, bytes]], racine: str, *, docx: bytes = b"PK") -> Path:
    """Archive au format ACCO : les XML d'abord, puis un fichier bureautique."""
    with tarfile.open(chemin, "w:gz") as tf:
        for k, (nom, b) in enumerate(xmls):
            a = R.lire_accord(b)
            _membre(tf, f"{racine}acco/global/ACCO/TEXT/00/00/{k:04d}/{a.id}.xml", b)
        _membre(tf, f"{racine}acco/global/bureautique/2026/01/01/T1-1.docx", docx)
    return chemin


def miroir(tmp_path: Path, *, global_xml: list[str], delta_xml: list[tuple[str, bytes]] = ()) -> Path:
    """Un `JURIS_DATA_ROOT` de test : l'instantané par son préfixe (tronqué au
    premier fichier bureautique, comme `acquerir_prefixe`), un delta entier."""
    d = tmp_path / "raw" / "acco"
    d.mkdir(parents=True)
    src = _archive(tmp_path / "global.tar.gz", [(n, xml(n)) for n in global_xml], "",
                   docx=os.urandom(400_000))
    # Préfixe : les octets exacts lus jusqu'à l'en-tête du premier fichier
    # bureautique, comme `acquerir_prefixe` ; le document y est tronqué.
    tampon = io.BytesIO()
    with src.open("rb") as fh, tarfile.open(fileobj=R._Tee(fh, tampon, 1 << 30), mode="r|gz") as tf:
        for m in tf:
            if "/bureautique/" in m.name:
                break
    prefixe = tampon.getvalue()
    assert len(prefixe) < src.stat().st_size
    (d / f"{GLOBAL}.prefixe-xml").write_bytes(prefixe)
    (d / "prefixes.json").write_text(json.dumps({GLOBAL: {
        "archive": GLOBAL, "complet": True, "url": f"https://exemple/ACCO/{GLOBAL}"}}), "utf-8")
    led = {}
    if delta_xml:
        _archive(d / DELTA, list(delta_xml), "20261109-064222/")
        led[DELTA] = {"kind": "delta", "stamp": "2026-11-09T06:42:22", "fond": "acco",
                      "name": DELTA, "url": f"https://exemple/ACCO/{DELTA}"}
    (d / "ledger.json").write_text(json.dumps(led), "utf-8")
    return tmp_path


def _prefixe_lisible(tmp_path: Path) -> bool:
    try:
        list(R.membres_metadonnees(tmp_path, Archive(Fond.ACCO, GLOBAL, "global",
                                                     datetime(2026, 11, 8, 14), "u")))
        return True
    except (tarfile.ReadError, EOFError, OSError):
        return False


TOUS = sorted(p.stem for p in FIX.glob("*.xml"))


@pytest.fixture
def base(tmp_path):
    racine = miroir(tmp_path, global_xml=[n for n in TOUS if n != "codes_rousseau_avenant"],
                    delta_xml=[("codes_rousseau_avenant", xml("codes_rousseau_avenant"))])
    db = tmp_path / "b.sqlite"
    out = build(fond=Fond.ACCO, db_path=db, mirror=Mirror(racine), verbose=False)
    return racine, db, out


# -- étage 1 : un XML de métadonnées, un nœud sans texte ------------------------------


def test_un_accord_devient_un_noeud_sans_texte_ni_etat():
    n = noeud("occe_accord")
    assert n.node_id == "acco_text:ACCOTEXT000051273285"
    assert (n.fond, n.kind, n.state) == (Fond.ACCO, NodeKind.TEXTE, LegalState.INCONNU)
    assert n.text is None and n.text_hash is None and n.nota is None
    assert not n.state.is_in_force                       # « en vigueur » jamais
    assert (n.validity.start, n.validity.end) == (date(2023, 12, 18), None)
    assert n.num == "T07523063422" and n.title.startswith("PROCES-VERBAL DE FIN DE NAO 2023")
    assert n.anomalies == []
    # Le champ d'application : l'entreprise, jamais `Scope.idcc` (aucune requête
    # de branche ne doit voir un accord d'entreprise).
    assert n.scope.idcc is None and n.scope.niveau is Niveau.ENTREPRISE
    r = n.scope.principal()
    assert (r.type, r.siret, r.idcc) == (TypeRattachement.ENTREPRISE, "77568907800019", "1518")
    assert r.origine == "META_ACCO/SIRET, META_ACCO/CODE_IDCC"
    a = n.accord
    assert (a.nature, a.siren, a.siret_valide, a.idcc, a.unite) == (
        "ACCORD", "775689078", True, "1518", "05")
    assert (a.signature, a.depot, a.effet, a.fin, a.fin_sentinelle) == (
        date(2023, 12, 14), date(2023, 12, 29), date(2023, 12, 18), None, True)
    assert [t.code for t in a.themes] == ["041", "044"] and a.signataires == ["91"]
    assert a.document.endswith("T07523063422-77568907800019.docx")      # un nom, jamais lu


def test_sans_idcc_le_rattachement_ne_porte_que_le_siret():
    n = noeud("nge_non_conforme_sans_idcc")
    r = n.scope.principal()
    assert r.idcc is None and r.origine == "META_ACCO/SIRET"
    assert n.accord.conforme is False


def test_incoherences_consignees_jamais_corrigees():
    n = noeud("stryker_annee_tronquee")
    # Fin publiée « 0020-12-31 » : gardée telle quelle, l'intervalle inversé
    # neutralise la fin de la validité comme partout dans la base.
    assert n.accord.fin == date(20, 12, 31)
    assert n.validity.end is None
    assert n.anomalies == ["validite_inversee:2018-01-01>0020-12-31", "annee_aberrante:fin:0020-12-31"]
    n = noeud("nge_non_conforme_sans_idcc")
    assert n.anomalies == ["effet_sentinelle"] and n.validity.start is None


def _remplace(nom: str, **dates) -> bytes:
    b = xml(nom).decode("utf-8")
    a = R.lire_accord(xml(nom))
    for champ, v in dates.items():
        actuel = {"DATE_TEXTE": a.date_texte, "DATE_DEPOT": a.date_depot, "DATE_EFFET": a.date_effet,
                  "DATE_DIFFUSION": a.date_diffusion}.get(champ)
        old = f"<{champ}>{actuel or '2999-01-01'}</{champ}>"
        assert old in b, (champ, old)
        b = b.replace(old, f"<{champ}>{v}</{champ}>")
    return b.encode("utf-8")


def test_chaque_forme_d_anomalie_a_son_motif():
    b = _remplace("occe_accord", DATE_TEXTE="2017-06-30", DATE_DEPOT="2017-06-01",
                  DATE_DIFFUSION="2017-05-01")
    an = noeud("occe_accord", b).anomalies
    assert "depot_avant_signature:2017-06-01<2017-06-30" in an
    assert "diffusion_avant_signature:2017-05-01<2017-06-30" in an
    assert "signature_avant_fonds:2017-06-30" in an
    b = _remplace("shem_2018_signataire_01", DATE_EFFET="2021-06-27")
    assert "fin_egale_effet:2021-06-27" in noeud("shem_2018_signataire_01", b).anomalies
    b = xml("occe_accord").replace(b"<SIRET>77568907800019</SIRET>", b"<SIRET>77568907800018</SIRET>")
    assert noeud("occe_accord", b).anomalies == ["siret_cle_invalide:77568907800018"]
    assert set(f.split(":")[0] for f in ANOMALIES_ECRITES()) <= set(S1.ANOMALIES)


def ANOMALIES_ECRITES():
    out = []
    for nom in TOUS:
        out += noeud(nom).anomalies
    return out


def test_le_parseur_ne_lit_jamais_un_document_et_compte_l_illisible():
    p = S1.AccoParser(lambda path, raw: prov(path, raw))
    assert p.parse("acco/global/bureautique/2026/01/01/T1.xml", b"<x/>") == ([], [])
    assert p.parse("acco/global/ACCO/TEXT/a.xml", b"<pas du xml") == ([], [])
    assert p.parse("acco/global/ACCO/TEXT/b.xml", b"<TEXTE_KALI/>") == ([], [])
    nodes, edges = p.parse("acco/global/ACCO/TEXT/c.xml", xml("brgm_base"))
    assert len(nodes) == 1 and edges == []
    assert p.compteurs["accords"] == 1 and p.compteurs["illisibles"] == 2
    assert p.compteurs["bureautique_ignore"] == 1


# -- lecture des archives : préfixe et delta entier ----------------------------------


def test_archives_locales_prefixe_puis_delta_et_jamais_un_document(tmp_path):
    racine = miroir(tmp_path, global_xml=["occe_accord", "brgm_base"],
                    delta_xml=[("lynred_base", xml("lynred_base"))])
    arcs = R.archives_locales(racine)
    assert [(a.name, a.kind) for a in arcs] == [(GLOBAL, "global"), (DELTA, "delta")]
    assert arcs[0].url.endswith(GLOBAL)                  # l'archive publiée, pas le préfixe
    vus = {a.name: [n for n, _ in R.membres_metadonnees(racine, a)] for a in arcs}
    assert len(vus[GLOBAL]) == 2 and len(vus[DELTA]) == 1
    assert not any("/bureautique/" in n for v in vus.values() for n in v)
    # Un préfixe tronqué en plein document : la lecture s'arrête avant lui.
    assert _prefixe_lisible(racine)


def test_archive_absente_ni_entiere_ni_en_prefixe(tmp_path):
    arc = Archive(Fond.ACCO, DELTA2, "delta", datetime(2026, 11, 16), "u")
    with pytest.raises(FileNotFoundError):
        list(R.membres_metadonnees(tmp_path, arc))


# -- build : étages 1 et 5, idempotence ------------------------------------------------


def test_declaration_acco():
    cb = for_fond(Fond.ACCO)
    assert cb.cookbook.name == "acco_meta_v1" and cb.parser() is S1.AccoParser
    assert [s.name for s in cb.store_stages()] == ["rattachement_avenants"]
    assert cb.perimetre is None
    assert {(g.metric, g.op, g.value) for g in cb.quality_gates} == {
        ("acco_sans_texte_pct", ">=", 100.0), ("acco_metadonnees_pct", ">=", 100.0)}
    assert all(not s.llm for s in cb.stages)


def test_build_ingere_les_metadonnees_et_rattache_les_avenants(base):
    _, db, out = base
    assert out["archives"] == 2 and out["nodes"] == len(TOUS) and out["created"] == len(TOUS)
    assert out["files"] == len(TOUS)
    assert [s["tenu"] for s in out["seuils"]] == [True, True]
    av = out["rattachement_avenants"]
    assert av["regle"] == REGLE and av["avenants"] == 6
    assert av["par_issue"]["date_citee_trouvee_meme_siret"] == 1     # BRGM
    assert av["par_issue"]["date_citee_trouvee_meme_siren"] == 1     # Codes Rousseau
    assert av["par_issue"]["date_citee_departagee_par_titre"] == 1   # LYNRED
    assert av["par_issue"]["date_citee_anterieure_au_fonds"] == 1    # BPCE
    m = S1.mesurer(db)
    assert m["accords"] == len(TOUS) and m["sans_texte"] == len(TOUS)
    assert m["etats"] == {"INCONNU": len(TOUS)}
    assert m["avenants_rattaches"] == 3
    assert m["anomalies_par_motif"]["accords"] == {
        "effet_sentinelle": 1, "validite_inversee": 1, "annee_aberrante": 1}
    s = Store(db, readonly=True)
    st = s.stats()["accords_entreprise"]
    assert st == {"accords": len(TOUS), "avenants": 6, "avenants_rattaches": 3}
    # La provenance désigne l'archive publiée et le XML, au SHA-256 du fichier.
    p = json.loads(s.query("SELECT provenance FROM nodes WHERE node_id = ?",
                           ("acco_text:ACCOTEXT000055071365",))[0][0])
    assert p["archive"] == DELTA and p["path_in_archive"].startswith("20261109-064222/acco/global/ACCO/")
    assert p["sha256"] == hashlib.sha256(xml("codes_rousseau_avenant")).hexdigest()
    p = json.loads(s.query("SELECT provenance FROM nodes WHERE node_id = ?",
                           ("acco_text:ACCOTEXT000051273285",))[0][0])
    assert p["archive"] == GLOBAL and p["source_url"].endswith(GLOBAL)
    # Aucun nœud ACCO dans une colonne de branche.
    assert s.query("SELECT COUNT(*) FROM nodes WHERE fond = 'acco' AND idcc IS NOT NULL")[0][0] == 0
    assert s.query("SELECT DISTINCT niveau FROM nodes WHERE fond = 'acco'")[0][0] == "entreprise"
    s.close()


def test_second_rejeu_ne_change_rien(base):
    racine, db, _ = base
    avant = S1.empreintes(db)
    n_log = Store(db, readonly=True).query("SELECT COUNT(*) FROM changelog")[0][0]
    out = build(fond=Fond.ACCO, db_path=db, mirror=Mirror(racine), verbose=False)
    assert out["archives"] == 0 and out["created"] == 0
    assert out["rattachement_avenants"]["lignes_ecrites"] == 0
    assert S1.comparer(avant, S1.empreintes(db))["identiques"]
    s = Store(db, readonly=True)
    assert s.query("SELECT COUNT(*) FROM changelog")[0][0] == n_log
    acco = [tuple(r) for r in s.query("SELECT * FROM accords_entreprise ORDER BY node_id")]
    s.close()
    # Rejeu forcé : tout est relu, rien ne change ni ne se journalise.
    out = build(fond=Fond.ACCO, db_path=db, mirror=Mirror(racine), force=True, verbose=False)
    assert out["created"] == 0 and out["meta_changed"] == 0 and out["unchanged"] == len(TOUS)
    s = Store(db, readonly=True)
    assert s.query("SELECT COUNT(*) FROM changelog")[0][0] == n_log
    assert [tuple(r) for r in s.query("SELECT * FROM accords_entreprise ORDER BY node_id")] == acco
    s.close()


def test_republication_modifiee_journalisee_et_base_arrivee_plus_tard(tmp_path):
    # L'avenant Codes Rousseau arrive d'abord ; son accord de base, par un delta suivant.
    racine = miroir(tmp_path, global_xml=["codes_rousseau_avenant", "occe_accord"])
    db = tmp_path / "b.sqlite"
    out = build(fond=Fond.ACCO, db_path=db, mirror=Mirror(racine), verbose=False)
    assert out["rattachement_avenants"]["rattaches"] == 0
    d = racine / "raw" / "acco"
    titre = R.lire_accord(xml("occe_accord")).titre
    modifie = xml("occe_accord").replace(titre.encode(), (titre + " (rectifié)").encode())
    _archive(d / DELTA2, [("codes_rousseau_base", xml("codes_rousseau_base")),
                          ("occe_accord", modifie)], "20261116-064625/")
    led = {DELTA2: {"kind": "delta", "stamp": "2026-11-16T06:46:25", "fond": "acco", "name": DELTA2,
                    "url": "u"}}
    (d / "ledger.json").write_text(json.dumps(led), "utf-8")
    out = build(fond=Fond.ACCO, db_path=db, mirror=Mirror(racine), verbose=False)
    assert (out["created"], out["meta_changed"]) == (1, 1)
    av = out["rattachement_avenants"]
    assert (av["rattaches"], av["lignes_ecrites"]) == (1, 1)
    s = Store(db, readonly=True)
    assert s.query("SELECT event FROM changelog WHERE node_id = ? ORDER BY seq",
                   ("acco_text:ACCOTEXT000051273285",)) and [r[0] for r in s.query(
        "SELECT event FROM changelog WHERE node_id = ? ORDER BY seq",
        ("acco_text:ACCOTEXT000051273285",))] == ["created", "meta_changed"]
    assert s.query("SELECT base, issue FROM acco_avenants")[0][:] == (
        "acco_text:ACCOTEXT000037806798", "date_citee_trouvee_meme_siren")
    s.close()


def test_liste_de_suppression_acco_retire_l_accord_jamais_le_document(tmp_path):
    # Forme relevée dans le delta du 2026-11-16 : la liste précède les documents
    # et nomme le XML de l'accord puis son fichier bureautique.
    racine = miroir(tmp_path, global_xml=["lynred_base", "lynred_avenant", "occe_accord"])
    d = racine / "raw" / "acco"
    a = R.lire_accord(xml("lynred_avenant"))
    liste = (f"acco/global/ACCO/TEXT/00/00/0001/{a.id}\n"
             f"acco/global/bureautique/{a.document}\n").encode()
    with tarfile.open(d / DELTA2, "w:gz") as tf:
        _membre(tf, "20261116-064625/liste_suppression_acco.dat", liste)
        _membre(tf, "20261116-064625/acco/global/ACCO/TEXT/00/00/0009/"
                    "ACCOTEXT000051172118.xml", xml("brgm_avenant"))
        _membre(tf, "20261116-064625/acco/global/bureautique/2026/01/01/T1-1.docx", b"PK")
    led = {DELTA2: {"kind": "delta", "stamp": "2026-11-16T06:46:25", "fond": "acco", "name": DELTA2,
                    "url": "u"}}
    (d / "ledger.json").write_text(json.dumps(led), "utf-8")
    db = tmp_path / "b.sqlite"
    out = build(fond=Fond.ACCO, db_path=db, mirror=Mirror(racine), verbose=False)
    assert out["suppressions"]["par_effet"] == {"retire": 1, "document": 1}
    assert out["suppressions"]["noeuds_retires"] == 1
    nid = f"acco_text:{a.id}"
    s = Store(db, readonly=True)
    assert not s.query("SELECT 1 FROM nodes WHERE node_id = ?", (nid,))
    assert [r[0] for r in s.query("SELECT event FROM changelog WHERE node_id = ? ORDER BY seq",
                                  (nid,))] == ["created", "deleted"]
    assert [tuple(r) for r in s.query("SELECT nature, effet FROM suppressions ORDER BY ligne")] == [
        ("accord", "retire"), ("document", "document")]
    assert not s.query("SELECT 1 FROM acco_avenants WHERE avenant = ?", (nid,))
    assert s.stats()["accords_entreprise"]["accords"] == 3     # deux du global, un du delta
    s.close()
    m = S1.mesurer(db)
    assert m["accords"] == 3 and m["retires_par_la_source"] == 1
    acc = Q.Accords(db)
    r = acc.accords_employeur(date(2026, 1, 1), siret=a.siret)
    assert nid not in {x.node_id for x in r.accords} and r.decompte.accords_employeur == 1
    acc.close()
    # Rejeu : rien ne bouge.
    out = build(fond=Fond.ACCO, db_path=db, mirror=Mirror(racine), verbose=False)
    assert out["suppressions"]["lignes_ecrites"] == 0 and out["created"] == 0


def test_kali_et_legi_ne_bougent_pas(tmp_path):
    # Une base qui porte déjà un autre fonds : l'ingestion ACCO n'y touche pas.
    from juris.cookbook.stages.stage1_kali import KaliParser
    db = tmp_path / "b.sqlite"
    kali = Path(__file__).parent / "fixtures"
    xmls = sorted(kali.rglob("KALIARTI*.xml"))[:3]
    assert xmls, "fixtures KALI attendues"
    s = Store(db)
    p = KaliParser(lambda path, raw: Provenance(fond=Fond.KALI, archive="KALI_x.tar.gz",
                                               path_in_archive=path,
                                               sha256=hashlib.sha256(raw).hexdigest()))
    nodes = [n for x in xmls for n in p.parse(str(x), x.read_bytes())[0]]
    assert nodes
    s.upsert_nodes(nodes, archive="KALI_x.tar.gz")
    # Une base réelle porte son index plein texte et ses archives rejouées.
    s.mark_archive(name="KALI_x.tar.gz", fond=Fond.KALI, kind="global", stamp="2026-11-08T14:00:00",
                   files=len(xmls), nodes=len(nodes), edges=0, suppressions=0)
    fts.indexer(s)
    s.close()
    avant = S1.empreintes(db)
    racine = miroir(tmp_path / "m", global_xml=["occe_accord", "lynred_base"])
    build(fond=Fond.ACCO, db_path=db, mirror=Mirror(racine), verbose=False)
    apres = S1.empreintes(db)
    c = S1.comparer(avant, apres)
    assert c["identiques"], c["differentes"]
    assert S1.mesurer(db)["accords"] == 2


# -- requête : accords d'un employeur à une date ---------------------------------------


@pytest.mark.parametrize("at, sig, effet, fin, indet, attendu", [
    (date(2020, 1, 1), date(2019, 1, 1), date(2019, 2, 1), None, True, ("dans_la_periode_annoncee", None)),
    (date(2019, 1, 15), date(2019, 1, 1), date(2019, 2, 1), None, True, ("effet_a_venir", None)),
    (date(2023, 1, 1), date(2019, 1, 1), date(2019, 2, 1), date(2022, 12, 31), False,
     ("fin_annoncee_passee", None)),
    (date(2022, 12, 31), date(2019, 1, 1), date(2019, 2, 1), date(2022, 12, 31), False,
     ("non_determinable", "fin_annoncee_ce_jour")),
    (date(2022, 12, 30), date(2019, 1, 1), date(2019, 2, 1), date(2022, 12, 31), False,
     ("dans_la_periode_annoncee", None)),
    (date(2020, 1, 1), date(2019, 1, 1), None, None, True, ("non_determinable", "effet_non_date")),
    (date(2023, 1, 1), date(2019, 1, 1), None, date(2022, 1, 1), False, ("fin_annoncee_passee", None)),
    (date(2020, 1, 1), date(2018, 1, 1), date(2018, 1, 1), date(20, 12, 31), False,
     ("non_determinable", "date_aberrante")),
    (date(2020, 1, 1), date(2018, 1, 1), date(2019, 1, 1), date(2018, 6, 1), False,
     ("non_determinable", "periode_inversee")),
    (date(2020, 1, 1), None, date(2019, 1, 1), None, True, ("non_determinable", "signature_non_datee")),
])
def test_situer_sur_les_seules_dates_publiees(at, sig, effet, fin, indet, attendu):
    ad = Q.situer(at, sig, effet, fin, indet)
    assert (ad.situation, ad.motif) == attendu
    assert "en vigueur" not in ad.explication.replace("ce n'est pas dire l'accord en vigueur", "")


def test_statut_jamais_en_vigueur():
    assert Q.statut(date(2023, 12, 14), date(2023, 12, 18), None, True) == (
        "conclu le 2023-12-14, effet le 2023-12-18, durée indéterminée ; statut actuel non déterminable")
    assert Q.statut(date(2018, 11, 15), None, date(2022, 12, 31), False) == (
        "conclu le 2018-11-15, effet non daté par la source, fin annoncée le 2022-12-31 ; "
        "statut actuel non déterminable")


def test_accords_d_un_employeur_par_siret(base):
    _, db, _ = base
    acc = Q.Accords(db)
    r = acc.accords_employeur(date(2023, 6, 1), siret="48658021000053")
    d = r.decompte
    assert (d.accords_employeur, d.retenus, d.signes_apres_la_date) == (1, 1, 0)
    assert d.autres_etablissements_meme_siren == 1        # l'avenant, sous un autre SIRET
    a = r.accords[0]
    assert a.a_la_date.situation == "fin_annoncee_passee" and a.statut_actuel == "non_determinable"
    assert a.statut.endswith("statut actuel non déterminable")
    assert a.avenants == [] and a.avenants_apres_fin_annoncee == 1    # avenant de 2026
    assert any("prorogée" in x for x in r.avertissements)
    assert any("ne prouve pas" in x for x in r.avertissements)
    assert a.provenance.archive == GLOBAL and len(a.provenance.sha256) == 64
    # Le jour même de la fin annoncée : non déterminable, motif donné.
    r = acc.accords_employeur(date(2022, 12, 31), siret="48658021000053")
    assert r.decompte.non_determinables["fin_annoncee_ce_jour"] == 1
    acc.close()


def test_accords_d_un_employeur_par_siren_avec_avenants(base):
    _, db, _ = base
    acc = Q.Accords(db)
    r = acc.accords_employeur(date(2026, 12, 1), siren="486580210")
    assert r.decompte.retenus == 2 and r.decompte.autres_etablissements_meme_siren is None
    par_id = {a.node_id: a for a in r.accords}
    av = par_id["acco_text:ACCOTEXT000055071365"]
    assert av.etablissement == "autre_siret_meme_siren" or av.siret == "48658021000236"
    assert av.base.node_id == "acco_text:ACCOTEXT000037806798"
    assert av.base.issue == "date_citee_trouvee_meme_siren" and av.base.regle == REGLE
    base_ = par_id["acco_text:ACCOTEXT000037806798"]
    assert [e.node_id for e in base_.avenants] == ["acco_text:ACCOTEXT000055071365"]
    assert r.decompte.avenants_rattaches == 1
    # Avant la signature de l'avenant : il n'est ni retenu ni listé sous sa base.
    r = acc.accords_employeur(date(2025, 1, 1), siren="486580210")
    assert r.decompte.signes_apres_la_date == 1 and r.decompte.retenus == 1
    assert r.accords[0].avenants == []
    acc.close()


def test_retroactif_signe_apres_la_date_non_retenu_mais_compte(base):
    _, db, _ = base
    acc = Q.Accords(db)
    # Safran : signé le 2026-11-19, effet le 2026-09-01. Au 2026-10-01, il
    # n'était pas conclu : non retenu, compté comme rétroactif.
    r = acc.accords_employeur(date(2026, 10, 1), siret="79390442600012")
    d = r.decompte
    assert (d.retenus, d.signes_apres_la_date, d.signes_apres_effet_anterieur) == (0, 1, 1)
    assert any("rétroactivité" in x for x in r.avertissements)
    # OCCE : accord et avenant signés le 2023-12-14, effets le 2023-12-18 et le
    # 2024-09-01. Au 2023-12-16 : conclus, effets à venir.
    r = acc.accords_employeur(date(2023, 12, 16), siret="77568907800019")
    assert r.decompte.par_situation["effet_a_venir"] == 2
    # Un filtre de thème écarte, et le décompte le dit.
    r = acc.accords_employeur(date(2026, 1, 1), siret="77568907800019", theme="041")
    assert r.decompte.hors_theme == 1 and r.decompte.retenus == 1
    assert r.accords[0].node_id == "acco_text:ACCOTEXT000051273285"
    acc.close()


def test_employeur_inconnu_et_erreurs(base, tmp_path):
    _, db, _ = base
    acc = Q.Accords(db)
    r = acc.accords_employeur(date(2024, 1, 1), siret="12345678901234")
    assert r.decompte.accords_employeur == 0 and r.accords == []
    assert any(x.startswith("Aucun accord en base pour cet employeur") for x in r.avertissements)
    r = acc.accords_employeur(date(2017, 1, 1), siren="775689078")
    assert any("précède le début du fonds" in x for x in r.avertissements)
    for kw in ({"siret": "123"}, {"siren": "12"}, {}, {"siret": "77568907800019", "siren": "775689078"}):
        with pytest.raises(ValueError):
            acc.accords_employeur(date(2024, 1, 1), **kw)
    acc.close()
    vide = tmp_path / "vide.sqlite"
    Store(vide).close()
    with pytest.raises(ValueError, match="ne porte pas les accords"):
        Q.Accords(vide)
    with pytest.raises(FileNotFoundError):
        Q.Accords(tmp_path / "absente.sqlite")


def test_la_requete_n_ecrit_pas_la_base(base):
    _, db, _ = base
    h = hashlib.sha256(db.read_bytes()).hexdigest()
    acc = Q.Accords(db)
    acc.accords_employeur(date(2024, 1, 1), siren="334835709", limite=1)
    acc.close()
    assert hashlib.sha256(db.read_bytes()).hexdigest() == h


def test_limite_et_decompte(base):
    _, db, _ = base
    acc = Q.Accords(db)
    r = acc.accords_employeur(date(2026, 1, 1), siren="334835709", limite=1)
    assert r.decompte.retenus == 3 and r.decompte.affiches == 1 and len(r.accords) == 1
    assert any("non affiché" in x for x in r.avertissements)
    acc.close()


def test_cli_accords_json(base):
    _, db, _ = base
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "juris.py"), "--db", str(db),
                        "accords", "--siret", "77568907800019", "--at", "2024-06-30", "--json"],
                       capture_output=True, text=True, check=True)
    r = json.loads(p.stdout)
    assert r["version"] == Q.VERSION_SORTIES_ACCO and r["decompte"]["retenus"] == 2
    assert all(a["statut_actuel"] == "non_determinable" for a in r["accords"])
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "juris.py"), "--db", str(db),
                        "accords", "--siret", "7756", "--at", "2024-06-30", "--json"],
                       capture_output=True, text=True)
    assert p.returncode == 2 and "SIRET illisible" in json.loads(p.stdout)["erreur"]
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "juris.py"), "--db", str(db),
                        "accords", "--siren", "775689078", "--at", "2024-06-30"],
                       capture_output=True, text=True, check=True)
    assert "statut actuel non déterminable" in p.stdout and "! Statut" in p.stdout


def test_rattacher_avenants_sans_table_ne_cree_rien(tmp_path):
    s = Store(tmp_path / "b.sqlite")
    out = rattacher_avenants(s)
    assert out["avenants"] == 0 and not s.has_acco()
    s.close()
