from __future__ import annotations

from uuid import UUID

from app.retrieval.types import FilingScope, SearchResult
from evals.golden import GOLDEN_QUESTIONS, GoldenQuestion
from evals.run_retrieval import DEFAULT_K, build_question_report


def test_golden_questions_cover_client_brief_ten_questions() -> None:
    assert len(GOLDEN_QUESTIONS) == 10
    assert GOLDEN_QUESTIONS[5].scope.sections == ("item_1a",)
    assert GOLDEN_QUESTIONS[9].expects_refusal is True


def test_default_eval_k_is_fifty() -> None:
    assert DEFAULT_K == 50


def test_question_report_passes_when_every_partition_and_section_is_covered() -> None:
    golden = _golden(("AAPL", "MSFT"), (2025,), ("item_7", "item_8"))
    results = (
        _result("AAPL", 2025, "item_8"),
        _result("MSFT", 2025, "item_7"),
    )

    report = build_question_report(golden, results)

    assert report["section_recall"] == 1.0
    assert report["partition_coverage"] == 1.0
    assert report["covered_partitions"] == [["AAPL", 2025], ["MSFT", 2025]]
    assert report["missing_partitions"] == []
    assert report["pass"] is True


def test_question_report_reports_missing_partitions_and_fails() -> None:
    golden = _golden(("AAPL", "MSFT", "NVDA"), (2025,), ("item_7", "item_8"))
    results = (
        _result("AAPL", 2025, "item_8"),
        _result("MSFT", 2025, "item_7"),
    )

    report = build_question_report(golden, results)

    assert report["partition_coverage"] == 2 / 3
    assert report["missing_partitions"] == [["NVDA", 2025]]
    assert report["pass"] is False


def test_question_report_fails_when_no_expected_section_is_retrieved() -> None:
    golden = _golden(("AAPL",), (2025,), ("item_1a",))
    results = (_result("AAPL", 2025, "item_8"),)

    report = build_question_report(golden, results)

    assert report["partition_coverage"] == 1.0
    assert report["section_recall"] == 0.0
    assert report["pass"] is False


def test_question_report_carries_partitions_that_returned_nothing() -> None:
    golden = _golden(("AAPL", "NVDA"), (2025,), ("item_8",))
    results = (_result("AAPL", 2025, "item_8"),)

    report = build_question_report(golden, results, empty_partitions=(("NVDA", 2025),))

    assert report["empty_partitions"] == [["NVDA", 2025]]


def _golden(
    tickers: tuple[str, ...],
    fiscal_years: tuple[int, ...],
    sections: tuple[str, ...],
) -> GoldenQuestion:
    return GoldenQuestion(
        id=1,
        question="revenue",
        scope=FilingScope(
            tickers=tickers, fiscal_years=fiscal_years, sections=sections
        ),
        expected_tickers=tickers,
        expected_fiscal_years=fiscal_years,
        expected_sections=sections,
    )


def _result(ticker: str, fiscal_year: int, section: str) -> SearchResult:
    return SearchResult(
        chunk_id=UUID(int=hash((ticker, fiscal_year, section)) & (2**128 - 1)),
        document_id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
        chunk_index=0,
        chunk_text="Revenue was disclosed.",
        score=1.0,
        source="test",
        metadata={
            "ticker": ticker,
            "fiscal_year": fiscal_year,
            "section_label": section,
        },
    )


def test_answer_report_flags_a_citation_missing_from_the_ledger() -> None:
    from app.assistant.deps import RetrievedChunkLedger
    from app.assistant.outputs import Answer, Citation
    from app.assistant.runner import GroundedRun
    from evals.run_answers import build_answer_report

    golden = _golden(("AAPL",), (2025,), ("item_8",))
    ledger = RetrievedChunkLedger()
    run = GroundedRun(
        result=Answer(
            prose="Revenue grew [1].",
            citations=[
                Citation(
                    citation_index=1,
                    chunk_id=UUID("99999999-9999-4999-8999-999999999999"),
                    quote="Revenue grew.",
                )
            ],
        ),
        ledger=ledger,
        scope=golden.scope,
    )

    report = build_answer_report(golden, run)

    assert report["pass"] is False
    assert "Citation not in ledger" in report["errors"][0]


def test_answer_report_flags_an_unexpected_refusal() -> None:
    from app.assistant.deps import RetrievedChunkLedger
    from app.assistant.outputs import InsufficientEvidence
    from app.assistant.runner import GroundedRun
    from evals.run_answers import build_answer_report

    golden = _golden(("AAPL",), (2025,), ("item_8",))
    run = GroundedRun(
        result=InsufficientEvidence(
            what_was_searched=golden.scope, what_is_missing="nothing found"
        ),
        ledger=RetrievedChunkLedger(),
        scope=golden.scope,
    )

    report = build_answer_report(golden, run)

    assert report["pass"] is False
    assert report["outcome"] == "InsufficientEvidence"


def test_answer_report_accepts_the_expected_refusal_on_question_ten() -> None:
    from app.assistant.deps import RetrievedChunkLedger
    from app.assistant.outputs import InsufficientEvidence
    from app.assistant.runner import GroundedRun
    from evals.run_answers import build_answer_report

    golden = GOLDEN_QUESTIONS[9]
    run = GroundedRun(
        result=InsufficientEvidence(
            what_was_searched=golden.scope,
            what_is_missing="The filings do not establish a causal margin link.",
        ),
        ledger=RetrievedChunkLedger(),
        scope=golden.scope,
    )

    report = build_answer_report(golden, run)

    assert golden.expects_refusal is True
    assert report["pass"] is True


def test_error_report_records_a_failed_run_without_losing_the_suite() -> None:
    from evals.run_answers import build_error_report, summarize

    golden = _golden(("AAPL",), (2025,), ("item_8",))
    reports = [build_error_report(golden, RuntimeError("billing_not_active"))]

    summary = summarize(reports)

    assert reports[0]["outcome"] == "RunError"
    assert reports[0]["pass"] is False
    assert "billing_not_active" in reports[0]["errors"][0]
    assert summary["run_errors"] == 1
    assert summary["questions_completed"] == 0
    assert summary["all_passed"] is False
