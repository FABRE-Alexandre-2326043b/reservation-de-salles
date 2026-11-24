import httpx

from auth.application.cas_usage import Inscrire
from auth.infrastructure.crypto.argon2 import HacheurArgon2
from auth.infrastructure.http.app import CasUsageAuth, construire_app
from auth.infrastructure.memoire.repositories_memoire import UtilisateurRepositoryMemoire
from auth.infrastructure.systeme.systeme import GenerateurUuid, RolesParConfiguration


def client() -> httpx.AsyncClient:
    app = construire_app(CasUsageAuth(
        inscrire=Inscrire(UtilisateurRepositoryMemoire(), HacheurArgon2(), GenerateurUuid(), RolesParConfiguration()),
    ))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_201_puis_409():
    async with client() as c:
        corps = {"email": "ada@exemple.fr", "motDePasse": "correct horse battery"}
        assert (await c.post("/auth/inscription", json=corps)).status_code == 201
        r = await c.post("/auth/inscription", json=corps)
        assert r.status_code == 409 and r.headers["content-type"].startswith("application/problem+json")


async def test_400_mot_de_passe_court():
    async with client() as c:
        assert (await c.post("/auth/inscription", json={"email": "a@b.fr", "motDePasse": "court"})).status_code == 400
