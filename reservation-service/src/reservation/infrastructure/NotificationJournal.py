import logging

from reservation.application.NotificationPort import NotificationPort
from reservation.application.ReservationConfirmee import ReservationConfirmee
from reservation.application.ReservationSupprimee import ReservationSupprimee

logger = logging.getLogger("reservation.worker.notification")


class NotificationJournal(NotificationPort):
    async def notifier(
        self, evenement: ReservationConfirmee | ReservationSupprimee
    ) -> None:
        logger.info(
            "Notification envoyée pour %s %s (événement %s)",
            type(evenement).__name__,
            evenement.id_reservation,
            evenement.id_evenement,
        )
