from ..domain.modele import Email, EmailDejaUtilise, Utilisateur
from .ports import GenerateurId, HacheurMotDePasse, PolitiqueRoles, UtilisateurRepository


class Inscrire:
    def __init__(self, utilisateurs: UtilisateurRepository, hacheur: HacheurMotDePasse, ids: GenerateurId, roles: PolitiqueRoles):
        self.utilisateurs, self.hacheur, self.ids, self.roles = utilisateurs, hacheur, ids, roles

    async def executer(self, email: str, mot_de_passe: str) -> Utilisateur:
        e = Email.de(email)
        if await self.utilisateurs.par_email(e.valeur):
            raise EmailDejaUtilise()
        u = Utilisateur(self.ids.nouveau(), e, await self.hacheur.hacher(mot_de_passe), self.roles.role_initial(e.valeur))
        await self.utilisateurs.enregistrer(u)
        return u
