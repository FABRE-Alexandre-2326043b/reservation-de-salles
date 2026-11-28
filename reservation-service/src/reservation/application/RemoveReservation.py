from reservation.domain import Salle
from .ReservationRepository import ReservationRepository
from .ReservationNotFound import ReservationNotFound

class RemoveReservation:
    def __init__(self, reservation_repository: ReservationRepository):
        self.reservation_repository = reservation_repository

    async def execute(self, reservation_id: str, room: Salle):
        # Find the reservation to remove
        reservation_to_remove = await self.reservation_repository.find_reservation_by_id(reservation_id)
        
        if not reservation_to_remove:
            raise ReservationNotFound(reservation_id)
        
        # Remove the reservation from the room
        room.remove_reservation(reservation_to_remove)
        
        # Update the repository
        await self.reservation_repository.remove_reservation(reservation_to_remove)
        return True