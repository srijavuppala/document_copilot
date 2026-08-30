from __future__ import annotations

from datetime import date
from pathlib import Path

from ingest.chunker import chunk_filing
from ingest.parser import parse_filing
from ingest.types import FilingMetadata


def test_chunker_adds_context_header_and_metadata(tmp_path: Path) -> None:
    filing_path = _write_html(
        tmp_path,
        """
        <html><body>
          <div>Item 1. Business</div><p>Business overview.</p>
          <div>Item 1A. Risk Factors</div><p>Risk.</p>
          <div>Item 7. Management's Discussion and Analysis</div><p>MD&amp;A.</p>
          <div>Item 7A. Quantitative and Qualitative Disclosures</div><p>Market risk.</p>
          <div>Item 8. Financial Statements and Supplementary Data</div><p>Financials.</p>
        </body></html>
        """,
    )
    parsed = parse_filing(filing_path, _metadata(filing_path))

    chunks = chunk_filing(parsed)

    assert chunks[0].chunk_index == 0
    assert chunks[0].chunk_text.startswith("Apple Inc. - FY2024 10-K - Item 1")
    assert chunks[0].metadata["ticker"] == "AAPL"
    assert chunks[0].metadata["section_label"] == "item_1"
    assert chunks[0].metadata["source_url"] == "https://www.sec.gov/example"


def test_chunker_never_mixes_section_labels(tmp_path: Path) -> None:
    filing_path = _write_html(tmp_path, _long_filing_html())
    parsed = parse_filing(filing_path, _metadata(filing_path))

    chunks = chunk_filing(parsed)

    section_labels = {chunk.metadata["section_label"] for chunk in chunks}
    assert section_labels == {"item_1", "item_1a", "item_7", "item_7a", "item_8"}
    assert all(chunk.token_count > 0 for chunk in chunks)


def test_chunker_keeps_oversized_tables_whole(tmp_path: Path) -> None:
    table_row = "<tr><td>2024</td><td>" + " ".join(["revenue"] * 950) + "</td></tr>"
    filing_path = _write_html(
        tmp_path,
        f"""
        <html><body>
          <div>Item 1. Business</div>
          <table><tr><th>Year</th><th>Metric</th></tr>{table_row}</table>
          <div>Item 1A. Risk Factors</div><p>Risk.</p>
          <div>Item 7. Management's Discussion and Analysis</div><p>MD&amp;A.</p>
          <div>Item 7A. Quantitative and Qualitative Disclosures</div><p>Market risk.</p>
          <div>Item 8. Financial Statements and Supplementary Data</div><p>Financials.</p>
        </body></html>
        """,
    )
    parsed = parse_filing(filing_path, _metadata(filing_path))

    chunks = chunk_filing(parsed)

    table_chunks = [
        chunk for chunk in chunks if chunk.metadata["section_label"] == "item_1"
    ]
    assert len(table_chunks) == 2
    assert "| Year | Metric |" in table_chunks[1].chunk_text
    assert table_chunks[1].chunk_text.count("revenue") == 950


def _long_filing_html() -> str:
    repeated = " ".join(f"word{i}" for i in range(1_200))
    return f"""
    <html><body>
      <div>Item 1. Business</div><p>{repeated}</p>
      <div>Item 1A. Risk Factors</div><p>{repeated}</p>
      <div>Item 7. Management's Discussion and Analysis</div><p>{repeated}</p>
      <div>Item 7A. Quantitative and Qualitative Disclosures</div><p>{repeated}</p>
      <div>Item 8. Financial Statements and Supplementary Data</div><p>{repeated}</p>
    </body></html>
    """


def _write_html(tmp_path: Path, html: str) -> Path:
    filing_path = tmp_path / "filing.htm"
    filing_path.write_text(html, encoding="utf-8")
    return filing_path


def _metadata(path: Path) -> FilingMetadata:
    return FilingMetadata(
        ticker="AAPL",
        company="Apple Inc.",
        filing_type="10-K",
        filing_date=date(2024, 11, 1),
        report_date=date(2024, 9, 28),
        fiscal_year=2024,
        accession_number="0000320193-24-000123",
        source_url="https://www.sec.gov/example",
        local_path=path,
    )
