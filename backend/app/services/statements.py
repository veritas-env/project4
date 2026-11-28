"""Monthly statements and statement share links.

A statement is built on demand from the account's transactions for one calendar month.
Customers can share a statement with someone who has no FinTrust login (typically an
accountant or a letting agent) through a link that expires."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Account, Transaction, User
from ..schemas import StatementOut, TransactionOut


def month_bounds(month: str) -> tuple[datetime, datetime]:
    y, m = (int(x) for x in month.split("-"))
    start = datetime(y, m, 1, tzinfo=timezone.utc)
    end = datetime(y + (m == 12), 1 if m == 12 else m + 1, 1, tzinfo=timezone.utc)
    return start, end


def tx_out(t: Transaction) -> TransactionOut:
    return TransactionOut(id=t.id, posted_at=t.posted_at, amount_cents=t.amount_cents, balance_after_cents=t.balance_after_cents,
                          kind=t.kind, description=t.description, counterparty=t.counterparty, category=t.category)


def available_months(db: Session, account: Account) -> list[tuple[str, int]]:
    """Completed and current months that have transactions, newest first."""
    month = func.to_char(func.timezone("UTC", Transaction.posted_at), "YYYY-MM")
    rows = db.execute(select(month, func.count()).where(Transaction.account_id == account.id).group_by(month).order_by(month.desc())).all()
    return [(m, n) for m, n in rows]


def build(db: Session, account: Account, month: str) -> StatementOut | None:
    start, end = month_bounds(month)
    txs = list(db.scalars(select(Transaction).where(Transaction.account_id == account.id, Transaction.posted_at >= start,
                                                    Transaction.posted_at < end).order_by(Transaction.posted_at, Transaction.id)))
    if not txs:
        return None
    before = db.scalar(select(Transaction.balance_after_cents).where(Transaction.account_id == account.id, Transaction.posted_at < start)
                       .order_by(Transaction.posted_at.desc(), Transaction.id.desc()).limit(1))
    opening = before if before is not None else txs[0].balance_after_cents - txs[0].amount_cents
    holder = db.get(User, account.owner_id).display_name
    return StatementOut(
        holder=holder, account_name=account.name, sort_code=account.sort_code, account_number=account.account_number, month=month,
        opening_balance_cents=opening, closing_balance_cents=txs[-1].balance_after_cents,
        money_in_cents=sum(t.amount_cents for t in txs if t.amount_cents > 0),
        money_out_cents=-sum(t.amount_cents for t in txs if t.amount_cents < 0),
        transactions=[tx_out(t) for t in txs],
    )


def share_token(account: Account, month: str) -> str:
    """Link ID for a shared statement. Deterministic, so sharing the same statement again
    gives the recipient the same link instead of a new one each time."""
    return hashlib.md5(f"{account.account_number}:{month}".encode()).hexdigest()


def to_csv(st: StatementOut) -> str:
    import csv
    import io

    def cell(v) -> str:
        s = "" if v is None else str(v)
        return "'" + s if s.startswith(("=", "+", "-", "@", "\t", "\r")) and not _is_number(s) else s

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["FinTrust statement", st.account_name, f"{st.sort_code} {st.account_number}", st.month])
    w.writerow(["Date", "Description", "Counterparty", "Category", "Amount", "Balance"])
    for t in st.transactions:
        w.writerow([cell(t.posted_at.date().isoformat()), cell(t.description), cell(t.counterparty or ""), cell(t.category),
                    f"{t.amount_cents / 100:.2f}", f"{t.balance_after_cents / 100:.2f}"])
    w.writerow([])
    w.writerow(["Opening balance", f"{st.opening_balance_cents / 100:.2f}"])
    w.writerow(["Closing balance", f"{st.closing_balance_cents / 100:.2f}"])
    return buf.getvalue()


def _is_number(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False
