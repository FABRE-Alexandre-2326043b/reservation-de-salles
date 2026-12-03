import asyncio

from reservation.application.AddReservation import AddReservation
from reservation.application.Demandeur import Demandeur
from reservation.application.ReservationAlreadyExists import ReservationAlreadyExists
from reservation.application.ReservationNotFound import ReservationNotFound
from reservation.application.RemoveReservation import RemoveReservation
from reservation.domain.CreneauIndisponible import CreneauIndisponible
from reservation.domain.Salle import Salle
from reservation.infrastructure.MemoryAdapter import MemoryAdapter
from reservation.infrastructure.MemorySalleAdapter import MemorySalleAdapter
from tests.unit.doublures import IdsSequentiels


def demandeur(identifiant: str) -> Demandeur:
    return Demandeur(identifiant, "membre")


async def test_add_reservation_to_room():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(
        adapter, MemorySalleAdapter([salle]), IdsSequentiels("reservation")
    )
    await add_reservation.execute(
        "room1",
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
        demandeur("user1"),
    )

    assert len(adapter.reservations) == 1

async def test_remove_reservation_from_room():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(
        adapter, MemorySalleAdapter([salle]), IdsSequentiels("reservation")
    )
    reservation = await add_reservation.execute(
        "room1",
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
        demandeur("user1"),
    )
    remove_reservation = RemoveReservation(adapter, MemorySalleAdapter([salle]))
    await remove_reservation.execute(
        reservation.reservation_id, demandeur("user1")
    )

    assert len(adapter.reservations) == 0

async def test_add_overlapping_reservation_raises_exception():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(
        adapter, MemorySalleAdapter([salle]), IdsSequentiels("reservation")
    )
    await add_reservation.execute(
        "room1",
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
        demandeur("user1"),
    )
    
    try:
        await add_reservation.execute(
            "room1",
            "user2",
            "2026-11-26T12:00:00+01:00",
            "2026-11-26T13:00:00+01:00",
            demandeur("user2"),
        )
        assert False, "Expected exception not raised"
    except CreneauIndisponible as e:
        assert str(e) == "Reservation overlaps with an existing reservation"


async def test_duplicate_generated_reservation_id_is_an_application_error():
    class IdFixe:
        def nouveau(self):
            return "reservation-1"

    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(adapter, MemorySalleAdapter([salle]), IdFixe())
    arguments = (
        "room1",
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
    )
    await add_reservation.execute(*arguments, demandeur("user1"))

    try:
        await add_reservation.execute(*arguments, demandeur("user1"))
        assert False, "Expected ReservationAlreadyExists"
    except ReservationAlreadyExists as erreur:
        assert erreur.code == "reservation-deja-existante"


async def test_duplicate_id_across_rooms_is_rejected_by_repository():
    class IdFixe:
        def nouveau(self):
            return "reservation-1"

    adapter = MemoryAdapter()
    depot_salles = MemorySalleAdapter(
        [Salle("room1", "Salle A", 10), Salle("room2", "Salle B", 10)]
    )
    add_reservation = AddReservation(adapter, depot_salles, IdFixe())
    arguments = (
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
    )
    await add_reservation.execute("room1", *arguments, demandeur("user1"))

    try:
        await add_reservation.execute("room2", *arguments, demandeur("user1"))
        assert False, "Expected ReservationAlreadyExists"
    except ReservationAlreadyExists:
        assert len(adapter.reservations) == 1


async def test_concurrent_additions_serialize_access_to_room():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(
        adapter, MemorySalleAdapter([salle]), IdsSequentiels("reservation")
    )

    results = await asyncio.gather(
        add_reservation.execute(
            "room1",
            "user1",
            "2026-11-26T11:30:00+01:00",
            "2026-11-26T12:30:00+01:00",
            demandeur("user1"),
        ),
        add_reservation.execute(
            "room1",
            "user2",
            "2026-11-26T12:00:00+01:00",
            "2026-11-26T13:00:00+01:00",
            demandeur("user2"),
        ),
        return_exceptions=True,
    )

    assert sum(not isinstance(result, Exception) for result in results) == 1
    assert sum(isinstance(result, CreneauIndisponible) for result in results) == 1
    assert len(adapter.reservations) == 1


async def test_remove_nonexistent_reservation_raises_exception():
    adapter = MemoryAdapter()
    remove_reservation = RemoveReservation(adapter, MemorySalleAdapter())

    try:   
        await remove_reservation.execute("1", demandeur("user1"))
        assert False, "Expected exception not raised"
    except ReservationNotFound as e:
        assert str(e) == "Reservation with ID 1 not found."