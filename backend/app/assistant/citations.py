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
