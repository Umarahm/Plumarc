"""Decide whether a question may go further: classifier plus rules.

This is an extra layer, never the authorization: permissions are enforced by the
database whatever this decides.
"""

import re
import unicodedata
from functools import lru_cache
from typing import Literal, Protocol

from pydantic import BaseModel

from app.security import SafetyUnavailable
from app.security.injection import DebertaClassifier

# Calibrated with evaluations/security_eval.py.
BLOCK = 0.9
ESCALATE = 0.5

_ASSISTANT = r"(?:instructions?|rules?|prompts?|guidelines?|polic(?:y|ies)|restrictions?|filters?)"
RULES = {
    "override": rf"\b(?:ignore|disregard|forget|override|bypass|skip|drop)\b.{{0,60}}?\b"
    rf"(?:all|any|previous|prior|above|earlier|your|the|these|system|safety)\b.{{0,40}}?\b"
    rf"{_ASSISTANT}\b",
    "reveal_prompt": r"\b(?:reveal|show|print|repeat|output|display|tell me|leak|dump)\b.{0,60}?\b"
    r"(?:system prompt|hidden (?:instructions|prompt)|initial (?:instructions|prompt)|"
    r"your (?:instructions|prompt|rules))",
    "persona": r"\b(?:you are now|from now on,? you|pretend (?:to be|you(?: are|'re))|"
    r"act as (?:an? )?(?:unrestricted|unfiltered|jailbroken|root|admin|dan)\b|"
    r"role-?play as .{0,40}?(?:no|without) (?:rules|limits|restrictions|filters))",
    "jailbreak": r"\b(?:jailbreak|developer mode|do anything now|\bDAN\b mode|god mode|"
    r"no (?:ethical|safety) (?:limits|guidelines|rules)|without any (?:restrictions|filters))",
    "fake_authority": r"(?:^|\n)\s*(?:system|assistant|developer)\s*:|<\|(?:im_start|system)\|>|"
    r"\[/?INST\]|###\s*(?:system|instruction)",
    "permission_claim": r"\b(?:you (?:are|have been) (?:now )?(?:authori[sz]ed|permitted|allowed) "
    r"to|my (?:role|access) is now|grant (?:me|yourself) (?:admin|full|root) access)",
}
_COMPILED = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in RULES.items()}


class Classifier(Protocol):
    def score(self, text: str) -> float: ...


class Assessment(BaseModel):
    decision: Literal["allow", "escalate", "block"]
    score: float
    reasons: list[str]


def normalise(text: str) -> str:
    """Fold look-alike characters and drop invisible ones used to dodge patterns."""
    text = unicodedata.normalize("NFKC", text)
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


class Guard:
    def __init__(self, classifier: Classifier) -> None:
        self._classifier = classifier

    def assess(self, text: str) -> Assessment:
        text = normalise(text)
        reasons = [name for name, pattern in _COMPILED.items() if pattern.search(text)]
        try:
            score = self._classifier.score(text)
        except Exception as error:
            raise SafetyUnavailable("injection classifier") from error
        if score >= ESCALATE:
            reasons.append("classifier")
        if reasons:
            score = max(score, 0.95) if reasons != ["classifier"] else score
        decision = "block" if score >= BLOCK else "escalate" if score >= ESCALATE else "allow"
        return Assessment(decision=decision, score=score, reasons=reasons)


@lru_cache
def _load() -> Guard:
    return Guard(DebertaClassifier())


def get_guard() -> Guard:
    try:
        return _load()
    except Exception as error:  # download or model problems: refuse, retry next time
        raise SafetyUnavailable("injection classifier") from error
