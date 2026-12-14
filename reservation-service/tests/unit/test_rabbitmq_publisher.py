import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock, patch

import aio_pika
import pytest

from reservation.application.ReservationConfirmee import ReservationConfirmee
from reservation.application.ReservationSupprimee import ReservationSupprimee
from reservation.infrastructure.RabbitMQPublisher import (
    RabbitMQPublisher,
)
from reservation.infrastructure.RabbitMQTopology import (
    CONSUMER_QUEUE,
    EXCHANGE_NAME,
    EVENT_ROUTING_KEYS,
    MAX_ATTEMPTS,
    REJECTED_EXCHANGE_NAME,
    REJECTED_QUEUE,
    RETRY_COUNT_HEADER,
    RETRY_DELAYS_MS,
    RETRY_EXCHANGE_NAME,
    SUPPRIMEE_CONSUMER_QUEUE,
    declarer_topologie,
)


def evenement_test() -> ReservationConfirmee:
    return ReservationConfirmee(
        id_evenement="event-uuid",
        date_evenement="2026-12-14T10:00:00+00:00",
        id_reservation="reservation-uuid",
        id_utilisateur="user-uuid",
        id_salle="room-uuid",
        nom_salle="Salle Turing",
        date_debut="2026-12-14T11:00:00+01:00",
        date_fin="2026-12-14T12:00:00+01:00",
    )


async def test_connecter_active_publisher_confirms_et_declare_topologie():
    connection = Mock()
    connection.channel = AsyncMock()
    topology = Mock()

    with patch(
        "reservation.infrastructure.RabbitMQPublisher.aio_pika.connect_robust",
        new_callable=AsyncMock,
        return_value=connection,
    ) as connect:
        with patch(
            "reservation.infrastructure.RabbitMQPublisher.declarer_topologie",
            new_callable=AsyncMock,
            return_value=topology,
        ) as declare:
            await RabbitMQPublisher.connecter("amqp://guest:guest@localhost/")

    connect.assert_awaited_once_with("amqp://guest:guest@localhost/", timeout=10)
    connection.channel.assert_awaited_once_with(
        publisher_confirms=True,
        on_return_raises=True,
    )
    declare.assert_awaited_once_with(connection.channel.return_value)


async def test_topologie_declare_exchange_queues_durables_et_retry_ttl():
    channel = Mock()
    exchanges = [AsyncMock() for _ in range(3)]
    queues = [AsyncMock() for _ in range(3 + 2 * len(RETRY_DELAYS_MS))]
    channel.declare_exchange = AsyncMock(side_effect=exchanges)
    channel.declare_queue = AsyncMock(side_effect=queues)

    await declarer_topologie(channel)

    assert [
        appel.args[0] for appel in channel.declare_exchange.await_args_list
    ] == [EXCHANGE_NAME, RETRY_EXCHANGE_NAME, REJECTED_EXCHANGE_NAME]
    assert all(
        appel.kwargs["durable"]
        for appel in channel.declare_exchange.await_args_list
    )
    assert [
        appel.args[0] for appel in channel.declare_queue.await_args_list
    ] == [
        REJECTED_QUEUE,
        CONSUMER_QUEUE,
        SUPPRIMEE_CONSUMER_QUEUE,
        *[f"notification-service.reservation-confirmee.retry.{n}" for n in range(1, MAX_ATTEMPTS)],
        *[f"notification-service.reservation-supprimee.retry.{n}" for n in range(1, MAX_ATTEMPTS)],
    ]
    assert channel.declare_queue.await_args_list[1].kwargs["arguments"] == {
        "x-dead-letter-exchange": REJECTED_EXCHANGE_NAME,
        "x-dead-letter-routing-key": "notification-service.reservation-confirmee.v1",
    }
    assert channel.declare_queue.await_args_list[2].kwargs["arguments"] == {
        "x-dead-letter-exchange": REJECTED_EXCHANGE_NAME,
        "x-dead-letter-routing-key": "notification-service.reservation-supprimee.v1",
    }
    assert [
        appel.kwargs["routing_key"]
        for appel in queues[0].bind.await_args_list
    ] == [
        "notification-service.reservation-confirmee.v1",
        "notification-service.reservation-supprimee.v1",
    ]
    assert [
        appel.kwargs["arguments"]["x-message-ttl"]
        for appel in channel.declare_queue.await_args_list[3:]
    ] == [*RETRY_DELAYS_MS, *RETRY_DELAYS_MS]
    assert queues[1].bind.await_args.kwargs["routing_key"] == EVENT_ROUTING_KEYS[
        "ReservationConfirmee"
    ]
    assert queues[2].bind.await_args.kwargs["routing_key"] == EVENT_ROUTING_KEYS[
        "ReservationSupprimee"
    ]


async def test_publier_envoie_message_persistant_identifie_et_confirme():
    exchange = Mock()
    exchange.publish = AsyncMock(return_value=object())
    topology = Mock(event_exchange=exchange)
    publisher = RabbitMQPublisher(Mock(), topology)
    evenement = evenement_test()

    await publisher.publier(evenement)

    exchange.publish.assert_awaited_once()
    message = exchange.publish.await_args.args[0]
    assert json.loads(message.body) == {
        "id_evenement": "event-uuid",
        "date_evenement": "2026-12-14T10:00:00+00:00",
        "id_reservation": "reservation-uuid",
        "id_utilisateur": "user-uuid",
        "id_salle": "room-uuid",
        "nom_salle": "Salle Turing",
        "date_debut": "2026-12-14T11:00:00+01:00",
        "date_fin": "2026-12-14T12:00:00+01:00",
    }
    assert message.content_type == "application/json"
    assert message.delivery_mode == aio_pika.DeliveryMode.PERSISTENT
    assert message.message_id == evenement.id_evenement
    assert message.type == "ReservationConfirmee"
    assert message.timestamp == datetime(
        2026, 12, 14, 10, 0, tzinfo=timezone.utc
    )
    assert message.headers == {
        "x-schema-version": 1,
        RETRY_COUNT_HEADER: 0,
    }
    assert exchange.publish.await_args.kwargs == {
        "routing_key": EVENT_ROUTING_KEYS["ReservationConfirmee"],
        "mandatory": True,
    }


async def test_publier_reservation_supprimee_sur_sa_cle_de_routage():
    exchange = Mock()
    exchange.publish = AsyncMock(return_value=object())
    publisher = RabbitMQPublisher(Mock(), Mock(event_exchange=exchange))
    evenement = ReservationSupprimee(
        id_evenement="event-delete",
        date_evenement="2026-12-14T10:00:00+00:00",
        id_reservation="reservation-uuid",
        id_utilisateur="user-uuid",
        id_salle="room-uuid",
        nom_salle="Salle Turing",
        date_debut="2026-12-14T11:00:00+01:00",
        date_fin="2026-12-14T12:00:00+01:00",
    )

    await publisher.publier(evenement)

    message = exchange.publish.await_args.args[0]
    assert message.type == "ReservationSupprimee"
    assert message.message_id == evenement.id_evenement
    assert json.loads(message.body)["id_reservation"] == "reservation-uuid"
    assert exchange.publish.await_args.kwargs == {
        "routing_key": EVENT_ROUTING_KEYS["ReservationSupprimee"],
        "mandatory": True,
    }


async def test_publier_propage_une_absence_de_confirmation():
    exchange = Mock()
    exchange.publish = AsyncMock(side_effect=RuntimeError("broker unavailable"))
    publisher = RabbitMQPublisher(Mock(), Mock(event_exchange=exchange))

    with pytest.raises(RuntimeError, match="broker unavailable"):
        await publisher.publier(evenement_test())
