from reservation.domain import Salle
from .ReservationRepository import ReservationRepository
from .ports import GenerateurId

class AddReservation:
    def __init__(self, reservation_repository: ReservationRepository, ids: GenerateurId):
        self.reservation_repository = reservation_repository
        self.ids = ids

    async def execute(self, user_id: str, room: Salle, start_date: str, end_date: str):
        reservation = room.add_reservation(self.ids.nouveau(), user_id, start_date, end_date)
        
        # Save the new reservation
        await self.reservation_repository.save(reservation)
        return reservation