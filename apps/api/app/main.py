import ipaddress

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from prometheus_client import make_asgi_app
from redis import Redis
from sqlalchemy import text
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.auth import request_rate_limit
from app.auth import router as auth_router
from app.config import settings
from app.db import SessionLocal
from app.observability import RequestLoggingMiddleware, configure_logging
from app.routes.collection import router as collection_router
from app.routes.core import router as core_router
from app.routes.intelligence import router as intelligence_router
from app.routes.kali import router as kali_router


def _is_trusted_proxy(host: str) -> bool:
    """Return True only when the direct TCP peer is loopback or RFC-1918/ULA.
    Caddy runs on the same host or on the same Docker network; public peers are
    never trusted reverse proxies in this deployment."""
    try:
        addr = ipaddress.ip_address(host)
        return addr.is_loopback or addr.is_private
    except ValueError:
        return False


def _client_from_forwarded(header: str) -> str:
    """Pick the client address from X-Forwarded-For without trusting what the client wrote.

    Each trusted proxy appends the address it received the request from, so the entries
    on the right are the ones our own infrastructure added. Walk right-to-left skipping
    internal hops (Caddy, Next) and take the first public address; anything further left
    may have been forged by the client. If every hop is internal, use the leftmost one.
    """
    addresses = []
    for entry in header.split(","):
        try:
            addresses.append(str(ipaddress.ip_address(entry.strip())))
        except ValueError:
            continue
    for address in reversed(addresses):
        if not _is_trusted_proxy(address):
            return address
    return addresses[0] if addresses else ""


class _RealIPMiddleware(BaseHTTPMiddleware):
    """Populate request.client from X-Forwarded-For only when the direct TCP peer is a
    trusted reverse proxy (loopback or RFC-1918/ULA); see _client_from_forwarded for how
    the address is chosen. Without this guard an attacker could spoof any IP to bypass
    rate limiting."""

    async def dispatch(self, request: Request, call_next):  # type: ignore[override]
        peer = request.client.host if request.client else ""
        if peer and _is_trusted_proxy(peer):
            real_ip = _client_from_forwarded(request.headers.get("X-Forwarded-For", ""))
            if real_ip:
                request.scope["client"] = (real_ip, 0)
        return await call_next(request)


configure_logging()
_RATE_LIMIT = [Depends(request_rate_limit)]
_is_production = settings.environment == "production"
app = FastAPI(
    title="Sentinela API",
    version="0.1.0",
    description="Coleta de fontes públicas autorizadas com proveniência auditável",
    docs_url=None if _is_production else "/docs",
    redoc_url=None if _is_production else "/redoc",
    openapi_url=None if _is_production else "/openapi.json",
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
app.add_middleware(_RealIPMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)
app.include_router(auth_router, prefix="/api/v1", dependencies=_RATE_LIMIT)
app.include_router(core_router, prefix="/api/v1", dependencies=_RATE_LIMIT)
app.include_router(kali_router, prefix="/api/v1", dependencies=_RATE_LIMIT)
app.include_router(collection_router, prefix="/api/v1", dependencies=_RATE_LIMIT)
app.include_router(intelligence_router, prefix="/api/v1", dependencies=_RATE_LIMIT)
if settings.metrics_enabled:
    # /metrics/prometheus is blocked at the Caddy edge for external traffic.
    # Guard it here too so direct access to the API port (e.g. during development
    # or if Caddy is bypassed) requires the peer to be a trusted internal host.
    metrics_app = make_asgi_app()

    async def _metrics_guard(scope, receive, send):  # type: ignore[no-untyped-def]
        if scope["type"] == "http":
            client = scope.get("client")
            peer = client[0] if client else ""
            if not _is_trusted_proxy(peer):
                response = JSONResponse({"detail": "Not found"}, status_code=404)
                await response(scope, receive, send)
                return
        await metrics_app(scope, receive, send)

    app.mount("/metrics/prometheus", _metrics_guard)


@app.get("/", include_in_schema=False)
def root():
    return {"name": "Sentinela", "docs": "/docs", "status": "ok"}


@app.get("/live", include_in_schema=False)
def live():
    return {"status": "ok"}


@app.get("/ready", include_in_schema=False)
def ready():
    """Return readiness only when the database and Redis are reachable."""
    checks: dict[str, str] = {}
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
    try:
        redis_client = Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
        try:
            redis_client.ping()
        finally:
            redis_client.close()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "error"
    if any(value != "ok" for value in checks.values()):
        return JSONResponse({"status": "not_ready", "checks": checks}, status_code=503)
    return {"status": "ready", "checks": checks}
