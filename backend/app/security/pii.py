"""Replace personal data with placeholders before text leaves the server."""

import re
from collections import Counter
from functools import lru_cache
from typing import Protocol

from app.security import SafetyUnavailable

# Our own patterns, so that coverage does not depend on library defaults.
PATTERNS = {
    "EMAIL_ADDRESS": r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b",
    "IN_AADHAAR": r"\b[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}\b",
    "IN_PAN": r"\b[A-Z]{5}\d{4}[A-Z]\b",
    # Change to your company's formats.
    "EMPLOYEE_ID": r"\b(?:EMP|NW-EMP)[-_ ]?\d{3,8}\b",
    "API_KEY": r"\b(?:sk|pk|gsk|ghp|gho|xox[abp])[-_][A-Za-z0-9_-]{16,}|\bAKIA[0-9A-Z]{16}\b|"
    r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
    "PHONE_NUMBER": r"(?<![\w-])(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?![\w-])",
}
FROM_PRESIDIO = ["PERSON", "PHONE_NUMBER", "CREDIT_CARD", "IBAN_CODE", "IP_ADDRESS"]
PLACEHOLDER = re.compile(r"\[[A-Z_]+_[A-Z]+\]")

Span = tuple[int, int, str, float]  # start, end, entity, confidence


class Finder(Protocol):
    def __call__(self, text: str) -> list[Span]: ...


def pattern_spans(text: str) -> list[Span]:
    return [
        (match.start(), match.end(), entity, 1.0)
        for entity, pattern in PATTERNS.items()
        for match in re.finditer(pattern, text)
    ]


def _suffix(number: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA. Letters only, so figures checks ignore placeholders."""
    name = ""
    number += 1
    while number:
        number, digit = divmod(number - 1, 26)
        name = chr(ord("A") + digit) + name
    return name


class Redaction:
    """One request's placeholders. The mapping lives only in memory."""

    def __init__(self, find: Finder) -> None:
        self.find = find
        self._by_value: dict[tuple[str, str], str] = {}
        self._values: dict[str, str] = {}

    def redact(self, text: str) -> str:
        chosen: list[Span] = []
        # Most confident, then longest, wins where findings overlap.
        for span in sorted(self.find(text), key=lambda s: (-s[3], s[0] - s[1])):
            if all(span[1] <= c[0] or span[0] >= c[1] for c in chosen):
                chosen.append(span)
        parts, done = [], 0
        for start, end, entity, _ in sorted(chosen):
            key = (entity, text[start:end])
            if key not in self._by_value:
                count = sum(k[0] == entity for k in self._by_value)
                self._by_value[key] = f"[{entity}_{_suffix(count)}]"
                self._values[self._by_value[key]] = key[1]
            parts += [text[done:start], self._by_value[key]]
            done = end
        return "".join([*parts, text[done:]])

    def counts(self) -> dict[str, int]:
        """How many different values of each kind have been replaced."""
        return dict(Counter(entity for entity, _ in self._by_value))

    def restore(self, text: str) -> str:
        return PLACEHOLDER.sub(lambda m: self._values.get(m.group(0), m.group(0)), text)


class Redactor:
    def __init__(self, find: Finder) -> None:
        self.find = find

    def session(self) -> Redaction:
        return Redaction(self.find)


def presidio_finder() -> Finder:
    from presidio_analyzer import AnalyzerEngine
    from presidio_analyzer.nlp_engine import NlpEngineProvider
    from presidio_analyzer.predefined_recognizers import PhoneRecognizer

    engine = NlpEngineProvider(
        nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
        }
    ).create_engine()
    analyzer = AnalyzerEngine(nlp_engine=engine, supported_languages=["en"])
    analyzer.registry.remove_recognizer("PhoneRecognizer")
    analyzer.registry.add_recognizer(PhoneRecognizer(supported_regions=["IN", "US", "GB"]))

    def find(text: str) -> list[Span]:
        found = analyzer.analyze(text=text, language="en", entities=FROM_PRESIDIO)
        spans = [(f.start, f.end, f.entity_type, f.score) for f in found if f.score >= 0.4]
        return pattern_spans(text) + spans

    return find


@lru_cache
def _load() -> Redactor:
    return Redactor(presidio_finder())


def get_redactor() -> Redactor:
    try:
        return _load()
    except Exception as error:
        raise SafetyUnavailable("personal data detection") from error
