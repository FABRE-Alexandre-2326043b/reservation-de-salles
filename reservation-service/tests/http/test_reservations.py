import logging
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import httpx

from reservation.application.RequeteInvalide import RequeteInvalide
from reservation.domain.Salle import Salle
from reservation.infrastructure.http.app import construire_app
from reservation.infrastructure.http.limiteur_memoire import LimiteurMemoire
from reservation.main import creer_cas_usage_memoire
from tests.http.identite_test import creer_jeton_test, creer_verificateur_test

SALLE_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
MEMBRE_ID = "5fc15d25-90b2-447b-86a0-70cb4793f999"
JETON_ADMIN = creer_jeton_test()


def client(
    token: str | None = JETON_ADMIN,
    limiteur: LimiteurMemoire | None = None,
) -> httpx.AsyncClient:
    app = construire_app(
        cas_usage=creer_cas_usage_memoire([Salle(SALLE_ID, "Salle Turing", 8)]),
        verificateur_jwt=creer_verificateur_test(),
        limiteur=limiteur,
    )
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test", headers=headers
    )


async def test_limiteur_api_renvoie_429_et_entetes_sur_la_requete_suivante():
    async with client(limiteur=LimiteurMemoire()) as c:
        reponses = [await c.get("/salles") for _ in range(101)]

    assert all(reponse.status_code == 200 for reponse in reponses[:100])
    assert reponses[-1].status_code == 429
    assert reponses[0].headers["ratelimit-limit"] == "100"
    assert reponses[0].headers["ratelimit-remaining"] == "99"
    assert reponses[99].headers["ratelimit-remaining"] == "0"
    assert reponses[-1].headers["ratelimit-limit"] == "100"
    assert reponses[-1].headers["ratelimit-remaining"] == "0"
    assert int(reponses[-1].headers["retry-after"]) > 0
    assert reponses[-1].headers["content-type"].startswith(
        "application/problem+json"
    )
    assert reponses[-1].json()["status"] == 429
    assert reponses[-1].json()["type"] == (
        "urn:reservation:problem:limite-requetes"
    )


async def test_sante_et_documentation_ne_sont_pas_limitees():
    async with client(limiteur=LimiteurMemoire()) as c:
        for _ in range(101):
            sante = await c.get("/sante")
            documentation = await c.get("/openapi.json")
            assert sante.status_code == 200
            assert documentation.status_code == 200
            assert "ratelimit-limit" not in sante.headers
            assert "ratelimit-limit" not in documentation.headers

        salles = await c.get("/salles")

    assert salles.status_code == 200
    assert salles.headers["ratelimit-limit"] == "100"
    assert salles.headers["ratelimit-remaining"] == "99"


async def test_routes_reservation_et_serialisation_json():
    async with client() as c:
        salles = await c.get("/salles")
        assert salles.status_code == 200
        assert salles.json() == [
            {"id": SALLE_ID, "nom": "Salle Turing", "capacite": 8}
        ]

        creee = await c.post(
            "/reservations",
            json={
                "salleId": SALLE_ID,
                "membreId": MEMBRE_ID,
                "creneau": {
                    "debut": "2026-11-26T10:00:00+01:00",
                    "fin": "2026-11-26T11:00:00+01:00",
                },
            },
        )
        assert creee.status_code == 201
        assert creee.headers["location"] == f"/reservations/{creee.json()['id']}"
        assert creee.json()["salleId"] == SALLE_ID
        assert creee.json()["membreId"] == MEMBRE_ID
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
            f"/salles/{SALLE_ID}/planning", params={"date": "2026-11-26"}
        )
        assert planning.status_code == 200
        assert planning.json() == [creee.json()]

        annulation = await c.delete(f"/reservations/{reservation_id}")
        assert annulation.status_code == 204
        assert annulation.content == b""
        absente = await c.get(f"/reservations/{reservation_id}")
        assert absente.status_code == 404
        assert absente.headers["content-type"].startswith(
            "application/problem+json"
        )
        assert absente.json()["code"] == "reservation-introuvable"


async def test_etag_courant_renvoie_304_et_etag_ancien_renvoie_200():
    async with client() as c:
        creee = await c.post(
            "/reservations",
            json={
                "salleId": SALLE_ID,
                "membreId": MEMBRE_ID,
                "creneau": {
                    "debut": "2026-11-26T10:00:00+01:00",
                    "fin": "2026-11-26T11:00:00+01:00",
                },
            },
        )
        reservation_url = f"/reservations/{creee.json()['id']}"
        premiere_lecture = await c.get(reservation_url)
        etag = premiere_lecture.headers["etag"]

        identique = await c.get(
            reservation_url, headers={"If-None-Match": etag}
        )
        ancienne = await c.get(
            reservation_url, headers={"If-None-Match": '"ancienne-representation"'}
        )

    assert premiere_lecture.status_code == 200
    assert premiere_lecture.headers["cache-control"] == "no-cache"
    assert etag.startswith('"') and etag.endswith('"')
    assert identique.status_code == 304
    assert identique.content == b""
    assert identique.headers["etag"] == etag
    assert identique.headers["cache-control"] == "no-cache"
    assert ancienne.status_code == 200
    assert ancienne.json() == creee.json()


async def test_creation_refuse_creneau_invalide_ou_deja_reserve():
    async with client() as c:
        donnees = {
            "salleId": SALLE_ID,
            "membreId": MEMBRE_ID,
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
        intervalle_invalide = await c.post("/reservations", json=invalide)
        assert intervalle_invalide.status_code == 422
        assert intervalle_invalide.headers["content-type"].startswith(
            "application/problem+json"
        )
        assert intervalle_invalide.json()["type"] == (
            "urn:reservation:problem:creneau-invalide"
        )
        invalide_syntaxe = {
            **donnees,
            "creneau": {
                "debut": "demain matin",
                "fin": "2026-11-26T11:00:00+01:00",
            },
        }
        assert (await c.post("/reservations", json=invalide_syntaxe)).status_code == 400
        json_mal_forme = await c.post("/reservations", content='{"salleId":')
        assert json_mal_forme.status_code == 400
        assert json_mal_forme.headers["content-type"].startswith(
            "application/problem+json"
        )
        assert json_mal_forme.json()["details"]
        sans_fuseau = {
            **donnees,
            "creneau": {
                "debut": "2026-11-26T10:00:00",
                "fin": "2026-11-26T11:00:00",
            },
        }
        assert (await c.post("/reservations", json=sans_fuseau)).status_code == 400
        uuid_invalide = await c.post(
            "/reservations", json={**donnees, "salleId": "pas-un-uuid"}
        )
        assert uuid_invalide.status_code == 400
        assert (await c.post("/reservations", json=donnees)).status_code == 201
        hors_chevauchement = await c.post(
            "/reservations",
            json={
                **donnees,
                "membreId": "6fc15d25-90b2-447b-86a0-70cb4793f999",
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
                "membreId": "7fc15d25-90b2-447b-86a0-70cb4793f999",
                "creneau": {
                    "debut": "2026-11-26T10:30:00+01:00",
                    "fin": "2026-11-26T11:30:00+01:00",
                },
            },
        )
        assert conflit.status_code == 409
        assert conflit.headers["content-type"].startswith(
            "application/problem+json"
        )
        assert conflit.json()["code"] == "creneau-indisponible"


async def test_creation_et_planning_sont_introuvables_pour_salle_inconnue():
    async with client() as c:
        body = {
            "salleId": "8fa85f64-5717-4562-b3fc-2c963f66afa6",
            "membreId": MEMBRE_ID,
            "creneau": {
                "debut": "2026-11-26T10:00:00+01:00",
                "fin": "2026-11-26T11:00:00+01:00",
            },
        }
        assert (await c.post("/reservations", json=body)).status_code == 404
        assert (
            await c.get(
                "/salles/8fa85f64-5717-4562-b3fc-2c963f66afa6/planning",
                params={"date": "2026-11-26"},
            )
        ).status_code == 404


async def test_identifiants_et_date_du_planning_mal_formes_sont_400():
    async with client() as c:
        assert (
            await c.get(
                "/salles/pas-un-uuid/planning", params={"date": "2026-11-26"}
            )
        ).status_code == 400
        assert (
            await c.get(
                f"/salles/{SALLE_ID}/planning", params={"date": "demain"}
            )
        ).status_code == 400
        assert (await c.get("/reservations/pas-un-uuid")).status_code == 400
        assert (await c.delete("/reservations/pas-un-uuid")).status_code == 400


async def test_schema_refuse_champs_invalides_et_detaille_les_erreurs_sans_cas_usage():
    cas = creer_cas_usage_memoire([Salle(SALLE_ID, "Salle Turing", 8)])
    cas.add_reservation.execute = AsyncMock()
    app = construire_app(cas_usage=cas, verificateur_jwt=creer_verificateur_test())

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {JETON_ADMIN}"},
    ) as c:
        response = await c.post(
            "/reservations",
            json={
                "salleId": "pas-un-uuid",
                "membreId": MEMBRE_ID,
                "capacite": "8",
                "creneau": {
                    "debut": "",
                    "fin": "2026-11-26T11:00:00+01:00",
                },
            },
        )

    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["type"] == "urn:reservation:problem:requete-invalide"
    assert response.json()["status"] == 400
    assert response.json()["instance"] == "/reservations"
    details = response.json()["details"]
    assert {detail["champ"] for detail in details} >= {
        "salleId",
        "capacite",
        "creneau.debut",
    }
    assert all(detail["message"] for detail in details)
    cas.add_reservation.execute.assert_not_awaited()


async def test_query_refuse_les_champs_inconnus():
    async with client() as c:
        response = await c.get(
            f"/salles/{SALLE_ID}/planning",
            params={"date": "2026-11-26", "capacite": "8"},
        )
    assert response.status_code == 400
    assert any(
        detail["champ"] == "capacite" for detail in response.json()["details"]
    )


async def test_erreur_application_est_traduite_par_le_gestionnaire_central():
    cas = creer_cas_usage_memoire([Salle(SALLE_ID, "Salle Turing", 8)])
    cas.add_reservation.execute = AsyncMock(
        side_effect=RequeteInvalide(
            "Date invalide.",
            [{"champ": "creneau.debut", "message": "Date ou heure invalide."}],
        )
    )
    app = construire_app(cas_usage=cas, verificateur_jwt=creer_verificateur_test())

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {JETON_ADMIN}"},
    ) as c:
        response = await c.post(
            "/reservations",
            json={
                "salleId": SALLE_ID,
                "membreId": MEMBRE_ID,
                "creneau": {
                    "debut": "2026-11-26T10:00:00+01:00",
                    "fin": "2026-11-26T11:00:00+01:00",
                },
            },
        )

    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["details"] == [
        {"champ": "creneau.debut", "message": "Date ou heure invalide."}
    ]


async def test_doublon_est_un_conflit_application():
    class IdFixe:
        def nouveau(self):
            return "reservation-dupliquee"

    cas = creer_cas_usage_memoire([Salle(SALLE_ID, "Salle Turing", 8)])
    cas.add_reservation.ids = IdFixe()
    app = construire_app(cas_usage=cas, verificateur_jwt=creer_verificateur_test())
    body = {
        "salleId": SALLE_ID,
        "membreId": MEMBRE_ID,
        "creneau": {
            "debut": "2026-11-26T10:00:00+01:00",
            "fin": "2026-11-26T11:00:00+01:00",
        },
    }

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {JETON_ADMIN}"},
    ) as c:
        assert (await c.post("/reservations", json=body)).status_code == 201
        response = await c.post("/reservations", json=body)

    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "reservation-deja-existante"


async def test_route_inconnue_est_formatee_en_problem_details():
    async with client() as c:
        response = await c.get("/route-absente")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json() == {
        "type": "urn:reservation:problem:route-introuvable",
        "title": "Route introuvable",
        "status": 404,
        "instance": "/route-absente",
        "detail": "La route demandée est introuvable.",
        "code": "route-introuvable",
    }


async def test_erreur_inattendue_est_journalisee_et_masquee(caplog):
    cas = creer_cas_usage_memoire([Salle(SALLE_ID, "Salle Turing", 8)])
    cas.lister_salles.execute = AsyncMock(
        side_effect=RuntimeError("secret interne")
    )
    app = construire_app(cas_usage=cas, verificateur_jwt=creer_verificateur_test())
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)

    with caplog.at_level(logging.ERROR):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
            headers={"Authorization": f"Bearer {JETON_ADMIN}"},
        ) as c:
            response = await c.get("/salles")

    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["type"] == "urn:reservation:problem:erreur-interne"
    assert response.json()["status"] == 500
    assert response.json()["instance"] == "/salles"
    assert "secret interne" not in response.text
    assert "secret interne" in caplog.text


async def test_authentification_absente_expiree_ou_mauvaise_audience_est_401():
    expiration = creer_jeton_test(
        expiration=datetime.now(UTC) - timedelta(minutes=1)
    )
    mauvaise_audience = creer_jeton_test(audience="autre-service")

    async with client(None) as c:
        absent = await c.get("/salles")
    async with client(expiration) as c:
        expire = await c.get("/salles")
    async with client(mauvaise_audience) as c:
        audience = await c.get("/salles")

    for response in (absent, expire, audience):
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        assert response.headers["content-type"].startswith(
            "application/problem+json"
        )
        assert response.json()["status"] == 401


async def test_membre_ne_peut_pas_reserver_au_nom_d_un_autre_ni_acceder_a_sa_reservation():
    jeton_membre = creer_jeton_test(sujet=MEMBRE_ID, role="membre")
    autre_membre_id = "6fc15d25-90b2-447b-86a0-70cb4793f999"
    app = construire_app(
        cas_usage=creer_cas_usage_memoire([Salle(SALLE_ID, "Salle Turing", 8)]),
        verificateur_jwt=creer_verificateur_test(),
    )
    headers_membre = {"Authorization": f"Bearer {jeton_membre}"}
    body = {
        "salleId": SALLE_ID,
        "membreId": MEMBRE_ID,
        "creneau": {
            "debut": "2026-11-26T10:00:00+01:00",
            "fin": "2026-11-26T11:00:00+01:00",
        },
    }

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {JETON_ADMIN}"},
    ) as c:
        usurpation = await c.post(
            "/reservations",
            json={**body, "membreId": autre_membre_id},
            headers=headers_membre,
        )
        creee = await c.post("/reservations", json=body, headers=headers_membre)
        reservation_id = creee.json()["id"]
        acces_interdit = await c.get(
            f"/reservations/{reservation_id}",
            headers={
                "Authorization": f"Bearer {creer_jeton_test(sujet=autre_membre_id, role='membre')}"
            },
        )
        suppression_interdite = await c.delete(
            f"/reservations/{reservation_id}",
            headers={
                "Authorization": f"Bearer {creer_jeton_test(sujet=autre_membre_id, role='membre')}"
            },
        )
        acces_proprietaire = await c.get(
            f"/reservations/{reservation_id}", headers=headers_membre
        )
        suppression_proprietaire = await c.delete(
            f"/reservations/{reservation_id}", headers=headers_membre
        )

    assert usurpation.status_code == 403
    assert usurpation.headers["content-type"].startswith("application/problem+json")
    assert creee.status_code == 201
    assert acces_interdit.status_code == 403
    assert acces_interdit.json()["status"] == 403
    assert suppression_interdite.status_code == 403
    assert acces_proprietaire.status_code == 200
    assert suppression_proprietaire.status_code == 204
