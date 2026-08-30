from __future__ import annotations

import re
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.retrieval.types import FilingScope

CITATION_MARKER_RE = re.compile(r"\[(\d+)\]")


class Citation(BaseModel):
    citation_index: int = Field(
        ge=1, description="1-based index referenced as [n] in the answer prose"
    )
    chunk_id: UUID
    quote: str = Field(min_length=1)


class Answer(BaseModel):
    prose: str = Field(min_length=1)
    citations: list[Citation] = Field(min_length=1)

    @model_validator(mode="after")
    def markers_match_citation_indexes(self) -> Answer:
        # A marker with no citation is an uncited claim; a citation with no marker is
        # evidence the analyst cannot locate in the prose. Both are trust bugs, and
        # PydanticAI turns this ValueError into a model retry.
        markers = {int(match) for match in CITATION_MARKER_RE.findall(self.prose)}
        indexes = {citation.citation_index for citation in self.citations}
        if markers != indexes:
            msg = (
                f"Citation markers in prose {sorted(markers)} do not match citation "
                f"indexes {sorted(indexes)}. Every factual claim needs an [n] marker "
                f"and every citation needs a marker in the prose."
            )
            raise ValueError(msg)
        if len(indexes) != len(self.citations):
            msg = "citation_index values must be unique."
            raise ValueError(msg)
        return self


class InsufficientEvidence(BaseModel):
    what_was_searched: FilingScope
    what_is_missing: str = Field(min_length=1)


GroundedAnswer = Answer | InsufficientEvidence
