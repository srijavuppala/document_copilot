from __future__ import annotations

import math
from collections.abc import Callable
from uuid import UUID

from sqlalchemy.orm import Session

from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.queries import (
    full_text_search,
    read_chunk_by_id,
    read_chunks_by_indexes,
    vector_search,
)
from app.retrieval.types import FilingScope, RetrievalResponse, SearchResult
from ingest.embeddings import EmbeddingClient

PartitionKey = tuple[str | None, int | None]
PartitionResults = tuple[PartitionKey, tuple[SearchResult, ...]]

MIN_PARTITION_RESULTS = 5
MIN_TOTAL_CANDIDATES = 50
MAX_SURROUNDING_WINDOW = 2


class DocumentRetriever:
    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        embedding_client: EmbeddingClient,
    ) -> None:
        self.session_factory = session_factory
        self.embedding_client = embedding_client

    def search_filings(
        self,
        query: str,
        scope: FilingScope | None = None,
        *,
        k: int = 10,
    ) -> RetrievalResponse:
        normalized_scope = (scope or FilingScope()).normalized()
        query_embedding = self.embedding_client.embed_texts([query])[0]
        partitions = _partitions(normalized_scope)
        per_partition_k = max(
            MIN_PARTITION_RESULTS,
            math.ceil(max(k, MIN_TOTAL_CANDIDATES) / len(partitions)),
        )
        results: list[SearchResult] = []
        partition_results: list[PartitionResults] = []
        missing: list[PartitionKey] = []

        with self.session_factory() as session:
            for partition in partitions:
                vector_results = vector_search(
                    session,
                    query_embedding=query_embedding,
                    scope=partition,
                    limit=per_partition_k,
                )
                text_results = full_text_search(
                    session,
                    query=query,
                    scope=partition,
                    limit=per_partition_k,
                )
                fused = reciprocal_rank_fusion(
                    [vector_results, text_results],
                    limit=per_partition_k,
                )
                if not fused:
                    missing.append(_partition_key(partition))
                else:
                    partition_results.append((_partition_key(partition), fused))
                results.extend(fused)

        fused_results = reciprocal_rank_fusion([results], limit=max(k, len(partitions)))
        final_results = _apply_partition_floor(
            fused_results,
            partition_results=partition_results,
            limit=k,
        )
        return RetrievalResponse(
            query=query,
            scope=normalized_scope,
            results=final_results,
            missing_partitions=tuple(missing),
        )

    def read_chunk(self, chunk_id: UUID) -> SearchResult | None:
        with self.session_factory() as session:
            return read_chunk_by_id(session, chunk_id=chunk_id)

    def read_surrounding_chunks(
        self,
        *,
        document_id: UUID,
        chunk_index: int,
        window: int = 1,
    ) -> tuple[SearchResult, ...]:
        bounded_window = min(max(window, 0), MAX_SURROUNDING_WINDOW)
        start = max(0, chunk_index - bounded_window)
        indexes = range(start, chunk_index + bounded_window + 1)
        with self.session_factory() as session:
            return read_chunks_by_indexes(
                session,
                document_id=document_id,
                indexes=indexes,
            )


def _partitions(scope: FilingScope) -> tuple[FilingScope, ...]:
    if scope.tickers and scope.fiscal_years:
        return tuple(
            FilingScope(
                tickers=(ticker,),
                fiscal_years=(fiscal_year,),
                sections=scope.sections,
            )
            for ticker in scope.tickers
            for fiscal_year in scope.fiscal_years
        )
    if scope.tickers:
        return tuple(
            FilingScope(tickers=(ticker,), sections=scope.sections)
            for ticker in scope.tickers
        )
    if scope.fiscal_years:
        return tuple(
            FilingScope(fiscal_years=(fiscal_year,), sections=scope.sections)
            for fiscal_year in scope.fiscal_years
        )
    return (scope,)


def _partition_key(scope: FilingScope) -> PartitionKey:
    ticker = scope.tickers[0] if scope.tickers else None
    fiscal_year = scope.fiscal_years[0] if scope.fiscal_years else None
    return ticker, fiscal_year


def _apply_partition_floor(
    fused_results: tuple[SearchResult, ...],
    *,
    partition_results: list[PartitionResults],
    limit: int,
) -> tuple[SearchResult, ...]:
    selected: list[SearchResult] = []
    seen_ids = set()
    covered_partitions = set()

    for partition, results in partition_results:
        if partition in covered_partitions:
            continue
        first = results[0]
        selected.append(first)
        seen_ids.add(first.chunk_id)
        covered_partitions.add(partition)
        if len(selected) >= limit:
            return tuple(selected)

    for result in fused_results:
        if result.chunk_id in seen_ids:
            continue
        selected.append(result)
        seen_ids.add(result.chunk_id)
        if len(selected) >= limit:
            break

    return tuple(selected)
