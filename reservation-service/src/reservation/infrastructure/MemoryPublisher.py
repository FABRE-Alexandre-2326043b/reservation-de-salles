from reservation.application.ReservationConfirmee import (
    PublicateurEvenementsReservations,
    ReservationConfirmee,
)
from reservation.application.ReservationSupprimee import ReservationSupprimee

class MemoryPublisher(PublicateurEvenementsReservations):
    def __init__(self):
        self.events: list[ReservationConfirmee | ReservationSupprimee] = []

    async def publier(
        self, evenement: ReservationConfirmee | ReservationSupprimee
    ) -> None:
        self.events.append(evenement)