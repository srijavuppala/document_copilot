# Build plan & architecture recommendations

Companion to [architecture.md](architecture.md), which describes the *target* system. This document covers **how to get there**: what order to build in, why, and seven places where I'd change or sharpen the design before writing code.

The checklist form of this plan lives in [todo.md](todo.md).

---

## Part 1 — Build order

### The recommendation: risk-first, not layer-first

`architecture.md` closes with a 13-step sequence that builds auth → streaming → UI → ingestion → retrieval → agent → grounding. That is a reasonable *layer* order and a poor *risk* order. It defers the only genuinely uncertain work — can we retrieve well enough to answer the brief's questions? — until after everything else is built on top of it.

Invert it. The proposed order:

| Phase | What | Why here |
| ----- | ---- | -------- |
| **0** | Foundations + walking skeleton | Prove the pipe end-to-end while it's cheap. One day. |
| **1** | Corpus → citable chunks | The hardest, least-known work. Zero UI needed. |
| **2** | Retrieval + evaluation harness | Where the product succeeds or fails. Measurable. |
| **3** | Grounded answer generation | Now testable against the brief's 10 questions. |
| **4** | Wire it to the API | Replaces the Phase 0 stub with the real thing. |
| **5** | The analyst UI | Low risk, high polish payoff. |
| **6** | Ship + pilot instrumentation | Makes the definition of done measurable. |

### Why a walking skeleton first (Phase 0)

Phases 1–3 have no frontend. That risks a big-bang integration at the end, and the fiddliest integration here is the AI SDK streaming wire format — discovering it's wrong in week five is painful.

So Phase 0 builds the thinnest possible end-to-end slice: log in with a Supabase email → type a message → watch a **hardcoded** reply stream into the chat. No retrieval, no LLM. That de-risks integration in a day. Phases 1–3 then develop the real intelligence behind a CLI, and Phase 4 swaps the stub out.

Best of both: integration risk killed early and cheaply, value risk killed deeply and next.

### Why the backend leads

The frontend is a chat window with a source panel. There is very little unknown in it. Every hard question in this project — page-accurate citations, cross-document coverage, refusal behaviour, hallucination prevention — lives in the backend and can be driven entirely from a CLI. Build it there, where the feedback loop is a second long and there's no browser in the way.

### Scale check, so you can calibrate effort

25 filings, roughly 2M tokens total. At `text-embedding-3-small` pricing that is **under ten cents to embed the entire corpus**, producing an estimated 3,000–5,000 chunks. (Measure it; don't trust the estimate.)

Two consequences worth internalizing:

- **Re-ingest freely.** You will re-chunk five times while tuning. Make ingestion idempotent and cheap to re-run, and never treat it as precious.
- **This is a small corpus.** A few thousand rows means you can afford generous retrieval (k=50+) and per-partition queries without performance concern. Add the HNSW index because it's cheap, but don't spend a minute tuning it — at this row count an exact scan is already fast.

---

## Part 2 — Seven recommended changes to the architecture

### 1. Partitioned retrieval with quotas — the most important change

**Problem.** Six of the brief's ten questions are cross-document comparisons. Question 8 asks to compare capex across four companies; question 1 asks how Apple's revenue mix moved across five fiscal years. Top-k hybrid retrieval over the whole corpus returns the *k most similar chunks*, which for these questions clusters hard into one or two filings. The model then answers confidently about "the trend" having seen two of five years. That is exactly the failure mode the client brief says kills the product.

RRF does not fix this. Fusing two ranked lists that are both concentrated in one filing yields a concentrated result.

**Fix.** Make retrieval scope-aware. The agent declares a *scope*, and the retriever guarantees balanced coverage across the partitions in that scope:

```python
class FilingScope(BaseModel):
    tickers: list[str] | None = None        # None = all five
    fiscal_years: list[int] | None = None   # None = all available
    sections: list[str] | None = None       # "Item 1A", "Item 7", ...

async def search_filings(query: str, scope: FilingScope, k: int = 24) -> list[SourcePassage]:
    ...
```

When a scope names N partitions (ticker × fiscal year), the retriever runs the hybrid query **once per partition with a quota of roughly k/N**, then merges. A five-year Apple question retrieves ~5 passages from each of the five filings instead of 24 from whichever year happens to embed closest.

Put the quota logic in the retriever, not in the agent. Letting the agent loop N times works but costs N round trips and lets it forget a year. The retriever can guarantee coverage; a prompt cannot.

This also gives you a clean answer to "how do we know the answer is complete" — you can report which partitions returned nothing, and the agent can say so.

### 2. Verbatim-quote validation, not just ID matching

`architecture.md` says every citation must map to a retrieved passage. That check catches a model citing a document it never saw, but it does **not** catch the more common failure: citing a real chunk while paraphrasing it into something the chunk doesn't say.

Require the model to emit both a `chunk_id` and a **verbatim quote**, then validate two things:

1. `chunk_id` is in the set retrieved *for this request*
2. the quote, after normalization, is a **substring** of that chunk's text

Normalize before comparing — SEC HTML is full of non-breaking spaces, curly quotes, soft hyphens, and collapsed whitespace. Casefold, normalize Unicode to NFKC, collapse runs of whitespace, and straighten quotes on both sides.

The substring check is the strong one. It makes "supported by the corpus" mechanically verifiable instead of a matter of trust, and it's about thirty lines of code.

### 3. Refusal as a typed output, not a flag

Brief question 10 explicitly tests whether the bot refuses to over-infer. Treat that as a first-class result rather than an `answer` string with an `insufficient_evidence: true` field beside it — a boolean invites the model to set the flag *and* write a confident answer anyway.

```python
class Answer(BaseModel):
    prose: str
    citations: list[Citation]        # min_length=1, enforced by the schema

class InsufficientEvidence(BaseModel):
    what_was_searched: FilingScope
    what_is_missing: str

GroundedAnswer = Answer | InsufficientEvidence
```

PydanticAI supports union output types. Making these structurally exclusive means an unsupported answer is *unrepresentable*, and the `min_length=1` on citations means the uncited-answer case can't be constructed at all. Encoding the contract in types beats encoding it in prompt text.

Telling the analyst *what was searched* when refusing is also the difference between a useless "I don't know" and a useful one.

### 4. Citation anchoring — how to actually get a page number

The brief promises citations to "the specific filing and the specific page." HTML filings have no pages, and `architecture.md` doesn't say how to bridge that. It's worth solving deliberately, because a wrong page number is a trust bug.

**Page numbers.** Modern 10-K HTML does carry print pagination: elements styled `page-break-before:always` or `page-break-after:always`, and top-level `<hr>` separators. Walk the document, increment a counter at each marker, and tag every text node with the page it falls on.

**Validate it.** Every 10-K opens with a table of contents listing page numbers for each Item. Cross-check your computed page for Item 1A / Item 7 / Item 8 against what the TOC claims. That's a free, automatic correctness check on the whole approach, and it should be a test.

Be honest about the limits: pagination fidelity varies by filer. Where markers are absent, fall back to citing by Item section and always include the EDGAR deep link, which is exact regardless.

**Sections.** 10-Ks follow a canonical structure (Item 1 Business, Item 1A Risk Factors, Item 7 MD&A, Item 8 Financial Statements). Extract it with heading regexes. This pays off twice: it gives citations a human-meaningful label, and it gives retrieval the `sections` filter that makes question 6 ("which companies changed risk-factor language") tractable — filter to Item 1A across all 25 filings rather than hoping semantic search finds risk language.

### 5. An evaluation harness, built before the UI

`architecture.md` has no evaluation story. For a product whose stated definition of done is a trust judgement by five senior analysts, that's the biggest gap after retrieval scope.

The brief hands you a free golden set: **its ten example questions are the acceptance suite.** Build `backend/evals/` in Phase 2, before any real UI:

- For each question, hand-label the filings (and ideally sections) that a correct answer *must* draw on.
- Measure **recall@k** — did retrieval surface the required sources? — and **partition coverage**, did it hit every company/year the question spans?
- In Phase 3, add a grounding pass: every citation resolves, every quote validates, and question 10 refuses.

This turns "is retrieval good enough yet?" from a vibe into a number, which is the only way to know when to stop tuning chunk size and start building UI. Run it from a CLI, not pytest — it costs API calls and takes minutes.

### 6. Chunking rules that survive financial tables

Half the brief's questions are answered by tables — segment revenue, operating income by segment, capex. Generic recursive character chunking splits tables mid-row and produces chunks of context-free numbers that embed badly and cite worse.

Three rules:

- **Never split a table.** If a table exceeds the target size, keep it whole and oversized.
- **Prepend context to every chunk.** Company, fiscal year, and Item section as a header line inside the chunk text. A chunk reading "Services 96,169 85,200" is useless in isolation and embeds poorly; the same chunk headed "Apple Inc. — FY2024 10-K — Item 8" is retrievable and citable.
- **Chunk within section boundaries**, not across them, so every chunk has exactly one section label.

Target 700–900 tokens with modest overlap, then let the Phase 2 eval numbers tell you whether to move it.

### 7. Ingestion idempotency, and a note on dependencies

Store a content hash per source document and make re-ingestion a no-op when nothing changed, a clean replace when it did. You will re-chunk repeatedly; a pipeline that only works on an empty database will cost you hours.

On the HTML parser, given the repo's dependency policy: parsing is explicitly on the sanctioned list, so use `lxml` for the DOM. But do **not** reach for a generic `html2text`-style converter — they flatten tables and discard exactly the page-break markers and structure this design depends on. Write the Markdown normalizer yourself against the DOM. That's the "would be reinvention of a standard?" test coming out on the side of writing it: the standard converters actively destroy what we need.

If the hand-rolled parser stalls on a filer's quirks, a purpose-built SEC parsing library is a reasonable fallback — justify it in the commit message per `AGENTS.md`.

---

## Part 3 — Things to deliberately defer

- **RLS policies.** Authorization is enforced in FastAPI, which is the only thing holding the service-role key. RLS is worthwhile defense-in-depth, but it's a Phase 6 item, not a Phase 0 one. Don't let it eat early time.
- **HNSW tuning.** See the scale note above. Create the index, move on.
- **Reranking.** Tempting, but measure first. With partitioned retrieval and a corpus this small, you may not need it. If Phase 2 recall numbers say otherwise, add it then.
- **10-Qs.** The brief's constraints mention 10-Ks and 10-Qs; the sample corpus and all ten questions are 10-K only. Ship 10-Ks.

## One gap to fix first

`backend/pyproject.toml` has `dependencies = []` and **no `[build-system]` section** — but `docs/guides/backend-setup.md` states that `from app...` imports work because `backend/app` is installed as an editable package via hatch wheel config. That config doesn't exist yet. Add it in Phase 0, before the import style becomes load-bearing.
