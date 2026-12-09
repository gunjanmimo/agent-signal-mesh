"""Model-driven input agents create a continuous, asynchronous feedback demonstration."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import httpx
from aiokafka import AIOKafkaProducer
from redis.asyncio import Redis

from app.config import Settings
from app.telemetry import emit_activity

logger = logging.getLogger("mesh.simulator")

GENERATORS: list[dict[str, Any]] = [
    {
        "name": "ops_signal_generator",
        "label": "Ops Signal Generator",
        "model": "qwen2.5:0.5b",
        "task": "Generate a realistic cancellation or technician breakdown signal.",
        "event_types": ["order.cancelled", "technician.breakdown_reported"],
        "persona": "You simulate noisy operational changes that create recovery work.",
    },
    {
        "name": "field_activity_generator",
        "label": "Field Activity Generator",
        "model": "smollm2:360m",
        "task": "Generate a realistic job completion or customer cancellation signal.",
        "event_types": ["technician.job_completed", "order.cancelled"],
        "persona": "You simulate field progress and changes to customer appointments.",
    },
]

GENERATOR_BY_NAME = {generator["name"]: generator for generator in GENERATORS}
REQUIRED_ENTITY_KEYS = {
    "order.cancelled": {"order_id"},
    "technician.breakdown_reported": {"technician_id"},
    "technician.job_completed": {"technician_id", "order_id"},
}
REQUIRED_PAYLOAD_KEYS = {
    "order.cancelled": {"reason_code"},
    "technician.breakdown_reported": {"breakdown_type", "affected_order_ids"},
    "technician.job_completed": {"actual_duration_minutes", "completion_status"},
}


def generator_catalog() -> list[dict[str, Any]]:
    return [{key: value for key, value in generator.items() if key != "persona"}
            for generator in GENERATORS]


async def _recent_feedback(redis: Redis, name: str) -> list[dict[str, Any]]:
    encoded = await redis.lrange(f"simulator:feedback:{name}", 0, 1)
    feedback = []
    for item in encoded:
        try:
            record = json.loads(item)
            feedback.append({
                "event_id": record.get("event_id"),
                "event_type": record.get("event_type"),
                "downstream_agents": record.get("downstream_agents", []),
                "results": [{
                    "capability": result.get("capability"),
                    "summary": result.get("summary", "")[:160],
                    "rationale": result.get("rationale", "")[:220],
                } for result in record.get("results", [])],
            })
        except (TypeError, json.JSONDecodeError):
            continue
    return feedback


def _fallback_event(
    generator: dict[str, Any], sequence: int, event_type: str | None = None
) -> dict[str, Any]:
    """Keep the demo flowing when a model is unavailable or emits invalid JSON."""
    event_type = event_type or generator["event_types"][sequence % len(generator["event_types"])]
    suffix = f"SIM-{sequence:04d}"
    if event_type == "order.cancelled":
        entities = {"order_id": f"ORD-{suffix}", "technician_id": "TECH-SIM-01"}
        payload = {"reason_code": "CUSTOMER_CANCELLED", "confirmed_by_source": True}
    elif event_type == "technician.breakdown_reported":
        entities = {"technician_id": "TECH-SIM-01"}
        payload = {"breakdown_type": "vehicle_unavailable", "affected_order_ids": [f"ORD-{suffix}"]}
    else:
        entities = {"technician_id": "TECH-SIM-01", "order_id": f"ORD-{suffix}"}
        payload = {"actual_duration_minutes": 60 + sequence % 45, "completion_status": "completed"}
    return {"event_type": event_type, "entity_keys": entities, "payload": payload}


def _parse_generated_event(
    raw: str, generator: dict[str, Any], sequence: int
) -> tuple[dict[str, Any], bool, bool]:
    try:
        start = raw.find("{")
        end = raw.rfind("}")
        candidate = json.loads(raw[start:end + 1])
        event_type = candidate["event_type"]
        if event_type not in generator["event_types"]:
            raise ValueError("generated event type is outside the simulator allowlist")
        entity_keys = candidate.get("entity_keys")
        payload = candidate.get("payload")
        sample = _fallback_event(generator, sequence, event_type)
        normalized = (
            not isinstance(entity_keys, dict)
            or not REQUIRED_ENTITY_KEYS[event_type].issubset(entity_keys)
            or not isinstance(payload, dict)
            or not REQUIRED_PAYLOAD_KEYS[event_type].issubset(payload)
        )
        if not isinstance(entity_keys, dict) or not REQUIRED_ENTITY_KEYS[event_type].issubset(entity_keys):
            entity_keys = sample["entity_keys"]
        if not isinstance(payload, dict) or not REQUIRED_PAYLOAD_KEYS[event_type].issubset(payload):
            payload = sample["payload"]
        normalized_entities = {str(key): str(value) for key, value in entity_keys.items()}
        return {"event_type": event_type, "entity_keys": normalized_entities, "payload": payload}, normalized, False
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return _fallback_event(generator, sequence), False, True


def _event_schema(generator: dict[str, Any]) -> dict[str, Any]:
    """Use a per-event JSON Schema so a small model learns the valid domain envelope."""
    variants = {
        "order.cancelled": {
            "entity_keys": {"order_id": {"type": "string"}, "technician_id": {"type": "string"}},
            "required_entities": ["order_id"],
            "payload": {"reason_code": {"type": "string"}},
            "required_payload": ["reason_code"],
        },
        "technician.breakdown_reported": {
            "entity_keys": {"technician_id": {"type": "string"}},
            "required_entities": ["technician_id"],
            "payload": {
                "breakdown_type": {"type": "string"},
                "affected_order_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required_payload": ["breakdown_type", "affected_order_ids"],
        },
        "technician.job_completed": {
            "entity_keys": {
                "technician_id": {"type": "string"}, "order_id": {"type": "string"},
            },
            "required_entities": ["technician_id", "order_id"],
            "payload": {
                "actual_duration_minutes": {"type": "integer"},
                "completion_status": {"type": "string"},
            },
            "required_payload": ["actual_duration_minutes", "completion_status"],
        },
    }
    choices = []
    for event_type in generator["event_types"]:
        contract = variants[event_type]
        choices.append({
            "type": "object",
            "properties": {
                "event_type": {"const": event_type},
                "entity_keys": {"type": "object", "properties": contract["entity_keys"],
                                "required": contract["required_entities"], "additionalProperties": False},
                "payload": {"type": "object", "properties": contract["payload"],
                            "required": contract["required_payload"], "additionalProperties": True},
            },
            "required": ["event_type", "entity_keys", "payload"],
            "additionalProperties": False,
        })
    return {"oneOf": choices}


async def _generate_one(
    app_state: Any,
    settings: Settings,
    generator: dict[str, Any],
    sequence: int,
) -> None:
    pool, redis = app_state.pool, app_state.redis
    feedback = await _recent_feedback(redis, generator["name"])
    prompt = (
        f"{generator['persona']} Return exactly one JSON object with event_type, entity_keys, "
        "and payload. Select only from event_types. entity_keys MUST be an object/dictionary "
        "of string keys to string IDs (never an array). payload MUST be a non-empty object. "
        'Example shape: {"event_type":"order.cancelled","entity_keys":{"order_id":"ORD-8"},'
        '"payload":{"reason_code":"CUSTOMER_CANCELLED"}}. '
        "Feedback from downstream agents on earlier events is context for this next input; "
        "do not try to answer that feedback directly.\n"
        + json.dumps({"event_types": generator["event_types"], "sequence": sequence,
                      "recent_downstream_feedback": feedback}, default=str)
    )
    await emit_activity(
        pool, redis, settings,
        kind="generator_started",
        message=f"{generator['label']} is preparing input {sequence}.",
        capability=generator["name"],
        metadata={"model": generator["model"], "task": generator["task"],
                  "feedback_count": len(feedback)},
    )
    await emit_activity(
        pool, redis, settings,
        kind="generator_request",
        message=prompt,
        capability=generator["name"],
        metadata={"model": generator["model"], "sequence": sequence,
                  "feedback_event_ids": [item.get("event_id") for item in feedback]},
    )

    fallback = False
    normalized = False
    try:
        async with httpx.AsyncClient(timeout=settings.ollama_timeout_seconds) as client:
            response = await client.post(
                f"{settings.ollama_url.rstrip('/')}/api/generate",
                json={"model": generator["model"], "prompt": prompt,
                      "format": _event_schema(generator), "stream": False},
            )
            response.raise_for_status()
            model_text = response.json().get("response", "")
            event_fields, normalized, fallback = _parse_generated_event(model_text, generator, sequence)
    except (httpx.HTTPError, TimeoutError, ValueError, json.JSONDecodeError) as error:
        model_text = f"Generator model unavailable: {error}"
        event_fields = _fallback_event(generator, sequence)
        fallback = True

    if fallback:
        await emit_activity(
            pool, redis, settings,
            kind="generator_fallback",
            message=f"{generator['label']} used a deterministic sample input.",
            capability=generator["name"],
            metadata={"model": generator["model"], "sequence": sequence},
        )
    elif normalized:
        await emit_activity(
            pool, redis, settings,
            kind="generator_normalized",
            message=f"{generator['label']} chose a valid signal; the runtime filled contract fields the model omitted.",
            capability=generator["name"],
            metadata={"model": generator["model"], "sequence": sequence},
        )
    await emit_activity(
        pool, redis, settings,
        kind="generator_response",
        message=model_text[:1000] or json.dumps(event_fields),
        capability=generator["name"],
        metadata={"model": generator["model"], "sequence": sequence,
                  "fallback": fallback, "normalized": normalized},
    )

    event = {
        "event_type": event_fields["event_type"],
        "event_version": 1,
        "event_id": str(uuid4()),
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "entity_keys": event_fields["entity_keys"],
        "payload": event_fields["payload"],
        "source_agent": generator["name"],
    }
    primary_entity = next(iter(event["entity_keys"].values()), event["event_id"])
    producer: AIOKafkaProducer = app_state.producer
    metadata = await producer.send_and_wait(
        settings.events_topic,
        event,
        key=primary_entity.encode("utf-8"),
    )
    await emit_activity(
        pool, redis, settings,
        kind="event_generated",
        message=f"{generator['label']} published {event['event_type']} into Kafka.",
        event_id=event["event_id"],
        capability=generator["name"],
        metadata={"model": generator["model"], "topic": metadata.topic,
                  "partition": metadata.partition, "offset": metadata.offset,
                  "entity_keys": event["entity_keys"], "normalized": normalized,
                  "fallback": fallback},
    )


async def run_simulator(app_state: Any, settings: Settings) -> None:
    """Alternate independent input agents; processing and feedback happen on Kafka workers."""
    sequence = 0
    try:
        await emit_activity(
            app_state.pool, app_state.redis, settings,
            kind="simulator_started",
            message="Continuous input generation started with two model-backed signal agents.",
            metadata={"interval_seconds": settings.simulator_interval_seconds,
                      "generators": generator_catalog()},
        )
        while True:
            generator = GENERATORS[sequence % len(GENERATORS)]
            sequence += 1
            await _generate_one(app_state, settings, generator, sequence)
            # The next model input is delayed, giving independent agents time to process the signal.
            await asyncio.sleep(settings.simulator_interval_seconds)
    except asyncio.CancelledError:
        await emit_activity(
            app_state.pool, app_state.redis, settings,
            kind="simulator_stopped",
            message="Continuous input generation stopped.",
        )
        raise
    except Exception:
        logger.exception("simulator_loop_failed")
        await emit_activity(
            app_state.pool, app_state.redis, settings,
            kind="simulator_failed",
            message="Input generation stopped after an unexpected error.",
        )
        raise


async def queue_feedback(
    redis: Redis,
    settings: Settings,
    source_agent: str,
    feedback: dict[str, Any],
) -> bool:
    """Return a completed downstream result to a known generator's next model turn."""
    if source_agent not in GENERATOR_BY_NAME:
        return False
    key = f"simulator:feedback:{source_agent}"
    await redis.lpush(key, json.dumps(feedback, default=str))
    await redis.ltrim(key, 0, 2)
    return True
