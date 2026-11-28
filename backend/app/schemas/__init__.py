"""Request and response bodies. Every input is length- and format-bounded and
unknown fields are rejected. Money is integer pence."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,189}\.[A-Za-z]{2,24}$")
SORT_CODE = r"^[0-9]{2}-[0-9]{2}-[0-9]{2}$"
ACCOUNT_NUMBER = r"^[0-9]{8}$"
REFERENCE = r"^[A-Za-z0-9 .&/-]{0,18}$"
MONTH = r"^[0-9]{4}-(0[1-9]|1[0-2])$"
Category = Literal["groceries", "eating_out", "transport", "bills", "housing", "shopping", "entertainment",
                   "health", "travel", "income", "transfers", "savings", "other"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def normalize_email(v: str) -> str:
    v = v.strip().lower()
    if len(v) > 254 or not _EMAIL_RE.match(v):
        raise ValueError("invalid email address")
    return v


# --- auth -----------------------------------------------------------------------

class LoginIn(StrictModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return normalize_email(v)


class PasswordChangeIn(StrictModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    is_platform_admin: bool


class SessionOut(BaseModel):
    user: UserOut
    csrf_token: str


# --- accounts, transactions, statements --------------------------------------------

class AccountOut(BaseModel):
    id: uuid.UUID
    kind: str
    name: str
    sort_code: str
    account_number: str
    balance_cents: int
    available_cents: int
    overdraft_limit_cents: int
    interest_rate_bp: int
    status: str
    opened_at: datetime


class AccountRename(StrictModel):
    name: str = Field(min_length=1, max_length=60)


class TransactionOut(BaseModel):
    id: int
    posted_at: datetime
    amount_cents: int
    balance_after_cents: int
    kind: str
    description: str
    counterparty: str | None
    category: str


class CategoryIn(StrictModel):
    category: Category


class StatementMonth(BaseModel):
    month: str
    transactions: int
    shared: bool


class StatementOut(BaseModel):
    holder: str
    account_name: str
    sort_code: str
    account_number: str
    month: str
    opening_balance_cents: int
    closing_balance_cents: int
    money_in_cents: int
    money_out_cents: int
    transactions: list[TransactionOut]


class ShareIn(StrictModel):
    recipient: str = Field(default="", max_length=120)
    days: int = Field(default=30, ge=1, le=90)


class ShareOut(BaseModel):
    id: uuid.UUID
    month: str
    recipient: str
    url: str
    created_at: datetime
    expires_at: datetime
    revoked: bool
    view_count: int
    last_viewed_at: datetime | None


# --- insights ---------------------------------------------------------------------

class CategoryTotal(BaseModel):
    category: str
    spent_cents: int
    transactions: int


class InsightsOut(BaseModel):
    month: str
    money_in_cents: int
    money_out_cents: int
    by_category: list[CategoryTotal]
    largest: list[TransactionOut]


# --- platform admin -------------------------------------------------------------

class EventOut(BaseModel):
    id: int
    at: datetime
    type: str
    severity: str
    actor_user_id: uuid.UUID | None
    account_id: uuid.UUID | None
    ip: str | None
    request_id: str | None
    detail: dict


class AlertOut(BaseModel):
    id: int
    at: datetime
    rule: str
    severity: str
    summary: str
    event_id: int | None
    status: str
