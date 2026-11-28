"""A05 Injection: search is parameterised, filters are typed, CSV can't carry formulas."""

from __future__ import annotations

import pytest

SQLI = ["' OR '1'='1", "'; DROP TABLE transactions; --", "%' AND pg_sleep(3) IS NULL AND '%'='", "%", "_"]


@pytest.mark.parametrize("payload", SQLI)
def test_transaction_search_is_parameterised(app, world, payload):
    r = world.alice.client.get(f"/api/v1/accounts/{world.alice_current}/transactions", params={"q": payload})
    assert r.status_code == 200 and r.json() == []


@pytest.mark.parametrize("param,value", [("direction", "in' OR 1=1--"), ("category", "bills'--"), ("since", "2026-01-01' OR 1=1")])
def test_filters_are_typed(app, world, param, value):
    assert world.alice.client.get(f"/api/v1/accounts/{world.alice_current}/transactions", params={param: value}).status_code == 422


@pytest.mark.parametrize("month", ["2026-1", "2026-00", "2026-13"])
def test_month_format_enforced(app, world, month):
    assert world.alice.client.get(f"/api/v1/accounts/{world.alice_current}/statements/{month}").status_code == 422


def test_statement_csv_neutralises_formula_text(app, world):
    from app.models import Account, Transaction
    with app.state.sessionmaker() as s:
        a = s.get(Account, world.alice_current)
        a.balance_cents -= 500
        s.add(Transaction(account_id=a.id, amount_cents=-500, balance_after_cents=a.balance_cents, kind="card",
                          description="=1+1", counterparty="Shop", category="shopping"))
        s.commit()
    r = world.alice.client.get(f"/api/v1/accounts/{world.alice_current}/statements/{world.month}/csv")
    assert r.status_code == 200 and "'=1+1" in r.text and "-5.00" in r.text
