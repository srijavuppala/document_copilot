from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from dataclasses import asdict

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import settings
from app.retrieval import DocumentRetriever
from app.retrieval.types import SearchResult
from evals.golden import GOLDEN_QUESTIONS, GoldenQuestion
from ingest.embeddings import OpenAIEmbeddingClient

DEFAULT_K = 50
REQUIRED_COVERAGE_QUESTION_IDS = frozenset({1, 2, 3, 4, 5, 6, 8, 9})

PartitionKey = tuple[str | None, int | None]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run retrieval evals.")
    parser.add_argument("--k", type=int, default=DEFAULT_K)
    args = parser.parse_args()

    engine = create_engine(settings.sqlalchemy_database_url)
    retriever = DocumentRetriever(
        session_factory=lambda: Session(engine),
        embedding_client=OpenAIEmbeddingClient(),
    )
    report = run_retrieval_evals(retriever, k=args.k)
    print(json.dumps(report, indent=2, sort_keys=True))


def run_retrieval_evals(
    retriever: DocumentRetriever, *, k: int = DEFAULT_K
) -> dict[str, object]:
    question_reports = []
    for golden in GOLDEN_QUESTIONS:
        response = retriever.search_filings(golden.question, golden.scope, k=k)
        question_reports.append(
            build_question_report(
                golden,
                response.results,
                empty_partitions=response.missing_partitions,
            )
        )

    return {
        "k": k,
        "questions": question_reports,
        "all_sections_recalled": all(
            item["section_recall"] > 0 for item in question_reports
        ),
        "all_required_partitions_covered": all(
            item["partition_coverage"] == 1.0
            for item in question_reports
            if item["id"] in REQUIRED_COVERAGE_QUESTION_IDS
        ),
        "all_passed": all(
            item["pass"]
            for item in question_reports
            if item["id"] in REQUIRED_COVERAGE_QUESTION_IDS
        ),
    }


def build_question_report(
    golden: GoldenQuestion,
    results: tuple[SearchResult, ...],
    *,
    empty_partitions: Iterable[PartitionKey] = (),
) -> dict[str, object]:
    required = _required_partitions(
        golden.expected_tickers, golden.expected_fiscal_years
    )
    observed = {result.partition_key for result in results}
    covered = required & observed
    missing = required - observed
    section_recall = _section_recall(results, golden.expected_sections)
    partition_coverage = len(covered) / len(required) if required else 1.0

    return {
        "id": golden.id,
        "section_recall": section_recall,
        "partition_coverage": partition_coverage,
        "covered_partitions": _serialize_partitions(sorted(covered, key=_sort_key)),
        "missing_partitions": _serialize_partitions(sorted(missing, key=_sort_key)),
        "empty_partitions": _serialize_partitions(empty_partitions),
        "scope": asdict(golden.scope),
        "expects_refusal": golden.expects_refusal,
        "result_count": len(results),
        "pass": partition_coverage == 1.0 and section_recall > 0,
    }


def _required_partitions(
    expected_tickers: tuple[str, ...],
    expected_fiscal_years: tuple[int, ...],
) -> set[PartitionKey]:
    return {
        (ticker, fiscal_year)
        for ticker in expected_tickers
        for fiscal_year in expected_fiscal_years
    }


def _section_recall(
    results: tuple[SearchResult, ...],
    expected_sections: tuple[str, ...],
) -> float:
    expected = set(expected_sections)
    if not expected:
        return 1.0
    observed = {
        str(result.metadata.get("section_label", "")).lower() for result in results
    }
    return len(expected & observed) / len(expected)


def _serialize_partitions(
    partitions: Iterable[PartitionKey],
) -> list[list[object]]:
    return [[ticker, fiscal_year] for ticker, fiscal_year in partitions]


def _sort_key(partition: PartitionKey) -> tuple[str, int]:
    ticker, fiscal_year = partition
    return (ticker or "", fiscal_year or 0)


if __name__ == "__main__":
    main()
