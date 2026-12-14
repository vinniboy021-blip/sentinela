"""Investigation report generation (JSON/CSV/Markdown) and download."""

from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import Field

from app.models import Report
from app.reporting import generate_report
from app.schemas import PageOut, ReportOut

from ._shared import (
    DB,
    Actor,
    InvestigationBody,
    audit,
    context_for,
    investigation_access,
    page,
    public_record,
    scoped_record,
)

router = APIRouter(tags=["intelligence"])


class ReportBody(InvestigationBody):
    title: str = Field(default="Relatório de investigação", min_length=1, max_length=250)
    format: Literal["json", "csv", "md"] = "json"


@router.get("/reports", response_model=PageOut[ReportOut])
def reports(
    db: DB,
    user: Actor,
    investigation_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    investigation_access(db, user, investigation_id)
    result = page(db, Report, investigation_id, limit, offset)
    for item in result["items"]:
        item.pop("content", None)
    return result


@router.post("/reports", status_code=201, response_model=ReportOut)
def create_report(body: ReportBody, db: DB, user: Actor):
    investigation_access(db, user, body.investigation_id, write=True)
    report = Report(
        investigation_id=body.investigation_id,
        title=body.title,
        format=body.format,
        content=generate_report(context_for(db, body.investigation_id, body.title), body.format),
    )
    db.add(report)
    db.flush()
    audit(db, user, body.investigation_id, "report.generated", report, {"format": body.format})
    db.commit()
    result = public_record(report)
    result.pop("content", None)
    return result


@router.get("/reports/{report_id}/download")
def report_download(report_id: str, db: DB, user: Actor):
    report = scoped_record(db, user, Report, report_id)
    media_type = {"json": "application/json", "csv": "text/csv", "md": "text/markdown"}[report.format]
    return Response(
        report.content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="report-{report.id}.{report.format}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
