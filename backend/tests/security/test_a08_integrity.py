"""A08 Integrity: clients can't set server-owned fields."""

from __future__ import annotations

import pytest

from tests.conftest import make_client


@pytest.mark.parametrize("extra", [{"balance_cents": 1}, {"owner_id": "00000000-0000-0000-0000-000000000000"}, {"status": "open"}])
def test_account_update_rejects_server_owned_fields(app, world, extra):
    assert world.alice.client.patch(f"/api/v1/accounts/{world.alice_current}", json={"name": "x", **extra}).status_code == 422


def test_share_rejects_unknown_fields(app, world):
    url = f"/api/v1/accounts/{world.alice_current}/statements/{world.month}/share"
    assert world.alice.client.post(url, json={"token": "chosen"}).status_code == 422


def test_login_rejects_extra_fields(app, world):
    r = make_client(app).post("/api/v1/auth/login", json={"email": world.bob.email, "password": world.bob.password, "is_platform_admin": True})
    assert r.status_code == 422
