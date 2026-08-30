from __future__ import annotations

from pathlib import Path

from ingest.manifest import load_manifest

DATA_DOWNLOADS = Path(__file__).resolve().parents[3] / "data" / "downloads"


def test_load_manifest_reads_local_filing_metadata() -> None:
    filings = load_manifest(DATA_DOWNLOADS)

    assert len(filings) == 25
    assert filings[0].ticker == "AAPL"
    assert filings[0].company == "Apple Inc."
    assert filings[0].fiscal_year == 2025
    assert filings[0].local_path.exists()
