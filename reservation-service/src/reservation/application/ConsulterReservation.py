from .ReservationRepository import ReservationRepository
from .Demandeur import Demandeur
from .ErreursSecurite import AccesInterdit


class ConsulterReservation:
    def __init__(self, reservation_repository: ReservationRepository):
        self.reservation_repository = reservation_repository

    async def execute(self, reservation_id: str, demandeur: Demandeur):
        reservation = await self.reservation_repository.find_reservation_by_id(
            reservation_id
        )
        if (
            demandeur.role != "admin"
            and reservation.user_id != demandeur.identifiant
        ):
            raise AccesInterdit()
        return reservation
