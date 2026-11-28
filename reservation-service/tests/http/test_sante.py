import httpx

from reservation.infrastructure.http.app import construire_app


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=construire_app()), base_url="http://test")


async def test_sante():
    async with client() as c:
        assert (await c.get("/sante")).json() == {"statut": "ok"}


async def test_sert_le_contrat():
    async with client() as c:
        assert (await c.get("/openapi.json")).json()["openapi"] == "3.1.0"
