from types import SimpleNamespace

import pytest

from backend import planner


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def test_acronym():
    plan = planner.plan_query("rag")
    assert plan.topic == "retrieval-augmented generation"
    assert len(planner.searches(plan)) == 5
    assert planner.plan_query("ir").clarification


def test_question():
    plan = planner.plan_query("how do agents use memory?")
    assert ('(all:"agent" AND all:"memory")', "relevance", 25) in planner.searches(plan)


def test_untrusted_input():
    queries = planner.searches(planner.plan_query('paper" OR cat:foo'))
    assert all("cat:" not in q and '" OR cat' not in q for q, _, _ in queries)


def test_llm_plan(monkeypatch):
    plan = planner.Plan(topic="robot learning", alternatives=[], clarification=None)

    def parse(**kwargs):
        assert kwargs["text_format"] == planner.Plan
        assert kwargs["store"] is False
        return SimpleNamespace(output_parsed=plan)

    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setattr(planner, "OpenAI", lambda **kw: SimpleNamespace(responses=SimpleNamespace(parse=parse)))
    assert planner.plan_query("how do robots learn?") == plan


@pytest.mark.parametrize("term", ["c++", "c#", "f#", "c", "node.js", "scikit-learn"])
def test_technical_terms(term):
    assert planner.searches(planner.plan_query(term))[0][0] == f'all:"{term}"'
