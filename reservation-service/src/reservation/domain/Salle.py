from .RequeteInvalide import RequeteInvalide
from .CreneauIndisponible import CreneauIndisponible
from .Reservation import Reservation

class Salle:
    def __init__(self, salle_id: str, nom: str, capacite: int, reservations: list[Reservation] = None):
        self.salle_id = salle_id
        self.nom = nom
        self.capacite = capacite
        self.reservations = reservations if reservations is not None else []

    def __repr__(self):
        return f"<Salle(salle_id={self.salle_id}, nom={self.nom}, capacite={self.capacite})>"

    def __eq__(self, other):
        if not isinstance(other, Salle):
            return False
        return self.salle_id == other.salle_id

    def add_reservation(self, reservation_id, user_id, start_date, end_date):
        reservation = Reservation(reservation_id, user_id, self, start_date, end_date)
        if reservation in self.reservations:
            return

        for existing_reservation in self.reservations:
            if reservation.overlaps(existing_reservation):
                raise CreneauIndisponible("Reservation overlaps with an existing reservation")
        self.reservations.append(reservation)
        return reservation

    def remove_reservation(self, reservation: 'Reservation'):
        if reservation in self.reservations:
            self.reservations.remove(reservation)
        else:
            raise RequeteInvalide("Reservation not found in the planning")