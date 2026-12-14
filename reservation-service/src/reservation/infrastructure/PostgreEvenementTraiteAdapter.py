from datetime import datetime
from uuid import UUID

from reservation.application.EvenementTraiteRepository import (
    EvenementTraiteRepository,
)


class PostgreEvenementTraiteAdapter(EvenementTraiteRepository):
    def __init__(self, pool) -> None:
        self.pool = pool

    async def est_traite(self, id_evenement: str) -> bool:
        return await self.pool.fetchval(
            "SELECT EXISTS(SELECT 1 FROM evenements_traites WHERE id_evenement = $1)",
            UUID(id_evenement),
        )

    async def marquer_traite(self, id_evenement: str, instant: datetime) -> None:
        await self.pool.execute(
            """
            INSERT INTO evenements_traites (id_evenement, traite_le)
            VALUES ($1, $2)
            ON CONFLICT (id_evenement) DO NOTHING
            """,
            UUID(id_evenement),
            instant,
        )
