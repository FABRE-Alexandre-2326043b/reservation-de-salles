import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

import asyncpg
import httpx
import pytest

from reservation.application.AddReservation import AddReservation
from reservation.application.Demandeur import Demandeur
from reservation.domain.CreneauIndisponible import CreneauIndisponible
from reservation.infrastructure.PostgreAdapter import PostgreSQLAdapter
from reservation.infrastructure.MemoryPublisher import MemoryPublisher
from reservation.infrastructure.PostgreEvenementTraiteAdapter import (
    PostgreEvenementTraiteAdapter,
)
from reservation.infrastructure.PostgreSalleAdapter import PostgreSalleAdapter
from reservation.infrastructure.http.app import construire_app
from reservation.main import creer_cas_usage
from tests.http.identite_test import creer_jeton_test, creer_verificateur_test
from tests.unit.doublures import HorlogeFixe

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://app:app@localhost:5432/reservation"
)
HORLOGE_FIXE = HorlogeFixe(datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc))


class GenerateurUUID:
    def nouveau(self) -> str:
        return str(uuid4())


@pytest.fixture
async def pool():
    pool = await asyncpg.create_pool(DATABASE_URL)
    try:
        yield pool
    finally:
        await pool.close()


async def creer_salle(pool, salle_id):
    async with pool.acquire() as connection:
        await connection.execute(
            "INSERT INTO salles (id, nom, capacite) VALUES ($1, $2, $3)",
            salle_id,
            "Salle d'intégration",
            8,
        )


async def nettoyer_salle(pool, salle_id):
    async with pool.acquire() as connection:
        await connection.execute(
            "DELETE FROM reservations WHERE salle_id = $1", salle_id
        )
        await connection.execute("DELETE FROM salles WHERE id = $1", salle_id)


def cas_ajout(connection):
    return AddReservation(
        PostgreSQLAdapter(connection),
        PostgreSalleAdapter(connection),
        GenerateurUUID(),
        MemoryPublisher(),
    )


async def test_enregistre_et_relit_un_agregat(pool):
    salle_id = uuid4()
    membre_id = uuid4()
    await creer_salle(pool, salle_id)

    try:
        async with pool.acquire() as connection:
            reservation = await cas_ajout(connection).execute(
                str(salle_id),
                str(membre_id),
                "2026-12-10T10:00:00+01:00",
                "2026-12-10T11:00:00+01:00",
                Demandeur(str(membre_id), "membre"),
                HORLOGE_FIXE.maintenant(),
            )

        async with pool.acquire() as connection:
            salle = await PostgreSalleAdapter(connection).find_by_id(str(salle_id))
            relue = await PostgreSQLAdapter(connection).find_reservation_by_id(
                reservation.reservation_id
            )

        assert salle.salle_id == str(salle_id)
        assert len(salle.reservations) == 1
        assert salle.reservations[0].reservation_id == reservation.reservation_id
        assert relue.room.salle_id == str(salle_id)
        assert relue.user_id == str(membre_id)
        assert datetime.fromisoformat(relue.start_date) == datetime.fromisoformat(
            "2026-12-10T10:00:00+01:00"
        )
        assert datetime.fromisoformat(relue.end_date) == datetime.fromisoformat(
            "2026-12-10T11:00:00+01:00"
        )
    finally:
        await nettoyer_salle(pool, salle_id)


async def test_ecritures_concurrentes_sur_la_meme_salle_sont_serialisees(pool):
    salle_id = uuid4()
    await creer_salle(pool, salle_id)

    async def reserver(membre_id):
        async with pool.acquire() as connection:
            membre_id = str(membre_id)
            return await cas_ajout(connection).execute(
                str(salle_id),
                membre_id,
                "2026-12-10T10:00:00+01:00",
                "2026-12-10T11:00:00+01:00",
                Demandeur(membre_id, "membre"),
                HORLOGE_FIXE.maintenant(),
            )

    try:
        resultats = await asyncio.gather(
            reserver(uuid4()), reserver(uuid4()), return_exceptions=True
        )

        assert sum(not isinstance(resultat, Exception) for resultat in resultats) == 1
        assert sum(
            isinstance(resultat, CreneauIndisponible) for resultat in resultats
        ) == 1

        async with pool.acquire() as connection:
            nombre = await connection.fetchval(
                "SELECT count(*) FROM reservations WHERE salle_id = $1", salle_id
            )
        assert nombre == 1
    finally:
        await nettoyer_salle(pool, salle_id)


async def test_registre_postgres_retourne_les_evenements_deja_traites(pool):
    async with pool.acquire() as connection:
        await connection.execute(
            """
            CREATE TABLE IF NOT EXISTS evenements_traites (
                id_evenement UUID PRIMARY KEY,
                traite_le TIMESTAMPTZ NOT NULL
            )
            """
        )

    registre = PostgreEvenementTraiteAdapter(pool)
    event_id = uuid4()
    instant = HORLOGE_FIXE.maintenant()
    try:
        assert not await registre.est_traite(str(event_id))
        await registre.marquer_traite(str(event_id), instant)
        assert await registre.est_traite(str(event_id))

        await registre.marquer_traite(str(event_id), instant)
        assert await registre.est_traite(str(event_id))
        async with pool.acquire() as connection:
            ligne = await connection.fetchrow(
                "SELECT count(*) AS nombre, traite_le "
                "FROM evenements_traites WHERE id_evenement = $1 "
                "GROUP BY traite_le",
                event_id,
            )
        assert ligne["nombre"] == 1
        assert ligne["traite_le"] == instant
    finally:
        async with pool.acquire() as connection:
            await connection.execute(
                "DELETE FROM evenements_traites WHERE id_evenement = $1",
                event_id,
            )


async def test_composition_root_connecte_http_aux_adapters_postgres(pool):
    salle_id = uuid4()
    membre_id = uuid4()
    await creer_salle(pool, salle_id)

    try:
        @asynccontextmanager
        async def cycle_de_vie_test(app):
            app.state.database_pool = pool
            app.state.event_publisher = MemoryPublisher()
            yield

        test_app = construire_app(
            cycle_de_vie=cycle_de_vie_test,
            cas_usage_factory=creer_cas_usage,
            verificateur_jwt=creer_verificateur_test(),
        )
        async with test_app.router.lifespan_context(test_app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=test_app),
                base_url="http://test",
                headers={"Authorization": f"Bearer {creer_jeton_test()}"},
            ) as client:
                response = await client.post(
                    "/reservations",
                    json={
                        "salleId": str(salle_id),
                        "membreId": str(membre_id),
                        "creneau": {
                            "debut": "2026-12-10T10:00:00+01:00",
                            "fin": "2026-12-10T11:00:00+01:00",
                        },
                    },
                )
                assert response.status_code == 201

                reservation_id = response.json()["id"]
                detail = await client.get(f"/reservations/{reservation_id}")
                assert detail.status_code == 200
                assert detail.json()["salleId"] == str(salle_id)
                assert detail.json()["membreId"] == str(membre_id)
    finally:
        await nettoyer_salle(pool, salle_id)