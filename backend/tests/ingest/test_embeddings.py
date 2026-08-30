from __future__ import annotations

import pytest

from ingest.embeddings import _batches


def test_batches_splits_sequence() -> None:
    assert list(_batches([1, 2, 3, 4, 5], 2)) == [[1, 2], [3, 4], [5]]


def test_batches_rejects_non_positive_batch_size() -> None:
    with pytest.raises(ValueError, match="batch_size"):
        list(_batches([1], 0))
