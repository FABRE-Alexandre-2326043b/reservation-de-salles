from datetime import UTC, datetime, timedelta

import pytest

from auth.application.connexion import Connexion
from auth.application.erreurs import IdentifiantsInvalides
from auth.application.ports import JetonOpaque
from auth.domain.jeton_rafraichissement import JetonRafraichissement
from auth.domain.modele import Email, Utilisateur


class DepotUtilisateurs:
    def __init__(self, utilisateur: Utilisateur | None):
        self.utilisateur = utilisateur

    async def par_email(self, email: str) -> Utilisateur | None:
        if self.utilisateur and self.utilisateur.email.valeur == email:
            return self.utilisateur
        return None


class HacheurFactice:
    async def verifier(self, empreinte: str, mot_de_passe: str) -> bool:
        return empreinte == f"hash:{mot_de_passe}"


class EmetteurFactice:
    def emettre(self, utilisateur: Utilisateur) -> str:
        return f"access:{utilisateur.id}"


class FabriqueOpaqueFactice:
    def creer(self) -> JetonOpaque:
        return JetonOpaque("refresh-brut", "empreinte-sha256")

    def empreinte(self, valeur: str) -> str:
        return "empreinte-sha256"


class DepotRefreshFactice:
    def __init__(self) -> None:
        self.enregistres: list[JetonRafraichissement] = []

    async def enregistrer(self, jeton: JetonRafraichissement) -> None:
        self.enregistres.append(jeton)


class GenerateurIds:
    def __init__(self) -> None:
        self._index = 0

    def nouveau(self) -> str:
        self._index += 1
        return f"id-{self._index}"


class HorlogeFixe:
    def maintenant(self) -> datetime:
        return datetime(2026, 12, 3, 12, tzinfo=UTC)


def utilisateur() -> Utilisateur:
    return Utilisateur(
        "5fc15d25-90b2-447b-86a0-70cb4793f999",
        Email.de("ada@example.com"),
        "hash:correct horse battery",
        "admin",
    )


async def test_connexion_verifie_le_mot_de_passe_et_persiste_empreinte_refresh():
    user = utilisateur()
    depot_refresh = DepotRefreshFactice()
    cas = Connexion(
        DepotUtilisateurs(user),
        HacheurFactice(),
        EmetteurFactice(),
        FabriqueOpaqueFactice(),
        depot_refresh,
        GenerateurIds(),
        HorlogeFixe(),
    )

    resultat = await cas.executer("Ada@Example.com", "correct horse battery")

    assert resultat.jeton_acces == f"access:{user.id}"
    assert resultat.jeton_rafraichissement == "refresh-brut"
    assert resultat.expire_dans == 900
    assert len(depot_refresh.enregistres) == 1
    enregistre = depot_refresh.enregistres[0]
    assert enregistre.utilisateur_id == user.id
    assert enregistre.empreinte == "empreinte-sha256"
    assert enregistre.famille_id == "id-2"
    assert enregistre.expire_le == HorlogeFixe().maintenant() + timedelta(days=30)


@pytest.mark.parametrize(
    ("depot", "mot_de_passe"),
    [
        (DepotUtilisateurs(None), "correct horse battery"),
        (DepotUtilisateurs(utilisateur()), "wrong password"),
    ],
)
async def test_email_inconnu_et_mauvais_mot_de_passe_meme_erreur(
    depot: DepotUtilisateurs, mot_de_passe: str
):
    cas = Connexion(
        depot,
        HacheurFactice(),
        EmetteurFactice(),
        FabriqueOpaqueFactice(),
        DepotRefreshFactice(),
        GenerateurIds(),
        HorlogeFixe(),
    )

    with pytest.raises(IdentifiantsInvalides) as erreur:
        await cas.executer("ada@example.com", mot_de_passe)

    assert erreur.value.code == "identifiants-invalides"
    assert str(erreur.value) == "E-mail ou mot de passe invalide."
