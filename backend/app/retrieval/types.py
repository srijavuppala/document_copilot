from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from app.retrieval.sections import resolve_section_label


@dataclass(frozen=True)
class FilingScope:
    tickers: tuple[str, ...] = ()
    fiscal_years: tuple[int, ...] = ()
    sections: tuple[str, ...] = ()

    def normalized(self) -> FilingScope:
        return FilingScope(
            tickers=tuple(sorted({ticker.upper() for ticker in self.tickers})),
            fiscal_years=tuple(sorted(set(self.fiscal_years))),
            sections=tuple(
                sorted({resolve_section_label(section) for section in self.sections})
            ),
        )


@dataclass(frozen=True)
class SearchResult:
    chunk_id: UUID
    document_id: UUID
    chunk_index: int
    chunk_text: str
    score: float
    source: str
    metadata: dict[str, object] = field(default_factory=dict)

    @property
    def partition_key(self) -> tuple[str | None, int | None]:
        ticker = self.metadata.get("ticker")
        fiscal_year = self.metadata.get("fiscal_year")
        return (
            str(ticker).upper() if ticker is not None else None,
            int(fiscal_year) if fiscal_year is not None else None,
        )


@dataclass(frozen=True)
class RetrievalResponse:
    query: str
    scope: FilingScope
    results: tuple[SearchResult, ...]
    missing_partitions: tuple[tuple[str | None, int | None], ...]
