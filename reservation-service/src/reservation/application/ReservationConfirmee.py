from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import uuid4

from .ReservationSupprimee import ReservationSupprimee


@dataclass(frozen=True)
class ReservationConfirmee:
    id_evenement: str
    date_evenement: str
    id_reservation: str
    id_utilisateur: str
    id_salle: str
    nom_salle: str
    date_debut: str
    date_fin: str

    @classmethod
    def creer(
        cls,
        instant: datetime,
        id_reservation: str,
        id_utilisateur: str,
        id_salle: str,
        nom_salle: str,
        date_debut: str,
        date_fin: str,
    ) -> "ReservationConfirmee":
        return cls(
            id_evenement=str(uuid4()),
            date_evenement=instant.isoformat(),
            id_reservation=id_reservation,
            id_utilisateur=id_utilisateur,
            id_salle=id_salle,
            nom_salle=nom_salle,
            date_debut=date_debut,
            date_fin=date_fin,
        )


class PublicateurEvenementsReservations(Protocol):
    async def publier(
        self, evenement: ReservationConfirmee | ReservationSupprimee
    ) -> None: ...
