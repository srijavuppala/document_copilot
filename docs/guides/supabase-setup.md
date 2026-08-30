# Supabase setup

We use Supabase for **Postgres** (users, chats, source documents, chunks, embeddings, and citations) and **Auth** (email sign-in only). You need one hosted Supabase project before wiring up `backend/` and `frontend/`.

## 1. Create an account

1. Go to [supabase.com](https://supabase.com) and sign up (GitHub or email).
2. Confirm your email if prompted.
3. You land in the [dashboard](https://supabase.com/dashboard). The free tier is enough for local development.

## 2. Create a project

1. Open [New project](https://supabase.com/dashboard/new).
2. Pick your organization (a personal org is created automatically on first signup).
3. Set a **project name** (e.g. `Driftwood`), since Supabase may use this name in auth/invite emails.
4. Choose a **database password** — save it somewhere safe; you need it for direct DB access and `supabase link`.
5. Pick a **region** close to you.
6. Click **Create new project** and wait until status is healthy (~1–2 minutes).

## 3. Collect credentials

You need these values in backend and frontend env config (exact variable names will live in each service's settings module once the app is built).

| Value | Where to find it | Used by |
| ----- | ---------------- | ------- |
| **Project URL** | Dashboard → **Project Settings** → **API** → Project URL | Frontend + backend |
| **anon (public) key** | Same page → `anon` `public` key | Frontend (browser-safe) |
| **service_role (secret) key** | Same page → `service_role` `secret` key | Backend only — never expose to the browser |
| **Project ref** | Dashboard URL `supabase.com/dashboard/project/<ref>` or `supabase projects list` | CLI commands |
| **Direct database connection string** | Dashboard → **Project Settings** → **Database** → Connection string | Alembic migrations and backend DB access |
| **Database password** | What you set at project creation | Direct Postgres connection |
| **Backend JWT verification mode** | Project decision: Supabase Auth user endpoint | Backend auth dependency |
| **Auth user endpoint** | Derived from Project URL: `<SUPABASE_URL>/auth/v1/user` | Backend token verification |

From the CLI you can also print API keys:

```bash
supabase projects api-keys --project-ref <your-project-ref>
```

Keep `service_role` out of git, client bundles, and frontend env files.

### Backend auth/JWT settings

For Phase 0B, the backend verifies the browser's Supabase access token by
calling Supabase Auth, not by locally validating JWT signatures.

Captured backend auth settings:

- Verification mode: Supabase Auth user endpoint.
- Required backend env vars: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY`.
- Derived verification endpoint: `<SUPABASE_URL>/auth/v1/user`.
- Request credential: `Authorization: Bearer <supabase-access-token>`.
- User identity source: verified Supabase user `id` and `email`.
- Local JWT secret: not required for this phase.
- JWKS URL: not required for this phase; if local verification is added later, derive it from `<SUPABASE_URL>/auth/v1/.well-known/jwks.json` for projects using asymmetric signing keys.

Do not add `SUPABASE_JWT_SECRET` to local env files for the current
implementation. Local JWT verification is intentionally deferred until request
volume or latency makes the extra complexity worthwhile.

## 4. Auth settings (email only)

This app uses email auth only — no Google/SSO.

1. Dashboard → **Authentication** → **Providers**.
2. Leave **Email** enabled.
3. Keep password-based sign-in enabled for the Email provider.
4. Disable **Allow new users to sign up** so accounts are invite/admin-created only.
5. Keep **Confirm email** enabled if you invite users by email. If you create test users manually with confirmed emails, they can sign in immediately with their temporary password.
6. Dashboard → **Authentication** → **URL Configuration**.
7. Set **Site URL** to `http://localhost:5173`.
8. Add `http://localhost:5173` to **Redirect URLs**.

### Auth email branding

If auth or invite emails say `Document Copilot`, update the Supabase project/auth
branding to `Driftwood`:

1. Dashboard → **Project Settings** → **General**.
2. Rename the project to `Driftwood` if the current project name appears in emails.
3. Dashboard → **Authentication** → **Email Templates**.
4. Replace any visible `Document Copilot` copy with `Driftwood`.

### Creating users

The easiest invite-only path is the Dashboard:

1. Dashboard → **Authentication** → **Users**.
2. Click **Add user**.
3. Choose **Send invitation**.
4. Enter the analyst's email address.
5. Send the invite.

The invite email lets the analyst finish account setup. Supabase will redirect them back to the configured Site URL after confirmation. For local testing, you can also create a user directly in the Dashboard with an email and temporary password, then mark the email confirmed if Supabase offers that option.

If you later want this automated, create users from a trusted backend or CLI with Supabase Auth Admin APIs using the service-role key. Never call admin user creation from the frontend.

## 5. Database schema management

Document Copilot uses Alembic from the Python backend to manage database schema. Do not create production tables manually in the Supabase dashboard.

Alembic migrations create and update:

- the `vector` extension for `pgvector`
- source document and chunk tables
- embedding columns
- generated full-text search columns
- HNSW and GIN indexes
- chat and citation tables
- row-level security policies

Use the direct/session database connection string for Alembic. Do not use the transaction pooler connection string for migrations.

From `backend/`:

```bash
uv run alembic upgrade head
```

See [Backend setup](backend-setup.md) for the Alembic workflow.

## Next steps

- [Backend setup](backend-setup.md) — Python service + Supabase client
- [Frontend setup](frontend-setup.md) — React app + `@supabase/supabase-js`
