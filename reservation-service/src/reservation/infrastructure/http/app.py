"""Adapter HTTP entrant : il traduit HTTP <-> cas d'usage, rien de plus.
Les cas d'usage lui seront passés en paramètre par la composition root (main.py)."""

from pathlib import Path
from collections.abc import Callable

import yaml
from fastapi import FastAPI

from reservation.application.ReservationConfirmee import (
    PublicateurEvenementsReservations,
)
from reservation.infrastructure.http.HTTPAdapter import CasUsageHttp, ajouter_routes
from reservation.infrastructure.http.gestion_erreurs import (
    enregistrer_gestionnaire_erreurs,
)
from reservation.infrastructure.security.VerificateurJwt import VerificateurJwt

CONTRAT = Path(__file__).parents[4] / "openapi.yaml"


def construire_app(
    cycle_de_vie=None,
    cas_usage: CasUsageHttp | None = None,
    cas_usage_factory: (
        Callable[[object, PublicateurEvenementsReservations], CasUsageHttp] | None
    ) = None,
    verificateur_jwt: VerificateurJwt | None = None,
) -> FastAPI:
    app = FastAPI(lifespan=cycle_de_vie)
    enregistrer_gestionnaire_erreurs(app)
    # Design-first : on sert le contrat écrit à la main, pas celui que FastAPI génère.
    contrat = yaml.safe_load(CONTRAT.read_text(encoding="utf-8"))
    app.openapi = lambda: contrat  # type: ignore[method-assign]

    if cas_usage is not None or cas_usage_factory is not None:
        ajouter_routes(app, cas_usage, cas_usage_factory, verificateur_jwt)

    @app.get("/sante")
    async def sante():
        return {"statut": "ok"}

    return app
