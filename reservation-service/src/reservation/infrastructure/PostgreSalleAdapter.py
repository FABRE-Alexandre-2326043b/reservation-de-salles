from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID

from reservation.application.SalleNotFound import SalleNotFound
from reservation.application.SalleRepository import SalleRepository
from reservation.domain.Reservation import Reservation
from reservation.domain.Salle import Salle


class PostgreSalleAdapter(SalleRepository):
    def __init__(self, connection):
        self.connection = connection

    async def find_all(self) -> list[Salle]:
        rows = await self.connection.fetch("SELECT id, nom, capacite FROM salles")
        return [Salle(str(row["id"]), row["nom"], row["capacite"]) for row in rows]

    async def find_by_id(self, salle_id: str) -> Salle:
        row = await self.connection.fetchrow(
            "SELECT id, nom, capacite FROM salles WHERE id = $1",
            UUID(salle_id),
        )
        if row is None:
            raise SalleNotFound(salle_id)
        salle = Salle(str(row["id"]), row["nom"], row["capacite"])
        await self._charger_reservations(salle)
        return salle

    @asynccontextmanager
    async def lock_for_update(self, salle_id: str) -> AsyncGenerator[Salle, None]:
        async with self.connection.transaction():
            row = await self.connection.fetchrow(
                "SELECT id, nom, capacite FROM salles WHERE id = $1 FOR UPDATE",
                UUID(salle_id),
            )
            if row is None:
                raise SalleNotFound(salle_id)

            salle = Salle(str(row["id"]), row["nom"], row["capacite"])
            await self._charger_reservations(salle)
            yield salle

    async def _charger_reservations(self, salle: Salle) -> None:
        rows = await self.connection.fetch(
            """
            SELECT id, membre_id, debut, fin, cree_le
            FROM reservations
            WHERE salle_id = $1 AND statut = 'CONFIRMEE'
            """,
            UUID(salle.salle_id),
        )
        for row in rows:
            salle.reservations.append(
                Reservation(
                    str(row["id"]),
                    str(row["membre_id"]),
                    salle,
                    row["debut"].isoformat(),
                    row["fin"].isoformat(),
                    row["cree_le"].isoformat(),
                )
            )
