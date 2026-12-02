from datetime import datetime
from uuid import UUID

import asyncpg

from reservation.application.ReservationNotFound import ReservationNotFound
from reservation.application.ReservationAlreadyExists import ReservationAlreadyExists
from reservation.application.ReservationRepository import ReservationRepository
from reservation.domain.CreneauIndisponible import CreneauIndisponible
from reservation.domain.Reservation import Reservation
from reservation.domain.Salle import Salle


class PostgreSQLAdapter(ReservationRepository):
    def __init__(self, connection):
        self.connection = connection

    async def save(self, reservation: Reservation) -> None:
        try:
            await self.connection.execute(
                """
                INSERT INTO reservations (id, salle_id, membre_id, debut, fin, statut, cree_le)
                VALUES ($1, $2, $3, $4, $5, 'CONFIRMEE', $6)
                """,
                UUID(reservation.reservation_id),
                UUID(reservation.room.salle_id),
                UUID(reservation.user_id),
                datetime.fromisoformat(
                    reservation.start_date.replace("Z", "+00:00")
                ),
                datetime.fromisoformat(reservation.end_date.replace("Z", "+00:00")),
                datetime.fromisoformat(reservation.created_at.replace("Z", "+00:00")),
            )
        except asyncpg.ExclusionViolationError as erreur:
            raise CreneauIndisponible(
                "Reservation overlaps with an existing reservation"
            ) from erreur
        except asyncpg.UniqueViolationError as erreur:
            raise ReservationAlreadyExists(reservation.reservation_id) from erreur

    async def remove_reservation(self, reservation: Reservation) -> None:
        await self.connection.execute(
            "DELETE FROM reservations WHERE id = $1",
            UUID(reservation.reservation_id),
        )

    async def find_reservation_by_id(self, reservation_id: str) -> Reservation:
        row = await self.connection.fetchrow(
            """
            SELECT r.id, r.membre_id, r.debut, r.fin, r.cree_le,
                   s.id AS salle_id, s.nom, s.capacite
            FROM reservations AS r
            JOIN salles AS s ON s.id = r.salle_id
            WHERE r.id = $1
            """,
            UUID(reservation_id),
        )
        if row is None:
            raise ReservationNotFound(reservation_id)

        salle = Salle(str(row["salle_id"]), row["nom"], row["capacite"])
        reservation = Reservation(
            str(row["id"]),
            str(row["membre_id"]),
            salle,
            row["debut"].isoformat(),
            row["fin"].isoformat(),
            row["cree_le"].isoformat(),
        )
        salle.reservations.append(reservation)
        return reservation
