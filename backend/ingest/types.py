from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class FilingMetadata:
    ticker: str
    company: str
    filing_type: str
    filing_date: date
    report_date: date
    fiscal_year: int
    accession_number: str
    source_url: str
    local_path: Path


@dataclass(frozen=True)
class TextSegment:
    text: str
    page: int | None
    kind: str
    offset: int


@dataclass(frozen=True)
class FilingSection:
    label: str
    title: str
    start_page: int | None
    end_page: int | None
    start_offset: int
    end_offset: int
    segments: tuple[TextSegment, ...]

    @property
    def markdown(self) -> str:
        return "\n\n".join(segment.text for segment in self.segments)


@dataclass(frozen=True)
class ParsedFiling:
    metadata: FilingMetadata
    normalized_markdown: str
    content_hash: str
    sections: tuple[FilingSection, ...]


@dataclass(frozen=True)
class Chunk:
    chunk_index: int
    chunk_text: str
    token_count: int
    metadata: dict[str, object]
