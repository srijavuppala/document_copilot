# /// script
# requires-python = ">=3.12"
# ///

from __future__ import annotations

import argparse
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent
DEFAULT_DOWNLOADS_DIR = DATA_DIR / "downloads"
DEFAULT_OUTPUT_DIR = DATA_DIR / "markdown"
HTML_SUFFIXES = {".html", ".htm", ".xhtml"}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert downloaded SEC HTML filings to Markdown with Docling.",
    )
    parser.add_argument(
        "--downloads-dir",
        type=Path,
        default=DEFAULT_DOWNLOADS_DIR,
        help="Directory containing the downloaded HTML files and manifest.json.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory where Markdown files and the Markdown manifest are written.",
    )
    parser.add_argument(
        "--ticker",
        action="append",
        dest="tickers",
        help="Limit to one ticker. May be passed multiple times.",
    )
    parser.add_argument("--limit", type=int, help="Limit number of filings converted.")
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Clear the output directory before converting.",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip Markdown files that already exist.",
    )
    args = parser.parse_args()

    convert_downloads_to_markdown(
        downloads_dir=args.downloads_dir,
        output_dir=args.output_dir,
        tickers={ticker.upper() for ticker in args.tickers} if args.tickers else None,
        limit=args.limit,
        clear=args.clear,
        skip_existing=args.skip_existing,
    )


def convert_downloads_to_markdown(
    *,
    downloads_dir: Path,
    output_dir: Path,
    tickers: set[str] | None = None,
    limit: int | None = None,
    clear: bool = False,
    skip_existing: bool = False,
) -> dict[str, Any]:
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.document_converter import DocumentConverter
    except ImportError as exc:
        msg = (
            "Docling is not importable. Run this with the backend environment, e.g. "
            "`backend/.venv/bin/python data/convert_downloads_to_markdown.py`."
        )
        raise SystemExit(msg) from exc

    downloads_dir = downloads_dir.resolve()
    output_dir = output_dir.resolve()
    manifest = load_manifest(downloads_dir)
    selected_filings = select_filings(
        manifest["filings"],
        tickers=tickers,
        limit=limit,
    )

    if clear and output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / ".gitkeep").touch()

    converter = DocumentConverter(allowed_formats=[InputFormat.HTML])
    markdown_filings = []

    for index, entry in enumerate(selected_filings, start=1):
        source_rel = Path(entry["local_path"])
        source_path = downloads_dir / source_rel
        if source_path.suffix.lower() not in HTML_SUFFIXES:
            raise ValueError(f"Expected an HTML file, got: {source_rel}")
        if not source_path.exists():
            raise FileNotFoundError(f"Downloaded filing not found: {source_path}")

        markdown_rel = source_rel.with_suffix(".md")
        markdown_path = output_dir / markdown_rel
        markdown_path.parent.mkdir(parents=True, exist_ok=True)

        action = "Skipping" if skip_existing and markdown_path.exists() else "Converting"
        print(f"[{index}/{len(selected_filings)}] {action} {source_rel}")

        if not (skip_existing and markdown_path.exists()):
            result = converter.convert(source_path)
            markdown = result.document.export_to_markdown()
            markdown_path.write_text(ensure_trailing_newline(markdown), encoding="utf-8")

        markdown_entry = dict(entry)
        markdown_entry["source_html_path"] = entry["local_path"]
        markdown_entry["local_path"] = markdown_rel.as_posix()
        markdown_entry["markdown_file_size_bytes"] = markdown_path.stat().st_size
        markdown_filings.append(markdown_entry)

    markdown_manifest = build_markdown_manifest(
        source_manifest=manifest,
        downloads_dir=downloads_dir,
        output_dir=output_dir,
        markdown_filings=markdown_filings,
    )
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(markdown_manifest, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Converted {len(markdown_filings)} filing(s) to {output_dir}")
    print(f"Markdown manifest: {manifest_path}")
    return markdown_manifest


def load_manifest(downloads_dir: Path) -> dict[str, Any]:
    manifest_path = downloads_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if "filings" not in manifest or not isinstance(manifest["filings"], list):
        raise ValueError("Manifest must contain a filings list")
    return manifest


def select_filings(
    filings: list[dict[str, Any]],
    *,
    tickers: set[str] | None,
    limit: int | None,
) -> list[dict[str, Any]]:
    selected = []
    for entry in filings:
        ticker = str(entry.get("ticker", "")).upper()
        if tickers is not None and ticker not in tickers:
            continue
        selected.append(entry)
        if limit is not None and len(selected) >= limit:
            break
    return selected


def build_markdown_manifest(
    *,
    source_manifest: dict[str, Any],
    downloads_dir: Path,
    output_dir: Path,
    markdown_filings: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "source": source_manifest.get("source", "SEC EDGAR"),
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "form": source_manifest.get("form"),
        "downloaded_count": source_manifest.get("downloaded_count"),
        "converted_count": len(markdown_filings),
        "conversion": {
            "tool": "docling",
            "input_format": "html",
            "output_format": "markdown",
            "source_manifest": str((downloads_dir / "manifest.json").resolve()),
            "source_downloads_dir": str(downloads_dir),
            "output_dir": str(output_dir),
        },
        "filings": markdown_filings,
    }


def ensure_trailing_newline(value: str) -> str:
    return value if value.endswith("\n") else f"{value}\n"


if __name__ == "__main__":
    main()
