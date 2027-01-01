from concurrent.futures import ThreadPoolExecutor
from threading import Event

import json
from unittest.mock import MagicMock

import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import APIConnectionError, OpenAI

from backend import budget, db, main, ranking, retrieval
from backend.test_retrieval import paper
from backend.planner import Plan, plan_query


@pytest.fixture
def sdk(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setattr(budget.time, "sleep", lambda _: None)
    factory = MagicMock()
    monkeypatch.setattr(budget, "OpenAI", factory)
    parse = factory.return_value.__enter__.return_value.responses.parse
    parse.return_value.status = "completed"
    parse.return_value.output_parsed = Plan(topic="rag", alternatives=[], clarification=None)
    parse.return_value.usage.input_tokens = 200
    parse.return_value.usage.output_tokens = 30
    return factory, parse


def ledger():
    with db.engine.connect() as conn:
        return conn.exec_driver_sql(
            "SELECT status, input_tokens, output_tokens, cost_nano_usd FROM api_usage ORDER BY id"
        ).all()


def test_retry_counts_unknown_cost_and_actual_tokens(sdk):
    factory, parse = sdk
    parse.side_effect = [APIConnectionError(request=MagicMock()), parse.return_value]
    search = budget.Budget()
    plan_query("rag", search)
    assert factory.call_args.kwargs["max_retries"] == 0
    first, second = ledger()
    assert first[0] == "unconfirmed" and first[3] > 0
    assert second == ("reported", 200, 30, 35000)
    assert search.spent == first[3] + second[3]


def test_retry_must_fit_remaining_budget(sdk, monkeypatch):
    _, parse = sdk
    parse.side_effect = APIConnectionError(request=MagicMock())
    monkeypatch.setenv("MAX_SEARCH_COST_USD", "0.0009")
    with pytest.raises(budget.BudgetError):
        plan_query("rag")
    assert parse.call_count == len(ledger()) == 1


@pytest.mark.parametrize("limit", ["0", "-1", "NaN", "invalid"])
def test_bad_or_empty_budget_blocks_request(limit, sdk, monkeypatch):
    monkeypatch.setenv("MAX_SEARCH_COST_USD", limit)
    with pytest.raises(budget.BudgetError):
        plan_query("rag")
    sdk[1].assert_not_called()
    assert ledger() == []


def test_unknown_price(sdk, monkeypatch):
    monkeypatch.setenv("OHARA_PLANNER_MODEL", "unpriced")
    with pytest.raises(budget.BudgetError):
        plan_query("rag")
    sdk[1].assert_not_called()


def test_planner_and_curator_share_one_limit(monkeypatch):
    calls = []

    def handle(request):
        payload = json.loads(request.content)
        calls.append(payload["text"]["format"]["name"])
        assert payload["store"] is False
        assert payload["max_output_tokens"] == 512
        plan = Plan(topic="rag", alternatives=[], clarification=None)
        return httpx2.Response(200, json={
            "id": "resp_test", "object": "response", "status": "completed",
            "usage": {"input_tokens": 2000, "output_tokens": 500, "total_tokens": 2500},
            "output": [{"type": "message", "id": "msg_test", "status": "completed",
                        "role": "assistant", "content": [{"type": "output_text",
                        "text": plan.model_dump_json(), "annotations": []}]}],
        })

    def sdk(**kwargs):
        return OpenAI(http_client=httpx2.Client(transport=httpx2.MockTransport(handle)), **kwargs)

    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setattr(budget, "OpenAI", sdk)
    monkeypatch.setattr(retrieval, "fetch", lambda *_: [paper("2005.11401v1")])
    monkeypatch.setattr(ranking.encoder, "scores", lambda *_: [8])
    monkeypatch.setenv("MAX_SEARCH_COST_USD", "0.0041")
    response = TestClient(main.app).post("/api/v1/ranking", json={"query": "rag"})
    assert response.status_code == 402 and "curator" in response.json()["detail"]
    assert calls == ["Plan"]
    assert ledger() == [("reported", 2000, 500, 450000)]


def test_parallel_calls_reserve_before_spending(sdk, monkeypatch):
    _, parse = sdk
    started, release = Event(), Event()
    search = budget.Budget()
    monkeypatch.setenv("MAX_SEARCH_COST_USD", "0.0009")

    def wait(**kwargs):
        started.set()
        assert release.wait(5)
        return parse.return_value

    parse.side_effect = wait
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(plan_query, "rag", search)
        try:
            assert started.wait(2)
            with pytest.raises(budget.BudgetError):
                plan_query("gnn", search)
        finally:
            release.set()
        first.result()
    assert search.spent == 35000 and parse.call_count == 1
