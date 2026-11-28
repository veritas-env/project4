"""A09 Logging and alerting: security events are recorded, alerts fire, the log is append-only."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from tests.conftest import alerts, events, make_client


def _login(app, email, pw):
    return make_client(app).post("/api/v1/auth/login", json={"email": email, "password": pw})


def test_login_success_and_failure_are_logged(app, world):
    _login(app, world.bob.email, "Wrong-password-123")
    assert events(app, "auth.login_failed") and events(app, "auth.login_succeeded")


def test_access_denials_are_logged(app, world):
    world.mallory.client.get(f"/api/v1/accounts/{world.alice_current}")
    assert events(app, "authz.denied")[-1].actor_user_id == world.mallory.id


def test_csrf_rejection_is_logged(app, world):
    c = make_client(app)
    c.cookies = world.alice.client.cookies
    c.patch(f"/api/v1/accounts/{world.alice_current}", json={"name": "x"})
    assert events(app, "csrf.rejected")


def test_lockout_raises_alert(app, world, settings):
    for _ in range(settings.login_max_failures):
        _login(app, world.vera.email, "Wrong-password-123")
    assert len(alerts(app, "account.locked")) == 1


def test_statement_sharing_is_logged(app, world):
    assert events(app, "statement.shared")
    make_client(app).get("/api/v1/shared/statements/" + world.share_url.rsplit("/", 1)[1])
    assert events(app, "statement.share_viewed")


def test_authz_denied_burst_alerts(app, world, settings):
    for _ in range(settings.alert_authz_denied_threshold):
        world.mallory.client.get(f"/api/v1/accounts/{world.alice_current}")
    assert len(alerts(app, "authz.denied.burst")) == 1


@pytest.mark.parametrize("sql", ["UPDATE security_events SET type = 'x'", "DELETE FROM security_events"])
def test_security_events_are_append_only(app, world, sql):
    with app.state.engine.connect() as conn:
        with pytest.raises(Exception, match="append-only"):
            conn.execute(text(sql))
