from contextlib import asynccontextmanager

from reservation.application.SalleRepository import SalleRepository
from reservation.domain.Reservation import Reservation
from reservation.domain.Salle import Salle
from reservation.infrastructure.CachedReservationRepository import (
    CacheAsideReservationRepository,
    InvalidatingSalleRepository,
    InvalidatingReservationRepository,
    cle_cache_reservation,
)
from reservation.infrastructure.MemoryAdapter import MemoryAdapter


class CacheMemoire:
    def __init__(self):
        self.valeurs: dict[str, str] = {}
        self.duree: int | None = None

    async def get(self, name: str) -> bytes | str | None:
        return self.valeurs.get(name)

    async def set(self, name: str, value: str, ex: int) -> bool:
        self.valeurs[name] = value
        self.duree = ex
        return True

    async def delete(self, *names: str) -> int:
        supprimees = 0
        for name in names:
            supprimees += self.valeurs.pop(name, None) is not None
        return supprimees


class RepositoryComptant(MemoryAdapter):
    def __init__(self):
        super().__init__()
        self.lectures = 0

    async def find_reservation_by_id(self, reservation_id: str) -> Reservation:
        self.lectures += 1
        return await super().find_reservation_by_id(reservation_id)


def reservation(user_id: str, debut: str) -> Reservation:
    salle = Salle("salle-1", "Salle Turing", 8)
    return Reservation(
        "reservation-1",
        user_id,
        salle,
        debut,
        "2026-11-26T11:00:00+01:00",
        "2026-11-25T09:00:00+01:00",
    )


def repository_avec_cache(base, cache):
    cache_lecture = CacheAsideReservationRepository(base, cache)
    return InvalidatingReservationRepository(cache_lecture, cache)


class SalleMemoire(SalleRepository):
    def __init__(self, salle: Salle):
        self.salle = salle

    async def find_all(self) -> list[Salle]:
        return [self.salle]

    async def find_by_id(self, salle_id: str) -> Salle:
        return self.salle

    @asynccontextmanager
    async def lock_for_update(self, salle_id: str):
        yield self.salle


async def test_la_seconde_lecture_utilise_le_cache_avec_un_ttl_borne():
    base = RepositoryComptant()
    cache = CacheMemoire()
    valeur = reservation("membre-1", "2026-11-26T10:00:00+01:00")
    await base.save(valeur)
    repository = repository_avec_cache(base, cache)

    premiere = await repository.find_reservation_by_id(valeur.reservation_id)
    seconde = await repository.find_reservation_by_id(valeur.reservation_id)

    assert base.lectures == 1
    assert seconde.user_id == premiere.user_id
    assert cache.duree == 30


async def test_une_ecriture_invalide_le_cache_et_la_lecture_renvoie_la_nouvelle_valeur():
    base = RepositoryComptant()
    cache = CacheMemoire()
    ancienne = reservation("membre-1", "2026-11-26T10:00:00+01:00")
    await base.save(ancienne)
    repository = repository_avec_cache(base, cache)
    await repository.find_reservation_by_id(ancienne.reservation_id)

    await repository.remove_reservation(ancienne)
    nouvelle = reservation("membre-2", "2026-11-26T10:30:00+01:00")
    await repository.save(nouvelle)
    relue = await repository.find_reservation_by_id(nouvelle.reservation_id)

    assert relue.user_id == "membre-2"
    assert relue.start_date == "2026-11-26T10:30:00+01:00"
    assert base.lectures == 2


async def test_le_cache_est_aussi_invalide_apres_commit_de_la_modification():
    salle = Salle("salle-1", "Salle Turing", 8)
    cache = CacheMemoire()
    reservation_id = "reservation-1"
    cache.valeurs[cle_cache_reservation(reservation_id)] = "ancienne-valeur"
    repository = InvalidatingSalleRepository(SalleMemoire(salle), cache)

    async with repository.lock_for_update(salle.salle_id) as salle_verrouillee:
        salle_verrouillee.reservations.append(
            reservation("membre-1", "2026-11-26T10:00:00+01:00")
        )
        assert cle_cache_reservation(reservation_id) in cache.valeurs

    assert cle_cache_reservation(reservation_id) not in cache.valeurs
