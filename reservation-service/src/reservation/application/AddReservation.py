from datetime import datetime

from reservation.domain.Creneau import Creneau
from .Demandeur import Demandeur
from .ErreursSecurite import AccesInterdit
from .RequeteInvalide import RequeteInvalide
from .ReservationAlreadyExists import ReservationAlreadyExists

from .ReservationRepository import ReservationRepository
from .ReservationConfirmee import (
    PublicateurEvenementsReservations,
    ReservationConfirmee,
)
from .SalleRepository import SalleRepository
from .ports import GenerateurId


class AddReservation:
    def __init__(
        self,
        reservation_repository: ReservationRepository,
        salle_repository: SalleRepository,
        ids: GenerateurId,
        publicateur: PublicateurEvenementsReservations,
    ):
        self.reservation_repository = reservation_repository
        self.salle_repository = salle_repository
        self.ids = ids
        self.publicateur = publicateur

    async def execute(
        self,
        salle_id: str,
        user_id: str,
        start_date: str,
        end_date: str,
        demandeur: Demandeur,
        instant: datetime,
    ):
        if demandeur.role != "admin" and user_id != demandeur.identifiant:
            raise AccesInterdit()

        valeurs = []
        for champ, valeur in (
            ("creneau.debut", start_date),
            ("creneau.fin", end_date),
        ):
            if not isinstance(valeur, str):
                raise RequeteInvalide(
                    "La date doit respecter le format ISO 8601.",
                    [{"champ": champ, "message": "Une date sous forme de texte est requise."}],
                )
            try:
                date_heure = datetime.fromisoformat(valeur.replace("Z", "+00:00"))
            except (ValueError, TypeError) as erreur:
                raise RequeteInvalide(
                    "La date doit respecter le format ISO 8601.",
                    [{"champ": champ, "message": "Date ou heure invalide."}],
                ) from erreur
            if date_heure.utcoffset() is None:
                raise RequeteInvalide(
                    "Les dates doivent inclure un fuseau horaire.",
                    [{"champ": champ, "message": "Un fuseau horaire est requis."}],
                )
            valeurs.append(date_heure)

        debut, fin = valeurs
        Creneau(debut, fin)

        async with self.salle_repository.lock_for_update(salle_id) as room:
            reservation_id = self.ids.nouveau()
            reservation = room.add_reservation(
                reservation_id, user_id, start_date, end_date
            )
            if reservation is None:
                raise ReservationAlreadyExists(reservation_id)
            await self.reservation_repository.save(reservation)

        evenement = ReservationConfirmee.creer(
            instant=instant,
            id_reservation=reservation.reservation_id,
            id_utilisateur=reservation.user_id,
            id_salle=reservation.room.salle_id,
            nom_salle=reservation.room.nom,
            date_debut=debut.isoformat(),
            date_fin=fin.isoformat(),
        )
        await self.publicateur.publier(evenement)
        return reservation
