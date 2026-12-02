from .ErreurApplication import ErreurApplication


class ReservationAlreadyExists(ErreurApplication):
    code = "reservation-deja-existante"

    def __init__(self, reservation_id: str):
        self.reservation_id = reservation_id
        super().__init__(f"Reservation with ID {reservation_id} already exists.")
