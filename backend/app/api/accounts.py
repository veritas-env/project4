"""Accounts, transactions, statements and statement sharing."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..models import Account, StatementShare, Transaction, User
from ..schemas import (
    MONTH,
    AccountOut,
    AccountRename,
    CategoryIn,
    ShareIn,
    ShareOut,
    StatementMonth,
    StatementOut,
    TransactionOut,
)
from ..services import audit, statements
from .deps import current_user, own_account

router = APIRouter(prefix="/api/v1/accounts", tags=["accounts"])

MonthParam = Path(pattern=MONTH)


def account_out(a: Account) -> AccountOut:
    return AccountOut(id=a.id, kind=a.kind, name=a.name, sort_code=a.sort_code, account_number=a.account_number,
                      balance_cents=a.balance_cents, available_cents=a.balance_cents + a.overdraft_limit_cents,
                      overdraft_limit_cents=a.overdraft_limit_cents, interest_rate_bp=a.interest_rate_bp, status=a.status,
                      opened_at=a.opened_at)


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("", response_model=list[AccountOut])
def my_accounts(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[AccountOut]:
    rows = db.scalars(select(Account).where(Account.owner_id == user.id, Account.status != "closed").order_by(Account.kind, Account.opened_at))
    return [account_out(a) for a in rows]


@router.get("/{account_id}", response_model=AccountOut)
def get_account(account_id: uuid.UUID, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> AccountOut:
    return account_out(own_account(db, request, user, account_id))


@router.patch("/{account_id}", response_model=AccountOut)
def rename_account(account_id: uuid.UUID, body: AccountRename, request: Request, user: User = Depends(current_user),
                   db: Session = Depends(get_db)) -> AccountOut:
    a = own_account(db, request, user, account_id, lock=True)
    a.name = body.name
    db.commit()
    return account_out(a)


@router.get("/{account_id}/transactions", response_model=list[TransactionOut])
def transactions(
    account_id: uuid.UUID,
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    q: str | None = Query(default=None, max_length=60),
    direction: Literal["in", "out"] | None = None,
    category: str | None = Query(default=None, pattern=r"^[a-z_]{2,16}$"),
    since: date | None = None,
    until: date | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    before_id: int | None = Query(default=None, ge=1),
) -> list[TransactionOut]:
    a = own_account(db, request, user, account_id)
    stmt = select(Transaction).where(Transaction.account_id == a.id)
    if q:
        like = f"%{_escape_like(q)}%"
        stmt = stmt.where(Transaction.description.ilike(like, escape="\\") | Transaction.counterparty.ilike(like, escape="\\"))
    if direction == "in":
        stmt = stmt.where(Transaction.amount_cents > 0)
    elif direction == "out":
        stmt = stmt.where(Transaction.amount_cents < 0)
    if category:
        stmt = stmt.where(Transaction.category == category)
    if since:
        stmt = stmt.where(Transaction.posted_at >= datetime.combine(since, datetime.min.time(), timezone.utc))
    if until:
        stmt = stmt.where(Transaction.posted_at < datetime.combine(until + timedelta(days=1), datetime.min.time(), timezone.utc))
    if before_id:
        stmt = stmt.where(Transaction.id < before_id)
    return [statements.tx_out(t) for t in db.scalars(stmt.order_by(Transaction.posted_at.desc(), Transaction.id.desc()).limit(limit))]


@router.put("/{account_id}/transactions/{transaction_id}/category", response_model=TransactionOut)
def recategorise(account_id: uuid.UUID, transaction_id: int, body: CategoryIn, request: Request,
                 user: User = Depends(current_user), db: Session = Depends(get_db)) -> TransactionOut:
    a = own_account(db, request, user, account_id)
    t = db.scalar(select(Transaction).where(Transaction.account_id == a.id, Transaction.id == transaction_id).with_for_update())
    if t is None:
        raise HTTPException(404, "not_found")
    t.category = body.category
    db.commit()
    return statements.tx_out(t)


# --- statements -------------------------------------------------------------------

@router.get("/{account_id}/statements", response_model=list[StatementMonth])
def statement_months(account_id: uuid.UUID, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[StatementMonth]:
    a = own_account(db, request, user, account_id)
    now = datetime.now(timezone.utc)
    shared = {s.month for s in db.scalars(select(StatementShare).where(
        StatementShare.account_id == a.id, StatementShare.revoked_at.is_(None), StatementShare.expires_at > now))}
    return [StatementMonth(month=m, transactions=n, shared=m in shared) for m, n in statements.available_months(db, a)]


@router.get("/{account_id}/statements/{month}", response_model=StatementOut)
def statement(account_id: uuid.UUID, request: Request, month: str = MonthParam, user: User = Depends(current_user),
              db: Session = Depends(get_db)) -> StatementOut:
    st = statements.build(db, own_account(db, request, user, account_id), month)
    if st is None:
        raise HTTPException(404, "not_found")
    return st


@router.get("/{account_id}/statements/{month}/csv")
def statement_csv(account_id: uuid.UUID, request: Request, month: str = MonthParam, user: User = Depends(current_user),
                  db: Session = Depends(get_db)) -> Response:
    a = own_account(db, request, user, account_id)
    st = statements.build(db, a, month)
    if st is None:
        raise HTTPException(404, "not_found")
    return Response(statements.to_csv(st), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="statement-{a.account_number[-4:]}-{month}.csv"', "X-Content-Type-Options": "nosniff"})


def _share_out(s: StatementShare) -> ShareOut:
    now = datetime.now(timezone.utc)
    return ShareOut(id=s.id, month=s.month, recipient=s.recipient, url=f"/s/{s.token}", created_at=s.created_at,
                    expires_at=s.expires_at, revoked=s.revoked_at is not None or s.expires_at <= now,
                    view_count=s.view_count, last_viewed_at=s.last_viewed_at)


@router.post("/{account_id}/statements/{month}/share", response_model=ShareOut, status_code=201)
def share_statement(account_id: uuid.UUID, body: ShareIn, request: Request, month: str = MonthParam,
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> ShareOut:
    a = own_account(db, request, user, account_id)
    if statements.build(db, a, month) is None:
        raise HTTPException(404, "not_found")
    now = datetime.now(timezone.utc)
    token = statements.share_token(a, month)
    s = db.scalar(select(StatementShare).where(StatementShare.token == token).with_for_update())
    if s is None:
        s = StatementShare(account_id=a.id, month=month, token=token, created_by=user.id, recipient=body.recipient,
                           expires_at=now + timedelta(days=body.days))
        db.add(s)
    else:  # re-sharing re-activates the existing link
        s.revoked_at = None
        s.recipient = body.recipient or s.recipient
        s.expires_at = now + timedelta(days=body.days)
    db.commit()
    db.refresh(s)
    audit.record(request, "statement.shared", actor=user.id, account_id=a.id, detail={"month": month, "days": body.days})
    return _share_out(s)


@router.get("/{account_id}/shares", response_model=list[ShareOut])
def list_shares(account_id: uuid.UUID, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[ShareOut]:
    a = own_account(db, request, user, account_id)
    return [_share_out(s) for s in db.scalars(select(StatementShare).where(StatementShare.account_id == a.id).order_by(StatementShare.created_at.desc()))]


@router.delete("/{account_id}/shares/{share_id}", status_code=204)
def revoke_share(account_id: uuid.UUID, share_id: uuid.UUID, request: Request, user: User = Depends(current_user),
                 db: Session = Depends(get_db)) -> Response:
    a = own_account(db, request, user, account_id)
    s = db.scalar(select(StatementShare).where(StatementShare.account_id == a.id, StatementShare.id == share_id).with_for_update())
    if s is None:
        raise HTTPException(404, "not_found")
    s.revoked_at = datetime.now(timezone.utc)
    db.commit()
    audit.record(request, "statement.share_revoked", actor=user.id, account_id=a.id, detail={"month": s.month})
    return Response(status_code=204)
