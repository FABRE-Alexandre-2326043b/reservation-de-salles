"""Composition root du service d'authentification."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .application.cas_usage import Inscrire
from .infrastructure.crypto.argon2 import HacheurArgon2
from .infrastructure.http.app import CasUsageAuth, construire_app
from .infrastructure.postgres.base import BasePostgres
from .infrastructure.postgres.repositories_postgres import UtilisateurRepositoryPostgres
from .infrastructure.systeme.systeme import GenerateurUuid, RolesParConfiguration

base = BasePostgres(os.environ.get("DATABASE_URL", "postgresql://app:app@localhost:5432/auth"))
utilisateurs = UtilisateurRepositoryPostgres(base)


@asynccontextmanager
async def cycle_de_vie(_: FastAPI):
    await base.ouvrir()
    yield
    await base.fermer()


app = construire_app(
    CasUsageAuth(
        inscrire=Inscrire(utilisateurs, HacheurArgon2(), GenerateurUuid(), RolesParConfiguration(os.environ.get("ROLES_ADMIN", ""))),
    ),
    cycle_de_vie,
)
