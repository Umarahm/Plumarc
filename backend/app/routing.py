"""Which kind of model a question needs. Plain rules, so every choice can be explained."""

import re
from dataclasses import dataclass

from app.llm import Tier
from app.retrieval import Passage

_COMPARISON = re.compile(
    r"\b(?:compare[sd]?|comparing|comparison|differ(?:s|ences?)?|different (?:from|than)|"
    r"versus|vs|contrast)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Route:
    tier: Tier
    reason: str  # fixed wording: it is logged and shown to the reader


def choose(question: str, passages: list[Passage]) -> Route:
    """A stronger model only when an answer has to bring documents together."""
    if len({passage.document_id for passage in passages}) > 1:
        if _COMPARISON.search(question):
            return Route("strong", "comparison across documents")
        if question.count("?") > 1:
            return Route("strong", "several questions at once")
    return Route("standard", "single question")
