from .ReservationRepository import ReservationRepository
from .ReservationNotFound import ReservationNotFound
from .SalleRepository import SalleRepository
from .Demandeur import Demandeur
from .ErreursSecurite import AccesInterdit


class RemoveReservation:
    def __init__(
        self,
        reservation_repository: ReservationRepository,
        salle_repository: SalleRepository,
    ):
        self.reservation_repository = reservation_repository
        self.salle_repository = salle_repository

    async def execute(self, reservation_id: str, demandeur: Demandeur):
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
        return True

    @staticmethod
    def _verifier_droit(user_id: str, demandeur: Demandeur) -> None:
        if demandeur.role != "admin" and user_id != demandeur.identifiant:
            raise AccesInterdit()
