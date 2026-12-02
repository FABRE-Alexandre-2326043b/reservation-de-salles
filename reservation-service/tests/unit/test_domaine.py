import pytest

from reservation.domain.Creneau import Creneau
from reservation.domain.CreneauIndisponible import CreneauIndisponible
from reservation.domain.CreneauInvalide import CreneauInvalide
from reservation.domain.ErreurDomaine import ErreurDomaine
from reservation.domain.Salle import Salle
from reservation.domain.Reservation import Reservation

def test_add_reservation_to_room():
    salle = Salle("room1", "Salle 1", 10)
    salle.add_reservation("1", "user1", "2026-11-26T11:30:00+01:00", "2026-11-26T12:30:00+01:00")
    assert len(salle.reservations) == 1

def test_add_overlapping_reservation_raises_exception():
    salle = Salle("room1", "Salle 1", 10)

    salle.add_reservation("1", "user1", "2026-11-26T11:30:00+01:00", "2026-11-26T12:30:00+01:00")
    with pytest.raises(CreneauIndisponible) as erreur:
        salle.add_reservation("2", "user2", "2026-11-26T12:00:00+01:00", "2026-11-26T13:00:00+01:00")
    assert str(erreur.value) == "Reservation overlaps with an existing reservation"
    assert isinstance(erreur.value, ErreurDomaine)
    assert erreur.value.code == "creneau-indisponible"

def test_remove_reservation_from_room():
    salle = Salle("room1", "Salle 1", 10)

    reservation1 = salle.add_reservation("1", "user1", "2026-11-26T11:30:00+01:00", "2026-11-26T12:30:00+01:00")
    salle.remove_reservation(reservation1)
    assert len(salle.reservations) == 0

def test_remove_nonexistent_reservation_returns_false():
    salle = Salle("room1", "Salle 1", 10)
    reservation1 = Reservation("1", "user1", salle, "2026-11-26T11:30:00+01:00", "2026-11-26T12:30:00+01:00")
    assert salle.remove_reservation(reservation1) is False

def test_creneau_ends_before_it_starts():
    with pytest.raises(CreneauInvalide) as erreur:
        Creneau("2026-11-26T12:30:00+01:00", "2026-11-26T11:30:00+01:00")
    assert str(erreur.value) == "Start time must be before end time"
    assert isinstance(erreur.value, ErreurDomaine)
    assert erreur.value.code == "creneau-invalide"