from datetime import datetime

from .ReservationRepository import ReservationRepository
from .ReservationNotFound import ReservationNotFound
from .SalleRepository import SalleRepository
from .Demandeur import Demandeur
from .ErreursSecurite import AccesInterdit
from .ReservationConfirmee import PublicateurEvenementsReservations
from .ReservationSupprimee import ReservationSupprimee


class RemoveReservation:
    def __init__(
        self,
        reservation_repository: ReservationRepository,
        salle_repository: SalleRepository,
        publicateur: PublicateurEvenementsReservations,
    ):
        self.reservation_repository = reservation_repository
        self.salle_repository = salle_repository
        self.publicateur = publicateur

    async def execute(
        self, reservation_id: str, demandeur: Demandeur, instant: datetime
    ):
        reservation = await self.reservation_repository.find_reservation_by_id(
            reservation_id
        )
        self._verifier_droit(reservation.user_id, demandeur)

        async with self.salle_repository.lock_for_update(
            reservation.room.salle_id
        ) as room:
            reservation_to_remove = (
                await self.reservation_repository.find_reservation_by_id(
                    reservation_id
                )
            )

            if not reservation_to_remove:
                raise ReservationNotFound(reservation_id)

            self._verifier_droit(reservation_to_remove.user_id, demandeur)
            if not room.remove_reservation(reservation_to_remove):
                raise ReservationNotFound(reservation_id)
            await self.reservation_repository.remove_reservation(
                reservation_to_remove
            )

        evenement = ReservationSupprimee.creer(
            instant=instant,
            id_reservation=reservation_to_remove.reservation_id,
            id_utilisateur=reservation_to_remove.user_id,
            id_salle=reservation_to_remove.room.salle_id,
            nom_salle=reservation_to_remove.room.nom,
            date_debut=reservation_to_remove.start_date,
            date_fin=reservation_to_remove.end_date,
        )
        await self.publicateur.publier(evenement)
        return True

    @staticmethod
    def _verifier_droit(user_id: str, demandeur: Demandeur) -> None:
        if demandeur.role != "admin" and user_id != demandeur.identifiant:
            raise AccesInterdit()
