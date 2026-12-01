from datetime import date, datetime, time, timedelta

from .SalleRepository import SalleRepository


class ConsulterPlanningSalle:
    def __init__(self, salle_repository: SalleRepository):
        self.salle_repository = salle_repository

    async def execute(self, salle_id: str, date_planning: str):
        salle = await self.salle_repository.find_by_id(salle_id)
        jour = date.fromisoformat(date_planning)
        reservations = []

        for reservation in salle.reservations:
            debut = datetime.fromisoformat(reservation.start_date.replace("Z", "+00:00"))
            fin = datetime.fromisoformat(reservation.end_date.replace("Z", "+00:00"))
            debut_jour = datetime.combine(jour, time.min, tzinfo=debut.tzinfo)
            fin_jour = debut_jour + timedelta(days=1)
            if debut < fin_jour and fin > debut_jour:
                reservations.append(reservation)

        return reservations
