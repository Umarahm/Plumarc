"""Hybrid retrieval against the real database and its permission rules."""

import pytest
from files import WordReranker
from test_ingestion import EMBEDDER, lab, worker  # noqa: F401
from test_management import world  # noqa: F401

from app.retrieval import Candidate, candidates, rank, retrieve

TEXT = (
    b"# Leave\nEmployees get twenty leave days each year.\n"
    b"# Parking\nThe badge code for the garage is PX7731.\n"
    b"# Meals\nLunch is served at noon."
)


def find(lab, database, query, **switches):  # noqa: F811
    return candidates(database, lab.employee, query, EMBEDDER.query(query), **switches)


def test_keyword_search_finds_exact_terms(lab, database):  # noqa: F811
    lab.publish(TEXT)
    found = find(lab, database, "PX7731", semantic=False)
    assert [c.content.splitlines()[0] for c in found] == ["# Parking"]


def test_any_word_of_a_question_may_match(lab, database):  # noqa: F811
    lab.publish(TEXT)
    found = find(lab, database, "How many holidays or leave days do I get", semantic=False)
    assert found[0].content.startswith("# Leave")


def test_word_forms_match(lab, database):  # noqa: F811
    lab.publish(TEXT)
    assert find(lab, database, "serving lunches", semantic=False)[0].content.startswith("# Meals")


def test_fusion_returns_each_passage_once(lab, database):  # noqa: F811
    lab.publish(TEXT)
    found = find(lab, database, "leave days")
    assert len(found) == len({c.chunk_id for c in found}) == 3
    assert found[0].content.startswith("# Leave"), "first in both lists"


@pytest.mark.parametrize(
    "query", ["the of and", "' | ! & ( )", "'; drop table plumarc.documents; --", "a:*&b"]
)
def test_odd_queries_are_just_text(lab, database, query):  # noqa: F811
    lab.publish(TEXT)
    assert len(find(lab, database, query)) == 3
    assert find(lab, database, "PX7731", semantic=False), "nothing was damaged"


@pytest.mark.parametrize("switches", [{}, {"semantic": False}, {"keyword": False}])
def test_every_search_path_respects_permissions(lab, database, switches):  # noqa: F811
    lab.publish(TEXT)
    for who in (lab.intern, lab.outsider):
        query = "PX7731 leave"
        assert candidates(database, who, query, EMBEDDER.query(query), **switches) == []


def candidate(number, content):
    return Candidate(
        number, f"00000000-0000-0000-0000-{number:012}", "T", "internal", None, content
    )


def test_the_reranker_decides_the_order():
    found = [candidate(1, "nothing here"), candidate(2, "garage badge code")]
    ranked = rank("garage badge", found, WordReranker())
    assert [p.chunk_id for p in ranked] == [2, 1]
    assert ranked[0].relevance == 1


def test_without_a_reranker_the_fused_order_is_kept():
    class Broken:
        def scores(self, *_):
            raise RuntimeError

    ranked = rank("x", [candidate(1, "a"), candidate(2, "b")], Broken())
    assert [(p.chunk_id, p.relevance) for p in ranked] == [(1, None), (2, None)]


def test_only_the_best_few_are_returned(lab, database):  # noqa: F811
    lab.publish("\n".join(f"# Part {n}\nleave rule {n}" for n in range(9)).encode())
    ask = (database, lab.employee, "leave rule", EMBEDDER, WordReranker())
    assert len(retrieve(*ask)) == 5
    assert len(retrieve(*ask, limit=8)) == 8
