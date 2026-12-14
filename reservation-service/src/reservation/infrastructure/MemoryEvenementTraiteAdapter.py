from datetime import datetime

from reservation.application.EvenementTraiteRepository import (
    EvenementTraiteRepository,
)


class MemoryEvenementTraiteAdapter(EvenementTraiteRepository):
    def __init__(self) -> None:
        self._evenements_traites: dict[str, datetime] = {}

    async def est_traite(self, id_evenement: str) -> bool:
        return id_evenement in self._evenements_traites

    async def marquer_traite(self, id_evenement: str, instant: datetime) -> None:
        self._evenements_traites[id_evenement] = instant
