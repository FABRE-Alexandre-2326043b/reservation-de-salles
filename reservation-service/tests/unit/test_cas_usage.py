from reservation.application.AddReservation import AddReservation
from reservation.application.ReservationNotFound import ReservationNotFound
from reservation.application.RemoveReservation import RemoveReservation
from reservation.domain.RequeteInvalide import RequeteInvalide
from reservation.domain.Salle import Salle
from reservation.infrastructure.MemoryAdapter import MemoryAdapter
from tests.unit.doublures import IdsSequentiels


async def test_add_reservation_to_room():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(adapter, IdsSequentiels("reservation"))
    await add_reservation.execute("user1", salle, "2026-11-26T11:30:00+01:00", "2026-11-26T12:30:00+01:00")

    assert len(adapter.reservations) == 1

async def test_remove_reservation_from_room():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(adapter, IdsSequentiels("reservation"))
    reservation = await add_reservation.execute("user1", salle, "2026-11-26T11:30:00+01:00", "2026-11-26T12:30:00+01:00")
    remove_reservation = RemoveReservation(adapter)
    await remove_reservation.execute(reservation.reservation_id, salle)

    assert len(adapter.reservations) == 0

async def test_add_overlapping_reservation_raises_exception():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(adapter, IdsSequentiels("reservation"))
    await add_reservation.execute("user1", salle, "2026-11-26T11:30:00+01:00", "2026-11-26T12:30:00+01:00")
    
    try:
        await add_reservation.execute("user2", salle, "2026-11-26T12:00:00+01:00", "2026-11-26T13:00:00+01:00")  # Overlaps with reservation1
        assert False, "Expected exception not raised"
    except RequeteInvalide as e:
        assert str(e) == "Reservation overlaps with an existing reservation"

async def test_remove_nonexistent_reservation_raises_exception():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    remove_reservation = RemoveReservation(adapter)

    try:   
        await remove_reservation.execute("1", salle)
        assert False, "Expected exception not raised"
    except ReservationNotFound as e:
        assert str(e) == "Reservation with ID 1 not found."