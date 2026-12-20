"""Les invariants du schéma — ceux dont la violation est silencieuse."""
from datetime import date

import pytest

from juris.schemas.common import (
    DILA_OPEN_END, LegalState, Validity, normalize_dila_date,
)
from juris.schemas.norm import Scope


def test_sentinelle_dila_devient_none():
    # Laisser fuiter 2999-01-01 produit « en vigueur jusqu'en 2999 »,
    # qui passe tous les tests de date et fausse toutes les réponses.
    assert normalize_dila_date(DILA_OPEN_END) is None
    assert normalize_dila_date(date(2026, 1, 1)) == date(2026, 1, 1)


def test_intervalle_semi_ouvert():
    v = Validity(start=date(2019, 1, 1), end=date(2020, 1, 1))
    assert v.covers(date(2019, 1, 1))        # borne basse incluse
    assert not v.covers(date(2020, 1, 1))    # borne haute exclue
    assert not v.covers(date(2018, 12, 31))


def test_versions_successives_ne_se_chevauchent_pas():
    v1 = Validity(start=date(2015, 1, 1), end=date(2018, 9, 1))
    v2 = Validity(start=date(2018, 9, 1))
    jour_charniere = date(2018, 9, 1)
    assert [v1.covers(jour_charniere), v2.covers(jour_charniere)] == [False, True]


def test_validite_inversee_refusee_par_defaut():
    with pytest.raises(ValueError):
        Validity(start=date(2018, 12, 30), end=date(2018, 9, 1))


def test_coerce_consigne_au_lieu_de_rejeter():
    # Cas réel du fonds KALI : la source contient des intervalles inversés.
    v, anom = Validity.coerce(date(2018, 12, 30), date(2018, 9, 1))
    assert v.start == date(2018, 12, 30) and v.end is None
    assert anom and anom.startswith("validite_inversee")

    v, anom = Validity.coerce(date(2018, 1, 1), date(2019, 1, 1))
    assert anom is None and v.end == date(2019, 1, 1)


def test_etendu_non_etendu_sont_distincts():
    assert LegalState.VIGUEUR_ETEN.is_extended is True
    assert LegalState.VIGUEUR_NON_ETEN.is_extended is False
    assert LegalState.VIGUEUR_ETEN.is_in_force
    assert LegalState.VIGUEUR_NON_ETEN.is_in_force   # en vigueur, mais pas opposable à tous
    assert not LegalState.ABROGE.is_in_force


def test_scope_opposabilite_exige_extension_datee():
    at = date(2019, 3, 14)
    non_etendu = Scope(idcc="1261", extended=False)
    assert non_etendu.applies_at(at) is True                       # en vigueur
    assert non_etendu.applies_at(at, require_extension=True) is False  # pas opposable

    etendu_apres = Scope(
        idcc="1261", extended=True,
        extension_validity=Validity(start=date(2020, 1, 1)),
    )
    assert etendu_apres.applies_at(at, require_extension=True) is False

    etendu_avant = Scope(
        idcc="1261", extended=True,
        extension_validity=Validity(start=date(2016, 1, 1)),
    )
    assert etendu_avant.applies_at(at, require_extension=True) is True
