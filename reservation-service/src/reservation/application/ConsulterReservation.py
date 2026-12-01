from .ReservationRepository import ReservationRepository


class ConsulterReservation:
    def __init__(self, reservation_repository: ReservationRepository):
        self.reservation_repository = reservation_repository

    async def execute(self, reservation_id: str):
        return await self.reservation_repository.find_reservation_by_id(reservation_id)
