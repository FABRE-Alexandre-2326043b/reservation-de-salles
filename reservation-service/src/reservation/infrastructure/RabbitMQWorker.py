import asyncio
import json
import logging
from dataclasses import fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aio_pika
import asyncpg
from aio_pika.abc import AbstractIncomingMessage, AbstractRobustConnection
from jsonschema import Draft202012Validator, FormatChecker

from reservation.application.NotifierReservationConfirmee import (
    NotifierReservationConfirmee,
)
from reservation.application.NotifierReservationSupprimee import (
    NotifierReservationSupprimee,
)
from reservation.application.ReservationConfirmee import ReservationConfirmee
from reservation.application.ReservationSupprimee import ReservationSupprimee
from reservation.infrastructure.RabbitMQTopology import (
    MAX_ATTEMPTS,
    RETRY_COUNT_HEADER,
    RETRY_DELAYS_MS,
    RETRY_ROUTING_KEYS,
    RabbitMQTopology,
    declarer_topologie,
)

logger = logging.getLogger("reservation.worker")
_SCHEMA_RELATIVE_PATH = Path(
    "contrats",
    "evenements",
    "reservation-confirmee.v1.schema.json",
)
_SCHEMA_BASE = Path(__file__).parents[3]
if not (_SCHEMA_BASE / _SCHEMA_RELATIVE_PATH).exists():
    _SCHEMA_BASE = Path(__file__).parents[4]
SCHEMA_PATH = _SCHEMA_BASE / _SCHEMA_RELATIVE_PATH
SUPPRIMEE_SCHEMA_PATH = _SCHEMA_BASE / Path(
    "contrats",
    "evenements",
    "reservation-supprimee.v1.schema.json",
)


class ReservationEventsWorker:
    def __init__(
        self,
        connection: AbstractRobustConnection,
        topology: RabbitMQTopology,
        use_case_confirmee: NotifierReservationConfirmee,
        validator_confirmee: Draft202012Validator,
        use_case_supprimee: NotifierReservationSupprimee,
        validator_supprimee: Draft202012Validator,
    ) -> None:
        self._connection = connection
        self._topology = topology
        self._use_case_confirmee = use_case_confirmee
        self._validator_confirmee = validator_confirmee
        self._use_case_supprimee = use_case_supprimee
        self._validator_supprimee = validator_supprimee

    @classmethod
    async def connecter(
        cls,
        url: str,
        use_case_confirmee: NotifierReservationConfirmee,
        use_case_supprimee: NotifierReservationSupprimee,
        schema_path: Path = SCHEMA_PATH,
        supprimee_schema_path: Path = SUPPRIMEE_SCHEMA_PATH,
    ) -> "ReservationEventsWorker":
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator_confirmee = Draft202012Validator(
            schema, format_checker=FormatChecker()
        )
        supprimee_schema = json.loads(
            supprimee_schema_path.read_text(encoding="utf-8")
        )
        Draft202012Validator.check_schema(supprimee_schema)
        validator_supprimee = Draft202012Validator(
            supprimee_schema, format_checker=FormatChecker()
        )

        connection = await aio_pika.connect_robust(url, timeout=10)
        try:
            channel = await connection.channel(
                publisher_confirms=True,
                on_return_raises=True,
            )
            await channel.set_qos(prefetch_count=1)
            topology = await declarer_topologie(channel)
        except Exception:
            await connection.close()
            raise

        return cls(
            connection,
            topology,
            use_case_confirmee,
            validator_confirmee,
            use_case_supprimee,
            validator_supprimee,
        )

    async def demarrer(self) -> None:
        await self._topology.event_queue.consume(self._traiter_message)
        await self._topology.supprimee_event_queue.consume(
            self._traiter_supprimee_message
        )
        logger.info(
            "Worker démarré; attente sur %s et %s",
            self._topology.event_queue.name,
            self._topology.supprimee_event_queue.name,
        )

    async def fermer(self) -> None:
        await self._connection.close()

    async def _traiter_message(self, message: AbstractIncomingMessage) -> None:
        await self._traiter_message_evenement(
            message,
            self._use_case_confirmee,
            self._validator_confirmee,
            ReservationConfirmee,
        )

    async def _traiter_supprimee_message(
        self, message: AbstractIncomingMessage
    ) -> None:
        await self._traiter_message_evenement(
            message,
            self._use_case_supprimee,
            self._validator_supprimee,
            ReservationSupprimee,
        )

    async def _traiter_message_evenement(
        self,
        message: AbstractIncomingMessage,
        use_case: NotifierReservationConfirmee | NotifierReservationSupprimee,
        validator: Draft202012Validator,
        event_class: type[ReservationConfirmee] | type[ReservationSupprimee],
    ) -> None:
        event_type = event_class.__name__
        try:
            evenement = self._valider_message(
                message, validator, event_type, event_class
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as erreur:
            logger.warning("Message invalide envoyé en file de rejet: %s", erreur)
            await message.reject(requeue=False)
            return

        retry_count = message.headers.get(RETRY_COUNT_HEADER, 0)
        if type(retry_count) is not int or retry_count < 0:
            logger.warning(
                "En-tête %s invalide pour l'événement %s; rejet direct",
                RETRY_COUNT_HEADER,
                evenement.id_evenement,
            )
            await message.reject(requeue=False)
            return

        try:
            await use_case.executer(evenement, datetime.now(timezone.utc))
        except Exception:
            logger.exception(
                "Échec de traitement de l'événement %s (essai %s/%s)",
                evenement.id_evenement,
                retry_count + 1,
                MAX_ATTEMPTS,
            )
            if retry_count >= len(RETRY_DELAYS_MS):
                logger.error(
                    "Nombre maximal d'essais atteint; rejet de l'événement %s",
                    evenement.id_evenement,
                )
                await message.reject(requeue=False)
                return

            try:
                await self._publier_retry(
                    message, retry_count + 1, event_type
                )
            except Exception:
                logger.exception(
                    "Retry non confirmé pour %s; remise en file du message original",
                    evenement.id_evenement,
                )
                await message.nack(requeue=True)
                return

            await message.ack()
            return

        logger.info(
            "Événement traité avec succès: %s", evenement.id_evenement
        )
        await message.ack()

    def _valider_message(
        self,
        message: AbstractIncomingMessage,
        validator: Draft202012Validator,
        event_type: str,
        event_class: type[ReservationConfirmee] | type[ReservationSupprimee],
    ) -> ReservationConfirmee | ReservationSupprimee:
        if message.content_type != "application/json":
            raise ValueError("content_type doit être application/json.")
        if message.type != event_type:
            raise ValueError(f"type AMQP doit être {event_type}.")
        if (
            message.headers is None
            or type(message.headers.get("x-schema-version")) is not int
            or message.headers["x-schema-version"] != 1
        ):
            raise ValueError("En-tête x-schema-version absent ou différent de 1.")

        payload: Any = json.loads(message.body.decode("utf-8"))
        erreurs = sorted(
            validator.iter_errors(payload),
            key=lambda erreur: list(erreur.absolute_path),
        )
        if erreurs:
            detail = "; ".join(
                f"{'.'.join(str(partie) for partie in erreur.absolute_path) or '$'}: "
                f"{erreur.message}"
                for erreur in erreurs
            )
            raise ValueError(f"Corps {event_type} invalide: {detail}")

        evenement = event_class(
            **{champ.name: payload[champ.name] for champ in fields(event_class)}
        )
        if message.message_id != evenement.id_evenement:
            raise ValueError("message_id doit correspondre à id_evenement.")
        return evenement

    async def _publier_retry(
        self,
        message: AbstractIncomingMessage,
        retry_count: int,
        event_type: str,
    ) -> None:
        headers = dict(message.headers or {})
        headers[RETRY_COUNT_HEADER] = retry_count
        retry_message = aio_pika.Message(
            body=message.body,
            headers=headers,
            content_type=message.content_type,
            content_encoding=message.content_encoding,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            priority=message.priority,
            correlation_id=message.correlation_id,
            reply_to=message.reply_to,
            message_id=message.message_id,
            timestamp=message.timestamp,
            type=message.type,
            user_id=message.user_id,
            app_id=message.app_id,
        )
        routing_key = f"{RETRY_ROUTING_KEYS[event_type]}.{retry_count}"
        await self._topology.retry_exchange.publish(
            retry_message,
            routing_key=routing_key,
            mandatory=True,
        )


async def executer_worker(
    amqp_url: str,
    database_url: str,
    taux_echec_notification: float,
) -> None:
    from reservation.application.NotifierReservationConfirmee import (
        NotifierReservationConfirmee,
    )
    from reservation.application.NotifierReservationSupprimee import (
        NotifierReservationSupprimee,
    )
    from reservation.infrastructure.NotificationAleatoire import NotificationAleatoire
    from reservation.infrastructure.NotificationJournal import NotificationJournal
    from reservation.infrastructure.PostgreEvenementTraiteAdapter import (
        PostgreEvenementTraiteAdapter,
    )

    pool = await asyncpg.create_pool(database_url, min_size=1, max_size=2)
    notification = NotificationAleatoire(
        NotificationJournal(),
        taux_echec=taux_echec_notification,
    )
    evenements_traites = PostgreEvenementTraiteAdapter(pool)
    use_case_confirmee = NotifierReservationConfirmee(
        notification, evenements_traites
    )
    use_case_supprimee = NotifierReservationSupprimee(
        notification, evenements_traites
    )
    try:
        worker = await ReservationEventsWorker.connecter(
            amqp_url, use_case_confirmee, use_case_supprimee
        )
        try:
            await worker.demarrer()
            await asyncio.Event().wait()
        finally:
            await worker.fermer()
    finally:
        await pool.close()
