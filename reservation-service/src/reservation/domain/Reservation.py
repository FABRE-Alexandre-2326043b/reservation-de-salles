from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .Salle import Salle

class Reservation:
    def __init__(self, reservation_id: str, user_id: str, room: 'Salle', start_date: str, end_date: str):
        self.reservation_id = reservation_id
        self.user_id = user_id
        self.room = room
        self.start_date = start_date
        self.end_date = end_date

    def __repr__(self):
        return f"<Reservation(reservation_id={self.reservation_id}, user_id={self.user_id}, room_id={self.room.salle_id}, start_date={self.start_date}, end_date={self.end_date})>"

    def __eq__(self, other):
        if not isinstance(other, Reservation):
            return False
        return self.reservation_id == other.reservation_id

    def overlaps(self, other: 'Reservation') -> bool:
        return self.start_date < other.end_date and self.end_date > other.start_date