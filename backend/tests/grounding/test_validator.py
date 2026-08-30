from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from uuid import UUID

from app.assistant.outputs import Answer, Citation
from app.grounding.validator import GroundingValidator, quote_in_chunk
from app.retrieval.types import SearchResult


def test_grounding_package_imports_without_the_assistant_package_loaded() -> None:
    # The cycle only reproduces in a fresh interpreter: once any module has imported
    # app.assistant, app.grounding.validator resolves fine.
    result = subprocess.run(
        [sys.executable, "-c", "from app.grounding.validator import quote_in_chunk"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parents[2],
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_quote_in_chunk_normalizes_whitespace_quotes_and_case() -> None:
    assert quote_in_chunk(
        "services & support grew",
        "Services\u00a0& Support   grew after management said “demand improved.”",
    )
    assert quote_in_chunk(
        'management said "demand improved."',
        "Services & Support grew after management said “demand improved.”",
    )


def test_grounding_validator_requires_retrieved_chunk_and_verbatim_quote() -> None:
    retrieved = (
        _result(
            "11111111-1111-4111-8111-111111111111",
            "Revenue was $130,497 in fiscal 2025.",
        ),
    )
    answer = Answer(
        prose="Revenue increased [1] [2].",
        citations=[
            Citation(
                citation_index=1,
                chunk_id=UUID("11111111-1111-4111-8111-111111111111"),
                quote="Revenue was $130,497 in fiscal 2025.",
            ),
            Citation(
                citation_index=2,
                chunk_id=UUID("22222222-2222-4222-8222-222222222222"),
                quote="not retrieved",
            ),
        ],
    )

    result = GroundingValidator().validate(answer, retrieved_chunks=retrieved)

    assert result.passed is False
    assert result.errors == (
        "Cited chunk was not retrieved: 22222222-2222-4222-8222-222222222222",
    )


def test_grounding_validator_rejects_quote_not_in_chunk() -> None:
    retrieved = (
        _result(
            "11111111-1111-4111-8111-111111111111",
            "Revenue was $130,497 in fiscal 2025.",
        ),
    )
    answer = Answer(
        prose="Revenue increased [1].",
        citations=[
            Citation(
                citation_index=1,
                chunk_id=UUID("11111111-1111-4111-8111-111111111111"),
                quote="Margins improved because of generative AI.",
            )
        ],
    )

    result = GroundingValidator().validate(answer, retrieved_chunks=retrieved)

    assert result.passed is False
    assert result.errors == (
        "Quote not found in cited chunk: 11111111-1111-4111-8111-111111111111",
    )


def _result(chunk_id: str, text: str) -> SearchResult:
    return SearchResult(
        chunk_id=UUID(chunk_id),
        document_id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
        chunk_index=0,
        chunk_text=text,
        score=1.0,
        source="test",
        metadata={},
    )
