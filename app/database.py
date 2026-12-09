"""PostgreSQL is the durable audit log; Redis remains a rebuildable projection."""

import json
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id UUID PRIMARY KEY,
    event_type TEXT NOT NULL,
    event_version INTEGER NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    envelope JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS activations (
    activation_id BIGSERIAL PRIMARY KEY,
    event_id UUID NOT NULL REFERENCES events(event_id),
    capability TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    detail JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (event_id, capability)
);
CREATE TABLE IF NOT EXISTS proposals (
    proposal_id UUID PRIMARY KEY,
    event_id UUID NOT NULL REFERENCES events(event_id),
    capability TEXT NOT NULL,
    action_type TEXT NOT NULL,
    proposal JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS activity (
    activity_id BIGSERIAL PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    kind TEXT NOT NULL,
    event_id UUID,
    capability TEXT,
    message TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS activations_event_idx ON activations(event_id);
CREATE INDEX IF NOT EXISTS proposals_event_idx ON proposals(event_id);
CREATE INDEX IF NOT EXISTS activity_created_idx ON activity(created_at DESC);
"""


async def connect(dsn: str) -> asyncpg.Pool:
    pool = await asyncpg.create_pool(dsn, min_size=1, max_size=10)
    async with pool.acquire() as connection:
        await connection.execute(SCHEMA)
    return pool


async def record_event(pool: asyncpg.Pool, event: dict[str, Any]) -> bool:
    async with pool.acquire() as connection:
        inserted = await connection.fetchval(
            """INSERT INTO events(event_id,event_type,event_version,occurred_at,envelope)
               VALUES($1,$2,$3,$4,$5::jsonb) ON CONFLICT(event_id) DO NOTHING RETURNING TRUE""",
            UUID(event["event_id"]), event["event_type"], event["event_version"],
            parse_datetime(event["occurred_at"]), json.dumps(event),
        )
    return bool(inserted)


async def start_activation(pool: asyncpg.Pool, event_id: UUID, capability: str) -> int | None:
    async with pool.acquire() as connection:
        return await connection.fetchval(
            """INSERT INTO activations(event_id,capability,status) VALUES($1,$2,'running')
               ON CONFLICT(event_id,capability) DO UPDATE SET status='running',started_at=now()
               WHERE activations.status <> 'completed' RETURNING activation_id""",
            event_id, capability,
        )


async def existing_proposal(pool: asyncpg.Pool, event_id: UUID, capability: str) -> dict[str, Any] | None:
    async with pool.acquire() as connection:
        proposal = await connection.fetchval(
            "SELECT proposal FROM proposals WHERE event_id=$1 AND capability=$2 ORDER BY created_at DESC LIMIT 1",
            event_id, capability,
        )
    if isinstance(proposal, str):
        return json.loads(proposal)
    return proposal


async def finish_activation(
    pool: asyncpg.Pool, activation_id: int, status: str, detail: dict[str, Any]
) -> None:
    async with pool.acquire() as connection:
        await connection.execute(
            "UPDATE activations SET status=$2,finished_at=now(),detail=$3::jsonb WHERE activation_id=$1",
            activation_id, status, json.dumps(detail),
        )


async def save_proposal(pool: asyncpg.Pool, proposal: dict[str, Any]) -> None:
    async with pool.acquire() as connection:
        await connection.execute(
            """INSERT INTO proposals(proposal_id,event_id,capability,action_type,proposal,created_at)
               VALUES($1,$2,$3,$4,$5::jsonb,$6) ON CONFLICT(proposal_id) DO NOTHING""",
            UUID(proposal["proposal_id"]), UUID(proposal["event_id"]), proposal["capability"],
            proposal["action_type"], json.dumps(proposal), parse_datetime(proposal["created_at"]),
        )


async def record_activity(
    pool: asyncpg.Pool,
    *,
    kind: str,
    event_id: UUID | None,
    capability: str | None,
    message: str,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    async with pool.acquire() as connection:
        row = await connection.fetchrow(
            """INSERT INTO activity(kind,event_id,capability,message,metadata)
               VALUES($1,$2,$3,$4,$5::jsonb)
               RETURNING activity_id,created_at,kind,event_id,capability,message,metadata""",
            kind, event_id, capability, message, json.dumps(metadata, default=str),
        )
    item = dict(row)
    if isinstance(item["metadata"], str):
        item["metadata"] = json.loads(item["metadata"])
    return item


def parse_datetime(value: str | datetime) -> datetime:
    # Kafka JSON carries timestamps as text; convert them before binding typed PostgreSQL values.
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
