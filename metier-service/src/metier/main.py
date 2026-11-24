"""Composition root : le seul endroit qui crée les implémentations concrètes (pool PostgreSQL,
client Redis, adapters) et les injecte dans les cas d'usage, puis dans l'adapter HTTP.
Les ressources asynchrones (pool asyncpg...) s'ouvrent dans le lifespan, pas à l'import."""

from .infrastructure.http.app import construire_app

app = construire_app()
