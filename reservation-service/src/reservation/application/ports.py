from datetime import datetime
from typing import Protocol


class GenerateurId(Protocol):
    def nouveau(self) -> str: ...


class Horloge(Protocol):
    def maintenant(self) -> datetime: ...
