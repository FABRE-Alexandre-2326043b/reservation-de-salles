import json
from dataclasses import asdict
from datetime import datetime

import aio_pika
from aio_pika.abc import AbstractExchange, AbstractRobustConnection

from reservation.application.ReservationConfirmee import (
    PublicateurEvenementsReservations,
    ReservationConfirmee,
)
from reservation.application.ReservationSupprimee import ReservationSupprimee
from reservation.infrastructure.RabbitMQTopology import (
    EVENT_ROUTING_KEYS,
    RETRY_COUNT_HEADER,
    RabbitMQTopology,
    declarer_topologie,
)


class RabbitMQPublisher(PublicateurEvenementsReservations):
    def __init__(
        self,
        connection: AbstractRobustConnection,
        topology: RabbitMQTopology,
    ) -> None:
        self._connection = connection
        self._topology = topology

    @classmethod
    async def connecter(cls, url: str) -> "RabbitMQPublisher":
        connection = await aio_pika.connect_robust(url, timeout=10)
        try:
            channel = await connection.channel(
                publisher_confirms=True,
                on_return_raises=True,
            )
            topology = await declarer_topologie(channel)
        except Exception:
            await connection.close()
            raise

        return cls(connection, topology)

    async def publier(
        self, evenement: ReservationConfirmee | ReservationSupprimee
    ) -> None:
        event_type = type(evenement).__name__
        message = aio_pika.Message(
            body=json.dumps(
                asdict(evenement),
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8"),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=evenement.id_evenement,
            type=event_type,
            timestamp=datetime.fromisoformat(evenement.date_evenement),
            headers={"x-schema-version": 1, RETRY_COUNT_HEADER: 0},
        )
        await self._topology.event_exchange.publish(
            message,
            routing_key=EVENT_ROUTING_KEYS[event_type],
            mandatory=True,
        )

    async def fermer(self) -> None:
        await self._connection.close()
