from ...domain.modele import Email, Utilisateur
from .base import BasePostgres


class UtilisateurRepositoryPostgres:
    def __init__(self, base: BasePostgres):
        self.base = base

    async def par_email(self, email: str) -> Utilisateur | None:
        return await self._un("email = $1", email)

    async def par_id(self, id: str) -> Utilisateur | None:
        return await self._un("id = $1::uuid", id)

    async def enregistrer(self, u: Utilisateur) -> None:
        await self.base.pool.execute(
            """INSERT INTO utilisateurs (id, email, hash_mot_de_passe, role) VALUES ($1, $2, $3, $4)
               ON CONFLICT (id) DO UPDATE SET email = $2, hash_mot_de_passe = $3, role = $4""",
            u.id, u.email.valeur, u.hash_mot_de_passe, u.role,
        )

    async def _un(self, condition: str, valeur: str) -> Utilisateur | None:
        r = await self.base.pool.fetchrow(f"SELECT id::text, email, hash_mot_de_passe, role FROM utilisateurs WHERE {condition}", valeur)
        return Utilisateur(r["id"], Email.de(r["email"]), r["hash_mot_de_passe"], r["role"]) if r else None
