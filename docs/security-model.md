# Security model

FinTrust's security controls. Each row names the code that implements the control and the
test suite that proves it. Business rules and threats are in section 3.

## 1. Trust boundaries

```
Browser ──HTTPS──▶ VPS TLS gateway ──▶ app Nginx ──▶ frontend (Next.js)
                                                └──▶ backend (FastAPI) ──▶ Postgres, Redis
```

- Only the app's Nginx publishes a port, on 127.0.0.1, for the gateway.
- Frontend, backend, Postgres and Redis are on internal Docker networks with no internet route.
- The backend trusts `X-Forwarded-For` only from the app's own Nginx (fixed address).
- The running app connects to Postgres as `app_rw` (data only, no DDL). Migrations run
  as `app_owner` in a one-shot container.

## 2. Controls by OWASP Top 10:2025 category

| Cat | Control | Where | Proven by |
|---|---|---|---|
| A01 | Every route requires a session except sign-in and the public shared-statement view; accounts, transactions and statements are loaded only for the signed-in owner (`own_account`); others get 404; CSRF token on all writes; JSON-only bodies; no redirects | `api/deps.py`, every router | `test_a01_access_control.py` (routes enumerated from OpenAPI) |
| A02 | Production refuses weak secrets and default DB credentials; API docs off in production; no CORS; security headers in Nginx; no version banners; generic JSON errors; hardened containers (read-only, no capabilities, no egress) | `core/config.py`, `main.py`, `deployment/` | `test_a02_configuration.py`, `security/acceptance/check_deployment.py` |
| A03 | Python deps hash-locked; npm lockfile with sha512 integrity and exact versions; base images and actions pinned by digest/SHA; pip-audit, npm audit, Trivy gate CI; SBOM per build | `backend/requirements*.lock`, `frontend/package-lock.json`, `deployment/`, `.github/workflows/ci.yml` | `test_a03_supply_chain.py`, CI |
| A04 | argon2id passwords; tokens from `secrets.token_urlsafe`; session ids stored only as SHA-256 digests; HMAC-SHA256 for any signed value with purpose and expiry; TLS 1.2+ at the gateway; no custom crypto | `core/security.py`, `core/sessions.py` | `test_a04_cryptography.py` |
| A05 | Bound parameters only; transaction search uses parameterised `ILIKE` with escaped wildcards; filters are typed and format-checked; React escaping, no raw HTML; CSV export neutralises formula-injection; validation errors don't echo input | `api/accounts.py`, `services/statements.py`, `core/errors.py`, frontend | `test_a05_injection.py` |
| A06 | Limits on page size and field length; money is integer pence with overdraft bounds enforced by DB check; statement shares expire and can be revoked; share endpoint rate-limited per IP | `api/accounts.py`, `api/shared.py`, `schemas/`, models | `test_a06_business_rules.py` |
| A07 | Server-side sessions; new token every sign-in; logout and password change revoke server-side; idle 30 min / absolute 8 h; per-account lockout; per-IP rate limit (app and Nginx); generic errors; constant-time unknown-user path; password policy | `api/auth.py`, `core/sessions.py` | `test_a07_authentication.py` |
| A08 | The server owns balances, timestamps and running totals; request models reject unknown fields (no mass assignment); no deserialisation of user data; JSON only | `api/accounts.py`, `schemas/` | `test_a08_integrity.py` |
| A09 | Security events for sign-in, sign-out, denials, CSRF, lockout, password changes, statement shares and shared-link views; written in their own transaction; append-only (trigger + grants); immediate and threshold alert rules; admin alert view | `services/audit.py`, migration 0001 | `test_a09_logging_alerting.py` |
| A10 | One transaction per request with rollback on any error; generic 500 with request ID; fail closed when Redis is down; DB constraints surface as errors, never as success | `core/db.py`, `core/errors.py` | `test_a10_exceptions.py` |

## 3. FinTrust threat model

| Asset | Threat (STRIDE) | Abuse case | Control | Test |
|---|---|---|---|---|
| Account data | Information disclosure | A customer reads another customer's accounts, transactions or statements | Everything is loaded scoped to the signed-in owner; others get 404 | `test_a01` (route enumeration) |
| Transactions | Tampering | A customer edits balances or amounts through the API | Only the category of a transaction can be changed; balances, amounts and timestamps are server-owned and reject unknown fields | `test_a08` |
| Transaction search | Injection | SQLi / wildcard abuse through the search box or filters | Bound parameters only; `ILIKE` wildcards escaped; filters typed and format-checked | `test_a05` |
| Statement CSV | Injection | A crafted description runs as a formula when the CSV is opened in a spreadsheet | Leading `= + - @` and control chars are neutralised on export | `test_a05` |
| Statement shares | Information disclosure | A shared link stays usable forever or after the customer revokes it | Shares expire, can be revoked, and the public endpoint is rate-limited per IP | `test_a06` |
| Sessions / credentials | Spoofing | Session fixation, logout or password-change replay, credential stuffing | New session each sign-in; destroyed on logout and password change; lockout and rate limits; argon2id | `test_a07` |
| Money | Tampering | A transaction pushes an account past its overdraft limit | A database check constraint enforces `balance >= -overdraft_limit` | `test_a06`, `test_a10` |
