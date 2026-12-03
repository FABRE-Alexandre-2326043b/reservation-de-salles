from dataclasses import dataclass


@dataclass(frozen=True)
class Demandeur:
    identifiant: str
    role: str
