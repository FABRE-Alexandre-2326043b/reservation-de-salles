import asyncio
import logging
import os

from reservation.infrastructure.RabbitMQWorker import executer_worker


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(
        executer_worker(
            os.getenv("AMQP_URL", "amqp://guest:guest@localhost:5672/"),
            os.getenv(
                "DATABASE_URL", "postgresql://app:app@localhost:5432/reservation"
            ),
            float(os.getenv("NOTIFICATION_FAILURE_RATE", "0.3")),
        )
    )


if __name__ == "__main__":
    main()
