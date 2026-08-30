from __future__ import annotations

import re

from ingest.types import Chunk, FilingSection, ParsedFiling, TextSegment

TARGET_TOKENS = 800
MAX_TOKENS = 900
OVERLAP_TOKENS = 90


def chunk_filing(parsed: ParsedFiling) -> tuple[Chunk, ...]:
    chunks: list[Chunk] = []
    for section in parsed.sections:
        section_chunks = _chunk_section(
            parsed=parsed,
            section=section,
            start_index=len(chunks),
        )
        chunks.extend(section_chunks)
    return tuple(chunks)


def estimate_tokens(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9_$%.-]+", text))


def _chunk_section(
    *,
    parsed: ParsedFiling,
    section: FilingSection,
    start_index: int,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    current_segments: list[TextSegment] = []
    current_tokens = 0

    for segment in section.segments:
        segment_tokens = estimate_tokens(segment.text)
        if segment.kind == "table" and segment_tokens > MAX_TOKENS:
            if current_segments:
                chunks.append(
                    _build_chunk(
                        parsed=parsed,
                        section=section,
                        chunk_index=start_index + len(chunks),
                        segments=tuple(current_segments),
                    )
                )
                current_segments = []
                current_tokens = 0

            chunks.append(
                _build_chunk(
                    parsed=parsed,
                    section=section,
                    chunk_index=start_index + len(chunks),
                    segments=(segment,),
                )
            )
            continue

        would_exceed = current_tokens + segment_tokens > MAX_TOKENS

        if current_segments and would_exceed:
            chunks.append(
                _build_chunk(
                    parsed=parsed,
                    section=section,
                    chunk_index=start_index + len(chunks),
                    segments=tuple(current_segments),
                )
            )
            current_segments = _overlap_segments(current_segments)
            current_tokens = sum(
                estimate_tokens(item.text) for item in current_segments
            )

        current_segments.append(segment)
        current_tokens += segment_tokens

        if current_tokens >= TARGET_TOKENS:
            chunks.append(
                _build_chunk(
                    parsed=parsed,
                    section=section,
                    chunk_index=start_index + len(chunks),
                    segments=tuple(current_segments),
                )
            )
            current_segments = _overlap_segments(current_segments)
            current_tokens = sum(
                estimate_tokens(item.text) for item in current_segments
            )

    if current_segments:
        chunks.append(
            _build_chunk(
                parsed=parsed,
                section=section,
                chunk_index=start_index + len(chunks),
                segments=tuple(current_segments),
            )
        )

    return chunks


def _build_chunk(
    *,
    parsed: ParsedFiling,
    section: FilingSection,
    chunk_index: int,
    segments: tuple[TextSegment, ...],
) -> Chunk:
    metadata = parsed.metadata
    header = (
        f"{metadata.company} - FY{metadata.fiscal_year} "
        f"{metadata.filing_type} - {section.title}"
    )
    body = "\n\n".join(segment.text for segment in segments)
    pages = [segment.page for segment in segments if segment.page is not None]
    chunk_text = f"{header}\n\n{body}"

    return Chunk(
        chunk_index=chunk_index,
        chunk_text=chunk_text,
        token_count=estimate_tokens(chunk_text),
        metadata={
            "ticker": metadata.ticker,
            "company": metadata.company,
            "filing_type": metadata.filing_type,
            "filing_date": metadata.filing_date.isoformat(),
            "fiscal_year": metadata.fiscal_year,
            "accession_number": metadata.accession_number,
            "page": pages[0] if pages else None,
            "page_end": pages[-1] if pages else None,
            "section": section.title,
            "section_label": section.label,
            "source_url": metadata.source_url,
            "source_offsets": {
                "start": segments[0].offset,
                "end": segments[-1].offset,
            },
        },
    )


def _overlap_segments(segments: list[TextSegment]) -> list[TextSegment]:
    overlap: list[TextSegment] = []
    tokens = 0

    for segment in reversed(segments):
        if segment.kind == "table":
            continue
        overlap.insert(0, segment)
        tokens += estimate_tokens(segment.text)
        if tokens >= OVERLAP_TOKENS:
            break

    return overlap
