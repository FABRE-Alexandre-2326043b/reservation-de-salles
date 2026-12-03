import logging
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from reservation.application.RequeteInvalide import RequeteInvalide
from reservation.application.ReservationAlreadyExists import ReservationAlreadyExists
from reservation.application.ReservationNotFound import ReservationNotFound
from reservation.application.SalleNotFound import SalleNotFound
from reservation.domain.CreneauIndisponible import CreneauIndisponible
from reservation.domain.CreneauInvalide import CreneauInvalide
from reservation.domain.ErreurDomaine import ErreurDomaine
from reservation.application.ErreurApplication import ErreurApplication
from reservation.application.ErreursSecurite import (
    AccesInterdit,
    AuthentificationInvalide,
)
from reservation.infrastructure.security.VerificateurJwt import JwksIndisponible

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DefinitionProbleme:
    code: str
    title: str
    status: int

    @property
    def type(self) -> str:
        return f"urn:reservation:problem:{self.code}"


TABLE_ERREURS = {
    RequestValidationError: DefinitionProbleme(
        "requete-invalide", "Requête invalide", 400
    ),
    RequeteInvalide: DefinitionProbleme(
        RequeteInvalide.code, "Requête invalide", 400
    ),
    CreneauInvalide: DefinitionProbleme(
        CreneauInvalide.code, "Créneau invalide", 422
    ),
    CreneauIndisponible: DefinitionProbleme(
        CreneauIndisponible.code, "Créneau indisponible", 409
    ),
    ReservationAlreadyExists: DefinitionProbleme(
        ReservationAlreadyExists.code, "Réservation déjà existante", 409
    ),
    ReservationNotFound: DefinitionProbleme(
        ReservationNotFound.code, "Réservation introuvable", 404
    ),
    SalleNotFound: DefinitionProbleme(SalleNotFound.code, "Salle introuvable", 404),
    AuthentificationInvalide: DefinitionProbleme(
        AuthentificationInvalide.code, "Authentification requise", 401
    ),
    AccesInterdit: DefinitionProbleme(AccesInterdit.code, "Accès interdit", 403),
    JwksIndisponible: DefinitionProbleme(
        JwksIndisponible.code, "Service d'identité indisponible", 503
    ),
}

TABLE_ERREURS_HTTP = {
    404: DefinitionProbleme("route-introuvable", "Route introuvable", 404),
    405: DefinitionProbleme("methode-non-autorisee", "Méthode non autorisée", 405),
}


def _reponse_probleme(
    request: Request,
    definition: DefinitionProbleme,
    detail: str,
    details: list[dict[str, str]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    contenu: dict[str, Any] = {
        "type": definition.type,
        "title": definition.title,
        "status": definition.status,
        "instance": request.url.path,
        "detail": detail,
        "code": definition.code,
    }
    if details:
        contenu["details"] = details
    return JSONResponse(
        status_code=definition.status,
        content=contenu,
        headers=headers,
        media_type="application/problem+json",
    )


def enregistrer_gestionnaire_erreurs(app: FastAPI) -> None:
    async def validation_requete(
        request: Request, erreur: RequestValidationError
    ) -> JSONResponse:
        details = []
        for erreur_champ in erreur.errors():
            emplacement = erreur_champ["loc"]
            if emplacement and emplacement[0] in {
                "body",
                "path",
                "query",
                "header",
            }:
                emplacement = emplacement[1:]
            details.append(
                {
                    "champ": ".".join(str(partie) for partie in emplacement) or "$",
                    "message": erreur_champ["msg"],
                }
            )
        definition = TABLE_ERREURS[RequestValidationError]
        return _reponse_probleme(
            request,
            definition,
            "Un ou plusieurs champs de la requête sont invalides.",
            details,
        )

    async def erreur_http(
        request: Request, erreur: StarletteHTTPException
    ) -> JSONResponse:
        definition = TABLE_ERREURS_HTTP.get(erreur.status_code)
        if definition is not None:
            detail = (
                "La route demandée est introuvable."
                if erreur.status_code == 404
                else "La méthode HTTP n'est pas autorisée pour cette route."
            )
            return _reponse_probleme(
                request, definition, detail, headers=erreur.headers
            )

        logger.error(
            "Erreur HTTP non prise en charge (%s) sur %s",
            erreur.status_code,
            request.url.path,
        )
        return _reponse_probleme(
            request,
            DefinitionProbleme(
                "erreur-interne", "Erreur interne du serveur", 500
            ),
            "Une erreur interne est survenue.",
        )

    async def erreur_metier(request: Request, erreur: Exception) -> JSONResponse:
        definition = TABLE_ERREURS.get(type(erreur))
        if definition is None:
            logger.exception("Erreur inattendue sur %s", request.url.path)
            return _reponse_probleme(
                request,
                DefinitionProbleme(
                    "erreur-interne", "Erreur interne du serveur", 500
                ),
                "Une erreur interne est survenue.",
            )

        details = getattr(erreur, "details", None)
        headers = (
            {"WWW-Authenticate": "Bearer"}
            if isinstance(erreur, AuthentificationInvalide)
            else None
        )
        return _reponse_probleme(
            request,
            definition,
            str(erreur),
            details=details,
            headers=headers,
        )

    async def erreur_non_traitee(request: Request, erreur: Exception) -> JSONResponse:
        logger.exception(
            "Erreur inattendue sur %s: %r", request.url.path, erreur
        )
        return _reponse_probleme(
            request,
            DefinitionProbleme("erreur-interne", "Erreur interne du serveur", 500),
            "Une erreur interne est survenue.",
        )

    app.add_exception_handler(RequestValidationError, validation_requete)
    app.add_exception_handler(StarletteHTTPException, erreur_http)
    app.add_exception_handler(ErreurDomaine, erreur_metier)
    app.add_exception_handler(ErreurApplication, erreur_metier)
    app.add_exception_handler(Exception, erreur_non_traitee)
