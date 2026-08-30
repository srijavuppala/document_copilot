from __future__ import annotations

import pytest

from app.retrieval.sections import (
    SECTION_LABELS,
    UnknownSectionError,
    resolve_section_label,
)
from app.retrieval.types import FilingScope


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("item_1a", "item_1a"),
        ("Item 1A", "item_1a"),
        ("ITEM 1A", "item_1a"),
        ("item1a", "item_1a"),
        ("Item 1A - Risk Factors", "item_1a"),
        ("Risk Factors", "item_1a"),
        ("Item 1 - Business", "item_1"),
        ("Business", "item_1"),
        ("ITEM 7", "item_7"),
        ("Item 7 - Management's Discussion and Analysis", "item_7"),
        ("MD&A", "item_7"),
        ("Item 7A", "item_7a"),
        ("Item 8 - Financial Statements and Supplementary Data", "item_8"),
        ("financial statements", "item_8"),
    ],
)
def test_section_aliases_resolve_to_stored_labels(raw: str, expected: str) -> None:
    assert resolve_section_label(raw) == expected


@pytest.mark.parametrize("bad", ["Item 10", "Item 9", "Part II", "nonsense", "", "   "])
def test_unknown_sections_raise_instead_of_matching_nothing(bad: str) -> None:
    with pytest.raises(UnknownSectionError):
        resolve_section_label(bad)


def test_item_10_does_not_collapse_into_item_1() -> None:
    # "item10" starts with the "item1" prefix; the digit guard must reject it.
    with pytest.raises(UnknownSectionError):
        resolve_section_label("Item 10")


def test_filing_scope_resolves_sections_on_normalize() -> None:
    scope = FilingScope(sections=("Item 1A", "risk factors", "Item 8"))

    assert scope.normalized().sections == ("item_1a", "item_8")


def test_filing_scope_propagates_unknown_section() -> None:
    with pytest.raises(UnknownSectionError):
        FilingScope(sections=("Item 12",)).normalized()


def test_error_message_lists_the_valid_vocabulary() -> None:
    with pytest.raises(UnknownSectionError) as exc_info:
        resolve_section_label("Item 12")

    message = str(exc_info.value)
    for label in SECTION_LABELS:
        assert label in message
