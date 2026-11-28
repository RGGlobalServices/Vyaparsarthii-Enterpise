# Architecture

## Stack
| Layer | Technology |
|---|---|
| Web | Next.js 14 (App Router), TypeScript, Tailwind CSS, pnpm workspace |
| API | FastAPI, Pydantic v2, SQLAlchemy 2.0 async, asyncpg |
| Database | PostgreSQL 15+, Alembic migrations 0001-0005 |

## Layout
`apps/api` API, `apps/web` web app and typed API client (`lib/api`), `packages/` shared types and
translations, `scripts/` deployment.

## Request flow
`routes -> service -> repository -> database`. Routes are thin. Repositories never commit.
A service commits once per write request, so each request is one transaction
(exception: a wrong OTP guess is committed so attempt limits cannot be rolled back).

## Tenancy and auth
- Phone + OTP login, JWT access and refresh tokens. Logout bumps `users.token_version`.
- `X-Shop-ID` selects the shop and is accepted only if the signed-in user owns it.
- Repositories extend `core.tenant.TenantRepository`; every query is filtered by `shop_id`, and every
  client-supplied foreign id is re-loaded through a shop-scoped query.

## Money and stock
- Money is `NUMERIC(12,2)` / `Decimal`; quantities are `NUMERIC(12,3)`. The API returns both as strings.
- Balances and stock change only through atomic, guarded `UPDATE` statements; state changes
  (cancel, mark paid) lock the row first.
- Batch-tracked products sell first-expiry-first (`expiry_date ASC NULLS FIRST`), skipping expired
  batches. A sale spanning batches stores one bill item per batch, so cancelling restores exact batches.
- Prices are GST inclusive: `taxable = amount / (1 + rate/100)`, tax split into CGST + SGST.
  Bill totals are rounded to the rupee, with the difference in `round_off`.
- The cashbook is an append-only ledger of physical cash; corrections are reversing entries.
  The bank module is a separate, manually entered ledger.
- Business dates are Indian Standard Time.

## Payroll
26 working days per month. Leave and holiday are paid days. Hourly pay uses check-in/check-out of
present days. Advances are recovered oldest first when a salary is marked paid; unrecovered amounts
carry forward, and net salary is never negative.

## Reports
Computed by queries; migration 0005 adds supporting indexes (no database views).

## Known limits
- **No SMS provider is wired in.** Outside development `send-otp` returns 503 until one is added
  in the auth module.
- Intra-state GST only: no IGST.
- Refresh tokens are stateless: a rotated-out token stays valid until expiry or logout.
- No per-IP rate limiting; add it at the reverse proxy before exposing OTP endpoints.
- One owner per shop; staff records do not grant logins or role-based permissions.
- The web app is a shell plus the typed API client; there are no business screens yet.
