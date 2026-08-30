from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import SourceDocument
from ingest.manifest import COMPANIES_BY_TICKER

DEFAULT_MARKDOWN_DIR = Path("../data/markdown")


@dataclass(frozen=True)
class SourceDocumentLoadResult:
    inserted: int
    updated: int
    skipped: int

    @property
    def total(self) -> int:
        return self.inserted + self.updated + self.skipped


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Load converted Markdown filings into source_documents.",
    )
    parser.add_argument(
        "--markdown-dir",
        type=Path,
        default=DEFAULT_MARKDOWN_DIR,
        help="Directory containing Markdown filings and manifest.json.",
    )
    parser.add_argument(
        "--ticker",
        action="append",
        dest="tickers",
        help="Limit to one ticker. May be passed multiple times.",
    )
    parser.add_argument("--limit", type=int, help="Limit number of filings loaded.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse records and compare them with the database without writing.",
    )
    args = parser.parse_args()

    engine = create_engine(settings.sqlalchemy_database_url)
    result = load_source_documents(
        markdown_dir=args.markdown_dir,
        session_factory=lambda: Session(engine),
        tickers={ticker.upper() for ticker in args.tickers} if args.tickers else None,
        limit=args.limit,
        dry_run=args.dry_run,
    )

    mode = "would load" if args.dry_run else "loaded"
    print(
        f"Source documents {mode}: "
        f"{result.inserted} inserted, "
        f"{result.updated} updated, "
        f"{result.skipped} unchanged "
        f"({result.total} total)"
    )


def load_source_documents(
    *,
    markdown_dir: Path,
    session_factory: Any,
    tickers: set[str] | None = None,
    limit: int | None = None,
    dry_run: bool = False,
) -> SourceDocumentLoadResult:
    records = load_markdown_source_records(
        markdown_dir=markdown_dir,
        tickers=tickers,
        limit=limit,
    )
    inserted = 0
    updated = 0
    skipped = 0

    with session_factory() as session:
        for record in records:
            existing = session.scalar(
                select(SourceDocument).where(
                    SourceDocument.accession_number == record["accession_number"]
                )
            )
            if existing is None:
                inserted += 1
                if not dry_run:
                    session.add(SourceDocument(**record))
                continue

            if existing.content_hash == record["content_hash"]:
                skipped += 1
                continue

            updated += 1
            if not dry_run:
                for key, value in record.items():
                    setattr(existing, key, value)

        if dry_run:
            session.rollback()
        else:
            session.commit()

    return SourceDocumentLoadResult(inserted=inserted, updated=updated, skipped=skipped)


def load_markdown_source_records(
    *,
    markdown_dir: Path,
    tickers: set[str] | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    markdown_dir = markdown_dir.resolve()
    manifest = read_markdown_manifest(markdown_dir)

    records = []
    for entry in manifest["filings"]:
        ticker = str(entry["ticker"]).upper()
        if tickers is not None and ticker not in tickers:
            continue

        records.append(build_source_document_record(markdown_dir, entry))
        if limit is not None and len(records) >= limit:
            break

    return records


def read_markdown_manifest(markdown_dir: Path) -> dict[str, Any]:
    manifest_path = markdown_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Markdown manifest not found: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if "filings" not in manifest or not isinstance(manifest["filings"], list):
        raise ValueError("Markdown manifest must contain a filings list")
    return manifest


def build_source_document_record(
    markdown_dir: Path,
    entry: dict[str, Any],
) -> dict[str, Any]:
    local_path = Path(entry["local_path"])
    if local_path.suffix.lower() != ".md":
        raise ValueError(f"Expected a Markdown file, got: {local_path}")

    markdown_path = markdown_dir / local_path
    if not markdown_path.exists():
        raise FileNotFoundError(f"Markdown filing not found: {markdown_path}")

    markdown = markdown_path.read_text(encoding="utf-8")
    ticker = str(entry["ticker"]).upper()
    report_date = date.fromisoformat(entry["report_date"])

    return {
        "ticker": ticker,
        "company": entry.get("company") or COMPANIES_BY_TICKER[ticker],
        "filing_type": entry["form"],
        "filing_date": date.fromisoformat(entry["filing_date"]),
        "fiscal_year": report_date.year,
        "accession_number": entry["accession_number"],
        "edgar_source_url": entry["source_url"],
        "normalized_markdown": markdown,
        "content_hash": hashlib.sha256(markdown.encode("utf-8")).hexdigest(),
    }


if __name__ == "__main__":
    main()
