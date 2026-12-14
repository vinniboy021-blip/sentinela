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


class MonitorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    connector_id: str
    query: str
    config: dict[str, Any]
    interval_seconds: int | None
    cron: str | None
    enabled: bool
    next_run_at: datetime | None
    last_run_at: datetime | None
    alert_on_change: bool
    created_at: datetime


class CollectionJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    connector_id: str
    query: str
    config: dict[str, Any]
    status: str
    priority: int
    attempts: int
    task_id: str | None
    idempotency_key: str
    scheduled_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    last_error: str | None
    monitor_id: str | None
    created_at: datetime


class CollectionRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    job_id: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    result_count: int
    error: str | None
    created_at: datetime


class CollectionJobDetailOut(CollectionJobOut):
    runs: list[CollectionRunOut]


class SocialProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    platform: str
    identifier: str
    label: str
    monitor_id: str | None
    created_at: datetime


# --- Intelligence schemas ---------------------------------------------------


class CorrelationCandidateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    source_entity_id: str
    target_entity_id: str
    score: float
    rule: str
    explanation: str
    status: str
    payload: dict[str, Any]
    created_at: datetime


class EntityRelationshipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    source_entity_id: str
    target_entity_id: str
    relationship_type: str
    status: str
    confidence: float
    explanation: str
    evidence_ids: list[str]
    created_at: datetime


class CorrelationReviewOut(BaseModel):
    candidate: CorrelationCandidateOut
    relationship: EntityRelationshipOut


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    entity_id: str | None
    filename: str
    content_type: str
    sha256: str
    size_bytes: int
    source_url: str
    collected_at: datetime
    notes: str
    retention_until: datetime | None
    created_at: datetime


class EvidenceVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    evidence_id: str
    version: int
    sha256: str
    size_bytes: int
    created_at: datetime


class EvidenceVerifyOut(BaseModel):
    id: str
    valid: bool
    sha256: str


class EvidenceDeleteOut(BaseModel):
    deleted: bool
    versions_removed: int
    audit_preserved: bool


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    title: str
    format: str
    created_at: datetime


class AIAnalysisRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    model: str
    status: str
    prompt: str
    response: dict[str, Any]
    created_at: datetime


class GraphNodeDataOut(BaseModel):
    id: str
    label: str
    type: str


class GraphEdgeDataOut(BaseModel):
    id: str
    source: str
    target: str
    label: str
    status: str
    confidence: float
    explanation: str
    evidence_ids: list[str]


class GraphNodeOut(BaseModel):
    data: GraphNodeDataOut


class GraphEdgeOut(BaseModel):
    data: GraphEdgeDataOut


class GraphOut(BaseModel):
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    truncated: bool
    next_offset: int | None


class GraphPathOut(BaseModel):
    path: list[str]
    confirmed_only: bool
    max_depth: int


class KaliHealthOut(BaseModel):
    status: Literal["disabled", "ready", "unhealthy", "misconfigured", "unreachable"]
    message: str | None = None
    http_status: int | None = None
    detail: str | None = None
