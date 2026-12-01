from typing import TYPE_CHECKING
from datetime import datetime, timezone

if TYPE_CHECKING:
    from .Salle import Salle

class Reservation:
    def __init__(
        self,
        reservation_id: str,
        user_id: str,
        room: 'Salle',
        start_date: str,
        end_date: str,
        created_at: str | None = None,
    ):
        self.reservation_id = reservation_id
        self.user_id = user_id
        self.room = room
        self.start_date = start_date
        self.end_date = end_date
        self.created_at = created_at or datetime.now(timezone.utc).isoformat()

    def __repr__(self):
        return f"<Reservation(reservation_id={self.reservation_id}, user_id={self.user_id}, room_id={self.room.salle_id}, start_date={self.start_date}, end_date={self.end_date})>"

    def __eq__(self, other):
        if not isinstance(other, Reservation):
            return False
        return self.reservation_id == other.reservation_id

    def overlaps(self, other: 'Reservation') -> bool:
        debut = datetime.fromisoformat(self.start_date.replace("Z", "+00:00"))
        fin = datetime.fromisoformat(self.end_date.replace("Z", "+00:00"))
        autre_debut = datetime.fromisoformat(other.start_date.replace("Z", "+00:00"))
        autre_fin = datetime.fromisoformat(other.end_date.replace("Z", "+00:00"))
        return debut < autre_fin and fin > autre_debut