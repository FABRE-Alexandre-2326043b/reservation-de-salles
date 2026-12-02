from reservation.application.ReservationRepository import ReservationRepository
from reservation.domain.Reservation import Reservation
from reservation.application.ReservationNotFound import ReservationNotFound
from reservation.application.ReservationAlreadyExists import ReservationAlreadyExists


class MemoryAdapter(ReservationRepository):
    def __init__(self):
        self.reservations = {}

    async def save(self, reservation: Reservation):
        if reservation.reservation_id in self.reservations:
            raise ReservationAlreadyExists(reservation.reservation_id)
        self.reservations[reservation.reservation_id] = reservation

    async def remove_reservation(self, reservation: Reservation):
        if reservation.reservation_id in self.reservations:
            del self.reservations[reservation.reservation_id]
        else:
            raise ReservationNotFound(reservation.reservation_id)

    async def find_reservation_by_id(self, reservation_id: str) -> Reservation:
        if reservation_id in self.reservations:
            return self.reservations[reservation_id]
        else:
            raise ReservationNotFound(reservation_id)