import asyncio

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError


class HacheurArgon2:
    """Argon2id, paramètres par défaut d'argon2-cffi (RFC 9106 : t=3, m=64 Mio, p=4).
    Le calcul est volontairement coûteux : on l'exécute dans un thread pour ne pas bloquer
    la boucle d'événements pendant ce temps."""

    def __init__(self) -> None:
        self._ph = PasswordHasher()

    async def hacher(self, mot_de_passe: str) -> str:
        return await asyncio.to_thread(self._ph.hash, mot_de_passe)

    async def verifier(self, hash: str, mot_de_passe: str) -> bool:
        try:
            return await asyncio.to_thread(self._ph.verify, hash, mot_de_passe)
        except VerifyMismatchError:
            return False
