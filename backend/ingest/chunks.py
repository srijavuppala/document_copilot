from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.orm import Session

from app.database.models import DocumentChunk, SourceDocument
from ingest.embeddings import EmbeddingClient, OpenAIEmbeddingClient
from ingest.pipeline import parse_downloaded_filings
from ingest.types import Chunk, ParsedFiling

DEFAULT_DOWNLOADS_DIR = Path("../data/downloads")


@dataclass(frozen=True)
class ChunkIngestionResult:
    documents_inserted: int
    documents_updated: int
    documents_skipped: int
    chunks_inserted: int
    chunks_deleted: int
    chunks_skipped: int

    @property
    def documents_total(self) -> int:
        return self.documents_inserted + self.documents_updated + self.documents_skipped


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Parse filings, embed chunks, and load them into Postgres.",
    )
    parser.add_argument(
        "--downloads-dir",
        type=Path,
        default=DEFAULT_DOWNLOADS_DIR,
        help="Directory containing manifest.json and filing HTML files.",
    )
    parser.add_argument(
        "--ticker",
        action="append",
        dest="tickers",
        help="Limit to one ticker. May be passed multiple times.",
    )
    parser.add_argument("--limit", type=int, help="Limit number of filings ingested.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse records and compare them with the database without writing.",
    )
    args = parser.parse_args()

    from app.config import settings

    engine = create_engine(settings.sqlalchemy_database_url)
    result = ingest_chunks(
        downloads_dir=args.downloads_dir,
        session_factory=lambda: Session(engine),
        embedding_client=OpenAIEmbeddingClient(),
        tickers={ticker.upper() for ticker in args.tickers} if args.tickers else None,
        limit=args.limit,
        dry_run=args.dry_run,
    )

    mode = "would ingest" if args.dry_run else "ingested"
    print(
        f"Chunks {mode}: {result.documents_total} documents "
        f"({result.documents_inserted} inserted, "
        f"{result.documents_updated} updated, "
        f"{result.documents_skipped} unchanged), "
        f"{result.chunks_inserted} chunks inserted, "
        f"{result.chunks_deleted} deleted, "
        f"{result.chunks_skipped} unchanged"
    )


def ingest_chunks(
    *,
    downloads_dir: Path,
    session_factory: Callable[[], Session],
    embedding_client: EmbeddingClient,
    tickers: set[str] | None = None,
    limit: int | None = None,
    dry_run: bool = False,
) -> ChunkIngestionResult:
    parsed_filings = parse_downloaded_filings(
        downloads_dir,
        tickers=tickers,
        limit=limit,
    )
    documents_inserted = 0
    documents_updated = 0
    documents_skipped = 0
    chunks_inserted = 0
    chunks_deleted = 0
    chunks_skipped = 0

    with session_factory() as session:
        for parsed, chunks in parsed_filings:
            existing = session.scalar(
                select(SourceDocument).where(
                    SourceDocument.accession_number == parsed.metadata.accession_number
                )
            )
            existing_chunk_count = _chunk_count(session, existing) if existing else 0

            unchanged = (
                existing is not None
                and existing.content_hash == parsed.content_hash
                and existing_chunk_count == len(chunks)
            )
            if unchanged:
                documents_skipped += 1
                chunks_skipped += existing_chunk_count
                continue

            if existing is None:
                documents_inserted += 1
                document = _build_source_document(parsed)
                if not dry_run:
                    session.add(document)
                    session.flush()
            else:
                documents_updated += 1
                document = existing
                chunks_deleted += existing_chunk_count
                if not dry_run:
                    _update_source_document(document, parsed)
                    session.execute(
                        delete(DocumentChunk).where(
                            DocumentChunk.document_id == document.id
                        )
                    )
                    session.flush()

            chunks_inserted += len(chunks)
            if dry_run:
                continue

            embeddings = embedding_client.embed_texts(
                [chunk.chunk_text for chunk in chunks]
            )
            if len(embeddings) != len(chunks):
                msg = (
                    f"Embedding client returned {len(embeddings)} vectors "
                    f"for {len(chunks)} chunks"
                )
                raise ValueError(msg)

            session.add_all(
                _build_document_chunk(document, chunk, embedding)
                for chunk, embedding in zip(chunks, embeddings, strict=True)
            )

        if dry_run:
            session.rollback()
        else:
            session.commit()

    return ChunkIngestionResult(
        documents_inserted=documents_inserted,
        documents_updated=documents_updated,
        documents_skipped=documents_skipped,
        chunks_inserted=chunks_inserted,
        chunks_deleted=chunks_deleted,
        chunks_skipped=chunks_skipped,
    )


def _chunk_count(session: Session, document: SourceDocument | None) -> int:
    if document is None:
        return 0
    return (
        session.scalar(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.document_id == document.id
            )
        )
        or 0
    )


def _build_source_document(parsed: ParsedFiling) -> SourceDocument:
    metadata = parsed.metadata
    return SourceDocument(
        ticker=metadata.ticker,
        company=metadata.company,
        filing_type=metadata.filing_type,
        filing_date=metadata.filing_date,
        fiscal_year=metadata.fiscal_year,
        accession_number=metadata.accession_number,
        edgar_source_url=metadata.source_url,
        normalized_markdown=parsed.normalized_markdown,
        content_hash=parsed.content_hash,
    )


def _update_source_document(document: SourceDocument, parsed: ParsedFiling) -> None:
    updated = _build_source_document(parsed)
    for key in (
        "ticker",
        "company",
        "filing_type",
        "filing_date",
        "fiscal_year",
        "accession_number",
        "edgar_source_url",
        "normalized_markdown",
        "content_hash",
    ):
        setattr(document, key, getattr(updated, key))


def _build_document_chunk(
    document: SourceDocument,
    chunk: Chunk,
    embedding: list[float],
) -> DocumentChunk:
    return DocumentChunk(
        document_id=document.id,
        chunk_index=chunk.chunk_index,
        chunk_text=chunk.chunk_text,
        embedding=embedding,
        token_count=chunk.token_count,
        metadata_=dict(chunk.metadata),
    )


def build_source_document_record(parsed: ParsedFiling) -> dict[str, Any]:
    document = _build_source_document(parsed)
    return {
        "ticker": document.ticker,
        "company": document.company,
        "filing_type": document.filing_type,
        "filing_date": document.filing_date,
        "fiscal_year": document.fiscal_year,
        "accession_number": document.accession_number,
        "edgar_source_url": document.edgar_source_url,
        "normalized_markdown": document.normalized_markdown,
        "content_hash": document.content_hash,
    }


if __name__ == "__main__":
    main()
