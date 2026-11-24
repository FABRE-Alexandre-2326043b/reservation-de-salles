from datetime import datetime
from typing import Protocol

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
