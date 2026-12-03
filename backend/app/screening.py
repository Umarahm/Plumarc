"""The gate every typed question passes before retrieval: permission, then safety."""

import logging

from fastapi import Depends, HTTPException
from plumarc_shared.principal import Principal

from app.auth import require
from app.embeddings import Embedder, get_embedder
from app.retrieval import Query
from app.security.guard import Guard, get_guard
from app.security.intent import intent

log = logging.getLogger("plumarc.security")

reader = require("documents:list")


def screened_query(
    body: Query,
    principal: Principal = Depends(reader),
    guard: Guard = Depends(get_guard),
    embedder: Embedder = Depends(get_embedder),
) -> str:
    found = guard.assess(body.query)
    try:
        kind = intent(body.query, embedder)
    except Exception:  # only recorded, so it never decides the outcome
        kind = "unknown"
    # Never the text itself.
    log.log(
        logging.INFO if found.decision == "allow" else logging.WARNING,
        "screen user=%s decision=%s score=%.2f reasons=%s intent=%s",
        principal.user_id,
        found.decision,
        found.score,
        ",".join(found.reasons) or "-",
        kind,
    )
    if found.decision == "block":
        raise HTTPException(422, "blocked")
    return body.query
