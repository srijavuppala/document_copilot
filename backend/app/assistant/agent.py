from __future__ import annotations

from pathlib import Path
from uuid import UUID

from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.models import Model

from app.assistant.deps import DocumentAgentDeps
from app.assistant.outputs import GroundedAnswer, InsufficientEvidence
from app.retrieval.sections import SECTION_LABELS, SectionLabel, UnknownSectionError
from app.retrieval.types import FilingScope, SearchResult

INSTRUCTIONS_PATH = Path(__file__).with_name("instructions.md")
DEFAULT_MODEL = "openai:gpt-4.1-mini"
# Shared by the marker-format model validator and the grounding output validator, so
# it must cover both: one retry for a marker-format miss should still leave a full
# grounding correction available.
OUTPUT_RETRIES = 4


def build_document_agent(
    model: str | Model = DEFAULT_MODEL,
) -> Agent[DocumentAgentDeps, GroundedAnswer]:
    agent = Agent(
        model,
        output_type=GroundedAnswer,
        deps_type=DocumentAgentDeps,
        instructions=INSTRUCTIONS_PATH.read_text(encoding="utf-8"),
        retries={"output": OUTPUT_RETRIES},
    )

    @agent.tool
    def search_filings(
        ctx: RunContext[DocumentAgentDeps],
        query: str,
        tickers: list[str] | None = None,
        fiscal_years: list[int] | None = None,
        sections: list[SectionLabel] | None = None,
        k: int = 20,
    ) -> dict[str, object]:
        """Search SEC filing chunks within an explicit filing scope.

        Sections must be one of: item_1, item_1a, item_7, item_7a, item_8.
        """

        try:
            scope = FilingScope(
                tickers=tuple(tickers or ()),
                fiscal_years=tuple(fiscal_years or ()),
                sections=tuple(sections or ()),
            )
            response = ctx.deps.retriever.search_filings(query, scope, k=k)
        except UnknownSectionError as exc:
            raise ModelRetry(str(exc)) from exc

        ctx.deps.ledger.record(response.results)
        return {
            "missing_partitions": response.missing_partitions,
            "results": [_chunk_payload(result) for result in response.results],
        }

    @agent.tool
    def read_chunk(
        ctx: RunContext[DocumentAgentDeps],
        chunk_id: UUID,
    ) -> dict[str, object] | None:
        """Read one chunk by id."""

        result = ctx.deps.retriever.read_chunk(chunk_id)
        if result is None:
            return None

        ctx.deps.ledger.record((result,))
        return _chunk_payload(result)

    @agent.tool
    def read_surrounding_chunks(
        ctx: RunContext[DocumentAgentDeps],
        document_id: UUID,
        chunk_index: int,
        window: int = 1,
    ) -> list[dict[str, object]]:
        """Read neighboring chunks around a chunk for grounding context.

        The window is capped at 2 chunks on each side.
        """

        results = ctx.deps.retriever.read_surrounding_chunks(
            document_id=document_id,
            chunk_index=chunk_index,
            window=window,
        )
        ctx.deps.ledger.record(results)
        return [_chunk_payload(result) for result in results]

    @agent.output_validator
    def enforce_grounding(
        ctx: RunContext[DocumentAgentDeps],
        output: GroundedAnswer,
    ) -> GroundedAnswer:
        # A refusal carries no citations, so there is nothing to ground.
        if isinstance(output, InsufficientEvidence):
            return output

        validation = ctx.deps.grounding_validator.validate(
            output,
            retrieved_chunks=ctx.deps.ledger.snapshot(),
        )
        if not validation.passed:
            raise ModelRetry(
                "Citations failed grounding validation: "
                + "; ".join(validation.errors)
                + ". Quote the cited chunk verbatim, or return InsufficientEvidence."
            )
        return output

    return agent


def _chunk_payload(result: SearchResult) -> dict[str, object]:
    return {
        "chunk_id": str(result.chunk_id),
        "document_id": str(result.document_id),
        "chunk_index": result.chunk_index,
        "score": result.score,
        "metadata": result.metadata,
        "text": result.chunk_text,
    }


__all__ = ["DEFAULT_MODEL", "OUTPUT_RETRIES", "SECTION_LABELS", "build_document_agent"]
