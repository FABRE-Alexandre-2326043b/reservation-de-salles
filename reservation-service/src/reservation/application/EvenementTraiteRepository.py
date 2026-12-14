from datetime import datetime
from typing import Protocol


class EvenementTraiteRepository(Protocol):
    async def est_traite(self, id_evenement: str) -> bool: ...

    async def marquer_traite(self, id_evenement: str, instant: datetime) -> None: ...
