"""Doublures réutilisables dans les tests de cas d'usage."""

from datetime import datetime


class HorlogeFixe:
    def __init__(self, instant: datetime):
        self.instant = instant

    def maintenant(self) -> datetime:
        return self.instant


class IdsSequentiels:
    def __init__(self, prefixe: str):
        self.prefixe, self.n = prefixe, 0

    def nouveau(self) -> str:
        self.n += 1
        return f"{self.prefixe}-{self.n:03d}"


class UuidsSequentiels:
    """UUID prévisibles, pour les tests HTTP dont les routes valident le format UUID."""

    def __init__(self, chiffre: str):
        self.chiffre, self.n = chiffre, 0

    def nouveau(self) -> str:
        self.n += 1
        return f"{self.chiffre * 8}-0000-4000-8000-{self.n:012d}"
