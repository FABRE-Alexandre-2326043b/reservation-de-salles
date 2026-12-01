import httpx

from reservation.domain.Salle import Salle
from reservation.infrastructure.http.app import construire_app
from reservation.main import creer_cas_usage_memoire


def client() -> httpx.AsyncClient:
    app = construire_app(
        cas_usage=creer_cas_usage_memoire([Salle("salle-1", "Salle Turing", 8)])
    )
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    )


async def test_routes_reservation_et_serialisation_json():
    async with client() as c:
        salles = await c.get("/salles")
        assert salles.status_code == 200
        assert salles.json() == [
            {"id": "salle-1", "nom": "Salle Turing", "capacite": 8}
        ]

        creee = await c.post(
            "/reservations",
            json={
                "salleId": "salle-1",
                "membreId": "membre-1",
                "creneau": {
                    "debut": "2026-11-26T10:00:00+01:00",
                    "fin": "2026-11-26T11:00:00+01:00",
                },
            },
        )
        assert creee.status_code == 201
        assert creee.headers["location"] == f"/reservations/{creee.json()['id']}"
        assert creee.json()["salleId"] == "salle-1"
        assert creee.json()["membreId"] == "membre-1"
        assert creee.json()["creneau"] == {
            "debut": "2026-11-26T10:00:00+01:00",
            "fin": "2026-11-26T11:00:00+01:00",
        }
        assert creee.json()["statut"] == "CONFIRMEE"
        assert "creeLe" in creee.json()

        reservation_id = creee.json()["id"]
        detail = await c.get(f"/reservations/{reservation_id}")
        assert detail.status_code == 200
        assert detail.json() == creee.json()

        planning = await c.get(
            "/salles/salle-1/planning", params={"date": "2026-11-26"}
        )
        assert planning.status_code == 200
        assert planning.json() == [creee.json()]

        annulation = await c.delete(f"/reservations/{reservation_id}")
        assert annulation.status_code == 204
        assert annulation.content == b""
        assert (await c.get(f"/reservations/{reservation_id}")).status_code == 404


async def test_creation_refuse_creneau_invalide_ou_deja_reserve():
    async with client() as c:
        donnees = {
            "salleId": "salle-1",
            "membreId": "membre-1",
            "creneau": {
                "debut": "2026-11-26T10:00:00+01:00",
                "fin": "2026-11-26T11:00:00+01:00",
            },
        }
        invalide = {
            **donnees,
            "creneau": {
                "debut": "2026-11-26T11:00:00+01:00",
                "fin": "2026-11-26T10:00:00+01:00",
            },
        }
        assert (await c.post("/reservations", json=invalide)).status_code == 400
        assert (await c.post("/reservations", json=donnees)).status_code == 201
        hors_chevauchement = await c.post(
            "/reservations",
            json={
                **donnees,
                "membreId": "membre-2",
                "creneau": {
                    "debut": "2026-11-26T09:30:00+02:00",
                    "fin": "2026-11-26T10:30:00+02:00",
                },
            },
        )
        assert hors_chevauchement.status_code == 201
        conflit = await c.post(
            "/reservations",
            json={
                **donnees,
                "membreId": "membre-3",
                "creneau": {
                    "debut": "2026-11-26T10:30:00+01:00",
                    "fin": "2026-11-26T11:30:00+01:00",
                },
            },
        )
        assert conflit.status_code == 409


async def test_creation_et_planning_sont_introuvables_pour_salle_inconnue():
    async with client() as c:
        body = {
            "salleId": "inconnue",
            "membreId": "membre-1",
            "creneau": {
                "debut": "2026-11-26T10:00:00+01:00",
                "fin": "2026-11-26T11:00:00+01:00",
            },
        }
        assert (await c.post("/reservations", json=body)).status_code == 404
        assert (
            await c.get(
                "/salles/inconnue/planning", params={"date": "2026-11-26"}
            )
        ).status_code == 404
