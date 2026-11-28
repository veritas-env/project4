# FinTrust

Personal banking: current and savings accounts, transactions with search, monthly
statements (CSV export and expiring share links for an accountant), and spending insights.
Per-customer ownership — every account query is scoped to the signed-in customer. Money is
integer pence. Runs on synthetic data only.

| Layer | Technology |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic |
| Data | PostgreSQL 16, Redis 7 |
| Deploy | Docker Compose behind Nginx and the lab TLS gateway |

## Who can do what

Customers see and manage only their own accounts; there are no shared tenants or roles
between customers. A separate **platform admin** can read the security events and alerts
only (never customer account data).

## Run the tests

```
cd backend
../.venv/Scripts/python.exe -m pytest -q
```

## Run with Docker

```
cp .env.example .env      # fill in every secret
make build up
docker compose -f deployment/compose.yaml --env-file .env run --rm backend \
    python -m app.cli seed-demo --passwords-out /data/demo-passwords.json
```

The demo data contains a handful of customers, each with one or two accounts and a few
months of transactions. Account passwords are generated at seed time and written only to the
file given by `--passwords-out`.

## Documentation

- [docs/architecture.md](docs/architecture.md)
- [docs/security-model.md](docs/security-model.md)
- [docs/test-plan.md](docs/test-plan.md)
- [docs/operations.md](docs/operations.md)
