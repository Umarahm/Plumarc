"""Changes waiting for the person who asked for them: list, confirm, cancel.

These routes are what the website calls. No tool can reach them.
"""

import logging
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from plumarc_shared.db import Database
from plumarc_shared.principal import Principal
from pydantic import BaseModel

from app import tools
from app.database import get_database
from app.screening import reader

log = logging.getLogger("plumarc.tools")
router = APIRouter(prefix="/v1/actions")

# Raised by plumarc.confirm_action.
REFUSALS = {
    "PL001": "overlapping_leave",
    "PL002": "insufficient_balance",
    "PL003": "bad_dates",
}


class Done(BaseModel):
    queued: bool = True
    result: dict


@router.get("")
def waiting(
    principal: Principal = Depends(reader), db: Database = Depends(get_database)
) -> list[tools.PendingAction]:
    rows = tools.Context(principal, db).rows(
        "select * from plumarc.pending_actions where user_id = %s and status = 'pending' "
        "and expires_at > now() order by created_at",
        principal.user_id,
    )
    return [tools.pending(row) for row in rows]


@router.post("/{action_id}/confirm")
def confirm(
    action_id: UUID, principal: Principal = Depends(reader), db: Database = Depends(get_database)
) -> Done:
    ctx = tools.Context(principal, db)
    rows = ctx.rows(
        "select tool from plumarc.pending_actions where id = %s and user_id = %s",
        action_id,
        principal.user_id,
    )
    if not rows:
        raise HTTPException(404, "not_found")
    # Permission is checked again: the role may have changed since the proposal.
    if tools.TOOLS[rows[0]["tool"]] not in tools.permitted(principal):
        raise HTTPException(403, "forbidden")
    try:
        [row] = ctx.rows("select plumarc.confirm_action(%s) as result", action_id)
    except psycopg.errors.ObjectNotInPrerequisiteState:
        raise HTTPException(409, "action_expired") from None
    except psycopg.Error as error:
        if error.sqlstate in REFUSALS:
            raise HTTPException(409, REFUSALS[error.sqlstate]) from None
        raise
    log.info("action=%s tool=%s user=%s confirmed", action_id, rows[0]["tool"], principal.user_id)
    return Done(result=row["result"])


@router.post("/{action_id}/cancel")
def cancel(
    action_id: UUID, principal: Principal = Depends(reader), db: Database = Depends(get_database)
) -> Done:
    ctx = tools.Context(principal, db)
    try:
        ctx.rows("select plumarc.cancel_action(%s)", action_id)
    except psycopg.errors.ObjectNotInPrerequisiteState:
        raise HTTPException(409, "action_expired") from None
    return Done(result={})
