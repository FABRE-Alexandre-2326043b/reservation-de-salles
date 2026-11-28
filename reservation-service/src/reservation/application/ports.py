from typing import Protocol


class GenerateurId(Protocol):
    def nouveau(self) -> str: ...
