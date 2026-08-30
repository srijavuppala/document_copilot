from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from uuid import UUID

from app.grounding.validator import GroundingValidator
from app.retrieval import DocumentRetriever
from app.retrieval.types import SearchResult


@dataclass(frozen=True)
class RetrievedChunkLedger:
    """Every chunk the agent saw during one run.

    Grounding asks whether a cited chunk "was retrieved for this request". Only the
    tools know that, so they record here as they return, and the validator checks
    against this rather than against a separate retrieval the model never saw.

    One ledger per run. `frozen=True` prevents rebinding the field, not mutating the
    dict it holds.
    """

    _chunks: dict[UUID, SearchResult] = field(default_factory=dict)

    def record(self, results: Iterable[SearchResult]) -> None:
        for result in results:
            self._chunks.setdefault(result.chunk_id, result)

    def snapshot(self) -> tuple[SearchResult, ...]:
        return tuple(self._chunks.values())

    def __len__(self) -> int:
        return len(self._chunks)


@dataclass(frozen=True)
class DocumentAgentDeps:
    user_id: UUID
    thread_id: UUID
    retriever: DocumentRetriever
    grounding_validator: GroundingValidator
    ledger: RetrievedChunkLedger = field(default_factory=RetrievedChunkLedger)
