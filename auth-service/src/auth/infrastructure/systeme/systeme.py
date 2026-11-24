import uuid
from datetime import UTC, datetime

from ...domain.modele import Role


class HorlogeSysteme:
    def maintenant(self) -> datetime:
        return datetime.now(UTC)


class GenerateurUuid:
    def nouveau(self) -> str:
        return str(uuid.uuid4())


class RolesParConfiguration:
    """Les adresses listées dans ROLES_ADMIN reçoivent le rôle admin à l'inscription."""

    def __init__(self, liste: str = ""):
        self._admins = {e.strip().lower() for e in liste.split(",") if e.strip()}

    def role_initial(self, email: str) -> Role:
        return "admin" if email in self._admins else "membre"
