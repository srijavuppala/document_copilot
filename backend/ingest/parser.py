from __future__ import annotations

import hashlib
import html as html_stdlib
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Final

from lxml import html as lxml_html
from lxml.html import HtmlElement

from ingest.types import FilingMetadata, FilingSection, ParsedFiling, TextSegment

TARGET_SECTION_ORDER: Final = ("item_1", "item_1a", "item_7", "item_7a", "item_8")
SECTION_TITLES: Final = {
    "item_1": "Item 1 - Business",
    "item_1a": "Item 1A - Risk Factors",
    "item_7": "Item 7 - Management's Discussion and Analysis",
    "item_7a": "Item 7A - Quantitative and Qualitative Disclosures",
    "item_8": "Item 8 - Financial Statements and Supplementary Data",
}
SECTION_PATTERNS: Final = {
    "item_1": re.compile(r"^item\s+1[\.\s:-]+b\s*usiness\b", re.IGNORECASE),
    "item_1a": re.compile(
        r"^item\s+1a[\.\s:-]+ris\s*k\s+factors\b",
        re.IGNORECASE,
    ),
    "item_7": re.compile(
        r"^item\s+7[\.\s:-]+management.?s\s+discussion",
        re.IGNORECASE,
    ),
    "item_7a": re.compile(
        r"^item\s+7a[\.\s:-]+quantitative\s+and\s+qualitat\s*ive",
        re.IGNORECASE,
    ),
    "item_8": re.compile(
        r"^item\s+8[\.\s:-]+financial\s+state\s*ments",
        re.IGNORECASE,
    ),
}
NEXT_SECTION_PATTERN: Final = re.compile(r"^item\s+9[\.\s:-]", re.IGNORECASE)
BLOCK_TAGS: Final = {
    "address",
    "article",
    "aside",
    "blockquote",
    "br",
    "caption",
    "dd",
    "div",
    "dl",
    "dt",
    "figcaption",
    "figure",
    "footer",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "main",
    "p",
    "pre",
    "section",
    "tr",
}


def parse_filing(path: Path, metadata: FilingMetadata) -> ParsedFiling:
    root = lxml_html.fromstring(path.read_bytes())
    _remove_non_content(root)

    segments = _collect_segments(root, include_pages=_has_page_markers(root))
    preliminary_sections = _extract_sections(segments)
    page_offset = _infer_page_offset_from_table_of_contents(root, preliminary_sections)
    if page_offset:
        segments = _apply_page_offset(segments, page_offset)
    normalized_markdown = _normalize_markdown(segments)
    sections = _extract_sections(segments)

    return ParsedFiling(
        metadata=metadata,
        normalized_markdown=normalized_markdown,
        content_hash=hashlib.sha256(normalized_markdown.encode("utf-8")).hexdigest(),
        sections=sections,
    )


def _remove_non_content(root: HtmlElement) -> None:
    hidden_style_query = (
        "//*[contains(translate(@style, "
        "'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'display:none')]"
    )
    for element in root.xpath(f"//script|//style|//head|{hidden_style_query}"):
        parent = element.getparent()
        if parent is not None:
            parent.remove(element)


def _collect_segments(
    root: HtmlElement,
    *,
    include_pages: bool,
) -> tuple[TextSegment, ...]:
    segments: list[TextSegment] = []
    _walk_element(root, page=1, segments=segments)
    return tuple(
        TextSegment(
            text=segment.text,
            page=segment.page if include_pages else None,
            kind=segment.kind,
            offset=offset,
        )
        for offset, segment in enumerate(segments)
    )


def _walk_element(
    element: HtmlElement,
    *,
    page: int,
    segments: list[TextSegment],
) -> int:
    tag = _tag_name(element)
    style = element.attrib.get("style", "").lower()

    if _has_page_break_before(style):
        page += 1

    if tag == "hr":
        return page + 1

    if tag == "table":
        table_markdown = _render_table(element)
        if table_markdown:
            _append_segment(segments, table_markdown, page=page, kind="table")
        return page + 1 if _has_page_break_after(style) else page

    if tag in BLOCK_TAGS and not _has_block_children(element):
        block_text = _normalize_text(" ".join(element.itertext()))
        _append_segment(segments, block_text, page=page, kind="text")
        return page + 1 if _has_page_break_after(style) else page

    if element.text:
        _append_segment(segments, element.text, page=page, kind="text")

    for child in element:
        page = _walk_element(child, page=page, segments=segments)
        if child.tail:
            _append_segment(segments, child.tail, page=page, kind="text")

    if _has_page_break_after(style):
        page += 1

    return page


def _append_segment(
    segments: list[TextSegment],
    text: str,
    *,
    page: int | None,
    kind: str,
) -> None:
    normalized = _normalize_text(text)
    if not normalized:
        return

    segments.append(TextSegment(text=normalized, page=page, kind=kind, offset=0))


def _render_table(table: HtmlElement) -> str:
    rows: list[list[str]] = []
    for row in table.xpath(".//*[local-name()='tr']"):
        cells = [
            _normalize_text(" ".join(cell.itertext()))
            for cell in row.xpath("./*[local-name()='td' or local-name()='th']")
        ]
        cells = [cell for cell in cells if cell]
        if cells:
            rows.append(cells)

    rows = _clean_table_rows(rows)
    if not rows:
        text = _normalize_text(" ".join(table.itertext()))
        return text

    width = max(len(row) for row in rows)
    padded_rows = [row + [""] * (width - len(row)) for row in rows]
    header = padded_rows[0]
    separator = ["---"] * width
    body = padded_rows[1:]

    markdown_rows = [
        _markdown_table_row(header),
        _markdown_table_row(separator),
        *(_markdown_table_row(row) for row in body),
    ]
    return "\n".join(markdown_rows)


def _clean_table_rows(rows: list[list[str]]) -> list[list[str]]:
    without_empty_rows = [row for row in rows if any(row)]
    if not without_empty_rows:
        return []

    joined_currency = [_join_currency_cells(row) for row in without_empty_rows]
    deduped_rows = [_collapse_adjacent_duplicates(row) for row in joined_currency]
    return _drop_empty_columns(deduped_rows)


def _join_currency_cells(row: list[str]) -> list[str]:
    joined: list[str] = []
    index = 0
    while index < len(row):
        cell = row[index]
        next_cell = row[index + 1] if index + 1 < len(row) else ""
        if cell in {"$", "US$"} and _looks_numeric(next_cell):
            joined.append(f"{cell}{next_cell}")
            index += 2
            continue

        joined.append(cell)
        index += 1
    return joined


def _collapse_adjacent_duplicates(row: list[str]) -> list[str]:
    collapsed: list[str] = []
    previous = ""
    for cell in row:
        if cell and cell == previous:
            collapsed.append("")
        else:
            collapsed.append(cell)
            if cell:
                previous = cell
    return collapsed


def _drop_empty_columns(rows: list[list[str]]) -> list[list[str]]:
    width = max(len(row) for row in rows)
    padded = [row + [""] * (width - len(row)) for row in rows]
    keep_indexes = [
        index for index in range(width) if any(row[index] for row in padded)
    ]
    return [[row[index] for index in keep_indexes] for row in padded]


def _looks_numeric(value: str) -> bool:
    return bool(re.fullmatch(r"\(?\s*-?\d[\d,]*(?:\.\d+)?\s*\)?", value))


def _markdown_table_row(cells: Iterable[str]) -> str:
    escaped = [cell.replace("|", "\\|") for cell in cells]
    return f"| {' | '.join(escaped)} |"


def _normalize_markdown(segments: tuple[TextSegment, ...]) -> str:
    markdown: list[str] = []
    current_page: int | None = None

    for segment in segments:
        if segment.page is not None and segment.page != current_page:
            markdown.append(f"<!-- page {segment.page} -->")
            current_page = segment.page
        markdown.append(segment.text)

    return "\n\n".join(markdown)


def _extract_sections(segments: tuple[TextSegment, ...]) -> tuple[FilingSection, ...]:
    heading_indexes = _select_heading_indexes(segments)
    sections: list[FilingSection] = []

    for order_index, label in enumerate(TARGET_SECTION_ORDER):
        start_offset = heading_indexes[label]
        next_label = (
            TARGET_SECTION_ORDER[order_index + 1]
            if order_index + 1 < len(TARGET_SECTION_ORDER)
            else None
        )
        end_offset = (
            heading_indexes[next_label]
            if next_label is not None
            else _find_item_9_offset(segments, start_offset)
        )
        section_segments = segments[start_offset:end_offset]
        pages = [
            segment.page for segment in section_segments if segment.page is not None
        ]

        sections.append(
            FilingSection(
                label=label,
                title=SECTION_TITLES[label],
                start_page=pages[0] if pages else None,
                end_page=pages[-1] if pages else None,
                start_offset=start_offset,
                end_offset=end_offset,
                segments=section_segments,
            )
        )

    return tuple(sections)


def _infer_page_offset_from_table_of_contents(
    root: HtmlElement,
    sections: tuple[FilingSection, ...],
) -> int:
    expected_pages = _table_of_contents_pages(root)
    actual_pages = {
        section.label: section.start_page
        for section in sections
        if section.start_page is not None
    }
    offsets = {
        expected_pages[label] - actual_pages[label]
        for label in ("item_1a", "item_7", "item_8")
        if label in expected_pages and label in actual_pages
    }
    if len(offsets) == 1 and len(expected_pages) >= 2:
        return offsets.pop()
    return 0


def _table_of_contents_pages(root: HtmlElement) -> dict[str, int]:
    pages: dict[str, int] = {}
    for table in root.xpath("//table")[:25]:
        table_text = _heading_candidate_text(" ".join(table.itertext())).lower()
        if "item 1a" not in table_text:
            continue
        for row in table.xpath(".//*[local-name()='tr']"):
            cells = [
                _normalize_text(" ".join(cell.itertext()))
                for cell in row.xpath("./*[local-name()='td' or local-name()='th']")
            ]
            row_text = _heading_candidate_text(" ".join(cells))
            page_numbers = [
                int(match) for match in re.findall(r"(?<!\d)(\d{1,3})(?!\d)", row_text)
            ]
            if not page_numbers:
                continue
            label = _table_of_contents_label(cells, row_text)
            if label is not None:
                pages.setdefault(label, page_numbers[-1])
    return pages


def _table_of_contents_label(cells: list[str], row_text: str) -> str | None:
    first_cell = _heading_candidate_text(cells[0]) if cells else row_text
    candidates = (first_cell, row_text[:120])
    for candidate in candidates:
        normalized = candidate.lower()
        if re.search(r"\bitem\s+1a\.?\b", normalized):
            return "item_1a"
        if re.search(r"\bitem\s+7\.?\b", normalized):
            return "item_7"
        if re.search(r"\bitem\s+8\.?\b", normalized):
            return "item_8"
    return None


def _apply_page_offset(
    segments: tuple[TextSegment, ...],
    page_offset: int,
) -> tuple[TextSegment, ...]:
    return tuple(
        TextSegment(
            text=segment.text,
            page=max(1, segment.page + page_offset)
            if segment.page is not None
            else None,
            kind=segment.kind,
            offset=segment.offset,
        )
        for segment in segments
    )


def _select_heading_indexes(segments: tuple[TextSegment, ...]) -> dict[str, int]:
    all_headings = [
        (index, label)
        for index, segment in enumerate(segments)
        if (label := _section_label(segment.text)) is not None
    ]

    candidates: list[dict[str, int]] = []
    for start_index, start_label in all_headings:
        if start_label != TARGET_SECTION_ORDER[0]:
            continue

        candidate = {start_label: start_index}
        cursor = start_index
        for label in TARGET_SECTION_ORDER[1:]:
            next_index = next(
                (
                    index
                    for index, heading_label in all_headings
                    if heading_label == label and index > cursor
                ),
                None,
            )
            if next_index is None:
                break
            candidate[label] = next_index
            cursor = next_index

        if set(candidate) == set(TARGET_SECTION_ORDER):
            candidates.append(candidate)

    if candidates:
        return max(candidates, key=lambda candidate: candidate[TARGET_SECTION_ORDER[0]])

    fallback = {
        label: index
        for index, segment in enumerate(segments)
        if (label := _section_label(segment.text)) is not None
    }
    missing = set(TARGET_SECTION_ORDER) - set(fallback)
    if missing:
        missing_labels = ", ".join(sorted(missing))
        msg = f"Could not find required filing sections: {missing_labels}"
        raise ValueError(msg)
    return fallback


def _section_label(text: str) -> str | None:
    normalized = _heading_candidate_text(text)
    for label, pattern in SECTION_PATTERNS.items():
        if pattern.search(normalized):
            return label
    return None


def _find_item_9_offset(segments: tuple[TextSegment, ...], start_offset: int) -> int:
    for index, segment in enumerate(
        segments[start_offset + 1 :], start=start_offset + 1
    ):
        if NEXT_SECTION_PATTERN.search(_heading_candidate_text(segment.text)):
            return index
    return len(segments)


def _has_page_break_before(style: str) -> bool:
    return "page-break-before" in style or "break-before:page" in style.replace(" ", "")


def _has_page_break_after(style: str) -> bool:
    return "page-break-after" in style or "break-after:page" in style.replace(" ", "")


def _has_page_markers(root: HtmlElement) -> bool:
    page_break_style_query = (
        "//*[contains(translate(@style, "
        "'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'page-break')]"
    )
    return bool(root.xpath(f"//hr|{page_break_style_query}"))


def _has_block_children(element: HtmlElement) -> bool:
    return any(
        _tag_name(child) in BLOCK_TAGS or _tag_name(child) == "table"
        for child in element
    )


def _normalize_text(text: str) -> str:
    decoded = html_stdlib.unescape(text)
    return " ".join(decoded.replace("\xa0", " ").split())


def _heading_candidate_text(text: str) -> str:
    without_markdown_table = text.replace("|", " ").replace("---", " ")
    return _normalize_text(without_markdown_table)


def _tag_name(element: HtmlElement) -> str:
    if not isinstance(element.tag, str):
        return ""
    return element.tag.rsplit("}", maxsplit=1)[-1].lower()
