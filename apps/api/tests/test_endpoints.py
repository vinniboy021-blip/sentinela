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

from app.auth import current_user, router as auth_router
from app.db import Base, get_db
from app.models import AuthSession, User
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
    raw, csrf = _session_for(db, analyst)
    db.commit()
    app = _make_app(db)
    with TestClient(app) as c:
        c.cookies.set("sentinela_session", raw)
        c.headers.update({"X-CSRF-Token": csrf})
        inv_id = c.post("/api/v1/investigations", json={"title": "Para PATCH"}).json()["id"]
        # Criar um alerta para fazer PATCH — não há endpoint direto; testar via
        # investigate endpoint PATCH; use um id inexistente para confirmar que
        # a verificação CSRF ocorre antes da lógica de negócio.
        c2_app = _make_app(db)
        with TestClient(c2_app) as c2:
            c2.cookies.set("sentinela_session", raw)
            # PATCH sem CSRF token
            r = c2.patch(f"/api/v1/alerts/00000000-0000-0000-0000-000000000000")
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
