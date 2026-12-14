"""Optional local-model analysis (extractive summary + cited hypotheses, no mutations)."""

from typing import Literal

import httpx
from fastapi import APIRouter, Query
from fastapi.encoders import jsonable_encoder

from app.ai import cited_summary, local_model_hypotheses
from app.config import settings
from app.connectors.security import ConnectorError
from app.models import AIAnalysisRun
from app.schemas import AIAnalysisRunOut, PageOut

from ._shared import (
    DB,
    Actor,
    InvestigationBody,
    audit,
    context_for,
    investigation_access,
    page,
    public_record,
)

router = APIRouter(tags=["intelligence"])


class AIBody(InvestigationBody):
    task: Literal[
        "summary", "timeline", "duplicates", "hypotheses",
        "correlations", "sources", "report", "classify", "inconsistencies"
    ] = "summary"


@router.post("/ai/analyze", status_code=201, response_model=AIAnalysisRunOut)
async def ai_analyze(body: AIBody, db: DB, user: Actor):
    investigation_access(db, user, body.investigation_id, write=True)
    context = context_for(db, body.investigation_id)
    # Keep prompts minimised: only persisted observation and evidence metadata.
    context.pop("investigation", None)
    result = cited_summary(context, body.task)
    model = "extractive-local"
    status = "completed"
    if settings.ai_enabled and result["citations"]:
        try:
            result["hypotheses"] = await local_model_hypotheses(
                settings.ollama_url,
                settings.ollama_model,
                jsonable_encoder(context),
                body.task,
                {citation["id"] for citation in result["citations"]},
            )
            model = settings.ollama_model
        except (ValueError, KeyError, httpx.HTTPError, ConnectorError):
            result["limitations"].append(
                "Modelo opcional indisponível ou resposta sem citações válidas; resumo extrativo preservado."
            )
            status = "fallback"
    run = AIAnalysisRun(
        investigation_id=body.investigation_id,
        model=model,
        status=status,
        prompt=f"task={body.task}; database_context_only; no_mutations",
        response=result,
    )
    db.add(run)
    db.flush()
    audit(db, user, body.investigation_id, "ai.analyzed", run, {"task": body.task, "model": model})
    db.commit()
    return public_record(run)


@router.get("/ai/runs", response_model=PageOut[AIAnalysisRunOut])
def ai_runs(
    db: DB,
    user: Actor,
    investigation_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    investigation_access(db, user, investigation_id)
    return page(db, AIAnalysisRun, investigation_id, limit, offset)
