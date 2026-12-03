"""Company tools: one registry, one way to run them.

Every caller (the Ask page and the MCP server) goes through `run`. It checks the
caller's permission, validates the arguments, and takes identity only from the
signed-in principal. The database then limits which rows exist for that person.

Reading tools answer at once. Writing tools only record a proposal: the person
confirms it on the website, and nothing here can confirm it.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Annotated
from uuid import UUID

import psycopg
from plumarc_shared.db import Database
from plumarc_shared.principal import Principal
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.embeddings import Embedder
from app.reranking import Reranker
from app.retrieval import retrieve
from app.security.guard import Guard
from app.security.pii import Redactor

log = logging.getLogger("plumarc.tools")

REFUND_DAYS = 30  # the simulated shop's rule
LONGEST_LEAVE_DAYS = 60


class ToolError(Exception):
    """The message is safe to show to the caller."""


class NotAllowed(ToolError):
    def __init__(self) -> None:
        super().__init__("That tool does not exist, or your role cannot use it")


@dataclass
class Services:
    """Only searching needs these, and only outside callers need redaction."""

    guard: Guard
    embedder: Embedder
    reranker: Reranker
    redactor: Redactor
    allow_restricted: bool = False


@dataclass
class Context:
    principal: Principal
    db: Database
    # Set when the result leaves the server for a model we do not control (MCP).
    outside: Services | None = None

    def rows(self, query: str, *values: object) -> list[dict]:
        with self.db.scope(
            user_id=self.principal.user_id, org_id=self.principal.membership.org_id
        ) as conn:
            return conn.cursor(row_factory=dict_row).execute(query, values).fetchall()

    def free_text(self, text: str) -> str:
        """Text people wrote. Personal data is replaced before it leaves the server."""
        return self.outside.redactor.session().redact(text) if self.outside else text


class Result(BaseModel):
    lines: list[str]  # what a person reads
    data: dict  # what a program reads


class PendingAction(BaseModel):
    id: UUID
    tool: str
    summary: str
    expires_at: datetime


# --- Arguments. No tool takes a user, a role or an organization.


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


Line = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=200, pattern=r"^[^\x00-\x1f]+$"
    ),
]
OrderNumber = Annotated[str, StringConstraints(to_upper=True, pattern=r"(?i)^ORD-[0-9]{3,10}$")]
TicketNumber = Annotated[str, StringConstraints(to_upper=True, pattern=r"(?i)^TKT-[0-9]{5,12}$")]


class Nothing(Arguments):
    pass


class Search(Arguments):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


class AnyOrder(Arguments):
    order_number: OrderNumber | None = None


class OneOrder(Arguments):
    order_number: OrderNumber


class AnyTicket(Arguments):
    ticket_number: TicketNumber | None = None


class Day(Arguments):
    day: date | None = Field(None, description="YYYY-MM-DD; today when left out")


class NewTicket(Arguments):
    subject: Line


class Leave(Arguments):
    starts: date = Field(description="First day, YYYY-MM-DD")
    ends: date = Field(description="Last day, YYYY-MM-DD")

    @model_validator(mode="after")
    def possible(self) -> "Leave":
        if self.starts < date.today():
            raise ValueError("Leave cannot start in the past")
        if not self.starts <= self.ends <= self.starts + timedelta(days=LONGEST_LEAVE_DAYS):
            raise ValueError(
                f"Leave must end on or after it starts, within {LONGEST_LEAVE_DAYS} days"
            )
        return self


# --- Reading tools


def search_company_docs(ctx: Context, args: Search) -> Result:
    services = ctx.outside
    if services is None:
        raise ToolError("Use the Search page")
    if services.guard.assess(args.query).decision == "block":
        raise ToolError("Blocked: this looks like an attempt to override the assistant's rules")
    passages = [
        passage
        for passage in retrieve(
            ctx.db, ctx.principal, args.query, services.embedder, services.reranker
        )
        # The same data policy as answers: restricted text is not sent out.
        if services.allow_restricted or passage.classification != "restricted"
    ]
    found = [
        {"title": ctx.free_text(p.title), "page": p.page, "text": ctx.free_text(p.content)}
        for p in passages
    ]
    lines = [f"{p['title']}: {p['text']}" for p in found] or ["Nothing found"]
    return Result(lines=lines, data={"passages": found})


def get_office_hours(ctx: Context, _: Nothing) -> Result:
    rows = ctx.rows(
        "select to_char(opens, 'HH24:MI') as opens, to_char(closes, 'HH24:MI') as closes, days "
        "from plumarc.office_hours"
    )
    if not rows:
        return Result(lines=["No office hours are recorded"], data={})
    hours = rows[0]
    line = f"The office is open {hours['opens']} to {hours['closes']}, {hours['days']}"
    return Result(lines=[line], data=hours)


def get_holidays(ctx: Context, _: Nothing) -> Result:
    rows = ctx.rows(
        "select day::text, name from plumarc.holidays where day >= current_date "
        "order by day limit 20"
    )
    lines = [f"{r['day']}: {r['name']}" for r in rows] or ["No upcoming holidays are recorded"]
    return Result(lines=lines, data={"holidays": rows})


def get_leave_balance(ctx: Context, _: Nothing) -> Result:
    balances = {
        r["kind"]: float(r["days"])
        for r in ctx.rows(
            "select kind, days from plumarc.leave_balances where user_id = %s order by kind",
            ctx.principal.user_id,
        )
    }
    waiting = ctx.rows(
        "select coalesce(sum(days), 0)::int as days from plumarc.leave_requests "
        "where status = 'awaiting_manager'"
    )[0]["days"]
    if not balances:
        return Result(lines=["No leave balance is recorded for you"], data={})
    lines = [f"{kind.capitalize()} leave: {days:g} days" for kind, days in balances.items()]
    if waiting:
        lines.append(f"Waiting for a manager's approval: {waiting} days")
    return Result(lines=lines, data={"balances": balances, "awaiting_approval_days": waiting})


_ORDERS = (
    "select number, item, status, ordered_on::text, delivered_on::text from plumarc.orders "
    "where user_id = %s and (%s::text is null or number = %s) order by number"
)


def _orders(ctx: Context, number: str | None) -> list[dict]:
    rows = ctx.rows(_ORDERS, ctx.principal.user_id, number, number)
    if number and not rows:
        # Someone else's order looks exactly like one that does not exist.
        raise ToolError(f"You have no order {number}")
    return rows


def get_order_status(ctx: Context, args: AnyOrder) -> Result:
    rows = _orders(ctx, args.order_number)
    lines = [
        f"{r['number']}, {r['item']}: {r['status']}"
        + (f" on {r['delivered_on']}" if r["delivered_on"] else "")
        for r in rows
    ]
    return Result(lines=lines or ["You have no orders"], data={"orders": rows})


def check_refund_eligibility(ctx: Context, args: OneOrder) -> Result:
    [order] = _orders(ctx, args.order_number)
    eligible, why = False, f"it is {order['status']}, not delivered"
    if order["status"] == "delivered" and order["delivered_on"]:
        last = date.fromisoformat(order["delivered_on"]) + timedelta(days=REFUND_DAYS)
        eligible = date.today() <= last
        why = f"refunds are possible until {last}" if eligible else f"the window closed on {last}"
    verdict = "can be refunded" if eligible else "cannot be refunded"
    return Result(
        lines=[f"{order['number']} {verdict}: {why}"],
        data={"order_number": order["number"], "eligible": eligible, "reason": why},
    )


def get_ticket_status(ctx: Context, args: AnyTicket) -> Result:
    rows = ctx.rows(
        "select number, subject, status from plumarc.support_tickets "
        "where user_id = %s and (%s::text is null or number = %s) order by id desc limit 20",
        ctx.principal.user_id,
        args.ticket_number,
        args.ticket_number,
    )
    if args.ticket_number and not rows:
        raise ToolError(f"You have no ticket {args.ticket_number}")
    for row in rows:
        row["subject"] = ctx.free_text(row["subject"])
    lines = [f"{r['number']}, {r['subject']}: {r['status'].replace('_', ' ')}" for r in rows]
    return Result(lines=lines or ["You have no support tickets"], data={"tickets": rows})


def get_team_attendance(ctx: Context, args: Day) -> Result:
    day = args.day or date.today()
    # Only people who report to the caller: the database applies the same rule.
    rows = ctx.rows(
        "select u.display_name as name, a.status from plumarc.organization_members m "
        "join plumarc.users u on u.id = m.user_id "
        "left join plumarc.attendance a on a.org_id = m.org_id and a.user_id = m.user_id "
        "and a.day = %s where m.manager_id = %s order by u.display_name",
        day,
        ctx.principal.user_id,
    )
    if not rows:
        return Result(lines=["Nobody reports to you yet"], data={"day": str(day), "team": []})
    lines = [f"Team attendance on {day}"]
    lines += [f"{r['name']}: {r['status'] or 'no record'}" for r in rows]
    return Result(lines=lines, data={"day": str(day), "team": rows})


# --- Writing tools: what the proposal says. The database performs the change.


def ticket_summary(arguments: dict) -> str:
    return f"Create a support ticket: {arguments['subject']}"


def leave_summary(arguments: dict) -> str:
    return f"Request leave from {arguments['starts']} to {arguments['ends']}"


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    arguments: type[Arguments]
    read: Callable[[Context, Arguments], Result] | None = None
    summary: Callable[[dict], str] | None = None  # set for writing tools

    @property
    def action(self) -> str:
        return f"tool:{self.name}"

    @property
    def writes(self) -> bool:
        return self.summary is not None


TOOLS = {
    tool.name: tool
    for tool in [
        Tool(
            "search_company_docs", "Search the documents you can open", Search, search_company_docs
        ),
        Tool("get_office_hours", "Office opening hours", Nothing, get_office_hours),
        Tool("get_holidays", "Upcoming company holidays", Nothing, get_holidays),
        Tool("get_leave_balance", "Your own leave balance", Nothing, get_leave_balance),
        Tool("get_order_status", "Status of your own orders", AnyOrder, get_order_status),
        Tool(
            "check_refund_eligibility",
            "Whether your order can be refunded",
            OneOrder,
            check_refund_eligibility,
        ),
        Tool(
            "get_ticket_status", "Status of your own support tickets", AnyTicket, get_ticket_status
        ),
        Tool(
            "get_team_attendance",
            "Attendance of the people who report to you",
            Day,
            get_team_attendance,
        ),
        Tool(
            "create_support_ticket",
            "Propose a support ticket. The user must confirm it in Plumarc",
            NewTicket,
            summary=ticket_summary,
        ),
        Tool(
            "request_leave",
            "Propose a leave request. The user must confirm it, then a manager approves",
            Leave,
            summary=leave_summary,
        ),
    ]
}


def permitted(principal: Principal) -> list[Tool]:
    if principal.membership is None:
        return []
    return [tool for tool in TOOLS.values() if tool.action in principal.actions]


def pending(row: dict) -> PendingAction:
    return PendingAction(
        id=row["id"],
        tool=row["tool"],
        summary=TOOLS[row["tool"]].summary(row["arguments"]),
        expires_at=row["expires_at"],
    )


def _propose(ctx: Context, tool: Tool, args: Arguments) -> PendingAction:
    try:
        [row] = ctx.rows(
            "select * from plumarc.propose_action(%s, %s)",
            tool.name,
            Jsonb(args.model_dump(mode="json")),
        )
    except psycopg.errors.InsufficientPrivilege:
        raise NotAllowed from None
    except psycopg.Error as error:
        if error.sqlstate == "PL004":
            raise ToolError("Confirm or cancel your waiting actions first") from None
        raise
    return pending(row)


def run(ctx: Context, name: str, arguments: dict) -> Result | PendingAction:
    """Raises ToolError for a refusal, ValidationError for bad arguments."""
    outcome = "failed"
    try:
        tool = TOOLS.get(name)
        if tool is None or tool not in permitted(ctx.principal):
            outcome = "denied"
            raise NotAllowed
        parsed = tool.arguments.model_validate(arguments)
        made = _propose(ctx, tool, parsed) if tool.writes else tool.read(ctx, parsed)
        outcome = "proposed" if tool.writes else "ok"
        return made
    finally:
        # Names and outcomes only: never arguments or results.
        log.info(
            "tool=%s user=%s via=%s outcome=%s",
            name if name in TOOLS else "unknown",
            ctx.principal.user_id,
            "mcp" if ctx.outside else "ask",
            outcome,
        )
