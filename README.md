# AgentSignalMesh: first runnable slice

This repository contains a small, event-driven runtime based on
[`AgentSignalMesh_system_design.md`](AgentSignalMesh_system_design.md). It exercises the
foundation path: accept canonical events, publish them to Kafka-compatible Redpanda, persist
an immutable event record, update a Redis projection, route signals to registered capabilities,
and save shadow proposals and activation audit records in PostgreSQL.

The app is deliberately a modular monolith for this first version. It keeps event ingestion,
projection, routing, and agent execution in one deployable service while retaining interfaces
that can later be split into independently scaled services. It does not execute external actions.

## Start the stack

Requirements: Docker Engine and the Docker Compose plugin. The first run downloads the service
images and pulls `smollm2:360m` into the Ollama service; Ollama is optional at runtime, and the
agent uses a deterministic rationale if the model is still downloading or unavailable.

```sh
docker compose up --build
```

The checked-in `.env.example` contains local demo settings and is loaded by Compose. The stack
publishes the API on `http://localhost:8000`, Kafka on `localhost:19092`, PostgreSQL on
`localhost:5432`, Redis on `localhost:6379`, and Ollama on `localhost:11435` (container port 11434).

## Send an event

In another terminal:

```sh
curl -sS http://localhost:8000/events \
  -H 'content-type: application/json' \
  --data-binary @examples/order-cancelled.json
```

Try the other registered signals with `examples/technician-breakdown.json` and
`examples/job-completed.json` in place of the cancellation file.

The API returns an event ID and Kafka topic/partition/offset. A cancellation activates
`pull_forward_planner`. A breakdown report activates `breakdown_classifier` and
`recovery_planner`. A completed job activates `route_optimizer`. Unsupported event types are
still recorded, but do not invoke a capability.

Open `http://localhost:8000` for the live runtime UI. Select **Start live demo** to run two
independent input agents continuously: `ops_signal_generator` uses `qwen2.5:0.5b` and
`field_activity_generator` uses `smollm2:360m`. They alternate generating bounded field-service
events and publish them into `mesh.events`. The capability agents use different task prompts and
the same two small models in separate roles. The UI shows generator prompts/responses, Kafka
handoffs, projection changes, capability activations, model requests/responses, and proposals.

The feedback loop is deliberately delayed: after downstream agents finish and save proposals,
the worker queues those results against the originating generator. That generator receives the
recent downstream feedback as context on its next turn, after the next interval. Stop the loop
with the same button. You can also send a one-off signal while the loop is stopped or running.

Inspect the resulting audit trail and proposals:

```sh
curl -sS http://localhost:8000/activations
curl -sS http://localhost:8000/proposals
curl -sS http://localhost:8000/health
```

Application logs are newline-delimited JSON. Each `agent_triggered`, `proposal_created`, and
failure record includes `event_id`, `event_type`, and `capability`; proposal records also include
the proposal ID and whether Ollama or the deterministic fallback supplied the rationale.

## Runtime shape

```text
Model input agents -> POST /events -> Redpanda topic mesh.events -> consumer
      ^                                                        |-> PostgreSQL audit + activity
      |                                                        |-> Redis entity projection
      `------ delayed downstream feedback <- capability registry -> model-backed proposal
                                                                  `-> Redpanda topic mesh.proposals
```

PostgreSQL is the durable event, activity, activation, and proposal store. Redis holds rebuildable
last-event projections, the live activity pub/sub channel, and the simulator feedback queue. The
UI loads its history from PostgreSQL and receives new activity over Server-Sent Events. Kafka
consumer offsets are committed after downstream processing. Event IDs and `(event_id, capability)`
constraints make stored records replay-safe. The proposal topic can contain duplicate publications
if a process crashes after publishing but before committing its input offset; consumers should
deduplicate by `proposal_id`.

The registry is explicit in `app/registry.py`; each signal maps to a bounded list of capability
activations with a task-specific prompt and model choice. Generator models can create only a
small allowlist of event types and the runtime validates their event shape before publishing.
Capability models explain bounded proposals; they cannot select tools, alter policy, or commit an
action. Proposals are always marked `shadow` and require a future action gateway before side effects.

## Useful local commands

```sh
docker compose ps
docker compose logs -f app
docker compose down
```

`docker compose down -v` also removes the local demo data volumes. Use it only when you want to
reset the event history, projections, and pulled model.

## First-version boundaries

- PostgreSQL schema is created by the app on startup; migrations are not yet introduced.
- Redis stores the latest received event per entity key, not a fully merged domain model.
- The example capabilities produce review proposals; they do not contain field-service solvers.
- Kafka schema registry, distributed tracing/metrics, authentication, durable workflow orchestration,
  policy enforcement, action execution, and production secrets management remain future increments.
- The sample compose credentials and exposed ports are for local development only.
