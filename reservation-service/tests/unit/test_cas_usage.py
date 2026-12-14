import asyncio
from datetime import datetime, timezone

import pytest

from reservation.application.AddReservation import AddReservation
from reservation.application.Demandeur import Demandeur
from reservation.application.ErreursSecurite import AccesInterdit
from reservation.application.ReservationAlreadyExists import ReservationAlreadyExists
from reservation.application.ReservationNotFound import ReservationNotFound
from reservation.application.RemoveReservation import RemoveReservation
from reservation.application.ReservationSupprimee import ReservationSupprimee
from reservation.domain.CreneauIndisponible import CreneauIndisponible
from reservation.domain.Salle import Salle
from reservation.infrastructure.MemoryAdapter import MemoryAdapter
from reservation.infrastructure.MemoryPublisher import MemoryPublisher
from reservation.infrastructure.MemorySalleAdapter import MemorySalleAdapter
from tests.unit.doublures import HorlogeFixe, IdsSequentiels


def demandeur(identifiant: str) -> Demandeur:
    return Demandeur(identifiant, "membre")

def horloge_fixe() -> HorlogeFixe:
    return HorlogeFixe(datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc))


async def test_add_reservation_to_room():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(
        adapter,
        MemorySalleAdapter([salle]),
        IdsSequentiels("reservation"),
        MemoryPublisher(),
    )
    await add_reservation.execute(
        "room1",
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
        demandeur("user1"),
        horloge_fixe().maintenant(),
    )

    assert len(adapter.reservations) == 1

async def test_remove_reservation_from_room():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(
        adapter,
        MemorySalleAdapter([salle]),
        IdsSequentiels("reservation"),
        MemoryPublisher(),
    )
    reservation = await add_reservation.execute(
        "room1",
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
        demandeur("user1"),
        horloge_fixe().maintenant(),
    )
    remove_reservation = RemoveReservation(
        adapter, MemorySalleAdapter([salle]), MemoryPublisher()
    )
    await remove_reservation.execute(
        reservation.reservation_id,
        demandeur("user1"),
        horloge_fixe().maintenant(),
    )

    assert len(adapter.reservations) == 0

async def test_add_overlapping_reservation_raises_exception():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(
        adapter,
        MemorySalleAdapter([salle]),
        IdsSequentiels("reservation"),
        MemoryPublisher(),
    )
    await add_reservation.execute(
        "room1",
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
        demandeur("user1"),
        horloge_fixe().maintenant(),
    )
    
    try:
        await add_reservation.execute(
            "room1",
            "user2",
            "2026-11-26T12:00:00+01:00",
            "2026-11-26T13:00:00+01:00",
            demandeur("user2"),
            horloge_fixe().maintenant(),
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
    add_reservation = AddReservation(
        adapter, MemorySalleAdapter([salle]), IdFixe(), MemoryPublisher()
    )
    arguments = (
        "room1",
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
    )
    await add_reservation.execute(
        *arguments, demandeur("user1"), horloge_fixe().maintenant()
    )

    try:
        await add_reservation.execute(
            *arguments, demandeur("user1"), horloge_fixe().maintenant()
        )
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
    add_reservation = AddReservation(
        adapter, depot_salles, IdFixe(), MemoryPublisher()
    )
    arguments = (
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
    )
    await add_reservation.execute(
        "room1", *arguments, demandeur("user1"), horloge_fixe().maintenant()
    )

    try:
        await add_reservation.execute(
            "room2", *arguments, demandeur("user1"), horloge_fixe().maintenant()
        )
        assert False, "Expected ReservationAlreadyExists"
    except ReservationAlreadyExists:
        assert len(adapter.reservations) == 1


async def test_concurrent_additions_serialize_access_to_room():
    salle = Salle("room1", "Salle A", 10)
    adapter = MemoryAdapter()
    add_reservation = AddReservation(
        adapter,
        MemorySalleAdapter([salle]),
        IdsSequentiels("reservation"),
        MemoryPublisher(),
    )

    results = await asyncio.gather(
        add_reservation.execute(
            "room1",
            "user1",
            "2026-11-26T11:30:00+01:00",
            "2026-11-26T12:30:00+01:00",
            demandeur("user1"),
            horloge_fixe().maintenant(),
        ),
        add_reservation.execute(
            "room1",
            "user2",
            "2026-11-26T12:00:00+01:00",
            "2026-11-26T13:00:00+01:00",
            demandeur("user2"),
            horloge_fixe().maintenant(),
        ),
        return_exceptions=True,
    )

    assert sum(not isinstance(result, Exception) for result in results) == 1
    assert sum(isinstance(result, CreneauIndisponible) for result in results) == 1
    assert len(adapter.reservations) == 1


async def test_remove_nonexistent_reservation_raises_exception():
    adapter = MemoryAdapter()
    remove_reservation = RemoveReservation(
        adapter, MemorySalleAdapter(), MemoryPublisher()
    )

    try:   
        await remove_reservation.execute(
            "1", demandeur("user1"), horloge_fixe().maintenant()
        )
        assert False, "Expected exception not raised"
    except ReservationNotFound as e:
        assert str(e) == "Reservation with ID 1 not found."


async def test_remove_publie_un_seul_evenement_apres_suppression():
    salle = Salle("room1", "Salle A", 10)
    reservation = salle.add_reservation(
        "reservation-1",
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
    )
    adapter = MemoryAdapter()
    await adapter.save(reservation)
    publicateur = MemoryPublisher()
    remove_reservation = RemoveReservation(
        adapter, MemorySalleAdapter([salle]), publicateur
    )
    instant = horloge_fixe().maintenant()

    await remove_reservation.execute(
        reservation.reservation_id, demandeur("user1"), instant
    )

    assert len(publicateur.events) == 1
    evenement = publicateur.events[0]
    assert isinstance(evenement, ReservationSupprimee)
    assert evenement.id_reservation == reservation.reservation_id
    assert evenement.id_utilisateur == "user1"
    assert evenement.id_salle == "room1"
    assert evenement.nom_salle == "Salle A"
    assert evenement.date_debut == reservation.start_date
    assert evenement.date_fin == reservation.end_date
    assert evenement.date_evenement == instant.isoformat()
    assert not adapter.reservations


async def test_remove_refuse_ne_publie_aucun_evenement():
    salle = Salle("room1", "Salle A", 10)
    reservation = salle.add_reservation(
        "reservation-1",
        "user1",
        "2026-11-26T11:30:00+01:00",
        "2026-11-26T12:30:00+01:00",
    )
    adapter = MemoryAdapter()
    await adapter.save(reservation)
    publicateur = MemoryPublisher()
    remove_reservation = RemoveReservation(
        adapter, MemorySalleAdapter([salle]), publicateur
    )

    with pytest.raises(AccesInterdit):
        await remove_reservation.execute(
            reservation.reservation_id,
            demandeur("user2"),
            horloge_fixe().maintenant(),
        )

    assert not publicateur.events
    assert reservation.reservation_id in adapter.reservations