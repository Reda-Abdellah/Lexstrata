"""La grammaire d'extension : ce qui a rendu le LLM inutile à cet étage."""
import io
import tarfile
from datetime import date
from pathlib import Path

import pytest

from juris.cookbook.stages.stage2_extension import (
    coverage,
    libelles_archive,
    parse_libelle,
)

FIXTURES = Path(__file__).parent / "fixtures"

CAS_REELS = [
    ("Etendu par arrêté du 4 février 2026 JORF 7 février 2026",
     date(2026, 2, 4), date(2026, 2, 7)),
    ("Etendu par arrêté du 23 sept. 2026 JORF 1er octobre 2026",
     date(2026, 9, 23), date(2026, 10, 1)),
    ("Etendue par arrêté du 21 décembre 2010 JORF 26 décembre 2010",
     date(2010, 12, 21), date(2010, 12, 26)),
    ("Etendu par arrêté du 4 août 2026 JORF 8 août 2026",
     date(2026, 8, 4), date(2026, 8, 8)),
]


@pytest.mark.parametrize("libelle,arrete,jorf", CAS_REELS)
def test_formes_reelles_du_corpus(libelle, arrete, jorf):
    facts = parse_libelle(libelle)
    assert len(facts) == 1
    assert facts[0].arrete_date == arrete
    assert facts[0].jorf_date == jorf


def test_opposabilite_retenue_est_la_publication():
    # Choix de modélisation explicite : c'est la publication au JORF qui
    # déclenche l'effet erga omnes, pas la signature de l'arrêté.
    f = parse_libelle("Etendu par arrêté du 4 février 2026 JORF 7 février 2026")[0]
    assert f.opposable_from == date(2026, 2, 7)


def test_sans_jorf_on_retombe_sur_l_arrete():
    f = parse_libelle("Etendu par arrêté du 4 février 2026")[0]
    assert f.jorf_date is None
    assert f.opposable_from == date(2026, 2, 4)


def test_libelle_vide_ou_absent():
    assert parse_libelle(None) == []
    assert parse_libelle("") == []
    assert parse_libelle("Néant") == []


# Libellés réels de l'instantané global que la première grammaire manquait
# (§2.2 de `docs/02`) : une variante par cas.
VARIANTES_RATTRAPEES = [
    # « Arrêté du… » sans « Etendu par »
    ("Arrêté du 8 octobre 2003 JORF 21 octobre 2003",
     date(2003, 10, 8), date(2003, 10, 21)),
    # « arrêté d'extension du… »
    ("arrêté d'extension du 13 avril 1988", date(1988, 4, 13), None),
    # « arrêtés » au pluriel
    ("Etendu par arrêtés du 18 décembre 2020 JORF 24 décembre 2020",
     date(2020, 12, 18), date(2020, 12, 24)),
    # accord au pluriel du participe
    ("Etendus par arrêtés du 11 février 2019 JORF 16 février 2019",
     date(2019, 2, 11), date(2019, 2, 16)),
]


@pytest.mark.parametrize("libelle,arrete,jorf", VARIANTES_RATTRAPEES)
def test_variantes_de_formulation(libelle, arrete, jorf):
    facts = parse_libelle(libelle)
    assert len(facts) == 1
    assert facts[0].kind == "extension"
    assert facts[0].arrete_date == arrete
    assert facts[0].jorf_date == jorf


@pytest.mark.parametrize("libelle,arrete,jorf", [
    ("Etendu par arrêté du 12/07/1993 (JO du 07/08/1993)",
     date(1993, 7, 12), date(1993, 8, 7)),
    ("Annexe étendue par arrêté du 24/10/74 (JO du 08/11/74)",
     date(1974, 10, 24), date(1974, 11, 8)),
])
def test_date_en_chiffres(libelle, arrete, jorf):
    facts = parse_libelle(libelle)
    assert len(facts) == 1
    assert facts[0].arrete_date == arrete
    assert facts[0].jorf_date == jorf


# La publication sous ses autres graphies. Les manquer faisait retomber
# l'opposabilité sur la date de l'arrêté, donc avant la publication.
@pytest.mark.parametrize("libelle,jorf", [
    ("Etendu par arrêté du 16 juillet 2007 JORF du 24 juillet 2007", date(2007, 7, 24)),
    ("Etendu par arrêté du 14 novembre 2000 JO du 23 novembre 2000", date(2000, 11, 23)),
    ("Etendu par arrêté du 18 octobre 1977 (JO 17 décembre 1977)", date(1977, 12, 17)),
    ("Etendue par arrêté du 1er février 1955 JONC 26 février 1955", date(1955, 2, 26)),
])
def test_graphies_de_la_publication(libelle, jorf):
    f = parse_libelle(libelle)[0]
    assert f.jorf_date == jorf
    assert f.opposable_from == jorf


def test_jo_dans_un_mot_n_est_pas_une_publication():
    f = parse_libelle("Etendu par arrêté du 4 février 2026 majo 7 février 2026")[0]
    assert f.jorf_date is None


def test_annee_sur_deux_chiffres_pivot_1936():
    # Pas d'arrêté d'extension avant la loi du 24 juin 1936 : « 24 » est 2024.
    assert parse_libelle("Etendu par arrêté du 12/03/24")[0].arrete_date == date(2024, 3, 12)
    assert parse_libelle("Etendu par arrêté du 12/03/36")[0].arrete_date == date(1936, 3, 12)


def test_date_en_chiffres_invalide_rejetee():
    assert parse_libelle("Etendu par arrêté du 31/02/1993") == []


@pytest.mark.parametrize("libelle", [
    # « arrêté du » hors de la tête du libellé : pas une extension
    "Extension abrogée par arrêté du 13 juillet 2011",
    # un agrément n'est pas une extension
    "Agréée par arrêté du 4 juin 2008 JORF 05/06/2008",
])
def test_garde_fous_arrete_seul(libelle):
    assert parse_libelle(libelle) == []


def test_couverture_rend_les_non_couverts():
    rapport = coverage([c[0] for c in CAS_REELS] + ["forme inconnue"])
    assert rapport["date_arrete_extraite"] == 4
    assert rapport["non_couverts"] == ["forme inconnue"]


def test_collecte_des_libelles_dans_une_archive(tmp_path):
    texte = (FIXTURES / "texte.xml").read_bytes()
    sans_libelle = texte.replace(
        b"<LIBELLE_EXTENSION>Etendu par arr\xc3\xaat\xc3\xa9 du 24 ao\xc3\xbbt 2026 JORF 4 sept. 2026</LIBELLE_EXTENSION>",
        b"<LIBELLE_EXTENSION/>",
    )
    non_etendu = texte.replace(b"<ETAT>VIGUEUR_ETEN</ETAT>", b"<ETAT>VIGUEUR_NON_ETEN</ETAT>")
    assert sans_libelle != texte and non_etendu != texte
    archive = tmp_path / "kali.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        for nom, contenu in [
            ("kali/global/texte/version/KALI/TEXT/A.xml", texte),
            ("kali/global/texte/version/KALI/TEXT/B.xml", sans_libelle),
            ("kali/global/texte/version/KALI/TEXT/C.xml", non_etendu),
            ("kali/global/article/KALI/ARTI/D.xml", texte),   # hors texte/version
        ]:
            info = tarfile.TarInfo(nom)
            info.size = len(contenu)
            tf.addfile(info, io.BytesIO(contenu))

    libs = libelles_archive(archive)
    assert libs == ["Etendu par arrêté du 24 août 2026 JORF 4 sept. 2026", ""]
    assert coverage([l for l in libs if l])["date_jorf_extraite"] == 1
    assert libelles_archive(archive, etat="VIGUEUR_NON_ETEN") == [
        "Etendu par arrêté du 24 août 2026 JORF 4 sept. 2026"
    ]
