"""Canonical event and proposal contracts exposed at service boundaries."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class MeshEvent(BaseModel):
    # Extra event fields are rejected so bad producer contracts fail at ingestion, not downstream.
    model_config = ConfigDict(extra="forbid")

    event_type: str = Field(min_length=3, max_length=160)
    event_version: int = Field(default=1, ge=1)
    event_id: UUID = Field(default_factory=uuid4)
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    entity_keys: dict[str, str] = Field(default_factory=dict)
    payload: dict[str, Any] = Field(default_factory=dict)
    # Simulator attribution lets downstream results return to their originating input model later.
    source_agent: str | None = None


class Proposal(BaseModel):
    proposal_id: UUID = Field(default_factory=uuid4)
    event_id: UUID
    capability: str
    entity_keys: dict[str, str]
    action_type: str
    summary: str
    rationale: str
    mode: str = "shadow"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
