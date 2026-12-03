"""Which model a question goes to, and what happens when providers fail."""

import json
from datetime import date

import httpx
import pytest
from files import WordReranker
from test_answering import passage, reply, settings

from app.answering import answer
from app.llm import (
    COOLDOWN_SECONDS,
    FAILURES_TO_OPEN,
    LONGEST_COOLDOWN_SECONDS,
    ModelChain,
    ModelUnavailable,
    build_chain,
)
from app.routing import choose
from app.security.pii import Redactor, pattern_spans

GROQ, GEMINI, LOCAL = "api.groq.com", "generativelanguage.googleapis.com", "localhost"
TWO = [passage(1), passage(2)]
LEAVE = "Interns receive one day of leave for each month."


def ok(_=None):
    return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})


class World:
    """A chain with a controllable clock, calendar and network."""

    def __init__(self, handler=ok, **values):
        self.now, self.day, self.sent = 0.0, date(2026, 1, 1), []
        self.handler = handler

        def transport(request):
            self.sent.append((request.url.host, json.loads(request.content)["model"]))
            return self.handler(request)

        built = build_chain(
            settings(**values), httpx.Client(transport=httpx.MockTransport(transport))
        )
        self.chain = ModelChain(built.models, clock=lambda: self.now, today=lambda: self.day)

    def ask(self, tier="standard", local_only=False):
        return self.chain.route(tier, local_only).complete("s", "u", {})


@pytest.mark.parametrize(
    ("question", "tier"),
    [
        ("Compare the leave rules for interns and employees", "strong"),
        ("How does intern leave differ from employee leave?", "strong"),
        ("What is the difference between sick and annual leave?", "strong"),
        ("Standard vs express shipping", "strong"),
        ("When does the office open? Who do I call about parking?", "strong"),
        ("Is the office open between Christmas and New Year?", "standard"),
        ("Can I use a different payment method?", "standard"),
        ("What are the office timings?", "standard"),
    ],
)
def test_only_questions_that_join_documents_get_the_stronger_model(question, tier):
    assert choose(question, TWO).tier == tier


def test_one_document_never_needs_the_stronger_model():
    assert choose("Compare the two leave types", [passage(1), passage(1)]).tier == "standard"


def test_the_registry_lists_what_each_key_unlocks():
    world = World(gemini_api_key="g", openrouter_api_key="r", nvidia_api_key="n")
    listed = [(m.provider, m.tier, m.daily_limit) for m in world.chain.models]
    assert listed == [
        (GROQ, "standard", 1000),
        (GROQ, "strong", 1000),
        (GEMINI, "standard", 0),
        (GEMINI, "strong", 0),
        ("openrouter.ai", "standard", 50),
        ("integrate.api.nvidia.com", "standard", 0),
    ]


def test_another_first_provider_gets_no_assumed_model_or_limit():
    world = World(llm_base_url="https://api.example.com/v1", llm_model="small")
    assert [(m.model, m.daily_limit) for m in world.chain.models] == [("small", 0)]


def test_routes_pick_and_order_the_models():
    world = World(gemini_api_key="g")
    world.handler = lambda _: httpx.Response(500)
    with pytest.raises(ModelUnavailable):
        world.ask("standard")
    standard, world.sent = world.sent, []
    with pytest.raises(ModelUnavailable):
        world.ask("strong")
    assert [model for _, model in standard] == ["openai/gpt-oss-20b", "gemini-3.5-flash-lite"]
    assert [model for _, model in world.sent] == [
        "openai/gpt-oss-120b",
        "gemini-3.8-flash",
        "openai/gpt-oss-20b",
        "gemini-3.5-flash-lite",
    ]


def test_a_local_only_route_never_leaves_the_machine():
    world = World(lambda _: httpx.Response(500), ollama_model="qwen:4b", gemini_api_key="g")
    for tier in ("standard", "strong"):
        with pytest.raises(ModelUnavailable):
            world.ask(tier, local_only=True)
    assert {host for host, _ in world.sent} == {LOCAL}


def test_a_hosted_address_is_not_local():
    world = World(ollama_model="qwen:4b", ollama_url="https://ollama.example.com/v1")
    assert not world.chain.has_local


def test_repeated_failures_open_the_circuit_then_one_request_tests_it():
    world = World(lambda _: httpx.Response(500), llm_strong_model="x")
    for _ in range(FAILURES_TO_OPEN + 2):
        with pytest.raises(ModelUnavailable):
            world.ask()
    assert len(world.sent) == FAILURES_TO_OPEN, "an open circuit sends nothing"

    world.now += COOLDOWN_SECONDS + 1
    for _ in range(3):
        with pytest.raises(ModelUnavailable):
            world.ask()
    assert len(world.sent) == FAILURES_TO_OPEN + 1, "one failed test reopens it"

    world.now += COOLDOWN_SECONDS + 1
    world.handler = ok
    assert world.ask() == world.ask() == "{}"
    assert world.chain.models[0].failures == 0


@pytest.mark.parametrize(
    ("header", "waits"),
    [("120", 120), ("999999", LONGEST_COOLDOWN_SECONDS), ("-5", 1), ("soon", COOLDOWN_SECONDS)],
)
def test_a_rate_limit_waits_as_long_as_the_provider_asks(header, waits):
    world = World(lambda _: httpx.Response(429, headers={"retry-after": header}))
    with pytest.raises(ModelUnavailable):
        world.ask()
    world.handler = ok
    world.now += waits - 0.5
    with pytest.raises(ModelUnavailable):
        world.ask()
    world.now += 1
    assert world.ask() == "{}"
    assert len(world.sent) == 2


def test_a_used_up_daily_quota_moves_on_until_the_next_day():
    world = World(llm_daily_limit=2, gemini_api_key="g")
    for _ in range(4):
        world.ask()
    assert [host for host, _ in world.sent] == [GROQ, GROQ, GEMINI, GEMINI]
    world.day = date(2026, 1, 2)
    world.ask()
    assert world.sent[-1][0] == GROQ


def run(world, question="How much leave do interns receive?", passages=None):
    passages = passages or [passage(1, LEAVE), passage(2, LEAVE)]
    return answer(question, passages, world.chain, WordReranker(), Redactor(pattern_spans))


def supported(_):
    quote = LEAVE
    text = reply({"text": quote, "source": 1, "quote": quote})
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def test_a_comparison_is_answered_by_the_stronger_model_and_says_so():
    result = run(World(supported), "Compare intern leave and employee leave")
    assert (result.status, result.route, result.model) == (
        "answered",
        "strong",
        "openai/gpt-oss-120b",
    )
    assert result.route_reason == "comparison across documents"


def test_a_forced_outage_is_reported_as_unavailable():
    world = World(lambda _: httpx.Response(503), gemini_api_key="g")
    for _ in range(5):
        result = run(world)
        assert (result.status, result.reason) == ("unavailable", "provider")
    assert len(world.sent) == 2 * FAILURES_TO_OPEN, "then the providers are left alone"


def test_a_restricted_best_match_is_read_only_by_the_local_model():
    secret = passage(1, "Band three earns 90000 each year.", "restricted", relevance=0.9)
    other = passage(2, LEAVE, relevance=0.2)
    sent_to = []

    def handler(request):
        sent_to.append(request.url.host)
        assert "90000" in request.content.decode() or request.url.host != LOCAL
        return httpx.Response(500)

    world = World(handler, ollama_model="qwen:4b")
    assert run(world, "What does band three earn?", [secret, other]).reason == "provider"
    assert sent_to == [LOCAL], "no hosted fallback while restricted text is involved"


@pytest.mark.parametrize(
    ("local", "secret_relevance"), [(None, 0.9), ("qwen:4b", 0.1)], ids=["no-local", "not-best"]
)
def test_otherwise_restricted_text_stays_out_of_the_request(local, secret_relevance):
    secret = passage(1, "Band three earns 90000 each year.", "restricted", secret_relevance)
    bodies = []

    def handler(request):
        bodies.append(request.content.decode())
        return httpx.Response(500)

    run(
        World(handler, ollama_model=local or ""),
        passages=[secret, passage(2, LEAVE, relevance=0.5)],
    )
    assert bodies and all("90000" not in body for body in bodies)
