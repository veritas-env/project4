"""A01 Broken Access Control: every route is covered, customers only ever see their own
accounts and statement shares, and CSRF is enforced. Routes are enumerated from
the OpenAPI schema, so a new route without a proper access rule fails automatically."""

from __future__ import annotations

import re
import uuid

import pytest

from tests.conftest import make_client

PUBLIC = {("POST", "/api/v1/auth/login"), ("GET", "/api/v1/shared/statements/{token}")}
PLATFORM_ADMIN_PREFIX = "/api/v1/admin/"
BODIES = {
    ("PATCH", "/api/v1/accounts/{account_id}"): {"json": {"name": "Renamed"}},
    ("PUT", "/api/v1/accounts/{account_id}/transactions/{transaction_id}/category"): {"json": {"category": "bills"}},
    ("POST", "/api/v1/accounts/{account_id}/statements/{month}/share"): {"json": {"recipient": "x"}},
    ("POST", "/api/v1/auth/password"): {"json": {"current_password": "x", "new_password": "y"}},
}


def operations(app) -> list[tuple[str, str]]:
    ops = []
    for path, item in app.openapi()["paths"].items():
        for method in item:
            if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                ops.append((method.upper(), path))
    return sorted(ops)


def first_tx(app, account_id) -> int:
    from sqlalchemy import select

    from app.models import Transaction
    with app.state.sessionmaker() as s:
        return s.scalar(select(Transaction.id).where(Transaction.account_id == account_id).limit(1))


def fill(path: str, w, app, owner: str = "alice") -> str:
    values = {
        "account_id": w.ids[f"{owner}_current"],
        "transaction_id": first_tx(app, w.ids[f"{owner}_current"]),
        "month": w.ids["month"],
        "share_id": w.ids["alice_share"],
        "token": w.share_url.rsplit("/", 1)[1],
        "alert_id": 1,
    }

    def sub(m: re.Match) -> str:
        name = m.group(1)
        if name not in values:
            pytest.fail(f"route parameter {{{name}}} has no test value; add it to fill() in {__file__}")
        return str(values[name])

    return re.sub(r"{(\w+)}", sub, path)


def call(client, method, path, template, w):
    body = BODIES.get((method, template), {})
    return client.request(method, path, **body)


def test_route_table_is_known(app):
    assert len(operations(app)) >= 15


def test_every_non_public_route_requires_authentication(app, world):
    anon = make_client(app)
    for method, path in operations(app):
        if (method, path) in PUBLIC:
            continue
        r = call(anon, method, fill(path, world, app), path, world)
        assert r.status_code == 401, f"{method} {path} -> {r.status_code}"


def test_other_customers_get_404_on_every_owned_resource(app, world):
    """Mallory tries every route with alice's account and share IDs."""
    for method, path in operations(app):
        if (method, path) in PUBLIC or path.startswith(PLATFORM_ADMIN_PREFIX) or "{" not in path:
            continue
        r = call(world.mallory.client, method, fill(path, world, app), path, world)
        assert r.status_code == 404, f"{method} {path} as another customer -> {r.status_code}"


def test_lists_only_show_own_records(app, world):
    m = world.mallory.client
    assert {a["id"] for a in m.get("/api/v1/accounts").json()} == {str(world.mallory_current)}
    assert m.get(f"/api/v1/accounts/{world.alice_current}/shares").status_code == 404


def test_transaction_ids_cannot_cross_accounts(app, world):
    bob_tx = first_tx(app, world.bob_current)
    r = world.alice.client.put(f"/api/v1/accounts/{world.alice_current}/transactions/{bob_tx}/category", json={"category": "bills"})
    assert r.status_code == 404


def test_platform_admin_routes_are_hidden_from_customers(app, world):
    for method, path in operations(app):
        if not path.startswith(PLATFORM_ADMIN_PREFIX):
            continue
        for who in ("alice", "mallory"):
            r = call(getattr(world, who).client, method, fill(path, world, app), path, world)
            assert r.status_code == 404, f"{who} {method} {path} -> {r.status_code}"
    assert world.root.client.get("/api/v1/admin/alerts").status_code == 200


def test_csrf_header_required_on_writes(app, world):
    c = make_client(app)
    c.cookies = world.alice.client.cookies
    url = f"/api/v1/accounts/{world.alice_current}"
    assert c.patch(url, json={"name": "A"}).status_code == 403
    assert c.patch(url, json={"name": "A"}, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert c.patch(url, json={"name": "A"}, headers={"X-CSRF-Token": world.alice.csrf}).status_code == 200


def test_csrf_token_of_another_session_is_rejected(app, world):
    c = make_client(app)
    c.cookies = world.alice.client.cookies
    r = c.patch(f"/api/v1/accounts/{world.alice_current}", json={"name": "B"}, headers={"X-CSRF-Token": world.bob.csrf})
    assert r.status_code == 403


@pytest.mark.parametrize("ctype", ["application/x-www-form-urlencoded", "text/plain", "multipart/form-data; boundary=x"])
def test_cross_site_form_content_types_are_refused(app, world, ctype):
    r = world.alice.client.patch(f"/api/v1/accounts/{world.alice_current}", content=b"name=x", headers={"Content-Type": ctype})
    assert r.status_code == 415


def test_no_cors(app, world):
    r = world.alice.client.get("/api/v1/accounts", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_unknown_ids_and_bad_input(app, world):
    c = world.alice.client
    assert c.get(f"/api/v1/accounts/{uuid.uuid4()}").status_code == 404
    assert c.get("/api/v1/accounts/1%20OR%201=1").status_code == 422
    assert c.get(f"/api/v1/accounts/{world.alice_current}/statements/2026-13").status_code == 422


def test_no_route_redirects(app, world):
    for method, path in operations(app):
        if method != "GET":
            continue
        r = world.alice.client.get(fill(path, world, app), follow_redirects=False)
        assert not 300 <= r.status_code < 400, path
