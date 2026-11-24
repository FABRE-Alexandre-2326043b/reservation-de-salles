from ...domain.modele import Utilisateur


class UtilisateurRepositoryMemoire:
    def __init__(self) -> None:
        self._par_id: dict[str, Utilisateur] = {}

    async def par_email(self, email: str) -> Utilisateur | None:
        return next((u for u in self._par_id.values() if u.email.valeur == email), None)

    async def par_id(self, id: str) -> Utilisateur | None:
        return self._par_id.get(id)

    async def enregistrer(self, u: Utilisateur) -> None:
        self._par_id[u.id] = u
