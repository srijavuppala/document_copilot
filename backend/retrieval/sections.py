"""Canonical filing-section vocabulary.

`document_chunks.metadata->>'section_label'` stores exactly one of five values. Any
other spelling filters to zero rows, which reads to an agent as "no evidence" rather
than "you named the section wrong". Every section name entering retrieval is resolved
here, and an unrecognized name raises instead of silently matching nothing.
"""

from __future__ import annotations

import re
from typing import Final, Literal

SectionLabel = Literal["item_1", "item_1a", "item_7", "item_7a", "item_8"]

SECTION_LABELS: Final[tuple[SectionLabel, ...]] = (
    "item_1",
    "item_1a",
    "item_7",
    "item_7a",
    "item_8",
)

SECTION_DESCRIPTIONS: Final[dict[SectionLabel, str]] = {
    "item_1": "Item 1 - Business",
    "item_1a": "Item 1A - Risk Factors",
    "item_7": "Item 7 - Management's Discussion and Analysis",
    "item_7a": "Item 7A - Quantitative and Qualitative Disclosures",
    "item_8": "Item 8 - Financial Statements and Supplementary Data",
}

# Keyed by squashed form: casefolded with every non-alphanumeric character removed.
_ALIASES: Final[dict[str, SectionLabel]] = {
    "business": "item_1",
    "riskfactors": "item_1a",
    "risks": "item_1a",
    "mda": "item_7",
    "managementsdiscussionandanalysis": "item_7",
    "marketrisk": "item_7a",
    "quantitativeandqualitativedisclosures": "item_7a",
    "financials": "item_8",
    "financialstatements": "item_8",
    "financialstatementsandsupplementarydata": "item_8",
}

# Longest first, so "item1a" is never consumed by the "item1" prefix.
_PREFIXES: Final[tuple[tuple[str, SectionLabel], ...]] = (
    ("item1a", "item_1a"),
    ("item7a", "item_7a"),
    ("item1", "item_1"),
    ("item7", "item_7"),
    ("item8", "item_8"),
)

_SQUASH = re.compile(r"[^a-z0-9]")


class UnknownSectionError(ValueError):
    """Raised when a section name does not resolve to a stored section label."""

    def __init__(self, value: str) -> None:
        self.value = value
        super().__init__(
            f"Unknown filing section: {value!r}. "
            f"Valid sections are: {', '.join(SECTION_LABELS)}."
        )


def resolve_section_label(value: str) -> SectionLabel:
    """Resolve any reasonable spelling of a section to its stored label."""

    squashed = _SQUASH.sub("", value.casefold())
    if not squashed:
        raise UnknownSectionError(value)

    alias = _ALIASES.get(squashed)
    if alias is not None:
        return alias

    for prefix, label in _PREFIXES:
        if not squashed.startswith(prefix):
            continue
        # "item10" must not resolve to Item 1.
        remainder = squashed[len(prefix) :]
        if remainder and remainder[0].isdigit():
            continue
        return label

    raise UnknownSectionError(value)
