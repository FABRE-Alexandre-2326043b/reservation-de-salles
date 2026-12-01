from datetime import datetime

from reservation.domain.Creneau import Creneau
from reservation.domain.RequeteInvalide import RequeteInvalide

from .ReservationRepository import ReservationRepository
from .SalleRepository import SalleRepository
from .ports import GenerateurId


class AddReservation:
    def __init__(
        self,
        reservation_repository: ReservationRepository,
        salle_repository: SalleRepository,
        ids: GenerateurId,
    ):
        self.reservation_repository = reservation_repository
        self.salle_repository = salle_repository
        self.ids = ids

    async def execute(
        self, salle_id: str, user_id: str, start_date: str, end_date: str
    ):
        try:
            debut = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
            fin = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
            if debut.utcoffset() is None or fin.utcoffset() is None:
                raise ValueError("timezone required")
            Creneau(debut, fin)
        except (ValueError, TypeError) as erreur:
            raise RequeteInvalide(
                "Les dates doivent être valides et la fin postérieure au début."
            ) from erreur

        async with self.salle_repository.lock_for_update(salle_id) as room:
            reservation = room.add_reservation(
                self.ids.nouveau(), user_id, start_date, end_date
            )
            await self.reservation_repository.save(reservation)
            return reservation
