from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.assistant.agent import build_document_agent
from app.assistant.outputs import Answer, Citation, InsufficientEvidence
from app.retrieval.types import FilingScope


def test_answer_requires_at_least_one_citation() -> None:
    with pytest.raises(ValidationError):
        Answer(prose="Revenue increased.", citations=[])


def test_insufficient_evidence_is_separate_output_shape() -> None:
    refusal = InsufficientEvidence(
        what_was_searched=FilingScope(tickers=("AAPL",)),
        what_is_missing="No retrieved filing passage supports the claim.",
    )

    assert refusal.what_was_searched.tickers == ("AAPL",)
    assert refusal.what_is_missing.startswith("No retrieved")


def test_citation_requires_verbatim_quote() -> None:
    with pytest.raises(ValidationError):
        Citation(
            citation_index=1,
            chunk_id=UUID("11111111-1111-4111-8111-111111111111"),
            quote="",
        )


def test_document_agent_exposes_retrieval_tools() -> None:
    agent = build_document_agent("test")

    assert {"search_filings", "read_chunk", "read_surrounding_chunks"}.issubset(
        agent._function_toolset.tools
    )


def test_answer_rejects_a_marker_with_no_matching_citation():
    with pytest.raises(ValidationError, match="do not match"):
        Answer(
            prose="Net sales grew [1] and margin widened [2].",
            citations=[Citation(citation_index=1, chunk_id=uuid4(), quote="grew")],
        )


def test_answer_rejects_a_citation_with_no_marker_in_the_prose():
    with pytest.raises(ValidationError, match="do not match"):
        Answer(
            prose="Net sales grew.",
            citations=[Citation(citation_index=1, chunk_id=uuid4(), quote="grew")],
        )


def test_answer_rejects_duplicate_citation_indexes():
    with pytest.raises(ValidationError, match="unique"):
        Answer(
            prose="Net sales grew [1] and margin widened [1].",
            citations=[
                Citation(citation_index=1, chunk_id=uuid4(), quote="grew"),
                Citation(citation_index=1, chunk_id=uuid4(), quote="widened"),
            ],
        )


def test_answer_accepts_matching_markers_and_indexes():
    answer = Answer(
        prose="Net sales grew [1] and margin widened [2].",
        citations=[
            Citation(citation_index=1, chunk_id=uuid4(), quote="grew"),
            Citation(citation_index=2, chunk_id=uuid4(), quote="widened"),
        ],
    )

    assert len(answer.citations) == 2
