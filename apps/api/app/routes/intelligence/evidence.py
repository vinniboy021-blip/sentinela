"""Evidence upload, integrity verification, versioning, download, and audited purge."""

from datetime import timedelta
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import JSONB

from app.config import settings
from app.evidence import LocalStorage, capture_upload, download_chunks, safe_filename, verify_digest
from app.intelligence import safe_source_url
from app.models import Alert, Entity, EntityRelationship, Evidence, EvidenceVersion, utcnow
from app.schemas import EvidenceDeleteOut, EvidenceOut, EvidenceVerifyOut, EvidenceVersionOut, PageOut

from ._shared import DB, Actor, audit, investigation_access, page, public_record, scoped_record

router = APIRouter(tags=["intelligence"])


@router.get("/evidence", response_model=PageOut[EvidenceOut])
def evidence_list(
    db: DB,
    user: Actor,
    investigation_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    investigation_access(db, user, investigation_id)
    return page(db, Evidence, investigation_id, limit, offset)


@router.post("/evidence", status_code=201, response_model=EvidenceOut)
async def upload_evidence(
    db: DB,
    user: Actor,
    investigation_id: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    source_url: Annotated[str, Form()] = "",
    notes: Annotated[str, Form(max_length=10000)] = "",
    entity_id: Annotated[str | None, Form()] = None,
    retention_days: Annotated[int | None, Form(ge=1, le=3650)] = None,
):
    investigation_access(db, user, investigation_id, write=True)
    if entity_id:
        entity = db.get(Entity, entity_id)
        if not entity or entity.investigation_id != investigation_id:
            raise HTTPException(422, "Entidade fora do escopo")
    storage = LocalStorage(settings.evidence_path)
    try:
        source = safe_source_url(source_url) or ""
        key, sha, size = await capture_upload(file, storage, settings.evidence_max_bytes)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    evidence = Evidence(
        investigation_id=investigation_id,
        entity_id=entity_id,
        filename=safe_filename(file.filename),
        content_type=(file.content_type or "application/octet-stream")[:150],
        storage_key=key,
        sha256=sha,
        size_bytes=size,
        source_url=source,
        collected_at=utcnow(),
        notes=notes,
        retention_until=utcnow() + timedelta(days=retention_days) if retention_days else None,
    )
    try:
        db.add(evidence)
        db.flush()
        db.add(
            EvidenceVersion(evidence_id=evidence.id, version=1, sha256=sha, storage_key=key, size_bytes=size)
        )
        audit(db, user, investigation_id, "evidence.added", evidence, {"sha256": sha, "size_bytes": size})
        db.add(
            Alert(
                investigation_id=investigation_id,
                event_type="evidence_added",
                title="Evidência adicionada",
                details={"evidence_id": evidence.id},
                dedupe_key=f"evidence:{evidence.id}:added",
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(key)
        raise
    return public_record(evidence)


@router.get("/evidence/{evidence_id}/download")
def evidence_download(evidence_id: str, db: DB, user: Actor, version: int | None = Query(None, ge=1)):
    evidence = scoped_record(db, user, Evidence, evidence_id)
    key = evidence.storage_key
    if version:
        item = db.scalar(
            select(EvidenceVersion).where(
                EvidenceVersion.evidence_id == evidence_id, EvidenceVersion.version == version
            )
        )
        if not item:
            raise HTTPException(404, "Versão não encontrada")
        key = item.storage_key
    storage = LocalStorage(settings.evidence_path)
    try:
        with storage.open(key):
            pass
    except FileNotFoundError as exc:
        raise HTTPException(410, "Arquivo indisponível ou expurgado") from exc
    audit(db, user, evidence.investigation_id, "evidence.downloaded", evidence, {"version": version})
    db.commit()
    return StreamingResponse(
        download_chunks(storage, key),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(evidence.filename)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "sandbox",
        },
    )


@router.post("/evidence/{evidence_id}/verify", response_model=EvidenceVerifyOut)
def evidence_verify(evidence_id: str, db: DB, user: Actor):
    evidence = scoped_record(db, user, Evidence, evidence_id)
    try:
        valid = verify_digest(LocalStorage(settings.evidence_path), evidence.storage_key, evidence.sha256)
    except FileNotFoundError:
        valid = False
    audit(
        db,
        user,
        evidence.investigation_id,
        "evidence.verified",
        evidence,
        {"valid": valid, "sha256": evidence.sha256},
    )
    db.commit()
    return {"id": evidence.id, "valid": valid, "sha256": evidence.sha256}


@router.get("/evidence/{evidence_id}/versions", response_model=PageOut[EvidenceVersionOut])
def evidence_versions(evidence_id: str, db: DB, user: Actor):
    scoped_record(db, user, Evidence, evidence_id)
    items = db.scalars(
        select(EvidenceVersion)
        .where(EvidenceVersion.evidence_id == evidence_id)
        .order_by(EvidenceVersion.version)
    )
    records = [public_record(item) for item in items]
    return {"items": records, "total": len(records)}


@router.post("/evidence/{evidence_id}/versions", status_code=201, response_model=EvidenceVersionOut)
async def evidence_version_upload(evidence_id: str, db: DB, user: Actor, file: Annotated[UploadFile, File()]):
    evidence = scoped_record(db, user, Evidence, evidence_id, write=True)
    storage = LocalStorage(settings.evidence_path)
    # The upload can be slow: receive it before taking the row lock so concurrent
    # requests (and the DB connection) are not held hostage by a client's bandwidth.
    try:
        key, sha, size = await capture_upload(file, storage, settings.evidence_max_bytes)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        db.refresh(evidence, with_for_update=True)
    except Exception:
        db.rollback()
        storage.delete(key)
        raise
    version = (
        db.scalar(select(func.max(EvidenceVersion.version)).where(EvidenceVersion.evidence_id == evidence_id))
        or 0
    ) + 1
    item = EvidenceVersion(
        evidence_id=evidence_id, version=version, sha256=sha, storage_key=key, size_bytes=size
    )
    try:
        db.add(item)
        evidence.storage_key, evidence.sha256, evidence.size_bytes = key, sha, size
        audit(
            db,
            user,
            evidence.investigation_id,
            "evidence.versioned",
            evidence,
            {"version": version, "sha256": sha},
        )
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(key)
        raise
    return public_record(item)


@router.delete("/evidence/{evidence_id}", response_model=EvidenceDeleteOut)
def evidence_delete(evidence_id: str, db: DB, user: Actor):
    evidence = scoped_record(db, user, Evidence, evidence_id, write=True)
    db.refresh(evidence, with_for_update=True)
    versions = list(db.scalars(select(EvidenceVersion).where(EvidenceVersion.evidence_id == evidence_id)))
    keys = {evidence.storage_key, *(version.storage_key for version in versions)}
    audit(
        db,
        user,
        evidence.investigation_id,
        "evidence.purged",
        evidence,
        {
            "sha256": evidence.sha256,
            "versions": [{"version": version.version, "sha256": version.sha256} for version in versions],
        },
    )
    # Remove all references so a graph cannot suggest purged evidence is available.
    # JSONB containment (@>) used on PostgreSQL; fallback to full-scan on other dialects.
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        ref_filter = EntityRelationship.evidence_ids.cast(JSONB).contains(cast([evidence_id], JSONB))
    else:
        ref_filter = EntityRelationship.investigation_id == evidence.investigation_id
    for relation in db.scalars(
        select(EntityRelationship).where(
            EntityRelationship.investigation_id == evidence.investigation_id,
            ref_filter,
        )
    ):
        relation.evidence_ids = [ref for ref in relation.evidence_ids if ref != evidence_id]
    # EvidenceVersion rows use ON DELETE CASCADE; deleting them explicitly before
    # the parent causes duplicate DELETE bookkeeping under SQLAlchemy/PostgreSQL.
    db.delete(evidence)
    db.commit()
    storage = LocalStorage(settings.evidence_path)
    for key in keys:
        storage.delete(key)
    return {"deleted": True, "versions_removed": len(versions), "audit_preserved": True}
