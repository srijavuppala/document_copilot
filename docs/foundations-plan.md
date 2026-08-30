# Foundations Remediation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put the existing Phase 0–3 work on solid, committed, correctly-structured foundations so Phase 4 (wiring the assistant to the API) can start without rework.

**Architecture:** Five sequenced tasks, each dependency-ordered. Get the work committed to a repo we own; delete the dead Docling ingest path that fights the real one; move the RAG packages under `app/` where `backend/AGENTS.md` says they belong and where FastAPI can import them; resolve citations to real filing provenance; then run the evals that have never been run.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PydanticAI 2.x, pgvector, Postgres FTS, `uv`, pytest, ruff.

**Spec:** This plan implements the foundations findings from the branch comparison against `daveebbelaar/document-copilot@development`. It sits *before* [phase-3-plan.md](phase-3-plan.md) Part 4 steps 2–8, and *before* Phase 4 in [todo.md](todo.md). Task 4 implements phase-3-plan's **P0-1** and extends it.

## Global Constraints

Copied verbatim from [../AGENTS.md](../AGENTS.md) and [../backend/AGENTS.md](../backend/AGENTS.md):

- Python 3.12+. Stack is locked: FastAPI, Vite+React+TS, Supabase Postgres, SQLAlchemy+Alembic, pgvector + Postgres FTS, Supabase Auth, Railway, OpenAI.
- **Default: write it yourself.** Reach for a library only when the alternative would be non-trivial, error-prone, or reinvention of a standard. Justify any new runtime dep in the commit message.
- `app.config.settings` is the single source of truth for env. Never `os.getenv`, never `load_dotenv` in modules.
- No backwards-compat shims unless explicitly asked for. No speculative feature flags.
- No error handling for cases that can't happen — trust internal callers; validate only at boundaries.
- Comments explain *why*, never *what*.
- Alembic is the source of truth for schema. Never change tables in the Supabase dashboard.
- Fast suite (`pytest -m "not integration"`) must stay green, hit no network and no DB. Integration tests go behind `@pytest.mark.integration`.
- Tests live next to what they test: `app/retrieval/retriever.py` → `tests/retrieval/test_retriever.py`.
- Run all backend commands from `backend/`.

**Baseline before starting:** `uv run pytest -q` → `103 passed`. Every task must leave it green.

---

### Task 1: Own the repository and lock in test configuration

Nothing else in this plan is safe until the work is committed somewhere we control. Right now `origin` points at `daveebbelaar/document-copilot` (unpushable), the last commit is upstream's `b914993`, and 122 files of original work exist only on this disk.

**Files:**
- Modify: `backend/pyproject.toml` (add `[tool.pytest.ini_options]`)
- Modify: `.gitignore` (ignore build/test caches that are currently untracked noise)

**Interfaces:**
- Consumes: nothing.
- Produces: a `work/foundations` branch on our own remote; `pytest -m "not integration"` as the fast-suite invocation used by every later task.

- [ ] **Step 1: Confirm the current state before touching anything**

```bash
cd /Users/srijavuppala/portfolio/document-copilot/document-copilot
git remote -v
git log --oneline -1
git status --short --untracked-files=all | wc -l
```

Expected: `origin` is `daveebbelaar/document-copilot`, HEAD is `b914993`, ~122 changed files.

- [ ] **Step 2: Re-point remotes so `origin` is ours and upstream stays reachable**

`srijavuppala/document_copilot` currently holds only a README, so it is a safe target.

```bash
git remote rename origin upstream
git remote add origin https://github.com/srijavuppala/document_copilot.git
git remote -v
```

Expected: `origin` → `srijavuppala/document_copilot`, `upstream` → `daveebbelaar/document-copilot`.

- [ ] **Step 3: Add pytest configuration**

`backend/AGENTS.md` requires an `integration` marker and a fast suite. `backend/pyproject.toml` has neither, so `pytest -m "not integration"` currently warns on an unknown marker. Append to `backend/pyproject.toml`:

```toml
[tool.pytest.ini_options]
pythonpath = ["."]
testpaths = ["tests"]
markers = [
    "integration: tests that require live Supabase and OpenAI credentials",
]
```

- [ ] **Step 4: Ignore caches that are polluting `git status`**

`backend/.uv-cache/` and `backend/.pytest_cache/` are on disk and untracked. Append to `.gitignore`:

```gitignore
backend/.uv-cache/
backend/.pytest_cache/
```

- [ ] **Step 5: Verify the fast suite runs clean under the new config**

```bash
cd backend && uv run pytest -m "not integration" -q
```

Expected: `103 passed`, and **no** `PytestUnknownMarkWarning`.

- [ ] **Step 6: Branch and commit everything**

```bash
cd /Users/srijavuppala/portfolio/document-copilot/document-copilot
git checkout -b work/foundations
git add -A
git commit -m "feat: Phase 0-3 implementation - ingest, partitioned retrieval, grounded assistant, evals

Ingestion pipeline (lxml SEC HTML parser with page anchoring and table
cleaning), scope-partitioned hybrid retrieval with coverage guarantees,
typed grounded-answer contract, quote-substring grounding validator, and
a golden-question eval harness. 103 tests passing."
```

- [ ] **Step 7: Push and verify the work is off this machine**

```bash
git push -u origin work/foundations
git log --oneline origin/work/foundations -1
```

Expected: the commit hash matches local HEAD. **Do not proceed to Task 2 until this passes.**

---

### Task 2: Retire the Docling ingest path

Two writers upsert `source_documents` by accession number with hashes that can never agree, so running both re-ingests forever. [todo.md](todo.md) already names `ingest.chunks` as the writer of record; this task makes that true by deleting the loser.

The Docling path is fully isolated — nothing in `retrieval/`, `assistant/`, `grounding/`, or `evals/` reads `data/markdown/`. `ingest/chunks.py` reads `data/downloads/` through `ingest/pipeline.py` → `ingest/parser.py`, which already cleans tables (`_collapse_adjacent_duplicates`, `_drop_empty_columns`, `_join_currency_cells`) and anchors pages against the filing's table of contents. The 56%-empty-cells problem in [markdown-table-audit.md](markdown-table-audit.md) is a property of the Docling output only.

**Files:**
- Delete: `backend/ingest/source_documents.py`
- Delete: `backend/tests/ingest/test_source_documents.py`
- Delete: `data/convert_downloads_to_markdown.py`
- Delete: `data/markdown/` (regenerable; 25 files, gitignored except `.gitkeep`)
- Modify: `backend/pyproject.toml:36-41` (drop `docling` dev dep)
- Modify: `.gitignore:31-32` (drop `data/markdown` rules)
- Modify: `README.md:76` (drop the `ingest.source_documents` command)
- Modify: `data/README.md:15` (drop the converter description)
- Modify: `docs/markdown-table-audit.md` (add a resolution note — keep the audit as the record of *why*)
- Modify: `docs/todo.md:347-357` (check off the resolution)

**Interfaces:**
- Consumes: `work/foundations` branch from Task 1.
- Produces: `ingest.chunks.ingest_chunks(...)` is the sole writer of `source_documents.normalized_markdown` and `source_documents.content_hash`.

- [ ] **Step 1: Confirm nothing outside the Docling path depends on it**

```bash
cd backend
grep -rn "source_documents\b" --include="*.py" . | grep -v "\.venv\|\.uv-cache" | grep -v "^./ingest/source_documents.py\|^./tests/ingest/test_source_documents.py"
```

Expected: only matches naming the **database table** (`app/database/models/`, `alembic/`, `ingest/chunks.py`'s `ForeignKey`), never the module. If a real importer appears, stop and reassess.

- [ ] **Step 2: Delete the Docling path**

```bash
cd /Users/srijavuppala/portfolio/document-copilot/document-copilot
git rm backend/ingest/source_documents.py backend/tests/ingest/test_source_documents.py data/convert_downloads_to_markdown.py
rm -rf data/markdown
```

- [ ] **Step 3: Drop the docling dependency**

In `backend/pyproject.toml`, remove the `docling` line from `[dependency-groups].dev` so it reads:

```toml
[dependency-groups]
dev = [
    "ipykernel==7.3.0",
    "pytest==9.1.1",
    "ruff==0.16.4",
]
```

Then resync:

```bash
cd backend && uv sync
```

- [ ] **Step 4: Remove the `data/markdown` gitignore rules**

Delete these two lines from `.gitignore`:

```gitignore
/data/markdown/*
!/data/markdown/.gitkeep
```

- [ ] **Step 5: Update the docs that reference the deleted path**

In `README.md`, delete the line:

```bash
uv run python -m ingest.source_documents --markdown-dir ../data/markdown
```

In `data/README.md`, delete the sentence beginning "The converter writes `data/markdown/manifest.json`".

Append to `docs/markdown-table-audit.md`:

```markdown
## Resolution (2026-08-30)

This audit measured the **Docling** conversion in `data/markdown/`, which fed
`ingest/source_documents.py`. That writer competed with `ingest/chunks.py` for
`source_documents` rows — both upserted by accession number with hashes that could
never agree — so re-ingestion never converged.

The Docling path has been deleted. `ingest/chunks.py` is now the sole writer, and it
reads `data/downloads/` HTML through `ingest/parser.py`, which cleans tables
(`_collapse_adjacent_duplicates`, `_drop_empty_columns`, `_join_currency_cells`) and
anchors pages against each filing's table of contents. The defects catalogued above do
not apply to it.

Kept as the record of why the Docling path was not worth cleaning.
```

In `docs/todo.md`, replace the unchecked "Resolve the competing writers to `source_documents`" block (lines 347–357) with:

```markdown
- [x] Resolve the competing writers to `source_documents`.
  - [x] Deleted `ingest/source_documents.py` and the Docling conversion path.
  - [x] `ingest.chunks` is the sole writer of `normalized_markdown` and `content_hash`.
  - [x] See [markdown-table-audit.md](markdown-table-audit.md) for why the Docling
        output was not worth cleaning.
```

- [ ] **Step 6: Run the fast suite**

```bash
cd backend && uv run pytest -m "not integration" -q
```

Expected: `100 passed` — the 3 tests in the deleted `tests/ingest/test_source_documents.py` are gone.

- [ ] **Step 7: Verify ingestion is idempotent with one writer**

Requires live Supabase. Run twice:

```bash
cd backend && uv run python -m ingest.chunks --dry-run
uv run python -m ingest.chunks --dry-run
```

Expected, both times: `25 documents (0 inserted, 0 updated, 25 unchanged)`. Two identical runs is the whole point — previously the second run would report updates.

- [ ] **Step 8: Commit**

```bash
git add -A
git commit -m "fix: retire the Docling ingest path so source_documents has one writer

ingest/source_documents.py hashed Docling Markdown from data/markdown/ while
ingest/chunks.py hashed lxml-normalized Markdown from data/downloads/. Both
upserted by accession number, so their hashes never agreed and re-ingestion
never converged.

ingest/parser.py already cleans tables and anchors pages, so the Docling
output was the weaker of the two. Deleted it, along with the docling dev
dependency. docs/markdown-table-audit.md keeps the record of why."
```

---

### Task 3: Move the RAG packages under `app/`

`backend/AGENTS.md` prescribes `app/assistant/`, `app/retrieval/`, `app/grounding/`. They currently sit at `backend/` root, which is why `grep -rn "retrieval\|assistant\|grounding" backend/app/` returns nothing but an enum value: FastAPI cannot reach any of the work. Phase 4 needs these imports, and doing the move now — while nothing in `app/` depends on them — is a pure rename.

`evals/` stays at `backend/` root. It is a measurement harness, not part of the served application, and it sits at the same level as `ingest/` in `backend/AGENTS.md`'s layout.

**Files:**
- Move: `backend/assistant/` → `backend/app/assistant/`
- Move: `backend/retrieval/` → `backend/app/retrieval/`
- Move: `backend/grounding/` → `backend/app/grounding/`
- Move: `backend/tests/test_assistant_contract.py` → `backend/tests/assistant/test_contract.py`
- Move: `backend/tests/test_assistant_runner.py` → `backend/tests/assistant/test_runner.py`
- Move: `backend/tests/test_retrieval.py` → `backend/tests/retrieval/test_retriever.py`
- Move: `backend/tests/test_sections.py` → `backend/tests/retrieval/test_sections.py`
- Move: `backend/tests/test_grounding.py` → `backend/tests/grounding/test_validator.py`
- Modify: 24 files with `from assistant|retrieval|grounding` imports
- Modify: `backend/pyproject.toml:29-33` (wheel packages + isort known-first-party)
- Modify: `backend/retrieval/README.md` cross-references
- Modify: `docs/todo.md`, `docs/phase-3-plan.md`, `docs/build-plan.md` path references

**Interfaces:**
- Consumes: single-writer ingest from Task 2.
- Produces: `from app.assistant.runner import run_grounded_answer, GroundedRun`, `from app.retrieval import DocumentRetriever`, `from app.retrieval.types import FilingScope, SearchResult, RetrievalResponse`, `from app.grounding.validator import GroundingValidator, quote_in_chunk`. Task 4 and all of Phase 4 import these paths.

- [ ] **Step 1: Move the three packages with git so history follows**

```bash
cd /Users/srijavuppala/portfolio/document-copilot/document-copilot/backend
git mv assistant app/assistant
git mv retrieval app/retrieval
git mv grounding app/grounding
```

- [ ] **Step 2: Rewrite imports across all 24 affected files**

```bash
cd /Users/srijavuppala/portfolio/document-copilot/document-copilot/backend
grep -rl "^from \(assistant\|retrieval\|grounding\)\|^from \(assistant\|retrieval\|grounding\)\." \
  --include="*.py" app evals tests \
  | xargs sed -i '' -E 's/^from (assistant|retrieval|grounding)([. ])/from app.\1\2/'
```

Then catch multi-line and indented forms the anchored pattern misses:

```bash
grep -rn "from \(assistant\|retrieval\|grounding\)[. ]" --include="*.py" app evals tests
```

Expected: no output. Fix any remaining matches by hand.

- [ ] **Step 3: Reorganize the flat test files into per-package directories**

`backend/AGENTS.md`: "Tests live next to what they test."

```bash
cd /Users/srijavuppala/portfolio/document-copilot/document-copilot/backend
mkdir -p tests/assistant tests/retrieval tests/grounding
git mv tests/test_assistant_contract.py tests/assistant/test_contract.py
git mv tests/test_assistant_runner.py   tests/assistant/test_runner.py
git mv tests/test_retrieval.py          tests/retrieval/test_retriever.py
git mv tests/test_sections.py           tests/retrieval/test_sections.py
git mv tests/test_grounding.py          tests/grounding/test_validator.py
```

- [ ] **Step 4: Update the wheel packages and isort config**

In `backend/pyproject.toml`, `assistant`, `retrieval`, and `grounding` are now inside `app`, so they must not be listed separately:

```toml
[tool.hatch.build.targets.wheel]
packages = ["app", "evals", "ingest"]

[tool.ruff.lint.isort]
known-first-party = ["app", "evals", "ingest"]
```

- [ ] **Step 5: Run the fast suite**

```bash
cd backend && uv run pytest -m "not integration" -q
```

Expected: `100 passed`. A failure here is an import path the sed missed — the traceback names it.

- [ ] **Step 6: Verify `app/` can now reach the RAG stack**

```bash
cd backend && uv run python -c "
from app.assistant.runner import run_grounded_answer
from app.retrieval import DocumentRetriever
from app.grounding.validator import GroundingValidator
print('app/ imports the RAG stack')
"
```

Expected: `app/ imports the RAG stack`.

- [ ] **Step 7: Lint**

```bash
cd backend && uv run ruff check . && uv run ruff format --check .
```

Expected: clean. Fix import ordering if isort complains after the `known-first-party` change.

- [ ] **Step 8: Update path references in docs**

```bash
cd /Users/srijavuppala/portfolio/document-copilot/document-copilot
grep -rn "\`retrieval/\|\`assistant/\|\`grounding/\|backend/retrieval\|backend/assistant\|backend/grounding" docs backend/app/retrieval/README.md README.md
```

Rewrite each hit to the `app/` path. In `backend/app/retrieval/README.md` the `assistant/agent.py` reference in the budget table becomes `app/assistant/agent.py`.

- [ ] **Step 9: Commit**

```bash
git add -A
git commit -m "refactor: move assistant, retrieval, grounding under app/ per AGENTS.md

backend/AGENTS.md prescribes app/assistant, app/retrieval, app/grounding.
Sitting at backend/ root meant FastAPI could not import any of them, which
is why app/ was still serving the Phase 0 hardcoded stream. Phase 4 needs
these imports; moving now, while nothing in app/ depends on them, is a
pure rename.

evals/ stays at backend/ root - it is a measurement harness, not part of
the served application. Tests regrouped per package."
```

---

### Task 4: Resolve citations to filing provenance

Implements **P0-1** from [phase-3-plan.md](phase-3-plan.md) and extends it with the marker scheme the Phase 5 UI needs.

`Citation` is `chunk_id` + `quote`. The brief promises citations to "the specific filing and the specific page," and an analyst cannot open a UUID. The data already exists: `ingest/chunker.py:_build_chunk` writes `ticker`, `company`, `fiscal_year`, `filing_type`, `accession_number`, `page`, `page_end`, `section`, `section_label`, and `source_url` into `document_chunks.metadata`, and `SearchResult.metadata` carries it through retrieval into the ledger. Nothing reads it back out.

Provenance is resolved **from the ledger**, never authored by the model — a model-written ticker is an ungrounded claim wearing a metadata field's clothing.

**Files:**
- Modify: `backend/app/assistant/outputs.py`
- Create: `backend/app/assistant/citations.py`
- Modify: `backend/app/assistant/runner.py:47-60` (`GroundedRun`)
- Modify: `backend/app/assistant/instructions.md`
- Modify: `backend/app/assistant/cli.py` (render resolved citations)
- Test: `backend/tests/assistant/test_citations.py`
- Test: `backend/tests/assistant/test_contract.py` (marker/index agreement)

**Interfaces:**
- Consumes: `app.assistant.deps.RetrievedChunkLedger.snapshot() -> tuple[SearchResult, ...]` and `app.retrieval.types.SearchResult.metadata` from Task 3.
- Produces: `CitationSource`, `ResolvedCitation`, `resolve_citations(citations, *, ledger) -> tuple[ResolvedCitation, ...]`, and `GroundedRun.resolved_citations`. Phase 4's streaming layer serializes `ResolvedCitation`; Phase 5 renders `citation_index` as `[n]`.

- [ ] **Step 1: Write the failing test for provenance resolution**

Create `backend/tests/assistant/test_citations.py`:

```python
from __future__ import annotations

from uuid import uuid4

from app.assistant.citations import resolve_citations
from app.assistant.deps import RetrievedChunkLedger
from app.assistant.outputs import Citation
from app.retrieval.types import SearchResult


def _search_result(chunk_id, **overrides):
    metadata = {
        "ticker": "AAPL",
        "company": "Apple Inc.",
        "filing_type": "10-K",
        "fiscal_year": 2024,
        "accession_number": "0000320193-24-000123",
        "page": 28,
        "page_end": 29,
        "section": "Item 7 - Management's Discussion and Analysis",
        "section_label": "item_7",
        "source_url": "https://www.sec.gov/Archives/edgar/data/320193/aapl-20240928.htm",
    }
    metadata.update(overrides)
    return SearchResult(
        chunk_id=chunk_id,
        document_id=uuid4(),
        chunk_index=12,
        chunk_text="Total net sales increased 2% during 2024.",
        score=0.91,
        source="vector",
        metadata=metadata,
    )


def test_resolve_citations_attaches_filing_and_page_from_the_ledger():
    chunk_id = uuid4()
    ledger = RetrievedChunkLedger()
    ledger.record((_search_result(chunk_id),))

    resolved = resolve_citations(
        [Citation(citation_index=1, chunk_id=chunk_id, quote="Total net sales increased 2%")],
        ledger=ledger,
    )

    assert len(resolved) == 1
    source = resolved[0].source
    assert source.ticker == "AAPL"
    assert source.fiscal_year == 2024
    assert source.page == 28
    assert source.page_end == 29
    assert source.section_label == "item_7"
    assert source.edgar_url.startswith("https://www.sec.gov/")
    assert resolved[0].citation_index == 1
    assert resolved[0].quote == "Total net sales increased 2%"


def test_resolve_citations_tolerates_a_chunk_with_no_page_markers():
    chunk_id = uuid4()
    ledger = RetrievedChunkLedger()
    ledger.record((_search_result(chunk_id, page=None, page_end=None),))

    resolved = resolve_citations(
        [Citation(citation_index=1, chunk_id=chunk_id, quote="Total net sales")],
        ledger=ledger,
    )

    assert resolved[0].source.page is None
    assert resolved[0].source.section_label == "item_7"
```

- [ ] **Step 2: Run it and watch it fail**

```bash
cd backend && uv run pytest tests/assistant/test_citations.py -q
```

Expected: `ModuleNotFoundError: No module named 'app.assistant.citations'`.

- [ ] **Step 3: Add `citation_index` and the marker contract to `outputs.py`**

Replace `backend/app/assistant/outputs.py` with:

```python
from __future__ import annotations

import re
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.retrieval.types import FilingScope

CITATION_MARKER_RE = re.compile(r"\[(\d+)\]")


class Citation(BaseModel):
    citation_index: int = Field(
        ge=1, description="1-based index referenced as [n] in the answer prose"
    )
    chunk_id: UUID
    quote: str = Field(min_length=1)


class Answer(BaseModel):
    prose: str = Field(min_length=1)
    citations: list[Citation] = Field(min_length=1)

    @model_validator(mode="after")
    def markers_match_citation_indexes(self) -> Answer:
        # A marker with no citation is an uncited claim; a citation with no marker is
        # evidence the analyst cannot locate in the prose. Both are trust bugs, and
        # PydanticAI turns this ValueError into a model retry.
        markers = {int(match) for match in CITATION_MARKER_RE.findall(self.prose)}
        indexes = {citation.citation_index for citation in self.citations}
        if markers != indexes:
            msg = (
                f"Citation markers in prose {sorted(markers)} do not match citation "
                f"indexes {sorted(indexes)}. Every factual claim needs an [n] marker "
                f"and every citation needs a marker in the prose."
            )
            raise ValueError(msg)
        return self


class InsufficientEvidence(BaseModel):
    what_was_searched: FilingScope
    what_is_missing: str = Field(min_length=1)


GroundedAnswer = Answer | InsufficientEvidence
```

- [ ] **Step 4: Write `citations.py`**

Create `backend/app/assistant/citations.py`:

```python
"""Resolve model citations to filing provenance the analyst can open.

The model emits a chunk id and a quote. Everything else - ticker, fiscal year, page,
EDGAR link - is read out of the ledger, never authored by the model. A model-written
ticker is an ungrounded claim wearing a metadata field's clothing.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from pydantic import BaseModel

from app.assistant.deps import RetrievedChunkLedger
from app.assistant.outputs import Citation


class CitationSource(BaseModel):
    ticker: str
    company: str
    fiscal_year: int
    filing_type: str
    accession_number: str
    section_label: str
    section_title: str
    page: int | None
    page_end: int | None
    edgar_url: str

    def label(self) -> str:
        page = f", p. {self.page}" if self.page is not None else ""
        return f"{self.ticker} FY{self.fiscal_year} {self.filing_type} - {self.section_title}{page}"


class ResolvedCitation(BaseModel):
    citation_index: int
    chunk_id: UUID
    quote: str
    source: CitationSource


def resolve_citations(
    citations: Sequence[Citation],
    *,
    ledger: RetrievedChunkLedger,
) -> tuple[ResolvedCitation, ...]:
    """Attach provenance to each citation.

    Grounding validation has already established that every chunk id is in the ledger,
    so this trusts that guarantee rather than re-checking it.
    """

    by_chunk_id = {result.chunk_id: result for result in ledger.snapshot()}
    return tuple(
        ResolvedCitation(
            citation_index=citation.citation_index,
            chunk_id=citation.chunk_id,
            quote=citation.quote,
            source=_source_from_metadata(by_chunk_id[citation.chunk_id].metadata),
        )
        for citation in sorted(citations, key=lambda item: item.citation_index)
    )


def _source_from_metadata(metadata: dict[str, object]) -> CitationSource:
    page = metadata.get("page")
    page_end = metadata.get("page_end")
    return CitationSource(
        ticker=str(metadata["ticker"]),
        company=str(metadata["company"]),
        fiscal_year=int(metadata["fiscal_year"]),  # type: ignore[arg-type]
        filing_type=str(metadata["filing_type"]),
        accession_number=str(metadata["accession_number"]),
        section_label=str(metadata["section_label"]),
        section_title=str(metadata["section"]),
        page=int(page) if page is not None else None,  # type: ignore[arg-type]
        page_end=int(page_end) if page_end is not None else None,  # type: ignore[arg-type]
        edgar_url=str(metadata["source_url"]),
    )
```

- [ ] **Step 5: Run the citation tests**

```bash
cd backend && uv run pytest tests/assistant/test_citations.py -q
```

Expected: `2 passed`.

- [ ] **Step 6: Write the failing test for `GroundedRun.resolved_citations`**

Add these three imports to the **top** of `backend/tests/assistant/test_citations.py`, beside the existing ones (ruff's E402 rejects mid-file imports):

```python
from app.assistant.outputs import Answer, Citation, InsufficientEvidence
from app.assistant.runner import GroundedRun
from app.retrieval.types import FilingScope, SearchResult
```

That replaces the two narrower import lines already there. Then append the tests:

```python
def test_grounded_run_exposes_resolved_citations():
    chunk_id = uuid4()
    ledger = RetrievedChunkLedger()
    ledger.record((_search_result(chunk_id),))
    answer = Answer(
        prose="Apple's net sales grew 2% in FY2024 [1].",
        citations=[
            Citation(citation_index=1, chunk_id=chunk_id, quote="Total net sales increased 2%")
        ],
    )

    run = GroundedRun(result=answer, ledger=ledger, scope=FilingScope())

    assert len(run.resolved_citations) == 1
    assert run.resolved_citations[0].source.ticker == "AAPL"


def test_grounded_run_resolves_no_citations_for_a_refusal():
    run = GroundedRun(
        result=InsufficientEvidence(
            what_was_searched=FilingScope(), what_is_missing="no 2026 filings"
        ),
        ledger=RetrievedChunkLedger(),
        scope=FilingScope(),
    )

    assert run.resolved_citations == ()
```

- [ ] **Step 7: Run it and watch it fail**

```bash
cd backend && uv run pytest tests/assistant/test_citations.py -q
```

Expected: `AttributeError: 'GroundedRun' object has no attribute 'resolved_citations'`.

- [ ] **Step 8: Add the property to `GroundedRun`**

In `backend/app/assistant/runner.py`, add the import:

```python
from app.assistant.citations import ResolvedCitation, resolve_citations
```

and add this property to the `GroundedRun` dataclass, after `retrieved_chunks`:

```python
    @property
    def resolved_citations(self) -> tuple[ResolvedCitation, ...]:
        if not isinstance(self.result, Answer):
            return ()
        return resolve_citations(self.result.citations, ledger=self.ledger)
```

- [ ] **Step 9: Run the citation tests**

```bash
cd backend && uv run pytest tests/assistant/test_citations.py -q
```

Expected: `4 passed`.

- [ ] **Step 10: Write the failing test for marker/index agreement**

Append to `backend/tests/assistant/test_contract.py`:

```python
import pytest
from pydantic import ValidationError

from app.assistant.outputs import Answer, Citation


def test_answer_rejects_a_marker_with_no_matching_citation():
    with pytest.raises(ValidationError, match="do not match"):
        Answer(
            prose="Net sales grew [1] and margin widened [2].",
            citations=[Citation(citation_index=1, chunk_id=uuid4(), quote="grew")],
        )


def test_answer_rejects_a_citation_with_no_marker_in_the_prose():
    with pytest.raises(ValidationError, match="do not match"):
        Answer(
            prose="Net sales grew.",
            citations=[Citation(citation_index=1, chunk_id=uuid4(), quote="grew")],
        )


def test_answer_accepts_matching_markers_and_indexes():
    answer = Answer(
        prose="Net sales grew [1] and margin widened [2].",
        citations=[
            Citation(citation_index=1, chunk_id=uuid4(), quote="grew"),
            Citation(citation_index=2, chunk_id=uuid4(), quote="widened"),
        ],
    )

    assert len(answer.citations) == 2
```

Add `from uuid import uuid4` to that file's imports if it is not already there.

- [ ] **Step 11: Run the whole fast suite**

```bash
cd backend && uv run pytest -m "not integration" -q
```

Expected: all green. Existing `Answer(...)` and `Citation(...)` constructions in `tests/grounding/test_validator.py`, `tests/assistant/test_runner.py`, and `tests/assistant/test_contract.py` will fail on the new `citation_index` field and marker rule — fix each by adding `citation_index=1` (2, 3, …) and `[1]` markers to the prose. That is the contract change doing its job.

- [ ] **Step 12: Teach the model the marker scheme**

Append to `backend/app/assistant/instructions.md`:

```markdown
## Citations

Number your citations from 1 and reference each one in the prose as `[n]`, placed
immediately after the claim it supports. Every factual claim carries a marker, and
every citation you emit appears as a marker in the prose — an answer whose markers and
citation indexes disagree is rejected.

Cite by `chunk_id` and a `quote` copied **verbatim** from that chunk. Do not write the
company name, fiscal year, page number, or filing URL into a citation — those are read
from the chunk you cited, and anything you write there is discarded.
```

- [ ] **Step 13: Render resolved citations in the CLI**

`cli.py` prints `run.result.model_dump_json(indent=2)`, so citations render as bare UUIDs. In `backend/app/assistant/cli.py`, insert this directly after that `print(...)` line and before the stderr summary:

```python
    for citation in run.resolved_citations:
        print(f"\n[{citation.citation_index}] {citation.source.label()}")
        print(f'    "{citation.quote}"')
        print(f"    {citation.source.edgar_url}")
```

Expected output shape for a cited answer:

```text
[1] AAPL FY2024 10-K - Item 7 - Management's Discussion and Analysis, p. 28
    "Total net sales increased 2%"
    https://www.sec.gov/Archives/edgar/data/320193/aapl-20240928.htm
```

- [ ] **Step 14: Run the fast suite and lint**

```bash
cd backend && uv run pytest -m "not integration" -q && uv run ruff check . && uv run ruff format --check .
```

Expected: all green, lint clean.

- [ ] **Step 15: Commit**

```bash
git add -A
git commit -m "feat: resolve citations to filing, section, page, and EDGAR link

Closes P0-1 from docs/phase-3-plan.md. The brief promises citations to the
specific filing and page; Citation carried only a chunk_id and a quote, and
an analyst cannot open a UUID.

The data already existed - ingest/chunker.py writes ticker, fiscal_year,
page, section, and source_url into document_chunks.metadata, and it rides
through SearchResult into the ledger. resolve_citations() reads it back out.
Provenance comes from the ledger, never from the model.

Adds citation_index and an [n] marker contract enforced by a model
validator, so Phase 5 has something to anchor inline citations to."
```

---

### Task 5: Run the evals that have never been run

[phase-3-plan.md](phase-3-plan.md) Part 1: "`evals/run_answers.py` has never been run. There is no eval output anywhere in the repo." Everything above is unverified against the live corpus. This task produces the first number.

**Files:**
- Create: `backend/evals/reports/.gitkeep`
- Modify: `.gitignore` (ignore report payloads, keep the directory)
- Modify: `docs/todo.md` (record the measured result)

**Interfaces:**
- Consumes: everything from Tasks 1–4.
- Produces: `backend/evals/reports/answers-<date>.json`, and a known pass/fail count against the ten golden questions.

- [ ] **Step 1: Confirm the corpus is present and embedded**

```bash
cd backend && uv run python -m evals.smoke_retrieval
```

Expected: `25 documents, 1547 chunks, 1547 embedded`, with full-text, section-filter, scope-filter, and unknown-section checks `[ok]`. If the vector lines say `[skip] embeddings unavailable`, the OpenAI key or billing is the blocker — fix that before Step 3, since `run_answers` needs it.

- [ ] **Step 2: Re-confirm retrieval still passes after the Task 3 move**

```bash
cd backend && uv run python -m evals.run_retrieval --k 50
```

Expected: all ten golden questions pass at `partition_coverage == 1.0`, matching the result recorded in `app/retrieval/README.md`. A regression here means the package move broke something the unit tests do not cover.

- [ ] **Step 3: Create the reports directory and ignore its payloads**

```bash
cd /Users/srijavuppala/portfolio/document-copilot/document-copilot
mkdir -p backend/evals/reports
touch backend/evals/reports/.gitkeep
```

Append to `.gitignore`:

```gitignore
backend/evals/reports/*
!backend/evals/reports/.gitkeep
```

- [ ] **Step 4: Run the answer evals for the first time**

This spends model tokens and takes minutes. `--output` writes after each question so a mid-run failure keeps completed work.

```bash
cd backend && uv run python -m evals.run_answers --output evals/reports/answers-$(date +%Y-%m-%d).json
```

- [ ] **Step 5: Read the summary honestly**

```bash
cd backend && uv run python -c "
import json, pathlib, sys
path = sorted(pathlib.Path('evals/reports').glob('answers-*.json'))[-1]
report = json.loads(path.read_text())
print(json.dumps({k: v for k, v in report.items() if k != 'questions'}, indent=2))
for q in report['questions']:
    print(f\"  q{q['id']:>2}  {'PASS' if q['pass'] else 'FAIL'}  {q['outcome']}\")
"
```

Record `all_passed`, `grounding_failures`, `citation_errors`, `insufficient_evidence`, and `run_errors`. Expect failures — that is the point of running it. Question 10 should report `InsufficientEvidence`; anything else answering `InsufficientEvidence` is a real finding.

- [ ] **Step 6: Write the measured result into `docs/todo.md`**

Under `## Phase 3 - Grounded Answer Generation`, replace the four unchecked "Done when" boxes with the measured truth. Check only what the report actually shows, and add a line naming the report file, for example:

```markdown
Done when:

- [x] The ten brief questions answer or refuse correctly from the CLI.
- [x] Every citation points to a retrieved chunk.
- [x] Every quote is found inside the cited chunk.
- [x] An unanswerable question returns `InsufficientEvidence`.

First measured run: `backend/evals/reports/answers-2026-08-30.json` —
10/10 passed, 0 grounding failures, 0 citation errors.
```

If the run did not pass, leave the boxes unchecked and record the actual numbers instead. An unchecked box with a number beside it is worth more than a checked box with nothing behind it.

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "test: first measured run of the grounded-answer evals

evals/run_answers.py had never been executed, so all of Phase 3 was
unverified. Records the measured result in docs/todo.md and adds
backend/evals/reports/ for report output."
```

- [ ] **Step 8: Push**

```bash
git push
```

---

## After this plan

**Immediately next — [phase-3-plan.md](phase-3-plan.md) Part 4, steps 2–8.** Task 4 above closed P0-1. Still open, in that plan's own order:

| Item | What |
| ---- | ---- |
| P0-2 | `GroundingFailure` inferred from an exception that means many things |
| P0-3 | Nothing checks the *answer* covers the partitions the question spans |
| P1-4 | A quote can be satisfied by the synthetic chunk header |
| P1-5 | No minimum quote substance |
| P1-6 | `what_was_searched` is model-authored and unverified |
| P2-7 | Advice refusal is structurally unrepresentable |
| P2-8 | Question 10's expected shape contradicts the brief |
| P3-9 | The runner is sync and history-free — Phase 4 needs async |

P3-9 is the one to sequence deliberately: Phase 4's streaming layer needs an async runner with message history, so doing it last in Phase 3 avoids writing the sync version twice.

**Then a separate plan for Phase 4 (wire the assistant to the API).** That plan should decide, task zero, how much of `daveebbelaar/document-copilot@development` to adopt. Worth reading before writing it:

| Upstream file | Why |
| ---- | ---- |
| `app/chat/orchestrator.py` | Coordinates agent → validate → stream → persist |
| `app/chat/streaming.py` | AI SDK-compatible SSE, including a `CitationPart` |
| `app/chat/messages.py` | AI SDK message format ↔ `chat_messages` rows |
| `app/schemas/chat.py` | `UIMessage`, `CitationPart`, `StatusPart` wire types |
| `app/database/chats.py` | Thread CRUD, ownership checks, `append_grounded_turn` |

Adopt that structure; keep our retrieval, grounding, and evals, which are stronger than the reference's. Check the PydanticAI 1.x → 2.x API delta before porting any agent code — we are on 2.33.0, upstream is on 1.104.0.

**Then a separate plan for Phase 5 (analyst UI).** `frontend/src` is 19 files against upstream's 71. `SourcePassageSheet.tsx`, `CitationMarker.tsx`, `CitationChip.tsx`, and `useChatTransport.ts` are the ones that pay off, and they consume exactly the `citation_index` + `[n]` marker contract Task 4 established.

**Deliberately not in this plan:** upstream's `ingest/sec_tables.py` XBRL fact extraction and the `document_tables` model. It is a genuine upgrade — structured, unit-aware numerics beside the Markdown — but `ingest/parser.py` already produces clean tables, so this is an accuracy improvement to make *after* the evals say table questions are where answers are failing, not before.
