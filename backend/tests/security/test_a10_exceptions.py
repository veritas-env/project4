"""A10 Exceptional conditions: generic errors, full rollback, fail closed."""

from __future__ import annotations

import fakeredis
import pytest
from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.main import create_app
from app.models import Account
from tests.conftest import make_client


@pytest.fixture
def faulty_app(settings):
    app = create_app(settings, fakeredis.FakeRedis())

    @app.get("/api/test/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    @app.post("/api/test/half-write")
    def half_write(db: Session = Depends(get_db)):
        a = db.scalar(select(Account))
        a.name = "should not persist"
        db.flush()
        raise RuntimeError("fails after a write")

    yield app
    app.state.engine.dispose()


def test_unhandled_error_is_generic(faulty_app):
    r = make_client(faulty_app, raise_errors=False).get("/api/test/boom")
    assert r.status_code == 500 and r.json()["error"] == "internal_error" and "secret" not in r.text


def test_failed_request_rolls_back(faulty_app, world):
    make_client(faulty_app, raise_errors=False).post("/api/test/half-write")
    with faulty_app.state.sessionmaker() as s:
        assert "should not persist" not in s.scalars(select(Account.name)).all()


def test_redis_outage_fails_closed(app, world):
    class Down:
        def __getattr__(self, _):
            def fail(*a, **k):
                raise ConnectionError("redis down")
            return fail

    app.state.session_store.r = Down()
    c = make_client(app, raise_errors=False)
    c.cookies = world.alice.client.cookies
    assert c.get("/api/v1/accounts").status_code == 500


def test_malformed_json_is_a_clean_error(app, world):
    r = world.alice.client.patch(f"/api/v1/accounts/{world.alice_current}", content=b'{"name": ', headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and r.json()["error"] == "validation_error"
