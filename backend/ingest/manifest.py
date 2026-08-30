from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from ingest.types import FilingMetadata

COMPANIES_BY_TICKER = {
    "AAPL": "Apple Inc.",
    "AMZN": "Amazon.com, Inc.",
    "GOOGL": "Alphabet Inc.",
    "MSFT": "Microsoft Corporation",
    "NVDA": "NVIDIA Corporation",
}


def load_manifest(downloads_dir: Path) -> tuple[FilingMetadata, ...]:
    manifest_path = downloads_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    filings = manifest["filings"]

    return tuple(_metadata_from_entry(downloads_dir, entry) for entry in filings)


def _metadata_from_entry(downloads_dir: Path, entry: dict[str, Any]) -> FilingMetadata:
    ticker = entry["ticker"]
    report_date = date.fromisoformat(entry["report_date"])

    return FilingMetadata(
        ticker=ticker,
        company=COMPANIES_BY_TICKER[ticker],
        filing_type=entry["form"],
        filing_date=date.fromisoformat(entry["filing_date"]),
        report_date=report_date,
        fiscal_year=report_date.year,
        accession_number=entry["accession_number"],
        source_url=entry["source_url"],
        local_path=downloads_dir / entry["local_path"],
    )
