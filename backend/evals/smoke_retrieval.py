"""Fast retrieval smoke check.

Answers one question: is retrieval actually working right now?

Most of the stack needs no model API. Full-text search, section filtering, and scope
filtering are pure Postgres, so they are checked unconditionally. Only the vector half
needs OpenAI embeddings; if that call fails the stage is reported SKIP with the reason,
and the Postgres stages still pass or fail on their own merits.

    uv run python -m evals.smoke_retrieval
    uv run python -m evals.smoke_retrieval --skip-vector
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.config import settings
from app.retrieval import DocumentRetriever
from app.retrieval.queries import full_text_search, vector_search
from app.retrieval.sections import SECTION_LABELS, UnknownSectionError
from app.retrieval.types import FilingScope
from ingest.embeddings import OpenAIEmbeddingClient

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"

EXPECTED_DOCUMENTS = 25
EXPECTED_TICKERS = ("AAPL", "AMZN", "GOOGL", "MSFT", "NVDA")
DEFAULT_QUERY = "revenue"


@dataclass
class Stage:
    name: str
    status: str
    detail: str

    def render(self) -> str:
        mark = {PASS: "ok  ", FAIL: "FAIL", SKIP: "skip"}[self.status]
        return f"  [{mark}] {self.name}: {self.detail}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-check retrieval.")
    parser.add_argument("--query", default=DEFAULT_QUERY)
    parser.add_argument(
        "--skip-vector",
        action="store_true",
        help="Skip stages that need OpenAI embeddings.",
    )
    args = parser.parse_args()

    engine = create_engine(settings.sqlalchemy_database_url)

    def session_factory() -> Session:
        return Session(engine)

    stages: list[Stage] = []
    stages.append(_check_corpus(session_factory))

    # Nothing below can pass if the corpus is not there.
    if stages[0].status == FAIL:
        return _report(stages)

    stages.append(_check_full_text(session_factory, args.query))
    stages.append(_check_section_filter(session_factory, args.query))
    stages.append(_check_scope_filter(session_factory, args.query))
    stages.append(_check_unknown_section_raises())
    stages.extend(_check_vector_stages(session_factory, args.query, args.skip_vector))

    return _report(stages)


def _check_corpus(session_factory: Callable[[], Session]) -> Stage:
    try:
        with session_factory() as session:
            documents = session.scalar(text("select count(*) from source_documents"))
            chunks = session.scalar(text("select count(*) from document_chunks"))
            embedded = session.scalar(
                text("select count(*) from document_chunks where embedding is not null")
            )
            indexed = session.scalar(
                text(
                    "select count(*) from document_chunks "
                    "where search_vector is not null"
                )
            )
            tickers = tuple(
                row[0]
                for row in session.execute(
                    text("select distinct ticker from source_documents order by 1")
                )
            )
    except Exception as exc:  # noqa: BLE001 - report, do not crash the smoke run
        return Stage("corpus", FAIL, f"database unreachable: {exc}")

    problems = []
    if documents != EXPECTED_DOCUMENTS:
        problems.append(f"expected {EXPECTED_DOCUMENTS} documents, found {documents}")
    if not chunks:
        problems.append("no chunks")
    if chunks and embedded != chunks:
        problems.append(f"{chunks - embedded} chunks missing embeddings")
    if chunks and indexed != chunks:
        problems.append(f"{chunks - indexed} chunks missing search_vector")
    if tuple(tickers) != EXPECTED_TICKERS:
        problems.append(f"tickers {tickers} != {EXPECTED_TICKERS}")

    detail = f"{documents} documents, {chunks} chunks, {embedded} embedded"
    if problems:
        return Stage("corpus", FAIL, f"{detail} - " + "; ".join(problems))
    return Stage("corpus", PASS, detail)


def _check_full_text(session_factory: Callable[[], Session], query: str) -> Stage:
    """Postgres full-text search. No model API involved."""

    try:
        with session_factory() as session:
            results = full_text_search(
                session, query=query, scope=FilingScope(), limit=10
            )
    except Exception as exc:  # noqa: BLE001
        return Stage("full-text search", FAIL, f"query raised: {exc}")

    if not results:
        return Stage("full-text search", FAIL, f"no results for {query!r}")
    if not all(result.chunk_text for result in results):
        return Stage("full-text search", FAIL, "a result had empty chunk_text")
    return Stage(
        "full-text search",
        PASS,
        f"{len(results)} results for {query!r}, top score {results[0].score:.4f}",
    )


def _check_section_filter(session_factory: Callable[[], Session], query: str) -> Stage:
    """Every returned chunk must carry the requested section label."""

    section = "item_1a"
    try:
        with session_factory() as session:
            results = full_text_search(
                session,
                query=query,
                scope=FilingScope(sections=("Item 1A",)),  # alias must resolve
                limit=10,
            )
    except Exception as exc:  # noqa: BLE001
        return Stage("section filter", FAIL, f"query raised: {exc}")

    if not results:
        return Stage("section filter", FAIL, f"no results in {section}")
    labels = {str(r.metadata.get("section_label")) for r in results}
    if labels != {section}:
        return Stage("section filter", FAIL, f"leaked sections: {sorted(labels)}")
    return Stage(
        "section filter",
        PASS,
        f"{len(results)} results, all {section} (alias 'Item 1A' resolved)",
    )


def _check_scope_filter(session_factory: Callable[[], Session], query: str) -> Stage:
    """Ticker and fiscal-year filters must be honored."""

    scope = FilingScope(tickers=("aapl",), fiscal_years=(2024,))
    try:
        with session_factory() as session:
            results = full_text_search(session, query=query, scope=scope, limit=10)
    except Exception as exc:  # noqa: BLE001
        return Stage("scope filter", FAIL, f"query raised: {exc}")

    if not results:
        return Stage("scope filter", FAIL, "no results for AAPL FY2024")
    partitions = {r.partition_key for r in results}
    if partitions != {("AAPL", 2024)}:
        return Stage("scope filter", FAIL, f"leaked partitions: {sorted(partitions)}")
    return Stage("scope filter", PASS, f"{len(results)} results, all AAPL FY2024")


def _check_unknown_section_raises() -> Stage:
    """An unknown section must raise, never silently match nothing."""

    try:
        FilingScope(sections=("Item 12",)).normalized()
    except UnknownSectionError:
        return Stage("unknown section guard", PASS, "'Item 12' raises as expected")
    return Stage(
        "unknown section guard",
        FAIL,
        "'Item 12' did not raise - it would filter to zero rows silently",
    )


def _check_vector_stages(
    session_factory: Callable[[], Session],
    query: str,
    skip: bool,
) -> list[Stage]:
    names = ("vector search", "hybrid retriever")
    if skip:
        return [Stage(name, SKIP, "--skip-vector") for name in names]

    try:
        client = OpenAIEmbeddingClient()
        embedding = client.embed_texts([query])[0]
    except Exception as exc:  # noqa: BLE001
        reason = f"embeddings unavailable: {type(exc).__name__}"
        detail = str(exc)
        if "billing_not_active" in detail:
            reason = "embeddings unavailable: OpenAI account not active (billing)"
        return [Stage(name, SKIP, reason) for name in names]

    stages = []
    try:
        with session_factory() as session:
            results = vector_search(
                session,
                query_embedding=embedding,
                scope=FilingScope(),
                limit=10,
            )
        stages.append(
            Stage("vector search", PASS, f"{len(results)} results")
            if results
            else Stage("vector search", FAIL, "no results")
        )
    except Exception as exc:  # noqa: BLE001
        stages.append(Stage("vector search", FAIL, f"query raised: {exc}"))

    try:
        retriever = DocumentRetriever(
            session_factory=session_factory, embedding_client=client
        )
        scope = FilingScope(tickers=("AAPL", "MSFT"), fiscal_years=(2023, 2024))
        response = retriever.search_filings(query, scope, k=20)
        covered = {r.partition_key for r in response.results}
        expected = {(t, y) for t in ("AAPL", "MSFT") for y in (2023, 2024)}
        missing = expected - covered
        stages.append(
            Stage(
                "hybrid retriever",
                FAIL if missing else PASS,
                f"{len(response.results)} results across {len(covered)}/"
                f"{len(expected)} partitions"
                + (f", missing {sorted(missing)}" if missing else ""),
            )
        )
    except Exception as exc:  # noqa: BLE001
        stages.append(Stage("hybrid retriever", FAIL, f"raised: {exc}"))

    return stages


def _report(stages: list[Stage]) -> int:
    failed = [s for s in stages if s.status == FAIL]
    skipped = [s for s in stages if s.status == SKIP]

    print("retrieval smoke check")
    print(f"  sections: {', '.join(SECTION_LABELS)}")
    print()
    for stage in stages:
        print(stage.render())
    print()

    if failed:
        print(f"FAILED ({len(failed)} of {len(stages)} stages)", file=sys.stderr)
        return 1
    if skipped:
        print(f"PASSED with {len(skipped)} skipped")
        return 0
    print("PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
