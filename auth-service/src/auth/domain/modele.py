"""Domaine de l'authentification."""

import re
from dataclasses import dataclass
from typing import Literal

# Rôles à adapter au sujet (ex. "membre", "organisateur").
Role = Literal["membre", "admin"]


class ErreurAuth(Exception):
    code = "erreur-auth"


class EmailInvalide(ErreurAuth):
    code = "email-invalide"

    def __init__(self, valeur: str):
        super().__init__(f"Adresse e-mail invalide : {valeur}")


class EmailDejaUtilise(ErreurAuth):
    code = "email-deja-utilise"

    def __init__(self):
        super().__init__("Adresse e-mail déjà utilisée")


@dataclass(frozen=True)
class Email:
    valeur: str

    @staticmethod
    def de(brut: str) -> "Email":
        v = brut.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", v):
            raise EmailInvalide(brut)
        return Email(v)


@dataclass(frozen=True)
class Utilisateur:
    id: str
    email: Email
    hash_mot_de_passe: str
    role: Role
