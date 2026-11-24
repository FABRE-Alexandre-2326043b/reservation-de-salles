import asyncpg


class BasePostgres:
    """Pool de connexions partagé, ouvert au démarrage du serveur (lifespan)."""

    def __init__(self, dsn: str):
        self.dsn = dsn
        self._pool: asyncpg.Pool | None = None

    async def ouvrir(self) -> None:
        self._pool = await asyncpg.create_pool(self.dsn)

    async def fermer(self) -> None:
        if self._pool:
            await self._pool.close()

    @property
    def pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("BasePostgres non ouverte")
        return self._pool
