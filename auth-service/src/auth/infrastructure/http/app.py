"""Adapter HTTP d'auth-service : valide, traduit HTTP <-> cas d'usage, erreurs en Problem Details."""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import yaml
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints
from starlette.exceptions import HTTPException as StarletteHTTPException

from ...application.cas_usage import Inscrire
from ...domain.modele import EmailDejaUtilise, EmailInvalide, ErreurAuth

CONTRAT = Path(__file__).parents[4] / "openapi.yaml"
TYPE_BASE = "https://exemple.fr/problemes/"
STATUTS: dict[type, int] = {EmailInvalide: 422, EmailDejaUtilise: 409}
journal = logging.getLogger("auth")


class Identifiants(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
    motDePasse: Annotated[str, StringConstraints(min_length=12, max_length=128)]


@dataclass
class CasUsageAuth:
    inscrire: Inscrire


def probleme(req: Request, status: int, code: str, titre: str, **extra) -> JSONResponse:
    corps = {"type": TYPE_BASE + code, "title": titre, "status": status, "instance": req.url.path, **extra}
    return JSONResponse(corps, status_code=status, media_type="application/problem+json")


def construire_app(cas: CasUsageAuth, cycle_de_vie=None) -> FastAPI:
    app = FastAPI(lifespan=cycle_de_vie)
    contrat = yaml.safe_load(CONTRAT.read_text(encoding="utf-8"))
    app.openapi = lambda: contrat  # type: ignore[method-assign]

    @app.exception_handler(RequestValidationError)
    async def entree_invalide(req: Request, e: RequestValidationError):
        erreurs = [{"champ": ".".join(str(x) for x in err["loc"][1:]), "message": err["msg"]} for err in e.errors()]
        return probleme(req, 400, "entree-invalide", "Entrée invalide", erreurs=erreurs)

    @app.exception_handler(ErreurAuth)
    async def erreur_auth(req: Request, e: ErreurAuth):
        return probleme(req, STATUTS.get(type(e), 400), e.code, str(e))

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

    @app.post("/auth/inscription", status_code=201)
    async def inscription(corps: Identifiants):
        u = await cas.inscrire.executer(corps.email, corps.motDePasse)
        return {"id": u.id, "email": u.email.valeur, "role": u.role}

    return app
