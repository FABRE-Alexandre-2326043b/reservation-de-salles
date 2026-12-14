from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from reservation.application.NotifierReservationConfirmee import (
    NotifierReservationConfirmee,
)
from reservation.application.NotifierReservationSupprimee import (
    NotifierReservationSupprimee,
)
from reservation.application.ReservationConfirmee import ReservationConfirmee
from reservation.application.ReservationSupprimee import ReservationSupprimee
from reservation.infrastructure.NotificationAleatoire import NotificationAleatoire
from reservation.infrastructure.MemoryEvenementTraiteAdapter import (
    MemoryEvenementTraiteAdapter,
)
from tests.unit.doublures import HorlogeFixe

HORLOGE_FIXE = HorlogeFixe(datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc))


def evenement() -> ReservationConfirmee:
    return ReservationConfirmee(
        id_evenement="event-1",
        date_evenement="2026-12-14T10:00:00+00:00",
        id_reservation="reservation-1",
        id_utilisateur="user-1",
        id_salle="room-1",
        nom_salle="Salle Turing",
        date_debut="2026-12-14T11:00:00+01:00",
        date_fin="2026-12-14T12:00:00+01:00",
    )


def evenement_supprime() -> ReservationSupprimee:
    return ReservationSupprimee(
        id_evenement="event-delete-1",
        date_evenement="2026-12-14T10:00:00+00:00",
        id_reservation="reservation-1",
        id_utilisateur="user-1",
        id_salle="room-1",
        nom_salle="Salle Turing",
        date_debut="2026-12-14T11:00:00+01:00",
        date_fin="2026-12-14T12:00:00+01:00",
    )


async def test_use_case_delegue_la_notification_via_le_port():
    port = AsyncMock()
    registre = MemoryEvenementTraiteAdapter()
    use_case = NotifierReservationConfirmee(port, registre)
    event = evenement()
    instant = HORLOGE_FIXE.maintenant()

    await use_case.executer(event, instant)

    port.notifier.assert_awaited_once_with(event)
    assert await registre.est_traite(event.id_evenement)
    assert registre._evenements_traites[event.id_evenement] == instant


async def test_meme_evenement_execute_deux_fois_ne_produit_qu_un_effet():
    port = AsyncMock()
    registre = MemoryEvenementTraiteAdapter()
    use_case = NotifierReservationConfirmee(port, registre)
    event = evenement()
    instant = HORLOGE_FIXE.maintenant()

    await use_case.executer(event, instant)
    await use_case.executer(event, instant)

    port.notifier.assert_awaited_once_with(event)
    assert await registre.est_traite(event.id_evenement)


async def test_echec_effet_ne_marque_pas_levenement_et_le_laissent_rejouable():
    port = AsyncMock()
    port.notifier = AsyncMock(
        side_effect=[RuntimeError("échec temporaire"), None]
    )
    registre = MemoryEvenementTraiteAdapter()
    use_case = NotifierReservationConfirmee(port, registre)
    event = evenement()
    instant = HORLOGE_FIXE.maintenant()

    with pytest.raises(RuntimeError, match="échec temporaire"):
        await use_case.executer(event, instant)
    assert not await registre.est_traite(event.id_evenement)

    await use_case.executer(event, instant)

    assert port.notifier.await_count == 2
    assert await registre.est_traite(event.id_evenement)


async def test_evenement_supprime_traite_deux_fois_ne_produit_qu_un_effet():
    port = AsyncMock()
    registre = MemoryEvenementTraiteAdapter()
    use_case = NotifierReservationSupprimee(port, registre)
    event = evenement_supprime()
    instant = HORLOGE_FIXE.maintenant()

    await use_case.executer(event, instant)
    await use_case.executer(event, instant)

    port.notifier.assert_awaited_once_with(event)
    assert await registre.est_traite(event.id_evenement)


async def test_decorateur_simule_un_echec_aleatoire():
    port = AsyncMock()
    adapter = NotificationAleatoire(port, taux_echec=0.5, tirage=lambda: 0.1)

    with pytest.raises(RuntimeError, match="Échec simulé"):
        await adapter.notifier(evenement())

    port.notifier.assert_not_awaited()


async def test_decorateur_delegue_quand_le_tirage_est_un_succes():
    port = AsyncMock()
    adapter = NotificationAleatoire(port, taux_echec=0.5, tirage=lambda: 0.9)
    event = evenement()

    await adapter.notifier(event)

    port.notifier.assert_awaited_once_with(event)


def test_taux_echec_hors_intervalle_est_refuse():
    with pytest.raises(ValueError, match="NOTIFICATION_FAILURE_RATE"):
        NotificationAleatoire(AsyncMock(), taux_echec=1.1)
