import asyncpg
import pytest

from reservation.application.ReservationAlreadyExists import ReservationAlreadyExists
from reservation.domain.Reservation import Reservation
from reservation.domain.Salle import Salle
from reservation.infrastructure.PostgreAdapter import PostgreSQLAdapter


async def test_unique_violation_becomes_application_duplicate_error():
    class Connection:
        async def execute(self, *_):
            raise asyncpg.UniqueViolationError("duplicate reservation id")

    salle = Salle("3fa85f64-5717-4562-b3fc-2c963f66afa6", "Salle A", 8)
    reservation = Reservation(
        "4fa85f64-5717-4562-b3fc-2c963f66afa6",
        "5fa85f64-5717-4562-b3fc-2c963f66afa6",
        salle,
        "2026-11-26T10:00:00+01:00",
        "2026-11-26T11:00:00+01:00",
    )

    with pytest.raises(ReservationAlreadyExists) as erreur:
        await PostgreSQLAdapter(Connection()).save(reservation)

    assert erreur.value.reservation_id == reservation.reservation_id
    assert erreur.value.code == "reservation-deja-existante"
