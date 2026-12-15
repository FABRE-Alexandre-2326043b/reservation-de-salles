import asyncio
import math
import time
from collections.abc import Callable

from .limiteur import DecisionLimite, LimiteurHttp


class LimiteurMemoire(LimiteurHttp):
    def __init__(self, horloge: Callable[[], float] = time.monotonic) -> None:
        self._horloge = horloge
        self._compteurs: dict[str, tuple[int, float]] = {}
        self._verrou = asyncio.Lock()

    async def verifier_et_consumer(
        self, cle: str, limite: int, fenetre_secondes: int
    ) -> DecisionLimite:
        if limite < 1 or fenetre_secondes < 1:
            raise ValueError("La limite et la fenêtre doivent être positives.")

        async with self._verrou:
            maintenant = self._horloge()
            compteur, expiration = self._compteurs.get(
                cle, (0, maintenant + fenetre_secondes)
            )
            if maintenant >= expiration:
                compteur = 0
                expiration = maintenant + fenetre_secondes

            restantes = max(limite - compteur, 0)
            if restantes == 0:
                return DecisionLimite(
                    False,
                    limite,
                    0,
                    max(1, math.ceil(expiration - maintenant)),
                )

            compteur += 1
            self._compteurs[cle] = (compteur, expiration)
            return DecisionLimite(
                True,
                limite,
                limite - compteur,
                max(1, math.ceil(expiration - maintenant)),
            )
