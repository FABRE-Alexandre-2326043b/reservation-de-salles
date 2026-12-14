import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from reservation.application.ReservationConfirmee import ReservationConfirmee
from reservation.application.ReservationSupprimee import ReservationSupprimee
from reservation.infrastructure.RabbitMQTopology import (
    MAX_ATTEMPTS,
    RETRY_COUNT_HEADER,
    RETRY_DELAYS_MS,
    RETRY_ROUTING_KEYS,
)
from reservation.infrastructure.RabbitMQWorker import (
    SCHEMA_PATH,
    SUPPRIMEE_SCHEMA_PATH,
    ReservationEventsWorker,
)

EVENT_PAYLOAD = {
    "id_evenement": "44e1eeef-9492-49e3-9204-eaf5eba93290",
    "date_evenement": "2026-12-14T10:00:00+00:00",
    "id_reservation": "2e9dd7b0-5b0d-4c54-92c7-8fa9f93d4fa5",
    "id_utilisateur": "5fc15d25-90b2-447b-86a0-70cb4793f999",
    "id_salle": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "nom_salle": "Salle Turing",
    "date_debut": "2026-12-14T11:00:00+01:00",
    "date_fin": "2026-12-14T12:00:00+01:00",
}
SUPPRIMEE_EVENT_PAYLOAD = {
    **EVENT_PAYLOAD,
    "id_evenement": "afa0ceaa-9ed1-4f4a-abec-8dfd3c21bb92",
}


def creer_message(
    payload: dict[str, object] | None = None,
    retry_count: int = 0,
    event_type: str = "ReservationConfirmee",
) -> SimpleNamespace:
    donnees = payload or EVENT_PAYLOAD
    return SimpleNamespace(
        body=json.dumps(donnees).encode("utf-8"),
        headers={
            "x-schema-version": 1,
            RETRY_COUNT_HEADER: retry_count,
        },
        content_type="application/json",
        content_encoding="utf-8",
        message_id=donnees["id_evenement"],
        type=event_type,
        priority=None,
        correlation_id=None,
        reply_to=None,
        timestamp=None,
        user_id=None,
        app_id=None,
        ack=AsyncMock(),
        reject=AsyncMock(),
        nack=AsyncMock(),
    )


def construire_worker(
    use_case: AsyncMock,
    use_case_supprimee: AsyncMock | None = None,
) -> tuple[ReservationEventsWorker, Mock]:
    topology = Mock()
    topology.retry_exchange.publish = AsyncMock()
    schema_confirmee = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator_confirmee = Draft202012Validator(
        schema_confirmee, format_checker=FormatChecker()
    )
    schema_supprimee = json.loads(
        SUPPRIMEE_SCHEMA_PATH.read_text(encoding="utf-8")
    )
    validator_supprimee = Draft202012Validator(
        schema_supprimee, format_checker=FormatChecker()
    )
    if use_case_supprimee is None:
        use_case_supprimee = Mock()
        use_case_supprimee.executer = AsyncMock()
    return (
        ReservationEventsWorker(
            Mock(),
            topology,
            use_case,
            validator_confirmee,
            use_case_supprimee,
            validator_supprimee,
        ),
        topology,
    )


async def test_message_conforme_est_execute_puis_acquitte():
    use_case = Mock()
    use_case.executer = AsyncMock()
    worker, _ = construire_worker(use_case)
    message = creer_message()

    await worker._traiter_message(message)

    use_case.executer.assert_awaited_once()
    evenement = use_case.executer.await_args.args[0]
    assert isinstance(evenement, ReservationConfirmee)
    assert evenement.id_evenement == EVENT_PAYLOAD["id_evenement"]
    message.ack.assert_awaited_once()
    message.reject.assert_not_awaited()


async def test_message_reservation_supprimee_est_valide_et_execute():
    use_case = Mock()
    use_case.executer = AsyncMock()
    use_case_supprimee = Mock()
    use_case_supprimee.executer = AsyncMock()
    worker, _ = construire_worker(use_case, use_case_supprimee)
    message = creer_message(
        SUPPRIMEE_EVENT_PAYLOAD,
        event_type="ReservationSupprimee",
    )

    await worker._traiter_supprimee_message(message)

    use_case.executer.assert_not_awaited()
    use_case_supprimee.executer.assert_awaited_once()
    evenement = use_case_supprimee.executer.await_args.args[0]
    assert isinstance(evenement, ReservationSupprimee)
    assert evenement.id_evenement == SUPPRIMEE_EVENT_PAYLOAD["id_evenement"]
    message.ack.assert_awaited_once()
    message.reject.assert_not_awaited()


async def test_message_supprime_invalide_est_rejete_sans_traitement():
    use_case = Mock()
    use_case.executer = AsyncMock()
    use_case_supprimee = Mock()
    use_case_supprimee.executer = AsyncMock()
    worker, _ = construire_worker(use_case, use_case_supprimee)
    message = creer_message(
        {**SUPPRIMEE_EVENT_PAYLOAD, "extra": "unexpected"},
        event_type="ReservationSupprimee",
    )

    await worker._traiter_supprimee_message(message)

    message.reject.assert_awaited_once_with(requeue=False)
    message.ack.assert_not_awaited()
    use_case_supprimee.executer.assert_not_awaited()


async def test_retry_reservation_supprimee_utilise_sa_file_ttl():
    use_case = Mock()
    use_case.executer = AsyncMock()
    use_case_supprimee = Mock()
    use_case_supprimee.executer = AsyncMock(
        side_effect=RuntimeError("panne simulée")
    )
    worker, topology = construire_worker(use_case, use_case_supprimee)
    message = creer_message(
        SUPPRIMEE_EVENT_PAYLOAD,
        event_type="ReservationSupprimee",
    )

    await worker._traiter_supprimee_message(message)

    topology.retry_exchange.publish.assert_awaited_once()
    assert (
        topology.retry_exchange.publish.await_args.kwargs["routing_key"]
        == f"{RETRY_ROUTING_KEYS['ReservationSupprimee']}.1"
    )
    message.ack.assert_awaited_once()


async def test_demarrer_consomme_les_deux_files_evenement():
    use_case = Mock()
    use_case.executer = AsyncMock()
    worker, topology = construire_worker(use_case)
    topology.event_queue.consume = AsyncMock()
    topology.supprimee_event_queue.consume = AsyncMock()

    await worker.demarrer()

    topology.event_queue.consume.assert_awaited_once_with(worker._traiter_message)
    topology.supprimee_event_queue.consume.assert_awaited_once_with(
        worker._traiter_supprimee_message
    )


@pytest.mark.parametrize(
    "message",
    [
        creer_message({**EVENT_PAYLOAD, "nom_salle": ""}),
        creer_message({**EVENT_PAYLOAD, "id_salle": "not-a-uuid"}),
        creer_message({**EVENT_PAYLOAD, "extra": "unexpected"}),
        SimpleNamespace(
            **{
                **vars(creer_message()),
                "headers": {"x-schema-version": 1, RETRY_COUNT_HEADER: 0},
                "message_id": "different-event-id",
            }
        ),
    ],
)
async def test_message_non_conforme_est_rejete_sans_tenter_le_traitement(message):
    use_case = Mock()
    use_case.executer = AsyncMock()
    worker, _ = construire_worker(use_case)

    await worker._traiter_message(message)

    message.reject.assert_awaited_once_with(requeue=False)
    message.ack.assert_not_awaited()
    use_case.executer.assert_not_awaited()


@pytest.mark.parametrize("retry_count", range(MAX_ATTEMPTS - 1))
async def test_echec_republie_avec_backoff_exponentiel_puis_ack(retry_count):
    use_case = Mock()
    use_case.executer = AsyncMock(side_effect=RuntimeError("panne simulée"))
    worker, topology = construire_worker(use_case)
    message = creer_message(retry_count=retry_count)

    await worker._traiter_message(message)

    topology.retry_exchange.publish.assert_awaited_once()
    retry_message = topology.retry_exchange.publish.await_args.args[0]
    assert retry_message.body == message.body
    assert retry_message.message_id == message.message_id
    assert retry_message.headers[RETRY_COUNT_HEADER] == retry_count + 1
    assert retry_message.delivery_mode.value == 2
    assert topology.retry_exchange.publish.await_args.kwargs["routing_key"].endswith(
        f".{retry_count + 1}"
    )
    assert RETRY_DELAYS_MS[retry_count] == 1000 * (2**retry_count)
    message.ack.assert_awaited_once()
    message.reject.assert_not_awaited()


async def test_cinquieme_echec_envoie_directement_le_message_en_file_de_rejet():
    use_case = Mock()
    use_case.executer = AsyncMock(side_effect=RuntimeError("panne simulée"))
    worker, topology = construire_worker(use_case)
    message = creer_message(retry_count=MAX_ATTEMPTS - 1)

    await worker._traiter_message(message)

    topology.retry_exchange.publish.assert_not_awaited()
    message.reject.assert_awaited_once_with(requeue=False)
    message.ack.assert_not_awaited()


async def test_retry_non_confirme_ne_ack_pas_le_message_et_le_requeue():
    use_case = Mock()
    use_case.executer = AsyncMock(side_effect=RuntimeError("panne simulée"))
    worker, topology = construire_worker(use_case)
    topology.retry_exchange.publish.side_effect = RuntimeError("broker unavailable")
    message = creer_message()

    await worker._traiter_message(message)

    message.nack.assert_awaited_once_with(requeue=True)
    message.ack.assert_not_awaited()
