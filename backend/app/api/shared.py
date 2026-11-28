"""Public view of a shared statement. No login: the link itself is the credential."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.sessions import hit_rate_limit
from ..models import Account, StatementShare
from ..schemas import StatementOut
from ..services import audit, statements

router = APIRouter(prefix="/api/v1/shared", tags=["shared"])


@router.get("/statements/{token}", response_model=StatementOut)
def shared_statement(request: Request, token: str = Path(pattern=r"^[A-Za-z0-9_-]{16,64}$"),
                     format: Literal["json", "csv"] = "json", db: Session = Depends(get_db)):
    ip = audit.client_ip(request) or "unknown"
    if hit_rate_limit(request.app.state.redis, f"shared:ip:{ip}", 60, 60):
        raise HTTPException(429, "too_many_requests", headers={"Retry-After": "60"})
    now = datetime.now(timezone.utc)
    s = db.scalar(select(StatementShare).where(StatementShare.token == token).with_for_update())
    if s is None or s.revoked_at is not None or s.expires_at <= now:
        audit.record(request, "statement.share_invalid", severity="low", detail={"reason": "unknown" if s is None else "revoked_or_expired"})
        raise HTTPException(404, "not_found")
    account = db.get(Account, s.account_id)
    st = statements.build(db, account, s.month)
    if st is None:
        raise HTTPException(404, "not_found")
    s.view_count += 1
    s.last_viewed_at = now
    db.commit()
    audit.record(request, "statement.share_viewed", account_id=account.id, detail={"month": s.month})
    # The recipient sees the account number masked; they don't need it in full.
    st.account_number = "****" + st.account_number[-4:]
    if format == "csv":
        return Response(statements.to_csv(st), media_type="text/csv; charset=utf-8", headers={
            "Content-Disposition": f'attachment; filename="statement-{s.month}.csv"', "X-Content-Type-Options": "nosniff"})
    return st
