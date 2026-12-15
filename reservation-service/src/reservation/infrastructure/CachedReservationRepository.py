import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Protocol

from reservation.application.ReservationRepository import ReservationRepository
from reservation.application.SalleRepository import SalleRepository
from reservation.domain.Reservation import Reservation
from reservation.domain.Salle import Salle

CLE_CACHE_RESERVATION = "reservation:detail:{}"
DUREE_CACHE_RESERVATION_SECONDES = 30


class CacheReservations(Protocol):
    async def get(self, name: str) -> bytes | str | None: ...

    async def set(self, name: str, value: str, ex: int) -> object: ...

    async def delete(self, *names: str) -> int: ...


def cle_cache_reservation(reservation_id: str) -> str:
    return CLE_CACHE_RESERVATION.format(reservation_id)


class CacheAsideReservationRepository(ReservationRepository):
    def __init__(
        self,
        repository: ReservationRepository,
        cache: CacheReservations,
        duree_secondes: int = DUREE_CACHE_RESERVATION_SECONDES,
    ):
        if duree_secondes < 1:
            raise ValueError("La durée du cache doit être positive.")
        self._repository = repository
        self._cache = cache
        self._duree_secondes = duree_secondes

    async def find_reservation_by_id(self, reservation_id: str) -> Reservation:
        cle = cle_cache_reservation(reservation_id)
        valeur = await self._cache.get(cle)
        if valeur is not None:
            return self._deserialiser(valeur)

        reservation = await self._repository.find_reservation_by_id(reservation_id)
        await self._cache.set(
            cle,
            self._serialiser(reservation),
            ex=self._duree_secondes,
        )
        return reservation

    async def save(self, reservation: Reservation) -> None:
        await self._repository.save(reservation)

    async def remove_reservation(self, reservation: Reservation) -> None:
        await self._repository.remove_reservation(reservation)

    @staticmethod
    def _serialiser(reservation: Reservation) -> str:
        return json.dumps(
            {
                "reservation_id": reservation.reservation_id,
                "user_id": reservation.user_id,
                "salle_id": reservation.room.salle_id,
                "salle_nom": reservation.room.nom,
                "salle_capacite": reservation.room.capacite,
                "start_date": reservation.start_date,
                "end_date": reservation.end_date,
                "created_at": reservation.created_at,
            },
            separators=(",", ":"),
        )

    @staticmethod
    def _deserialiser(valeur: bytes | str) -> Reservation:
        donnees = json.loads(valeur)
        salle = Salle(
            donnees["salle_id"],
            donnees["salle_nom"],
            donnees["salle_capacite"],
        )
        reservation = Reservation(
            donnees["reservation_id"],
            donnees["user_id"],
            salle,
            donnees["start_date"],
            donnees["end_date"],
            donnees["created_at"],
        )
        salle.reservations.append(reservation)
        return reservation


class InvalidatingReservationRepository(ReservationRepository):
    def __init__(
        self,
        repository: ReservationRepository,
        cache: CacheReservations,
    ):
        self._repository = repository
        self._cache = cache

    async def find_reservation_by_id(self, reservation_id: str) -> Reservation:
        return await self._repository.find_reservation_by_id(reservation_id)

    async def save(self, reservation: Reservation) -> None:
        await self._repository.save(reservation)
        await self._cache.delete(cle_cache_reservation(reservation.reservation_id))

    async def remove_reservation(self, reservation: Reservation) -> None:
        await self._repository.remove_reservation(reservation)
        await self._cache.delete(cle_cache_reservation(reservation.reservation_id))


class InvalidatingSalleRepository(SalleRepository):
    def __init__(
        self,
        repository: SalleRepository,
        cache: CacheReservations,
    ):
        self._repository = repository
        self._cache = cache

    async def find_all(self) -> list[Salle]:
        return await self._repository.find_all()

    async def find_by_id(self, salle_id: str) -> Salle:
        return await self._repository.find_by_id(salle_id)

    @asynccontextmanager
    async def lock_for_update(
        self, salle_id: str
    ) -> AsyncGenerator[Salle, None]:
        async with self._repository.lock_for_update(salle_id) as salle:
            avant = {reservation.reservation_id for reservation in salle.reservations}
            yield salle
            apres = {reservation.reservation_id for reservation in salle.reservations}

        for reservation_id in avant.symmetric_difference(apres):
            await self._cache.delete(cle_cache_reservation(reservation_id))
