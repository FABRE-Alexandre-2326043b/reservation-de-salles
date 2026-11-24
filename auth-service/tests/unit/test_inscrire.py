import pytest

from auth.application.cas_usage import Inscrire
from auth.domain.modele import EmailDejaUtilise, EmailInvalide
from auth.infrastructure.memoire.repositories_memoire import UtilisateurRepositoryMemoire
from auth.infrastructure.systeme.systeme import GenerateurUuid, RolesParConfiguration


class HacheurFactice:
    async def hacher(self, m: str) -> str:
        return f"hash({m})"

    async def verifier(self, h: str, m: str) -> bool:
        return h == f"hash({m})"


def inscrire() -> Inscrire:
    return Inscrire(UtilisateurRepositoryMemoire(), HacheurFactice(), GenerateurUuid(), RolesParConfiguration())


async def test_normalise_l_email_et_hache_le_mot_de_passe():
    u = await inscrire().executer("Ada@Exemple.fr", "correct horse battery")
    assert u.email.valeur == "ada@exemple.fr" and u.hash_mot_de_passe != "correct horse battery"


async def test_refuse_doublon_et_email_invalide():
    cas = inscrire()
    await cas.executer("ada@exemple.fr", "correct horse battery")
    with pytest.raises(EmailDejaUtilise):
        await cas.executer("ADA@exemple.fr", "x" * 12)
    with pytest.raises(EmailInvalide):
        await cas.executer("pas-un-email", "x" * 12)
