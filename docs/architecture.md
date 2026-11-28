# Architecture

See the trust-boundary diagram in `security-model.md` §1.

- **Frontend**: Next.js App Router. Pages: accounts list, account detail (transactions,
  statements, share management), spending insights, a public shared-statement view
  (`/s/<token>`, no login), sign-in, and the platform-admin alerts page.
- **Backend**: FastAPI app factory (`app.main:create_app`). Routers: `auth`, `accounts`
  (transactions, statements, CSV export, statement shares), `insights`, `shared` (the public
  statement endpoint), `admin` (security events, alerts).
- **Data model**: `users` → `accounts` → `transactions`; `statement_shares` (expiring links
  to one monthly statement); `security_events` (append-only) and `alerts`.
- **Ownership**: every account, transaction and statement query is scoped to the signed-in
  customer (`api/deps.py`, `own_account`). Platform admins see security events and alerts
  only.
- **Statements**: built on demand from an account's transactions for one calendar month
  (`services/statements.py`), exported as CSV, or shared through a link that expires and can
  be revoked. The shared view (`/api/v1/shared/statements/{token}`) needs no session.
- **Demo data**: `python -m app.cli seed-demo` (see `app/demo_data.py`).
