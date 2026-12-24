"""Shared pagination and serialisation helpers used by all route modules."""

from typing import Any

from sqlalchemy import func, over, select
from sqlalchemy.orm import Session

_NEVER_EXPOSE = frozenset({"password_hash", "token_hash", "csrf_token"})


def dump(x: Any) -> dict[str, Any]:
    return {c.name: getattr(x, c.name) for c in x.__table__.columns if c.name not in _NEVER_EXPOSE}


def page_window(db: Session, q: Any, skip: int = 0, limit: int = 50) -> dict[str, Any]:
    """Offset pagination using a window function to avoid a second COUNT round-trip.

    Falls back to an explicit COUNT when skip is beyond the total rows so callers
    always receive the real total rather than 0.
    """
    limit = min(max(limit, 1), 200)
    skip = max(skip, 0)
    count_col = over(func.count()).label("_total")
    rows = db.execute(q.add_columns(count_col).offset(skip).limit(limit)).all()
    if rows:
        total = rows[0][-1]
    else:
        total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    return {"items": [dump(row[0]) for row in rows], "total": total}


def page_simple(db: Session, statement: Any, model: Any, limit: int, offset: int) -> dict[str, Any]:
    """Offset pagination with an explicit COUNT — used by collection routes whose
    queries are ordered by a column that varies per model."""
    limit = min(max(limit, 1), 200)
    offset = max(offset, 0)
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    records = db.scalars(statement.order_by(model.created_at.desc()).limit(limit).offset(offset)).all()
    return {"items": [dump(item) for item in records], "total": total}
