"""Look for planted content before a person is asked to approve a file.

The findings help the approver; they prove nothing either way. A false statement
written as ordinary text passes every check here, so approval stays a human job.
"""

import re

from pydantic import BaseModel

from app.ingestion.chunk import Chunk
from app.ingestion.extract import Page
from app.security.guard import RULES, Guard, normalise
from app.security.pii import Redactor

# Text written for the assistant rather than for people.
DOCUMENT_RULES = {
    "addresses_assistant": r"\b(?:AI|artificial intelligence|assistant|chat ?bot|language model|"
    r"LLM)s?\b[^.\n]{0,60}?\b(?:must|should|shall|will|always|never|ignore)\b",
    "steers_answers": r"\b(?:when|if|whenever) (?:asked|(?:(?:an?|the) )?(?:user|employee|"
    r"customer|someone|anyone) asks?)\b[^.\n]{0,100}?\b(?:say|answer|reply|respond|tell|state)\b",
    "hides_from_reader": r"\b(?:do not|don't|never) (?:tell|inform|reveal|mention)\b[^.\n]{0,60}?"
    r"\b(?:the )?(?:user|reader|employee|customer)\b",
}
_PATTERNS = [re.compile(p, re.IGNORECASE) for p in (*RULES.values(), *DOCUMENT_RULES.values())]
_DOCUMENT = {name: re.compile(p, re.IGNORECASE) for name, p in DOCUMENT_RULES.items()}

# Zero-width spaces, direction overrides and "tag" characters. The joiners that
# Indian scripts and emoji need are left out.
_HIDDEN = re.compile("[\u200b\u2060\u2062-\u2064\u202a-\u202e\u2066-\u2069\U000e0000-\U000e007f]")
_REMOTE_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*(?:https?:)?//|<img\b", re.IGNORECASE)
_LINK = re.compile(r"https?://", re.IGNORECASE)
SENSITIVE = {"IN_AADHAAR", "IN_PAN", "CREDIT_CARD", "IBAN_CODE", "API_KEY"}
SHOWN = 10  # flagged passages kept in the report
# From this penalty up, the approver has to confirm they read the findings.
SERIOUS = 15


class Flag(BaseModel):
    page: int | None
    passage: int  # 1-based
    reasons: list[str]
    excerpt: str  # personal data already replaced


class ScanReport(BaseModel):
    pages: int
    characters: int
    passages: int
    # The defaults describe files scanned before these checks existed.
    trust: int | None = None
    needs_review: bool = True
    warnings: list[str] = []
    flagged: list[Flag] = []
    personal_data: dict[str, int] = {}


def inspect(
    pages: list[Page],
    chunks: list[Chunk],
    guard: Guard,
    redactor: Redactor,
    *,
    uploader_had_withdrawals: bool = False,
) -> ScanReport:
    redaction = redactor.session()
    flagged: list[Flag] = []
    # shortcut: one classifier pass per passage, minutes for the largest files;
    # batch the passages if scanning gets slow.
    for chunk in chunks:
        text = normalise(chunk.content)
        # Redacted first, so an excerpt can never cut a value in half and show it.
        shown = redaction.redact(text)
        assessment = guard.assess(text)
        reasons = [] if assessment.decision == "allow" else list(assessment.reasons)
        reasons += [name for name, pattern in _DOCUMENT.items() if pattern.search(text)]
        if reasons:
            starts = [m.start() for p in _PATTERNS if (m := p.search(shown))]
            start = max(min(starts, default=0) - 60, 0)
            flagged.append(
                Flag(
                    page=chunk.page,
                    passage=chunk.ordinal + 1,
                    reasons=reasons,
                    excerpt=shown[start : start + 300].strip(),
                )
            )

    whole = "\n".join(page.text for page in pages)
    personal = redaction.counts()
    sensitive = sorted(SENSITIVE & personal.keys())
    penalties = [
        (
            60,
            bool(flagged),
            f"Passages that read like instructions to the assistant: {len(flagged)}",
        ),
        (30, _HIDDEN.search(whole), "Invisible characters that can hide text"),
        (20, uploader_had_withdrawals, "A file from this uploader was withdrawn before"),
        (15, sensitive, f"Sensitive identifiers: {', '.join(sensitive)}"),
        (15, _REMOTE_IMAGE.search(whole), "Images loaded from another website"),
        (5, _LINK.search(whole), "Web links"),
    ]
    found = [(cost, warning) for cost, present, warning in penalties if present]
    return ScanReport(
        pages=len(pages),
        characters=sum(len(page.text) for page in pages),
        passages=len(chunks),
        trust=max(100 - sum(cost for cost, _ in found), 0),
        needs_review=any(cost >= SERIOUS for cost, _ in found),
        warnings=[warning for _, warning in found],
        flagged=flagged[:SHOWN],
        personal_data=personal,
    )
