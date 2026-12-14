"""Entity correlation suggestions, human review, and the relationship graph."""

from itertools import combinations
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.correlation import bounded_path, compare_entities
from app.models import (
    Alert,
    CorrelationCandidate,
    CorrelationReview,
    Entity,
    EntityRelationship,
    Evidence,
    Investigation,
)
from app.schemas import CorrelationCandidateOut, CorrelationReviewOut, GraphOut, GraphPathOut, PageOut

from ._shared import (
    DB,
    Actor,
    Identifier,
    InvestigationBody,
    audit,
    investigation_access,
    page,
    public_record,
    scoped_record,
)

router = APIRouter(tags=["intelligence"])


class ReviewBody(BaseModel):
    decision: Literal["confirmed", "rejected", "unverified"]
    notes: str = Field(default="", max_length=10000)
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=50)


@router.get("/correlations", response_model=PageOut[CorrelationCandidateOut])
def correlations(
    db: DB,
    user: Actor,
    investigation_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    investigation_access(db, user, investigation_id)
    return page(db, CorrelationCandidate, investigation_id, limit, offset)


@router.post("/correlations/suggest", response_model=PageOut[CorrelationCandidateOut])
def suggest(body: InvestigationBody, db: DB, user: Actor):
    investigation_access(db, user, body.investigation_id, write=True)
    # Locks the workspace so concurrent suggestions cannot violate pair uniqueness.
    db.execute(select(Investigation).where(Investigation.id == body.investigation_id).with_for_update())
    entities = list(
        db.scalars(
            select(Entity)
            .where(Entity.investigation_id == body.investigation_id)
            .order_by(Entity.id)
            .limit(301)
        )
    )
    if len(entities) > 300:
        raise HTTPException(422, "Mais de 300 entidades: reduza o escopo para sugerir correlações")
    existing = set(
        db.execute(
            select(
                CorrelationCandidate.source_entity_id,
                CorrelationCandidate.target_entity_id,
                CorrelationCandidate.rule,
            ).where(CorrelationCandidate.investigation_id == body.investigation_id)
        ).all()
    )
    created = []
    for a, b in combinations(entities, 2):
        match = compare_entities(a, b)
        if match is None or (a.id, b.id, match.rule) in existing:
            continue
        candidate = CorrelationCandidate(
            investigation_id=body.investigation_id,
            source_entity_id=a.id,
            target_entity_id=b.id,
            score=match.score,
            rule=match.rule,
            explanation=match.explanation,
            payload={"left": a.canonical_value, "right": b.canonical_value, "automatic_merge": False},
        )
        db.add(candidate)
        db.flush()
        audit(db, user, body.investigation_id, "correlation.suggested", candidate)
        created.append(candidate)
    db.commit()
    return {"items": [public_record(item) for item in created], "total": len(created)}


@router.post("/correlations/{candidate_id}/review", response_model=CorrelationReviewOut)
def review(candidate_id: str, body: ReviewBody, db: DB, user: Actor):
    candidate = scoped_record(db, user, CorrelationCandidate, candidate_id, write=True)
    db.refresh(candidate, with_for_update=True)
    for entity_id in (candidate.source_entity_id, candidate.target_entity_id):
        entity = db.get(Entity, entity_id)
        if not entity or entity.investigation_id != candidate.investigation_id:
            raise HTTPException(422, "Entidades de investigação incompatível")
    for evidence_id in body.evidence_ids:
        evidence = db.get(Evidence, evidence_id)
        if not evidence or evidence.investigation_id != candidate.investigation_id:
            raise HTTPException(422, "Evidência fora do escopo")
    if body.decision == "confirmed" and not body.notes.strip():
        raise HTTPException(422, "Confirmação exige justificativa da revisão humana")
    previous = candidate.status
    candidate.status = body.decision
    relation = db.scalar(
        select(EntityRelationship).where(
            EntityRelationship.investigation_id == candidate.investigation_id,
            EntityRelationship.source_entity_id == candidate.source_entity_id,
            EntityRelationship.target_entity_id == candidate.target_entity_id,
            EntityRelationship.relationship_type == "identifier_association",
        )
    )
    if relation is None:
        relation = EntityRelationship(
            investigation_id=candidate.investigation_id,
            source_entity_id=candidate.source_entity_id,
            target_entity_id=candidate.target_entity_id,
            relationship_type="identifier_association",
        )
        db.add(relation)
    relation.status = body.decision
    relation.confidence = candidate.score
    relation.explanation = candidate.explanation + " Revisão: " + body.notes
    relation.evidence_ids = list(dict.fromkeys(body.evidence_ids))
    db.add(
        CorrelationReview(
            candidate_id=candidate.id, reviewer_id=user.id, decision=body.decision, notes=body.notes
        )
    )
    db.flush()
    audit(
        db,
        user,
        candidate.investigation_id,
        "correlation.reviewed",
        candidate,
        {
            "previous_status": previous,
            "decision": body.decision,
            "notes": body.notes,
            "evidence_ids": body.evidence_ids,
        },
    )
    if body.decision == "confirmed" and previous != "confirmed":
        db.add(
            Alert(
                investigation_id=candidate.investigation_id,
                event_type="relationship_confirmed",
                title="Associação revisada e confirmada",
                details={"relationship_id": relation.id},
                dedupe_key=f"correlation:{candidate.id}:confirmed",
            )
        )
    db.commit()
    return {"candidate": public_record(candidate), "relationship": public_record(relation)}


@router.get("/graph", response_model=GraphOut)
def graph(
    db: DB,
    user: Actor,
    investigation_id: str,
    node_limit: int = Query(200, ge=1, le=500),
    edge_limit: int = Query(500, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    status: Literal["confirmed", "probable", "unverified"] | None = None,
    entity_type: str | None = Query(None, max_length=60),
):
    investigation_access(db, user, investigation_id)
    query = select(Entity).where(Entity.investigation_id == investigation_id)
    if entity_type:
        query = query.where(Entity.type == entity_type)
    entities = list(db.scalars(query.order_by(Entity.id).offset(offset).limit(node_limit + 1)))
    more_nodes = len(entities) > node_limit
    entities = entities[:node_limit]
    ids = [entity.id for entity in entities]
    edge_query = select(EntityRelationship).where(
        EntityRelationship.investigation_id == investigation_id,
        EntityRelationship.source_entity_id.in_(ids),
        EntityRelationship.target_entity_id.in_(ids),
        EntityRelationship.status != "rejected",
    )
    if status:
        edge_query = edge_query.where(EntityRelationship.status == status)
    edges = list(db.scalars(edge_query.order_by(EntityRelationship.id).limit(edge_limit + 1)))
    return {
        "nodes": [
            {"data": {"id": entity.id, "label": entity.label, "type": entity.type}} for entity in entities
        ],
        "edges": [
            {
                "data": {
                    "id": edge.id,
                    "source": edge.source_entity_id,
                    "target": edge.target_entity_id,
                    "label": edge.relationship_type,
                    "status": edge.status,
                    "confidence": edge.confidence,
                    "explanation": edge.explanation,
                    "evidence_ids": edge.evidence_ids,
                }
            }
            for edge in edges[:edge_limit]
        ],
        "truncated": more_nodes or len(edges) > edge_limit,
        "next_offset": offset + node_limit if more_nodes else None,
    }


@router.get("/graph/path", response_model=GraphPathOut)
def path(
    db: DB,
    user: Actor,
    investigation_id: str,
    source: str,
    target: str,
    max_depth: int = Query(6, ge=1, le=10),
):
    investigation_access(db, user, investigation_id)
    for entity_id in (source, target):
        entity = db.get(Entity, entity_id)
        if not entity or entity.investigation_id != investigation_id:
            raise HTTPException(404, "Entidade não encontrada no escopo")
    edges = list(
        db.scalars(
            select(EntityRelationship)
            .where(
                EntityRelationship.investigation_id == investigation_id,
                EntityRelationship.status == "confirmed",
            )
            .order_by(EntityRelationship.id)
            .limit(5001)
        )
    )
    if len(edges) > 5000:
        raise HTTPException(422, "Grafo excede o limite para busca de caminhos; reduza o escopo")
    return {
        "path": bounded_path(source, target, edges, max_depth),
        "confirmed_only": True,
        "max_depth": max_depth,
    }
