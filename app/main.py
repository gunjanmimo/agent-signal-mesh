"""HTTP ingress plus lifecycle management for the compact reference runtime."""

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from aiokafka import AIOKafkaProducer
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from redis.asyncio import Redis

from app import database
from app.config import settings
from app.logging_setup import configure_logging
from app.schemas import MeshEvent
from app.registry import agent_catalog
from app.simulator import GENERATORS, generator_catalog, run_simulator
from app.worker import consume_events

configure_logging(settings.log_level)
logger = logging.getLogger("mesh.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup retries absorb normal container boot ordering without hiding a permanent outage.
    pool = await database.connect(settings.postgres_dsn)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        value_serializer=lambda value: json.dumps(value, default=str).encode("utf-8"),
    )
    for attempt in range(30):
        try:
            await producer.start()
            break
        except Exception:
            if attempt == 29:
                await pool.close()
                raise
            await asyncio.sleep(2)
    app.state.pool = pool
    app.state.redis = redis
    app.state.producer = producer
    app.state.simulator_task = None
    app.state.worker = asyncio.create_task(consume_events(pool, redis, settings))
    try:
        yield
    finally:
        if app.state.simulator_task and not app.state.simulator_task.done():
            app.state.simulator_task.cancel()
            try:
                await app.state.simulator_task
            except asyncio.CancelledError:
                pass
        app.state.worker.cancel()
        try:
            await app.state.worker
        except asyncio.CancelledError:
            pass
        await producer.stop()
        await redis.aclose()
        await pool.close()


app = FastAPI(title="AgentSignalMesh", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health(request: Request) -> dict[str, str]:
    # Liveness is intentionally simple; infrastructure readiness is reported separately.
    await request.app.state.redis.ping()
    await request.app.state.pool.fetchval("SELECT 1")
    return {"status": "ok"}


@app.post("/events", status_code=202)
async def publish_event(event: MeshEvent, request: Request) -> dict[str, Any]:
    producer: AIOKafkaProducer = request.app.state.producer
    envelope = event.model_dump(mode="json")
    try:
        # Keying by a primary entity keeps related events together when a topic has several partitions.
        primary_entity = next(iter(event.entity_keys.values()), str(event.event_id))
        metadata = await producer.send_and_wait(
            settings.events_topic, envelope, key=primary_entity.encode("utf-8")
        )
    except Exception as error:
        logger.exception("event_publish_failed", extra={"fields": {"event_id": str(event.event_id)}})
        raise HTTPException(status_code=503, detail="event backbone unavailable") from error
    logger.info("event_published", extra={"fields": {
        "event_id": str(event.event_id), "event_type": event.event_type,
        "topic": metadata.topic, "partition": metadata.partition, "offset": metadata.offset,
    }})
    return {"event_id": str(event.event_id), "status": "accepted", "topic": metadata.topic,
            "partition": metadata.partition, "offset": metadata.offset}


@app.get("/proposals")
async def list_proposals(request: Request, limit: int = 50) -> list[dict[str, Any]]:
    # This read endpoint exposes shadow decisions for a first operator feedback loop.
    rows = await request.app.state.pool.fetch(
        "SELECT proposal FROM proposals ORDER BY created_at DESC LIMIT $1", min(max(limit, 1), 200)
    )
    return [json.loads(row["proposal"]) if isinstance(row["proposal"], str) else row["proposal"]
            for row in rows]


@app.get("/activations")
async def list_activations(request: Request, limit: int = 50) -> list[dict[str, Any]]:
    # Operators can answer which event triggered which capability without parsing free-form logs.
    rows = await request.app.state.pool.fetch(
        """SELECT event_id,capability,status,started_at,finished_at,detail
           FROM activations ORDER BY started_at DESC LIMIT $1""",
        min(max(limit, 1), 200),
    )
    result = []
    for row in rows:
        item = dict(row)
        if isinstance(item["detail"], str):
            item["detail"] = json.loads(item["detail"])
        result.append(item)
    return result


@app.get("/agents")
async def list_agents() -> list[dict[str, str]]:
    return agent_catalog()


@app.get("/models")
async def list_models() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.get(f"{settings.ollama_url.rstrip('/')}/api/tags")
            response.raise_for_status()
        return {"available": True, "models": [model["name"] for model in response.json().get("models", [])]}
    except httpx.HTTPError:
        return {"available": False, "models": []}


@app.get("/simulator/status")
async def simulator_status(request: Request) -> dict[str, Any]:
    task = request.app.state.simulator_task
    return {"running": bool(task and not task.done()),
            "interval_seconds": settings.simulator_interval_seconds,
            "generators": generator_catalog()}


@app.post("/simulator/start")
async def start_simulator(request: Request) -> dict[str, Any]:
    task = request.app.state.simulator_task
    if task and not task.done():
        return {"status": "already_running"}
    request.app.state.simulator_task = asyncio.create_task(run_simulator(request.app.state, settings))
    return {"status": "started", "generators": [generator["name"] for generator in GENERATORS]}


@app.post("/simulator/stop")
async def stop_simulator(request: Request) -> dict[str, str]:
    task = request.app.state.simulator_task
    if not task or task.done():
        return {"status": "already_stopped"}
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    request.app.state.simulator_task = None
    return {"status": "stopped"}


@app.get("/activity")
async def list_activity(request: Request, limit: int = 100) -> list[dict[str, Any]]:
    rows = await request.app.state.pool.fetch(
        """SELECT activity_id,created_at,kind,event_id,capability,message,metadata
           FROM activity ORDER BY activity_id DESC LIMIT $1""",
        min(max(limit, 1), 300),
    )
    result = []
    for row in rows:
        item = dict(row)
        if isinstance(item["metadata"], str):
            item["metadata"] = json.loads(item["metadata"])
        result.append(item)
    return result


@app.get("/dashboard")
async def dashboard_summary(request: Request) -> dict[str, int]:
    row = await request.app.state.pool.fetchrow(
        """SELECT
             (SELECT count(*) FROM events) AS events,
             (SELECT count(*) FROM activations) AS activations,
             (SELECT count(*) FROM proposals) AS proposals,
             (SELECT count(*) FROM activations WHERE status='running') AS active_agents"""
    )
    return dict(row)


@app.get("/stream")
async def activity_stream(request: Request) -> StreamingResponse:
    async def stream():
        pubsub = request.app.state.redis.pubsub()
        await pubsub.subscribe(settings.activity_channel)
        try:
            yield "retry: 2500\n\n"
            while True:
                if await request.is_disconnected():
                    break
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message:
                    payload = message["data"]
                    entry = json.loads(payload) if isinstance(payload, str) else payload
                    yield f"id: {entry['activity_id']}\nevent: activity\ndata: {json.dumps(entry)}\n\n"
                else:
                    yield ": keep-alive\n\n"
        finally:
            await pubsub.aclose()

    return StreamingResponse(
        stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# Static files are mounted last so application API routes retain precedence.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui")
