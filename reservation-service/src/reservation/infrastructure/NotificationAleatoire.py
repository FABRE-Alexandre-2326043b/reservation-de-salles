import random

from reservation.application.NotificationPort import NotificationPort
from reservation.application.ReservationConfirmee import ReservationConfirmee
from reservation.application.ReservationSupprimee import ReservationSupprimee


class NotificationAleatoire(NotificationPort):
    def __init__(
        self,
        delegate: NotificationPort,
        taux_echec: float,
        tirage=random.random,
    ) -> None:
        if not 0 <= taux_echec <= 1:
            raise ValueError("NOTIFICATION_FAILURE_RATE doit être compris entre 0 et 1.")
        self.delegate = delegate
        self.taux_echec = taux_echec
        self.tirage = tirage

    async def notifier(
        self, evenement: ReservationConfirmee | ReservationSupprimee
    ) -> None:
        if self.tirage() < self.taux_echec:
            raise RuntimeError(
                f"Échec simulé de notification pour l'événement {evenement.id_evenement}"
            )
        await self.delegate.notifier(evenement)
