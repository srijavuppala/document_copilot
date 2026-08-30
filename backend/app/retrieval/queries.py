from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.database.models import DocumentChunk, SourceDocument
from app.retrieval.types import FilingScope, SearchResult


def vector_search(
    session: Session,
    *,
    query_embedding: list[float],
    scope: FilingScope,
    limit: int,
) -> tuple[SearchResult, ...]:
    distance = DocumentChunk.embedding.cosine_distance(query_embedding).label(
        "distance"
    )
    statement = _base_select(distance).order_by(distance.asc()).limit(limit)
    statement = _apply_scope(statement, scope)

    return tuple(
        _row_to_result(row, source="vector", score=1 / (1 + float(row.distance)))
        for row in session.execute(statement)
    )


def full_text_search(
    session: Session,
    *,
    query: str,
    scope: FilingScope,
    limit: int,
) -> tuple[SearchResult, ...]:
    text_query = func.plainto_tsquery("english", query)
    rank = func.ts_rank_cd(DocumentChunk.search_vector, text_query).label("rank")
    statement = (
        _base_select(rank)
        .where(DocumentChunk.search_vector.op("@@")(text_query))
        .order_by(rank.desc())
        .limit(limit)
    )
    statement = _apply_scope(statement, scope)

    return tuple(
        _row_to_result(row, source="full_text", score=float(row.rank))
        for row in session.execute(statement)
    )


def read_chunks_by_indexes(
    session: Session,
    *,
    document_id: object,
    indexes: Iterable[int],
) -> tuple[SearchResult, ...]:
    statement = (
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .where(DocumentChunk.chunk_index.in_(tuple(indexes)))
        .order_by(DocumentChunk.chunk_index.asc())
    )
    return tuple(
        SearchResult(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            chunk_index=chunk.chunk_index,
            chunk_text=chunk.chunk_text,
            score=0.0,
            source="neighbor",
            metadata=dict(chunk.metadata_),
        )
        for chunk in session.scalars(statement)
    )


def read_chunk_by_id(session: Session, *, chunk_id: object) -> SearchResult | None:
    chunk = session.scalar(select(DocumentChunk).where(DocumentChunk.id == chunk_id))
    if chunk is None:
        return None
    return SearchResult(
        chunk_id=chunk.id,
        document_id=chunk.document_id,
        chunk_index=chunk.chunk_index,
        chunk_text=chunk.chunk_text,
        score=0.0,
        source="read",
        metadata=dict(chunk.metadata_),
    )


def _base_select(score_column: object) -> Select[tuple[DocumentChunk, object]]:
    return select(DocumentChunk, score_column).join(SourceDocument)


def _apply_scope(
    statement: Select[tuple[DocumentChunk, object]],
    scope: FilingScope,
) -> Select[tuple[DocumentChunk, object]]:
    normalized = scope.normalized()
    if normalized.tickers:
        statement = statement.where(SourceDocument.ticker.in_(normalized.tickers))
    if normalized.fiscal_years:
        statement = statement.where(
            SourceDocument.fiscal_year.in_(normalized.fiscal_years)
        )
    if normalized.sections:
        statement = statement.where(
            DocumentChunk.metadata_["section_label"].astext.in_(normalized.sections)
        )
    return statement


def _row_to_result(row: object, *, source: str, score: float) -> SearchResult:
    chunk = row[0]
    return SearchResult(
        chunk_id=chunk.id,
        document_id=chunk.document_id,
        chunk_index=chunk.chunk_index,
        chunk_text=chunk.chunk_text,
        score=score,
        source=source,
        metadata=dict(chunk.metadata_),
    )
