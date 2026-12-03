"""Reuse a verified answer when someone with the same access asks the same thing.

"The same thing" means the same words. Matching by meaning was measured and left
out: questions with opposite answers ("always" and "never") look as alike to the
embedding model as true rephrasings (evaluations/results/cache.md).

An entry is found only if the asker can open exactly the same documents, in the
same versions, as when it was written. The database also refuses an entry whose
passages the asker cannot read.
"""

import hashlib
import json
import logging
import re
from datetime import timedelta
from uuid import UUID

import psycopg
from plumarc_shared.db import Database
from plumarc_shared.principal import Principal
from psycopg.rows import class_row
from psycopg.types.json import Jsonb
from psycopg_pool import PoolTimeout
from pydantic import ValidationError

from app.answering import MIN_RELEVANCE, MIN_SUPPORT, SYSTEM, Answer, Claim, locate
from app.retrieval import Passage
from app.security.pii import Redactor

log = logging.getLogger("plumarc.cache")

LIFETIME = timedelta(hours=24)
# Changes whenever the rules behind an answer change, which retires old entries.
POLICY = f"1|{MIN_RELEVANCE}|{MIN_SUPPORT}|{SYSTEM}"

# About the asker's own records, or about a moment: the right answer can differ.
# shortcut: a word list; revisit when tools can fetch personal or live data.
_PERSONAL_OR_LIVE = re.compile(
    r"\b(?:my|mine|today|tonight|tomorrow|yesterday|now|current(?:ly)?|latest|remaining|left|"
    r"so far|(?:this|next|last) (?:week|month|year|quarter))\b",
    re.IGNORECASE,
)
# Words that can differ without changing what is asked.
_IGNORED = {"a", "an", "the", "your", "our", "please", "kindly"}


def wording(question: str) -> str:
    """Lower case, without punctuation, articles or plural endings. Order is kept."""
    words = re.findall(r"[^\W_]+(?:[.:,'’-][^\W_]+)*", question.lower())
    return " ".join(
        word[:-1] if len(word) > 3 and word.endswith("s") and word[-2] != "s" else word
        for word in words
        if word not in _IGNORED
    )


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _fingerprint(conn: psycopg.Connection) -> str:
    """Everything the caller can open, as it is now. Row-level security picks the rows."""
    rows = conn.execute(
        "select id, current_version_id, classification, title from plumarc.documents order by id"
    ).fetchall()
    return _digest(json.dumps([POLICY, rows], default=str))


def _load(conn: psycopg.Connection, key: tuple[str, str]) -> Answer | None:
    row = conn.execute(
        "select claims, chunk_ids, relevance from plumarc.answer_cache "
        "where fingerprint = %s and question_hash = %s and expires_at > now()",
        key,
    ).fetchone()
    if row is None:
        return None
    claims, chunk_ids, relevance = row
    found = (
        conn.cursor(row_factory=class_row(Passage))
        .execute(
            "select c.id as chunk_id, c.document_id, d.title, d.classification, c.page, "
            "c.content from plumarc.document_chunks c "
            "join plumarc.documents d on d.id = c.document_id where c.id = any(%s)",
            (chunk_ids,),
        )
        .fetchall()
    )
    by_id = {passage.chunk_id: passage for passage in found}
    if set(by_id) != set(chunk_ids):
        return None
    sources = [
        by_id[chunk_id].model_copy(update={"relevance": score})
        for chunk_id, score in zip(chunk_ids, relevance, strict=True)
    ]
    result = Answer(
        status="answered", claims=[Claim(**c) for c in claims], sources=sources, cached=True
    )
    # Checked again, as a new answer would be: each quote must be in its source.
    for claim in result.claims:
        if not 1 <= claim.source <= len(sources):
            return None
        content = sources[claim.source - 1].content
        if claim.quote not in content or locate(claim.quote, content) is None:
            return None
    return result


def lookup(db: Database, principal: Principal, question: str) -> tuple[str | None, Answer | None]:
    """(the caller's fingerprint, a stored answer). Without a fingerprint, do not store."""
    if _PERSONAL_OR_LIVE.search(question):
        return None, None
    try:
        with db.scope(user_id=principal.user_id, org_id=principal.membership.org_id) as conn:
            fingerprint = _fingerprint(conn)
            return fingerprint, _load(conn, (fingerprint, _digest(wording(question))))
    except (psycopg.Error, PoolTimeout, ValidationError, TypeError, ValueError) as error:
        log.warning("Cache lookup skipped: %s", type(error).__name__)
        return None, None


def _holds_personal_data(question: str, result: Answer, redactor: Redactor) -> bool:
    texts = [question, *(part for claim in result.claims for part in (claim.text, claim.quote))]
    return any(redactor.find(text) for text in texts)


def store(
    db: Database,
    principal: Principal,
    fingerprint: str | None,
    question: str,
    result: Answer,
    redactor: Redactor,
) -> None:
    """Keep a verified answer, unless it is personal, restricted or unverified.

    `fingerprint` must be the one taken before retrieval, so that a change made
    while the answer was written leaves the entry unreachable.
    """
    if fingerprint is None or result.status != "answered":
        return
    if any(source.classification == "restricted" for source in result.sources):
        return
    org: UUID = principal.membership.org_id
    try:
        if _holds_personal_data(question, result, redactor):
            return
        with db.scope(user_id=principal.user_id, org_id=org) as conn:
            conn.execute(
                "insert into plumarc.answer_cache (org_id, fingerprint, question_hash, claims, "
                "chunk_ids, relevance, expires_at) "
                "values (%s, %s, %s, %s, %s, %s, now() + %s) on conflict do nothing",
                (
                    org,
                    fingerprint,
                    _digest(wording(question)),
                    Jsonb([claim.model_dump() for claim in result.claims]),
                    [source.chunk_id for source in result.sources],
                    Jsonb([source.relevance for source in result.sources]),
                    LIFETIME,
                ),
            )
    except Exception as error:  # the answer is already written: never lose it over this
        log.warning("Cache store skipped: %s", type(error).__name__)
