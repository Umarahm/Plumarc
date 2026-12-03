"""A small cross-encoder that reads the question and a passage together."""

import math
from functools import lru_cache
from typing import Protocol

from app.embeddings import CACHE

# About 80 MB, downloaded on first use. Apache 2.0.
MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"


class Reranker(Protocol):
    def scores(self, query: str, texts: list[str]) -> list[float]:
        """One relevance score between 0 and 1 for each text."""


class CrossEncoderReranker:
    def __init__(self) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder  # slow to import

        self._model = TextCrossEncoder(MODEL, cache_dir=CACHE)

    def scores(self, query: str, texts: list[str]) -> list[float]:
        return [1 / (1 + math.exp(-logit)) for logit in self._model.rerank(query, texts)]


@lru_cache
def get_reranker() -> Reranker:
    return CrossEncoderReranker()
