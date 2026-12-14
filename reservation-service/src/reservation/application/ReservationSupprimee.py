from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4


@dataclass(frozen=True)
class ReservationSupprimee:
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
    ) -> "ReservationSupprimee":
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
