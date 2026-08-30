# Document Copilot - Implementation Checklist

Checklist version of [build-plan.md](build-plan.md). The target system is described in [architecture.md](architecture.md), and product requirements live in [client-brief.md](client-brief.md).

Build order is risk-first:

- Phase 0A proves frontend auth: env validation, Supabase browser client, sign-in, protected routes, and token-aware API calls.
- Phase 0B proves backend auth: Supabase token verification, protected API dependencies, and clean 401 behavior.
- Phase 0C completes the next setup pass: app scaffolds, CORS, migrations, browser-to-API streaming, and local verification.
- Phases 1-3 solve the hard backend problems from the CLI: ingestion, retrieval, and grounded answers.
- Phases 4-6 connect the real assistant to the UI, ship it, and measure pilot success.

Rule of thumb: if it can be tested from the CLI, build and measure it from the CLI first.

---

## Phase 0 - Auth & Next Setup

Goal: sign in with a Driftwood email, send a message, and see a hardcoded assistant reply stream into the browser.

Done when:

- [x] Email login works.
- [x] `POST /chat/stream` rejects missing tokens with 401.
- [x] A hardcoded response streams token-by-token through the installed AI SDK version.
- [x] Backend tests, frontend typecheck, and frontend lint are green.

### Phase 0A - Frontend Auth

Goal: the browser owns sign-in state and can call protected API endpoints without leaking auth details through components.

Done when:

- [x] Frontend env validation is centralized.
- [x] The browser Supabase client uses only the anon key.
- [x] Email sign-in works.
- [x] Protected routes redirect unauthenticated users.
- [x] API helpers inject bearer tokens outside component code.

#### Frontend Env & Client

- [x] Create `src/lib/env.ts`.
  - [x] Validate `VITE_API_BASE_URL`.
  - [x] Validate `VITE_SUPABASE_URL`.
  - [x] Validate `VITE_SUPABASE_ANON_KEY`.
  - [x] Keep `import.meta.env` access contained here.
- [x] Create `src/lib/supabase.ts`.
  - [x] Browser Supabase client.
  - [x] Use anon key only.
- [x] Fill local frontend env file.
  - [x] `frontend/.env` from `frontend/.env.example`.
  - [x] Confirm real frontend env files are gitignored.

#### Frontend Auth Flow

- [x] Build auth screens.
  - [x] Email sign-in page.
  - [x] Protected routes.
  - [x] Tokens stay inside auth/API helpers, not component props.
- [x] Create `src/lib/http.ts`.
  - [x] Base API URL.
  - [x] JSON request/response handling.
  - [x] Bearer-token injection.
  - [x] Request timeout.
  - [x] Typed `ApiError`.
  - [x] `isNetworkError` helper for CORS/network issues vs HTTP responses.
- [x] Create `src/lib/api.ts`.
  - [x] Product-level API calls only.
  - [x] Keep components away from raw fetch logic.

#### Frontend Auth Verification

- [x] Sign in with email.
- [x] Confirm the UI displays auth failure cleanly.
- [x] Run `pnpm tsc --noEmit`.
- [x] Run `pnpm lint`.

### Phase 0B - Backend Auth

Goal: every protected API path verifies a Supabase access token before chat, retrieval, or database work starts.

Done when:

- [x] Supabase auth/JWT settings are captured for backend configuration.
- [x] Backend env validation is centralized.
- [x] Backend-only Supabase service-role access is isolated.
- [x] `get_current_user` verifies bearer tokens.
- [x] `POST /chat/stream` rejects missing tokens with 401.

#### Backend Env & Supabase

- [x] Fill local backend env file.
  - [x] `backend/.env` from `backend/.env.example`.
  - [x] Confirm real backend env files are gitignored.
- [x] Create `app/config.py`.
  - [x] Use `pydantic-settings`.
  - [x] Fail fast on missing required env vars.
  - [x] Make this the only source of env access.
  - [x] Do not use `os.getenv` or `load_dotenv` elsewhere.
- [x] Create `app/database/supabase.py`.
  - [x] Backend-only service-role client.
  - [x] Request-scoped user client from Supabase access token.
  - [x] Disable session persistence and token refresh for server clients.
- [x] Create the Supabase project using [supabase-setup.md](guides/supabase-setup.md).
  - [x] Save Supabase project URL.
  - [x] Save anon key.
  - [x] Save service-role key.
  - [x] Save direct database URL.
  - [x] Save auth/JWT settings needed by the backend.
    - [x] Backend verification mode: Supabase Auth user endpoint.
    - [x] Derived endpoint: `<SUPABASE_URL>/auth/v1/user`.
    - [x] Request credential: `Authorization: Bearer <supabase-access-token>`.
    - [x] Local JWT secret is not needed until local JWT verification is added.
  - [x] Keep every secret out of git.
    - [x] Root `.gitignore` excludes `.env` and `.env.*` files.
    - [x] `backend/.env` and `frontend/.env` are ignored.
    - [x] Only `.env.example` files are tracked.
    - [x] Secret scan found placeholders and config names only, not real secret values.

#### Backend Auth Boundary

- [x] Create `app/auth/dependencies.py`.
  - [x] Read `Authorization: Bearer <token>`.
  - [x] Verify the token against Supabase Auth user endpoint.
  - [x] Expose `get_current_user`.
  - [x] Return 401 before any chat/retrieval work.
- [x] Protect `POST /chat/stream`.
  - [x] Require auth.
  - [x] Ignore retrieval and LLMs for this phase.
  - [x] Stream a hardcoded reply in AI SDK-compatible message-part format.

#### Backend Auth Verification

- [x] Send a request without a token and confirm 401.
- [x] Run `uv run pytest -m "not integration"`.

### Phase 0C - Next Setup & Walking Skeleton

Goal: finish the local scaffolding needed for the next real backend phases, with a working browser-to-API streaming loop.

Done when:

- [x] Backend and frontend apps run locally.
- [x] FastAPI exposes health and CORS.
- [x] Alembic is initialized against the validated database URL.
- [x] One database round trip is proven.
- [x] The first chat route streams a hardcoded assistant reply in the browser.

#### Repo & Environment

- [x] Fix backend packaging in `backend/pyproject.toml`.
  - [x] Add `[build-system]` with `hatchling`.
  - [x] Add `[tool.hatch.build.targets.wheel] packages = ["app"]`.
  - [x] Confirm `from app...` imports work as claimed in [backend-setup.md](guides/backend-setup.md).
  - [x] Add `retrieval` and `evals` to `[tool.hatch.build.targets.wheel] packages`.
  - [x] Declare first-party packages for import sorting so `uv run ruff check .` is clean.
  - [ ] Add `assistant` and `grounding` to the wheel packages when Phase 3 lands.
- [x] Verify database connection string.
  - [x] `DATABASE_URL` must use the direct Supabase host: `db.<ref>.supabase.co`.
  - [x] Do not use the pooler for Alembic migrations.

#### Backend Scaffold

- [x] Install backend dependencies.
  - [x] Runtime: `fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `httpx`, `structlog`.
  - [x] AI/data: `openai`, `supabase`, `pydantic-ai`, `sqlalchemy`, `alembic`, `psycopg[binary]`, `pgvector`.
  - [x] Dev: `pytest`, `ruff`.
- [x] Create `app/main.py`.
  - [x] FastAPI app instance.
  - [x] CORS from `ALLOWED_ORIGINS`.
  - [x] `GET /health`.
- [x] Initialize Alembic.
  - [x] Run `uv run alembic init alembic`.
  - [x] Wire `alembic/env.py` to the validated SQLAlchemy database URL.
  - [x] Wire Alembic to the app SQLAlchemy metadata.
- [x] Prove one database round trip.
  - [x] Use the real initial schema instead of adding a throwaway model.
  - [x] Insert a temporary `users` row through SQLAlchemy.
  - [x] Select the same row back from Supabase.
  - [x] Roll back the transaction so no probe data remains.
- [x] Confirm generated tables exist in Supabase.
  - [x] `alembic_version` is at revision `0001`.
  - [x] `users`.
  - [x] `source_documents`.
  - [x] `document_chunks`.
  - [x] `chat_threads`.
  - [x] `chat_messages`.
  - [x] `message_citations`.

#### Frontend Scaffold

- [x] Create the Vite app.
  - [x] `pnpm create vite . --template react-ts`.
  - [x] Add `react-router-dom`.
  - [x] Add `@supabase/supabase-js`.
  - [x] Add Tailwind.
  - [x] Run `shadcn init`.
- [x] Build the first chat route.
  - [x] Use AI SDK `useChat`.
  - [x] Use `DefaultChatTransport`.
  - [x] Point transport at `${apiBaseUrl}/chat/stream`.
  - [x] Verify the streaming wire format against the installed AI SDK package.

### Phase 0 Verification

- [x] Sign in with email, send a message, and watch the hardcoded reply stream.
- [x] Send a request without a token and confirm 401.
- [x] Confirm the UI displays auth failure cleanly.
- [x] Run `uv run pytest -m "not integration"`.
- [x] Run `pnpm tsc --noEmit`.
- [x] Run `pnpm lint`.

Verified browser flow on `http://localhost:5173` against the local backend on
`http://127.0.0.1:8000`. `http://127.0.0.1:5173` is not currently in
`ALLOWED_ORIGINS`, so use `localhost` for the frontend unless CORS is expanded.

---

## Phase 1 - Backend Scaffold & Database

Goal: store 25 filings in Postgres as retrievable, citable chunks.

Done when:

- [x] All 25 filings are ingested.
- [x] Every chunk has ticker, fiscal year, section, and either page number or honest section-only fallback.
- [x] Re-running ingestion is idempotent.
- [x] Random spot checks prove citation text exists in the EDGAR source.

### SQLAlchemy Models

- [x] Create `app/database/models/`.
  - [x] `users`.
  - [x] `chat_threads`.
  - [x] `chat_messages`.
  - [x] `message_citations`.
  - [x] `source_documents`.
  - [x] `document_chunks`.
- [x] Model `source_documents`.
  - [x] Ticker.
  - [x] Company.
  - [x] Filing type.
  - [x] Filing date.
  - [x] Fiscal year.
  - [x] Accession number.
  - [x] EDGAR source URL.
  - [x] Normalized Markdown.
  - [x] Content hash.
- [x] Model `document_chunks`.
  - [x] Document id.
  - [x] Chunk index.
  - [x] Chunk text.
  - [x] `vector(1536)` embedding.
  - [x] Generated `tsvector`.
  - [x] Token count.
  - [x] Metadata JSON: ticker, company, filing type, filing date, fiscal year, accession, page, section, source offsets.

### First Real Migration

- [x] Generate the migration.
- [x] Manually add operations Alembic cannot infer.
  - [x] `create extension if not exists vector`.
  - [x] `vector(1536)` embedding column.
  - [x] Generated `tsvector` column.
  - [x] HNSW index on embedding.
  - [x] GIN index on generated `tsvector`.
  - [x] GIN index on metadata JSON.
- [x] Review the generated migration line by line before applying it.
- [x] Apply migration to Supabase through the direct database connection.
  - [x] Confirm `alembic_version` is at revision `0001`.
  - [x] Confirm generated tables appear in Supabase.

### Filing Parser

- [x] Create the `ingest/` package.
- [x] Export downloaded HTML filings to Markdown with Docling.
  - [x] Add `data/convert_downloads_to_markdown.py`.
  - [x] Mirror `data/downloads/{year}/` under `data/markdown/{year}/`.
  - [x] Convert all 25 downloaded filings to `.md`.
  - [x] Write `data/markdown/manifest.json`.
  - [x] Preserve each original HTML path as `source_html_path`.
  - [x] Ignore generated Markdown artifacts while tracking the output folder.
- [x] Audit Docling table conversion with quick random checks.
  - [x] Write findings to [markdown-table-audit.md](markdown-table-audit.md).
  - [x] Confirm sampled financial values are present in Markdown.
  - [ ] Add a cleanup pass for duplicated labels, blank spacer columns, empty layout tables, and HTML entities before trusting ingestion quality.
- [x] Build HTML to Markdown normalization with `lxml`.
  - [x] Do not use generic `html2text` conversion.
  - [x] Preserve tables.
  - [x] Preserve page-break markers.
- [x] Implement page numbering.
  - [x] Walk the DOM.
  - [x] Increment page counter on `page-break-before: always`.
  - [x] Increment page counter on `page-break-after: always`.
  - [x] Increment page counter on top-level `<hr>`.
  - [x] Tag each text node with its page.
- [x] Implement section extraction by heading regex.
  - [x] Item 1 - Business.
  - [x] Item 1A - Risk Factors.
  - [x] Item 7 - MD&A.
  - [x] Item 7A.
  - [x] Item 8 - Financial Statements.
- [ ] Validate page anchoring.
  - [ ] Cross-check computed pages for Items 1A, 7, and 8 against each filing's table of contents.
  - [ ] Treat wrong page numbers as trust bugs.
- [x] Implement fallback citation behavior.
  - [x] Use section-only citation when page markers are absent.
  - [x] Always store the exact EDGAR deep link.

### Chunking

- [x] Chunk within section boundaries only.
  - [x] Every chunk gets exactly one section label.
- [x] Preserve tables.
  - [x] Never split a table.
  - [x] Oversized whole table is better than fragmented table context.
- [x] Add a context header inside each chunk.
  - [x] Format: `Apple Inc. - FY2024 10-K - Item 8`.
  - [x] Make standalone table values retrievable.
- [x] Use initial chunk sizing.
  - [x] Target 700-900 tokens.
  - [x] Use modest overlap.
  - [x] Revisit only after Phase 2 metrics show a problem.

### Embeddings & Writes

- [x] Load Markdown filings into `source_documents`.
  - [x] Add idempotent loader at `backend/ingest/source_documents.py`.
  - [x] Read files from `data/markdown/`.
  - [x] Read metadata from `data/markdown/manifest.json`.
  - [x] Store normalized Markdown in `source_documents.normalized_markdown`.
  - [x] Store SHA-256 content hashes for idempotency.
  - [x] Upsert by accession number.
  - [x] Load 25 rows into Supabase `source_documents`.
  - [x] Confirm every row has Markdown content and a 64-character content hash.
  - [x] Confirm one filing per ticker/year for AAPL, AMZN, GOOGL, MSFT, and NVDA across FY2021-FY2025.
  - [x] Re-run loader and confirm 25 unchanged rows.
- [x] Batch embed chunks.
  - [x] Model: `text-embedding-3-small`.
  - [x] Dimensions: 1536.
  - [x] Add batched embedding client at `backend/ingest/embeddings.py`.
  - [x] Add chunk writer at `backend/ingest/chunks.py`.
- [x] Implement content-hash idempotency.
  - [x] Unchanged document means no-op.
  - [x] Changed document means clean replace.
  - [x] Pipeline must work after repeated re-chunking, not just an empty DB.
- [x] Resolve the competing writers to `source_documents`.
  - [x] Deleted `ingest/source_documents.py` and the Docling conversion path.
  - [x] `ingest.chunks` is the sole writer of `normalized_markdown` and `content_hash`.
  - [x] See [markdown-table-audit.md](markdown-table-audit.md) for why the Docling
        output was not worth cleaning.
- [x] Build CLI runner.
  - [x] Read files from `data/downloads/`.
  - [x] Read metadata from `manifest.json`.
  - [x] Print document count.
  - [x] Print chunk count.
  - [x] Print token total.
  - [x] Print embedding cost.
- [x] Add parser/chunker tests.
  - [x] Page anchoring.
  - [x] Section extraction.
  - [x] Table preservation.
  - [x] Chunk boundaries.
  - [x] Idempotency.

### Phase 1 Verification

- [x] Dry-run parse/chunk all 25 filings locally.
- [x] Load all 25 Markdown filings into `source_documents`.
- [x] Re-run `source_documents` loader and confirm no changes.
- [x] Ingest all 25 filings into Supabase.
  - [x] 25 `source_documents` rows, 1547 `document_chunks` rows.
  - [x] Every chunk has a 1536-dim embedding and a populated `search_vector`.
  - [x] All 25 ticker/year partitions present across AAPL, AMZN, GOOGL, MSFT, NVDA for FY2021-FY2025.
  - [x] Every chunk carries a page number, so no chunk fell back to section-only.
- [x] Re-run ingestion and confirm no changes.
  - [x] Second run reported 25 unchanged documents, 0 inserted, 0 updated, 1547 chunks unchanged.
- [x] Pick 5 random chunks.
- [x] Confirm the chunk text is present.
  - [x] Compared normalized chunk prose against the downloaded EDGAR HTML text for each sampled chunk.
  - [x] Known cosmetic artifact: the parser can leave a space before sentence-ending punctuation, so Ctrl-F of a quote in EDGAR may need a loose match. Grounding validation is unaffected because it matches quotes against chunk text.
- [ ] Open each EDGAR filing at the cited page or section.
  - [ ] Text presence was verified programmatically. Visual page-number confirmation is still open and belongs with page-anchoring validation.
![alt text](image.png)
---

## Phase 2 - Retrieval & Evaluation Harness

Goal: turn retrieval quality into numbers instead of vibes.

Done when:

- [x] Recall@k meets the target for all ten brief questions.
- [x] Cross-document questions hit every required ticker/year partition.
- [x] Risk-factor language comparison works through explicit section filtering.

Measured at `k=50` against the live Supabase corpus: all ten questions pass, and
every question reaches `partition_coverage == 1.0`. Question 3 retrieves two of
its three expected sections (`section_recall` 0.67), which clears the pass bar of
at least one expected section. No tuning escalation was needed.

### Hybrid Retrieval

- [x] Create `app/retrieval/queries.py`.
  - [x] Bounded pgvector query over `document_chunks`.
  - [x] Postgres full-text query over `document_chunks`.
  - [x] Apply ticker, fiscal year, and section filters inside both queries.
- [x] Create `app/retrieval/fusion.py`.
  - [x] Reciprocal Rank Fusion in Python.
- [x] Create `app/retrieval/retriever.py`.
  - [x] `FilingScope(tickers, fiscal_years, sections)`.
  - [x] `search_filings(query, scope, k)`.
  - [x] Return `RetrievalResponse` with results plus `missing_partitions`.
- [x] Implement partition quotas in the retriever.
  - [x] Partition by ticker and fiscal year.
  - [x] For N partitions, run retrieval once per partition.
  - [x] Use roughly `k / N` results per partition.
  - [x] Hold a floor of `max(5, ceil(max(k, 50) / partition_count))` per partition.
  - [x] Merge after per-partition retrieval.
  - [x] Reserve one slot per covered partition before filling the rest by fused rank.
  - [x] Keep quota logic out of the agent prompt.
- [x] Report missing partitions.
  - [x] Surface which ticker/year combinations returned nothing.
  - [x] Use this later for completeness and refusal behavior.
- [x] Fetch neighboring chunks for grounding context.
  - [x] Bound `read_surrounding_chunks` to a maximum window of 2.
- [x] Carry citation-ready metadata on every `SearchResult`.
  - [x] Ticker, company, filing type, filing date, fiscal year, accession, page, section, source URL.
- [x] Keep index tuning minimal.
  - [x] Create the HNSW index.
  - [x] Use generous `k` values, such as 50+.
  - [x] Do not spend time tuning HNSW at this corpus size.

### Evaluation Harness

- [x] Create `backend/evals/`.
- [x] Encode the client brief's ten example questions as the golden set.
- [x] Hand-label expected sources for each question.
  - [x] Required filings.
  - [x] Required sections.
  - [x] Required ticker/year coverage.
- [x] Measure recall@k.
  - [x] Did retrieval surface required sources?
- [x] Measure partition coverage.
  - [x] Did retrieval hit every company/year the question spans?
- [x] Report covered partitions, not only missing ones.
- [x] Report per-question `pass`: full partition coverage plus at least one expected section.
- [x] Report `empty_partitions` so a partition with no chunks is distinguishable from one dropped by `k`.
- [x] Make the eval runner a CLI, not pytest.
  - [x] It uses API calls.
  - [x] It may take minutes.
  - [x] It should be run intentionally.
  - [x] Default `--k` to 50.
  - [x] Emit JSON so runs can be saved and diffed.
- [x] Tune from the numbers.
  - [x] Chunk size.
  - [x] `k`.
  - [x] Quota split.
  - [x] Stop when results plateau.
  - [x] No tuning was needed: every question passed on the first `k=50` run.

### Phase 2 Verification

- [x] All ten questions have measured recall@k.
- [x] Questions 1, 2, 3, 4, 5, 6, 8, and 9 have 100% partition coverage.
  - [x] All ten questions reached 100% partition coverage at `k=50`.
- [x] Question 6 runs with `sections=["Item 1A"]`.
  - [x] Encoded as `sections=("item_1a",)` to match the stored `section_label`.
- [x] Retrieval result logs show covered and missing partitions.
- [x] Run `uv run pytest -m "not integration"`.
- [x] Run `uv run ruff check .`.

---

## Phase 3 - Grounded Answer Generation

Goal: generate typed, verifiable answers with citations that can be checked from the CLI.

Done when:

- [ ] The ten brief questions answer or refuse correctly from the CLI.
- [ ] Every citation points to a retrieved chunk.
- [ ] Every quote is found inside the cited chunk.
- [ ] An unanswerable question returns `InsufficientEvidence`.

**2026-08-30 — verification attempted, blocked at the embedding step.** `uv run python -m evals.smoke_retrieval` and a single capped `uv run python -m evals.run_retrieval --k 50` both confirm the blocker: OpenAI returns `RateLimitError: billing_not_active` ("Your account is not active, please check your billing details") on every embedding call. `backend/.env` has all nine required variables set and the same environment reaches a live Supabase without trouble, so this is not a configuration problem — query embeddings simply cannot be generated. `evals/run_answers.py` was not run; it would fail at the same step and burn LLM tokens for no signal, so it was skipped rather than run to a known-pointless failure.

What *is* verified, from the smoke check, independent of embeddings:
- Corpus integrity: 25 documents, 1547 chunks, 1547 embedded.
- Full-text search: 10 results for `revenue`, top score 4.7000.
- Section filtering: 10 results, all `item_1a` (alias `Item 1A` resolved).
- Scope filtering: 10 results, all AAPL FY2024.
- Unknown-section guard: `Item 12` raises as expected.

Vector search, the hybrid retriever, `run_retrieval`, and `run_answers` — everything downstream of query embeddings — remain unverified. None of the four boxes above are checked; none of Phase 3's grounding, citation, or refusal behavior has been measured against the live corpus. Once the OpenAI account is active, re-run both evals from `backend/`:

```bash
uv run python -m evals.run_retrieval --k 50 > evals/reports/retrieval-<date>.json
uv run python -m evals.run_answers   --output evals/reports/answers-<date>.json
```

`run_retrieval` measures recall@k and partition coverage (Step 2); `run_answers` measures grounding, citations, and refusals (Steps 4 and 5). See the Task 5 section of [foundations-plan.md](foundations-plan.md) for the full numbered steps.

### Typed Output Contract

- [ ] Create `app/assistant/outputs.py`.
- [ ] Define `Answer`.
  - [ ] `prose`.
  - [ ] `citations: list[Citation]`.
  - [ ] `citations` must have `min_length=1`.
  - [ ] Uncited answers should be unconstructable.
- [ ] Define `InsufficientEvidence`.
  - [ ] `what_was_searched: FilingScope`.
  - [ ] `what_is_missing: str`.
- [ ] Define `GroundedAnswer`.
  - [ ] PydanticAI union output: `Answer | InsufficientEvidence`.
- [ ] Avoid boolean refusal flags.
  - [ ] Do not model this as `insufficient_evidence: bool` next to an answer string.
  - [ ] Make refusal a different typed shape.
- [ ] Define `Citation`.
  - [ ] `chunk_id`.
  - [ ] Verbatim quote.

### Assistant Agent

- [ ] Create `app/assistant/deps.py`.
  - [ ] `DocumentAgentDeps`.
  - [ ] `user_id`.
  - [ ] `thread_id`.
  - [ ] `retriever`.
  - [ ] `grounding_validator`.
  - [ ] No global dependencies.
- [ ] Create `app/assistant/agent.py`.
  - [ ] Tool: `search_filings`.
  - [ ] Tool: `read_chunk`.
  - [ ] Tool: `read_surrounding_chunks`.
  - [ ] No agent-generated SQL.
- [ ] Create `app/assistant/instructions.md`.
  - [ ] Answer only from retrieved passages.
  - [ ] Cite every factual claim.
  - [ ] Say when evidence is insufficient.
  - [ ] Refuse stock recommendations and investment advice.
  - [ ] Stay concise but include enough cited evidence to verify.

### Grounding Validator

- [ ] Create `app/grounding/validator.py`.
- [ ] Validation check 1: cited chunk was retrieved for this request.
- [ ] Validation check 2: normalized quote is a substring of the cited chunk text.
- [ ] Normalize both sides.
  - [ ] NFKC.
  - [ ] Casefold.
  - [ ] Collapse whitespace runs.
  - [ ] Straighten curly quotes.
  - [ ] Handle non-breaking spaces.
  - [ ] Handle soft hyphens.
- [ ] On validation failure, return a controlled failure.
  - [ ] Never return a polished unsupported answer.
- [ ] Add tests.
  - [ ] Retrieval integration.
  - [ ] Citation extraction.
  - [ ] Grounding enforcement.
  - [ ] Contract behavior, not just mocked LLM output.

### Extend Evals

- [ ] Assert every citation resolves to a retrieved chunk.
- [ ] Assert every quote passes substring validation.
- [ ] Assert question 10 refuses rather than inferring that generative AI improved margins.

### Phase 3 Verification

- [ ] Run all ten golden questions from CLI.
- [ ] Confirm zero citation-validation failures.
- [ ] Ask a deliberately unanswerable question.
- [ ] Confirm `InsufficientEvidence` includes what was searched and what is missing.

---

## Phase 4 - Wire Real Assistant To The API

Goal: replace the Phase 0 hardcoded stream with the real grounded assistant.

Done when:

- [ ] A real answer streams to the browser.
- [ ] Citations stream and render.
- [ ] Reloading the page restores thread history and citations.
- [ ] Users cannot access each other's threads.

### Chat Boundary

- [ ] Create `chat/messages.py`.
  - [ ] Convert AI SDK UI message format to internal Pydantic models.
  - [ ] Convert internal assistant output back to AI SDK UI message format.
  - [ ] Keep translation at the API boundary.
- [ ] Create `chat/streaming.py`.
  - [ ] Text delta events.
  - [ ] Structured citation/source events.
  - [ ] Explicit error events.
  - [ ] Auth failure.
  - [ ] Missing thread.
  - [ ] Retrieval failure.
  - [ ] Grounding failure.
- [ ] Create `chat/orchestrator.py`.
  - [ ] Own one complete chat turn end-to-end.
  - [ ] Call retriever.
  - [ ] Call assistant.
  - [ ] Validate grounding.
  - [ ] Return streamable output.

### Persistence

- [ ] Create `database/chats.py`.
  - [ ] Persist user messages.
  - [ ] Persist assistant messages.
  - [ ] Persist cited chunks.
  - [ ] Persist usage metadata.
  - [ ] Persist only after the run completes successfully.
  - [ ] Attach every record to authenticated `user_id`.
- [ ] Create `database/documents.py`.
  - [ ] Source document helpers.
  - [ ] Chunk helpers.
  - [ ] Search query helpers.

### API Routes & Errors

- [ ] Create `api/chat.py`.
  - [ ] List threads.
  - [ ] Create thread.
  - [ ] Fetch message history.
  - [ ] `POST /chat/stream`.
- [ ] Map expected errors.
  - [ ] 401 unauthenticated.
  - [ ] 403 another user's thread.
  - [ ] 404 missing thread or document.
  - [ ] 422 bad payload.
  - [ ] 502 upstream OpenAI or Supabase failure.
  - [ ] 500 unexpected failure.
- [ ] Confirm key isolation.
  - [ ] Service-role key is backend-only.
  - [ ] Service-role key is used only for privileged writes.

### Phase 4 Verification

- [ ] Ask a real filing question in the browser.
- [ ] Watch a grounded answer stream.
- [ ] Confirm citations appear as structured source data.
- [ ] Reload the page and confirm history remains.
- [ ] Attempt to load another user's thread and confirm 403.

---

## Phase 5 - Analyst UI

Goal: make the trust contract visible and usable.

Done when:

- [ ] All ten brief questions work in the browser.
- [ ] Every factual claim can be checked against a filing in one click.
- [ ] A new analyst can sign in and get a cited answer without instruction.

### Core Layout

- [ ] Thread sidebar.
  - [ ] Show only the signed-in analyst's conversations.
  - [ ] Support selecting a thread.
  - [ ] Support starting a new thread.
- [ ] Message list.
  - [ ] User messages.
  - [ ] Assistant messages.
  - [ ] Streaming status.
  - [ ] Clear in-flight state.
- [ ] Composer.
  - [ ] Submit on primary action.
  - [ ] Disabled/busy state while streaming.
  - [ ] Error state if the request fails.

### Citations & Evidence

- [ ] Inline citation markers on factual claims.
- [ ] Source passage panel.
  - [ ] Company.
  - [ ] Filing type.
  - [ ] Filing date.
  - [ ] Page or section.
  - [ ] Verbatim excerpt.
  - [ ] EDGAR deep link.
- [ ] Make evidence one click away from each claim.
- [ ] Render `InsufficientEvidence` distinctly.
  - [ ] Show what was searched.
  - [ ] Show what is missing.
  - [ ] Do not style refusal like a system failure.

### States & Polish

- [ ] Empty state.
- [ ] Loading state.
- [ ] Network error state.
- [ ] HTTP error state.
- [ ] Auth-expired state.
- [ ] Use `ApiError` to distinguish network/CORS from HTTP responses.
- [ ] Use shadcn primitives.
  - [ ] Install components with `pnpm dlx shadcn@latest add <name>`.
  - [ ] Use Tailwind inline styling.
  - [ ] Avoid hand-rolled primitive components.
  - [ ] Avoid CSS modules.

### Phase 5 Verification

- [ ] Run all ten brief questions in the browser.
- [ ] Click every citation type and confirm the source panel opens correctly.
- [ ] Confirm EDGAR links open the source filing.
- [ ] Run `pnpm tsc --noEmit`.
- [ ] Run `pnpm lint`.

---

## Phase 6 - Ship & Pilot Instrumentation

Goal: deploy the pilot and measure whether five senior analysts save at least three hours each per week.

Done when:

- [ ] Backend and frontend are deployed.
- [ ] Five Driftwood analysts can sign in.
- [ ] One week of usage is logged.
- [ ] Hours saved is measured against the pilot success bar.

### Deployment

- [ ] Create Railway backend service.
  - [ ] Run uvicorn.
  - [ ] Set backend env vars.
  - [ ] Point `ALLOWED_ORIGINS` at deployed frontend.
- [ ] Create Railway frontend service.
  - [ ] Build Vite static app.
  - [ ] Set frontend env vars.
- [ ] Run migrations against Supabase.
  - [ ] Use the direct database connection.
  - [ ] Confirm schema version after deploy.

### Authorization Hardening

- [ ] Add RLS migration.
  - [ ] Enable RLS on user-owned tables.
  - [ ] Add policies as defense in depth.
  - [ ] Keep FastAPI as the only holder of the service-role key.
- [ ] Confirm app-level authorization.
  - [ ] Thread access scoped by `user_id`.
  - [ ] Message access scoped by `user_id`.
  - [ ] Citation records scoped through owning messages/threads.

### Observability

- [ ] Add `structlog` request logging.
  - [ ] User id.
  - [ ] Thread id.
  - [ ] Retrieval scope.
  - [ ] Latency.
  - [ ] Token usage.
  - [ ] Refusal status.
  - [ ] Citation validation status.
- [ ] Capture answer feedback.
  - [ ] Helpful / not helpful.
  - [ ] Free-text note.
  - [ ] Associate feedback with answer, user, and thread.
- [ ] Build pilot metrics query or dashboard.
  - [ ] Questions asked.
  - [ ] Refusal rate.
  - [ ] p50 latency.
  - [ ] p95 latency.
  - [ ] Citation-validation failure rate.
  - [ ] Reported hours saved.

### Documentation & Pilot

- [ ] Update README "Running locally".
  - [ ] Backend setup.
  - [ ] Frontend setup.
  - [ ] Env vars.
  - [ ] Migrations.
  - [ ] Ingestion.
  - [ ] Evals.
- [ ] Onboard five pilot analysts.
  - [ ] Confirm Driftwood email access.
  - [ ] Seed starter questions from the brief.
  - [ ] Explain feedback collection outside the app if needed.

### Phase 6 Verification

- [ ] Deployed frontend reaches deployed backend.
- [ ] Five analysts can authenticate.
- [ ] Pilot activity appears in logs/dashboard.
- [ ] End-of-week hours-saved result is calculated.

---

## Deferred On Purpose

Do not let these consume early build time:

- [ ] RLS policies before Phase 6.
  - [ ] FastAPI authorization is the primary early protection.
  - [ ] RLS becomes defense in depth for deployment.
- [ ] HNSW tuning.
  - [ ] Create the index and move on at this corpus size.
- [ ] Reranking.
  - [ ] Measure first.
  - [ ] Revisit only if Phase 2 recall requires it.
- [ ] 10-Q support.
  - [ ] The sample corpus and ten brief questions are 10-K focused.
  - [ ] Ship 10-Ks first.
- [ ] Local JWT signature verification.
  - [ ] Supabase Auth endpoint verification is simpler for the pilot.
  - [ ] Keep the interface swappable if request volume later justifies local verification.

---

## Explicitly Out Of Scope

- [ ] Trading recommendations or stock picks.
- [ ] External data sources such as news, social data, or alternative data.
- [ ] Analysis not grounded in the ingested corpus.
- [ ] Multi-tenant support.
- [ ] Billing, plans, or paywalls.
- [ ] Mobile app.
- [ ] Next.js, SSR, or server components.
- [ ] Direct OpenAI calls from the browser.
- [ ] Separate managed vector database.
