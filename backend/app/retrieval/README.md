# `app/retrieval/` — how filings get found

This package answers one question: *given a natural-language query and a filing scope,
which chunks should the assistant read?*

It never generates SQL from model output, never calls an LLM, and never decides what to
say. It ranks chunks and reports what it could not find.

---

## The core problem this design solves

Six of the ten questions in the client brief are cross-document comparisons — "compare
capex across four companies", "how did Apple's revenue mix move across five years".

Plain top-k search fails these in a way that looks like success. Ask for the 20 most
similar chunks about capex and you get 20 chunks from *Microsoft*, because Microsoft's
capex language happens to match best. The model then writes a confident comparison of
four companies having seen one. Nothing errors. The answer is just wrong.

Fusing two rankers does not fix it: fusing two Microsoft-heavy lists gives a
Microsoft-heavy list.

**The fix is to make coverage structural rather than hoping ranking delivers it.** The
scope is split into ticker × fiscal-year partitions, retrieval runs *once per
partition* with its own budget, and every partition that produced a result is
guaranteed a slot in the output before ranking fills the remainder.

---

## Pipeline

```mermaid
flowchart TD
    Q["query + FilingScope"] --> N["FilingScope.normalized()<br/>tickers upper, years sorted,<br/>sections resolved to labels"]
    N -->|unknown section| ERR["raise UnknownSectionError<br/>never filter to zero rows"]
    N --> P["split into partitions<br/>ticker x fiscal_year"]
    P --> B["per-partition budget<br/>max(5, ceil(max(k,50) / partitions))"]

    B --> LOOP{"for each partition"}

    LOOP --> V["vector_search<br/>pgvector cosine, HNSW"]
    LOOP --> F["full_text_search<br/>plainto_tsquery + ts_rank_cd, GIN"]

    V --> RRF["reciprocal rank fusion<br/>1 / (60 + rank)"]
    F --> RRF

    RRF --> EMPTY{"any results?"}
    EMPTY -->|no| MISS["record in missing_partitions"]
    EMPTY -->|yes| POOL["add to candidate pool"]

    MISS --> MERGE
    POOL --> MERGE["merge across partitions"]

    MERGE --> FLOOR["partition floor:<br/>reserve slot 1 per covered partition,<br/>then fill by fused rank up to k"]
    FLOOR --> OUT["RetrievalResponse<br/>results + missing_partitions"]

    style ERR fill:#5b2333,stroke:#c66,color:#fff
    style MISS fill:#5a4a1f,stroke:#ca3,color:#fff
    style OUT fill:#1f4a3a,stroke:#3c9,color:#fff
```

The two searches run against the **same** chunks with the **same** scope filter applied
inside each SQL query — the filter is never applied afterward in Python, so a partition
budget of 5 means 5 chunks *from that partition*, not 5 chunks filtered down to 2.

---

## Files

| File | Responsibility |
| ---- | -------------- |
| `sections.py` | The five valid section labels, alias resolution, and the guard that raises on anything else. |
| `types.py` | `FilingScope`, `SearchResult`, `RetrievalResponse`. `FilingScope.normalized()` is where section resolution happens. |
| `queries.py` | The two SQL queries plus chunk reads. The only place that touches the database. |
| `fusion.py` | Reciprocal rank fusion. Pure Python, no I/O. |
| `retriever.py` | `DocumentRetriever` — partitioning, budgets, the partition floor, and neighbor reads. |

---

## Defaults, and why each one is what it is

### Retrieval budget

| Setting | Value | Where | Why |
| ------- | ----- | ----- | --- |
| `k` (library default) | `10` | `DocumentRetriever.search_filings` | Conservative default for direct calls. |
| `k` (agent tool) | `20` | `app/assistant/agent.py` | Enough context for a multi-part answer without flooding the prompt. |
| `k` (evals) | `50` | `evals/run_retrieval.py` | Measurement wants headroom; all ten questions pass here. |
| `MIN_TOTAL_CANDIDATES` | `50` | `retriever.py` | Retrieve at least 50 candidates *regardless of `k`*, so a small `k` still gets a well-covered pool to rank. |
| `MIN_PARTITION_RESULTS` | `5` | `retriever.py` | A floor so a 25-partition query still gets 5 per partition instead of `ceil(50/25) = 2`. |

The per-partition budget is:

```
max(5, ceil(max(k, 50) / partition_count))
```

Worked example — question 6 spans 5 tickers × 5 years = **25 partitions**:
`ceil(50/25) = 2`, which the floor lifts to **5**. So 25 SQL query pairs, 125 candidate
chunks, fused down to `k`.

### Ranking

| Setting | Value | Why |
| ------- | ----- | --- |
| RRF `rank_constant` | `60` | The standard published value. Damps the top-rank advantage so one ranker cannot dominate. |
| Vector distance | cosine | Matches the HNSW index (`vector_cosine_ops`) and the embedding model. |
| Vector score | `1 / (1 + distance)` | Turns "lower is better" distance into "higher is better" score. Only the *order* feeds RRF. |
| Full-text | `plainto_tsquery('english')` + `ts_rank_cd` | `plainto_tsquery` takes raw user text safely; `ts_rank_cd` accounts for term proximity. |

RRF only reads **rank position**, never the raw scores — which is the point. A cosine
score of 0.83 and a `ts_rank_cd` of 4.7 are not comparable quantities, so the two lists
are combined by position instead.

### Reading chunks

| Setting | Value | Why |
| ------- | ----- | --- |
| `read_surrounding_chunks(window=…)` | default `1`, hard cap `2` | Recovers a table or sentence split across a chunk boundary. Capped so the agent cannot pull a whole filing in one call. |

### Embeddings (owned by `ingest/`, used here)

| Setting | Value |
| ------- | ----- |
| Model | `text-embedding-3-small` |
| Dimensions | `1536` (must match the `vector(1536)` column) |
| Batch size | `64` |

### Indexes

| Index | Type | Column |
| ----- | ---- | ------ |
| `ix_document_chunks_embedding_hnsw` | HNSW `vector_cosine_ops` | `embedding` |
| GIN | GIN | `search_vector` (generated `tsvector`) |
| GIN | GIN | `metadata` (JSONB) |

HNSW is deliberately **untuned**. At 1547 rows an exact scan is already fast; tuning it
would be effort spent where there is no problem.

---

## Sections — the one trap worth knowing

`document_chunks.metadata->>'section_label'` holds exactly five values:

| Label | Filing section |
| ----- | -------------- |
| `item_1` | Item 1 — Business |
| `item_1a` | Item 1A — Risk Factors |
| `item_7` | Item 7 — Management's Discussion and Analysis |
| `item_7a` | Item 7A — Quantitative and Qualitative Disclosures |
| `item_8` | Item 8 — Financial Statements and Supplementary Data |

Anything else matches **zero rows**. Early on this was a live bug: `normalized()` only
lowercased, so `"Item 1A"` became `"item 1a"`, matched nothing, and the agent reported
*"no evidence in the filings"* — a confident, typed, completely wrong refusal.

Three layers now prevent that:

1. **Aliases resolve.** `Item 1A`, `item1a`, `ITEM 1A`, `Risk Factors`, and the full
   title `Item 1A - Risk Factors` all become `item_1a`.
2. **Unknown values raise** `UnknownSectionError` instead of filtering to nothing. The
   agent tool converts it to a `ModelRetry`, so the model sees the valid vocabulary and
   corrects itself.
3. **The tool schema is an enum**, so the model is shown the five values up front.

`Item 10` is explicitly guarded — it starts with the `item1` prefix but must not
collapse into `item_1`.

---

## `missing_partitions` — absence as data

If a partition returns nothing, that fact is *reported*, not silently dropped:

```python
RetrievalResponse(results=..., missing_partitions=(("NVDA", 2021),))
```

This is what lets the assistant say "I found nothing for NVIDIA FY2021" instead of
generalizing a five-year trend from four years. The eval report separates two cases
that look identical from the outside:

- `missing_partitions` — required, but absent from the final ranked results.
- `empty_partitions` — the partition returned nothing at all, so it likely has no
  chunks rather than having lost a ranking contest.

---

## Checking it works

```bash
uv run python -m evals.smoke_retrieval        # seconds
```

```
  [ok  ] corpus: 25 documents, 1547 chunks, 1547 embedded
  [ok  ] full-text search: 10 results for 'revenue', top score 4.7000
  [ok  ] section filter: 10 results, all item_1a (alias 'Item 1A' resolved)
  [ok  ] scope filter: 10 results, all AAPL FY2024
  [ok  ] unknown section guard: 'Item 12' raises as expected
  [skip] vector search: embeddings unavailable: OpenAI account not active (billing)
  [skip] hybrid retriever: embeddings unavailable: OpenAI account not active (billing)
```

**Full-text search, section filtering, and scope filtering are pure Postgres and need
no model API.** Only the vector half needs OpenAI, so when embeddings are unavailable
those stages report `skip` with the reason and the rest still genuinely pass or fail.
`--skip-vector` skips them deliberately; `--query` changes the probe term.

The full measurement, which does need embeddings:

```bash
uv run python -m evals.run_retrieval --k 50
```

Last full run: all ten golden questions pass, every one at `partition_coverage == 1.0`.

---

## Extending it

- **Adding a section** means a new label in `sections.py`, aliases for it, *and* an
  ingestion change so chunks actually carry it. Retrieval alone cannot add one.
- **Do not add a reranker** to fix an answer-quality problem before confirming
  retrieval is the cause — run the evals first. Retrieval currently passes at `k=50`.
- **Do not move scope filtering into Python.** It belongs in the SQL `WHERE` clause, or
  per-partition budgets stop meaning what they say.
