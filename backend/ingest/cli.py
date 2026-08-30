from __future__ import annotations

import argparse
from pathlib import Path

from ingest.pipeline import parse_downloaded_filings

EMBEDDING_PRICE_PER_MILLION_TOKENS = 0.02


def main() -> None:
    parser = argparse.ArgumentParser(description="Dry-run SEC filing ingestion.")
    parser.add_argument(
        "--downloads-dir",
        type=Path,
        default=Path("../data/downloads"),
        help="Directory containing manifest.json and filing HTML files.",
    )
    parser.add_argument(
        "--ticker",
        action="append",
        dest="tickers",
        help="Limit to one ticker. May be passed multiple times.",
    )
    parser.add_argument("--limit", type=int, help="Limit number of filings parsed.")
    args = parser.parse_args()

    tickers = {ticker.upper() for ticker in args.tickers} if args.tickers else None
    parsed_filings = parse_downloaded_filings(
        args.downloads_dir,
        tickers=tickers,
        limit=args.limit,
    )
    document_count = len(parsed_filings)
    chunks = [chunk for _, filing_chunks in parsed_filings for chunk in filing_chunks]
    token_total = sum(chunk.token_count for chunk in chunks)
    estimated_cost = token_total / 1_000_000 * EMBEDDING_PRICE_PER_MILLION_TOKENS

    print(f"Documents parsed: {document_count}")
    print(f"Chunks prepared: {len(chunks)}")
    print(f"Token estimate: {token_total}")
    print(f"Estimated embedding cost: ${estimated_cost:.4f}")


if __name__ == "__main__":
    main()
