"""The registry declares agent intent, trigger signals, and model choice in one place."""

from collections.abc import Callable
from typing import Any

AGENTS: dict[str, dict[str, str]] = {
    "pull_forward_planner": {
        "label": "Pull Forward Planner",
        "task": "Find future work that could use newly open capacity.",
        "model": "qwen2.5:0.5b",
        "action": "evaluate_open_capacity",
        "prompt": (
            "A cancellation may have opened a service window. Identify the next useful planning "
            "check using only the supplied event facts. Do not invent a customer, technician, "
            "appointment, or assignment. Return one short review note."
        ),
        "signals": "order.cancelled",
    },
    "breakdown_classifier": {
        "label": "Breakdown Classifier",
        "task": "Classify a technician incident and extract known impact.",
        "model": "smollm2:360m",
        "action": "classify_incident",
        "prompt": (
            "Classify the reported technician breakdown from the given facts. State the known "
            "breakdown type and affected work, and call out missing facts. Do not guess severity."
        ),
        "signals": "technician.breakdown_reported",
    },
    "recovery_planner": {
        "label": "Recovery Planner",
        "task": "Prepare a safe recovery checklist for affected work.",
        "model": "qwen2.5:0.5b",
        "action": "propose_recovery",
        "prompt": (
            "Prepare the first recovery-planning step for work affected by this breakdown. "
            "Do not assign a technician or claim that a schedule changed. Mention only the "
            "known affected order IDs and what a dispatcher should validate next."
        ),
        "signals": "technician.breakdown_reported",
    },
    "route_optimizer": {
        "label": "Route Optimizer",
        "task": "Review the affected route after a job completion.",
        "model": "smollm2:360m",
        "action": "evaluate_affected_route",
        "prompt": (
            "Review whether a completed job could affect the remaining route. State what route "
            "or availability facts need recalculation; do not invent stops or travel times."
        ),
        "signals": "technician.job_completed",
    },
}


def _cancelled(event: dict[str, Any]) -> list[dict[str, str]]:
    return [AGENTS["pull_forward_planner"] | {"name": "pull_forward_planner"}]


def _breakdown(event: dict[str, Any]) -> list[dict[str, str]]:
    return [
        AGENTS["breakdown_classifier"] | {"name": "breakdown_classifier"},
        AGENTS["recovery_planner"] | {"name": "recovery_planner"},
    ]


def _completed(event: dict[str, Any]) -> list[dict[str, str]]:
    return [AGENTS["route_optimizer"] | {"name": "route_optimizer"}]


ROUTES: dict[str, Callable[[dict[str, Any]], list[dict[str, str]]]] = {
    "order.cancelled": _cancelled,
    "technician.breakdown_reported": _breakdown,
    "technician.job_completed": _completed,
}


def route_event(event: dict[str, Any]) -> list[dict[str, str]]:
    # Unknown event types remain durably recorded, but do not trigger arbitrary code.
    return ROUTES.get(event["event_type"], lambda _: [])(event)


def agent_catalog() -> list[dict[str, str]]:
    """Return display-safe agent metadata without internal prompt text."""
    return [{"name": name, **{key: value for key, value in agent.items() if key != "prompt"}}
            for name, agent in AGENTS.items()]
