"""Spending insights across the customer's accounts."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..models import Account, Transaction, User
from ..schemas import MONTH, CategoryTotal, InsightsOut
from ..services.statements import month_bounds, tx_out
from .deps import current_user

router = APIRouter(prefix="/api/v1/insights", tags=["insights"])


@router.get("", response_model=InsightsOut)
def insights(user: User = Depends(current_user), db: Session = Depends(get_db),
             month: str | None = Query(default=None, pattern=MONTH)) -> InsightsOut:
    month = month or datetime.now(timezone.utc).strftime("%Y-%m")
    start, end = month_bounds(month)
    ids = select(Account.id).where(Account.owner_id == user.id)
    in_month = (Transaction.account_id.in_(ids), Transaction.posted_at >= start, Transaction.posted_at < end)
    # Moves between the customer's own accounts aren't income or spending.
    external = Transaction.category.not_in(("savings",))
    money_in = db.scalar(select(func.coalesce(func.sum(Transaction.amount_cents), 0)).where(*in_month, external, Transaction.amount_cents > 0))
    money_out = db.scalar(select(func.coalesce(func.sum(-Transaction.amount_cents), 0)).where(*in_month, external, Transaction.amount_cents < 0))
    rows = db.execute(select(Transaction.category, func.sum(-Transaction.amount_cents), func.count())
                      .where(*in_month, external, Transaction.amount_cents < 0).group_by(Transaction.category)
                      .order_by(func.sum(-Transaction.amount_cents).desc())).all()
    largest = db.scalars(select(Transaction).where(*in_month, external, Transaction.amount_cents < 0)
                         .order_by(Transaction.amount_cents).limit(5))
    return InsightsOut(month=month, money_in_cents=int(money_in), money_out_cents=int(money_out),
                       by_category=[CategoryTotal(category=c, spent_cents=int(s), transactions=n) for c, s, n in rows],
                       largest=[tx_out(t) for t in largest])
