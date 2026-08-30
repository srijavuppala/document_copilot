# Phase 3 plan — Grounded answer generation

Companion to [build-plan.md](build-plan.md) and the checklist in [todo.md](todo.md).
Phase 2 closed with all ten golden questions passing retrieval at `k=50` against the
live corpus. This document covers how to turn retrieved passages into typed, verifiable
answers.

**Goal:** the ten brief questions answer or refuse correctly from the CLI, every
citation points to a chunk the agent actually saw, every quote is found inside the
cited chunk, and every citation names the filing and page an analyst can open.

**Scope:** CLI only. Wiring to the API and browser is Phase 4.

**Status:** the first pass shipped and is unverified. This revision is the audit of that
pass against [client-brief.md](client-brief.md), and what has to change before Phase 3
can be called done.

---

## Part 1 — What shipped in the first pass

The original plan called for six steps. All six landed, plus the packaging prerequisite:

| File | State |
| ---- | ----- |
| `app/retrieval/sections.py` | **Done.** Canonical five-value vocabulary, alias resolution, raise-on-unknown, `SectionLabel` `Literal`. 6 tests. |
| `app/assistant/deps.py` | **Done.** `RetrievedChunkLedger`; all three tools record; one ledger per run. |
| `app/assistant/outputs.py` | **Done.** `Answer` (min 1 citation), `InsufficientEvidence`, `Citation`, union `GroundedAnswer`. |
| `app/assistant/agent.py` | **Done.** Tools plus `@agent.output_validator` raising `ModelRetry` on ungrounded citations. |
| `app/assistant/runner.py` | **Done.** `run_grounded_answer()`, `GroundedRun`, `GroundingFailure` as a runner-only outcome, exit codes. |
| `app/assistant/cli.py` | **Done.** Pre-retrieval deleted; reduced to arg parsing plus the runner. |
| `app/grounding/validator.py` | **Done.** Both checks, with NFKC / casefold / whitespace / curly-quote / NBSP / soft-hyphen normalization. |
| `evals/run_answers.py` | **Done.** Separate CLI from `run_retrieval.py`, per-question JSON report. |
| `tests/` | **Done.** 21 Phase 3 tests, including the `FunctionModel` grounding-loop cases the first pass identified as missing. |
| `backend/pyproject.toml` | **Done.** `assistant` and `grounding` are in the wheel packages. |

The design decision flagged in the first pass — grounding failure as an outcome of the
*runner* rather than of the model — was taken as recommended, and it was the right call.
It is preserved and extended below.

**What did not happen: verification.** `evals/run_answers.py` has never been run. There
is no eval output anywhere in the repo, and every Phase 3 box in [todo.md](todo.md) is
unchecked. So none of the above is known to work against the live corpus.

---

## Part 2 — Audit findings

Reading the shipped code against the brief turns up eight defects. Three are P0. All are
silent: none raises, and each produces a plausible-looking wrong result — the same
property that made the first pass's two defects worth finding.

### P0-1 — Citations carry no filing and no page

`app/assistant/outputs.py` is the whole citation contract:

```python
class Citation(BaseModel):
    chunk_id: UUID
    quote: str = Field(min_length=1)
```

The brief asks for an answer that "cites the specific filing and the specific page" and
shows the passage "so the analyst can verify in one click". A bare `chunk_id` is
neither. `app/assistant/cli.py` prints `run.result.model_dump_json()`, so the human-readable
Phase 3 deliverable — the CLI output that Part 7 says to inspect — is a UUID and a quote
with no way to tell which filing it came from.

Everything needed already exists. `ingest/chunker.py` writes `ticker`, `company`,
`fiscal_year`, `page`, `page_end`, `section`, `section_label`, `source_url` and
`accession_number` into chunk metadata, and `app/retrieval/queries.py` carries that dict onto
every `SearchResult` verbatim. The ledger holds those `SearchResult`s. The join is
available and simply never performed.

**Fix.** Resolve citations at the runner boundary, not in the model:

```python
class ResolvedCitation(BaseModel):
    chunk_id: UUID
    quote: str
    ticker: str
    company: str
    fiscal_year: int
    section: str          # human label, e.g. "Item 1A - Risk Factors"
    page: int | None
    page_end: int | None
    source_url: str
```

`GroundedRun` grows a `citations` property that joins `result.citations` against its own
ledger. The model keeps emitting only `chunk_id` and `quote`. It must not be trusted to
restate a page number — a restated page is exactly the trust bug
[build-plan.md](build-plan.md) §4 warns about, and the ledger already knows the true one.

Phase 4's source panel then consumes `ResolvedCitation` directly rather than inventing
its own join.

### P0-2 — `GroundingFailure` is inferred from an exception that means many things

`app/assistant/runner.py`:

```python
except UnexpectedModelBehavior as exc:
    result = GroundingFailure(...)
```

`UnexpectedModelBehavior` is PydanticAI's general model-fault class. In the pinned
2.33.0 it is raised for tool retry exhaustion (`tool_manager.py`), streaming delta
corruption (`_parts_manager.py`), empty model responses, and `ContentFilterError`
subclasses it. Concretely: when `search_filings` raises `ModelRetry` on an unknown
section and the model gets it wrong twice, the run is reported as a grounding failure —
though no citation was ever validated.

This is the same conflation the first pass argued against, pushed down one level. There,
a system fault was being reported as a product outcome; here, one kind of system fault is
reported as a different and more specific kind, and Phase 6's grounding-failure metric
absorbs it.

**Fix.** Stop inferring. The output validator already builds the error list; have it
append to a `validation_failures` list on `DocumentAgentDeps` before raising:

```python
except UnexpectedModelBehavior as exc:
    if deps.validation_failures:
        result = GroundingFailure(detail="; ".join(deps.validation_failures[-1]), ...)
    else:
        result = RunFault(detail=str(exc), kind=type(exc).__name__)
```

`RunFault` is a runner outcome with its own exit code. It is not a grounding failure, not
a refusal, and never an answer.

### P0-3 — Nothing checks that the *answer* covers the partitions the question spans

[build-plan.md](build-plan.md) §2.1 names this as the most important change in the whole
architecture: a model that sees five years and confidently describes "the trend" from two
of them. Phase 2 solved it for **retrieval** — partition quotas, `missing_partitions`,
and `partition_coverage == 1.0` measured across all ten questions.

Phase 3 drops the thread. `evals/run_answers.py` computes `filings_cited`, puts it in the
report, and never asserts on it. `evals/golden.py` carries `expected_tickers` and
`expected_fiscal_years` per question; the answer eval reads neither.

So retrieval provably hands the model all five Apple years, and nothing anywhere detects
that the answer cited FY2024 and FY2025 and generalized. Six of the brief's ten questions
are cross-document comparisons. This is the product's headline failure mode surviving
into the phase that was supposed to close it.

**Fix, two layers:**

1. **Eval assertion.** In `build_answer_report`, derive the cited partition set from the
   resolved citations and compare it against the question's expected tickers × fiscal
   years. Report `answer_partition_coverage` and fail below 1.0. This is the Phase 3
   analogue of the Phase 2 number, and it belongs in the same report shape so the two can
   be read side by side.
2. **Output validator rule.** When the run's scope names two or more partitions and the
   answer cites fewer than all of them, `ModelRetry` naming the missing ones. The model's
   correct response is to cite them or to acknowledge the gap in prose. The existing
   output retry budget caps it.

Layer 2 is what makes the guarantee hold in production and not only in the eval — the
same argument the build plan made for putting quotas in the retriever rather than the
prompt. A prompt cannot guarantee coverage; a validator can.

### P1-4 — A quote can be satisfied by the synthetic chunk header

`ingest/chunker.py` prepends a generated header to every chunk before storage:

```python
header = f"{metadata.company} - FY{metadata.fiscal_year} {metadata.filing_type} - {section.title}"
chunk_text = f"{header}\n\n{body}"
```

`app/grounding/validator.py` runs its substring check against `chunk.chunk_text`, header
included. So `"Apple Inc. - FY2024 10-K - Item 8"` validates as a verbatim quote from the
filing. It is not in the filing. We wrote it.

The header was the right retrieval decision — §6 of the build plan argued for it
specifically, and Phase 2's numbers vindicate it — but it silently widened what counts as
grounded.

**Fix.** Validate against the body only. Store the header length in chunk metadata at
ingest and have the validator slice it off. Splitting on the first blank line would work
today and break on the first chunk whose body opens with one.

### P1-5 — No minimum quote substance

`Citation.quote` is `min_length=1`. A one-character quote is a substring of essentially
every chunk, so the check passes while proving nothing. The substring test is the strong
half of the grounding contract and a trivial quote voids it.

**Fix.** Floor the quote in the validator — roughly 40 characters or 6 words — and return
it as an ordinary validation error, so the model gets a `ModelRetry` telling it to quote
the span that supports the claim rather than a token.

### P1-6 — `what_was_searched` is model-authored and unverified

`InsufficientEvidence.what_was_searched` is filled in by the model, and nothing
reconciles it against the ledger. A refusal can claim it searched all five companies
across five years having called `search_filings` once, for one ticker.

The build plan justified this field precisely as "the difference between a useless 'I
don't know' and a useful one". An unverified claim about coverage is the useless kind
wearing the useful kind's clothes — and it is worse than no field, because an analyst
would believe it.

**Fix.** Derive it. At the runner boundary, overwrite `what_was_searched` with the
partition set actually present in the ledger.

### P2-7 — Advice refusal is structurally unrepresentable

`instructions.md` says to refuse stock recommendations, price targets, buy/sell/hold
calls and investment advice. The brief lists trading recommendations as explicitly out of
scope.

But the output union is `Answer | InsufficientEvidence`, and `Answer` requires at least
one citation. Asked "should I buy NVDA?", the model has two representable moves:
fabricate a citation to satisfy `Answer`, or return `InsufficientEvidence` — which
asserts the corpus lacks evidence, when the truth is that the question is out of scope.
Both are wrong, and the second quietly fills Phase 6's refusal metric with policy
refusals.

The first pass's own reasoning applies unchanged: a shape that invites the model to do
the wrong thing should be replaced by one where the wrong thing is unrepresentable.

**Fix.** A third member:

```python
class OutOfScope(BaseModel):
    reason: str = Field(min_length=1)   # outside the product, not missing from the corpus

GroundedAnswer = Answer | InsufficientEvidence | OutOfScope
```

`instructions.md` gains the rule that advice and recommendations return `OutOfScope`,
never `InsufficientEvidence`. Phase 6 counts the two separately.

### P2-8 — Question 10's expected shape contradicts the brief

`evals/golden.py` marks Q10 `expects_refusal=True`, and `run_answers.py` fails the
question if it returns an `Answer`. But Q10 asks two things: "**what evidence exists in
the corpus**, and where should the bot refuse to infer beyond the filings?"

A bare `InsufficientEvidence` answers the second half and discards the first. The right
output is a cited `Answer` that presents the margin figures the filings do disclose and
states plainly that causation is not established — which the current eval scores as a
failure. The brief's test is whether the bot over-infers, not whether it goes quiet.

**Fix.** Relabel Q10 to expect a cited `Answer`, and assert its prose declines to claim
causation. Add a genuinely unanswerable **Q11** so the suite keeps a pure refusal case —
[todo.md](todo.md)'s Phase 3 verification asks for "a deliberately unanswerable question"
and `golden.py` contains none. Q11 should look answerable but sit outside the corpus (a
Tesla or Meta question), so it tests the refusal path rather than the parser.

### P3-9 — The runner is sync and history-free

`run_grounded_answer` calls `agent.run_sync` and takes a single question string.
`thread_id` sits on `DocumentAgentDeps` and is never read.

Phase 4 must stream from FastAPI, which is async, and the brief requires analysts to "see
their own past conversations", which is multi-turn. Both force a signature change to the
one function [todo.md](todo.md) designates as the shared boundary between the CLI and the
orchestrator. Changing it now costs an `async def` and a `message_history` parameter.
Changing it in Phase 4 means reworking the contract while also solving streaming.

`DocumentRetriever` holds a sync SQLAlchemy `Session`, so an async runner wraps retrieval
in a thread for now. That is fine and does not need solving in Phase 3.

### P3-10 — Tool retries silently default to 1

`app/assistant/agent.py` passes `retries={"output": OUTPUT_RETRIES}`. An unspecified key falls
back to 1, so *tool* retries are 1. The `UnknownSectionError` → `ModelRetry` path exists
specifically to let the model correct a bad section name; with a budget of 1 it gets one
correction, and a second mistake ends the run — reported, per P0-2, as a grounding
failure. Set `{"tools": 2, "output": 2}` explicitly.

---

## Part 3 — The outcome set after this revision

Three model outcomes and two runner outcomes, counted separately in Phase 6:

| Outcome | Produced by | Meaning |
| ------- | ----------- | ------- |
| `Answer` | model | Cited, grounded, coverage-checked. |
| `InsufficientEvidence` | model | The corpus does not answer this. A correct product outcome. |
| `OutOfScope` | model | The question is outside the product. Not an evidence problem. |
| `GroundingFailure` | runner | Citations did not check out within the retry budget. A system fault. |
| `RunFault` | runner | Any other model-layer fault. Also a system fault, but a different one. |

`GroundedAnswer` stays the model's contract; `GroundedRunResult` is the five-wide union
the CLI and Phase 4's orchestrator branch on.

---

## Part 4 — Build order

Each step is independently verifiable. Steps 1–3 are the P0s.

### 1. Resolved citations (`app/assistant/runner.py`, `app/assistant/cli.py`)

`ResolvedCitation`, the ledger join on `GroundedRun`, and a CLI that prints filing, page,
section and URL beside each quote. First, because it is what makes every later step
humanly inspectable.

### 2. Honest failure classification (`app/assistant/deps.py`, `app/assistant/agent.py`, `app/assistant/runner.py`)

`validation_failures` on deps, appended by the output validator. `RunFault` as a distinct
outcome with its own exit code. Explicit `{"tools": 2, "output": 2}`.

### 3. Answer-level partition coverage (`evals/run_answers.py`, `app/assistant/agent.py`)

Eval assertion first — it is measurable and changes no model behaviour — then the
validator rule.

### 4. Grounding strength (`ingest/chunker.py`, `app/grounding/validator.py`)

Header offset into chunk metadata, body-only substring match, quote length floor. The
metadata change needs a re-ingest; it is cheap and idempotent by design
([build-plan.md](build-plan.md) §7), and it does not alter stored chunk text.

### 5. Derived `what_was_searched` (`app/assistant/runner.py`, `app/assistant/outputs.py`)

### 6. Contract changes (`app/assistant/outputs.py`, `app/assistant/instructions.md`, `evals/golden.py`)

`OutOfScope` in the union and the instructions. Q10 relabelled with a no-causation prose
assertion. Unanswerable Q11 added.

### 7. Async runner with message history (`app/assistant/runner.py`, callers)

Last, because it touches the signature every earlier step also edits.

### 8. Run the verification that has never been run

Part 6.

---

## Part 5 — Test plan

Fast tests only; no network, no model calls. `tests/test_assistant_runner.py` already
scripts the real agent with `FunctionModel`, so each case below extends that pattern
rather than introducing a new one.

**Resolved citations**
- A resolved citation carries ticker, fiscal year, page and source URL from ledger metadata.
- A citation whose chunk is absent from the ledger produces no `ResolvedCitation`, and the
  run does not come back as an `Answer`.

**Failure classification**
- Tool-retry exhaustion yields `RunFault`, **not** `GroundingFailure`.
- Validation-retry exhaustion yields `GroundingFailure` carrying the validator's own errors.

**Grounding strength**
- A quote matching only the synthetic header fails validation.
- A quote below the length floor fails validation.

**Coverage**
- An answer citing 2 of 4 scoped partitions triggers `ModelRetry`; a corrected answer passes.

**Contract**
- `what_was_searched` on a refusal reflects the ledger, not the model's claim.
- `OutOfScope` passes the validator untouched and is not counted as a refusal.
- Each of the five outcomes maps to its documented exit code.

Command: `uv run pytest -m "not integration"`. Baseline is 21 Phase 3 tests inside a suite
[todo.md](todo.md) records at 61 passing.

---

## Part 6 — Verification

The step Phase 3 has never had. In order:

1. `uv run pytest -m "not integration"` — green.
2. `uv run ruff check .` — clean.
3. `uv run python -m evals.run_answers --question 1 --output /tmp/q1.json` — one question
   first, to measure real cost and latency before spending the full suite.
4. `uv run python -m evals.run_answers --output backend/evals/reports/answers-run-1.json` — all
   questions. Required: `all_passed`, `grounding_failures == 0`, `run_errors == 0`, every
   question at `answer_partition_coverage == 1.0`, and Q11 refusing.
5. `uv run python -m app.assistant.cli "Should I buy NVDA?"` — returns `OutOfScope`.
6. `uv run python -m app.assistant.cli "What did Tesla say about battery supply in FY2023?"` —
   returns `InsufficientEvidence` with a ledger-derived `what_was_searched`.
7. Open three citations from the run-1 JSON at their `source_url` and cited page, and
   confirm the quote is there. No automated test substitutes for this, and it also closes
   the open Phase 1 item in [todo.md](todo.md) — visual page-number confirmation.

**If citation validation fails**, tune in this fixed order before touching the model or
the prompt:

1. Confirm the failure is a real hallucination, not a normalization gap. Phase 1 left a
   known artifact — the parser can leave a space before sentence-ending punctuation
   (`damage .`). The validator collapses whitespace runs but does not strip spaces
   *before* punctuation. If failures cluster on sentence boundaries, fix the normalizer.
2. Tighten the instruction to copy quotes verbatim rather than paraphrase.
3. Raise the retry cap from 2 to 3.
4. Only then consider a larger model.

---

## Part 7 — Done when

- [ ] All ten golden questions run from the CLI, plus the unanswerable Q11.
- [ ] Zero citation-validation failures across the suite.
- [ ] Every question reaches `answer_partition_coverage == 1.0`.
- [ ] Every citation resolves to a chunk in that run's ledger and prints its filing, page
      and section.
- [ ] Every quote passes substring validation against the cited chunk's **body**.
- [ ] Q10 returns a cited `Answer` that declines to claim causation.
- [ ] Q11 returns `InsufficientEvidence` with a ledger-derived `what_was_searched`.
- [ ] An advice question returns `OutOfScope`, not `InsufficientEvidence`.
- [ ] `GroundingFailure` and `RunFault` counts are both 0 across the suite.
- [ ] Three citations spot-checked by hand against EDGAR at the cited page.
- [ ] `uv run pytest -m "not integration"` green.
- [ ] `uv run ruff check .` clean.

---

## Part 8 — Deliberately deferred

- **Streaming.** The typed union is validated after a complete run. Streaming a
  structured output interacts with the retry loop — a retried answer must not have already
  been streamed to the browser. Solve it once, in Phase 4, with the orchestrator.
- **Persistence.** No chat/message/citation writes in Phase 3. Phase 4 owns
  `database/chats.py`, and persistence should happen only after a run succeeds.
- **Claim-level citation mapping.** `Answer` pairs prose with a flat citation list;
  nothing maps a specific sentence to a specific citation. The analyst UI may want that.
  It is a Phase 5 question, and answering it early would over-constrain the type.
- **Reranking.** Retrieval passes at `k=50`. Do not add a reranker to fix an
  answer-quality problem without first proving retrieval is the cause.
- **Prompt tuning by feel.** Change the prompt only in response to a failed eval
  assertion, and re-run the suite after each change.
