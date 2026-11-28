"""Synthetic demo data for FinTrust: a handful of customers, each with one or two
accounts and a few months of transactions. Everything is invented; money is integer
pence. Used by `python -m app.cli seed-demo`."""

from __future__ import annotations

import random
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .core.security import hash_password
from .models import Account, Transaction, User

DOMAIN = "fintrust.lab"

# (local-part, display name, [account kinds])
CUSTOMERS = [
    ("scanner-c1", "Jordan Avery", ["current", "savings"]),
    ("scanner-c2", "Riley Chen", ["current"]),
    ("priya.raman", "Priya Raman", ["current", "savings"]),
    ("marcus.webb", "Marcus Webb", ["current"]),
]

# (description, counterparty, category, min_pence, max_pence) — all outgoing
SPEND = [
    ("Card purchase", "Tesco Stores", "groceries", 1200, 8500),
    ("Card purchase", "Sainsbury's", "groceries", 1500, 9000),
    ("Card purchase", "Pret A Manger", "eating_out", 450, 2200),
    ("Card purchase", "TfL Travel", "transport", 250, 1600),
    ("Card purchase", "Amazon UK", "shopping", 800, 12000),
    ("Direct debit", "Octopus Energy", "bills", 4500, 11000),
    ("Direct debit", "Vodafone", "bills", 1500, 3500),
    ("Card purchase", "Netflix", "entertainment", 999, 1799),
    ("Card purchase", "Boots", "health", 500, 4000),
    ("Card purchase", "Shell", "transport", 3000, 8000),
]


def _month_str(dt: datetime) -> str:
    return dt.strftime("%Y-%m")


def seed_demo(s: Session, upload_dir=None, seed: int = 2026) -> dict[str, str]:
    if s.scalar(select(User.id).where(User.is_platform_admin.is_(False)).limit(1)) is not None:
        raise RuntimeError("database already has customers; reset it first")
    rnd = random.Random(seed)
    now = datetime.now(timezone.utc)
    passwords: dict[str, str] = {}

    def user(local, name, admin=False, number=None):
        pw = "Lab-" + secrets.token_urlsafe(18)
        u = User(email=f"{local}@{DOMAIN}", display_name=name, password_hash=hash_password(pw),
                 is_platform_admin=admin, customer_number=number)
        s.add(u)
        s.flush()
        passwords[u.email] = pw
        return u

    user("platform-admin", "Platform Administrator", admin=True, number=None)

    acct_seq = 0
    for ci, (local, name, kinds) in enumerate(CUSTOMERS):
        u = user(local, name, number=f"C{1000 + ci}")
        for kind in kinds:
            number = f"{40190000 + acct_seq:08d}"
            acct_seq += 1
            a = Account(owner_id=u.id, kind=kind, name="Everyday" if kind == "current" else "Savings",
                        sort_code="40-19-07", account_number=number, balance_cents=0,
                        overdraft_limit_cents=50_000 if kind == "current" else 0,
                        interest_rate_bp=0 if kind == "current" else 320,
                        opened_at=now - timedelta(days=420))
            s.add(a)
            s.flush()

            # Collect three months of entries (two completed + the current month to date),
            # then post them in chronological order so running balances are consistent.
            entries: list[tuple[datetime, int, str, str, str | None, str]] = []
            cursor = (now.replace(day=1) - timedelta(days=62)).replace(day=1)
            while cursor <= now:
                mdays = ((cursor.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day
                if kind == "current":
                    pay = rnd.randint(220_000, 320_000)
                    entries.append((cursor.replace(day=min(2, mdays)) + timedelta(hours=9), pay, "salary", "Salary", "Acme Ltd", "income"))
                    n_spend = rnd.randint(10, 18)
                else:
                    moved = rnd.randint(10_000, 40_000)
                    entries.append((cursor.replace(day=min(3, mdays)) + timedelta(hours=10), moved, "transfer_in", "Transfer from current", "Everyday", "transfers"))
                    n_spend = rnd.randint(1, 3)
                for _ in range(n_spend):
                    desc, cp, cat, lo, hi = rnd.choice(SPEND)
                    posted = cursor.replace(day=rnd.randint(2, mdays)) + timedelta(hours=rnd.randint(7, 22), minutes=rnd.randint(0, 59))
                    entries.append((posted, -rnd.randint(lo, hi), "direct_debit" if desc.startswith("Direct") else "card", desc, cp, cat))
                cursor = (cursor.replace(day=28) + timedelta(days=7)).replace(day=1)

            balance = rnd.randint(50_000, 150_000)  # opening balance before the seeded months
            for posted, amt, kind_, desc, cp, cat in sorted(entries, key=lambda e: e[0]):
                if posted > now or balance + amt < -a.overdraft_limit_cents:
                    continue
                balance += amt
                s.add(Transaction(account_id=a.id, amount_cents=amt, balance_after_cents=balance, kind=kind_,
                                  description=desc, counterparty=cp, category=cat, posted_at=posted))
            a.balance_cents = balance
    s.commit()
    return passwords
