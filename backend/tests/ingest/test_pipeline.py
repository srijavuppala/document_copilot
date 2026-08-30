from __future__ import annotations

from pathlib import Path

from ingest.pipeline import parse_downloaded_filings

DATA_DOWNLOADS = Path(__file__).resolve().parents[3] / "data" / "downloads"


def test_all_downloaded_filings_parse_into_chunks() -> None:
    parsed_filings = parse_downloaded_filings(DATA_DOWNLOADS)

    assert len(parsed_filings) == 25
    assert all(len(parsed.sections) == 5 for parsed, _ in parsed_filings)
    assert sum(len(chunks) for _, chunks in parsed_filings) > 1_000
