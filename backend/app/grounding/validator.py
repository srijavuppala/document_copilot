from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import UUID

from app.retrieval.types import SearchResult

if TYPE_CHECKING:
    from app.assistant.outputs import Answer


@dataclass(frozen=True)
class GroundingValidationResult:
    passed: bool
    errors: tuple[str, ...] = ()


class GroundingValidator:
    def validate(
        self,
        answer: Answer,
        *,
        retrieved_chunks: tuple[SearchResult, ...],
    ) -> GroundingValidationResult:
        chunks_by_id = {chunk.chunk_id: chunk for chunk in retrieved_chunks}
        errors: list[str] = []

        for citation in answer.citations:
            chunk = chunks_by_id.get(citation.chunk_id)
            if chunk is None:
                errors.append(f"Cited chunk was not retrieved: {citation.chunk_id}")
                continue
            if not quote_in_chunk(citation.quote, chunk.chunk_text):
                errors.append(f"Quote not found in cited chunk: {citation.chunk_id}")

        return GroundingValidationResult(
            passed=not errors,
            errors=tuple(errors),
        )

    def retrieved_chunk_ids(
        self,
        retrieved_chunks: tuple[SearchResult, ...],
    ) -> set[UUID]:
        return {chunk.chunk_id for chunk in retrieved_chunks}


def quote_in_chunk(quote: str, chunk_text: str) -> bool:
    return normalize_for_grounding(quote) in normalize_for_grounding(chunk_text)


def normalize_for_grounding(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value)
    normalized = normalized.replace("\u00a0", " ")
    normalized = normalized.replace("\u00ad", "")
    normalized = normalized.translate(
        str.maketrans(
            {
                "“": '"',
                "”": '"',
                "„": '"',
                "‟": '"',
                "‘": "'",
                "’": "'",
                "‚": "'",
                "‛": "'",
            }
        )
    )
    return " ".join(normalized.casefold().split())
