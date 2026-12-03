from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Protocol

from ..domain.jeton_rafraichissement import JetonRafraichissement
from ..domain.modele import Role, Utilisateur


class UtilisateurRepository(Protocol):
    async def par_email(self, email: str) -> Utilisateur | None: ...
    async def par_id(self, id: str) -> Utilisateur | None: ...
    async def enregistrer(self, u: Utilisateur) -> None: ...


class HacheurMotDePasse(Protocol):
    async def hacher(self, mot_de_passe: str) -> str: ...
    async def verifier(self, hash: str, mot_de_passe: str) -> bool: ...


class PolitiqueRoles(Protocol):
    def role_initial(self, email: str) -> Role: ...


class Horloge(Protocol):
    def maintenant(self) -> datetime: ...


class GenerateurId(Protocol):
    def nouveau(self) -> str: ...


class EmetteurJetonAcces(Protocol):
    def emettre(self, utilisateur: Utilisateur) -> str: ...


@dataclass(frozen=True)
class JetonOpaque:
    valeur: str
    empreinte: str


class FabriqueJetonOpaque(Protocol):
    def creer(self) -> JetonOpaque: ...
    def empreinte(self, valeur: str) -> str: ...


class RefreshTokenRepository(Protocol):
    async def enregistrer(self, jeton: JetonRafraichissement) -> None: ...
    async def par_empreinte(self, empreinte: str) -> JetonRafraichissement | None: ...
    async def tourner(
        self,
        empreinte: str,
        successeur: JetonRafraichissement,
        maintenant: datetime,
    ) -> "EtatRotationRefreshToken": ...
    async def revoquer_famille(self, empreinte: str, maintenant: datetime) -> None: ...


class EtatRotationRefreshToken(Enum):
    ROTATION_EFFECTUEE = "rotation-effectuee"
    INCONNU = "inconnu"
    EXPIRE = "expire"
    REVOQUE = "revoque"
    REUTILISE = "reutilise"
