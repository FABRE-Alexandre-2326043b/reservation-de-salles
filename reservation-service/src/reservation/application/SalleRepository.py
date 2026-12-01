from abc import ABC, abstractmethod
from typing import AsyncContextManager

from reservation.domain.Salle import Salle


class SalleRepository(ABC):
    @abstractmethod
    async def find_all(self) -> list[Salle]:
        pass

    @abstractmethod
    async def find_by_id(self, salle_id: str) -> Salle:
        pass

    @abstractmethod
    def lock_for_update(self, salle_id: str) -> AsyncContextManager[Salle]:
        """Lock a room aggregate until the context exits."""
        pass
