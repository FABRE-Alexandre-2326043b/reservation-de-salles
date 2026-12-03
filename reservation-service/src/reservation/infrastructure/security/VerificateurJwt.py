import asyncio
from typing import Protocol
from uuid import UUID

import jwt
from jwt import PyJWK, PyJWKClient, PyJWKClientConnectionError, PyJWKClientError

from reservation.application.Demandeur import Demandeur
from reservation.application.ErreurApplication import ErreurApplication
from reservation.application.ErreursSecurite import AuthentificationInvalide


class ClientJwks(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> PyJWK: ...


class JwksIndisponible(ErreurApplication):
    """Raised when the identity provider's JWKS endpoint cannot be reached."""

    code = "jwks-indisponible"

    def __init__(self) -> None:
        super().__init__("Le service d'identité est temporairement indisponible.")


class VerificateurJwt:
    def __init__(
        self,
        jwks_url: str,
        issuer: str,
        audience: str,
        client_jwks: ClientJwks | None = None,
    ) -> None:
        self.issuer = issuer
        self.audience = audience
        self._client_jwks = client_jwks or PyJWKClient(
            jwks_url,
            cache_jwk_set=True,
            lifespan=300,
            timeout=5,
            cooldown_duration=0,
        )

    async def verifier(self, token: str) -> Demandeur:
        try:
            entete = jwt.get_unverified_header(token)
        except jwt.PyJWTError as erreur:
            raise AuthentificationInvalide() from erreur

        if entete.get("alg") != "RS256" or not isinstance(entete.get("kid"), str):
            raise AuthentificationInvalide()

        try:
            cle = await asyncio.to_thread(
                self._client_jwks.get_signing_key_from_jwt, token
            )
        except PyJWKClientConnectionError as erreur:
            raise JwksIndisponible() from erreur
        except PyJWKClientError as erreur:
            raise AuthentificationInvalide() from erreur

        if cle.key_type != "RSA" or cle.algorithm_name != "RS256":
            raise AuthentificationInvalide()

        try:
            claims = jwt.decode(
                token,
                cle.key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.audience,
                options={
                    "require": ["sub", "iss", "aud", "iat", "exp", "role"],
                },
            )
        except jwt.PyJWTError as erreur:
            raise AuthentificationInvalide() from erreur

        sujet = claims.get("sub")
        role = claims.get("role")
        if (
            not isinstance(sujet, str)
            or not isinstance(role, str)
            or role not in {"membre", "admin"}
        ):
            raise AuthentificationInvalide()
        try:
            identifiant = str(UUID(sujet))
        except ValueError as erreur:
            raise AuthentificationInvalide() from erreur

        return Demandeur(identifiant, role)
