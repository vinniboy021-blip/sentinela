"""Defensive threat indicators: validated submission, idempotent dedup, and export."""

import json
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response
from pydantic import Field
from sqlalchemy import select

from app.intelligence import safe_source_url, validate_indicator
from app.models import Alert, ThreatIndicator
from app.reporting import csv_export
from app.schemas import PageOut, ThreatIndicatorOut

from ._shared import DB, Actor, InvestigationBody, audit, investigation_access, page, public_record

router = APIRouter(tags=["intelligence"])


class IndicatorBody(InvestigationBody):
    indicator_type: Literal["ip", "domain", "sha256", "url"]
    value: str = Field(min_length=1, max_length=1024)
    source: str = Field(min_length=1, max_length=150)
    source_url: str = Field(min_length=1, max_length=2048)
    confidence: float = Field(default=0, ge=0, le=1)
    data: dict[str, Any] = Field(default_factory=dict)


@router.get("/threat-indicators", response_model=PageOut[ThreatIndicatorOut])
def indicators(
    db: DB,
    user: Actor,
    investigation_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    investigation_access(db, user, investigation_id)
    return page(db, ThreatIndicator, investigation_id, limit, offset)


@router.post("/threat-indicators", status_code=201, response_model=ThreatIndicatorOut)
def indicator_create(body: IndicatorBody, db: DB, user: Actor):
    investigation_access(db, user, body.investigation_id, write=True)
    try:
        value = validate_indicator(body.indicator_type, body.value)
        source_url = safe_source_url(body.source_url)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if len(json.dumps(body.data)) > 100_000:
        raise HTTPException(422, "Metadados excedem o limite")
    existing = db.scalar(
        select(ThreatIndicator).where(
            ThreatIndicator.investigation_id == body.investigation_id,
            ThreatIndicator.indicator_type == body.indicator_type,
            ThreatIndicator.value == value,
            ThreatIndicator.source == body.source,
        )
    )
    if existing:
        return public_record(existing)
    record = ThreatIndicator(**{**body.model_dump(), "value": value, "source_url": source_url})
    db.add(record)
    db.flush()
    audit(db, user, body.investigation_id, "indicator.added", record, {"source": body.source})
    db.add(
        Alert(
            investigation_id=body.investigation_id,
            event_type="indicator_added",
            title="Indicador defensivo registrado",
            details={"indicator_id": record.id},
            dedupe_key=f"indicator:{record.id}:added",
        )
    )
    db.commit()
    return public_record(record)


@router.get("/threat-indicators/export")
def indicators_export(db: DB, user: Actor, investigation_id: str, format: Literal["json", "csv"] = "json"):
    investigation_access(db, user, investigation_id)
    records = list(
        db.scalars(
            select(ThreatIndicator)
            .where(ThreatIndicator.investigation_id == investigation_id)
            .order_by(ThreatIndicator.id)
            .limit(10001)
        )
    )
    if len(records) > 10000:
        raise HTTPException(422, "Exportação excede 10.000 indicadores; reduza o escopo")
    rows = [jsonable_encoder(public_record(item)) for item in records]
    content = json.dumps(rows, ensure_ascii=False, indent=2) if format == "json" else csv_export(rows)
    return Response(
        content,
        media_type="application/json" if format == "json" else "text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="indicators.{format}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
