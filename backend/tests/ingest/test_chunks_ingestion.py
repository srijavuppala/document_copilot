from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Self
from uuid import UUID, uuid4

from app.database.models import SourceDocument
from ingest.types import Chunk, FilingMetadata, FilingSection, ParsedFiling, TextSegment


class FakeEmbeddingClient:
    def __init__(self) -> None:
        self.requests: list[list[str]] = []

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        self.requests.append(list(texts))
        return [[0.01] * 1536 for _ in texts]


class FakeSession:
    def __init__(self, scalar_values: list[object]) -> None:
        self.scalar_values = scalar_values
        self.added: list[object] = []
        self.added_chunks: list[object] = []
        self.executed = 0
        self.committed = False
        self.rolled_back = False

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def scalar(self, statement: object) -> object:
        del statement
        return self.scalar_values.pop(0)

    def add(self, value: object) -> None:
        self.added.append(value)

    def add_all(self, values: object) -> None:
        self.added_chunks.extend(list(values))

    def execute(self, statement: object) -> None:
        del statement
        self.executed += 1

    def flush(self) -> None:
        for value in self.added:
            if getattr(value, "id", None) is None:
                value.id = uuid4()

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


def test_ingest_chunks_skips_unchanged_documents(monkeypatch) -> None:
    from ingest import chunks as chunks_module

    parsed = _parsed(content_hash="same-hash")
    existing = _source_document(parsed.content_hash)
    session = FakeSession([existing, 1])
    embedding_client = FakeEmbeddingClient()
    monkeypatch.setattr(
        chunks_module,
        "parse_downloaded_filings",
        lambda *args, **kwargs: ((parsed, (_chunk(),)),),
    )

    result = chunks_module.ingest_chunks(
        downloads_dir=Path("unused"),
        session_factory=lambda: session,
        embedding_client=embedding_client,
    )

    assert result.documents_skipped == 1
    assert result.chunks_skipped == 1
    assert embedding_client.requests == []
    assert session.executed == 0
    assert session.committed is True


def test_ingest_chunks_replaces_chunks_when_content_changes(monkeypatch) -> None:
    from ingest import chunks as chunks_module

    parsed = _parsed(content_hash="new-hash")
    existing = _source_document("old-hash")
    session = FakeSession([existing, 2])
    embedding_client = FakeEmbeddingClient()
    monkeypatch.setattr(
        chunks_module,
        "parse_downloaded_filings",
        lambda *args, **kwargs: ((parsed, (_chunk(),)),),
    )

    result = chunks_module.ingest_chunks(
        downloads_dir=Path("unused"),
        session_factory=lambda: session,
        embedding_client=embedding_client,
    )

    assert result.documents_updated == 1
    assert result.chunks_deleted == 2
    assert result.chunks_inserted == 1
    assert existing.content_hash == "new-hash"
    assert session.executed == 1
    assert len(session.added_chunks) == 1
    assert embedding_client.requests == [["Apple Inc. - FY2025 10-K - Item 1"]]


def _parsed(*, content_hash: str) -> ParsedFiling:
    metadata = FilingMetadata(
        ticker="AAPL",
        company="Apple Inc.",
        filing_type="10-K",
        filing_date=date(2025, 10, 31),
        report_date=date(2025, 9, 27),
        fiscal_year=2025,
        accession_number="0000320193-25-000079",
        source_url="https://www.sec.gov/example",
        local_path=Path("aapl.htm"),
    )
    segment = TextSegment(
        text="Item 1. Business",
        page=None,
        kind="text",
        offset=0,
    )
    section = FilingSection(
        label="item_1",
        title="Item 1",
        start_page=None,
        end_page=None,
        start_offset=0,
        end_offset=1,
        segments=(segment,),
    )
    return ParsedFiling(
        metadata=metadata,
        normalized_markdown="Item 1. Business",
        content_hash=content_hash,
        sections=(section,),
    )


def _source_document(content_hash: str) -> SourceDocument:
    return SourceDocument(
        id=UUID("11111111-1111-4111-8111-111111111111"),
        ticker="AAPL",
        company="Apple Inc.",
        filing_type="10-K",
        filing_date=date(2025, 10, 31),
        fiscal_year=2025,
        accession_number="0000320193-25-000079",
        edgar_source_url="https://www.sec.gov/example",
        normalized_markdown="old",
        content_hash=content_hash,
    )


def _chunk() -> Chunk:
    return Chunk(
        chunk_index=0,
        chunk_text="Apple Inc. - FY2025 10-K - Item 1",
        token_count=8,
        metadata={
            "ticker": "AAPL",
            "fiscal_year": 2025,
            "section_label": "item_1",
        },
    )
