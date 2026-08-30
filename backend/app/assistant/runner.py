"""One complete grounded-answer run, with a defined failure contract.

`GroundedAnswer` is the *model's* output contract: it either answers with citations or
refuses. Grounding failure is neither. It is a system fault, and reporting it as
`InsufficientEvidence` would tell an analyst the filings lack an answer when really the
model's citations did not check out — and would quietly inflate the Phase 6 refusal
rate with citation bugs. So it is a third outcome of the runner, never of the model.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID, uuid4

from pydantic import BaseModel, Field
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelMessage, RetryPromptPart
from pydantic_ai.models import Model

from app.assistant.agent import DEFAULT_MODEL, OUTPUT_RETRIES, build_document_agent
from app.assistant.citations import ResolvedCitation, resolve_citations
from app.assistant.deps import DocumentAgentDeps, RetrievedChunkLedger
from app.assistant.outputs import Answer, InsufficientEvidence
from app.grounding import GroundingValidator
from app.retrieval import DocumentRetriever
from app.retrieval.types import FilingScope, SearchResult


class GroundingFailure(BaseModel):
    """The model could not ground its citations within the retry budget.

    For logs and evals only. Never render this to an analyst as an answer.
    """

    what_was_searched: FilingScope
    detail: str = Field(min_length=1)
    chunks_seen: int = 0


GroundedRunResult = Answer | InsufficientEvidence | GroundingFailure

EXIT_ANSWER = 0
EXIT_INSUFFICIENT_EVIDENCE = 2
EXIT_GROUNDING_FAILURE = 3


@dataclass(frozen=True)
class GroundedRun:
    result: GroundedRunResult
    ledger: RetrievedChunkLedger
    scope: FilingScope
    grounding_retries: int = 0

    @property
    def retrieved_chunks(self) -> tuple[SearchResult, ...]:
        return self.ledger.snapshot()

    @property
    def resolved_citations(self) -> tuple[ResolvedCitation, ...]:
        if not isinstance(self.result, Answer):
            return ()
        return resolve_citations(self.result.citations, ledger=self.ledger)

    @property
    def exit_code(self) -> int:
        if isinstance(self.result, Answer):
            return EXIT_ANSWER
        if isinstance(self.result, InsufficientEvidence):
            return EXIT_INSUFFICIENT_EVIDENCE
        return EXIT_GROUNDING_FAILURE


def run_grounded_answer(
    question: str,
    *,
    retriever: DocumentRetriever,
    scope: FilingScope | None = None,
    model: str | Model = DEFAULT_MODEL,
    user_id: UUID | None = None,
    thread_id: UUID | None = None,
) -> GroundedRun:
    """Run one question end to end and return a typed outcome.

    Retrieval happens inside the agent's tools, so the ledger is the only record of
    what the model actually saw. `scope` is a hint passed to the model, not a filter
    applied behind its back.
    """

    requested_scope = (scope or FilingScope()).normalized()
    deps = DocumentAgentDeps(
        user_id=user_id or uuid4(),
        thread_id=thread_id or uuid4(),
        retriever=retriever,
        grounding_validator=GroundingValidator(),
        ledger=RetrievedChunkLedger(),
    )
    agent = build_document_agent(model)
    prompt = _build_prompt(question, requested_scope)

    retries = 0
    try:
        run_result = agent.run_sync(prompt, deps=deps)
        result: GroundedRunResult = run_result.output
        retries = _count_grounding_retries(run_result.all_messages())
    except UnexpectedModelBehavior as exc:
        result = GroundingFailure(
            what_was_searched=requested_scope,
            detail=str(exc),
            chunks_seen=len(deps.ledger),
        )
        retries = OUTPUT_RETRIES

    return GroundedRun(
        result=result,
        ledger=deps.ledger,
        scope=requested_scope,
        grounding_retries=retries,
    )


def _count_grounding_retries(messages: Sequence[ModelMessage]) -> int:
    return sum(
        1
        for message in messages
        for part in getattr(message, "parts", ())
        if isinstance(part, RetryPromptPart)
        and str(part.tool_name or "").startswith("final_result")
    )


def _build_prompt(question: str, scope: FilingScope) -> str:
    if not (scope.tickers or scope.fiscal_years or scope.sections):
        return question

    lines = [question, "", "Suggested search scope:"]
    if scope.tickers:
        lines.append(f"- tickers: {', '.join(scope.tickers)}")
    if scope.fiscal_years:
        lines.append(
            f"- fiscal years: {', '.join(str(year) for year in scope.fiscal_years)}"
        )
    if scope.sections:
        lines.append(f"- sections: {', '.join(scope.sections)}")
    return "\n".join(lines)
