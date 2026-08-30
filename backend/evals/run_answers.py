"""Answer-generation evals over the ten golden questions.

Separate CLI from `run_retrieval.py`: this one spends model tokens and takes minutes,
so it should be run intentionally.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.assistant.agent import DEFAULT_MODEL
from app.assistant.citations import ResolvedCitation
from app.assistant.outputs import Answer, InsufficientEvidence
from app.assistant.runner import GroundedRun, GroundingFailure, run_grounded_answer
from app.config import settings
from app.grounding.validator import quote_in_chunk
from app.retrieval import DocumentRetriever
from evals.golden import GOLDEN_QUESTIONS, GoldenQuestion
from ingest.embeddings import OpenAIEmbeddingClient


def main() -> int:
    parser = argparse.ArgumentParser(description="Run grounded-answer evals.")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "--question",
        action="append",
        type=int,
        dest="question_ids",
        help="Limit to one golden question id. May be passed multiple times.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Write the report here after each question, so a mid-run failure "
        "does not discard completed work.",
    )
    args = parser.parse_args()

    engine = create_engine(settings.sqlalchemy_database_url)
    retriever = DocumentRetriever(
        session_factory=lambda: Session(engine),
        embedding_client=OpenAIEmbeddingClient(),
    )
    selected = [
        golden
        for golden in GOLDEN_QUESTIONS
        if not args.question_ids or golden.id in args.question_ids
    ]

    reports = []
    for golden in selected:
        print(f"running question {golden.id}...", file=sys.stderr, flush=True)
        try:
            run = run_grounded_answer(
                golden.question,
                retriever=retriever,
                scope=golden.scope,
                model=args.model,
            )
        except Exception as exc:  # noqa: BLE001 - one bad question must not lose the rest
            print(f"  question {golden.id} errored: {exc}", file=sys.stderr, flush=True)
            reports.append(build_error_report(golden, exc))
        else:
            reports.append(build_answer_report(golden, run))

        if args.output:
            args.output.write_text(
                json.dumps(summarize(reports), indent=2, sort_keys=True),
                encoding="utf-8",
            )

    report = summarize(reports)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["all_passed"] else 1


def build_answer_report(golden: GoldenQuestion, run: GroundedRun) -> dict[str, object]:
    result = run.result
    chunks_by_id = {chunk.chunk_id: chunk for chunk in run.retrieved_chunks}
    errors: list[str] = []

    outcome = type(result).__name__
    citation_count = 0
    filings_cited: set[str] = set()
    resolved_citations: tuple[ResolvedCitation, ...] = ()

    if isinstance(result, GroundingFailure):
        errors.append(f"Grounding failure: {result.detail}")
    elif isinstance(result, InsufficientEvidence):
        if not golden.expects_refusal:
            errors.append("Refused a question that the corpus should answer.")
    elif isinstance(result, Answer):
        if golden.expects_refusal:
            errors.append("Answered a question that should have been refused.")
        citation_count = len(result.citations)
        all_citations_in_ledger = True
        for citation in result.citations:
            chunk = chunks_by_id.get(citation.chunk_id)
            if chunk is None:
                errors.append(f"Citation not in ledger: {citation.chunk_id}")
                all_citations_in_ledger = False
                continue
            filings_cited.add(_filing_key(chunk.metadata))
            if not quote_in_chunk(citation.quote, chunk.chunk_text):
                errors.append(f"Quote not in cited chunk: {citation.chunk_id}")
        # resolve_citations trusts every chunk id is in the ledger, a guarantee only
        # true once every citation above has cleared the ledger check.
        if all_citations_in_ledger:
            resolved_citations = run.resolved_citations

    return {
        "id": golden.id,
        "outcome": outcome,
        "expects_refusal": golden.expects_refusal,
        "citation_count": citation_count,
        "filings_cited": sorted(filings_cited),
        "citations": [c.model_dump(mode="json") for c in resolved_citations],
        "chunks_seen": len(run.ledger),
        "grounding_retries": run.grounding_retries,
        "errors": errors,
        "pass": not errors,
    }


def build_error_report(golden: GoldenQuestion, exc: Exception) -> dict[str, object]:
    """A question that never produced an outcome, e.g. the model API refused."""

    return {
        "id": golden.id,
        "outcome": "RunError",
        "expects_refusal": golden.expects_refusal,
        "citation_count": 0,
        "filings_cited": [],
        "citations": [],
        "chunks_seen": 0,
        "grounding_retries": 0,
        "errors": [f"{type(exc).__name__}: {exc}"],
        "pass": False,
    }


def summarize(reports: list[dict[str, object]]) -> dict[str, object]:
    return {
        "questions": reports,
        "all_passed": all(item["pass"] for item in reports),
        "grounding_failures": sum(
            1 for item in reports if item["outcome"] == "GroundingFailure"
        ),
        "citation_errors": sum(len(item["errors"]) for item in reports),  # type: ignore[arg-type]
        "refusals": sum(
            1 for item in reports if item["outcome"] == "InsufficientEvidence"
        ),
        "run_errors": sum(1 for item in reports if item["outcome"] == "RunError"),
        "questions_completed": sum(
            1 for item in reports if item["outcome"] != "RunError"
        ),
    }


def _filing_key(metadata: dict[str, object]) -> str:
    return f"{metadata.get('ticker')} FY{metadata.get('fiscal_year')}"


if __name__ == "__main__":
    raise SystemExit(main())
