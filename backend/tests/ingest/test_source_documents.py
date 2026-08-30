from __future__ import annotations

import json
from pathlib import Path

from ingest.source_documents import load_markdown_source_records


def test_load_markdown_source_records_builds_source_document_values(
    tmp_path: Path,
) -> None:
    markdown_dir = tmp_path / "markdown"
    filing_dir = markdown_dir / "2025"
    filing_dir.mkdir(parents=True)
    filing_path = filing_dir / "aapl_10-k_2025-10-31_0000320193-25-000079.md"
    filing_path.write_text("# Apple filing\n\nRevenue table", encoding="utf-8")
    (markdown_dir / "manifest.json").write_text(
        json.dumps(
            {
                "filings": [
                    {
                        "ticker": "AAPL",
                        "form": "10-K",
                        "filing_date": "2025-10-31",
                        "report_date": "2025-09-27",
                        "accession_number": "0000320193-25-000079",
                        "source_url": "https://example.com/aapl.htm",
                        "local_path": "2025/aapl_10-k_2025-10-31_0000320193-25-000079.md",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    records = load_markdown_source_records(markdown_dir=markdown_dir)

    assert records == [
        {
            "ticker": "AAPL",
            "company": "Apple Inc.",
            "filing_type": "10-K",
            "filing_date": records[0]["filing_date"],
            "fiscal_year": 2025,
            "accession_number": "0000320193-25-000079",
            "edgar_source_url": "https://example.com/aapl.htm",
            "normalized_markdown": "# Apple filing\n\nRevenue table",
            "content_hash": records[0]["content_hash"],
        }
    ]
    assert records[0]["filing_date"].isoformat() == "2025-10-31"
    assert len(records[0]["content_hash"]) == 64
