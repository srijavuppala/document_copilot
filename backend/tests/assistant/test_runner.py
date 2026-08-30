"""Deterministic tests for the grounding loop.

The model is scripted with `FunctionModel`, so these exercise the real agent, real
tools, real ledger, and real validator without any network call.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from uuid import UUID

from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.assistant.outputs import Answer, InsufficientEvidence
from app.assistant.runner import (
    EXIT_ANSWER,
    EXIT_GROUNDING_FAILURE,
    EXIT_INSUFFICIENT_EVIDENCE,
    GroundingFailure,
    run_grounded_answer,
)
from app.retrieval.types import FilingScope, RetrievalResponse, SearchResult

CHUNK_A = UUID("11111111-1111-4111-8111-111111111111")
CHUNK_B = UUID("22222222-2222-4222-8222-222222222222")
UNRETRIEVED = UUID("99999999-9999-4999-8999-999999999999")
DOCUMENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")

TEXT_A = "Total net sales were $391,035 million in fiscal 2024."
TEXT_B = "Services revenue grew to $96,169 million."


class FakeRetriever:
    def __init__(self, results: Sequence[SearchResult]) -> None:
        self.results = tuple(results)
        self.search_calls: list[FilingScope] = []

    def search_filings(
        self,
        query: str,
        scope: FilingScope | None = None,
        *,
        k: int = 20,
    ) -> RetrievalResponse:
        normalized = (scope or FilingScope()).normalized()
        self.search_calls.append(normalized)
        return RetrievalResponse(
            query=query,
            scope=normalized,
            results=self.results,
            missing_partitions=(),
        )

    def read_chunk(self, chunk_id: UUID) -> SearchResult | None:
        return next((r for r in self.results if r.chunk_id == chunk_id), None)

    def read_surrounding_chunks(
        self,
        *,
        document_id: UUID,
        chunk_index: int,
        window: int = 1,
    ) -> tuple[SearchResult, ...]:
        return self.results


def _chunk(chunk_id: UUID, text: str, index: int = 0) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        document_id=DOCUMENT,
        chunk_index=index,
        chunk_text=text,
        score=1.0,
        source="test",
        metadata={
            "ticker": "AAPL",
            "company": "Apple Inc.",
            "fiscal_year": 2024,
            "filing_type": "10-K",
            "accession_number": "0000320193-24-000123",
            "section_label": "item_8",
            "section": "Item 8 - Financial Statements and Supplementary Data",
            "source_url": "https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm",
            "page": 42,
            "page_end": 43,
        },
    )


Step = Callable[[AgentInfo], ModelResponse]


def scripted_model(*steps: Step) -> FunctionModel:
    """A model that plays the given responses in order, repeating the last one."""

    state = {"index": 0}

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        step = steps[min(state["index"], len(steps) - 1)]
        state["index"] += 1
        return step(info)

    return FunctionModel(respond)


def call_tool(name: str, **args: object) -> Step:
    return lambda info: ModelResponse(parts=[ToolCallPart(name, args)])


def answer_with(*citations: tuple[UUID, str]) -> Step:
    markers = " ".join(f"[{index}]" for index in range(1, len(citations) + 1))
    return lambda info: ModelResponse(
        parts=[
            ToolCallPart(
                "final_result_Answer",
                {
                    "prose": f"Revenue grew {markers}.",
                    "citations": [
                        {
                            "citation_index": index,
                            "chunk_id": str(chunk_id),
                            "quote": quote,
                        }
                        for index, (chunk_id, quote) in enumerate(citations, start=1)
                    ],
                },
            )
        ]
    )


def refuse() -> Step:
    return lambda info: ModelResponse(
        parts=[
            ToolCallPart(
                "final_result_InsufficientEvidence",
                {
                    "what_was_searched": {"tickers": ["AAPL"], "fiscal_years": [2024]},
                    "what_is_missing": "No passage discusses gross margin by segment.",
                },
            )
        ]
    )


def _run(retriever: FakeRetriever, *steps: Step):
    return run_grounded_answer(
        "How did revenue change?",
        retriever=retriever,  # type: ignore[arg-type]
        scope=FilingScope(tickers=("AAPL",), fiscal_years=(2024,)),
        model=scripted_model(*steps),
    )


# --- Evidence ledger ---------------------------------------------------------


def test_search_results_land_in_the_ledger() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A), _chunk(CHUNK_B, TEXT_B, 1)])

    run = _run(
        retriever,
        call_tool("search_filings", query="revenue"),
        answer_with((CHUNK_A, TEXT_A)),
    )

    assert {c.chunk_id for c in run.retrieved_chunks} == {CHUNK_A, CHUNK_B}


def test_read_chunk_and_neighbors_also_land_in_the_ledger() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A), _chunk(CHUNK_B, TEXT_B, 1)])

    run = _run(
        retriever,
        call_tool("read_chunk", chunk_id=str(CHUNK_A)),
        answer_with((CHUNK_A, TEXT_A)),
    )

    assert {c.chunk_id for c in run.retrieved_chunks} == {CHUNK_A}
    assert isinstance(run.result, Answer)


def test_ledger_records_each_chunk_once() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A)])

    run = _run(
        retriever,
        call_tool("search_filings", query="revenue"),
        call_tool("search_filings", query="revenue again"),
        answer_with((CHUNK_A, TEXT_A)),
    )

    assert len(run.ledger) == 1
    assert len(retriever.search_calls) == 2


def test_each_run_starts_with_an_empty_ledger() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A)])
    steps = (
        call_tool("search_filings", query="revenue"),
        answer_with((CHUNK_A, TEXT_A)),
    )

    first = _run(retriever, *steps)
    second = _run(retriever, *steps)

    assert len(first.ledger) == 1
    assert len(second.ledger) == 1
    assert first.ledger is not second.ledger


# --- Grounding loop ----------------------------------------------------------


def test_answer_citing_a_retrieved_chunk_passes() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A)])

    run = _run(
        retriever,
        call_tool("search_filings", query="revenue"),
        answer_with((CHUNK_A, TEXT_A)),
    )

    assert isinstance(run.result, Answer)
    assert run.result.citations[0].chunk_id == CHUNK_A
    assert run.exit_code == EXIT_ANSWER

    resolved = run.resolved_citations
    assert len(resolved) == 1
    assert resolved[0].chunk_id == CHUNK_A
    assert resolved[0].source.ticker == "AAPL"
    assert resolved[0].source.fiscal_year == 2024
    assert resolved[0].source.page == 42
    assert resolved[0].source.edgar_url.startswith("https://www.sec.gov/")


def test_quote_is_matched_after_normalization() -> None:
    retriever = FakeRetriever(
        [_chunk(CHUNK_A, "Services & Support grew after “demand improved.”")]
    )

    run = _run(
        retriever,
        call_tool("search_filings", query="services"),
        answer_with((CHUNK_A, 'services & support grew after "demand improved."')),
    )

    assert isinstance(run.result, Answer)


def test_citing_an_unretrieved_chunk_retries_and_a_correction_succeeds() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A)])

    run = _run(
        retriever,
        call_tool("search_filings", query="revenue"),
        answer_with((UNRETRIEVED, TEXT_A)),  # rejected
        answer_with((CHUNK_A, TEXT_A)),  # corrected
    )

    assert isinstance(run.result, Answer)
    assert run.result.citations[0].chunk_id == CHUNK_A


def test_a_fabricated_quote_retries_and_a_correction_succeeds() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A)])

    run = _run(
        retriever,
        call_tool("search_filings", query="revenue"),
        answer_with((CHUNK_A, "Margins improved because of generative AI.")),
        answer_with((CHUNK_A, TEXT_A)),
    )

    assert isinstance(run.result, Answer)


def test_a_model_that_never_grounds_yields_grounding_failure() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A)])

    run = _run(
        retriever,
        call_tool("search_filings", query="revenue"),
        answer_with((CHUNK_A, "Margins improved because of generative AI.")),
    )

    assert isinstance(run.result, GroundingFailure)
    assert not isinstance(run.result, Answer | InsufficientEvidence)
    assert run.result.chunks_seen == 1
    assert run.exit_code == EXIT_GROUNDING_FAILURE


def test_refusal_passes_through_the_validator_untouched() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A)])

    run = _run(retriever, call_tool("search_filings", query="revenue"), refuse())

    assert isinstance(run.result, InsufficientEvidence)
    assert run.result.what_is_missing.startswith("No passage")
    assert run.exit_code == EXIT_INSUFFICIENT_EVIDENCE


def test_refusal_is_allowed_with_no_retrieval_at_all() -> None:
    retriever = FakeRetriever([])

    run = _run(retriever, refuse())

    assert isinstance(run.result, InsufficientEvidence)
    assert len(run.ledger) == 0


# --- Scope handling ----------------------------------------------------------


def test_requested_scope_is_normalized_and_reported() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A)])

    run = run_grounded_answer(
        "How did risk language change?",
        retriever=retriever,  # type: ignore[arg-type]
        scope=FilingScope(
            tickers=("aapl",), fiscal_years=(2024,), sections=("Item 1A",)
        ),
        model=scripted_model(refuse()),
    )

    assert run.scope == FilingScope(
        tickers=("AAPL",), fiscal_years=(2024,), sections=("item_1a",)
    )


def test_grounding_retries_are_counted() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A)])

    run = _run(
        retriever,
        call_tool("search_filings", query="revenue"),
        answer_with((UNRETRIEVED, TEXT_A)),
        answer_with((CHUNK_A, TEXT_A)),
    )

    assert isinstance(run.result, Answer)
    assert run.grounding_retries == 1


def test_a_clean_first_answer_records_no_retries() -> None:
    retriever = FakeRetriever([_chunk(CHUNK_A, TEXT_A)])

    run = _run(
        retriever,
        call_tool("search_filings", query="revenue"),
        answer_with((CHUNK_A, TEXT_A)),
    )

    assert run.grounding_retries == 0
