from ..domain.jeton_rafraichissement import JetonRafraichissement
from .connexion import DUREE_REFRESH_TOKEN, JetonsConnexion
from .erreurs import JetonRafraichissementInvalide
from .ports import (
    EmetteurJetonAcces,
    EtatRotationRefreshToken,
    FabriqueJetonOpaque,
    GenerateurId,
    Horloge,
    RefreshTokenRepository,
    UtilisateurRepository,
)


class RafraichirJetons:
    def __init__(
        self,
        utilisateurs: UtilisateurRepository,
        emetteur: EmetteurJetonAcces,
        fabrique_opaque: FabriqueJetonOpaque,
        refresh_tokens: RefreshTokenRepository,
        ids: GenerateurId,
        horloge: Horloge,
    ) -> None:
        self.utilisateurs = utilisateurs
        self.emetteur = emetteur
        self.fabrique_opaque = fabrique_opaque
        self.refresh_tokens = refresh_tokens
        self.ids = ids
        self.horloge = horloge

    async def executer(self, valeur: str) -> JetonsConnexion:
        empreinte = self.fabrique_opaque.empreinte(valeur)
        precedent = await self.refresh_tokens.par_empreinte(empreinte)
        if precedent is None:
            raise JetonRafraichissementInvalide()

        maintenant = self.horloge.maintenant()
        opaque_suivant = self.fabrique_opaque.creer()
        successeur = JetonRafraichissement(
            id=self.ids.nouveau(),
            famille_id=precedent.famille_id,
            utilisateur_id=precedent.utilisateur_id,
            empreinte=opaque_suivant.empreinte,
            expire_le=maintenant + DUREE_REFRESH_TOKEN,
        )
        resultat = await self.refresh_tokens.tourner(
            empreinte, successeur, maintenant
        )
        if resultat is not EtatRotationRefreshToken.ROTATION_EFFECTUEE:
            raise JetonRafraichissementInvalide()

        utilisateur = await self.utilisateurs.par_id(precedent.utilisateur_id)
        if utilisateur is None:
            await self.refresh_tokens.revoquer_famille(empreinte, maintenant)
            raise JetonRafraichissementInvalide()

        return JetonsConnexion(
            self.emetteur.emettre(utilisateur),
            opaque_suivant.valeur,
            900,
        )


class Deconnecter:
    def __init__(
        self,
        fabrique_opaque: FabriqueJetonOpaque,
        refresh_tokens: RefreshTokenRepository,
        horloge: Horloge,
    ) -> None:
        self.fabrique_opaque = fabrique_opaque
        self.refresh_tokens = refresh_tokens
        self.horloge = horloge

    async def executer(self, valeur: str) -> None:
        empreinte = self.fabrique_opaque.empreinte(valeur)
        await self.refresh_tokens.revoquer_famille(
            empreinte, self.horloge.maintenant()
        )
