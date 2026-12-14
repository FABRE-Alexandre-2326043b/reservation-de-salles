from dataclasses import dataclass

import aio_pika
from aio_pika.abc import AbstractExchange, AbstractQueue, AbstractRobustChannel

EXCHANGE_NAME = "reservation.events"
EXCHANGE_TYPE = aio_pika.ExchangeType.TOPIC
ROUTING_KEY = "reservation.confirmee.v1"
SUPPRIMEE_ROUTING_KEY = "reservation.supprimee.v1"
EVENT_ROUTING_KEYS = {
    "ReservationConfirmee": ROUTING_KEY,
    "ReservationSupprimee": SUPPRIMEE_ROUTING_KEY,
}
CONSUMER_QUEUE = "notification-service.reservation-confirmee.v1"
SUPPRIMEE_CONSUMER_QUEUE = "notification-service.reservation-supprimee.v1"

RETRY_EXCHANGE_NAME = "reservation.events.retry"
REJECTED_EXCHANGE_NAME = "reservation.events.rejected"
REJECTED_ROUTING_KEY = "notification-service.reservation-confirmee.v1"
REJECTED_QUEUE = "notification-service.reservation-confirmee.dlq"
SUPPRIMEE_REJECTED_ROUTING_KEY = "notification-service.reservation-supprimee.v1"

RETRY_COUNT_HEADER = "x-retry-count"
MAX_ATTEMPTS = 5
RETRY_DELAYS_MS = (1000, 2000, 4000, 8000)
RETRY_ROUTING_KEYS = {
    "ReservationConfirmee": "notification-service.reservation-confirmee.retry",
    "ReservationSupprimee": "notification-service.reservation-supprimee.retry",
}
REJECTED_ROUTING_KEYS = {
    "ReservationConfirmee": REJECTED_ROUTING_KEY,
    "ReservationSupprimee": SUPPRIMEE_REJECTED_ROUTING_KEY,
}


@dataclass(frozen=True)
class RabbitMQTopology:
    event_exchange: AbstractExchange
    retry_exchange: AbstractExchange
    rejected_exchange: AbstractExchange
    event_queue: AbstractQueue
    supprimee_event_queue: AbstractQueue


async def declarer_topologie(channel: AbstractRobustChannel) -> RabbitMQTopology:
    event_exchange = await channel.declare_exchange(
        EXCHANGE_NAME,
        EXCHANGE_TYPE,
        durable=True,
    )
    retry_exchange = await channel.declare_exchange(
        RETRY_EXCHANGE_NAME,
        aio_pika.ExchangeType.DIRECT,
        durable=True,
    )
    rejected_exchange = await channel.declare_exchange(
        REJECTED_EXCHANGE_NAME,
        aio_pika.ExchangeType.DIRECT,
        durable=True,
    )

    rejected_queue = await channel.declare_queue(REJECTED_QUEUE, durable=True)
    for rejected_routing_key in REJECTED_ROUTING_KEYS.values():
        await rejected_queue.bind(
            rejected_exchange,
            routing_key=rejected_routing_key,
        )

    event_queues = {}
    for event_type, queue_name in (
        ("ReservationConfirmee", CONSUMER_QUEUE),
        ("ReservationSupprimee", SUPPRIMEE_CONSUMER_QUEUE),
    ):
        event_queue = await channel.declare_queue(
            queue_name,
            durable=True,
            arguments={
                "x-dead-letter-exchange": REJECTED_EXCHANGE_NAME,
                "x-dead-letter-routing-key": REJECTED_ROUTING_KEYS[event_type],
            },
        )
        await event_queue.bind(
            event_exchange,
            routing_key=EVENT_ROUTING_KEYS[event_type],
        )
        event_queues[event_type] = event_queue

    for event_type, retry_prefix in RETRY_ROUTING_KEYS.items():
        for retry_number, delay_ms in enumerate(RETRY_DELAYS_MS, start=1):
            routing_key = f"{retry_prefix}.{retry_number}"
            queue = await channel.declare_queue(
                routing_key,
                durable=True,
                arguments={
                    "x-message-ttl": delay_ms,
                    "x-dead-letter-exchange": EXCHANGE_NAME,
                    "x-dead-letter-routing-key": EVENT_ROUTING_KEYS[event_type],
                },
            )
            await queue.bind(retry_exchange, routing_key=routing_key)

    return RabbitMQTopology(
        event_exchange=event_exchange,
        retry_exchange=retry_exchange,
        rejected_exchange=rejected_exchange,
        event_queue=event_queues["ReservationConfirmee"],
        supprimee_event_queue=event_queues["ReservationSupprimee"],
    )
