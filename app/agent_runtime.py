"""Runs one bounded capability activation and records its model conversation as activity."""

import json
import logging
from typing import Any
from uuid import NAMESPACE_URL, uuid5

import httpx
from redis.asyncio import Redis

from app import database
from app.config import Settings
from app.schemas import Proposal
from app.telemetry import emit_activity

logger = logging.getLogger("mesh.agent_runtime")


def deterministic_rationale(capability: str, event: dict[str, Any]) -> str:
    # Rules establish a useful result even when a model is unavailable or returns poor text.
    event_type = event["event_type"]
    entity_keys = event.get("entity_keys", {})
    return f"{capability} was activated by {event_type} for {entity_keys}; review as a shadow proposal."


async def model_rationale(
    event: dict[str, Any], capability_record: dict[str, str], settings: Settings
) -> str:
    """Use a capability-specific local model only to explain a shadow proposal."""
    prompt = (
        capability_record["prompt"]
        + "\nEvent facts:\n"
        + json.dumps({"event_type": event["event_type"], "entity_keys": event.get("entity_keys", {}),
                      "payload": event.get("payload", {})}, default=str)
    )
    async with httpx.AsyncClient(timeout=settings.ollama_timeout_seconds) as client:
        response = await client.post(
            f"{settings.ollama_url.rstrip('/')}/api/generate",
            json={"model": capability_record["model"], "prompt": prompt, "stream": False},
        )
        response.raise_for_status()
        answer = response.json().get("response", "").strip()
        if not answer:
            raise ValueError("Ollama returned an empty explanation")
        return answer[:800]


async def activate(
    pool: Any,
    redis: Redis,
    event: dict[str, Any],
    capability_record: dict[str, str],
    settings: Settings,
) -> dict[str, Any] | None:
    capability = capability_record["name"]
    model_name = capability_record["model"]
    event_id = event_uuid(event)
    activation_id = await database.start_activation(pool, event_id, capability)
    if activation_id is None:
        logger.info("activation_skipped_duplicate", extra={"fields": fields(event, capability)})
        # A committed proposal can be re-published after a worker crash between DB and Kafka writes.
        return await database.existing_proposal(pool, event_id, capability)

    common = {"event_id": str(event_id), "capability": capability}
    await emit_activity(
        pool, redis, settings,
        kind="agent_started",
        message=f"{capability_record['label']} activated for {event['event_type']}.",
        event_id=event_id,
        capability=capability,
        metadata={"model": model_name, "task": capability_record["task"],
                  "action": capability_record["action"]},
    )
    logger.info("agent_triggered", extra={"fields": fields(
        event, capability, action=capability_record["action"], model=model_name
    )})

    try:
        await emit_activity(
            pool, redis, settings,
            kind="model_request",
            message=capability_record["prompt"],
            event_id=event_id,
            capability=capability,
            metadata={"model": model_name, "task": capability_record["task"],
                      "context_keys": list(event.get("entity_keys", {}).keys()),
                      "context": {"event_type": event["event_type"],
                                  "entity_keys": event.get("entity_keys", {}),
                                  "payload": event.get("payload", {})}},
        )
        try:
            rationale = await model_rationale(event, capability_record, settings)
        except (httpx.HTTPError, TimeoutError, ValueError) as error:
            # Local model startup is optional; the runtime stays usable via a rule-based explanation.
            rationale = deterministic_rationale(capability, event)
            model_name = "deterministic-fallback"
            await emit_activity(
                pool, redis, settings,
                kind="model_fallback",
                message=f"Ollama was unavailable; deterministic result used ({error}).",
                event_id=event_id,
                capability=capability,
                metadata={"requested_model": capability_record["model"]},
            )
            logger.warning("model_unavailable_using_fallback", extra={
                "fields": fields(event, capability, error=str(error))
            })

        await emit_activity(
            pool, redis, settings,
            kind="model_response",
            message=rationale,
            event_id=event_id,
            capability=capability,
            metadata={"model": model_name},
        )
        proposal = Proposal(
            proposal_id=uuid5(NAMESPACE_URL, f"{event['event_id']}:{capability}"),
            event_id=event_id,
            capability=capability,
            entity_keys=event.get("entity_keys", {}),
            action_type=capability_record["action"],
            summary=f"{capability_record['label']} review: {event['event_type']}",
            rationale=rationale,
        ).model_dump(mode="json")
        await database.save_proposal(pool, proposal)
        await database.finish_activation(
            pool, activation_id, "completed",
            {"proposal_id": proposal["proposal_id"], "model": model_name},
        )
        await emit_activity(
            pool, redis, settings,
            kind="proposal_created",
            message=proposal["summary"],
            event_id=event_id,
            capability=capability,
            metadata={"proposal_id": proposal["proposal_id"], "mode": proposal["mode"],
                      "action_type": proposal["action_type"], "model": model_name},
        )
        await emit_activity(
            pool, redis, settings,
            kind="agent_completed",
            message=f"{capability_record['label']} completed and saved a shadow proposal.",
            event_id=event_id,
            capability=capability,
            metadata={"proposal_id": proposal["proposal_id"], "model": model_name},
        )
        logger.info("proposal_created", extra={
            "fields": fields(event, capability, proposal_id=proposal["proposal_id"], model=model_name)
        })
        return proposal
    except Exception as error:
        await database.finish_activation(pool, activation_id, "failed", {"error": str(error)})
        await emit_activity(
            pool, redis, settings,
            kind="agent_failed",
            message=f"{capability_record['label']} failed: {error}",
            event_id=event_id,
            capability=capability,
            metadata={"error": str(error), **common},
        )
        logger.exception("agent_activation_failed", extra={"fields": fields(event, capability)})
        raise


def event_uuid(event: dict[str, Any]):
    from uuid import UUID

    return UUID(event["event_id"])


def fields(event: dict[str, Any], capability: str, **extra: Any) -> dict[str, Any]:
    return {"event_id": event["event_id"], "event_type": event["event_type"],
            "capability": capability, **extra}
