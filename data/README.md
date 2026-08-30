# Data

Local data artifacts for development live here.

- `downloads/` holds raw source files fetched from SEC EDGAR, grouped by year.
- `markdown/` holds Docling-converted Markdown files with the same year layout.
- Downloaded payloads are gitignored because the corpus can get large.
- Fetch a sample corpus with `uv run data/download.py`
- Convert downloaded HTML filings to Markdown with:

```bash
backend/.venv/bin/python data/convert_downloads_to_markdown.py
```

The converter writes `data/markdown/manifest.json` and updates each manifest
entry's `local_path` to point at the Markdown file. The original HTML path is
preserved as `source_html_path`.
