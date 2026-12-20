"""Relevé ACCO (DATA-09) : lecture, dates citées, rattachement des avenants,
texte intégral et lecture d'un préfixe d'archive, sur des fichiers réels figés.

Les fixtures sont des XML de métadonnées publiés tels quels (personnes
morales seulement) et deux documents bureautiques réels dont on a vidé les
propriétés d'auteur (`creator`, `lastModifiedBy`, `initial-creator`), qui
nommaient des personnes ; leur texte, déjà anonymisé à la source, est intact.
Aucun accès réseau.
"""
import dataclasses
import io
import json
import os
import sqlite3
import tarfile
import zipfile
from datetime import date
from pathlib import Path

import pytest

from juris.corpus import acco_releve as R

FIX = Path(__file__).parent / "fixtures" / "acco"


def accord(nom: str) -> R.Accord:
    return R.lire_accord((FIX / f"{nom}.xml").read_bytes())


def tous() -> dict[str, R.Accord]:
    return {a.id: a for a in (R.lire_accord(p.read_bytes()) for p in sorted(FIX.glob("*.xml")))}


def _membre(tf: tarfile.TarFile, nom: str, donnees: bytes) -> None:
    info = tarfile.TarInfo(nom)
    info.size = len(donnees)
    tf.addfile(info, io.BytesIO(donnees))


def archive_acco(chemin: Path, xml: list[str], bureautique: list[tuple[str, bytes]],
                 racine: str = "20261109-064222/", bourrage: int = 0) -> Path:
    """Archive au format ACCO : tous les XML d'abord, puis les fichiers bureautiques.

    Un delta préfixe ses chemins par son horodatage, l'instantané global non
    (`racine=""`). `bourrage` ajoute à chaque XML un commentaire aléatoire,
    incompressible, pour éprouver le plafond de lecture.
    """
    with tarfile.open(chemin, "w:gz") as tf:
        for k, nom in enumerate(xml):
            a = accord(nom)
            b = (FIX / f"{nom}.xml").read_bytes()
            if bourrage:
                b += b"<!-- " + os.urandom(bourrage).hex().encode() + b" -->"
            _membre(tf, f"{racine}acco/global/ACCO/TEXT/00/00/{k:04d}/{a.id}.xml", b)
        for doc, donnees in bureautique:
            _membre(tf, f"{racine}acco/global/bureautique{doc}", donnees)
    return chemin


# -- métadonnées ---------------------------------------------------------------


def test_lecture_d_un_accord_reel():
    a = accord("occe_accord")
    assert (a.id, a.nature, a.siret, a.siren) == ("ACCOTEXT000051273285", "ACCORD", "77568907800019", "775689078")
    assert a.idcc == "1518" and a.unite == "05" and a.signataires == ("91",)
    assert (a.date_texte, a.date_depot, a.date_effet) == (date(2023, 12, 14), date(2023, 12, 29), date(2023, 12, 18))
    assert (a.date_diffusion, a.date_maj) == (date(2025, 3, 3), date(2025, 2, 24))
    assert [(t.code, t.groupe) for t in a.themes] == [("041", "02"), ("044", "02")]
    assert a.syndicats == ("CGT", "SOLIDAIRES", "UNSA")
    assert a.conforme is True and a.ancien_id is None and a.n_adresses == 0
    assert a.document == "/2023/12/14/T07523063422-77568907800019.docx"


def test_sentinelle_de_fin_normalisee_a_l_entree():
    a = accord("occe_accord")
    assert a.date_fin is None and a.fin_sentinelle and not a.anomalies
    b = accord("shem_2018_signataire_01")
    assert b.date_fin == date(2021, 6, 27) and not b.fin_sentinelle


def test_sentinelle_en_date_d_effet_consignee_et_non_datee():
    # NGE : DATE_EFFET vaut 2999-01-01. Ce n'est pas un effet en l'an 2999.
    a = accord("nge_non_conforme_sans_idcc")
    assert a.date_effet is None
    assert a.anomalies == ["DATE_EFFET sentinelle"]
    assert a.conforme is False and a.idcc is None


def test_annee_tronquee_conservee_telle_quelle():
    # Stryker : DATE_FIN = 0020-12-31 dans la source ; on ne devine pas 2020.
    a = accord("stryker_annee_tronquee")
    assert a.date_fin == date(20, 12, 31) and a.n_adresses == 1


@pytest.mark.parametrize("brut,attendu", [("0016", "16"), ("16", "16"), (" 54 ", "54"), ("9999", "9999"),
                                          ("", None), (None, None)])
def test_normaliser_idcc(brut, attendu):
    assert R.normaliser_idcc(brut) == attendu


def test_siret_cle_de_luhn_et_exception_de_la_poste():
    for a in tous().values():
        assert R.siret_valide(a.siret), a.id
    assert not R.siret_valide("77568907800018")
    # La Poste ne suit pas Luhn mais la somme des chiffres modulo 5
    assert R.siret_valide("35600000037894") and not R.siret_valide("35600000037895")
    assert not R.siret_valide("123") and not R.siret_valide(None)


# -- dates citées : formes réelles des titres -----------------------------------


@pytest.mark.parametrize("titre,attendu", [
    ("Avenant n°3 à l’accord du 26 juillet 2022 relatif au télétravail au sein du BRGM", [date(2022, 7, 26)]),
    ("UN AVENANT A L'ACCORD DU 31/05/21 RELATIF A L'ORGANISATION DU TEMPS DE TRAVAIL", [date(2021, 5, 31)]),
    ("AVENANT N°1 A L'ACCORD RELATIF AUX ASTREINTES DU 1ER DECEMBRE 2020", [date(2020, 12, 1)]),
    ("AVENANT N°7 À L'ACCORD DE RÉMUNÉRATION du 31.03.2019 UES", [date(2019, 3, 31)]),
    ("AVENANT N°3 A L'ACCORD DU 27-04-2018 REGIME DE PREVOYANCE", [date(2018, 4, 27)]),
    ("Avenant du 11 février 2025  à l’Accord d’entreprise du 19 décembre 2023",
     [date(2025, 2, 11), date(2023, 12, 19)]),
    ("AVENANT A L'ACCORD COLLECTIF du 31112/2024", []),   # coquille de la source : on ne devine pas
    ("accord du 31 février 2020", []),                    # date impossible
    ("Avenant n°1 accord NAO 2024", []),                  # une année seule n'est pas une date
])
def test_dates_citees(titre, attendu):
    assert R.dates_citees(titre) == attendu


# -- rattachement des avenants ----------------------------------------------------


@pytest.fixture(scope="module")
def index():
    return R.Index(tous())


def test_rattachement_par_date_citee_meme_siret(index):
    assert R.rattacher(accord("brgm_avenant"), index) == ("date_citee_trouvee_meme_siret", "ACCOTEXT000046152859")


def test_rattachement_par_date_citee_meme_siren(index):
    # L'avenant de 2026 et l'accord de 2018 ne portent pas le même SIRET.
    av = accord("codes_rousseau_avenant")
    assert R.rattacher(av, index) == ("date_citee_trouvee_meme_siren", "ACCOTEXT000037806798")


def test_deux_accords_le_meme_jour_departages_par_le_titre(index):
    av = accord("lynred_avenant")
    assert R.rattacher(av, index) == ("date_citee_departagee_par_titre", "ACCOTEXT000043800640")
    # Sans mot porteur dans le titre, on ne tranche pas.
    muet = dataclasses.replace(av, titre="UN AVENANT A L'ACCORD DU 31/05/21")
    assert R.rattacher(muet, index) == ("date_citee_plusieurs_candidats", None)


def test_base_anterieure_au_fonds(index):
    # « accord cadre du 30 mai 2005 » : ACCO commence au 1er septembre 2017.
    assert R.rattacher(accord("bpce_avenant_2005"), index) == ("date_citee_anterieure_au_fonds", None)


def test_sans_date_on_ne_rattache_pas(index):
    # L'accord de l'OCCE est signé le même jour que l'avenant : il n'est pas antérieur.
    assert R.rattacher(accord("occe_avenant"), index) == ("sans_date_aucun_accord_anterieur", None)


def test_le_texte_supplee_un_titre_sans_date(index):
    av = dataclasses.replace(accord("codes_rousseau_avenant"), titre="AVENANT N°1")
    # Le titre seul ne dit rien : un accord antérieur existe, on ne le choisit pas.
    assert R.rattacher(av, index) == ("sans_date_un_accord_anterieur", None)
    texte, _ = R.texte_bureautique("a.docx", (FIX / "codes_rousseau_avenant.docx").read_bytes())
    assert R.rattacher(av, index, texte[:3000]) == ("date_citee_trouvee_meme_siren", "ACCOTEXT000037806798")


# -- texte intégral ---------------------------------------------------------------


def test_texte_docx_reel():
    donnees = (FIX / "codes_rousseau_avenant.docx").read_bytes()
    texte, images = R.texte_bureautique("x.docx", donnees)
    assert texte.startswith("AVENANT N°1")
    assert "L’article 4 de l’accord du 15 novembre 2018 est remplacé" in texte
    assert not images
    m, _ = R.mesurer_texte("x.docx", donnees)
    assert (m.articles, m.civilite_nom, m.occultation, m.auteur, m.suivi) == (4, 0, False, False, False)


def test_texte_odt_reel_garde_ses_espaces():
    donnees = (FIX / "safran_odt.odt").read_bytes()
    texte, images = R.texte_bureautique("x.odt", donnees)
    assert "PRIME CARBURANT" in texte and not images
    assert "et le Délégué syndical" in texte          # `text:s` rendu en espace
    m, _ = R.mesurer_texte("x.odt", donnees)
    assert m.articles == 7 and m.auteur is False


def _zip(parts: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for nom, b in parts.items():
            z.writestr(nom, b)
    return out.getvalue()


def test_proprietes_d_auteur_et_suivi_des_modifications_detectes():
    core = (b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"'
            b' xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>Une Personne</dc:creator></cp:coreProperties>')
    doc = (b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p>'
           b'<w:ins w:author="Une Personne"><w:r><w:t>texte</w:t></w:r></w:ins></w:p></w:body></w:document>')
    donnees = _zip({"docProps/core.xml": core, "word/document.xml": doc, "word/media/image1.png": b"\x89PNG"})
    assert R.auteur_renseigne(donnees) and R.suivi_modifications(donnees)
    assert R.texte_bureautique("x.docx", donnees) == ("texte", True)
    assert not R.auteur_renseigne((FIX / "codes_rousseau_avenant.docx").read_bytes())


def test_document_illisible_mesure_sans_lever():
    m, texte = R.mesurer_texte("x.docx", b"pas un zip")
    assert m.erreur and texte == ""


# -- archives, préfixes, acquisition ----------------------------------------------


def test_iter_xml_s_arrete_au_premier_fichier_bureautique(tmp_path):
    docx = (FIX / "codes_rousseau_avenant.docx").read_bytes()
    p = archive_acco(tmp_path / "a.tar.gz", ["occe_accord", "brgm_base", "lynred_base"],
                     [("/2026/10/29/T08526060915-48658021000236.docx", docx)])
    noms = [n for n, _ in R.iter_xml(p)]
    assert len(noms) == 3 and all(n.endswith(".xml") for n in noms)
    assert [n for n, _ in R.iter_bureautique(p)][0].endswith("T08526060915-48658021000236.docx")


class _Reponse(io.BytesIO):
    def __init__(self, b: bytes):
        super().__init__(b)
        self.headers = {"Content-Length": str(len(b))}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_acquisition_du_prefixe_sans_les_fichiers_bureautiques(tmp_path, monkeypatch):
    # Un gros fichier bureautique incompressible : le préfixe doit s'arrêter avant.
    lourd = os.urandom(3_000_000)
    p = archive_acco(tmp_path / "src.tar.gz", ["occe_accord", "brgm_base"], [("/2026/01/01/T1-1.docx", lourd)],
                     racine="")
    complete = p.read_bytes()
    appels = []

    def urlopen(url, timeout=None):
        appels.append(url)
        return _Reponse(complete)

    monkeypatch.setattr(R.urllib.request, "urlopen", urlopen)
    arc = R.Archive(fond=R.ACCO, name="Freemium_acco_global_20261108-140000.tar.gz", kind="global",
                    stamp=R.datetime(2026, 11, 8, 14), url="http://exemple/global.tar.gz")
    rec = R.acquerir_prefixe(arc, tmp_path)
    assert rec["complet"] and rec["xml"] == 2
    assert rec["octets_prefixe"] < len(complete) // 10
    assert rec["premier_bureautique"] == "acco/global/bureautique/2026/01/01/T1-1.docx"
    prefixe = R.chemin_prefixe(tmp_path, arc.name)
    assert complete.startswith(prefixe.read_bytes())          # octets exacts du début de l'archive
    assert len(list(R.iter_xml(prefixe))) == 2
    # Idempotent : le registre suffit, pas de second téléchargement.
    assert R.acquerir_prefixe(arc, tmp_path) == rec and len(appels) == 1
    assert json.loads((tmp_path / "raw" / "acco" / "prefixes.json").read_text())[arc.name]["sha256_prefixe"]
    # Et le miroir ne prend pas le préfixe pour l'archive entière.
    assert R.Mirror(tmp_path).ledger(R.ACCO) == {}
    srcs = R.sources_locales(tmp_path)
    assert [(s.nom, s.complete) for s in srcs] == [(arc.name, False)]


def test_prefixe_plafonne_avant_les_bureautiques_est_incomplet(tmp_path, monkeypatch):
    xml = ["occe_accord", "brgm_base", "lynred_base", "lynred_autre", "shem_2018_signataire_01"]
    p = archive_acco(tmp_path / "src.tar.gz", xml * 4, [("/2026/01/01/T1-1.docx", b"x")], racine="",
                     bourrage=5_000)
    monkeypatch.setattr(R.urllib.request, "urlopen", lambda url, timeout=None: _Reponse(p.read_bytes()))
    arc = R.Archive(fond=R.ACCO, name="ACCO_20261109-064222.tar.gz", kind="delta",
                    stamp=R.datetime(2026, 11, 9), url="http://exemple/d.tar.gz")
    rec = R.acquerir_prefixe(arc, tmp_path, plafond=2_000)
    assert not rec["complet"]
    # Un préfixe incomplet n'est pas une source de mesure.
    assert R.sources_locales(tmp_path) == []
    with pytest.raises((tarfile.ReadError, EOFError, OSError)):
        list(R.iter_xml(R.chemin_prefixe(tmp_path, arc.name)))


# -- base KALI : lecture seule ------------------------------------------------------


def test_idcc_kali_en_lecture_seule(tmp_path):
    db = tmp_path / "k.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE nodes (kind TEXT, idcc TEXT, state TEXT)")
    con.executemany("INSERT INTO nodes VALUES (?, ?, ?)", [
        ("conteneur", "16", "VIGUEUR_ETEN"), ("conteneur", "0054", "ABROGE"),
        ("article", "1518", "VIGUEUR_ETEN"), ("conteneur", None, "VIGUEUR_NON_ETEN")])
    con.commit()
    con.close()
    avant = db.read_bytes()
    assert R.idcc_kali(db) == {"16": {"VIGUEUR_ETEN"}, "54": {"ABROGE"}}
    assert db.read_bytes() == avant


# -- mesures agrégées ---------------------------------------------------------------


def test_mesures_de_metadonnees_sur_les_fixtures():
    kali = {"1518": {"VIGUEUR_ETEN"}, "2121": {"VIGUEUR_ETEN"}, "54": {"ABROGE"}, "3248": {"VIGUEUR_ETEN"}}
    m = R.mesurer_metadonnees(tous(), kali)
    c = m["compteurs"]
    assert m["n"] == 15
    assert c["nature"] == {"ACCORD": 9, "AVENANT": 6}
    assert (c["idcc"]["absent"], c["idcc"]["hors_kali"], c["idcc"]["dans_kali"], c["idcc"]["dans_kali_en_vigueur"]) \
        == (2, 5, 8, 6)
    assert m["idcc_hors_kali"] == {"9999": 4, "5001": 1}
    r = m["rattachement"]
    assert (r["date_citee_trouvee_meme_siret"], r["date_citee_trouvee_meme_siren"],
            r["date_citee_departagee_par_titre"], r["date_citee_anterieure_au_fonds"],
            r["sans_date_aucun_accord_anterieur"]) == (1, 1, 1, 1, 2)
    # Codes Rousseau : base « finie » le 2022-12-31, modifiée en 2026 ;
    # LYNRED : IDCC 54 pour la base, 3248 pour l'avenant (réforme de la métallurgie).
    assert dict(c["paires"]) == {"paires rattachées": 3, "base à durée déterminée": 1,
                                 "avenant signé après la fin de sa base": 1,
                                 "IDCC différent de celui de la base": 1}
    inc = c["incoherence"]
    assert inc["fin avant effet (intervalle inversé)"] == 1
    assert inc["année aberrante (avant 1990 ou après 2100, hors sentinelle)"] == 1
    assert inc["DATE_EFFET sentinelle"] == 1 and inc["signature antérieure au 2017-09-01"] == 0
    rapport = R.rapport_metadonnees(m, {"par_source": {"fixtures": 15}, "erreurs": []})
    assert "Rattachement des avenants (6)" in rapport and "| date_citee_introuvable | 0 |" in rapport


def test_mesures_de_texte_sur_une_archive_complete(tmp_path):
    docx = (FIX / "codes_rousseau_avenant.docx").read_bytes()
    odt = (FIX / "safran_odt.odt").read_bytes()
    p = archive_acco(tmp_path / "d.tar.gz", ["codes_rousseau_avenant", "safran_odt"],
                     [("/2026/10/29/T08526060915-48658021000236.docx", docx),
                      ("/2026/11/19/T09126061092-79390442600012.odt", odt)])
    sources = [R.Source("ACCO_20261109-064222.tar.gz", p, True, "20261109-064222")]
    accords, info = R.charger(sources)
    accords.update({a.id: a for a in [accord("codes_rousseau_base")]})
    rapport = R.mesurer_textes(R.documents_locaux(sources), accords)
    assert "2 documents" in rapport and "documents sans XML correspondant : 0" in rapport
    assert "| date_citee_trouvee_meme_siren | 1 | 100.0 % |" in rapport
    assert "du `2026/10/29/T08526060915-48658021000236.docx` au `2026/11/19/" in rapport
    assert "1 documents" in R.mesurer_textes(R.documents_locaux(sources, limit=1), accords)


def test_documents_distants_lus_en_flux_et_bornes(tmp_path, monkeypatch):
    docx = (FIX / "codes_rousseau_avenant.docx").read_bytes()
    p = archive_acco(tmp_path / "g.tar.gz", ["occe_accord"],
                     [("/2017/09/20/A1-1.docx", docx), ("/2017/09/21/A2-2.docx", docx),
                      ("/2017/09/22/A3-3.docx", docx)], racine="")
    monkeypatch.setattr(R.urllib.request, "urlopen", lambda url, timeout=None: _Reponse(p.read_bytes()))
    docs = list(R.documents_distants("http://exemple/g.tar.gz", documents=2))
    assert [n for n, _ in docs] == ["acco/global/bureautique/2017/09/20/A1-1.docx",
                                    "acco/global/bureautique/2017/09/21/A2-2.docx"]
    assert list(tmp_path.iterdir()) == [p]          # rien d'écrit à côté de la source


def test_flux_distingue_nouveaux_et_modifies(tmp_path):
    a1 = archive_acco(tmp_path / "1.tar.gz", ["occe_accord"], [])
    modifie = (FIX / "occe_accord.xml").read_bytes().replace(b"2025-02-24", b"2026-11-30")
    with tarfile.open(tmp_path / "2.tar.gz", "w:gz") as tf:
        _membre(tf, "x/acco/global/ACCO/TEXT/ACCOTEXT000051273285.xml", modifie)
        _membre(tf, "x/acco/global/ACCO/TEXT/ACCOTEXT000051339495.xml", (FIX / "lynred_avenant.xml").read_bytes())
    s = [R.Source("A", a1, True, "1"), R.Source("B", tmp_path / "2.tar.gz", True, "2")]
    tableau = R.mesurer_flux(s)
    assert "| B | 2 | 1 | 1 | 0 | 1 | date_maj (1) |" in tableau


def test_structure_d_une_archive(tmp_path):
    p = archive_acco(tmp_path / "a.tar.gz", ["occe_accord"], [("/2026/01/01/T1-1.docx", b"x")])
    s = R.structure(p)
    assert "| ACCO/TEXT | 1 |" in s and "| bureautique/2026 | 1 |" in s and "| `TEXTE_ACCO` | 1 |" in s
