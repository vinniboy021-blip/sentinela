import re as _re
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import (
    audit,
    current_user,
    hash_password,
    investigation_access,
    owner_access,
    require_admin,
    require_analyst,
    user_dict,
)
from app.config import settings
from app.db import get_db
from app.models import (
    Alert,
    AuditLog,
    CollectionJob,
    Connector,
    Entity,
    Investigation,
    InvestigationMember,
    Observation,
    ThreatIndicator,
    Timeline,
    User,
    WorkspaceItem,
)
from app.notifications import deliver
from app.pagination import dump
from app.pagination import page_window as page
from app.schemas import (
    AlertOut,
    AuditLogOut,
    ConnectorOut,
    DashboardOut,
    EntityOut,
    InvestigationMemberOut,
    InvestigationOut,
    ObservationCursorOut,
    ObservationOut,
    PageOut,
    SearchOut,
    TimelineOut,
    UserOut,
    WorkspaceItemOut,
)

router = APIRouter(tags=["Núcleo"])


def allowed_investigations(db: Session, user: User):
    """Return the investigation scope visible to a user for aggregate/list endpoints."""
    if user.role == "admin":
        return select(Investigation.id)
    membership = select(InvestigationMember.investigation_id).where(InvestigationMember.user_id == user.id)
    return select(Investigation.id).where(
        or_(Investigation.owner_id == user.id, Investigation.id.in_(membership))
    )


class InvestigationIn(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    objective: str = Field(default="", max_length=10000)
    scope: str = Field(default="", max_length=10000)


class EntityIn(BaseModel):
    investigation_id: str = Field(min_length=1, max_length=36)
    type: str = Field(min_length=1, max_length=80)
    canonical_value: str = Field(min_length=1, max_length=2048)
    label: str | None = Field(default=None, max_length=250)
    attributes: dict[str, Any] = {}


class WorkspaceIn(BaseModel):
    investigation_id: str = Field(min_length=1, max_length=36)
    kind: Literal["hypothesis", "observation", "task"]
    label: str = Field(min_length=1, max_length=250)
    content: str = Field(default="", max_length=65536)
    status: Literal["open", "in_progress", "resolved", "dismissed"] = "open"


def _validate_email_field(value: str) -> str:
    value = value.strip().lower()
    if "\n" in value or "\r" in value:
        raise ValueError("E-mail inválido")
    if not _re.fullmatch(r"[^@\s]{1,254}@[^@\s]+\.[^@\s]+", value):
        raise ValueError("E-mail inválido")
    return value


class UserIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(min_length=12, max_length=256)
    role: Literal["admin", "analyst", "viewer"] = "analyst"

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _validate_email_field(v)


class MemberIn(BaseModel):
    user_id: str | None = Field(default=None, max_length=36)
    email: str | None = Field(default=None, max_length=320)
    role: Literal["editor", "viewer"] = "viewer"

    @field_validator("email")
    @classmethod
    def validate_member_email(cls, v: str | None) -> str | None:
        return _validate_email_field(v) if v else None

    def resolve_identifier(self) -> str:
        if bool(self.user_id) == bool(self.email):
            raise ValueError("Informe user_id ou email")
        return self.user_id or (str(self.email) if self.email else "")


@router.get("/health/live")
def live():
    return {"status": "ok"}


@router.get("/health/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(select(1))
        return {"status": "ready", "database": "ok"}
    except Exception as exc:
        raise HTTPException(503, "Banco indisponível") from exc


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = allowed_investigations(db, user)
    return {
        "investigations": db.scalar(select(func.count()).select_from(allowed.subquery())) or 0,
        "observations": db.scalar(
            select(func.count()).select_from(Observation).where(Observation.investigation_id.in_(allowed))
        )
        or 0,
        "alerts": db.scalar(
            select(func.count())
            .select_from(Alert)
            .where(Alert.is_read.is_(False), Alert.investigation_id.in_(allowed))
        )
        or 0,
        "entities": db.scalar(
            select(func.count()).select_from(Entity).where(Entity.investigation_id.in_(allowed))
        )
        or 0,
        "jobs_failed": db.scalar(
            select(func.count())
            .select_from(CollectionJob)
            .where(
                CollectionJob.status.in_(["failed", "dead_letter"]),
                CollectionJob.investigation_id.in_(allowed),
            )
        )
        or 0,
        "connectors_healthy": db.scalar(
            select(func.count()).select_from(Connector).where(Connector.health == "healthy")
        )
        or 0,
    }


@router.get("/search", response_model=SearchOut)
def global_search(
    q: str,
    investigation_id: str | None = None,
    limit: int = 50,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Search only persisted, investigation-scoped records; no remote enumeration."""
    if len(q.strip()) < 2:
        raise HTTPException(422, "A busca exige pelo menos dois caracteres")
    limit = min(max(limit, 1), 200)
    term = f"%{q.strip()}%"
    if investigation_id:
        investigation_access(db, user, investigation_id)
        scope = investigation_id
    else:
        scope = None
    entity_query = select(Entity).where(Entity.canonical_value.ilike(term) | Entity.label.ilike(term))
    observation_query = select(Observation).where(
        Observation.source_name.ilike(term) | Observation.source_url.ilike(term)
    )
    indicator_query = select(ThreatIndicator).where(
        ThreatIndicator.value.ilike(term) | ThreatIndicator.source.ilike(term)
    )
    if scope:
        entity_query = entity_query.where(Entity.investigation_id == scope)
        observation_query = observation_query.where(Observation.investigation_id == scope)
        indicator_query = indicator_query.where(ThreatIndicator.investigation_id == scope)
    else:
        scope_ids = allowed_investigations(db, user)
        entity_query = entity_query.where(Entity.investigation_id.in_(scope_ids))
        observation_query = observation_query.where(Observation.investigation_id.in_(scope_ids))
        indicator_query = indicator_query.where(ThreatIndicator.investigation_id.in_(scope_ids))
    return {
        "entities": [dump(x) for x in db.scalars(entity_query.limit(limit))],
        "observations": [dump(x) for x in db.scalars(observation_query.limit(limit))],
        "threat_indicators": [dump(x) for x in db.scalars(indicator_query.limit(limit))],
    }


@router.get("/investigations", response_model=PageOut[InvestigationOut])
def investigations(
    skip: int = 0, limit: int = 50, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    q = select(Investigation)
    if user.role != "admin":
        q = q.where(Investigation.id.in_(allowed_investigations(db, user)))
    return page(db, q, skip, limit)


@router.post("/investigations", status_code=201, response_model=InvestigationOut)
def create_investigation(
    body: InvestigationIn, user: User = Depends(require_analyst), db: Session = Depends(get_db)
):
    i = Investigation(**body.model_dump(), owner_id=user.id)
    db.add(i)
    db.flush()
    audit(db, user, "investigation.create", "investigation", i.id, i.id)
    db.commit()
    return dump(i)


@router.get("/investigations/{id}", response_model=InvestigationOut)
def get_investigation(id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return dump(investigation_access(db, user, id))


@router.get("/investigations/{id}/members", response_model=PageOut[InvestigationMemberOut])
def investigation_members(id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    investigation = investigation_access(db, user, id)
    members = db.scalars(select(InvestigationMember).where(InvestigationMember.investigation_id == id)).all()
    all_user_ids = list({m.user_id for m in members} | {investigation.owner_id})
    users_map = {u.id: u for u in db.scalars(select(User).where(User.id.in_(all_user_ids)))}
    result = []
    for member in members:
        member_user = users_map.get(member.user_id)
        if member_user:
            result.append({**dump(member), "user": user_dict(member_user)})
    if not any(m["user_id"] == investigation.owner_id for m in result):
        owner_user = users_map.get(investigation.owner_id)
        if owner_user:
            result.insert(0, {
                "id": None,
                "investigation_id": id,
                "user_id": investigation.owner_id,
                "role": "owner",
                "user": user_dict(owner_user),
            })
    return {"items": result, "total": len(result)}


@router.post("/investigations/{id}/members", status_code=201)
def add_investigation_member(
    id: str, body: MemberIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    investigation = owner_access(db, user, id)
    try:
        identifier = body.resolve_identifier()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    target = db.scalar(
        select(User).where(User.id == identifier)
    ) if body.user_id else db.scalar(select(User).where(User.email == identifier.lower()))
    if not target or not target.is_active:
        raise HTTPException(404, "Usuário não encontrado")
    if target.id == investigation.owner_id:
        raise HTTPException(409, "O responsável já possui papel de proprietário")
    member = db.scalar(
        select(InvestigationMember).where(
            InvestigationMember.investigation_id == id, InvestigationMember.user_id == target.id
        )
    )
    if member:
        member.role = body.role
    else:
        member = InvestigationMember(investigation_id=id, user_id=target.id, role=body.role)
        db.add(member)
    audit(db, user, "investigation.member.upsert", "investigation_member", member.id, id)
    db.commit()
    return {**dump(member), "user": user_dict(target)}


@router.delete("/investigations/{id}/members/{member_user_id}", status_code=204)
def remove_investigation_member(
    id: str, member_user_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    owner_access(db, user, id)
    member = db.scalar(
        select(InvestigationMember).where(
            InvestigationMember.investigation_id == id, InvestigationMember.user_id == member_user_id
        )
    )
    if not member:
        raise HTTPException(404, "Membro não encontrado")
    db.delete(member)
    audit(db, user, "investigation.member.remove", "investigation_member", member.id, id)
    db.commit()


@router.post("/entities", status_code=201, response_model=EntityOut)
def create_entity(body: EntityIn, user: User = Depends(require_analyst), db: Session = Depends(get_db)):
    investigation_access(db, user, body.investigation_id, True)
    values = body.model_dump()
    values["label"] = values.get("label") or values["canonical_value"]
    e = Entity(**values)
    db.add(e)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Entidade já cadastrada nesta investigação") from None
    audit(db, user, "entity.create", "entity", e.id, body.investigation_id)
    db.commit()
    return dump(e)


@router.get("/entities", response_model=PageOut[EntityOut])
def entities(
    investigation_id: str = Query(min_length=1, max_length=36),
    skip: int = 0,
    limit: int = 50,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    investigation_access(db, user, investigation_id)
    return page(db, select(Entity).where(Entity.investigation_id == investigation_id), skip, limit)


@router.get("/observations", response_model=PageOut[ObservationOut])
def observations(
    investigation_id: str = Query(min_length=1, max_length=36),
    skip: int = 0,
    limit: int = 50,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    investigation_access(db, user, investigation_id)
    return page(
        db,
        select(Observation)
        .where(Observation.investigation_id == investigation_id)
        .order_by(Observation.collected_at.desc()),
        skip,
        limit,
    )


@router.get("/observations/cursor", response_model=ObservationCursorOut)
def observations_cursor(
    investigation_id: str = Query(min_length=1, max_length=36),
    cursor: str | None = None,
    limit: int = 50,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Paginação cursor-based para Observations — estável sob inserções concorrentes.

    O cursor é `{collected_at_iso}_{id}`. Retorna `next_cursor` para a próxima
    página e `has_more=False` quando não há mais resultados.
    """
    limit = min(max(limit, 1), 200)
    investigation_access(db, user, investigation_id)

    q = select(Observation).where(Observation.investigation_id == investigation_id)

    if cursor:
        try:
            ts_str, obs_id = cursor.rsplit("_", 1)
            from datetime import datetime
            ts = datetime.fromisoformat(ts_str)
            q = q.where(
                or_(
                    Observation.collected_at < ts,
                    and_(Observation.collected_at == ts, Observation.id < obs_id),
                )
            )
        except (ValueError, AttributeError) as exc:
            raise HTTPException(422, "cursor inválido") from exc

    rows = db.scalars(q.order_by(Observation.collected_at.desc(), Observation.id.desc()).limit(limit + 1)).all()

    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor: str | None = None
    if has_more and items:
        last = items[-1]
        next_cursor = f"{last.collected_at.isoformat()}_{last.id}"

    return {"items": [dump(r) for r in items], "next_cursor": next_cursor, "has_more": has_more}


@router.get("/timeline", response_model=PageOut[TimelineOut])
def timeline(
    investigation_id: str = Query(min_length=1, max_length=36),
    skip: int = 0,
    limit: int = 50,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    investigation_access(db, user, investigation_id)
    return page(
        db,
        select(Timeline)
        .where(Timeline.investigation_id == investigation_id)
        .order_by(Timeline.created_at.desc()),
        skip,
        limit,
    )


@router.get("/alerts", response_model=PageOut[AlertOut])
def alerts(
    investigation_id: str | None = None,
    skip: int = 0,
    limit: int = 50,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = select(Alert)
    if investigation_id:
        investigation_access(db, user, investigation_id)
        q = q.where(Alert.investigation_id == investigation_id)
    else:
        q = q.where(Alert.investigation_id.in_(allowed_investigations(db, user)))
    return page(db, q.order_by(Alert.created_at.desc()), skip, limit)


@router.patch("/alerts/{id}", response_model=AlertOut)
def mark_alert(id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(Alert, id)
    if not a:
        raise HTTPException(404, "Alerta não encontrado")
    investigation_access(db, user, a.investigation_id, True)
    a.is_read = True
    audit(db, user, "alert.read", "alert", a.id, a.investigation_id)
    db.commit()
    return dump(a)


@router.post("/alerts/{id}/deliver")
def deliver_alert(
    id: str,
    recipient: EmailStr = "",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    alert = db.get(Alert, id)
    if not alert:
        raise HTTPException(404, "Alerta não encontrado")
    investigation_access(db, user, alert.investigation_id, write=True)
    address = str(recipient).lower() if recipient else ""
    if address and address != user.email.lower() and address.rpartition("@")[2] not in settings.alert_recipient_domains:
        # Without this an analyst could e-mail investigation data to any outside address.
        raise HTTPException(
            403, "Destinatário não permitido: use o seu e-mail ou um domínio de ALERT_RECIPIENT_DOMAINS"
        )
    audit(
        db, user, "alert.deliver", "alert", alert.id, alert.investigation_id,
        details={"recipient_domain": address.rpartition("@")[2] or None},
    )
    db.commit()
    try:
        result = deliver(alert, address)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "Falha na entrega da notificação") from exc
    return {"alert_id": alert.id, "delivery": result}


@router.post("/workspace-items", status_code=201, response_model=WorkspaceItemOut)
def workspace(body: WorkspaceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    investigation_access(db, user, body.investigation_id, True)
    x = WorkspaceItem(**body.model_dump())
    db.add(x)
    db.flush()
    audit(db, user, "workspace_item.create", "workspace_item", x.id, body.investigation_id, details={"kind": body.kind})
    db.commit()
    return dump(x)


@router.get("/workspace-items", response_model=PageOut[WorkspaceItemOut])
def workspaces(
    investigation_id: str = Query(min_length=1, max_length=36),
    skip: int = 0,
    limit: int = 50,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    investigation_access(db, user, investigation_id)
    return page(
        db,
        select(WorkspaceItem)
        .where(WorkspaceItem.investigation_id == investigation_id)
        .order_by(WorkspaceItem.created_at.desc(), WorkspaceItem.id),
        skip,
        limit,
    )


@router.get("/audit", response_model=PageOut[AuditLogOut])
def audit_log(
    investigation_id: str | None = None,
    skip: int = 0,
    limit: int = 50,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id)
    if investigation_id:
        investigation_access(db, user, investigation_id)
        q = q.where(AuditLog.investigation_id == investigation_id)
    elif user.role != "admin":
        q = q.where(AuditLog.investigation_id.in_(allowed_investigations(db, user)))
    # Admins see every event, including login and administrative ones that have no
    # investigation (investigation_id IS NULL), which an IN (...) filter would drop.
    return page(db, q, skip, limit)


@router.get("/admin/users", response_model=PageOut[UserOut])
def users(
    skip: int = 0, limit: int = 50, _: User = Depends(require_admin), db: Session = Depends(get_db)
):
    return page(db, select(User).order_by(User.created_at.desc()), skip, limit)


@router.post("/admin/users", status_code=201)
def create_user(body: UserIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "E-mail já cadastrado")
    u = User(email=body.email.lower(), password_hash=hash_password(body.password), role=body.role)
    db.add(u)
    db.flush()
    audit(db, actor, "admin.user_created", "user", u.id, details={"role": body.role})
    db.commit()
    return {"id": u.id, "email": u.email, "role": u.role, "is_active": u.is_active}


class RolePatch(BaseModel):
    role: Literal["admin", "analyst", "viewer"]


class ActivePatch(BaseModel):
    is_active: bool


@router.patch("/admin/users/{user_id}/role")
def patch_user_role(
    user_id: str,
    body: RolePatch,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Usuário não encontrado")
    if target.id == actor.id:
        raise HTTPException(400, "Administrador não pode alterar o próprio papel")
    target.role = body.role
    audit(db, actor, "admin.user_role_changed", "user", target.id, details={"role": body.role})
    db.commit()
    return user_dict(target)


@router.patch("/admin/users/{user_id}/active")
def patch_user_active(
    user_id: str,
    body: ActivePatch,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Usuário não encontrado")
    if target.id == actor.id:
        raise HTTPException(400, "Administrador não pode desativar a própria conta")
    target.is_active = body.is_active
    action = "admin.user_activated" if body.is_active else "admin.user_deactivated"
    audit(db, actor, action, "user", target.id)
    db.commit()
    return user_dict(target)


@router.get("/admin/connectors", response_model=PageOut[ConnectorOut])
def connectors(
    skip: int = 0, limit: int = 50, _: User = Depends(require_admin), db: Session = Depends(get_db)
):
    return page(db, select(Connector).order_by(Connector.id), skip, limit)
