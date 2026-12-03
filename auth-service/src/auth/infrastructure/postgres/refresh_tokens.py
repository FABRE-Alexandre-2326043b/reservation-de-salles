from datetime import datetime

from ...application.ports import EtatRotationRefreshToken
from ...domain.jeton_rafraichissement import JetonRafraichissement
from .base import BasePostgres


def _jeton_depuis_ligne(ligne) -> JetonRafraichissement:
    return JetonRafraichissement(
        id=str(ligne["id"]),
        famille_id=str(ligne["famille_id"]),
        utilisateur_id=str(ligne["utilisateur_id"]),
        empreinte=ligne["empreinte"].strip(),
        expire_le=ligne["expire_le"],
        utilise_le=ligne["utilise_le"],
        revoque_le=ligne["revoque_le"],
    )


class RefreshTokenRepositoryPostgres:
    def __init__(self, base: BasePostgres) -> None:
        self.base = base

    async def enregistrer(self, jeton: JetonRafraichissement) -> None:
        await self.base.pool.execute(
            """
            INSERT INTO refresh_tokens (
                id, famille_id, utilisateur_id, empreinte, expire_le
            )
            VALUES ($1::uuid, $2::uuid, $3::uuid, $4, $5)
            """,
            jeton.id,
            jeton.famille_id,
            jeton.utilisateur_id,
            jeton.empreinte,
            jeton.expire_le,
        )

    async def par_empreinte(
        self, empreinte: str
    ) -> JetonRafraichissement | None:
        ligne = await self.base.pool.fetchrow(
            """
            SELECT id, famille_id, utilisateur_id, empreinte, expire_le,
                   utilise_le, revoque_le
            FROM refresh_tokens
            WHERE empreinte = $1
            """,
            empreinte,
        )
        return _jeton_depuis_ligne(ligne) if ligne else None

    async def tourner(
        self,
        empreinte: str,
        successeur: JetonRafraichissement,
        maintenant: datetime,
    ) -> EtatRotationRefreshToken:
        async with self.base.pool.acquire() as connexion:
            async with connexion.transaction():
                ligne_famille = await connexion.fetchrow(
                    "SELECT famille_id FROM refresh_tokens WHERE empreinte = $1",
                    empreinte,
                )
                if ligne_famille is None:
                    return EtatRotationRefreshToken.INCONNU

                famille_id = str(ligne_famille["famille_id"])
                await connexion.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                    famille_id,
                )
                ligne = await connexion.fetchrow(
                    """
                    SELECT id, famille_id, utilisateur_id, empreinte, expire_le,
                           utilise_le, revoque_le
                    FROM refresh_tokens
                    WHERE empreinte = $1
                    FOR UPDATE
                    """,
                    empreinte,
                )
                jeton = _jeton_depuis_ligne(ligne)
                if jeton.revoque_le is not None:
                    return EtatRotationRefreshToken.REVOQUE
                if jeton.utilise_le is not None:
                    await connexion.execute(
                        """
                        UPDATE refresh_tokens
                        SET revoque_le = $1
                        WHERE famille_id = $2::uuid AND revoque_le IS NULL
                        """,
                        maintenant,
                        famille_id,
                    )
                    return EtatRotationRefreshToken.REUTILISE
                if jeton.expire_le <= maintenant:
                    return EtatRotationRefreshToken.EXPIRE
                if (
                    successeur.famille_id != jeton.famille_id
                    or successeur.utilisateur_id != jeton.utilisateur_id
                ):
                    raise ValueError("Le successeur doit rester dans la même famille.")

                marque = await connexion.fetchrow(
                    """
                    UPDATE refresh_tokens
                    SET utilise_le = $1
                    WHERE id = $2::uuid AND utilise_le IS NULL
                          AND revoque_le IS NULL AND expire_le > $1
                    RETURNING id
                    """,
                    maintenant,
                    jeton.id,
                )
                if marque is None:
                    return EtatRotationRefreshToken.REVOQUE
                await connexion.execute(
                    """
                    INSERT INTO refresh_tokens (
                        id, famille_id, utilisateur_id, empreinte, expire_le
                    )
                    VALUES ($1::uuid, $2::uuid, $3::uuid, $4, $5)
                    """,
                    successeur.id,
                    successeur.famille_id,
                    successeur.utilisateur_id,
                    successeur.empreinte,
                    successeur.expire_le,
                )
                return EtatRotationRefreshToken.ROTATION_EFFECTUEE

    async def revoquer_famille(
        self, empreinte: str, maintenant: datetime
    ) -> None:
        async with self.base.pool.acquire() as connexion:
            async with connexion.transaction():
                ligne = await connexion.fetchrow(
                    "SELECT famille_id FROM refresh_tokens WHERE empreinte = $1",
                    empreinte,
                )
                if ligne is None:
                    return

                famille_id = str(ligne["famille_id"])
                await connexion.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                    famille_id,
                )
                await connexion.execute(
                    """
                    UPDATE refresh_tokens
                    SET revoque_le = $1
                    WHERE famille_id = $2::uuid AND revoque_le IS NULL
                    """,
                    maintenant,
                    famille_id,
                )
