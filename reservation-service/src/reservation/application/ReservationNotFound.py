class ReservationNotFound(Exception):
    """Exception raised when a reservation is not found."""
    def __init__(self, reservation_id: str):
        self.reservation_id = reservation_id
        super().__init__(f"Reservation with ID {reservation_id} not found.")