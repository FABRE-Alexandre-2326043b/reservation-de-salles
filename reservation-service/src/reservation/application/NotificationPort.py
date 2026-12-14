from typing import Protocol

from .ReservationConfirmee import ReservationConfirmee
from .ReservationSupprimee import ReservationSupprimee


class NotificationPort(Protocol):
    async def notifier(
        self, evenement: ReservationConfirmee | ReservationSupprimee
    ) -> None: ...
