"""Answer a question from company records or from the documents the caller can open."""

import logging

import psycopg
from fastapi import APIRouter, Depends
from plumarc_shared.db import Database
from plumarc_shared.principal import Principal
from psycopg_pool import PoolTimeout
from pydantic import ValidationError

from app import answer_cache, planner, tools
from app.answering import Answer, answer
from app.database import get_database
from app.embeddings import Embedder, get_embedder
from app.llm import Call, LLMSettings, ModelChain, get_llm_settings, get_model
from app.reranking import Reranker, get_reranker
from app.retrieval import ANSWER_PASSAGES, retrieve
from app.screening import reader, screened_query
from app.security.pii import Redactor, get_redactor

log = logging.getLogger("plumarc.api")
router = APIRouter()


def record_usage(db: Database, principal: Principal, calls: list[Call]) -> None:
    """Save what the model requests used. An answer is never lost over this."""
    if not calls:
        return
    who = (principal.membership.org_id, principal.user_id)
    try:
        with db.scope(user_id=principal.user_id, org_id=who[0]) as conn, conn.cursor() as cursor:
            cursor.executemany(
                "insert into plumarc.model_calls (org_id, user_id, provider, model, succeeded, "
                "prompt_tokens, completion_tokens, duration_ms) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (
                        *who,
                        call.provider,
                        call.model,
                        call.succeeded,
                        call.prompt_tokens,
                        call.completion_tokens,
                        call.duration_ms,
                    )
                    for call in calls
                ],
            )
    except (psycopg.Error, PoolTimeout) as error:
        log.warning("Could not record model usage: %s", type(error).__name__)


def from_tools(plan: planner.Plan, principal: Principal, db: Database) -> Answer:
    """Answered from records without any model, so exact facts are never invented."""
    if plan.other_persons_record:
        return Answer(status="denied", reason="other_persons_record")
    if plan.hint:
        return Answer(status="abstained", reason="needs_details", lines=[plan.hint])
    try:
        outcome = tools.run(tools.Context(principal, db), plan.tool, plan.arguments)
    except tools.NotAllowed:
        return Answer(status="denied", reason="not_allowed", tool=plan.tool)
    except tools.ToolError as error:
        return Answer(
            status="abstained", reason="record_problem", tool=plan.tool, lines=[str(error)]
        )
    except ValidationError as error:
        why = [e["msg"].removeprefix("Value error, ") for e in error.errors()]
        return Answer(status="abstained", reason="needs_details", tool=plan.tool, lines=why)
    if isinstance(outcome, tools.PendingAction):
        return Answer(status="confirmation_required", tool=plan.tool, action=outcome)
    return Answer(status="answered", tool=plan.tool, lines=outcome.lines)


@router.post("/v1/ask")
def ask(
    query: str = Depends(screened_query),
    principal: Principal = Depends(reader),
    db: Database = Depends(get_database),
    embedder: Embedder = Depends(get_embedder),
    reranker: Reranker = Depends(get_reranker),
    model: ModelChain | None = Depends(get_model),
    settings: LLMSettings = Depends(get_llm_settings),
    redactor: Redactor = Depends(get_redactor),
) -> Answer:
    # Records, changes and refusals are decided before anything is retrieved, and
    # their answers are never cached or sent to a model.
    if plan := planner.plan(query):
        result = from_tools(plan, principal, db)
        log.info("ask status=%s reason=%s tool=%s", result.status, result.reason, result.tool)
        return result
    # After screening and permissions, before retrieval. The fingerprint is taken
    # now, so an answer written while documents change is never reused.
    fingerprint, stored = answer_cache.lookup(db, principal, query)
    if stored:
        log.info("ask status=%s cached=true cited=%d", stored.status, len(stored.sources))
        return stored
    passages = retrieve(db, principal, query, embedder, reranker, ANSWER_PASSAGES)
    calls: list[Call] = []
    try:
        result = answer(
            query,
            passages,
            model,
            reranker,
            redactor,
            allow_restricted=settings.llm_allow_restricted,
            calls=calls,
        )
    finally:
        record_usage(db, principal, calls)
    answer_cache.store(db, principal, fingerprint, query, result, redactor)
    # Outcomes only: never the question or document text.
    log.info(
        "ask status=%s reason=%s route=%s model=%s retrieved=%d cited=%d",
        result.status,
        result.reason,
        result.route,
        result.model,
        len(passages),
        len(result.sources),
    )
    return result
