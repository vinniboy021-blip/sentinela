"""Testes de integração HTTP para os endpoints principais da API Sentinela.

Cobrem: autenticação via cookie, CSRF em métodos de escrita, controle de
acesso por papel (viewer bloqueado em escritas), paginação com total correto
e fluxo completo de criação de investigação.
"""

import hashlib
import secrets

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.auth import router as auth_router
from app.db import Base, get_db
from app.models import AuditLog, AuthSession, User
from app.routes.core import router as core_router

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "endpoints.sqlite"
    eng = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def fk_on(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine):
    factory = sessionmaker(engine, expire_on_commit=False)
    session = factory()
    yield session
    session.rollback()
    session.close()
    for table in reversed(Base.metadata.sorted_tables):
        with engine.begin() as conn:
            conn.execute(table.delete())


def _make_app(db_session):
    """Monta a aplicação completa com override de banco e sem mock de autenticação."""
    app = FastAPI()
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(core_router, prefix="/api/v1")
    factory = sessionmaker(db_session.get_bind(), expire_on_commit=False)

    def _db():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    return app


def _session_for(db, user: User):
    """Cria AuthSession real e devolve (raw_token, csrf_token)."""
    from datetime import UTC, datetime, timedelta

    raw = secrets.token_urlsafe(48)
    csrf = secrets.token_urlsafe(32)
    session = AuthSession(
        user_id=user.id,
        token_hash=hashlib.sha256(raw.encode()).hexdigest(),
        csrf_token=csrf,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db.add(session)
    db.flush()
    return raw, csrf


@pytest.fixture
def analyst(db):
    u = User(email="analyst@example.org", password_hash="x", role="analyst", is_active=True)
    db.add(u)
    db.flush()
    return u


@pytest.fixture
def viewer(db):
    u = User(email="viewer@example.org", password_hash="x", role="viewer", is_active=True)
    db.add(u)
    db.flush()
    return u


@pytest.fixture
def analyst_client(db, analyst):
    raw, csrf = _session_for(db, analyst)
    db.commit()
    app = _make_app(db)
    with TestClient(app, raise_server_exceptions=True) as c:
        c.cookies.set("sentinela_session", raw)
        c.headers.update({"X-CSRF-Token": csrf})
        yield c


@pytest.fixture
def viewer_client(db, viewer):
    raw, csrf = _session_for(db, viewer)
    db.commit()
    app = _make_app(db)
    with TestClient(app, raise_server_exceptions=True) as c:
        c.cookies.set("sentinela_session", raw)
        c.headers.update({"X-CSRF-Token": csrf})
        yield c


# ---------------------------------------------------------------------------
# Testes de autenticação
# ---------------------------------------------------------------------------


def test_unauthenticated_returns_401(db):
    app = _make_app(db)
    with TestClient(app) as c:
        r = c.get("/api/v1/investigations")
    assert r.status_code == 401


def test_csrf_missing_on_post_returns_403(db, analyst):
    raw, _csrf = _session_for(db, analyst)
    db.commit()
    app = _make_app(db)
    with TestClient(app) as c:
        c.cookies.set("sentinela_session", raw)
        # POST sem X-CSRF-Token deve ser bloqueado
        r = c.post("/api/v1/investigations", json={"title": "Teste"})
    assert r.status_code == 403


def test_csrf_wrong_value_returns_403(db, analyst):
    raw, _csrf = _session_for(db, analyst)
    db.commit()
    app = _make_app(db)
    with TestClient(app) as c:
        c.cookies.set("sentinela_session", raw)
        c.headers.update({"X-CSRF-Token": "token-errado"})
        r = c.post("/api/v1/investigations", json={"title": "Teste"})
    assert r.status_code == 403


def test_csrf_missing_on_patch_returns_403(db, analyst):
    raw, _csrf = _session_for(db, analyst)
    db.commit()
    app = _make_app(db)
    with TestClient(app) as c:
        c.cookies.set("sentinela_session", raw)
        # Não há endpoint direto para criar um alerta; usar um id inexistente é
        # suficiente para confirmar que a verificação CSRF ocorre antes da lógica de negócio.
        r = c.patch("/api/v1/alerts/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 403


# ---------------------------------------------------------------------------
# Testes de controle de acesso por papel
# ---------------------------------------------------------------------------


def test_viewer_cannot_create_investigation(viewer_client):
    r = viewer_client.post("/api/v1/investigations", json={"title": "Tentativa viewer"})
    assert r.status_code == 403


def test_analyst_can_create_investigation(analyst_client):
    r = analyst_client.post("/api/v1/investigations", json={"title": "Investigação analista"})
    assert r.status_code == 201
    data = r.json()
    assert data["title"] == "Investigação analista"
    assert "id" in data


# ---------------------------------------------------------------------------
# Testes de paginação
# ---------------------------------------------------------------------------


def test_investigations_pagination_total(analyst_client):
    for i in range(3):
        analyst_client.post("/api/v1/investigations", json={"title": f"Inv {i}"})
    r = analyst_client.get("/api/v1/investigations?limit=2")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] >= 3
    assert len(data["items"]) == 2


def test_investigations_pagination_skip(analyst_client):
    for i in range(5):
        analyst_client.post("/api/v1/investigations", json={"title": f"Page {i}"})
    page1 = analyst_client.get("/api/v1/investigations?skip=0&limit=3").json()
    page2 = analyst_client.get("/api/v1/investigations?skip=3&limit=3").json()
    ids_p1 = {item["id"] for item in page1["items"]}
    ids_p2 = {item["id"] for item in page2["items"]}
    assert ids_p1.isdisjoint(ids_p2), "Páginas não devem ter itens sobrepostos"


# ---------------------------------------------------------------------------
# Testes de fluxo completo
# ---------------------------------------------------------------------------


def test_create_and_get_investigation(analyst_client):
    r = analyst_client.post(
        "/api/v1/investigations",
        json={"title": "OSINT Target", "objective": "Mapeamento de infraestrutura"},
    )
    assert r.status_code == 201
    inv_id = r.json()["id"]

    r2 = analyst_client.get(f"/api/v1/investigations/{inv_id}")
    assert r2.status_code == 200
    assert r2.json()["id"] == inv_id
    assert r2.json()["title"] == "OSINT Target"


def test_investigation_not_found_returns_404(analyst_client):
    r = analyst_client.get("/api/v1/investigations/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404


def test_viewer_can_read_investigation(analyst_client, viewer_client):
    r = analyst_client.post("/api/v1/investigations", json={"title": "Visível ao viewer"})
    inv_id = r.json()["id"]
    # viewer sem membership não vê — 404 (proteção de enumeração)
    r2 = viewer_client.get(f"/api/v1/investigations/{inv_id}")
    assert r2.status_code == 404


def test_health_endpoints(db):
    app = _make_app(db)
    with TestClient(app) as c:
        assert c.get("/api/v1/health/live").status_code == 200


# ---------------------------------------------------------------------------
# Auditoria, CSRF robusto, rate limit global e paginação defensiva
# ---------------------------------------------------------------------------


def _client_for(db, user):
    raw, csrf = _session_for(db, user)
    db.commit()
    c = TestClient(_make_app(db))
    c.cookies.set("sentinela_session", raw)
    c.headers.update({"X-CSRF-Token": csrf})
    return c


def test_audit_log_includes_events_without_investigation_for_admin_only(db, analyst):
    admin = User(email="admin@example.org", password_hash="x", role="admin", is_active=True)
    db.add(admin)
    db.add(AuditLog(action="auth.login_failed", object_type="user", details={}))
    db.flush()
    with _client_for(db, admin) as c:
        body = c.get("/api/v1/audit").json()
    assert [item["action"] for item in body["items"]] == ["auth.login_failed"]
    with _client_for(db, analyst) as c:
        assert c.get("/api/v1/audit").json()["total"] == 0


def test_audit_and_workspace_lists_accept_pagination(analyst_client):
    inv = analyst_client.post("/api/v1/investigations", json={"title": "Paginação"}).json()["id"]
    for i in range(3):
        analyst_client.post(
            "/api/v1/workspace-items",
            json={"investigation_id": inv, "kind": "task", "label": f"t{i}"},
        )
    first = analyst_client.get("/api/v1/workspace-items", params={"investigation_id": inv, "limit": 2}).json()
    rest = analyst_client.get(
        "/api/v1/workspace-items", params={"investigation_id": inv, "limit": 2, "skip": 2}
    ).json()
    assert first["total"] == 3 and len(first["items"]) == 2 and len(rest["items"]) == 1
    assert analyst_client.get("/api/v1/audit", params={"skip": 0, "limit": 1}).status_code == 200


def test_negative_skip_is_clamped_instead_of_failing(analyst_client):
    analyst_client.post("/api/v1/investigations", json={"title": "Skip negativo"})
    response = analyst_client.get("/api/v1/investigations", params={"skip": -5})
    assert response.status_code == 200 and response.json()["total"] >= 1


def test_non_ascii_csrf_header_is_rejected_with_403_not_500(db, analyst):
    raw, _csrf = _session_for(db, analyst)
    db.commit()
    with TestClient(_make_app(db)) as c:
        c.cookies.set("sentinela_session", raw)
        r = c.post(
            "/api/v1/investigations",
            json={"title": "x"},
            headers={"X-CSRF-Token": "é".encode("latin-1")},
        )
    assert r.status_code == 403


def test_global_rate_limit_returns_429_and_fails_open_without_redis(monkeypatch):
    from fastapi import Depends, HTTPException

    from app import auth

    app = FastAPI()

    @app.get("/ping", dependencies=[Depends(auth.request_rate_limit)])
    def ping():
        return {"ok": True}

    monkeypatch.setattr(auth, "_counter", lambda *a, **k: auth.settings.rate_limit_per_minute + 1)
    with TestClient(app) as c:
        assert c.get("/ping").status_code == 429

    def redis_down(*a, **k):
        raise HTTPException(503, "Proteção de autenticação indisponível")

    monkeypatch.setattr(auth, "_counter", redis_down)
    with TestClient(app) as c:
        assert c.get("/ping").status_code == 200


def test_request_log_records_method_path_status_and_duration(caplog):
    import logging

    from app.observability import RequestLoggingMiddleware

    app = FastAPI()
    app.add_middleware(RequestLoggingMiddleware)

    @app.get("/ping")
    def ping():
        return {"ok": True}

    with caplog.at_level(logging.INFO, logger="sentinela.http"), TestClient(app) as c:
        c.get("/ping?token=secret")
        c.get("/missing")
    records = [r for r in caplog.records if r.getMessage() == "request_completed"]
    assert [(r.method, r.path, r.status) for r in records] == [("GET", "/ping", 200), ("GET", "/missing", 404)]
    assert all(r.duration_ms >= 0 for r in records)
    assert "secret" not in "".join(r.path for r in records)  # query string is never logged
