"""Composition root du service d'authentification."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .application.cas_usage import Inscrire
from .application.connexion import Connexion
from .application.rafraichissement import Deconnecter, RafraichirJetons
from .infrastructure.crypto.argon2 import HacheurArgon2
from .infrastructure.crypto.jetons import (
    EmetteurJetonAccesRS256,
    FabriqueJetonOpaqueAleatoire,
)
from .infrastructure.http.app import CasUsageAuth, construire_app
from .infrastructure.postgres.base import BasePostgres
from .infrastructure.postgres.refresh_tokens import RefreshTokenRepositoryPostgres
from .infrastructure.postgres.repositories_postgres import UtilisateurRepositoryPostgres
from .infrastructure.systeme.systeme import (
    GenerateurUuid,
    HorlogeSysteme,
    RolesParConfiguration,
)

base = BasePostgres(os.environ.get("DATABASE_URL", "postgresql://app:app@localhost:5432/auth"))
utilisateurs = UtilisateurRepositoryPostgres(base)
hacheur = HacheurArgon2()
ids = GenerateurUuid()
horloge = HorlogeSysteme()
fabrique_opaque = FabriqueJetonOpaqueAleatoire()
emetteur_jeton = EmetteurJetonAccesRS256(
    issuer=os.environ.get("JWT_ISSUER", "http://localhost:3001"),
    audience=os.environ.get("JWT_AUDIENCE", "reservation-service"),
)
refresh_tokens = RefreshTokenRepositoryPostgres(base)


@asynccontextmanager
async def cycle_de_vie(_: FastAPI):
    await base.ouvrir()
    yield
    await base.fermer()


app = construire_app(
    CasUsageAuth(
        inscrire=Inscrire(
            utilisateurs,
            hacheur,
            ids,
            RolesParConfiguration(os.environ.get("ROLES_ADMIN", "")),
        ),
        connexion=Connexion(
            utilisateurs,
            hacheur,
            emetteur_jeton,
            fabrique_opaque,
            refresh_tokens,
            ids,
            horloge,
        ),
        rafraichir=RafraichirJetons(
            utilisateurs,
            emetteur_jeton,
            fabrique_opaque,
            refresh_tokens,
            ids,
            horloge,
        ),
        deconnecter=Deconnecter(
            fabrique_opaque,
            refresh_tokens,
            horloge,
        ),
        obtenir_jwks=emetteur_jeton.jwks,
    ),
    cycle_de_vie,
)
