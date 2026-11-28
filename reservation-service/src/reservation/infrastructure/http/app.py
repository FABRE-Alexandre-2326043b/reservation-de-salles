"""Adapter HTTP entrant : il traduit HTTP <-> cas d'usage, rien de plus.
Les cas d'usage lui seront passés en paramètre par la composition root (main.py)."""

from pathlib import Path

import yaml
from fastapi import FastAPI

CONTRAT = Path(__file__).parents[4] / "openapi.yaml"


def construire_app(cycle_de_vie=None) -> FastAPI:
    app = FastAPI(lifespan=cycle_de_vie)
    # Design-first : on sert le contrat écrit à la main, pas celui que FastAPI génère.
    contrat = yaml.safe_load(CONTRAT.read_text(encoding="utf-8"))
    app.openapi = lambda: contrat  # type: ignore[method-assign]

    @app.get("/sante")
    async def sante():
        return {"statut": "ok"}

    return app
