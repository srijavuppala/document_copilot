from __future__ import annotations

from uuid import uuid4

from app.assistant.citations import resolve_citations
from app.assistant.deps import RetrievedChunkLedger
from app.assistant.outputs import Answer, Citation, InsufficientEvidence
from app.assistant.runner import GroundedRun
from app.retrieval.types import FilingScope, SearchResult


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
        [
            Citation(
                citation_index=1,
                chunk_id=chunk_id,
                quote="Total net sales increased 2%",
            )
        ],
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


def test_grounded_run_exposes_resolved_citations():
    chunk_id = uuid4()
    ledger = RetrievedChunkLedger()
    ledger.record((_search_result(chunk_id),))
    answer = Answer(
        prose="Apple's net sales grew 2% in FY2024 [1].",
        citations=[
            Citation(
                citation_index=1,
                chunk_id=chunk_id,
                quote="Total net sales increased 2%",
            )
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
