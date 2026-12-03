import base64
import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from ...application.ports import JetonOpaque
from ...domain.modele import Utilisateur

DUREE_JETON_ACCES_SECONDES = 15 * 60


def _base64url_sans_padding(valeur: bytes) -> str:
    return base64.urlsafe_b64encode(valeur).rstrip(b"=").decode("ascii")


def _entier_base64url(valeur: int) -> str:
    octets = valeur.to_bytes((valeur.bit_length() + 7) // 8, "big")
    return _base64url_sans_padding(octets)


class FabriqueJetonOpaqueAleatoire:
    def creer(self) -> JetonOpaque:
        valeur = secrets.token_urlsafe(32)
        return JetonOpaque(valeur, self.empreinte(valeur))

    def empreinte(self, valeur: str) -> str:
        return hashlib.sha256(valeur.encode("utf-8")).hexdigest()


class EmetteurJetonAccesRS256:
    def __init__(
        self,
        issuer: str = "http://localhost:3001",
        audience: str = "reservation-service",
    ) -> None:
        self.issuer = issuer
        self.audience = audience
        self._cle_privee = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
        )
        self._cle_publique = self._cle_privee.public_key()
        nombres = self._cle_publique.public_numbers()
        self._jwk = {
            "kty": "RSA",
            "use": "sig",
            "alg": "RS256",
            "n": _entier_base64url(nombres.n),
            "e": _entier_base64url(nombres.e),
        }
        contenu_empreinte = json.dumps(
            {
                "e": self._jwk["e"],
                "kty": self._jwk["kty"],
                "n": self._jwk["n"],
            },
            separators=(",", ":"),
            sort_keys=True,
        ).encode("ascii")
        self.kid = _base64url_sans_padding(hashlib.sha256(contenu_empreinte).digest())

    def emettre(self, utilisateur: Utilisateur) -> str:
        maintenant = datetime.now(UTC)
        claims = {
            "sub": utilisateur.id,
            "iss": self.issuer,
            "aud": self.audience,
            "iat": int(maintenant.timestamp()),
            "exp": int(
                (maintenant + timedelta(seconds=DUREE_JETON_ACCES_SECONDES)).timestamp()
            ),
            "role": utilisateur.role,
        }
        return jwt.encode(
            claims,
            self._cle_privee,
            algorithm="RS256",
            headers={"kid": self.kid},
        )

    def jwks(self) -> dict[str, list[dict[str, str]]]:
        return {"keys": [{**self._jwk, "kid": self.kid}]}
