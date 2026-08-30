from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field

from app.retrieval.types import FilingScope


class Citation(BaseModel):
    chunk_id: UUID
    quote: str = Field(min_length=1)


class Answer(BaseModel):
    prose: str = Field(min_length=1)
    citations: list[Citation] = Field(min_length=1)


class InsufficientEvidence(BaseModel):
    what_was_searched: FilingScope
    what_is_missing: str = Field(min_length=1)


GroundedAnswer = Answer | InsufficientEvidence
