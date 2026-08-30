from __future__ import annotations

from datetime import date
from pathlib import Path

from ingest.parser import parse_filing
from ingest.types import FilingMetadata


def test_parser_prefers_body_sections_over_table_of_contents(tmp_path: Path) -> None:
    filing_path = _write_html(
        tmp_path,
        """
        <html><body>
          <table>
            <tr><td>Item 1.</td><td>Business</td><td>1</td></tr>
            <tr><td>Item 1A.</td><td>Risk Factors</td><td>2</td></tr>
            <tr><td>Item 7.</td><td>Management's Discussion</td><td>3</td></tr>
            <tr><td>Item 7A.</td><td>Quantitative and Qualitative</td><td>4</td></tr>
            <tr><td>Item 8.</td><td>Financial Statements</td><td>5</td></tr>
          </table>
          <hr style="page-break-after: always" />
          <div>Item 1. Business</div><p>Real business section.</p>
          <div>Item 1A. Risk Factors</div><p>Real risk section.</p>
          <div>Item 7. Management's Discussion and Analysis</div><p>Real MD&amp;A.</p>
          <div>Item 7A. Quantitative and Qualitative Disclosures</div><p>Real market risk.</p>
          <div>Item 8. Financial Statements and Supplementary Data</div>
          <p>Real financial statements.</p>
          <div>Item 9. Changes and Disagreements</div>
        </body></html>
        """,
    )

    parsed = parse_filing(filing_path, _metadata(filing_path))

    assert [section.label for section in parsed.sections] == [
        "item_1",
        "item_1a",
        "item_7",
        "item_7a",
        "item_8",
    ]
    assert parsed.sections[0].start_page == 2
    assert "Real business section." in parsed.sections[0].markdown
    assert "Item 1. Business | 1" not in parsed.sections[0].markdown
    assert "Real financial statements." in parsed.sections[-1].markdown
    assert "Item 9. Changes" not in parsed.sections[-1].markdown


def test_parser_preserves_tables_as_markdown(tmp_path: Path) -> None:
    filing_path = _write_html(
        tmp_path,
        """
        <html><body>
          <div>Item 1. Business</div>
          <table><tr><th>Year</th><th>Revenue</th></tr><tr><td>2024</td><td>$10</td></tr></table>
          <div>Item 1A. Risk Factors</div><p>Risk.</p>
          <div>Item 7. Management's Discussion and Analysis</div><p>MD&amp;A.</p>
          <div>Item 7A. Quantitative and Qualitative Disclosures</div><p>Market risk.</p>
          <div>Item 8. Financial Statements and Supplementary Data</div><p>Financials.</p>
        </body></html>
        """,
    )

    parsed = parse_filing(filing_path, _metadata(filing_path))

    assert "| Year | Revenue |" in parsed.sections[0].markdown
    assert "| 2024 | $10 |" in parsed.sections[0].markdown


def test_parser_cleans_sec_layout_table_artifacts(tmp_path: Path) -> None:
    filing_path = _write_html(
        tmp_path,
        """
        <html><body>
          <div>Item 1. Business</div>
          <table>
            <tr>
              <th>Revenue</th><th>Revenue</th><th></th><th>Year</th><th>Year</th>
            </tr>
            <tr>
              <td>Services &amp; support</td><td>Services &amp; support</td>
              <td></td><td>$</td><td>109,158</td>
            </tr>
          </table>
          <div>Item 1A. Risk Factors</div><p>Risk.</p>
          <div>Item 7. Management's Discussion and Analysis</div><p>MD&amp;A.</p>
          <div>Item 7A. Quantitative and Qualitative Disclosures</div><p>Market risk.</p>
          <div>Item 8. Financial Statements and Supplementary Data</div><p>Financials.</p>
        </body></html>
        """,
    )

    parsed = parse_filing(filing_path, _metadata(filing_path))

    assert "| Revenue | Year |" in parsed.sections[0].markdown
    assert "| Services & support | $109,158 |" in parsed.sections[0].markdown
    assert "Services &amp; support" not in parsed.normalized_markdown
    assert "| Revenue | Revenue |" not in parsed.sections[0].markdown


def test_parser_reads_section_headings_rendered_as_tables(tmp_path: Path) -> None:
    filing_path = _write_html(
        tmp_path,
        """
        <html><body>
          <table><tr><td>Item 1.</td><td>Business</td></tr></table>
          <p>Business section.</p>
          <table><tr><td>Item 1A.</td><td>Risk Factors</td></tr></table>
          <p>Risk section.</p>
          <table>
            <tr>
              <td>Item 7.</td>
              <td>Management's Discussion and Analysis</td>
            </tr>
          </table>
          <p>MD&amp;A section.</p>
          <table>
            <tr>
              <td>Item 7A.</td>
              <td>Quantitative and Qualitative Disclosures</td>
            </tr>
          </table>
          <p>Market risk section.</p>
          <table>
            <tr>
              <td>Item 8.</td>
              <td>Financial Statements and Supplementary Data</td>
            </tr>
          </table>
          <p>Financial section.</p>
        </body></html>
        """,
    )

    parsed = parse_filing(filing_path, _metadata(filing_path))

    assert [section.label for section in parsed.sections] == [
        "item_1",
        "item_1a",
        "item_7",
        "item_7a",
        "item_8",
    ]
    assert "| Item 1. | Business |" in parsed.sections[0].markdown
    assert "Financial section." in parsed.sections[-1].markdown


def test_parser_uses_section_only_when_page_markers_are_absent(tmp_path: Path) -> None:
    filing_path = _write_html(
        tmp_path,
        """
        <html><body>
          <div>Item 1. Business</div><p>Business.</p>
          <div>Item 1A. Risk Factors</div><p>Risk.</p>
          <div>Item 7. Management's Discussion and Analysis</div><p>MD&amp;A.</p>
          <div>Item 7A. Quantitative and Qualitative Disclosures</div><p>Market risk.</p>
          <div>Item 8. Financial Statements and Supplementary Data</div><p>Financials.</p>
        </body></html>
        """,
    )

    parsed = parse_filing(filing_path, _metadata(filing_path))

    assert parsed.sections[0].start_page is None
    assert "<!-- page" not in parsed.normalized_markdown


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
