from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Protocol

from openai import OpenAI


class EmbeddingClient(Protocol):
    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]: ...


class OpenAIEmbeddingClient:
    def __init__(
        self,
        *,
        model: str | None = None,
        dimensions: int | None = None,
        batch_size: int = 64,
    ) -> None:
        from app.config import settings

        self.model = model or settings.openai_embedding_model
        self.dimensions = dimensions or settings.openai_embedding_dimensions
        self.batch_size = batch_size
        self.client = OpenAI(api_key=settings.openai_api_key_value)

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        embeddings: list[list[float]] = []
        for batch in _batches(texts, self.batch_size):
            response = self.client.embeddings.create(
                input=list(batch),
                model=self.model,
                dimensions=self.dimensions,
            )
            ordered = sorted(response.data, key=lambda item: item.index)
            embeddings.extend([list(item.embedding) for item in ordered])
        return embeddings


def _batches[T](items: Sequence[T], batch_size: int) -> Iterable[Sequence[T]]:
    if batch_size <= 0:
        msg = "batch_size must be positive"
        raise ValueError(msg)

    for index in range(0, len(items), batch_size):
        yield items[index : index + batch_size]
