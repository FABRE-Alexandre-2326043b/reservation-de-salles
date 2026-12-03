import asyncio
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import asyncpg
import pytest

from auth.application.ports import EtatRotationRefreshToken
from auth.domain.jeton_rafraichissement import JetonRafraichissement
from auth.infrastructure.postgres.refresh_tokens import RefreshTokenRepositoryPostgres

DATABASE_URL = os.getenv("AUTH_TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Définir AUTH_TEST_DATABASE_URL pour les tests PostgreSQL d'intégration.",
)


async def test_deux_rotations_postgres_concurrentes_n_en_acceptent_qu_une():
    assert DATABASE_URL is not None
    schema = f"test_refresh_{uuid4().hex}"
    administrateur = await asyncpg.connect(DATABASE_URL)
    pool = None
    try:
        await administrateur.execute(f'CREATE SCHEMA "{schema}"')
        pool = await asyncpg.create_pool(
            DATABASE_URL,
            server_settings={"search_path": schema},
        )
        async with pool.acquire() as connexion:
            await connexion.execute(
                """
                CREATE TABLE utilisateurs (
                    id UUID PRIMARY KEY,
                    email VARCHAR(254) NOT NULL UNIQUE,
                    hash_mot_de_passe VARCHAR(200) NOT NULL,
                    role VARCHAR(20) NOT NULL
                )
                """
            )
            await connexion.execute(
                """
                CREATE TABLE refresh_tokens (
                    empreinte CHAR(64) PRIMARY KEY,
                    utilisateur_id UUID NOT NULL
                        REFERENCES utilisateurs (id) ON DELETE CASCADE,
                    cree_le TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            legacy_user_id = str(uuid4())
            await connexion.execute(
                """
                INSERT INTO utilisateurs (id, email, hash_mot_de_passe, role)
                VALUES ($1::uuid, $2, $3, $4)
                """,
                legacy_user_id,
                f"{uuid4().hex}@legacy.test",
                "hash",
                "membre",
            )
            await connexion.execute(
                """
                INSERT INTO refresh_tokens (empreinte, utilisateur_id)
                VALUES ($1, $2::uuid)
                """,
                "b" * 64,
                legacy_user_id,
            )
            schema_sql = Path(__file__).parents[2] / "db" / "schema.sql"
            await connexion.execute(schema_sql.read_text(encoding="utf-8"))
            legacy_row = await connexion.fetchrow(
                """
                SELECT id, famille_id, expire_le
                FROM refresh_tokens
                WHERE empreinte = $1
                """,
                "b" * 64,
            )
        assert legacy_row is not None
        assert legacy_row["id"] is not None
        assert legacy_row["famille_id"] is not None
        assert legacy_row["expire_le"] is not None

        depot = RefreshTokenRepositoryPostgres(SimpleNamespace(pool=pool))
        maintenant = datetime(2026, 12, 3, 12, tzinfo=UTC)
        utilisateur_id = str(uuid4())
        famille_id = str(uuid4())
        empreinte = "a" * 64
        async with pool.acquire() as connexion:
            await connexion.execute(
                """
                INSERT INTO utilisateurs (id, email, hash_mot_de_passe, role)
                VALUES ($1::uuid, $2, $3, $4)
                """,
                utilisateur_id,
                f"{uuid4().hex}@example.test",
                "hash",
                "membre",
            )
        await depot.enregistrer(
            JetonRafraichissement(
                id=str(uuid4()),
                famille_id=famille_id,
                utilisateur_id=utilisateur_id,
                empreinte=empreinte,
                expire_le=maintenant + timedelta(days=30),
            )
        )

        async def tourner() -> EtatRotationRefreshToken:
            successeur = JetonRafraichissement(
                id=str(uuid4()),
                famille_id=famille_id,
                utilisateur_id=utilisateur_id,
                empreinte=uuid4().hex * 2,
                expire_le=maintenant + timedelta(days=30),
            )
            return await depot.tourner(empreinte, successeur, maintenant)

        resultats = await asyncio.gather(tourner(), tourner())
        assert resultats.count(EtatRotationRefreshToken.ROTATION_EFFECTUEE) == 1
        assert resultats.count(EtatRotationRefreshToken.REUTILISE) == 1

        async with pool.acquire() as connexion:
            lignes = await connexion.fetch(
                """
                SELECT utilise_le, revoque_le
                FROM refresh_tokens
                WHERE famille_id = $1::uuid
                """,
                famille_id,
            )
        assert len(lignes) == 2
        assert sum(ligne["utilise_le"] is not None for ligne in lignes) == 1
        assert all(ligne["revoque_le"] is not None for ligne in lignes)
    finally:
        if pool is not None:
            await pool.close()
        await administrateur.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await administrateur.close()
