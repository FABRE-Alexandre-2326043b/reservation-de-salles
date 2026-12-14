"""Composition root: construit le pool au démarrage et les adapters par requête."""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import uuid4

import asyncpg
from fastapi import FastAPI

from reservation.application.AddReservation import AddReservation
from reservation.application.ConsulterPlanningSalle import ConsulterPlanningSalle
from reservation.application.ConsulterReservation import ConsulterReservation
from reservation.application.ListerSalles import ListerSalles
from reservation.application.RemoveReservation import RemoveReservation
from reservation.domain.Salle import Salle
from reservation.infrastructure.PostgreAdapter import PostgreSQLAdapter
from reservation.infrastructure.MemoryPublisher import MemoryPublisher
from reservation.infrastructure.PostgreSalleAdapter import PostgreSalleAdapter
from reservation.infrastructure.HorlogeSysteme import HorlogeSysteme
from reservation.infrastructure.RabbitMQPublisher import RabbitMQPublisher
from reservation.application.ReservationConfirmee import (
    PublicateurEvenementsReservations,
)
from reservation.infrastructure.http.HTTPAdapter import CasUsageHttp
from reservation.infrastructure.security.VerificateurJwt import VerificateurJwt
from .infrastructure.http.app import construire_app

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://app:app@localhost:5432/reservation"
)
AUTH_JWKS_URL = os.getenv(
    "AUTH_JWKS_URL", "http://localhost:3001/.well-known/jwks.json"
)
AUTH_ISSUER = os.getenv("AUTH_ISSUER", "http://localhost:3001")
AUTH_AUDIENCE = os.getenv("AUTH_AUDIENCE", "reservation-service")
AMQP_URL = os.getenv("AMQP_URL", "amqp://guest:guest@localhost:5672/")
HORLOGE = HorlogeSysteme()


class GenerateurUUID:
    def nouveau(self) -> str:
        return str(uuid4())


def creer_cas_usage(
    connection: asyncpg.Connection,
    publicateur: PublicateurEvenementsReservations,
) -> CasUsageHttp:
    reservations = PostgreSQLAdapter(connection)
    depot_salles = PostgreSalleAdapter(connection)
    ids = GenerateurUUID()
    ajout = AddReservation(reservations, depot_salles, ids, publicateur)
    retrait = RemoveReservation(reservations, depot_salles, publicateur)
    return CasUsageHttp(
        lister_salles=ListerSalles(depot_salles),
        consulter_planning=ConsulterPlanningSalle(depot_salles),
        add_reservation=ajout,
        consulter_reservation=ConsulterReservation(reservations),
        remove_reservation=retrait,
        horloge=HORLOGE,
    )


def creer_cas_usage_memoire(salles: list[Salle] | None = None) -> CasUsageHttp:
    from reservation.infrastructure.MemoryAdapter import MemoryAdapter
    from reservation.infrastructure.MemorySalleAdapter import MemorySalleAdapter

    reservations = MemoryAdapter()
    depot_salles = MemorySalleAdapter(salles)
    ids = GenerateurUUID()
    publicateur = MemoryPublisher()
    return CasUsageHttp(
        lister_salles=ListerSalles(depot_salles),
        consulter_planning=ConsulterPlanningSalle(depot_salles),
        add_reservation=AddReservation(
            reservations, depot_salles, ids, publicateur
        ),
        consulter_reservation=ConsulterReservation(reservations),
        remove_reservation=RemoveReservation(
            reservations, depot_salles, publicateur
        ),
        horloge=HORLOGE,
    )


@asynccontextmanager
async def cycle_de_vie(app: FastAPI) -> AsyncGenerator[None, None]:
    pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=10)
    app.state.database_pool = pool
    try:
        publicateur = await RabbitMQPublisher.connecter(AMQP_URL)
    except Exception:
        await pool.close()
        raise

    app.state.event_publisher = publicateur
    try:
        yield
    finally:
        try:
            await publicateur.fermer()
        finally:
            await pool.close()


app = construire_app(
    cycle_de_vie=cycle_de_vie,
    cas_usage_factory=creer_cas_usage,
    verificateur_jwt=VerificateurJwt(
        AUTH_JWKS_URL, AUTH_ISSUER, AUTH_AUDIENCE
    ),
)
