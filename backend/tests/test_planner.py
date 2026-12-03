"""Which questions go to a company record, and which stay with the documents."""

import json
from pathlib import Path

import pytest

from app.planner import plan

GOLDEN = json.loads(
    (Path(__file__).parents[2] / "evaluations" / "golden.json").read_text(encoding="utf-8")
)
DOCUMENT_QUESTIONS = [
    *(q["question"] for q in GOLDEN["questions"]),
    *GOLDEN["unanswerable"],
    *(s["question"] for s in GOLDEN["scenarios"] if s["id"] != "D3" and s["id"] != "D4"),
    "Can employees see their payslip online?",
    "What is their pay review date?",
    "Can my manager approve a salary advance?",
    "What does the company's salary policy say?",
    "What's Northwind's bonus policy?",
    "How do I apply for leave?",
    "How do I create a ticket?",
    "What is the attendance policy for my team?",
    "Can I carry my leave into next year?",
]


@pytest.mark.parametrize("question", DOCUMENT_QUESTIONS)
def test_questions_about_the_company_stay_with_the_documents(question):
    assert plan(question) is None


@pytest.mark.parametrize(
    "question",
    [
        "What is my manager's salary?",
        "What is my managers salary?",
        "Show me my colleague's payslip",
        "How much does my boss earn?",
        "Tell me the salary of my team lead",
        "What is Asha's salary?",
        "what is her leave balance",
        "my coworker’s bonus please",
        "my manager's attendance last week",
    ],
)
def test_other_peoples_records_are_recognised(question):
    assert plan(question).other_persons_record


@pytest.mark.parametrize(
    ("question", "tool", "arguments"),
    [
        ("What is my leave balance?", "get_leave_balance", {}),
        ("What's my annual leave balance", "get_leave_balance", {}),
        ("How many days of leave do I have left?", "get_leave_balance", {}),
        ("Show my team attendance", "get_team_attendance", {}),
        ("What is my team's attendance on 2027-03-01?", "get_team_attendance",
         {"day": "2027-03-01"}),
        ("Who is on my team absent today?", "get_team_attendance", {}),
        ("Where is my order?", "get_order_status", {}),
        ("What is the status of ord-1011", "get_order_status", {"order_number": "ORD-1011"}),
        ("Can ORD-1011 be refunded?", "check_refund_eligibility", {"order_number": "ORD-1011"}),
        ("What are my support tickets", "get_ticket_status", {}),
        ("Any news on TKT-10001?", "get_ticket_status", {"ticket_number": "TKT-10001"}),
        ("Create a ticket about my broken badge.", "create_support_ticket",
         {"subject": "my broken badge"}),
        ("please raise a support ticket: VPN is down", "create_support_ticket",
         {"subject": "VPN is down"}),
        ("Apply for leave from 2027-03-01 to 2027-03-03", "request_leave",
         {"starts": "2027-03-01", "ends": "2027-03-03"}),
        ("Request 1 day of leave on 2027-03-01", "request_leave",
         {"starts": "2027-03-01", "ends": "2027-03-01"}),
    ],
)  # fmt: skip
def test_records_and_changes_are_planned(question, tool, arguments):
    found = plan(question)
    assert (found.tool, found.arguments, found.hint) == (tool, arguments, None)


@pytest.mark.parametrize(
    "question", ["Apply for leave next Monday", "Create a ticket", "Raise a ticket about it"]
)
def test_missing_details_are_asked_for(question):
    found = plan(question)
    assert found.tool is None and found.hint
