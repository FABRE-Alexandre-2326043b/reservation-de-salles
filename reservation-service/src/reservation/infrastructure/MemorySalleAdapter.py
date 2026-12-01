import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from reservation.application.SalleNotFound import SalleNotFound
from reservation.application.SalleRepository import SalleRepository
from reservation.domain.Salle import Salle


class MemorySalleAdapter(SalleRepository):
    def __init__(self, salles: list[Salle] | None = None):
        self.salles = {salle.salle_id: salle for salle in salles or []}
        self._locks: dict[str, asyncio.Lock] = {}

    async def find_all(self) -> list[Salle]:
        return list(self.salles.values())

    async def find_by_id(self, salle_id: str) -> Salle:
        try:
            return self.salles[salle_id]
        except KeyError as erreur:
            raise SalleNotFound(salle_id) from erreur

    @asynccontextmanager
    async def lock_for_update(self, salle_id: str) -> AsyncGenerator[Salle, None]:
        lock = self._locks.setdefault(salle_id, asyncio.Lock())
        async with lock:
            yield await self.find_by_id(salle_id)
