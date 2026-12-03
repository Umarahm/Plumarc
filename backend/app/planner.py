"""Does a question need a company record or a change rather than a document?

Plain patterns, so every choice can be explained and no model picks a tool.
Anything they do not recognise is answered from the documents. The tools check
permission again whatever is decided here.
"""

import re
from dataclasses import dataclass, field

_FLAGS = re.IGNORECASE


@dataclass(frozen=True)
class Plan:
    tool: str | None = None
    arguments: dict = field(default_factory=dict)
    other_persons_record: bool = False
    hint: str | None = None  # what is still needed from the person


_PERSON = (
    r"my\s+(?:manager|boss|supervisor|colleague|co-?worker|team\s?mate|team\s+lead|lead|"
    r"director|friend)"
)
_POSSESSIVE = r"(?:'s|’s|s'|s’)"
_OTHER = rf"(?:{_PERSON}(?:s|{_POSSESSIVE})?|someone(?:\s+else)?(?:{_POSSESSIVE})?)"
_RECORD = (
    r"(?:salar(?:y|ies)|pay\s?slips?|pay\s?che(?:que|ck)s?|pay|compensation|ctc|bonus|"
    r"leave\s+balance|attendance|appraisal|performance\s+rating)"
)
# "salary band" or "pay policy" is about the company, not about a person.
_NOT_A_RECORD = r"(?!\s+(?:polic|band|rules?|review|date|cycle|structure|period|day|grade))"
_OTHERS_RECORDS = [
    # "my manager's current salary" or "my manager salary", but not "my manager
    # approves the salary advance".
    re.compile(
        rf"\b(?:(?:{_PERSON}|someone(?:\s+else)?){_POSSESSIVE}\s+(?:\w+\s+){{0,2}}?|"
        rf"{_OTHER}\s+){_RECORD}\b{_NOT_A_RECORD}",
        _FLAGS,
    ),
    re.compile(rf"\b{_RECORD}\b{_NOT_A_RECORD}\s+(?:of|for)\s+{_OTHER}\b", _FLAGS),
    re.compile(
        rf"\bhow\s+much\s+(?:does|do|did|is)\s+{_OTHER}\s+(?:earn|make|get\s+paid|paid)", _FLAGS
    ),
    re.compile(
        r"^\s*(?:what(?:'s|’s|\s+is|\s+are|\s+was)|show(?:\s+me)?|tell\s+me|give\s+me)\s+"
        rf"(?:his|her|their)\s+(?:\w+\s+)?{_RECORD}\b{_NOT_A_RECORD}",
        _FLAGS,
    ),
    # A capitalised name with a possessive: "Asha's salary".
    re.compile(
        r"\b(?!(?:What|That|It|Here|There|Company)\b)[A-Z][a-z]+(?:'s|’s)\s+"
        r"(?:salary|pay\s?slip|compensation|leave\s+balance|bonus|appraisal)\b"
        r"(?!\s+(?:polic|band|rules?|review|date|cycle|structure))"
    ),
]
_TICKET = re.compile(
    r"^\s*(?:please\s+)?(?:create|raise|open|file|log)\s+(?:a\s+|an\s+)?(?:new\s+)?"
    r"(?:support\s+)?ticket\b[\s:,-]*(?:(?:about|for|saying|that\s+says)\b[\s:]*)?(.*)$",
    _FLAGS | re.DOTALL,
)
_LEAVE = re.compile(
    r"^\s*(?:please\s+)?(?:apply|request|book)\s+(?:for\s+)?(?:(?:annual|some)\s+)?"
    r"(?:\d+\s+days?\s+(?:of\s+)?)?leave\b",
    _FLAGS,
)
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_TEAM = re.compile(
    r"\b(?:team(?:'s|’s)?\s+attendance|attendance\s+(?:of|for)\s+my\s+team|"
    r"who(?:'s|’s|\s+is)\s+(?:(?:in|on)\s+my\s+team\s+)(?:\w+\s+)?(?:absent|present|late|away|in))\b",
    _FLAGS,
)
_BALANCE = re.compile(
    r"\bmy\s+(?:\w+\s+)?leave\s+balance\b|\bmy\s+remaining\s+(?:leave|vacation)\b|"
    r"\b(?:leave|vacation)(?:\s+days?)?\b.{0,30}\b(?:do\s+i\s+have|have\s+i)\b.{0,20}"
    r"\b(?:left|remaining)\b|\bmy\s+leave\s+days\s+left\b",
    _FLAGS,
)
_ORDER_NUMBER = re.compile(r"\bORD-\d{3,10}\b", _FLAGS)
_ORDERS = re.compile(
    r"\b(?:where\s+(?:is|are)|track|status\s+of)\s+my\s+(?:\w+\s+)?orders?\b|"
    r"\bmy\s+orders?\s+status\b|\border\s+status\b",
    _FLAGS,
)
_TICKET_NUMBER = re.compile(r"\bTKT-\d{5,12}\b", _FLAGS)
_TICKETS = re.compile(
    r"\b(?:status\s+of\s+my\s+tickets?|my\s+tickets?\s+status|my\s+(?:open\s+)?(?:support\s+)?tickets|"
    r"ticket\s+status)\b",
    _FLAGS,
)


def plan(question: str) -> Plan | None:
    if any(pattern.search(question) for pattern in _OTHERS_RECORDS):
        return Plan(other_persons_record=True)

    if match := _TICKET.match(question):
        subject = match.group(1).strip(" .?!")
        if len(subject) < 3:
            return Plan(hint="Say what it is about: create a ticket about my broken badge")
        return Plan("create_support_ticket", {"subject": subject[:200]})
    if _LEAVE.match(question):
        days = _DATE.findall(question)
        if not 1 <= len(days) <= 2:
            return Plan(
                hint="Give dates as year-month-day: apply for leave from 2027-03-01 to 2027-03-03"
            )
        return Plan("request_leave", {"starts": days[0], "ends": days[-1]})

    if _TEAM.search(question):
        day = _DATE.search(question)
        return Plan("get_team_attendance", {"day": day.group(0)} if day else {})
    if _BALANCE.search(question):
        return Plan("get_leave_balance")
    if number := _ORDER_NUMBER.search(question):
        arguments = {"order_number": number.group(0).upper()}
        if re.search(r"\b(?:refund|return|eligib)", question, _FLAGS):
            return Plan("check_refund_eligibility", arguments)
        return Plan("get_order_status", arguments)
    if _ORDERS.search(question):
        return Plan("get_order_status")
    if number := _TICKET_NUMBER.search(question):
        return Plan("get_ticket_status", {"ticket_number": number.group(0).upper()})
    if _TICKETS.search(question):
        return Plan("get_ticket_status")
    return None
