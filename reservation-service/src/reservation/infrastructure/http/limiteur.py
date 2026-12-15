from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DecisionLimite:
    autorisee: bool
    limite: int
    restantes: int
    delai_reessai: int


class LimiteurHttp(Protocol):
    async def verifier_et_consumer(
        self, cle: str, limite: int, fenetre_secondes: int
    ) -> DecisionLimite: ...
