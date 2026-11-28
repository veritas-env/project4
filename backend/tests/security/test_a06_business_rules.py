"""A06 Insecure Design: statement sharing rules."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from app.models import StatementShare
from tests.conftest import make_client


def shared(app, url):
    return make_client(app).get("/api/v1/shared/statements/" + url.rsplit("/", 1)[1])


def test_shared_link_works_without_login_and_masks_number(app, world):
    r = shared(app, world.share_url)
    assert r.status_code == 200 and r.json()["account_number"].startswith("****")


def test_revoked_link_stops_working(app, world):
    world.alice.client.delete(f"/api/v1/accounts/{world.alice_current}/shares/{world.alice_share}")
    assert shared(app, world.share_url).status_code == 404


def test_expired_link_stops_working(app, world):
    with app.state.sessionmaker() as s:
        s.execute(update(StatementShare).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        s.commit()
    assert shared(app, world.share_url).status_code == 404


def test_share_duration_is_bounded(app, world):
    url = f"/api/v1/accounts/{world.alice_current}/statements/{world.month}/share"
    assert world.alice.client.post(url, json={"days": 365}).status_code == 422


def test_no_statement_for_empty_month(app, world):
    assert world.alice.client.get(f"/api/v1/accounts/{world.alice_current}/statements/2001-01").status_code == 404


def test_page_size_is_capped(app, world):
    assert world.alice.client.get(f"/api/v1/accounts/{world.alice_current}/transactions", params={"limit": 10_000}).status_code == 422
