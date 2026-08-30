from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from uuid import UUID

from app.retrieval.types import SearchResult


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Sequence[SearchResult]],
    *,
    limit: int,
    rank_constant: int = 60,
) -> tuple[SearchResult, ...]:
    scores: dict[UUID, float] = defaultdict(float)
    by_id: dict[UUID, SearchResult] = {}

    for ranked_list in ranked_lists:
        for rank, result in enumerate(ranked_list, start=1):
            scores[result.chunk_id] += 1 / (rank_constant + rank)
            by_id.setdefault(result.chunk_id, result)

    fused = [
        _with_score(by_id[chunk_id], score)
        for chunk_id, score in sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True,
        )
    ]
    return tuple(fused[:limit])


def _with_score(result: SearchResult, score: float) -> SearchResult:
    return SearchResult(
        chunk_id=result.chunk_id,
        document_id=result.document_id,
        chunk_index=result.chunk_index,
        chunk_text=result.chunk_text,
        score=score,
        source="hybrid",
        metadata=result.metadata,
    )
