from __future__ import annotations

from pathlib import Path

from ingest.chunker import chunk_filing
from ingest.manifest import load_manifest
from ingest.parser import parse_filing
from ingest.types import Chunk, ParsedFiling


def parse_downloaded_filings(
    downloads_dir: Path,
    *,
    tickers: set[str] | None = None,
    limit: int | None = None,
) -> tuple[tuple[ParsedFiling, tuple[Chunk, ...]], ...]:
    selected_metadata = []
    for metadata in load_manifest(downloads_dir):
        if tickers is not None and metadata.ticker not in tickers:
            continue
        selected_metadata.append(metadata)
        if limit is not None and len(selected_metadata) >= limit:
            break

    parsed_filings = []
    for metadata in selected_metadata:
        try:
            parsed = parse_filing(metadata.local_path, metadata)
        except ValueError as exc:
            msg = (
                f"Failed to parse {metadata.ticker} FY{metadata.fiscal_year} "
                f"{metadata.accession_number}: {exc}"
            )
            raise ValueError(msg) from exc
        chunks = chunk_filing(parsed)
        parsed_filings.append((parsed, chunks))

    return tuple(parsed_filings)
