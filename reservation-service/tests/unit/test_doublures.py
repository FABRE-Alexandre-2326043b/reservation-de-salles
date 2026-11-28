from datetime import UTC, datetime

from .doublures import HorlogeFixe, IdsSequentiels


def test_horloge_fixe():
    instant = datetime(2026, 11, 24, 9, tzinfo=UTC)
    assert HorlogeFixe(instant).maintenant() == instant


def test_ids_previsibles():
    ids = IdsSequentiels("x")
    assert [ids.nouveau(), ids.nouveau()] == ["x-001", "x-002"]
