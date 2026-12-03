import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from auth.application.connexion import DUREE_REFRESH_TOKEN
from auth.application.erreurs import JetonRafraichissementInvalide
from auth.application.rafraichissement import Deconnecter, RafraichirJetons
from auth.domain.jeton_rafraichissement import JetonRafraichissement
from auth.domain.modele import Email, Utilisateur
from auth.infrastructure.crypto.jetons import FabriqueJetonOpaqueAleatoire
from auth.infrastructure.memoire.refresh_tokens import RefreshTokenRepositoryMemoire
from auth.infrastructure.memoire.repositories_memoire import UtilisateurRepositoryMemoire

MAINTENANT = datetime(2026, 12, 3, 12, tzinfo=UTC)
UTILISATEUR_ID = "5fc15d25-90b2-447b-86a0-70cb4793f999"
FAMILLE_ID = "famille-1"


class HorlogeFixe:
    def maintenant(self) -> datetime:
        return MAINTENANT


class GenerateurIds:
    def __init__(self) -> None:
        self._index = 0

    def nouveau(self) -> str:
        self._index += 1
        return f"id-{self._index}"


class EmetteurFactice:
    def emettre(self, utilisateur: Utilisateur) -> str:
        return f"access:{utilisateur.id}"


class CasRafraichissement:
    def __init__(self):
        self.utilisateurs = UtilisateurRepositoryMemoire()
        self.utilisateur = Utilisateur(
            UTILISATEUR_ID,
            Email.de("ada@example.com"),
            "hash",
            "admin",
        )
        self.utilisateurs._par_id[self.utilisateur.id] = self.utilisateur
        self.depot = RefreshTokenRepositoryMemoire()
        self.fabrique = FabriqueJetonOpaqueAleatoire()
        self.ids = GenerateurIds()
        self.horloge = HorlogeFixe()
        self.ancien_jeton = "refresh-initial"
        self.empreinte_ancienne = self.fabrique.empreinte(self.ancien_jeton)
        self.ancien_enregistre = JetonRafraichissement(
            id="id-initial",
            famille_id=FAMILLE_ID,
            utilisateur_id=self.utilisateur.id,
            empreinte=self.empreinte_ancienne,
            expire_le=MAINTENANT + timedelta(days=1),
        )
        self.rafraichir = RafraichirJetons(
            self.utilisateurs,
            EmetteurFactice(),
            self.fabrique,
            self.depot,
            self.ids,
            self.horloge,
        )

    async def initialiser(self) -> None:
        await self.depot.enregistrer(self.ancien_enregistre)


async def test_rotation_marque_ancien_et_cree_successeur_dans_la_meme_famille():
    cas = CasRafraichissement()
    await cas.initialiser()

    jetons = await cas.rafraichir.executer(cas.ancien_jeton)

    ancien = await cas.depot.par_empreinte(cas.empreinte_ancienne)
    suivant = await cas.depot.par_empreinte(
        cas.fabrique.empreinte(jetons.jeton_rafraichissement)
    )
    assert jetons.jeton_acces == f"access:{UTILISATEUR_ID}"
    assert jetons.jeton_rafraichissement != cas.ancien_jeton
    assert ancien is not None and ancien.utilise_le == MAINTENANT
    assert suivant is not None
    assert suivant.famille_id == FAMILLE_ID
    assert suivant.utilisateur_id == UTILISATEUR_ID
    assert suivant.expire_le == MAINTENANT + DUREE_REFRESH_TOKEN


async def test_reutilisation_revoque_toute_la_famille_et_est_refusee():
    cas = CasRafraichissement()
    await cas.initialiser()
    premiere_rotation = await cas.rafraichir.executer(cas.ancien_jeton)
    empreinte_suivante = cas.fabrique.empreinte(
        premiere_rotation.jeton_rafraichissement
    )

    with pytest.raises(JetonRafraichissementInvalide):
        await cas.rafraichir.executer(cas.ancien_jeton)

    ancien = await cas.depot.par_empreinte(cas.empreinte_ancienne)
    suivant = await cas.depot.par_empreinte(empreinte_suivante)
    assert ancien is not None and ancien.revoque_le == MAINTENANT
    assert suivant is not None and suivant.revoque_le == MAINTENANT
    with pytest.raises(JetonRafraichissementInvalide):
        await cas.rafraichir.executer(premiere_rotation.jeton_rafraichissement)


async def test_jeton_expire_est_refuse_sans_etre_consomme():
    cas = CasRafraichissement()
    await cas.depot.enregistrer(
        JetonRafraichissement(
            id="id-expire",
            famille_id=FAMILLE_ID,
            utilisateur_id=UTILISATEUR_ID,
            empreinte=cas.empreinte_ancienne,
            expire_le=MAINTENANT,
        )
    )

    with pytest.raises(JetonRafraichissementInvalide):
        await cas.rafraichir.executer(cas.ancien_jeton)

    expire = await cas.depot.par_empreinte(cas.empreinte_ancienne)
    assert expire is not None
    assert expire.utilise_le is None


async def test_jeton_inconnu_et_revoque_sont_refuses():
    cas = CasRafraichissement()
    await cas.initialiser()
    with pytest.raises(JetonRafraichissementInvalide):
        await cas.rafraichir.executer("jeton-inconnu-é")

    await cas.depot.revoquer_famille(cas.empreinte_ancienne, MAINTENANT)
    with pytest.raises(JetonRafraichissementInvalide):
        await cas.rafraichir.executer(cas.ancien_jeton)


async def test_deconnexion_revoque_la_famille_du_jeton_presente():
    cas = CasRafraichissement()
    await cas.initialiser()
    rotation = await cas.rafraichir.executer(cas.ancien_jeton)
    deconnecter = Deconnecter(cas.fabrique, cas.depot, cas.horloge)

    await deconnecter.executer(rotation.jeton_rafraichissement)

    ancien = await cas.depot.par_empreinte(cas.empreinte_ancienne)
    suivant = await cas.depot.par_empreinte(
        cas.fabrique.empreinte(rotation.jeton_rafraichissement)
    )
    assert ancien is not None and ancien.revoque_le == MAINTENANT
    assert suivant is not None and suivant.revoque_le == MAINTENANT
    with pytest.raises(JetonRafraichissementInvalide):
        await cas.rafraichir.executer(rotation.jeton_rafraichissement)


async def test_deux_rotations_concurrentes_n_ont_qu_un_succes():
    cas = CasRafraichissement()
    await cas.initialiser()

    resultats = await asyncio.gather(
        cas.rafraichir.executer(cas.ancien_jeton),
        cas.rafraichir.executer(cas.ancien_jeton),
        return_exceptions=True,
    )

    assert sum(not isinstance(resultat, Exception) for resultat in resultats) == 1
    assert sum(
        isinstance(resultat, JetonRafraichissementInvalide)
        for resultat in resultats
    ) == 1
