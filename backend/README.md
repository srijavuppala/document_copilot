# Backend

FastAPI service for Document Copilot.

## Setup

```bash
cd backend
uv sync
```

Create `backend/.env` from `.env.example`. `DATABASE_URL` must be the direct Supabase database URL:

```text
postgresql://postgres:<password>@db.<project-ref>.supabase.co:5432/postgres
```

Do not use the Supabase pooler URL for migrations.

Backend auth verifies Supabase access tokens through Supabase Auth's user
endpoint, derived from `SUPABASE_URL` as
`<SUPABASE_URL>/auth/v1/user`. The current backend does not need a local
`SUPABASE_JWT_SECRET`; keep token verification behind `app/auth/dependencies.py`.

## Run The API

```bash
cd backend
uv run uvicorn app.main:app --reload
```

Health check:

```bash
curl http://127.0.0.1:8000/health
```

Expected response:

```json
{"status":"ok"}
```

## Daily Commands

```bash
uv run pytest
uv run ruff check .
uv run ruff format .
```

## Migrations

Prepare or inspect migrations:

```bash
uv run alembic heads
uv run alembic upgrade head --sql
```

Apply migrations to Supabase:

```bash
uv run alembic upgrade head
```

Only run the apply command when you are ready to change the database.

## App Structure

- `app/main.py` - FastAPI app and routes.
- `app/config.py` - environment settings. Import `settings` from here.
- `app/database/models/` - SQLAlchemy models.
- `app/assistant/` - the grounded-answer agent, its typed outputs, and citation resolution.
- `app/retrieval/` - hybrid (vector + FTS) filing search over the ingested corpus.
- `app/grounding/` - validates that a model's citations quote a retrieved chunk verbatim.
- `tests/` - backend tests.

Avoid reading environment variables directly in app code. Use `from app.config import settings`.
