"""What is recorded about each request to a model, and who may read it."""

import json

import httpx
import psycopg
import pytest
from plumarc_shared.db import Database
from test_ask import HOURS, asking  # noqa: F401
from test_ingestion import lab, worker  # noqa: F401
from test_management import world  # noqa: F401

from app.ask import record_usage
from app.llm import Call, LLMSettings, ModelUnavailable, build_chain

KEYS = ["llm_api_key", "gemini_api_key", "openrouter_api_key", "nvidia_api_key", "hf_api_key"]


def chain(handler):
    settings = LLMSettings(
        _env_file=None,
        **dict.fromkeys(KEYS, "") | {"llm_api_key": "k1", "gemini_api_key": "k2"},
        ollama_model="",
    )
    built = build_chain(settings, httpx.Client(transport=httpx.MockTransport(handler)))
    return built.route("standard")


def test_every_attempt_is_counted_without_any_text():
    def handler(request):
        if request.url.host == "api.groq.com":
            return httpx.Response(429, text="the secret prompt")
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "the secret answer"}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 30},
            },
        )

    calls: list[Call] = []
    chain(handler).complete("system", "the secret prompt", {}, calls)
    assert [(c.provider, c.succeeded, c.prompt_tokens, c.completion_tokens) for c in calls] == [
        ("api.groq.com", False, None, None),
        ("generativelanguage.googleapis.com", True, 120, 30),
    ]
    assert all(c.duration_ms >= 0 for c in calls)
    assert "secret" not in repr(calls)


@pytest.mark.parametrize("usage", [None, "many", {"prompt_tokens": "9", "completion_tokens": -1}])
def test_odd_usage_figures_are_left_empty(usage):
    def handler(_):
        body = {"choices": [{"message": {"content": "{}"}}], "usage": usage}
        return httpx.Response(200, json=body)

    calls: list[Call] = []
    assert chain(handler).complete("s", "u", {}, calls) == "{}"
    assert (calls[0].prompt_tokens, calls[0].completion_tokens) == (None, None)


def test_failures_are_counted_when_nothing_answers():
    calls: list[Call] = []
    with pytest.raises(ModelUnavailable):
        chain(lambda _: httpx.Response(500)).complete("s", "u", {}, calls)
    assert [c.succeeded for c in calls] == [False, False]


class Counted:
    def complete(self, system, user, schema, calls=None):
        calls.append(Call("stand-in", "model-1", True, 12, 100, 20))
        text = json.loads(user)["sources"][0]["text"]
        claim = {"text": text, "source": 1, "quote": text}
        return json.dumps({"answerable": True, "claims": [claim]})


def rows(database, **scope):
    with database.scope(**scope) as conn:
        return conn.execute(
            "select org_id, user_id, provider, model, prompt_tokens from plumarc.model_calls "
            "where model = 'model-1'"
        ).fetchall()


def test_asking_records_usage_that_only_admins_read(asking, database, database_url):  # noqa: F811
    asking.model.complete = Counted().complete
    asking.publish(HOURS)
    assert asking.ask(asking.employee, "When does the office open").json()["status"] == "answered"

    mine = (asking.org, asking.employee.user_id, "stand-in", "model-1", 100)
    admin = rows(database, user_id=asking.approver.user_id, manage="on")
    assert mine in admin
    assert rows(database, user_id=asking.employee.user_id, org_id=asking.org) == []
    assert rows(database, user_id=asking.employee.user_id, manage="on") == []
    assert rows(database) == []


def test_nobody_records_usage_for_someone_else(asking, database, world):  # noqa: F811
    insert = (
        "insert into plumarc.model_calls (org_id, user_id, provider, model, succeeded, "
        "duration_ms) values (%s, %s, 'p', 'm', true, 1)"
    )
    me, other = asking.employee.user_id, asking.intern.user_id
    for values in [(asking.org, other), (world.other, me)]:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with database.scope(user_id=me, org_id=values[0]) as conn:
                conn.execute(insert, values)
    for statement in [
        "update plumarc.model_calls set model = 'x'",
        "delete from plumarc.model_calls",
    ]:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with database.scope(user_id=me, org_id=asking.org) as conn:
                conn.execute(statement)


def test_a_failed_record_never_loses_the_answer(asking, database_url, caplog):  # noqa: F811
    class Broken(Database):
        def __init__(self):
            pass

        def scope(self, **_):
            raise psycopg.errors.UndefinedTable("plumarc.model_calls")

    record_usage(Broken(), asking.employee, [Call("p", "m", True, 1)])
    assert "Could not record model usage" in caplog.text
