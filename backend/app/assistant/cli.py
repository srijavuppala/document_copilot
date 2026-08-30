from __future__ import annotations

import argparse
import sys

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.assistant.agent import DEFAULT_MODEL
from app.assistant.runner import run_grounded_answer
from app.config import settings
from app.retrieval import DocumentRetriever, FilingScope
from app.retrieval.sections import SECTION_LABELS, UnknownSectionError
from ingest.embeddings import OpenAIEmbeddingClient


def main() -> int:
    parser = argparse.ArgumentParser(description="Ask Document Copilot from the CLI.")
    parser.add_argument("question")
    parser.add_argument("--ticker", action="append", dest="tickers")
    parser.add_argument("--year", action="append", type=int, dest="years")
    parser.add_argument(
        "--section",
        action="append",
        dest="sections",
        help=f"One of: {', '.join(SECTION_LABELS)}. May be passed multiple times.",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()

    try:
        scope = FilingScope(
            tickers=tuple(args.tickers or ()),
            fiscal_years=tuple(args.years or ()),
            sections=tuple(args.sections or ()),
        ).normalized()
    except UnknownSectionError as exc:
        parser.error(str(exc))

    engine = create_engine(settings.sqlalchemy_database_url)
    retriever = DocumentRetriever(
        session_factory=lambda: Session(engine),
        embedding_client=OpenAIEmbeddingClient(),
    )
    run = run_grounded_answer(
        args.question,
        retriever=retriever,
        scope=scope,
        model=args.model,
    )

    print(run.result.model_dump_json(indent=2))
    for citation in run.resolved_citations:
        print(f"\n[{citation.citation_index}] {citation.source.label()}")
        print(f'    "{citation.quote}"')
        print(f"    {citation.source.edgar_url}")
    print(
        f"\nchunks seen: {len(run.ledger)}  outcome: {type(run.result).__name__}",
        file=sys.stderr,
    )
    return run.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
