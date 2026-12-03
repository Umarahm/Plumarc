"""Hybrid search, limited to documents the caller can open.

Vector search finds meaning and keyword search finds exact terms. Their ranks are
merged (reciprocal rank fusion), then a cross-encoder orders the candidates.
Search and answering both go through here.
"""

import logging
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import HTTPException
from plumarc_shared.db import Database
from plumarc_shared.principal import Principal
from psycopg.rows import class_row
from pydantic import BaseModel, StringConstraints

from app.embeddings import Embedder, to_sql
from app.reranking import Reranker

log = logging.getLogger("plumarc.api")

CANDIDATES = 20
RESULTS = 5
# Answering reads a few more: broad questions can rank the key passage low.
ANSWER_PASSAGES = 8
RRF_K = 60  # the usual constant: damps the gap between neighbouring ranks


class Query(BaseModel):
    query: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=2, max_length=500, pattern=r"^[^\x00]+$"
        ),
    ]


@dataclass
class Candidate:
    chunk_id: int
    document_id: UUID
    title: str
    classification: str
    page: int | None
    content: str


class Passage(BaseModel):
    chunk_id: int
    document_id: UUID
    title: str
    classification: str
    page: int | None
    content: str
    # None when the reranker could not run.
    relevance: float | None = None


# No permission filter here on purpose: row-level security removes every passage
# the caller may not open, in each part of this query, before anything is ranked.
_FUSION = """
with question as (
    select %(vector)s::extensions.vector as vector,
           -- Any of the words may match; plainto_tsquery alone would require all.
           replace(plainto_tsquery('english', %(text)s)::text, '&', '|')::tsquery as terms
),
semantic as (
    select c.id, row_number() over (
        order by c.embedding operator(extensions.<=>) question.vector, c.id
    ) as rank
    from plumarc.document_chunks c, question
    where %(semantic)s
    order by rank limit %(limit)s
),
keyword as (
    select c.id, row_number() over (
        order by ts_rank_cd(c.tsv, question.terms) desc, c.id
    ) as rank
    from plumarc.document_chunks c, question
    where %(keyword)s and c.tsv @@ question.terms
    order by rank limit %(limit)s
),
fused as (
    select id, sum(1.0 / (%(k)s + rank)) as score
    from (select * from semantic union all select * from keyword) ranked
    group by id
)
select c.id as chunk_id, c.document_id, d.title, d.classification, c.page, c.content
from fused
join plumarc.document_chunks c on c.id = fused.id
join plumarc.documents d on d.id = c.document_id
order by fused.score desc, c.id
limit %(limit)s
"""


def candidates(
    db: Database,
    principal: Principal,
    text: str,
    vector: list[float],
    *,
    semantic: bool = True,
    keyword: bool = True,
) -> list[Candidate]:
    """The best passages by fused rank. The switches exist for evaluation."""
    with db.scope(user_id=principal.user_id, org_id=principal.membership.org_id) as conn:
        return (
            conn.cursor(row_factory=class_row(Candidate))
            .execute(
                _FUSION,
                {
                    "text": text,
                    "vector": to_sql(vector),
                    "semantic": semantic,
                    "keyword": keyword,
                    "k": RRF_K,
                    "limit": CANDIDATES,
                },
            )
            .fetchall()
        )


def rank(query: str, found: list[Candidate], reranker: Reranker) -> list[Passage]:
    """Order candidates by the cross-encoder. Without it, keep the fused order."""
    passages = [Passage(**vars(candidate)) for candidate in found]
    if not passages:
        return []
    try:
        scores = reranker.scores(query, [f"{p.title}\n{p.content}" for p in passages])
    except Exception as error:  # model download or inference problems
        log.error("Reranking failed: %s", type(error).__name__)
        return passages
    for passage, score in zip(passages, scores, strict=True):
        passage.relevance = score
    return sorted(passages, key=lambda p: p.relevance, reverse=True)


def retrieve(
    db: Database,
    principal: Principal,
    query: str,
    embedder: Embedder,
    reranker: Reranker,
    limit: int = RESULTS,
) -> list[Passage]:
    try:
        vector = embedder.query(query)
    except Exception as error:  # model download or inference problems
        log.error("Embedding failed: %s", type(error).__name__)
        raise HTTPException(503, "Service unavailable") from None
    return rank(query, candidates(db, principal, query, vector), reranker)[:limit]
