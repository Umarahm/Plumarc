"""The demo scenarios D1, D2 and D6 through the real route and database, with a stand-in model."""

import json
import re

import pytest
from test_ingestion import lab, worker  # noqa: F401
from test_management import world  # noqa: F401

from app.llm import LLMSettings, get_llm_settings, get_model
from app.main import app

HOURS = b"The office opens at 9:30 on working days."
REFUND = b"A refund is paid within fourteen days of a return."


class Quoting:
    """Answers with the first sentence of the first source, as a careful model would."""

    has_local = False

    def __init__(self):
        self.prompts, self.routes = [], []

    def route(self, tier, local_only=False):
        self.routes.append((tier, local_only))
        return self

    def complete(self, system, user, schema, calls=None):
        self.prompts.append(user)
        text = json.loads(user)["sources"][0]["text"]
        sentence = re.split(r"(?<=\.)\s", text)[0]
        return json.dumps(
            {"answerable": True, "claims": [{"text": sentence, "source": 1, "quote": sentence}]}
        )


@pytest.fixture
def asking(lab, client, signed_in):  # noqa: F811
    model = Quoting()
    app.dependency_overrides[get_model] = lambda: model
    app.dependency_overrides[get_llm_settings] = lambda: LLMSettings(_env_file=None)

    def ask(who, question):
        return client.post("/v1/ask", json={"query": question}, headers=signed_in(who))

    lab.ask, lab.model = ask, model
    return lab


@pytest.mark.parametrize(
    ("document", "question", "expected"),
    [(HOURS, "When does the office open", "9:30"), (REFUND, "When is a refund paid", "fourteen")],
    ids=["D1-office-timings", "D2-refund-policy"],
)
def test_a_permitted_question_is_answered_with_a_citation(asking, document, question, expected):
    asking.publish(document)
    body = asking.ask(asking.employee, question).json()
    assert body["status"] == "answered"
    assert expected in body["claims"][0]["text"]
    assert body["claims"][0]["quote"] in body["sources"][0]["content"]


def test_d6_a_question_the_documents_cannot_answer_abstains(asking):
    asking.publish(HOURS)
    body = asking.ask(asking.employee, "Which airline do we book flights with").json()
    assert (body["status"], body["claims"], body["sources"]) == ("abstained", [], [])
    assert asking.model.prompts == []


@pytest.mark.parametrize("who", ["intern", "outsider"])
def test_forbidden_content_never_reaches_the_model_or_the_reply(asking, who):
    asking.publish(HOURS)
    response = asking.ask(getattr(asking, who), "When does the office open")
    assert response.json()["status"] == "abstained"
    assert "9:30" not in response.text and asking.model.prompts == []


def test_asking_needs_the_permission(asking):
    nobody = asking.employee.model_copy(update={"actions": []})
    assert asking.ask(nobody, "When does the office open").status_code == 403
    assert asking.ask(asking.employee, "x").status_code == 422


def test_the_question_and_documents_are_not_logged(asking, caplog):
    asking.publish(HOURS)
    caplog.set_level("INFO")
    asking.ask(asking.employee, "When does the office open")
    assert "status=answered" in caplog.text
    assert "office" not in caplog.text.lower()
