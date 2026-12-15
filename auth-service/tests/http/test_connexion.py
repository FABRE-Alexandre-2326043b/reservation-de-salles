import hashlib

import httpx
import jwt

from auth.application.cas_usage import Inscrire
from auth.application.connexion import Connexion
from auth.application.rafraichissement import Deconnecter, RafraichirJetons
from auth.domain.modele import Email, Utilisateur
from auth.infrastructure.crypto.jetons import (
    EmetteurJetonAccesRS256,
    FabriqueJetonOpaqueAleatoire,
)
from auth.infrastructure.http.app import CasUsageAuth, construire_app
from auth.infrastructure.memoire.refresh_tokens import RefreshTokenRepositoryMemoire
from auth.infrastructure.memoire.repositories_memoire import UtilisateurRepositoryMemoire
from auth.infrastructure.http.limiteur_memoire import LimiteurMemoire
from auth.infrastructure.systeme.systeme import (
    GenerateurUuid,
    HorlogeSysteme,
    RolesParConfiguration,
)

ISSUER = "https://auth.example.test"
AUDIENCE = "reservation-api"
EMAIL = "ada@example.com"
PASSWORD = "correct horse battery"


class HacheurFactice:
    async def hacher(self, mot_de_passe: str) -> str:
        return f"hash:{mot_de_passe}"

    async def verifier(self, empreinte: str, mot_de_passe: str) -> bool:
        return empreinte == f"hash:{mot_de_passe}"


def construire_client(limiteur=None):
    utilisateurs = UtilisateurRepositoryMemoire()
    utilisateur = Utilisateur(
        "5fc15d25-90b2-447b-86a0-70cb4793f999",
        Email.de(EMAIL),
        f"hash:{PASSWORD}",
        "admin",
    )
    utilisateurs._par_id[utilisateur.id] = utilisateur
    hacheur = HacheurFactice()
    emetteur = EmetteurJetonAccesRS256(ISSUER, AUDIENCE)
    refresh_tokens = RefreshTokenRepositoryMemoire()
    fabrique_opaque = FabriqueJetonOpaqueAleatoire()
    ids = GenerateurUuid()
    horloge = HorlogeSysteme()
    cas = CasUsageAuth(
        inscrire=Inscrire(
            utilisateurs,
            hacheur,
            GenerateurUuid(),
            RolesParConfiguration(),
        ),
        connexion=Connexion(
            utilisateurs,
            hacheur,
            emetteur,
            fabrique_opaque,
            refresh_tokens,
            ids,
            horloge,
        ),
        rafraichir=RafraichirJetons(
            utilisateurs,
            emetteur,
            fabrique_opaque,
            refresh_tokens,
            ids,
            horloge,
        ),
        deconnecter=Deconnecter(
            fabrique_opaque,
            refresh_tokens,
            horloge,
        ),
        obtenir_jwks=emetteur.jwks,
    )
    app = construire_app(cas, limiteur=limiteur)
    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    )
    return client, emetteur, refresh_tokens


async def test_sixieme_tentative_de_connexion_est_limitee_avec_problem_details():
    client, _, _ = construire_client(LimiteurMemoire())
    async with client as c:
        reponses = [
            await c.post(
                "/auth/connexion",
                json={
                    "email": "inconnu@example.com",
                    "motDePasse": "wrong password long",
                },
            )
            for _ in range(6)
        ]

    assert [reponse.status_code for reponse in reponses] == [
        401,
        401,
        401,
        401,
        401,
        429,
    ]
    for index, reponse in enumerate(reponses):
        assert reponse.headers["ratelimit-limit"] == "5"
        assert reponse.headers["ratelimit-remaining"] == str(max(4 - index, 0))

    limitee = reponses[-1]
    assert limitee.headers["content-type"].startswith("application/problem+json")
    assert limitee.headers["retry-after"].isdigit()
    assert int(limitee.headers["retry-after"]) > 0
    assert limitee.json()["status"] == 429
    assert limitee.json()["type"] == (
        "https://exemple.fr/problemes/limite-requetes"
    )


async def test_connexion_emet_jwt_rs256_et_jwks_du_meme_kid():
    client, emetteur, refresh_tokens = construire_client()
    async with client as c:
        connexion = await c.post(
            "/auth/connexion",
            json={"email": EMAIL, "motDePasse": PASSWORD},
        )
        jwks_reponse = await c.get("/.well-known/jwks.json")

    assert connexion.status_code == 200
    corps = connexion.json()
    assert corps["tokenType"] == "Bearer"
    assert corps["expiresIn"] == 900
    assert corps["refreshToken"]
    jeton = corps["accessToken"]
    entete = jwt.get_unverified_header(jeton)
    claims = jwt.decode(jeton, options={"verify_signature": False})

    assert entete["alg"] == "RS256"
    assert entete["kid"] == emetteur.kid
    assert claims["sub"] == "5fc15d25-90b2-447b-86a0-70cb4793f999"
    assert claims["iss"] == ISSUER
    assert claims["aud"] == AUDIENCE
    assert claims["role"] == "admin"
    assert claims["exp"] - claims["iat"] == 900
    assert jwks_reponse.status_code == 200
    assert jwks_reponse.headers["cache-control"] == "no-cache"
    cle_jwks = jwks_reponse.json()["keys"][0]
    assert cle_jwks["kid"] == entete["kid"]
    assert cle_jwks["alg"] == "RS256"

    cle_publique = jwt.PyJWK.from_dict(cle_jwks).key
    claims_verifies = jwt.decode(
        jeton,
        cle_publique,
        algorithms=["RS256"],
        audience=AUDIENCE,
        issuer=ISSUER,
    )
    assert claims_verifies == claims
    assert len(refresh_tokens._par_empreinte) == 1
    jeton_stocke = next(iter(refresh_tokens._par_empreinte.values()))
    assert jeton_stocke.utilisateur_id == claims["sub"]
    assert jeton_stocke.empreinte == hashlib.sha256(
        corps["refreshToken"].encode("ascii")
    ).hexdigest()


async def test_identifiants_invalides_repondent_de_la_meme_facon():
    client, _, _ = construire_client()
    async with client as c:
        email_inconnu = await c.post(
            "/auth/connexion",
            json={"email": "inconnu@example.com", "motDePasse": PASSWORD},
        )
        mauvais_mot_de_passe = await c.post(
            "/auth/connexion",
            json={"email": EMAIL, "motDePasse": "wrong password"},
        )

    assert email_inconnu.status_code == 401
    assert mauvais_mot_de_passe.status_code == 401
    assert email_inconnu.headers["content-type"].startswith(
        "application/problem+json"
    )
    assert email_inconnu.json() == mauvais_mot_de_passe.json()


async def test_rotation_puis_deconnexion_revoque_la_famille():
    client, _, _ = construire_client()
    async with client as c:
        connexion = await c.post(
            "/auth/connexion",
            json={"email": EMAIL, "motDePasse": PASSWORD},
        )
        premier_refresh = connexion.json()["refreshToken"]
        rotation = await c.post(
            "/auth/rafraichir",
            json={"refreshToken": premier_refresh},
        )
        assert rotation.status_code == 200
        second_refresh = rotation.json()["refreshToken"]

        rejoue = await c.post(
            "/auth/rafraichir",
            json={"refreshToken": premier_refresh},
        )
        assert rejoue.status_code == 401
        assert rejoue.json()["type"] == (
            "https://exemple.fr/problemes/refresh-token-invalide"
        )

        # La réutilisation a déjà révoqué le descendant de la famille.
        invalide = await c.post(
            "/auth/rafraichir",
            json={"refreshToken": second_refresh},
        )
        assert invalide.status_code == 401

        nouvelle_connexion = await c.post(
            "/auth/connexion",
            json={"email": EMAIL, "motDePasse": PASSWORD},
        )
        nouveau_refresh = nouvelle_connexion.json()["refreshToken"]
        deconnexion = await c.post(
            "/auth/deconnexion",
            json={"refreshToken": nouveau_refresh},
        )
        assert deconnexion.status_code == 204
        apres_deconnexion = await c.post(
            "/auth/rafraichir",
            json={"refreshToken": nouveau_refresh},
        )

    assert apres_deconnexion.status_code == 401


def test_redemarrage_genere_un_nouveau_kid():
    premier = EmetteurJetonAccesRS256(ISSUER, AUDIENCE)
    suivant = EmetteurJetonAccesRS256(ISSUER, AUDIENCE)

    assert premier.kid != suivant.kid
    assert premier.jwks()["keys"][0]["kid"] == premier.kid
    assert suivant.jwks()["keys"][0]["kid"] == suivant.kid
