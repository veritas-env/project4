"""Shared fixtures.

Database: APP_TEST_DATABASE_URL if set (CI uses a Postgres service), otherwise a
throwaway local cluster (tests/pgtemp.py). Redis: fakeredis.

`world` seeds customers alice, bob, vera and mallory (each with a current account and
£2,000 from a salary payment), alice also has a savings account, and alice has shared this month's current-account statement.
root is the platform admin.
"""

from __future__ import annotations

import os
import secrets
import uuid
from dataclasses import dataclass, field

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from tests.pgtemp import TempPostgres

TABLES = ["alerts", "security_events", "statement_shares", "transactions", "accounts", "users"]


@pytest.fixture(scope="session")
def pg_url():
    url = os.environ.get("APP_TEST_DATABASE_URL")
    pg = None
    if not url:
        pg = TempPostgres()
        url = pg.start()
    from alembic import command
    from alembic.config import Config

    here = os.path.dirname(__file__)
    cfg = Config(os.path.join(here, "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(here, "..", "migrations"))
    cfg.attributes["url"] = url
    command.upgrade(cfg, "head")
    yield url
    if pg:
        pg.stop()


@pytest.fixture
def settings(pg_url, tmp_path):
    from app.core.config import Settings

    return Settings(env="test", database_url=pg_url, secret_key=secrets.token_urlsafe(48),
                    upload_dir=str(tmp_path / "uploads"), max_upload_bytes=64 * 1024)


@pytest.fixture
def app(settings):
    engine = create_engine(settings.database_url)
    with engine.begin() as c:
        c.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
    engine.dispose()
    from app.main import create_app

    application = create_app(settings, fakeredis.FakeRedis())
    yield application
    application.state.engine.dispose()


def make_client(app, raise_errors: bool = True) -> TestClient:
    return TestClient(app, base_url="https://testserver", raise_server_exceptions=raise_errors)


@dataclass
class Actor:
    name: str
    email: str
    password: str
    id: uuid.UUID
    client: TestClient | None = None
    csrf: str = ""

    def login(self, app) -> "Actor":
        self.client = make_client(app)
        r = self.client.post("/api/v1/auth/login", json={"email": self.email, "password": self.password})
        assert r.status_code == 200, r.text
        self.csrf = r.json()["csrf_token"]
        self.client.headers["X-CSRF-Token"] = self.csrf
        return self


@dataclass
class World:
    actors: dict[str, Actor] = field(default_factory=dict)
    ids: dict[str, uuid.UUID] = field(default_factory=dict)
    numbers: dict[str, str] = field(default_factory=dict)
    share_url: str = ""

    def __getattr__(self, name: str):
        d = self.__dict__
        if name in d.get("actors", {}):
            return d["actors"][name]
        if name in d.get("ids", {}):
            return d["ids"][name]
        raise AttributeError(name)


def new_password() -> str:
    return "Lab-" + secrets.token_urlsafe(18)


@pytest.fixture
def world(app) -> World:
    from datetime import datetime, timezone

    from app.core.security import hash_password
    from app.models import Account, Transaction, User

    maker = app.state.sessionmaker
    w = World()
    with maker() as s:
        for i, name in enumerate(["alice", "bob", "vera", "mallory", "root"]):
            pw = new_password()
            u = User(email=f"{name}@lab.test", display_name=f"{name.title()} Tester", password_hash=hash_password(pw),
                     is_platform_admin=(name == "root"), customer_number=f"C{1000 + i}")
            s.add(u)
            s.flush()
            w.actors[name] = Actor(name, u.email, pw, u.id)
            if name == "root":
                continue
            kinds = [("current", "Everyday")] + ([("savings", "Rainy Day")] if name == "alice" else [])
            for j, (kind, label) in enumerate(kinds):
                number = f"{40190000 + i * 10 + j}"
                a = Account(owner_id=u.id, kind=kind, name=label, sort_code="40-19-07", account_number=number,
                            balance_cents=0, overdraft_limit_cents=50_000 if kind == "current" else 0)
                s.add(a)
                s.flush()
                if kind == "current":
                    a.balance_cents = 200_000
                    s.add(Transaction(account_id=a.id, amount_cents=200_000, balance_after_cents=200_000, kind="salary",
                                      description="Salary", counterparty="Acme Ltd", category="income",
                                      posted_at=datetime.now(timezone.utc)))
                w.ids[f"{name}_{kind}"] = a.id
                w.numbers[f"{name}_{kind}"] = number
        s.commit()
    for a in w.actors.values():
        a.login(app)
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    w.ids["month"] = month  # type: ignore[assignment]
    r = w.alice.client.post(f"/api/v1/accounts/{w.alice_current}/statements/{month}/share", json={"recipient": "Accountant"})
    assert r.status_code == 201, r.text
    w.ids["alice_share"] = uuid.UUID(r.json()["id"])
    w.share_url = r.json()["url"]
    return w


def events(app, type_: str | None = None) -> list:
    from sqlalchemy import select

    from app.models import SecurityEvent

    with app.state.sessionmaker() as s:
        stmt = select(SecurityEvent).order_by(SecurityEvent.id)
        if type_:
            stmt = stmt.where(SecurityEvent.type == type_)
        return list(s.scalars(stmt))


def alerts(app, rule: str | None = None) -> list:
    from sqlalchemy import select

    from app.models import Alert

    with app.state.sessionmaker() as s:
        stmt = select(Alert).order_by(Alert.id)
        if rule:
            stmt = stmt.where(Alert.rule == rule)
        return list(s.scalars(stmt))
