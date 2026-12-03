import asyncio
from dataclasses import replace
from datetime import datetime

from ...domain.jeton_rafraichissement import JetonRafraichissement
from ...application.ports import EtatRotationRefreshToken


class RefreshTokenRepositoryMemoire:
    def __init__(self) -> None:
        self._par_empreinte: dict[str, JetonRafraichissement] = {}
        self._verrou = asyncio.Lock()

    async def enregistrer(self, jeton: JetonRafraichissement) -> None:
        async with self._verrou:
            self._par_empreinte[jeton.empreinte] = jeton

    async def par_empreinte(
        self, empreinte: str
    ) -> JetonRafraichissement | None:
        async with self._verrou:
            return self._par_empreinte.get(empreinte)

    async def tourner(
        self,
        empreinte: str,
        successeur: JetonRafraichissement,
        maintenant: datetime,
    ) -> EtatRotationRefreshToken:
        async with self._verrou:
            jeton = self._par_empreinte.get(empreinte)
            if jeton is None:
                return EtatRotationRefreshToken.INCONNU
            if jeton.revoque_le is not None:
                return EtatRotationRefreshToken.REVOQUE
            if jeton.utilise_le is not None:
                self._revoquer_famille_sans_verrou(jeton.famille_id, maintenant)
                return EtatRotationRefreshToken.REUTILISE
            if jeton.expire_le <= maintenant:
                return EtatRotationRefreshToken.EXPIRE
            if (
                successeur.famille_id != jeton.famille_id
                or successeur.utilisateur_id != jeton.utilisateur_id
            ):
                raise ValueError("Le successeur doit rester dans la même famille.")

            self._par_empreinte[empreinte] = replace(
                jeton, utilise_le=maintenant
            )
            self._par_empreinte[successeur.empreinte] = successeur
            return EtatRotationRefreshToken.ROTATION_EFFECTUEE

    async def revoquer_famille(
        self, empreinte: str, maintenant: datetime
    ) -> None:
        async with self._verrou:
            jeton = self._par_empreinte.get(empreinte)
            if jeton is not None:
                self._revoquer_famille_sans_verrou(jeton.famille_id, maintenant)

    def _revoquer_famille_sans_verrou(
        self, famille_id: str, maintenant: datetime
    ) -> None:
        for empreinte, jeton in self._par_empreinte.items():
            if jeton.famille_id == famille_id and jeton.revoque_le is None:
                self._par_empreinte[empreinte] = replace(
                    jeton, revoque_le=maintenant
                )
