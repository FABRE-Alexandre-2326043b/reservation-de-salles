from datetime import datetime, timezone
from uuid import UUID

import pytest

from reservation.application.AddReservation import AddReservation
from reservation.application.Demandeur import Demandeur
from reservation.domain.CreneauIndisponible import CreneauIndisponible
from reservation.domain.Salle import Salle
from reservation.infrastructure.MemoryAdapter import MemoryAdapter
from reservation.infrastructure.MemoryPublisher import MemoryPublisher
from reservation.infrastructure.MemorySalleAdapter import MemorySalleAdapter
from tests.unit.doublures import HorlogeFixe, IdsSequentiels

INSTANT_FIXE = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)


def construire_ajout(publicateur: MemoryPublisher) -> AddReservation:
    salle = Salle("salle-1", "Salle Turing", 8)
    return AddReservation(
        MemoryAdapter(),
        MemorySalleAdapter([salle]),
        IdsSequentiels("reservation"),
        publicateur,
    )


async def test_confirme_reservation_et_publie_un_evenement_complet():
    publicateur = MemoryPublisher()
    ajout = construire_ajout(publicateur)
    horloge = HorlogeFixe(INSTANT_FIXE)

    reservation = await ajout.execute(
        "salle-1",
        "membre-1",
        "2026-12-14T11:00:00+01:00",
        "2026-12-14T12:00:00+01:00",
        Demandeur("membre-1", "membre"),
        horloge.maintenant(),
    )

    assert len(publicateur.events) == 1
    evenement = publicateur.events[0]
    assert UUID(evenement.id_evenement)
    assert datetime.fromisoformat(evenement.date_evenement) == INSTANT_FIXE
    assert evenement.id_reservation == reservation.reservation_id
    assert evenement.id_utilisateur == "membre-1"
    assert evenement.id_salle == "salle-1"
    assert evenement.nom_salle == "Salle Turing"
    assert evenement.date_debut == "2026-12-14T11:00:00+01:00"
    assert evenement.date_fin == "2026-12-14T12:00:00+01:00"


async def test_reservation_refusee_ne_publie_aucun_evenement():
    publicateur = MemoryPublisher()
    ajout = construire_ajout(publicateur)
    demandeur = Demandeur("membre-1", "membre")
    horloge = HorlogeFixe(INSTANT_FIXE)

    await ajout.execute(
        "salle-1",
        "membre-1",
        "2026-12-14T11:00:00+01:00",
        "2026-12-14T12:00:00+01:00",
        demandeur,
        horloge.maintenant(),
    )

    with pytest.raises(CreneauIndisponible):
        await ajout.execute(
            "salle-1",
            "membre-2",
            "2026-12-14T11:30:00+01:00",
            "2026-12-14T12:30:00+01:00",
            Demandeur("membre-2", "membre"),
            horloge.maintenant(),
        )

    assert len(publicateur.events) == 1
