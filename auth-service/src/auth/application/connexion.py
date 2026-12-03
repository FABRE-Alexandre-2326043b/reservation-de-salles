from dataclasses import dataclass
from datetime import timedelta

from .erreurs import IdentifiantsInvalides
from .ports import (
    EmetteurJetonAcces,
    FabriqueJetonOpaque,
    GenerateurId,
    HacheurMotDePasse,
    Horloge,
    RefreshTokenRepository,
    UtilisateurRepository,
)
from ..domain.jeton_rafraichissement import JetonRafraichissement

DUREE_REFRESH_TOKEN = timedelta(days=30)


@dataclass(frozen=True)
class JetonsConnexion:
    jeton_acces: str
    jeton_rafraichissement: str
    expire_dans: int


class Connexion:
    def __init__(
        self,
        utilisateurs: UtilisateurRepository,
        hacheur: HacheurMotDePasse,
        emetteur: EmetteurJetonAcces,
        fabrique_opaque: FabriqueJetonOpaque,
        refresh_tokens: RefreshTokenRepository,
        ids: GenerateurId,
        horloge: Horloge,
    ) -> None:
        self.utilisateurs = utilisateurs
        self.hacheur = hacheur
        self.emetteur = emetteur
        self.fabrique_opaque = fabrique_opaque
        self.refresh_tokens = refresh_tokens
        self.ids = ids
        self.horloge = horloge

    async def executer(self, email: str, mot_de_passe: str) -> JetonsConnexion:
        utilisateur = await self.utilisateurs.par_email(email.strip().lower())
        if utilisateur is None or not await self.hacheur.verifier(
            utilisateur.hash_mot_de_passe, mot_de_passe
        ):
            raise IdentifiantsInvalides()

        jeton_opaque = self.fabrique_opaque.creer()
        jeton_acces = self.emetteur.emettre(utilisateur)
        maintenant = self.horloge.maintenant()
        await self.refresh_tokens.enregistrer(
            JetonRafraichissement(
                id=self.ids.nouveau(),
                famille_id=self.ids.nouveau(),
                utilisateur_id=utilisateur.id,
                empreinte=jeton_opaque.empreinte,
                expire_le=maintenant + DUREE_REFRESH_TOKEN,
            )
        )
        return JetonsConnexion(jeton_acces, jeton_opaque.valeur, 900)
