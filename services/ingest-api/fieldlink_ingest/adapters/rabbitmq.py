"""RabbitMQ publisher with publisher confirms. Declares the shared topology."""

from __future__ import annotations

import asyncio
import json
import logging

import aio_pika
from aio_pika.abc import AbstractExchange, AbstractRobustConnection

from ..ports import PublishError

log = logging.getLogger(__name__)

# Must match the connector's declarations exactly (connector/app/.../messaging/Topology.kt).
EXCHANGE = "fieldlink.reports"
DEAD_LETTER_EXCHANGE = "fieldlink.reports.dlx"
QUEUE = "reports.ticketing"
DEAD_LETTER_QUEUE = "reports.ticketing.dlq"
ROUTING_KEY = "report.queued"
DEAD_ROUTING_KEY = "report.dead"


class RabbitPublisher:
    """Implements EventPublisher, Lifecycle and HealthIndicator (ports.py)."""

    def __init__(self, url: str) -> None:
        self._url = url
        self._connection: AbstractRobustConnection | None = None
        self._exchange: AbstractExchange | None = None

    async def start(self, attempts: int = 30) -> None:
        for attempt in range(1, attempts + 1):
            try:
                self._connection = await aio_pika.connect_robust(self._url)
                break
            except Exception as exc:  # broker not up yet
                if attempt == attempts:
                    raise
                log.info("waiting for RabbitMQ (%s/%s): %s", attempt, attempts, exc)
                await asyncio.sleep(2)

        channel = await self._connection.channel(publisher_confirms=True)
        self._exchange = await channel.declare_exchange(EXCHANGE, aio_pika.ExchangeType.DIRECT, durable=True)
        dlx = await channel.declare_exchange(DEAD_LETTER_EXCHANGE, aio_pika.ExchangeType.DIRECT, durable=True)
        queue = await channel.declare_queue(
            QUEUE,
            durable=True,
            arguments={"x-dead-letter-exchange": DEAD_LETTER_EXCHANGE, "x-dead-letter-routing-key": DEAD_ROUTING_KEY},
        )
        await queue.bind(self._exchange, ROUTING_KEY)
        dlq = await channel.declare_queue(DEAD_LETTER_QUEUE, durable=True)
        await dlq.bind(dlx, DEAD_ROUTING_KEY)

    async def close(self) -> None:
        if self._connection:
            await self._connection.close()

    def _connected(self) -> bool:
        return self._connection is not None and not self._connection.is_closed

    async def is_ready(self) -> bool:
        return self._connected()

    async def publish(self, event: dict) -> None:
        if self._exchange is None or not self._connected():
            raise PublishError("not connected to RabbitMQ")
        message = aio_pika.Message(
            body=json.dumps(event).encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=event["report_id"],
            type=event["schema"],
        )
        try:
            await self._exchange.publish(message, routing_key=ROUTING_KEY, mandatory=True, timeout=5)
        except Exception as exc:
            raise PublishError(str(exc)) from exc
