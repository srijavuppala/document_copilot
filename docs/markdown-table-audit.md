# Markdown Table Conversion Audit

Date: 2026-08-30

Scope: 25 SEC 10-K HTML filings in `data/downloads` and their converted Markdown
counterparts in `data/markdown`.

## Summary

Docklane/Docling successfully produced a Markdown file for every downloaded HTML
filing, and the sampled financial values I checked were present in the Markdown.
However, the table conversion is noisy enough that these files should be cleaned
before retrieval/chunking. The main problem is not missing values; it is table
shape fidelity.

## Checks Performed

- Verified `data/markdown/manifest.json` lists 25 converted filings.
- Verified every manifest entry has a source HTML file and converted Markdown file.
- Parsed HTML tables with BeautifulSoup/lxml and Markdown pipe tables with a local
  parser.
- Compared structural table counts across all 25 filing pairs.
- Ran a deterministic random sample of 20 meaningful HTML tables across the corpus
  and checked whether sampled row labels and numeric values appeared in Markdown.
- Manually checked representative financial statement tables for AAPL, AMZN,
  GOOGL, MSFT, and NVDA 2025 filings.

## Results

- All 25 converted Markdown files exist.
- Across the corpus, I found 2,709 HTML tables and 2,699 Markdown tables.
- Table counts matched exactly for AAPL, AMZN, GOOGL, and NVDA.
- MSFT had two fewer Markdown tables than HTML tables in each sampled year:
  2021, 2022, 2023, 2024, and 2025.
- The 20-table random sample found the sampled table content present in Markdown.
  One Amazon 2023 sample differed only by apostrophe normalization:
  `Stockholders'` in Markdown vs curly apostrophe in HTML.
- Representative financial statement values were preserved, including:
  - AAPL 2025: total net sales 416,161; 391,035; 383,285 and net income 112,010;
    93,736; 96,995.
  - MSFT 2025: total revenue 281,724; 245,122; 211,915.
  - NVDA 2025: revenue 130,497; 60,922; 26,974 and net income 72,880; 29,760;
    4,368.
  - GOOGL 2025: revenues 307,394; 350,018; 402,836 and net income 73,795;
    100,118; 132,170.
  - AMZN 2025: consolidated net sales 637,959 and 716,924 in the net sales table.

## Issues Found

1. Repeated headers and labels

   Many Markdown tables repeat row labels and headers two or three times because
   SEC HTML tables use layout columns and colspans. Example: AAPL/NVDA/GOOGL rows
   often begin with `Revenue | Revenue | Revenue` or
   `Total net sales | Total net sales | Total net sales`.

2. Excess blank spacer cells

   The converted Markdown tables are dominated by blank cells. Across the corpus,
   about 56.6% of Markdown table cells were empty.

3. Duplicate numeric values

   Many numeric cells are repeated in adjacent columns. Across the corpus, about
   45.2% of adjacent non-empty Markdown table cells were duplicates. This is most
   visible in AAPL, AMZN, GOOGL, and NVDA filings.

4. Empty layout tables

   I found 60 likely empty layout tables in the Markdown output. These appear to
   be SEC spacing/signature/cover-page layout artifacts rather than meaningful
   financial tables.

5. HTML entities remain

   The Markdown files contain 577 literal `&amp;` entities across the corpus. This
   is not a financial correctness issue, but it can degrade retrieval/search
   quality and user-facing citations.

## Recommendation

Do not ingest the raw converted Markdown tables as-is. The values appear mostly
intact in the quick audit, but the table shape is noisy enough to confuse retrieval
and answer generation.

Before ingestion, add a cleanup pass that:

- removes fully empty layout tables;
- collapses repeated adjacent label/header cells;
- removes all-empty spacer columns;
- joins isolated currency-symbol columns with their numeric value when possible;
- decodes basic HTML entities such as `&amp;`;
- preserves original source path and line/table metadata for traceability.

After cleanup, rerun this audit on the cleaned Markdown and add focused tests for
the representative financial statement tables above.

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
