# VyaparSarthii Enterprise

Retail ERP for kirana, medical, shoes, clothes, electric, electronics, liquor, hardware and furniture shops.
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), including **Known limits** before any real use.

## Local development
Needs Python 3.11+, Node 22+, pnpm 10 and PostgreSQL 15+.

1. `pnpm install` and `pip install -r apps/api/requirements.txt`
2. Copy `.env.example` to `apps/api/.env` and `NEXT_PUBLIC_API_URL` to `apps/web/.env.local`
3. In `apps/api`: `alembic upgrade head`, then `uvicorn main:app --reload --port 8000`
4. In `apps/web`: `pnpm dev`

Or run `docker compose up --build` (local development only).

## Tests
Tests **wipe** the target database, so its name must contain `test`.

    cd apps/api
    pip install -r requirements-dev.txt
    TEST_DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:5432/vs_test pytest -q
