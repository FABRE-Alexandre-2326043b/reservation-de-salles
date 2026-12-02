from .ReservationRepository import ReservationRepository
from .ReservationNotFound import ReservationNotFound
from .SalleRepository import SalleRepository


class RemoveReservation:
    def __init__(
        self,
        reservation_repository: ReservationRepository,
        salle_repository: SalleRepository,
    ):
        self.reservation_repository = reservation_repository
        self.salle_repository = salle_repository

    async def execute(self, reservation_id: str):
        reservation = await self.reservation_repository.find_reservation_by_id(
            reservation_id
        )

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

            if not room.remove_reservation(reservation_to_remove):
                raise ReservationNotFound(reservation_id)
            await self.reservation_repository.remove_reservation(
                reservation_to_remove
            )
        return True
