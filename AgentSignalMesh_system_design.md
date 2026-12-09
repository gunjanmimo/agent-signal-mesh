# AgentSignalMesh

## A Domain-General, Event-Driven Runtime for Continuously Observing, Coordinating, and Executing Autonomous Agents

**Document type:** Research-oriented platform architecture and system design proposal\
**Version:** 2.0\
**Date:** 9 December 2026\
**Project:** AgentSignalMesh (`agent-signal-mesh`)\
**Status:** Proposed generic runtime architecture; field service is the reference implementation

**Version 2.0 changes:** Reframed the document as AgentSignalMesh, introduced domain-neutral abstractions and adapter contracts, generalized goals and metrics, and explicitly separated reusable platform architecture from field-service reference scenarios.

------------------------------------------------------------------------

## Abstract

AgentSignalMesh is a proposed reusable runtime for building autonomous, event-driven systems in domains where the environment changes continuously, decisions depend on shared and evolving state, multiple capabilities must coordinate, and actions must be executed safely against real systems.

The platform is not designed for one industry. It targets a recurring class of problems found in field service, supply chains, financial operations, cloud infrastructure, software delivery, smart buildings, industrial systems, and enterprise workflows. In each domain, events describe what happened; a shared world model describes what is true now; an opportunity engine identifies what may be worth doing; agents and deterministic services propose responses; policy and optimization layers validate feasibility; durable workflows coordinate long-running work; and a controlled action gateway commits and reconciles side effects.

The central thesis is that production-grade autonomy should not be built as a collection of isolated LLM agents manually invoked for individual tasks. It should be built as a continuously operating system with:

- A durable event backbone for replayable signals and independent consumers.
- A domain-neutral world model composed from authoritative records and versioned projections.
- An opportunity engine that detects, correlates, prioritizes, deduplicates, and tracks actionable work.
- A registry-driven agent runtime that activates logical capabilities on demand rather than running one LLM loop per entity.
- A context manager that supplies purpose-specific, provenance-aware snapshots.
- Deterministic policy, rules, predictive models, and optimization solvers alongside LLM reasoning.
- Durable workflows for asynchronous and long-running processes.
- A controlled action gateway for authorization, concurrency control, idempotency, execution, reconciliation, and audit.
- Simulation, observability, and feedback loops for safe evaluation and continuous improvement.

A home-service field-operations environment is used throughout parts of this document as a concrete reference implementation because it exposes difficult coordination problems: changing capacity, jobs, schedules, routes, customer responses, and external system constraints. Those entities and workflows are examples, not platform assumptions. A domain adapter and domain-specific model can map any qualifying environment into the same runtime abstractions.

The intended outcome is a reusable autonomy layer that continuously observes an environment, maintains a trustworthy view of its state, identifies valuable actions, evaluates their consequences, and executes permitted changes while preserving domain-specific constraints and human-defined objectives.
------------------------------------------------------------------------

## 1. Motivation: Why a New Architecture Is Needed

### 1.1 A general class of continuously changing environments

Many operational domains share the same underlying systems problem: the
world changes continuously, signals arrive from multiple systems, the
current state is distributed, decisions interact, and actions have
real-world consequences. Examples include a cloud platform responding
to incidents, a supply chain reacting to inventory and shipment changes,
a financial operation managing positions and risk, or an enterprise
workflow responding to approvals and deadlines.

The reference implementation used in this document is a field-service
operation with hundreds or thousands of technicians and several thousand
service orders each day. Its state changes throughout the day:

-   A technician completes a job earlier or later than expected.
-   A customer cancels, reschedules, or becomes unavailable.
-   A technician reports a vehicle breakdown or personal emergency.
-   A job takes longer than planned.
-   A new urgent order enters the system.
-   A technician becomes available earlier than expected.
-   A route becomes inefficient because of traffic, geography, or a
    schedule change.
-   A customer with a future appointment may be willing to accept an
    earlier appointment.
-   A technician may have unused capacity that could be converted into
    revenue.
-   A change in one technician's route may create an opportunity or
    constraint for another technician.

These events are interdependent. A cancellation is not merely an
order-status update: it may create a time window that can be used by
another job. A breakdown is not merely a technician-status update: it
may require the reassignment of several jobs, customer communication,
route recalculation, and a reassessment of nearby technicians' capacity.

In this reference domain, the business is a dynamic network of technicians, orders, customers, territories, routes, resources, and commitments. In another domain, these entities are replaced by the relevant assets, processes, actors, resources, and commitments; the runtime architecture remains the same.

Traditional scheduling systems tend to operate through a mixture of
periodic batch processes, dispatcher decisions, static optimization, and
point-to-point integrations. These systems can be effective, but they
often struggle to coordinate many small, interdependent changes
continuously.

### 1.2 Why conventional task-oriented agents are insufficient

A conventional agent typically follows a bounded interaction:

1.  Receive a task.
2.  Retrieve some context.
3.  Reason about the task.
4.  Call one or more tools.
5.  Return a result.

This is useful for isolated tasks, but it does not by itself provide a
coherent operating model for a business that changes continuously.

Several limitations appear when a task-oriented agent model is scaled
across an operational network:

**Fragmented context.** Each agent may retrieve a different view of a
technician, order, or route. One agent may reason from stale
availability while another has already changed the schedule.

**Reactive invocation.** An agent acts only when something explicitly
invokes it. The system lacks a first-class mechanism for continuously
detecting opportunities and deciding which capability should respond.

**Duplicated reasoning.** Multiple agents may independently discover the
same opportunity, calculate overlapping plans, or attempt conflicting
actions.

**Weak lifecycle management.** A process that waits for a customer
response for several hours cannot safely depend on a single in-memory
agent execution.

**Uncontrolled tool access.** If agents can directly call operational
APIs, concurrent decisions may violate schedule constraints or create
duplicate customer communications.

**Poor global optimization.** An agent optimizing one technician's route
may make a locally attractive change that reduces the profitability or
feasibility of the wider network.

**Limited auditability.** A natural-language explanation is not a
sufficient record of what state was observed, which constraints were
checked, which alternatives were considered, and what action was
actually committed.

The problem is therefore not simply how to make individual agents
smarter. It is how to make many autonomous decision-making capabilities
operate coherently over one changing environment.

### 1.3 The trading-system analogy

A useful analogy is a trading operation.

A trading system continuously observes market signals, maintains a
current view of positions and risk, detects opportunities, evaluates
possible actions, applies limits, executes transactions, and observes
the results.

The field-service reference implementation has a similar structure, although its time scale and constraints differ:

  -----------------------------------------------------------------------
  Trading operation                   Field-service operation
  ----------------------------------- -----------------------------------
  Market events                       Operational events

  Instruments and positions           Technicians, orders, routes, and
                                      appointments

  Portfolio state                     Network-wide operational state

  Alpha/opportunity signals           Capacity, recovery, and revenue
                                      opportunities

  Risk limits                         Service, safety, labor, and
                                      customer constraints

  Trade proposal                      Scheduling or dispatch proposal

  Order execution                     External scheduling/API action

  Position reconciliation             Operational state reconciliation

  Portfolio optimization              Network-wide workforce and route
                                      optimization
  -----------------------------------------------------------------------

The analogy is useful because it shifts the design from "invoke an agent
to do a task" to "operate a continuously updated decision system."

Every domain has its own hard constraints. In field service these include customer commitments, technician skills, labor rules, job-duration uncertainty, geography, and physical constraints. In cloud operations they may include availability objectives, blast-radius limits, and deployment policies; in finance they may include exposure, liquidity, and regulatory limits. A mathematically attractive plan is not necessarily an acceptable operational plan.

### 1.4 The proposed shift

The proposed system makes five architectural shifts:

1.  **From task invocation to event-driven activation.** Operational
    changes become signals that activate relevant capabilities.
2.  **From isolated agent memory to shared operational context.** Agents
    reason over a consistent, versioned representation of the business.
3.  **From agent-to-agent calls to opportunity and event coordination.**
    Agents communicate through explicit events, proposals, and workflows
    rather than hidden conversational dependencies.
4.  **From free-form action to constrained execution.** Agents propose
    actions; deterministic policy and validation layers decide whether
    those actions can be committed.
5.  **From local optimization to hierarchical optimization.** The system
    optimizes at technician, territory, and network levels.

------------------------------------------------------------------------

## 2. Goals and Non-Goals

### 2.1 Goals

The platform should:

-   Continuously ingest signals from domain systems, APIs, webhooks,
    databases, devices, queues, files, and human interactions.
-   Maintain a reliable, current view of domain entities, resources,
    processes, relationships, commitments, and constraints.
-   Detect operational exceptions and commercial opportunities without
    requiring a human to manually invoke an agent.
-   Route work to the correct capability based on event type, affected
    entities, policies, and opportunity value.
-   Support thousands of logical operational entities without requiring
    a permanently running LLM process for each entity.
-   Coordinate local and cross-entity decisions.
-   Support long-running workflows that wait for external events,
    approvals, responses, timers, or actions by people and systems.
-   Support domain-specific optimization such as scheduling, routing,
    resource allocation, portfolio constraints, or infrastructure planning.
-   Use LLMs where language understanding, ambiguity resolution, or
    flexible reasoning is valuable.
-   Execute actions safely through a controlled gateway.
-   Maintain complete traceability from source event to decision,
    proposal, execution, and outcome.
-   Operate autonomously for well-bounded, policy-compliant actions
    while escalating exceptional or unsafe cases.
-   Measure domain-specific outcomes such as reliability, throughput,
    cost, utilization, service quality, risk, and successful completion.

### 2.2 Non-goals

The initial platform is not intended to:

-   Replace every existing system of record, domain application,
    workflow engine, control plane, or specialist operational platform.
-   Give LLMs unrestricted write access to operational systems.
-   Keep one continuously reasoning LLM process alive for every
    technician or order.
-   Recompute every route globally after every event.
-   Treat a vector database as the authoritative operational database.
-   Assume that every operational decision requires an LLM.
-   Guarantee zero human intervention in every exceptional circumstance.
-   Optimize revenue at the expense of safety, legal constraints,
    contractual commitments, or customer trust.

### 2.3 Definition of success

Success should be measured in domain outcomes, not the number of agents
deployed. Metrics must be selected by each implementation and tied to
its real objective function.

Generic candidate metrics include:

-   Value created or loss avoided per unit of time and operating cost.
-   Resource utilization and throughput.
-   Reliability, availability, and successful completion rate.
-   Time from signal arrival to validated action.
-   Constraint violations, risk exposure, and unintended side effects.
-   Human intervention and escalation rates.
-   Customer, operator, or end-user experience where applicable.

For the field-service reference implementation, additional metrics
include technician utilization, travel time, jobs completed within
promised windows, recovered jobs, customer acceptance, and avoidable
reschedules or cancellations.
-   Number of manual dispatcher interventions.
-   Time from signal arrival to validated action.
-   Percentage of actions completed successfully by external systems.
-   Duplicate or conflicting action rate.
-   Stale-context decision rate.
-   Constraint violation rate.
-   Cost per successful autonomous action.
-   Human escalation rate by workflow type.

A reduction in human interventions is only a success if the domain's
quality, safety, compliance, and reliability requirements remain within
defined limits.


### 2.4 Domain model and portability

AgentSignalMesh separates reusable runtime primitives from domain-specific
semantics. The runtime should not hard-code concepts such as technician,
route, trade, appointment, customer, portfolio, server, or shipment.
Instead, each implementation supplies a domain model and adapters that
map its concepts onto a small set of platform abstractions.

| Platform abstraction | Meaning | Field-service example | Other examples |
|---|---|---|---|
| Entity | A uniquely identifiable object with lifecycle and state | Technician, job, route | Server, shipment, account, work item |
| Resource | Something constrained or consumed by work | Technician capacity, vehicle, time slot | CPU, inventory, capital, machine time |
| Event | An immutable fact or observation | Job completed, appointment cancelled | Deployment failed, payment settled, stock changed |
| State projection | Current queryable view derived from authoritative data and events | Technician availability | Service health, inventory position, account exposure |
| Opportunity | A condition that may justify evaluation or action | Recover a job, fill an open slot | Remediate incident, rebalance inventory, investigate risk |
| Capability | A registered unit of work that can evaluate or act | Route optimizer, customer-response interpreter | Incident triage, replenishment planner, compliance review |
| Constraint / policy | A hard or soft rule governing acceptable outcomes | Skill, shift, service window | SLO, credit limit, safety interlock, approval threshold |
| Proposal | A structured candidate action with expected effects | Reassign a job | Roll back deployment, transfer stock, request approval |
| Workflow | A durable process spanning time and external signals | Offer an earlier appointment | Incident recovery, procurement approval, release process |
| Action | A side effect committed through an authorized integration | Update a schedule, send a message | Restart a service, create an order, execute a transaction |

A domain integration implements five contracts:

1. **Entity and state contract:** identifiers, schemas, relationships,
   authoritative owners, versioning, and lifecycle transitions.
2. **Event contract:** source adapters, canonical event types, event-time
   semantics, identity, causation, and schema evolution.
3. **Policy and constraint contract:** hard constraints, soft objectives,
   authorization rules, escalation boundaries, and autonomy levels.
4. **Capability contract:** inputs, outputs, required context, tools,
   permissions, execution budgets, and supported opportunity types.
5. **Action contract:** commands, external API adapters, idempotency,
   concurrency preconditions, reconciliation, and compensation behavior.

The platform core should operate on these contracts and avoid branching
on industry-specific nouns. Domain-specific logic belongs in versioned
schemas, adapters, policies, capability implementations, and optimization
models. This is the main mechanism that makes the architecture reusable
rather than a field-service product with configurable labels.

Potential domains and representative mappings:

- **Field service:** technician/job/route, availability and travel
  constraints, recovery and appointment opportunities.
- **Cloud and infrastructure operations:** service/node/deployment,
  capacity and SLO constraints, incident and remediation opportunities.
- **Supply chain:** SKU/warehouse/shipment/supplier, inventory and lead-time
  constraints, replenishment and rerouting opportunities.
- **Financial operations:** account/instrument/position/order, exposure
  and regulatory constraints, risk and execution opportunities.
- **Software delivery:** repository/build/release/incident, dependency and
  quality constraints, test, repair, and deployment opportunities.
- **Industrial and smart-building systems:** device/asset/process,
  safety and energy constraints, maintenance and control opportunities.
- **Enterprise workflows:** case/document/approval/deadline, authority and
  policy constraints, completion and exception-handling opportunities.

Not every domain needs every subsystem. A small implementation may use
PostgreSQL plus a worker queue and a durable workflow engine; a high-volume
implementation may require Kafka, stream processing, distributed
projections, and hierarchical optimization. The abstractions are stable;
the deployment topology is workload-dependent.

------------------------------------------------------------------------

## 3. Core Design Principles

### 3.1 Events are facts, commands are requests

An event records something that has happened or has been observed, such as
`ResourceUnavailable`, `PaymentSettled`, `DeploymentFailed`, or
`WorkItemCompleted`. In the field-service reference domain, examples
include `OrderCancelled` and `TechnicianBreakdownReported`.

A command requests something to happen, such as `AllocateResource`,
`InitiateRemediation`, or `RequestApproval`. Domain-specific commands
include `ReassignOrder` or `UpdateRoute`.

Events should be immutable facts. Commands should be validated and may
be rejected. A command being issued does not mean the requested action
succeeded.

### 3.2 State is shared, versioned, and reconstructable

Agents should not maintain private, competing copies of operational
truth. They should retrieve context from shared services and receive
versioned snapshots.

The current state should be reconstructable from authoritative records
and event history, subject to retention and snapshot policies.

### 3.3 Agents propose; policy and execution layers commit

An agent can interpret a signal and generate a proposal. It should not
bypass authorization, business rules, concurrency checks, or
external-system reconciliation.

### 3.4 Deterministic systems handle deterministic work

Use rules, state machines, SQL, stream processors, and optimization
solvers for tasks that can be expressed precisely. Use LLMs for
ambiguous or unstructured information and for reasoning that benefits
from language understanding.

### 3.5 Local decisions should be globally aware

A local decision must consider the wider system constraints relevant to its domain. A component-level optimizer should know when to request a wider optimization rather than silently making a locally optimal but globally harmful change.

### 3.6 Every action must be explainable and attributable

For every committed action, record:

-   Triggering event(s).
-   Context snapshot and version(s).
-   Policy version.
-   Agent/capability version.
-   Optimization model and parameters, if applicable.
-   Candidate alternatives and objective values where practical.
-   Selected proposal and rationale.
-   Validation results.
-   External request and response identifiers.
-   Final observed state.
-   Any compensation or recovery action.

### 3.7 Autonomy is bounded by policy

The system should have explicit autonomy levels and hard constraints. It
should not infer permission from an LLM's confidence score.

------------------------------------------------------------------------

## 4. High-Level Architecture

The architecture is organized into eight logical layers.

``` text
+-----------------------------------------------------------------------+
|                         EXTERNAL SYSTEMS                              |
| Mobile Apps | GPS | CRM | Booking | Scheduling | Messaging | Payments |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|                    EVENT INGESTION AND NORMALIZATION                  |
| API Gateway | Webhooks | CDC | Pollers | Validation | Schema Registry |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|                      EVENT BACKBONE                                  |
| Kafka / Redpanda | Topics | Partitions | Consumer Groups | Replay     |
+----------------------+----------------------------+-------------------+
                       |                            |
                       v                            v
+------------------------------+       +-------------------------------+
| OPERATIONAL STATE PROJECTIONS|       | STREAM PROCESSING             |
| PostgreSQL | Redis | PostGIS |       | Correlation | Windows | Rules |
+---------------+--------------+       +---------------+---------------+
                |                                      |
                +-------------------+------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|                    SHARED DOMAIN WORLD MODEL                          |
| Entities | Resources | Relationships | Processes | Constraints | Policy |
| Context API | Versioning | Snapshot | Provenance | Freshness          |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|               OPPORTUNITY AND SIGNAL ENGINE                           |
| Detection | Correlation | Deduplication | Prioritization | Expiration  |
| Opportunity Lifecycle | Impact Scope | Capability Requirements       |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|                 AGENT RUNTIME AND REGISTRY                            |
| Signal Router | Agent Registry | Capability Workers | Context Manager |
| LLM Reasoning | Rules | Predictive Models | Tool Discovery             |
+----------------------+----------------------------+-------------------+
                       |                            |
                       v                            v
+------------------------------+       +-------------------------------+
| DURABLE WORKFLOW ORCHESTRATOR|       | OPTIMIZATION ENGINE            |
| Timers | Signals | Retries   |       | Assignment | Routing | CP-SAT  |
| Compensation | Long-running  |       | Feasibility | Scoring | Solver |
+---------------+--------------+       +---------------+---------------+
                |                                      |
                +-------------------+------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|                  ACTION COORDINATION AND GATEWAY                       |
| Authorization | Version Checks | Reservations | Validation | Idempotency|
| External API Adapters | Reconciliation | Compensation | Audit         |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|                    FEEDBACK AND OBSERVABILITY                         |
| Outcomes | Metrics | Traces | Decision Logs | Simulation | Evaluation |
+-----------------------------------------------------------------------+
                                    |
                                    +-----------> New operational events
```

The diagram represents logical responsibilities, not necessarily
separate deployable microservices. Early implementations should avoid
excessive service fragmentation. Components can initially be modules or
a small number of deployable services, then separated when scale,
ownership, or fault isolation requires it.

------------------------------------------------------------------------

## 5. Event Ingestion and Event Backbone

### 5.1 Sources of events

Potential event sources include:

-   Domain applications and systems of record.
-   APIs, webhooks, message queues, and change-data-capture feeds.
-   Databases, files, batch imports, and manual uploads.
-   Devices, sensors, telemetry, and edge gateways.
-   Human interactions, approvals, and communication channels.
-   External data providers and partner platforms.
-   Internal agent, workflow, policy, and optimization services.

For the field-service reference implementation, these sources include
mobile applications, GPS providers, field-service management and
scheduling platforms, CRM, booking, customer messaging, payments,
traffic/weather providers, and dispatcher tools.

External systems may provide webhooks, APIs, change-data-capture feeds,
or files. Each integration should be implemented through an adapter that
converts source-specific data into canonical events.

### 5.2 Canonical event envelope

All normalized events should follow a common envelope. Domain-specific
payloads can evolve independently.

Example:

``` json
{
  "event_id": "evt_01JEXAMPLE",
  "event_type": "technician.breakdown_reported",
  "event_version": 1,
  "occurred_at": "2026-12-09T08:42:11Z",
  "observed_at": "2026-12-09T08:42:13Z",
  "ingested_at": "2026-12-09T08:42:14Z",
  "producer": {
    "system": "technician_mobile",
    "version": "4.8.2"
  },
  "tenant_id": "company_001",
  "region_id": "dallas",
  "entity_keys": {
    "technician_id": "TECH-1024",
    "route_id": "ROUTE-1024-20261209"
  },
  "correlation_id": "incident_8821",
  "causation_id": null,
  "idempotency_key": "mobile:breakdown:8821",
  "trace_id": "trace_abc123",
  "payload": {
    "location": {
      "latitude": 32.7767,
      "longitude": -96.7970
    },
    "breakdown_type": "vehicle_unavailable",
    "reported_affected_orders": [
      "ORD-101",
      "ORD-102",
      "ORD-103"
    ]
  }
}
```

The envelope should distinguish:

-   `occurred_at`: when the source says the event happened.
-   `observed_at`: when the source or adapter observed it.
-   `ingested_at`: when the platform accepted it.

This distinction is essential for delayed mobile connectivity,
out-of-order events, and operational latency measurement.

### 5.3 Event taxonomy

A starting event taxonomy:

``` text
technician.*
  technician.location_updated
  technician.availability_changed
  technician.shift_started
  technician.shift_ended
  technician.breakdown_reported
  technician.breakdown_resolved
  technician.job_started
  technician.job_completed
  technician.delay_reported
  technician.skill_or_equipment_changed

order.*
  order.created
  order.cancelled
  order.rescheduled
  order.priority_changed
  order.customer_availability_changed
  order.assignment_changed
  order.status_changed
  order.duration_estimate_updated

route.*
  route.created
  route.updated
  route.stop_added
  route.stop_removed
  route.inefficiency_detected
  route.constraint_violated

customer.*
  customer.offer_requested
  customer.offer_sent
  customer.offer_accepted
  customer.offer_rejected
  customer.communication_failed

opportunity.*
  opportunity.detected
  opportunity.updated
  opportunity.claimed
  opportunity.expired
  opportunity.resolved

agent.*
  agent.execution_requested
  agent.execution_started
  agent.proposal_created
  agent.execution_failed
  agent.execution_completed

action.*
  action.requested
  action.validated
  action.rejected
  action.committed
  action.failed
  action.reconciled
```

Event names should describe facts, not implementation details. For
example, `order.assignment_changed` is preferable to
`pull_forward_agent_updated_order`.

### 5.4 Kafka topic design

A possible initial topic layout:

  -----------------------------------------------------------------------------
  Topic                         Key                     Purpose
  ----------------------------- ----------------------- -----------------------
  `ops.technician.events.v1`    `technician_id`         Technician lifecycle
                                                        and status

  `ops.order.events.v1`         `order_id`              Order lifecycle

  `ops.route.events.v1`         `route_id` or           Route changes
                                `technician_id`         

  `ops.customer.events.v1`      `customer_id` or        Customer interactions
                                `order_id`              

  `ops.location.events.v1`      `technician_id`         Location updates

  `ops.opportunity.events.v1`   `opportunity_id`        Opportunity lifecycle

  `ops.agent.commands.v1`       `entity_id` or          Requests for agent work
                                `workflow_id`           

  `ops.agent.results.v1`        `workflow_id`           Agent results and
                                                        proposals

  `ops.action.commands.v1`      `entity_id`             Validated action
                                                        requests

  `ops.action.results.v1`       `action_id`             Execution results

  `ops.deadletter.v1`           original key            Unprocessable events
  -----------------------------------------------------------------------------

Avoid creating a topic for every event type or every technician. Topics
should reflect retention, access, throughput, ownership, and processing
requirements.

### 5.5 Partitioning and ordering

Kafka ordering is guaranteed within a partition, not across the whole
cluster.

Use entity keys to preserve order where needed:

-   Technician lifecycle events: `technician_id`.
-   Order lifecycle events: `order_id`.
-   Route updates: `route_id` or `technician_id`.
-   Opportunity lifecycle events: `opportunity_id`.

There is no automatic total ordering across technician, order, and route
topics. Cross-entity operations must use version checks, transactions,
workflow coordination, or explicit consistency rules.

Partition counts should be based on measured throughput, desired
parallelism, key distribution, and future growth. Avoid assuming that
the number of technicians should equal the number of partitions.

### 5.6 Delivery semantics and correctness

A practical design should assume at-least-once delivery and make
consumers idempotent.

Kafka transactions can provide exactly-once processing semantics within
supported Kafka read-process-write flows. They do not automatically make
external API calls, SMS messages, or database changes exactly once.

For external side effects:

-   Give every action a stable idempotency key.
-   Persist action intent before execution.
-   Track execution state.
-   Reconcile uncertain outcomes.
-   Use transactional outbox/inbox patterns where appropriate.
-   Never assume a timeout means the external action failed.

### 5.7 Event schema governance

Use a schema registry and a serialization format such as Avro, Protobuf,
or JSON Schema.

Define compatibility rules, ownership, required fields, deprecation
procedures, and event-version migration. Consumers should tolerate
additive optional fields and reject unsupported breaking changes safely.

### 5.8 Event retention and replay

Kafka is the event transport and replay layer, but it should not
automatically be treated as the only permanent business audit store.

Retention should reflect replay needs, privacy requirements, storage
cost, and operational policy. Important business decisions and actions
should also be recorded in durable audit tables or an immutable audit
store.

------------------------------------------------------------------------

## 6. Shared Operational World Model

### 6.1 Purpose

The shared operational world model is the system's current, queryable
representation of the business.

It is not a single LLM context window. It is a set of authoritative
records, state projections, APIs, and versioned snapshots that allow any
capability to retrieve the information relevant to a decision.

### 6.2 Core entities

**Technician**

-   Identity and employment/contract status.
-   Skills, certifications, and equipment.
-   Home base and current location.
-   Shift and working-hour constraints.
-   Availability and current status.
-   Assigned route and jobs.
-   Capacity and utilization.
-   Vehicle or equipment status.

**Order**

-   Customer and service address.
-   Service type and required skills.
-   Estimated duration and uncertainty.
-   Priority and SLA.
-   Appointment window.
-   Status and assignment.
-   Revenue, expected cost, and contribution margin.
-   Customer availability and communication preferences.
-   Required parts or equipment.

**Route**

-   Technician and service date.
-   Ordered stops.
-   Travel-time estimates.
-   Service durations.
-   Time-window feasibility.
-   Breaks and working-hour constraints.
-   Route version and optimization metadata.

**Customer**

-   Contact preferences and consent.
-   Availability.
-   Appointment history.
-   Communication state.
-   Relevant service constraints.

**Territory**

-   Geographic boundaries.
-   Technician pool.
-   Demand and capacity.
-   Territory-level policies.
-   Cross-territory transfer rules.

**Opportunity**

-   Type and affected entities.
-   Expected value.
-   Feasibility and confidence.
-   Priority and expiry.
-   Required capabilities.
-   Current lifecycle status.

**Action**

-   Requested operation.
-   Target entities.
-   Preconditions.
-   Idempotency key.
-   Validation and execution status.
-   External-system references.
-   Final observed outcome.

### 6.3 Data ownership

A recommended ownership model:

-   PostgreSQL: authoritative business records, assignments, action
    records, policy versions, and workflow references.
-   Redis: rebuildable low-latency state projections, caches, ephemeral
    coordination, and short-lived reservations.
-   Kafka: event transport and replay within configured retention.
-   PostGIS: geospatial queries and spatial relationships, usually
    within PostgreSQL.
-   Object storage: large documents, attachments, raw payload archives,
    and selected immutable artifacts.
-   Optional vector store: semantic retrieval over unstructured notes,
    manuals, and historical documents.
-   Optional graph database: complex relationship traversal where a
    relational model becomes insufficient.

Do not duplicate authoritative business ownership across multiple
databases without explicit synchronization and conflict rules.

### 6.4 Redis state model

Example keys:

``` text
technician:{id}:current
technician:{id}:route:{date}
technician:{id}:availability
order:{id}:current
territory:{id}:capacity
opportunity:{id}:current
reservation:{resource_id}:{time_window}
```

Redis can support:

-   Fast state retrieval.
-   Sorted sets for time-based queues.
-   Geospatial indexes for nearby technician candidates.
-   Short-lived locks or leases.
-   Expiring reservations.
-   Cached route and capacity snapshots.

Redis should be treated as a projection or coordination system, not the
final authority for a committed appointment or assignment.

### 6.5 Context snapshots

An agent should request a purpose-specific context snapshot, rather than
receiving the entire business state.

Example:

``` json
{
  "context_id": "ctx_8821",
  "created_at": "2026-12-09T08:43:00Z",
  "freshness": {
    "technician_state_age_ms": 400,
    "route_state_age_ms": 800,
    "order_state_age_ms": 250
  },
  "versions": {
    "technicians": {
      "TECH-1024": 19,
      "TECH-1025": 32
    },
    "orders": {
      "ORD-101": 8,
      "ORD-102": 12
    },
    "routes": {
      "ROUTE-1024-20261209": 48
    }
  },
  "data": {
    "technicians": [],
    "orders": [],
    "routes": [],
    "constraints": []
  }
}
```

A context snapshot should record data provenance, version, freshness,
and any omitted or unavailable fields.

### 6.6 Context consistency

A context snapshot assembled from several services may not be a globally
atomic snapshot.

The platform should therefore:

-   Include entity versions and observation timestamps.
-   Define acceptable staleness by decision type.
-   Revalidate critical preconditions immediately before execution.
-   Use stronger transactional consistency for commitments.
-   Reject or recompute proposals if relevant state has changed.

For example, GPS position can tolerate a short delay, but appointment
assignment and technician availability require strict validation at
commit time.

------------------------------------------------------------------------

## 7. Opportunity Engine: From Events to Actionable Work

### 7.1 Why an opportunity layer is needed

If every event directly invokes one or more agents, the system can
create duplicated work, excessive reasoning, and noisy execution.

The opportunity engine provides an intermediate abstraction.

An event describes a change. An opportunity describes a potentially
valuable problem or action that may need to be resolved.

Examples:

-   A cancellation may create a fill-capacity opportunity.
-   A breakdown may create a recovery opportunity.
-   A technician finishing early may create a pull-forward opportunity.
-   A route update may create a travel-reduction opportunity.
-   A future appointment may become eligible for an earlier slot.
-   A group of nearby jobs may create a consolidation opportunity.

One event can create several opportunities. Several events can be
correlated into one opportunity.

### 7.2 Opportunity lifecycle

``` text
DETECTED
   |
   v
ENRICHING
   |
   v
OPEN
   |
   +------> CLAIMED
   |           |
   |           v
   |       EVALUATING
   |           |
   |           v
   |       PROPOSED
   |           |
   |           v
   |       VALIDATING
   |           |
   |           v
   |       EXECUTING
   |           |
   |           v
   |       RESOLVED
   |
   +------> EXPIRED
   |
   +------> DISMISSED
   |
   +------> SUPERSEDED
```

The lifecycle should be explicit and persisted. A process restart must
not lose the fact that an opportunity is claimed or awaiting customer
response.

### 7.3 Opportunity record

``` json
{
  "opportunity_id": "opp_001",
  "type": "TECHNICIAN_CAPACITY_AVAILABLE",
  "status": "OPEN",
  "tenant_id": "company_001",
  "region_id": "dallas",
  "affected_entities": {
    "technician_ids": ["TECH-1024"],
    "order_ids": []
  },
  "trigger_event_ids": ["evt_01", "evt_02"],
  "estimated_value": {
    "currency": "USD",
    "incremental_contribution_margin": 85.0
  },
  "feasibility": {
    "score": 0.94,
    "hard_constraints_checked": false
  },
  "priority": 80,
  "required_capabilities": [
    "find_eligible_future_orders",
    "evaluate_route_insertion",
    "prepare_customer_offer"
  ],
  "created_at": "2026-12-09T09:00:00Z",
  "expires_at": "2026-12-09T11:00:00Z",
  "version": 1
}
```

Estimated value and feasibility are estimates, not permission to
execute.

### 7.4 Prioritization

A simple opportunity priority score may combine:

-   Expected incremental contribution margin.
-   Probability of successful execution.
-   Urgency and time-to-expiry.
-   Customer and SLA impact.
-   Operational risk.
-   Compute and communication cost.

For example:

``` text
priority =
    expected_value
    * probability_of_success
    * urgency_multiplier
    - operational_risk_penalty
    - execution_cost
```

This score is a ranking aid, not a substitute for hard constraints or a
globally optimal allocation. Avoid allowing a crude score to compare
incomparable business outcomes without normalization.

### 7.5 Claiming and deduplication

The engine should prevent multiple workers from independently claiming
the same opportunity.

Use a durable claim record with:

-   Claim owner.
-   Claim lease expiry.
-   Attempt number.
-   Workflow ID.
-   Opportunity version.

Leases should be renewable and recoverable. A worker crash should not
leave an opportunity permanently claimed.

Duplicate opportunities can be merged using affected entity sets,
trigger correlation, time windows, and semantic rules. Merging must
preserve all source event references.

------------------------------------------------------------------------

## 8. Agent Registry and Runtime

### 8.1 Logical agents, not permanent LLM loops

The architecture distinguishes a logical agent from its execution
process.

A logical agent is a registered capability with:

-   Identity and version.
-   Responsibility.
-   Event subscriptions or activation conditions.
-   Input and output contracts.
-   Required context.
-   Tool permissions.
-   Execution policy.
-   Resource limits.
-   Evaluation and audit requirements.

An execution worker is a process that handles a specific activation. It
can start, retrieve context, reason, create a proposal, and stop.

This supports thousands of logical agent identities without requiring
thousands of continuously running model sessions.

### 8.2 Actor model and virtual actors

The actor model is a useful abstraction for entities such as
technicians, orders, routes, and territories.

Example logical actors:

``` text
TechnicianActor(technician_id)
OrderActor(order_id)
RouteActor(route_id)
TerritoryActor(territory_id)
OperationsActor(region_id)
```

An actor can encapsulate entity-specific state transitions and message
handling. A virtual-actor runtime can activate an actor on demand and
persist its state externally.

Important design caution: actor state should not become a second source
of truth. Actor state should be derived from or transactionally
coordinated with the authoritative operational store. Cross-actor
transactions are difficult and should be handled through explicit
workflows and validation.

Potential technologies to evaluate include Dapr Actors, Orleans, Akka,
and other virtual-actor or actor runtimes. Selection should depend on
language ecosystem, persistence guarantees, operational maturity, and
integration requirements.

### 8.3 Agent registry record

Example:

``` json
{
  "agent_type": "pull_forward_agent",
  "version": "1.2.0",
  "description": "Finds feasible opportunities to move future appointments into available capacity.",
  "activation": {
    "mode": "event_driven",
    "subscriptions": [
      "opportunity.capacity_available",
      "order.cancelled",
      "route.capacity_changed"
    ]
  },
  "input_contract": "PullForwardRequestV1",
  "output_contract": "SchedulingProposalV1",
  "required_context": [
    "technician_availability",
    "candidate_future_orders",
    "route_snapshot",
    "travel_estimates",
    "customer_preferences",
    "business_constraints"
  ],
  "capabilities": [
    "search_future_orders",
    "evaluate_job_eligibility",
    "calculate_route_insertion",
    "prepare_customer_offer"
  ],
  "execution": {
    "max_concurrency": 20,
    "timeout_seconds": 90,
    "retry_policy": "bounded_transient",
    "model_policy": "reasoning_model_when_needed"
  },
  "permissions": {
    "read": ["technician", "order", "route", "customer"],
    "propose": ["appointment_offer"],
    "execute": []
  }
}
```

The registry should be versioned and governed. A new agent version
should not silently change the meaning of in-flight workflows.

### 8.4 Signal router

The signal router:

1.  Consumes normalized events and opportunity events.
2.  Identifies relevant entity and region keys.
3.  Looks up matching registered capabilities.
4.  Checks activation rules and policy.
5.  Creates a durable execution request or workflow.
6.  Applies priority, concurrency, and backpressure controls.
7.  Records why a capability was selected.

The router should not contain all business reasoning. It performs
deterministic routing based on registry metadata and policy.

### 8.5 Agent execution lifecycle

A typical activation:

``` text
RECEIVE ACTIVATION
       |
       v
LOAD REGISTRY VERSION
       |
       v
LOAD CONTEXT SNAPSHOT
       |
       v
CHECK FRESHNESS / PRECONDITIONS
       |
       v
RUN RULES / MODEL / LLM AS REQUIRED
       |
       v
CREATE STRUCTURED PROPOSAL
       |
       v
SUBMIT TO VALIDATION
       |
       v
WAIT FOR RESULT OR COMPLETE
```

Agent executions should have bounded time, token, tool-call, and
concurrency budgets.

### 8.6 Agent communication

Prefer explicit messages and events over direct agent-to-agent
conversational calls.

Examples:

-   Recovery capability publishes `RecoveryPlanRequested`.
-   Optimization capability returns `SchedulingProposalCreated`.
-   Customer communication workflow publishes `CustomerOfferAccepted`.
-   Action gateway publishes `OrderAssignmentCommitted`.

Direct synchronous calls can still be useful for request-response
queries, but important work should be durable and traceable.

### 8.7 Blackboard pattern

A blackboard-style shared workspace can hold:

-   Observations.
-   Hypotheses.
-   Candidate opportunities.
-   Proposals.
-   Constraints.
-   Decision status.
-   Evidence references.

Agents contribute typed records to this workspace. They do not overwrite
each other's conclusions without version checks.

The blackboard is not an unrestricted shared text prompt. It should be
structured, access-controlled, versioned, and auditable.

------------------------------------------------------------------------

## 9. Context Manager and Tool Registry

### 9.1 Context manager

The context manager gives agents a consistent interface to operational
information.

Example API:

``` python
context = await context_manager.get_context(
    scope={
        "technician_ids": ["TECH-1024", "TECH-1025"],
        "order_ids": ["ORD-101", "ORD-102"],
        "territory_id": "dallas"
    },
    include=[
        "technician_state",
        "route_state",
        "order_state",
        "skills",
        "working_hours",
        "travel_estimates",
        "customer_constraints",
        "business_metrics"
    ],
    consistency="versioned_snapshot",
    max_staleness_ms=2000
)
```

The service should enforce tenant isolation, access controls, data
minimization, freshness requirements, and provenance.

### 9.2 Tool registry

Tools should be registered as typed capabilities with schemas,
authorization rules, rate limits, and execution semantics.

Example:

``` json
{
  "tool_name": "find_eligible_future_orders",
  "version": "1.0",
  "description": "Find future orders that may fit a technician's available capacity.",
  "input_schema": {
    "type": "object",
    "required": ["technician_id", "available_window"],
    "properties": {
      "technician_id": {"type": "string"},
      "available_window": {
        "type": "object",
        "required": ["start", "end"],
        "properties": {
          "start": {"type": "string", "format": "date-time"},
          "end": {"type": "string", "format": "date-time"}
        }
      }
    }
  },
  "side_effect_level": "read_only",
  "authorization_scope": "scheduling.read"
}
```

Tools should be classified:

-   Read-only query.
-   Pure computation.
-   Proposal creation.
-   External side effect.
-   Irreversible or high-impact side effect.

Only the action gateway should perform controlled operational writes.

### 9.3 Tool execution security

-   Use service identities and short-lived credentials.
-   Enforce least privilege per capability.
-   Validate all inputs and outputs.
-   Keep secrets out of prompts and logs.
-   Restrict network egress.
-   Apply per-tool rate limits.
-   Record tool version and invocation result.
-   Treat retrieved content and customer-provided text as untrusted
    input.
-   Require explicit authorization for sensitive operations.

------------------------------------------------------------------------

## 10. Decision Engine: Rules, Optimization, ML, and LLMs

### 10.1 Why one model should not make every decision

An LLM is not a constraint solver, transaction manager, or authoritative
scheduler.

The decision engine should use the right method for each subproblem.

  -----------------------------------------------------------------------
  Problem                             Preferred mechanism
  ----------------------------------- -----------------------------------
  Is a technician certified for this  Deterministic rules
  job?                                

  Is the appointment inside working   Constraint validation
  hours?                              

  Which technicians are               Geospatial query
  geographically close?               

  Which route insertion is feasible?  Routing/optimization algorithm

  How long may a job take?            Predictive model

  Is this free-text breakdown note an Classification/LLM with policy
  emergency?                          

  What does an ambiguous customer     Language model
  response mean?                      

  Which plan maximizes expected       Optimization model
  contribution margin?                

  Can the action be committed now?    Transactional gateway
  -----------------------------------------------------------------------

### 10.2 Optimization levels

**Level 1: Technician-level optimization**

Reorder or insert stops on one technician's route. Useful for early
completion, traffic changes, and small schedule gaps.

**Level 2: Local group or territory optimization**

Redistribute jobs among a subset of nearby technicians. Useful for
breakdown recovery, cancellations, and demand imbalance.

**Level 3: Network-wide optimization**

Optimize across territories or planning horizons. Useful for workforce
allocation, capacity planning, and future-day demand.

Use hierarchical optimization so small events do not trigger expensive
global reoptimization.

### 10.3 Objective function

A simplified objective:

``` text
maximize:
    expected_service_revenue
  - travel_cost
  - labor_cost
  - overtime_cost
  - cancellation_cost
  - SLA_penalties
  - customer_disruption_cost
  + strategic_service_value
```

The model should use contribution margin rather than gross revenue where
cost data is available.

A more formal expression:

\[ `\max`{=tex}\_{x `\in `{=tex}`\mathcal{F}`{=tex}} `\left[
\sum_{j \in J} x_j \cdot CM_j
- \lambda_t T(x)
- \lambda_o O(x)
- \lambda_c C(x)
- \lambda_s S(x)
\right]`{=tex}\]

Where:

-   \(x\) represents assignment and scheduling decisions.
-   (`\mathcal{F}`{=tex}) is the set of feasible plans.
-   (CM_j) is expected contribution margin for job (j).
-   (T(x)) is travel cost.
-   (O(x)) is overtime cost.
-   (C(x)) is customer disruption cost.
-   (S(x)) is service-level penalty.
-   The (`\lambda`{=tex}) terms express business trade-offs.

Hard constraints should not be converted into soft penalties merely to
improve the objective. Safety, legal working-hour, qualification, and
contractual constraints should remain hard constraints.

### 10.4 Candidate constraints

-   Skill and certification compatibility.
-   Technician shift boundaries.
-   Break requirements.
-   Customer appointment windows.
-   Job duration and travel time.
-   Required parts and equipment.
-   Geographic and territory restrictions.
-   Vehicle limitations.
-   Existing customer commitments.
-   Maximum daily workload.
-   Overtime authorization.
-   Service-level agreements.
-   Technician preferences where applicable.
-   Order precedence or dependency constraints.

### 10.5 Predictive models

Predictive models can estimate:

-   Job duration.
-   Travel time.
-   Cancellation probability.
-   Customer acceptance probability.
-   No-show probability.
-   Parts availability.
-   Probability of successful recovery.
-   Expected incremental margin.

Predictions should include calibration and uncertainty. A model's
confidence is not a policy authorization.

### 10.6 LLM responsibilities

LLMs are useful for:

-   Interpreting unstructured technician notes.
-   Understanding customer replies.
-   Extracting structured facts from messages.
-   Summarizing a complex incident.
-   Generating candidate plans for evaluation.
-   Explaining trade-offs.
-   Handling exceptional cases that do not fit predefined rules.

LLMs should return structured outputs validated against schemas. Any
proposed schedule or action must be evaluated by deterministic
constraints and the action gateway.

------------------------------------------------------------------------

## 11. Durable Workflow Orchestration

### 11.1 Why workflows are required

Many operational processes span multiple events and time periods.

For example, a customer may receive an offer for an earlier appointment
and respond several hours later. The system must remember the pending
offer, expiry, context, and next step even if workers restart.

A durable workflow engine manages this lifecycle.

Technologies to evaluate include Temporal and Restate. A custom
Kafka-based state machine is possible, but it creates significant
responsibility for timers, retries, state persistence, recovery, and
workflow versioning.

### 11.2 Example: Pull-forward workflow

``` text
CAPACITY_AVAILABLE
       |
       v
Create PullForwardWorkflow
       |
       v
Find eligible future orders
       |
       v
Check customer and job constraints
       |
       v
Evaluate route insertion
       |
       v
Rank candidate offers
       |
       v
Reserve tentative capacity
       |
       v
Send customer offer
       |
       +---------------------------+
       |                           |
       v                           v
 CUSTOMER ACCEPTS              CUSTOMER REJECTS
       |                           |
       v                           v
Revalidate schedule            Release reservation
       |                           |
       v                           v
Commit assignment              Try next candidate or close
       |
       v
Confirm with technician/customer
       |
       v
Reconcile external state
       |
       v
Publish outcome event
```

The workflow should have:

-   A durable workflow ID.
-   Explicit state.
-   Timers and expiration.
-   Idempotent activities.
-   Retry policies.
-   Cancellation handling.
-   Compensation steps.
-   Workflow versioning.
-   Full audit history.

### 11.3 Example: breakdown recovery workflow

1.  Receive breakdown event.
2.  Confirm technician identity and incident validity.
3.  Retrieve affected assignments.
4.  Estimate job impact.
5.  Identify candidate technicians.
6.  Generate feasible reassignment plans.
7.  Score plans against service and business objectives.
8.  Reserve candidate capacity.
9.  Revalidate each order and route.
10. Commit assignments through the action gateway.
11. Notify affected customers and technicians.
12. Reconcile actual schedule state.
13. Release unused reservations.
14. Close or continue recovery for unresolved orders.

### 11.4 Retries and compensation

A workflow should distinguish:

-   Transient failures: retry with bounded exponential backoff and
    jitter.
-   Permanent validation failures: reject or select an alternative.
-   Unknown external outcome: reconcile before retrying.
-   Partial completion: compensate or continue from the known committed
    state.
-   Business rejection: follow an alternative branch.

A compensation is not always a true rollback. A customer may already
have received a message, or an external scheduler may have accepted an
assignment. The workflow must model real-world consequences rather than
assuming database-style rollback.

------------------------------------------------------------------------

## 12. Action Coordination and Execution Gateway

### 12.1 Why a centralized gateway is necessary

Without centralized coordination, multiple agents may independently
attempt to use the same technician capacity or modify the same order.

The action gateway is the only component permitted to commit operational
changes.

Agents submit proposals. The gateway validates and executes them.

### 12.2 Proposal contract

``` json
{
  "proposal_id": "proposal_001",
  "proposal_type": "REASSIGN_ORDER",
  "created_by": {
    "agent_type": "recovery_agent",
    "agent_version": "1.2.0",
    "workflow_id": "recovery_8821"
  },
  "target": {
    "order_id": "ORD-101",
    "from_technician_id": "TECH-1024",
    "to_technician_id": "TECH-1025"
  },
  "preconditions": {
    "expected_order_version": 8,
    "expected_source_route_version": 48,
    "expected_target_route_version": 32
  },
  "reason_code": "VEHICLE_BREAKDOWN",
  "evidence_refs": ["evt_01", "ctx_8821"],
  "expected_impact": {
    "incremental_travel_minutes": 8,
    "customer_disruption": "none"
  },
  "idempotency_key": "recovery_8821_order_101_reassign"
}
```

### 12.3 Execution sequence

1.  Authenticate the requesting capability.
2.  Authorize the requested action.
3.  Validate proposal schema.
4.  Check idempotency key.
5.  Load current authoritative entity versions.
6.  Validate preconditions and business constraints.
7.  Reserve affected resources.
8.  Call the external system.
9.  Persist the external request and response.
10. Reconcile the resulting operational state.
11. Commit internal state transitions.
12. Publish result events.
13. Release reservations and locks.
14. Record the full audit trail.

### 12.4 Optimistic concurrency

Each mutable entity should have a version.

Example:

``` json
{
  "technician_id": "TECH-1025",
  "route_version": 32
}
```

A proposal created against version 32 must not silently apply if the
route has moved to version 33.

If a version mismatch occurs:

-   Reject the stale proposal.
-   Fetch fresh context.
-   Recompute or ask the workflow to retry.
-   Do not automatically overwrite the newer state.

### 12.5 Resource reservations

Reservations prevent two proposals from consuming the same capacity
simultaneously.

A reservation should include:

-   Resource identifier.
-   Time interval.
-   Owning workflow/action.
-   Expiry time.
-   Reservation status.
-   Relevant entity versions.

A reservation is tentative until the authoritative scheduling system
confirms the commitment.

For critical resources, use transactional database constraints or a
robust reservation service rather than relying solely on an expiring
Redis lock.

### 12.6 External-system reconciliation

The external scheduling platform may have its own validation,
asynchronous processing, or optimizer behavior.

Therefore:

-   Treat API acceptance as an acknowledgement, not necessarily final
    truth.
-   Poll or subscribe for final state where required.
-   Compare expected and actual schedule.
-   Detect drift or automatic reversion.
-   Publish reconciliation events.
-   Trigger recovery if the external system does not preserve the
    intended change.

### 12.7 Idempotency

Every side effect should use a stable action ID or idempotency key.

The same action retried after a timeout must not create duplicate
assignments, duplicate offers, or duplicate customer messages.

------------------------------------------------------------------------

## 13. Continuous Optimization and Event-Triggered Replanning

### 13.1 Avoid global recomputation for every signal

Continuous observation does not mean continuously running a full global
optimizer.

A more efficient approach:

1.  Detect the event.
2.  Determine the affected scope.
3.  Retrieve relevant state.
4.  Generate candidate changes.
5.  Optimize the smallest feasible scope.
6.  Expand the scope only if local optimization cannot find a good
    solution.
7.  Apply a minimum improvement threshold.
8.  Revalidate and commit.
9.  Observe the outcome.

### 13.2 Replanning scopes

  -----------------------------------------------------------------------
  Scope                   Example trigger         Typical response
  ----------------------- ----------------------- -----------------------
  Stop-level              Job completed early     Recalculate next stop
                                                  timing

  Technician-level        Technician delayed      Reorder or adjust one
                                                  route

  Small group             Technician breakdown    Reassign among nearby
                                                  technicians

  Territory-level         Demand/capacity         Redistribute work
                          imbalance               

  Network-level           Planning horizon update Rebalance across
                                                  territories
  -----------------------------------------------------------------------

### 13.3 Stability and schedule churn

An optimizer that finds a slightly better route every few minutes may
create unacceptable operational churn.

Introduce:

-   Minimum expected benefit.
-   Change-cost penalties.
-   Customer disruption penalties.
-   Frozen windows for near-term appointments.
-   Hysteresis thresholds.
-   Maximum route changes per time interval.
-   Technician and customer communication constraints.

A schedule should not change merely because a new plan is mathematically
marginally better.

### 13.4 Global coordination

Territory optimizers can work independently most of the time. A global
optimizer can coordinate cross-territory opportunities and capacity
planning.

The global optimizer should not constantly override local decisions. It
should publish policies, targets, and cross-territory recommendations,
with explicit ownership and conflict-resolution rules.

------------------------------------------------------------------------

## 14. Example End-to-End Scenarios: Field-Service Reference Implementation

The following scenarios make the architecture concrete using one domain. They are not mandatory platform features or assumptions. A different deployment substitutes its own event types, entities, constraints, and capabilities while retaining the same event → state → opportunity → proposal → validation → action → feedback lifecycle.

### 14.1 Technician reports a vehicle breakdown

**Signal:** `technician.breakdown_reported`

**System behavior:**

1.  Normalize and persist the event.
2.  Update technician state.
3.  Identify affected jobs and route.
4.  Create a recovery opportunity.
5.  Start a durable recovery workflow.
6.  Retrieve nearby technicians and their current routes.
7.  Filter candidates by skills, working hours, equipment, geography,
    and capacity.
8.  Generate feasible recovery plans.
9.  Optimize service and cost impact.
10. Reserve capacity.
11. Validate and commit assignments.
12. Notify affected customers and technicians.
13. Reconcile the external schedule.
14. Publish recovery outcome.

**Success metrics:** jobs recovered, time to recovery, customer
disruption, incremental travel, overtime, and margin retained.

### 14.2 Customer cancels an appointment

**Signal:** `order.cancelled`

**System behavior:**

1.  Confirm cancellation in the authoritative order system.
2.  Release the appointment capacity.
3.  Update route and technician projections.
4.  Detect a fill-capacity opportunity.
5.  Find eligible nearby work, including future appointments.
6.  Evaluate job duration, travel, skills, customer preferences, and
    contribution margin.
7.  Start customer offer workflows where appropriate.
8.  Revalidate before committing an accepted offer.
9.  Update the schedule and publish outcomes.

**Success metrics:** recovered capacity, additional jobs served,
customer acceptance, incremental margin, and unused time.

### 14.3 Technician finishes a job early

**Signal:** `technician.job_completed`

**System behavior:**

1.  Update technician and route state.
2.  Estimate newly available capacity.
3.  Check whether the next appointment can be advanced.
4.  Search eligible future orders in a defined radius or territory.
5.  Calculate route insertion feasibility.
6.  Rank offers using expected margin and customer acceptance
    probability.
7.  Contact customers under communication policy.
8.  Wait durably for responses.
9.  Commit only after acceptance and final validation.

**Success metrics:** productive utilization, earlier service acceptance,
travel impact, and customer satisfaction.

### 14.4 New urgent order arrives

**Signal:** `order.created` with urgent priority.

**System behavior:**

1.  Validate order details and service requirements.
2.  Find eligible technicians.
3.  Estimate insertion costs and service feasibility.
4.  Evaluate whether existing appointments would be disrupted.
5.  Optimize candidate assignments.
6.  Apply priority and SLA policy.
7.  Reserve and commit the selected assignment.
8.  Notify affected parties.
9.  Monitor completion and route effects.

### 14.5 Customer responds ambiguously

**Signal:** inbound customer message.

**System behavior:**

1.  Store the original message and communication metadata.
2.  Use an LLM to classify intent and extract structured meaning.
3.  Validate the interpretation against the active workflow and offer.
4.  If clear, continue the workflow.
5.  If ambiguous or high impact, ask a clarifying question or escalate.
6.  Record the model, prompt, evidence, and confidence metadata.

A model should not interpret an ambiguous message as consent to a
material schedule change without the required confirmation.

------------------------------------------------------------------------

## 15. Technology Selection

Technology choices should be validated against operational requirements,
team expertise, cloud environment, and failure semantics. The following
is a reference stack, not a requirement to deploy every component on day
one.

  -----------------------------------------------------------------------
  Layer                   Candidate               Reason
  ----------------------- ----------------------- -----------------------
  Event backbone          Apache Kafka / Redpanda Durable streams,
                                                  replay, independent
                                                  consumers

  Fast state and          Redis                   Low-latency
  coordination                                    projections, cache,
                                                  short-lived
                                                  coordination

  Authoritative database  PostgreSQL              Transactions,
                                                  relational constraints,
                                                  audit records

  Geospatial data         PostGIS                 Spatial queries and
                                                  territory operations

  Stream processing       Kafka Streams / Apache  Stateful processing,
                          Flink                   event correlation,
                                                  windows

  Durable workflows       Temporal / Restate      Long-running workflows,
                                                  retries, timers,
                                                  recovery

  Actor runtime           Dapr Actors / Orleans / Virtual or stateful
                          Akka                    logical entities

  Optimization            Google OR-Tools         Routing, scheduling,
                                                  constraint programming

  Routing estimates       OSRM / commercial       Travel-time and
                          routing provider        distance estimates

  Agent services          Python                  ML, optimization, LLM
                                                  ecosystem

  Service APIs            gRPC / HTTP             Typed internal
                                                  request-response
                                                  interfaces

  Observability           OpenTelemetry,          Metrics, traces, and
                          Prometheus, Grafana     operational visibility

  Deployment              Kubernetes              Workload orchestration
                                                  and scaling

  Object storage          S3-compatible storage   Attachments, large
                                                  payloads, archives
  -----------------------------------------------------------------------

### 15.1 Kafka versus Redis Streams

Redis Streams supports consumer groups, acknowledgements, pending
entries, and stream replay. It can be a valid choice for smaller or
Redis-centric systems.

Kafka or Redpanda is the preferred primary backbone when the system
needs:

-   Multiple independent consumer groups.
-   Long-lived event streams and replay.
-   High-throughput ingestion.
-   A broad stream-processing ecosystem.
-   Independent scaling of producers and consumers.
-   Clear separation between event transport and low-latency state.

Redis remains valuable alongside Kafka for current state, fast lookups,
and coordination.

Do not use Kafka as a key-value database, and do not use Redis as the
only permanent operational history without explicitly accepting its
persistence, retention, and recovery trade-offs.

### 15.2 Temporal versus custom Kafka workflows

Kafka can transport workflow events, but it does not automatically
provide a complete durable workflow programming model.

A custom workflow engine must implement:

-   Durable workflow state.
-   Timers.
-   Retries.
-   Cancellation.
-   Workflow versioning.
-   Recovery after worker crashes.
-   Activity idempotency.
-   Compensation.
-   Operational visibility.

Temporal or Restate can reduce this custom engineering. Evaluate their
execution model and integration semantics before selecting one.

### 15.3 Actor runtime versus registry-driven workers

An actor runtime is useful when entity-specific state and serialized
message handling are central.

A registry-driven worker architecture may be simpler if most operations
are stateless or workflow-oriented.

The two approaches can coexist, but avoid deploying both abstractions
without a clear need. Start with logical entity IDs, durable state, and
event routing; introduce a virtual-actor framework when it provides
measurable value.

------------------------------------------------------------------------

## 16. Scale, Throughput, and Performance

### 16.1 Illustrative baseline workload (not a platform requirement)

For 5,000 orders per day:

-   Average order arrival/completion volume is approximately 208 orders
    per hour.
-   This is approximately 3.5 orders per minute.
-   Average order rate is approximately 0.058 orders per second.

This is not a high event rate by modern streaming-system standards.

However, operational events can greatly exceed order events. GPS
updates, mobile heartbeats, route recalculations, status changes,
customer interactions, and internal agent events may dominate
throughput.

An illustrative workload might look like this:

  Event category              Example daily volume
  ------------------------- ----------------------
  Order lifecycle                           25,000
  Technician status                        100,000
  Location updates                         500,000
  Route updates                             50,000
  Customer interactions                     20,000
  Agent and action events                  100,000
  Total                                    795,000

These numbers are placeholders for capacity planning, not measured
production assumptions.

### 16.2 Scale by workload, not by number of agents

A thousand logical technician actors do not imply a thousand running
model sessions.

Scale independently:

-   Event consumers by partition and lag.
-   State projections by database and cache throughput.
-   Agent workers by activation queue and execution cost.
-   LLM workers by model latency, token budget, and rate limits.
-   Optimization workers by problem size and solver runtime.
-   Workflow workers by activity backlog.
-   External adapters by provider rate limits.

### 16.3 Backpressure and priority

When an event burst occurs, the system should not allow low-value work
to block urgent recovery.

Use:

-   Separate priority queues or topics where justified.
-   Bounded worker concurrency.
-   Per-tenant and per-territory quotas.
-   Dead-letter queues.
-   Retry backoff.
-   Load shedding for non-critical telemetry.
-   Event coalescing for high-frequency location updates.
-   Rate limits for external systems and LLM providers.

### 16.4 Geographic hierarchy

A practical topology:

``` text
Global Operations
  |
  +-- Region / Territory A
  |     +-- Technician pool
  |     +-- Local route optimizer
  |     +-- Local opportunity queue
  |
  +-- Region / Territory B
  |     +-- Technician pool
  |     +-- Local route optimizer
  |     +-- Local opportunity queue
  |
  +-- Region / Territory C
        +-- Technician pool
        +-- Local route optimizer
        +-- Local opportunity queue

Global optimizer coordinates cross-territory decisions.
```

Partitioning by territory can reduce coordination scope, but geographic
boundaries should not prevent feasible cross-territory work.
Cross-boundary candidates need explicit rules.

### 16.5 Latency classes

Not every event needs the same response time.

Define service objectives by workflow class:

-   Safety or emergency event: immediate policy-controlled handling.
-   Technician breakdown: fast recovery initiation.
-   Customer cancellation: prompt capacity update and opportunity
    detection.
-   Early job completion: near-real-time replanning.
-   Network-wide optimization: scheduled or asynchronous.
-   Historical analytics: batch processing.

Set actual latency targets after measuring source-system behavior,
external API limits, and business impact.

------------------------------------------------------------------------

## 17. Reliability, Failure Handling, and Consistency

### 17.1 Failure domains

The system must expect failures in:

-   Mobile connectivity.
-   GPS providers.
-   Kafka brokers or consumers.
-   Redis.
-   PostgreSQL.
-   Workflow workers.
-   LLM providers.
-   Optimization workers.
-   Scheduling APIs.
-   Customer messaging providers.
-   External data feeds.

### 17.2 Reliability patterns

Use:

-   At-least-once event processing with idempotent consumers.
-   Transactional outbox and inbox patterns.
-   Retry with bounded exponential backoff and jitter.
-   Dead-letter queues with replay procedures.
-   Circuit breakers for unstable external services.
-   Bulkheads and workload isolation.
-   Durable workflow state.
-   Version checks and optimistic concurrency.
-   Reconciliation jobs.
-   Health checks and readiness gates.
-   Backpressure and queue-age monitoring.

### 17.3 Eventual consistency

The operational world model is likely to be eventually consistent across
systems.

This is acceptable for many observations and candidate searches. It is
not acceptable to commit an appointment based on stale capacity.

Use a two-stage model:

1.  **Planning stage:** use versioned projections to find promising
    candidates.
2.  **Commit stage:** validate authoritative state, reserve resources,
    and commit through the gateway.

### 17.4 Reconciliation

A periodic reconciler should compare:

-   Internal assignment state.
-   External scheduling state.
-   Technician-reported state.
-   Customer-confirmed appointment state.

Discrepancies should create explicit reconciliation cases and events,
not be silently overwritten.

### 17.5 Disaster recovery

Define:

-   Kafka replication and recovery objectives.
-   PostgreSQL backup and point-in-time recovery.
-   Redis rebuild procedures.
-   Workflow persistence and recovery.
-   External-system reconciliation after outage.
-   Replay procedures with controlled rate.
-   Regional failover strategy.
-   Recovery point and recovery time objectives.

The platform should be able to rebuild derived projections from
authoritative data and retained events where feasible.

------------------------------------------------------------------------

## 18. Security, Privacy, and Governance

A field-service platform handles personal data, location data, customer
communications, and potentially sensitive household information.

Required controls include:

-   Tenant and regional isolation.
-   Role- and capability-based authorization.
-   Least-privilege service identities.
-   Encryption in transit and at rest.
-   Secret management and rotation.
-   Data minimization.
-   Retention and deletion policies.
-   Consent and communication preference enforcement.
-   Access audit logs.
-   PII redaction in prompts and telemetry where possible.
-   Controlled access to location history.
-   Prompt-injection defenses for untrusted customer and document
    content.
-   Model-provider data handling review.
-   Human escalation and incident response procedures.

The autonomy policy should explicitly prohibit actions that violate
applicable labor, safety, consumer-protection, privacy, or contractual
requirements.

Legal and regulatory requirements must be assessed for each operating
jurisdiction.

------------------------------------------------------------------------

## 19. Observability and Decision Auditability

### 19.1 Distributed tracing

Propagate a trace and correlation context across:

-   Source event.
-   Normalizer.
-   Kafka record.
-   State projection.
-   Opportunity.
-   Agent activation.
-   Context snapshot.
-   Workflow.
-   Optimization request.
-   Action proposal.
-   External API call.
-   Final reconciliation.

This allows an operator to reconstruct why a specific appointment
changed.

### 19.2 Operational metrics

**Streaming** - Consumer lag. - Event ingestion latency. - Processing
latency. - Duplicate rate. - Dead-letter count.

**Agent runtime** - Activations by capability. - Execution duration. -
LLM tokens and cost. - Tool-call count. - Retry rate. - Invalid proposal
rate. - Timeout rate.

**Optimization** - Solver runtime. - Feasible solution rate. - Objective
improvement. - Infeasibility rate. - Schedule churn. - Replanning
frequency.

**Execution** - Action acceptance rate. - External API latency. -
Idempotency hits. - Version conflicts. - Reservation conflicts. -
Reconciliation mismatches.

**Business** - Jobs served. - Contribution margin. - Technician
utilization. - Travel time. - SLA attainment. - Customer acceptance. -
Cancellation and reschedule rates. - Human intervention rate.

### 19.3 Decision record

Every material decision should create a structured decision record:

``` json
{
  "decision_id": "dec_001",
  "workflow_id": "recovery_8821",
  "trigger_event_ids": ["evt_01"],
  "context_id": "ctx_8821",
  "policy_version": "dispatch-policy-12",
  "agent": {
    "type": "recovery_agent",
    "version": "1.2.0"
  },
  "optimization": {
    "model": "territory_recovery_v4",
    "solver": "or_tools",
    "status": "FEASIBLE"
  },
  "alternatives_considered": [],
  "selected_proposal_id": "proposal_001",
  "validation_result": "PASSED",
  "execution_result": "COMMITTED",
  "outcome_event_id": "evt_result_001"
}
```

Sensitive information should be minimized and protected. Do not log full
customer messages, credentials, or unnecessary personal data in ordinary
application logs.

------------------------------------------------------------------------

## 20. Evaluation, Simulation, and Learning

### 20.1 Historical replay

Before autonomous deployment, replay historical operational events
through the new system.

Compare:

-   What the existing dispatch process did.
-   What the proposed system would have recommended.
-   Whether the recommendation was feasible with information available
    at that time.
-   What the actual outcome was.
-   Whether the proposed action would have improved the objective.

Historical replay must preserve event-time semantics. The system must
not use future information when evaluating a past decision.

### 20.2 Digital twin / simulation

Build a simulation environment containing:

-   Technician shifts and skills.
-   Orders and appointment windows.
-   Travel-time distributions.
-   Job duration distributions.
-   Customer acceptance behavior.
-   Cancellations and reschedules.
-   Breakdowns and delays.
-   External API failures.
-   Operational policies.

Simulate events and compare strategies under controlled conditions.

### 20.3 Shadow mode

Run the system without committing actions.

It observes real events, builds context, generates proposals, and
records what it would have done.

Compare recommendations against dispatcher actions and final outcomes.

### 20.4 Controlled autonomy rollout

A safe rollout:

1.  Offline historical evaluation.
2.  Simulation.
3.  Shadow mode.
4.  Human-reviewed recommendations.
5.  Autonomous execution for read-only and low-risk actions.
6.  Bounded autonomy for routine scheduling changes.
7.  Expansion based on measured reliability.
8.  Continuous monitoring and rollback capability.

### 20.5 Learning loop

Outcomes can improve:

-   Job duration estimates.
-   Customer acceptance predictions.
-   Travel estimates.
-   Opportunity ranking.
-   Solver objective weights.
-   Agent routing rules.
-   Prompt and model selection.

Do not automatically train or change production policies from raw agent
outputs. Use curated outcomes, evaluation datasets, model governance,
and controlled deployment.

------------------------------------------------------------------------

## 21. Implementation Roadmap

### Phase 1: Event foundation

Deliver:

-   Canonical event envelope.
-   Source adapters.
-   Kafka/Redpanda.
-   Schema registry.
-   Event validation and deduplication.
-   Basic event observability.
-   PostgreSQL operational schema.

Exit criteria: representative events can be ingested, replayed, and
consumed reliably.

### Phase 2: Operational state model

Deliver:

-   Technician, order, route, customer, and territory projections.
-   Redis read models.
-   Context API.
-   Entity versioning.
-   Freshness and provenance metadata.
-   Reconciliation process.

Exit criteria: a service can retrieve a consistent, versioned
operational snapshot.

### Phase 3: Opportunity engine

Deliver:

-   Opportunity schema and lifecycle.
-   Detection rules for cancellation, capacity, breakdown, and route
    inefficiency.
-   Deduplication and correlation.
-   Prioritization.
-   Durable claims and expiry.

Exit criteria: operational events create, update, and resolve actionable
opportunities.

### Phase 4: First agent capabilities

Start with three:

1.  Recovery Agent.
2.  Route Optimization Agent.
3.  Pull Forward Agent.

Deliver:

-   Agent registry.
-   Signal router.
-   Context retrieval.
-   Typed input/output contracts.
-   Tool registry.
-   Structured proposals.
-   Execution budgets and audit records.

Exit criteria: agents can produce validated proposals in shadow mode.

### Phase 5: Optimization and durable workflows

Deliver:

-   OR-Tools-based feasibility and optimization.
-   Temporal or Restate workflows.
-   Pull-forward workflow.
-   Breakdown recovery workflow.
-   Customer response handling.
-   Workflow retries and compensation.

Exit criteria: long-running workflows survive worker restarts and
asynchronous customer responses.

### Phase 6: Action gateway

Deliver:

-   Central authorization.
-   Version checks.
-   Resource reservations.
-   Idempotency.
-   External scheduling adapters.
-   Customer communication adapters.
-   Reconciliation.
-   Compensation procedures.

Exit criteria: bounded actions can be committed and reconciled reliably.

### Phase 7: Controlled autonomy

Deliver:

-   Shadow evaluation.
-   Policy-based autonomy levels.
-   Human escalation.
-   Kill switch.
-   Rollback/compensation.
-   Operational dashboards.
-   Business outcome measurement.

Exit criteria: selected workflows meet reliability and business
thresholds in production.

### Phase 8: Network-wide optimization

Deliver:

-   Territory-level optimization.
-   Cross-territory coordination.
-   Demand and capacity forecasting.
-   Global planning.
-   Advanced opportunity ranking.
-   Outcome-driven model improvement.

Exit criteria: the platform improves network-level outcomes without
unacceptable schedule churn or customer disruption.

------------------------------------------------------------------------

## 22. Key Research Questions and Open Design Decisions

The architecture establishes a direction, but several questions require
experimentation.

### 22.1 What is the correct unit of agency?

Should the primary logical agent represent a technician, an order, a
route, a territory, or an operational capability?

A technician actor is useful for entity-local state. A capability agent
is useful for work such as recovery or pull-forward. These are not
necessarily mutually exclusive.

A likely design is to use entity identities for state ownership and
capability workers for decision-making.

### 22.2 How much state should be actor-local?

If every actor stores a copy of route, order, and technician state,
consistency becomes difficult. The system should determine which state
is authoritative, which is projected, and which is only a cached
reference.

### 22.3 How should agents coordinate overlapping opportunities?

Potential strategies:

-   Opportunity claims and leases.
-   Resource reservations.
-   Priority-based preemption.
-   Centralized proposal arbitration.
-   Conflict graphs.
-   Batch optimization of multiple proposals.

The best choice may differ by action type.

### 22.4 When should optimization become global?

Local optimization is cheaper and easier to coordinate. Global
optimization may find better solutions but can be computationally
expensive and destabilize existing commitments.

Measure the value of expanding the optimization scope.

### 22.5 How should LLM reasoning be bounded?

Research should compare:

-   Rules only.
-   Rules plus predictive models.
-   LLM-generated candidate plans plus solver validation.
-   LLM-based exception handling.
-   Different model sizes and routing strategies.

Evaluate cost, latency, decision quality, and failure modes.

### 22.6 How should the system learn business preferences?

Objective weights such as customer disruption versus travel cost may
change over time. Changes should be versioned, evaluated, and approved
through governance rather than silently inferred from model behavior.

### 22.7 How should external scheduler behavior be modeled?

The scheduling system may independently modify appointments or apply
hidden optimization rules. The platform needs reliable reconciliation
and a clear ownership contract with the scheduler.

### 22.8 What is the appropriate autonomy boundary?

Autonomy should be granted per action class, jurisdiction, confidence in
source data, and operational risk---not as one global setting.

------------------------------------------------------------------------

## 23. Recommended Reference Architecture

For an initial production-oriented implementation, the recommended
combination is:

``` text
Kafka / Redpanda
    Event backbone and replay

PostgreSQL + PostGIS
    Authoritative operational state and geospatial queries

Redis
    Fast projections, cache, and short-lived coordination

Kafka Streams or Flink
    Event correlation and opportunity detection

Opportunity Engine
    Persistent queue of actionable operational opportunities

Registry-driven Agent Runtime
    Event-triggered logical capabilities and bounded LLM reasoning

Temporal
    Durable long-running workflows

Google OR-Tools
    Scheduling, assignment, and route optimization

Central Action Gateway
    Authorization, concurrency, reservation, execution, and reconciliation

OpenTelemetry + Prometheus + Grafana
    Observability and audit correlation
```

This is a recommendation, not a mandate to deploy all components at the
beginning. A modular monolith or small set of services may be preferable
for the first implementation. The architecture should preserve clear
boundaries so components can be separated as scale and organizational
ownership evolve.

------------------------------------------------------------------------

## 24. Conclusion

AgentSignalMesh should be understood as a domain-general runtime, not as
a field-service scheduling engine. Its reusable contribution is the
coordination model: events capture change, projections represent current
state, opportunities turn change into evaluable work, capabilities
produce structured proposals, deterministic controls enforce constraints,
durable workflows manage time, and the action gateway commits and
reconciles side effects. Field service is a demanding reference domain
used to test the architecture; the same contracts can support other
continuously changing operational environments.


The central research proposition is that reliable agentic operations
require more than a collection of intelligent agents.

They require a shared, continuously updated representation of the
environment; an event system that makes changes visible; an opportunity
model that converts changes into actionable work; an agent runtime that
activates the right capabilities; durable workflows that preserve intent
across time and failure; optimization systems that reason over hard
constraints; and a controlled execution layer that safely changes the
real world.

The most important conceptual distinction is:

-   **Events describe what happened.**
-   **Operational state describes what is true now.**
-   **Opportunities describe what may be worth doing.**
-   **Agents determine what should be proposed.**
-   **Optimization determines what is feasible and valuable.**
-   **Workflows ensure the process completes reliably.**
-   **The action gateway determines what may be committed.**
-   **Feedback determines what actually happened next.**

This architecture allows the business to behave as a coordinated
autonomous system rather than a collection of disconnected task agents.

The long-term objective is an operational platform that continuously
observes its environment, detects changes and opportunities, reasons
over shared context, optimizes decisions across local and global scopes,
executes permitted actions, and learns from measured outcomes.

The system should not aim to maximize the number of agents or the amount
of LLM reasoning. It should aim to maximize reliable business outcomes
per unit of operational cost, while preserving safety, customer trust,
and control.

------------------------------------------------------------------------

## Appendix A: Suggested Initial Event Contracts

### A.1 Technician breakdown (field-service reference event)

``` json
{
  "event_type": "technician.breakdown_reported",
  "event_version": 1,
  "event_id": "evt_breakdown_001",
  "occurred_at": "2026-12-09T08:42:11Z",
  "entity_keys": {
    "technician_id": "TECH-1024"
  },
  "payload": {
    "breakdown_type": "vehicle_unavailable",
    "location": {
      "latitude": 32.7767,
      "longitude": -96.7970
    },
    "estimated_unavailable_until": null,
    "affected_order_ids": ["ORD-101", "ORD-102"]
  }
}
```

### A.2 Order cancellation (field-service reference event)

``` json
{
  "event_type": "order.cancelled",
  "event_version": 1,
  "event_id": "evt_cancel_001",
  "occurred_at": "2026-12-09T09:05:00Z",
  "entity_keys": {
    "order_id": "ORD-501",
    "technician_id": "TECH-1025"
  },
  "payload": {
    "appointment_start": "2026-12-09T13:00:00Z",
    "appointment_end": "2026-12-09T15:00:00Z",
    "reason_code": "CUSTOMER_CANCELLED",
    "confirmed_by_source": true
  }
}
```

### A.3 Job completed (field-service reference event)

``` json
{
  "event_type": "technician.job_completed",
  "event_version": 1,
  "event_id": "evt_complete_001",
  "occurred_at": "2026-12-09T10:12:00Z",
  "entity_keys": {
    "technician_id": "TECH-1024",
    "order_id": "ORD-101",
    "route_id": "ROUTE-1024-20261209"
  },
  "payload": {
    "actual_duration_minutes": 72,
    "next_available_at": "2026-12-09T10:20:00Z",
    "completion_status": "completed"
  }
}
```

### A.4 Customer offer response (field-service reference event)

``` json
{
  "event_type": "customer.offer_accepted",
  "event_version": 1,
  "event_id": "evt_offer_accepted_001",
  "occurred_at": "2026-12-09T10:40:00Z",
  "entity_keys": {
    "order_id": "ORD-701",
    "customer_id": "CUST-201"
  },
  "payload": {
    "offer_id": "OFFER-9001",
    "workflow_id": "pull_forward_9001",
    "accepted_appointment_start": "2026-12-09T14:00:00Z",
    "accepted_appointment_end": "2026-12-09T16:00:00Z",
    "response_channel": "sms"
  }
}
```

------------------------------------------------------------------------

## Appendix B: Suggested Initial Agent Catalog

  -----------------------------------------------------------------------
  Capability        Activation        Main              Writes
                    signals           responsibility    
  ----------------- ----------------- ----------------- -----------------
  Breakdown         Breakdown report  Classify incident None
  classifier                          and extract facts 

  Recovery planner  Recovery          Generate feasible Proposal only
                    opportunity       recovery plans    

  Route optimizer   Route/capacity    Optimize affected Proposal only
                    changes           route scope       

  Pull-forward      Available         Find future jobs  Proposal only
  planner           capacity          and prepare       
                                      offers            

  Customer response Inbound response  Interpret         Workflow signal
  interpreter                         response in       
                                      workflow context  

  Revenue evaluator Candidate plan    Calculate         Evaluation record
                                      expected          
                                      contribution      
                                      impact            

  Schedule          Proposal created  Check hard        Validation result
  validator                           constraints and   
                                      versions          

  Global planner    Planning trigger  Evaluate broader  Proposal only
                                      network           
                                      allocation        
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## Appendix C: Initial Engineering Decisions

  -----------------------------------------------------------------------
  Decision                Initial recommendation  Revisit when
  ----------------------- ----------------------- -----------------------
  Event backbone          Kafka or Redpanda       Throughput, operations,
                                                  or cloud constraints
                                                  change

  Operational database    PostgreSQL              Measured scale or
                                                  workload requires
                                                  specialization

  Fast state              Redis                   Cache/projection
                                                  requirements evolve

  Workflow engine         Temporal                Restate or alternative
                                                  better matches
                                                  execution model

  Actor runtime           Defer initially         Entity-local
                                                  serialization/state
                                                  becomes valuable

  Optimization            OR-Tools                Solver performance or
                                                  domain complexity
                                                  requires alternatives

  Agent execution         Event-triggered workers Continuous workloads
                                                  prove a persistent
                                                  process is beneficial

  Global optimization     Hierarchical and        Measured network-wide
                          selective               value justifies broader
                                                  replanning
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## Appendix D: Glossary

**Agent capability:** A registered unit of reasoning or decision-making,
such as recovery planning or pull-forward planning.

**Agent activation:** A bounded execution of a capability in response to
an event, opportunity, or workflow signal.

**Actor:** A logical entity that processes messages and owns or
coordinates entity-scoped state.

**Blackboard:** A shared structured workspace where components publish
observations, hypotheses, and proposals.

**Command:** A request for an action to occur.

**Context snapshot:** A versioned, time-stamped view of the operational
information used for a decision.

**Event:** An immutable record of something that happened or was
observed.

**Opportunity:** A potentially valuable operational action or problem
derived from one or more events.

**Operational world model:** The shared representation of current
domain entities, resources, relationships, constraints, and business state.

**Projection:** A derived view of event or authoritative data, optimized
for a particular query or consumer.

**Reconciliation:** Comparing expected state with actual state in an
external or authoritative system and resolving discrepancies.

**Reservation:** A temporary claim on a resource or capacity while a
proposed action is being validated or committed.

**Workflow:** A durable, stateful process that coordinates activities
and waits for asynchronous events over time.

------------------------------------------------------------------------

## References and Further Reading

The following primary documentation is useful for evaluating the
architectural building blocks:

1.  Apache Kafka documentation ---
    https://kafka.apache.org/documentation/
2.  Redpanda documentation --- https://docs.redpanda.com/
3.  Redis Streams documentation ---
    https://redis.io/docs/latest/develop/data-types/streams/
4.  PostgreSQL documentation --- https://www.postgresql.org/docs/
5.  PostGIS documentation --- https://postgis.net/documentation/
6.  Apache Flink documentation --- https://flink.apache.org/
7.  Temporal documentation --- https://docs.temporal.io/
8.  Restate documentation --- https://docs.restate.dev/
9.  Dapr Actors documentation ---
    https://docs.dapr.io/developing-applications/building-blocks/actors/actors-overview/
10. Google OR-Tools documentation ---
    https://developers.google.com/optimization
11. OpenTelemetry documentation --- https://opentelemetry.io/docs/
12. Martin Kleppmann, *Designing Data-Intensive Applications*, O'Reilly
    Media.
13. Eric Evans, *Domain-Driven Design*, Addison-Wesley.
14. Gregor Hohpe and Bobby Woolf, *Enterprise Integration Patterns*,
    Addison-Wesley.

*This document is an architecture proposal and research blueprint.
Technology capabilities, operational guarantees, and regulatory
requirements should be verified against the versions and jurisdictions
selected for implementation.*
