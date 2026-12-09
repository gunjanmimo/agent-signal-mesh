"""One activity path feeds durable audit history, structured logs, and live UI updates."""

import json
import logging
from typing import Any
from uuid import UUID

from redis.asyncio import Redis

from app import database
from app.config import Settings

logger = logging.getLogger("mesh.activity")


async def emit_activity(
    pool: Any,
    redis: Redis,
    settings: Settings,
    *,
    kind: str,
    message: str,
    event_id: str | UUID | None = None,
    capability: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist first, then fan out; a disconnected browser never loses the audit record."""
    normalized_event_id = UUID(str(event_id)) if event_id else None
    entry = await database.record_activity(
        pool,
        kind=kind,
        event_id=normalized_event_id,
        capability=capability,
        message=message,
        metadata=metadata or {},
    )
    wire_entry = {key: str(value) if key in {"created_at", "event_id"} and value else value
                  for key, value in entry.items()}
    try:
        await redis.publish(settings.activity_channel, json.dumps(wire_entry, default=str))
    except Exception:
        # Live updates are best effort; the PostgreSQL activity record remains available on refresh.
        logger.exception("activity_live_publish_failed", extra={"fields": {
            "activity_id": entry["activity_id"], "kind": kind,
        }})
    logger.info("runtime_activity", extra={"fields": {
        "activity_id": entry["activity_id"], "event_id": str(event_id) if event_id else None,
        "capability": capability, "kind": kind, "message": message,
    }})
    return wire_entry
