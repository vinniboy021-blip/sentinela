"""Pydantic response schemas para documentação OpenAPI e validação de saída."""

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class PageOut(BaseModel, Generic[T]):
    items: list[T]
    total: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    role: str
    is_active: bool
    created_at: datetime


class InvestigationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    objective: str
    scope: str
    status: str
    owner_id: str
    created_at: datetime
    updated_at: datetime


class EntityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    type: str
    canonical_value: str
    label: str
    attributes: dict[str, Any]
    created_at: datetime


class ObservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    job_id: str | None
    monitor_id: str | None
    connector_id: str
    entity_id: str | None
    source_url: str
    source_name: str
    acquisition_method: str
    collected_at: datetime
    external_id: str
    fingerprint: str
    data: dict[str, Any]


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    monitor_id: str | None
    observation_id: str | None
    event_type: str
    title: str
    details: dict[str, Any]
    dedupe_key: str
    is_read: bool
    created_at: datetime


class WorkspaceItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    kind: Literal["hypothesis", "observation", "task"]
    label: str
    content: str
    status: Literal["open", "in_progress", "resolved", "dismissed"]
    created_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str | None
    investigation_id: str | None
    action: str
    object_type: str
    object_id: str | None
    details: dict[str, Any]
    created_at: datetime


class ConnectorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    enabled: bool
    health: str
    last_error: str | None
    last_checked_at: datetime | None
    last_success_at: datetime | None
    last_error_at: datetime | None
    created_at: datetime


class TimelineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    event_type: str
    title: str
    details: dict[str, Any]
    created_at: datetime


class ThreatIndicatorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    indicator_type: str
    value: str
    source: str
    source_url: str
    confidence: float
    data: dict[str, Any]
    created_at: datetime


class MemberUserOut(BaseModel):
    id: str
    email: str
    role: str
    is_active: bool
    created_at: datetime


class InvestigationMemberOut(BaseModel):
    id: str | None
    investigation_id: str
    user_id: str
    role: str
    user: MemberUserOut


class SearchOut(BaseModel):
    entities: list[EntityOut]
    observations: list[ObservationOut]
    threat_indicators: list[ThreatIndicatorOut]


class DashboardOut(BaseModel):
    investigations: int
    observations: int
    alerts: int
    entities: int
    jobs_failed: int
    connectors_healthy: int


class ObservationCursorOut(BaseModel):
    items: list[ObservationOut]
    next_cursor: str | None
    has_more: bool


class ObservationDiffOut(BaseModel):
    monitor_id: str
    run_a_id: str
    run_b_id: str
    new: list[str]
    removed: list[str]
    unchanged: int
