from __future__ import annotations

from collections.abc import Sequence
from typing import Self
from uuid import UUID

from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.retriever import DocumentRetriever
from app.retrieval.types import FilingScope, SearchResult


class FakeEmbeddingClient:
    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        return [[0.1] * 1536 for _ in texts]


class FakeSession:
    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_reciprocal_rank_fusion_prefers_results_seen_by_multiple_rankers() -> None:
    shared = _result("11111111-1111-4111-8111-111111111111")
    vector_only = _result("22222222-2222-4222-8222-222222222222")
    text_only = _result("33333333-3333-4333-8333-333333333333")

    fused = reciprocal_rank_fusion(
        [[vector_only, shared], [shared, text_only]],
        limit=3,
    )

    assert fused[0].chunk_id == shared.chunk_id
    assert fused[0].source == "hybrid"


def test_filing_scope_normalizes_values() -> None:
    scope = FilingScope(
        tickers=("msft", "AAPL", "msft"),
        fiscal_years=(2025, 2024, 2025),
        sections=("Item_8", "item_1a"),
    )

    assert scope.normalized() == FilingScope(
        tickers=("AAPL", "MSFT"),
        fiscal_years=(2024, 2025),
        sections=("item_1a", "item_8"),
    )


def test_retriever_runs_per_partition_and_reports_missing(monkeypatch) -> None:
    from app.retrieval import retriever as retriever_module

    calls: list[FilingScope] = []

    def fake_vector_search(*args, scope: FilingScope, **kwargs):
        calls.append(scope)
        if scope.tickers == ("AAPL",) and scope.fiscal_years == (2025,):
            return [_result("11111111-1111-4111-8111-111111111111")]
        return []

    def fake_full_text_search(*args, **kwargs):
        return []

    monkeypatch.setattr(retriever_module, "vector_search", fake_vector_search)
    monkeypatch.setattr(retriever_module, "full_text_search", fake_full_text_search)

    retriever = DocumentRetriever(
        session_factory=FakeSession,
        embedding_client=FakeEmbeddingClient(),
    )
    response = retriever.search_filings(
        "revenue",
        FilingScope(tickers=("AAPL", "MSFT"), fiscal_years=(2025,)),
        k=3,
    )

    assert len(calls) == 2
    assert response.results[0].metadata["ticker"] == "AAPL"
    assert response.missing_partitions == (("MSFT", 2025),)


def _result(chunk_id: str) -> SearchResult:
    return SearchResult(
        chunk_id=UUID(chunk_id),
        document_id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
        chunk_index=0,
        chunk_text="Revenue was disclosed.",
        score=1.0,
        source="test",
        metadata={"ticker": "AAPL", "fiscal_year": 2025, "section_label": "item_8"},
    )


def test_read_surrounding_chunks_is_bounded_to_a_two_chunk_window(monkeypatch) -> None:
    from app.retrieval import retriever as retriever_module

    captured: list[list[int]] = []

    def fake_read_chunks_by_indexes(*args, indexes, **kwargs):
        captured.append(list(indexes))
        return ()

    monkeypatch.setattr(
        retriever_module, "read_chunks_by_indexes", fake_read_chunks_by_indexes
    )

    retriever = DocumentRetriever(
        session_factory=FakeSession,
        embedding_client=FakeEmbeddingClient(),
    )
    retriever.read_surrounding_chunks(
        document_id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
        chunk_index=10,
        window=25,
    )

    assert captured == [[8, 9, 10, 11, 12]]


def test_per_partition_quota_keeps_a_floor_across_many_partitions(
    monkeypatch,
) -> None:
    from app.retrieval import retriever as retriever_module

    limits: list[int] = []

    def fake_vector_search(*args, limit: int, **kwargs):
        limits.append(limit)
        return []

    def fake_full_text_search(*args, **kwargs):
        return []

    monkeypatch.setattr(retriever_module, "vector_search", fake_vector_search)
    monkeypatch.setattr(retriever_module, "full_text_search", fake_full_text_search)

    retriever = DocumentRetriever(
        session_factory=FakeSession,
        embedding_client=FakeEmbeddingClient(),
    )
    retriever.search_filings(
        "revenue",
        FilingScope(tickers=("AAPL", "MSFT", "NVDA"), fiscal_years=(2024, 2025)),
        k=10,
    )

    # 6 partitions, so ceil(50 / 6) == 9 stays above the floor of 5.
    assert limits == [9] * 6
