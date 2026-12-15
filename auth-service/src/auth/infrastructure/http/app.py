"""Adapter HTTP d'auth-service : valide, traduit HTTP <-> cas d'usage, erreurs en Problem Details."""

import logging
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable
from typing import Annotated

import yaml
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints
from redis.exceptions import RedisError
from starlette.exceptions import HTTPException as StarletteHTTPException

from ...application.connexion import Connexion
from ...application.cas_usage import Inscrire
from ...application.erreurs import (
    IdentifiantsInvalides,
    JetonRafraichissementInvalide,
)
from ...application.rafraichissement import Deconnecter, RafraichirJetons
from ...domain.modele import EmailDejaUtilise, EmailInvalide, ErreurAuth
from ..crypto.jetons import EmetteurJetonAccesRS256
from .limiteur import LimiteurHttp
from .limiteur_memoire import LimiteurMemoire

CONTRAT = Path(__file__).parents[4] / "openapi.yaml"
TYPE_BASE = "https://exemple.fr/problemes/"
LIMITE_CONNEXION = 5
FENETRE_CONNEXION_SECONDES = 60
STATUTS: dict[type, int] = {
    EmailInvalide: 422,
    EmailDejaUtilise: 409,
    IdentifiantsInvalides: 401,
    JetonRafraichissementInvalide: 401,
}
journal = logging.getLogger("auth")


class Identifiants(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
    motDePasse: Annotated[str, StringConstraints(min_length=12, max_length=128)]


class RefreshTokenRequete(BaseModel):
    refreshToken: Annotated[str, StringConstraints(min_length=1, max_length=256)]


@dataclass
class CasUsageAuth:
    inscrire: Inscrire
    connexion: Connexion | None = None
    rafraichir: RafraichirJetons | None = None
    deconnecter: Deconnecter | None = None
    obtenir_jwks: Callable[[], dict[str, list[dict[str, str]]]] | None = None


def probleme(req: Request, status: int, code: str, titre: str, **extra) -> JSONResponse:
    corps = {"type": TYPE_BASE + code, "title": titre, "status": status, "instance": req.url.path, **extra}
    return JSONResponse(corps, status_code=status, media_type="application/problem+json")


def construire_app(
    cas: CasUsageAuth,
    cycle_de_vie=None,
    limiteur: LimiteurHttp | None = None,
) -> FastAPI:
    app = FastAPI(lifespan=cycle_de_vie)
    app.state.limiteur_http = limiteur or LimiteurMemoire()

    @app.middleware("http")
    async def limiter_connexions(request: Request, call_next):
        if request.method != "POST" or request.url.path != "/auth/connexion":
            return await call_next(request)

        adresse = request.client.host if request.client else "inconnue"
        try:
            decision = await request.app.state.limiteur_http.verifier_et_consumer(
                f"auth:connexion:{adresse}",
                LIMITE_CONNEXION,
                FENETRE_CONNEXION_SECONDES,
            )
        except RedisError as erreur:
            journal.exception("limiteur Redis indisponible", exc_info=erreur)
            return probleme(
                request,
                503,
                "limiteur-indisponible",
                "Service temporairement indisponible",
            )

        if decision.autorisee:
            reponse = await call_next(request)
        else:
            reponse = probleme(
                request,
                429,
                "limite-requetes",
                "Trop de requêtes",
                detail="La limite de tentatives de connexion est atteinte.",
            )
            reponse.headers["Retry-After"] = str(decision.delai_reessai)

        reponse.headers["RateLimit-Limit"] = str(decision.limite)
        reponse.headers["RateLimit-Remaining"] = str(decision.restantes)
        return reponse

    if cas.obtenir_jwks is None:
        emetteur_jwks = EmetteurJetonAccesRS256()
        obtenir_jwks = emetteur_jwks.jwks
    else:
        obtenir_jwks = cas.obtenir_jwks
    contrat = yaml.safe_load(CONTRAT.read_text(encoding="utf-8"))
    app.openapi = lambda: contrat  # type: ignore[method-assign]

    @app.exception_handler(RequestValidationError)
    async def entree_invalide(req: Request, e: RequestValidationError):
        erreurs = [{"champ": ".".join(str(x) for x in err["loc"][1:]), "message": err["msg"]} for err in e.errors()]
        return probleme(req, 400, "entree-invalide", "Entrée invalide", erreurs=erreurs)

    @app.exception_handler(ErreurAuth)
    async def erreur_auth(req: Request, e: ErreurAuth):
        return probleme(req, STATUTS.get(type(e), 400), e.code, str(e))

    @app.exception_handler(IdentifiantsInvalides)
    async def identifiants_invalides(req: Request, e: IdentifiantsInvalides):
        return probleme(req, 401, e.code, str(e))

    @app.exception_handler(JetonRafraichissementInvalide)
    async def jeton_rafraichissement_invalide(
        req: Request, e: JetonRafraichissementInvalide
    ):
        return probleme(req, 401, e.code, str(e))

    @app.exception_handler(StarletteHTTPException)
    async def http(req: Request, e: StarletteHTTPException):
        return probleme(req, e.status_code, "requete-invalide", str(e.detail))

    @app.exception_handler(Exception)
    async def interne(req: Request, e: Exception):
        journal.exception("erreur interne", exc_info=e)
        return probleme(req, 500, "erreur-interne", "Erreur interne")

    @app.get("/sante")
    async def sante():
        return {"statut": "ok"}

    @app.get("/.well-known/jwks.json", include_in_schema=True)
    async def publier_jwks(response: Response):
        response.headers["Cache-Control"] = "no-cache"
        return obtenir_jwks()

    @app.post("/auth/inscription", status_code=201)
    async def inscription(corps: Identifiants):
        u = await cas.inscrire.executer(corps.email, corps.motDePasse)
        return {"id": u.id, "email": u.email.valeur, "role": u.role}

    if cas.connexion is not None:

        @app.post("/auth/connexion")
        async def connexion(corps: Identifiants):
            jetons = await cas.connexion.executer(corps.email, corps.motDePasse)
            return {
                "accessToken": jetons.jeton_acces,
                "refreshToken": jetons.jeton_rafraichissement,
                "tokenType": "Bearer",
                "expiresIn": jetons.expire_dans,
            }

    if cas.rafraichir is not None:

        @app.post("/auth/rafraichir")
        async def rafraichir(corps: RefreshTokenRequete):
            jetons = await cas.rafraichir.executer(corps.refreshToken)
            return {
                "accessToken": jetons.jeton_acces,
                "refreshToken": jetons.jeton_rafraichissement,
                "tokenType": "Bearer",
                "expiresIn": jetons.expire_dans,
            }

    if cas.deconnecter is not None:

        @app.post("/auth/deconnexion", status_code=204)
        async def deconnecter(
            corps: RefreshTokenRequete,
        ) -> Response:
            await cas.deconnecter.executer(corps.refreshToken)
            return Response(status_code=204)

    return app
