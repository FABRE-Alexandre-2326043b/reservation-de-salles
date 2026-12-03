import base64
from datetime import UTC, datetime, timedelta
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt import PyJWK, PyJWKClientError

from reservation.infrastructure.security.VerificateurJwt import VerificateurJwt

ISSUER = "https://auth.example.test"
AUDIENCE = "reservation-service"
KID = "cle-test-1"
_CLE_PRIVEE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_nombres = _CLE_PRIVEE.public_key().public_numbers()


def _base64url_entier(valeur: int) -> str:
    longueur = (valeur.bit_length() + 7) // 8
    brut = valeur.to_bytes(longueur, "big")
    return base64.urlsafe_b64encode(brut).rstrip(b"=").decode("ascii")


JWK_TEST = {
    "kty": "RSA",
    "use": "sig",
    "alg": "RS256",
    "kid": KID,
    "n": _base64url_entier(_nombres.n),
    "e": _base64url_entier(_nombres.e),
}


class ClientJwksTest:
    def get_signing_key_from_jwt(self, token: str) -> PyJWK:
        if jwt.get_unverified_header(token).get("kid") != KID:
            raise PyJWKClientError("Clé de signature inconnue.")
        return PyJWK.from_dict(JWK_TEST, algorithm="RS256")


def creer_verificateur_test() -> VerificateurJwt:
    return VerificateurJwt(
        "https://auth.example.test/.well-known/jwks.json",
        ISSUER,
        AUDIENCE,
        client_jwks=ClientJwksTest(),
    )


def creer_jeton_test(
    sujet: str = "5fc15d25-90b2-447b-86a0-70cb4793f999",
    role: str = "admin",
    audience: str = AUDIENCE,
    issuer: str = ISSUER,
    expiration: datetime | None = None,
) -> str:
    maintenant = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": sujet,
            "iss": issuer,
            "aud": audience,
            "iat": int(maintenant.timestamp()),
            "exp": int(
                (expiration or maintenant + timedelta(minutes=5)).timestamp()
            ),
            "role": role,
        },
        _CLE_PRIVEE,
        algorithm="RS256",
        headers={"kid": KID},
    )
