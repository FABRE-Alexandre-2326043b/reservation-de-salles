"""Adapter HTTP entrant : il traduit HTTP <-> cas d'usage, rien de plus.
Les cas d'usage lui seront passés en paramètre par la composition root (main.py)."""

import logging
import os
from pathlib import Path
from collections.abc import Callable

import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError

from reservation.application.ReservationConfirmee import (
    PublicateurEvenementsReservations,
)
from reservation.infrastructure.CachedReservationRepository import CacheReservations
from reservation.infrastructure.http.limiteur import LimiteurHttp
from reservation.infrastructure.http.limiteur_memoire import LimiteurMemoire
from reservation.infrastructure.http.HTTPAdapter import CasUsageHttp, ajouter_routes
from reservation.infrastructure.http.gestion_erreurs import (
    enregistrer_gestionnaire_erreurs,
)
from reservation.infrastructure.security.VerificateurJwt import VerificateurJwt

logger = logging.getLogger(__name__)
CONTRAT = Path(__file__).parents[4] / "openapi.yaml"
LIMITE_API = int(os.getenv("RESERVATION_API_RATE_LIMIT", "100"))
if LIMITE_API < 1:
    raise ValueError("RESERVATION_API_RATE_LIMIT doit être positif.")
FENETRE_API_SECONDES = 60
ROUTES_EXEMPTES = {
    "/sante",
    "/openapi.json",
    "/docs",
    "/docs/oauth2-redirect",
    "/redoc",
}


def construire_app(
    cycle_de_vie=None,
    cas_usage: CasUsageHttp | None = None,
    cas_usage_factory: (
        Callable[
            [object, PublicateurEvenementsReservations, CacheReservations | None],
            CasUsageHttp,
        ]
        | None
    ) = None,
    verificateur_jwt: VerificateurJwt | None = None,
    limiteur: LimiteurHttp | None = None,
) -> FastAPI:
    app = FastAPI(lifespan=cycle_de_vie)
    app.state.limiteur_http = limiteur or LimiteurMemoire()
    enregistrer_gestionnaire_erreurs(app)
    # Design-first : on sert le contrat écrit à la main, pas celui que FastAPI génère.
    contrat = yaml.safe_load(CONTRAT.read_text(encoding="utf-8"))
    app.openapi = lambda: contrat  # type: ignore[method-assign]

    @app.middleware("http")
    async def limiter_api(request: Request, call_next):
        chemin = request.url.path
        if chemin in ROUTES_EXEMPTES or chemin.startswith("/docs/"):
            return await call_next(request)

        adresse = request.client.host if request.client else "inconnue"
        try:
            decision = await request.app.state.limiteur_http.verifier_et_consumer(
                f"reservation:api:{adresse}",
                LIMITE_API,
                FENETRE_API_SECONDES,
            )
        except RedisError as erreur:
            logger.exception("limiteur Redis indisponible", exc_info=erreur)
            return JSONResponse(
                status_code=503,
                content={
                    "type": "urn:reservation:problem:limiteur-indisponible",
                    "title": "Service temporairement indisponible",
                    "status": 503,
                    "instance": chemin,
                    "detail": "Le limiteur de requêtes est indisponible.",
                    "code": "limiteur-indisponible",
                },
                media_type="application/problem+json",
            )

        if decision.autorisee:
            reponse = await call_next(request)
        else:
            reponse = JSONResponse(
                status_code=429,
                content={
                    "type": "urn:reservation:problem:limite-requetes",
                    "title": "Trop de requêtes",
                    "status": 429,
                    "instance": chemin,
                    "detail": "La limite de requêtes par adresse IP est atteinte.",
                    "code": "limite-requetes",
                },
                headers={"Retry-After": str(decision.delai_reessai)},
                media_type="application/problem+json",
            )

        reponse.headers["RateLimit-Limit"] = str(decision.limite)
        reponse.headers["RateLimit-Remaining"] = str(decision.restantes)
        return reponse

    if cas_usage is not None or cas_usage_factory is not None:
        ajouter_routes(app, cas_usage, cas_usage_factory, verificateur_jwt)

    @app.get("/sante")
    async def sante():
        return {"statut": "ok"}

    return app
