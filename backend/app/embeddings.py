"""BGE-small on the CPU. The model (about 70 MB) downloads on first use."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Protocol

MODEL = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384
# The library's default is the temporary folder, which gets cleared.
CACHE = os.environ.get("FASTEMBED_CACHE_PATH") or str(Path(__file__).parents[1] / ".models")


class Embedder(Protocol):
    def passages(self, texts: list[str]) -> list[list[float]]: ...
    def query(self, text: str) -> list[float]: ...


class BgeEmbedder:
    def __init__(self) -> None:
        from fastembed import TextEmbedding  # slow to import, and unused by most requests

        self._model = TextEmbedding(MODEL, cache_dir=CACHE)

    def passages(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.passage_embed(texts, batch_size=16)]

    def query(self, text: str) -> list[float]:
        return next(iter(self._model.query_embed(text))).tolist()


@lru_cache
def get_embedder() -> Embedder:
    return BgeEmbedder()


def to_sql(vector: list[float]) -> str:
    """pgvector's text form, so no extra database adapter is needed."""
    if len(vector) != DIMENSIONS:
        raise ValueError(f"Expected {DIMENSIONS} dimensions, got {len(vector)}")
    return "[" + ",".join(f"{value:.8f}" for value in vector) + "]"
