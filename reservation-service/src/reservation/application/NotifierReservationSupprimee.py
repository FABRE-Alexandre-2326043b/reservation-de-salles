from datetime import datetime

from .EvenementTraiteRepository import EvenementTraiteRepository
from .NotificationPort import NotificationPort
from .ReservationSupprimee import ReservationSupprimee


class NotifierReservationSupprimee:
    def __init__(
        self,
        notification: NotificationPort,
        evenements_traites: EvenementTraiteRepository,
    ) -> None:
        self.notification = notification
        self.evenements_traites = evenements_traites

    async def executer(
        self, evenement: ReservationSupprimee, instant: datetime
    ) -> None:
        if await self.evenements_traites.est_traite(evenement.id_evenement):
            return

        await self.notification.notifier(evenement)
        await self.evenements_traites.marquer_traite(
            evenement.id_evenement, instant
        )
