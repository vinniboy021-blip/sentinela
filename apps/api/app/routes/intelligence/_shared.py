"""Helpers shared by every sub-router in the intelligence package: investigation-scoped
record access, audit trail writes, and the report-context builder used by both the
reports and the AI analysis endpoints."""

from typing import Annotated, Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import current_user, investigation_access
from app.db import get_db
from app.models import (
    AuditLog,
    Entity,
    EntityRelationship,
    Evidence,
    Investigation,
    Observation,
    ThreatIndicator,
    Timeline,
    User,
    utcnow,
)
from app.pagination import dump, page_simple

DB = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(current_user)]
Identifier = Annotated[str, Field(min_length=1, max_length=36)]

_HIDDEN = frozenset({"storage_key"})


def public_record(record: Any) -> dict[str, Any]:
    result = dump(record)
    for k in _HIDDEN:
        result.pop(k, None)
    return result


def page(db: Session, model: Any, investigation_id: str, limit: int, offset: int) -> dict[str, Any]:
    where = model.investigation_id == investigation_id
    stmt = select(model).where(where)
    return page_simple(db, stmt, model, limit, offset)


def scoped_record(db: Session, user: User, model: Any, record_id: str, write: bool = False) -> Any:
    record = db.get(model, record_id)
    if record is None:
        raise HTTPException(404, "Registro não encontrado")
    investigation_access(db, user, record.investigation_id, write=write)
    return record


def audit(
    db: Session, user: User, investigation_id: str, action: str, record: Any, details: dict | None = None
):
    db.add(
        AuditLog(
            user_id=user.id,
            investigation_id=investigation_id,
            action=action,
            object_type=record.__tablename__,
            object_id=record.id,
            details=details or {},
        )
    )
    db.add(
        Timeline(
            investigation_id=investigation_id,
            event_type=action,
            title=action,
            details={"object_id": record.id, **(details or {})},
        )
    )


def context_for(db: Session, investigation_id: str, title: str = "Relatório") -> dict[str, Any]:
    investigation = db.get(Investigation, investigation_id)
    context: dict[str, Any] = {
        "title": title,
        "generated_at": utcnow(),
        "investigation": public_record(investigation),
    }
    # Explicit export limit avoids unbounded in-memory reports; totals make truncation visible.
    context["limits"] = {"per_category": 2000}
    for name, model in [
        ("observations", Observation),
        ("entities", Entity),
        ("evidence", Evidence),
        ("relationships", EntityRelationship),
        ("threat_indicators", ThreatIndicator),
    ]:
        query = select(model).where(model.investigation_id == investigation_id).order_by(model.created_at)  # type: ignore[attr-defined]
        context[name] = [public_record(item) for item in db.scalars(query.limit(2000))]
        context["limits"][f"{name}_total"] = db.scalar(  # type: ignore[index,arg-type]
            select(func.count()).select_from(model).where(model.investigation_id == investigation_id)  # type: ignore[attr-defined,arg-type]
        )
    return context


class InvestigationBody(BaseModel):
    investigation_id: Identifier
