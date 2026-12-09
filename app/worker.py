"""Kafka consumer applies durable records before acknowledging an input event."""

import asyncio
import json
import logging
from typing import Any

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from redis.asyncio import Redis

from app import database
from app.agent_runtime import activate
from app.config import Settings
from app.registry import route_event
from app.simulator import queue_feedback
from app.telemetry import emit_activity

logger = logging.getLogger("mesh.worker")


async def consume_events(pool: Any, redis: Redis, settings: Settings) -> None:
    # Auto-commit is disabled so an input is acknowledged only after its work is durable.
    consumer = AIOKafkaConsumer(
        settings.events_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=settings.consumer_group,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
    )
    producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        value_serializer=lambda value: json.dumps(value, default=str).encode("utf-8"),
    )
    await consumer.start()
    await producer.start()
    logger.info("event_consumer_started", extra={"fields": {"topic": settings.events_topic}})
    try:
        async for message in consumer:
            event = message.value
            try:
                # Reprocessing duplicates is safe: event IDs and capabilities are idempotent in PostgreSQL.
                inserted = await database.record_event(pool, event)
                if inserted:
                    await emit_activity(
                        pool, redis, settings,
                        kind="event_received",
                        message=f"Kafka consumer received {event['event_type']}.",
                        event_id=event["event_id"],
                        metadata={"topic": message.topic, "partition": message.partition,
                                  "offset": message.offset, "entity_keys": event.get("entity_keys", {})},
                    )
                # Redis is a convenience read model: the canonical event stays in PostgreSQL.
                for entity_type, entity_id in event.get("entity_keys", {}).items():
                    await redis.set(
                        f"projection:{entity_type}:{entity_id}",
                        json.dumps({"last_event": event, "updated_at": event["occurred_at"]}),
                    )
                if event.get("entity_keys"):
                    await emit_activity(
                        pool, redis, settings,
                        kind="projection_updated",
                        message=f"Redis projections updated for {len(event['entity_keys'])} entity key(s).",
                        event_id=event["event_id"],
                        metadata={"entity_keys": event["entity_keys"]},
                    )
                routed_agents = route_event(event)
                if not routed_agents:
                    await emit_activity(
                        pool, redis, settings,
                        kind="no_agent_match",
                        message=f"No capability is registered for {event['event_type']}.",
                        event_id=event["event_id"],
                    )
                proposals = []
                for capability in routed_agents:
                    proposal = await activate(pool, redis, event, capability, settings)
                    if proposal:
                        proposals.append(proposal)
                        await producer.send_and_wait(settings.proposals_topic, proposal)
                source_agent = event.get("source_agent")
                if source_agent and proposals:
                    feedback = {
                        "event_id": event["event_id"],
                        "event_type": event["event_type"],
                        "downstream_agents": [proposal["capability"] for proposal in proposals],
                        "results": [{"capability": proposal["capability"],
                                     "summary": proposal["summary"],
                                     "rationale": proposal["rationale"]}
                                    for proposal in proposals],
                    }
                    queued = await queue_feedback(redis, settings, source_agent, feedback)
                    if queued:
                        await emit_activity(
                            pool, redis, settings,
                            kind="simulator_feedback_queued",
                            message=f"Downstream proposals queued for {source_agent}'s next input turn.",
                            event_id=event["event_id"],
                            capability=source_agent,
                            metadata={"downstream_agents": feedback["downstream_agents"],
                                      "feedback": feedback["results"]},
                        )
                await consumer.commit()
            except Exception:
                # Leaving the offset uncommitted allows Kafka to replay after the process recovers.
                logger.exception("event_processing_failed", extra={"fields": {
                    "event_id": event.get("event_id"), "event_type": event.get("event_type")
                }})
                await asyncio.sleep(1)
                raise
    finally:
        await consumer.stop()
        await producer.stop()
