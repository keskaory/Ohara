import json
from collections import Counter
from threading import Lock

import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import OpenAI

from backend import budget, db, main, ranking, research, retrieval
from backend.budget import Budget, BudgetError
from backend.test_analysis import sample
from backend.test_landscape import example, path, records
from backend.test_retrieval import paper

URL = "/api/v1/research"


def test_no_key():
    response = TestClient(main.app).post(URL, json={"query": "rag"})
    assert response.status_code == 503
    assert "OPENAI_API_KEY" in response.json()["detail"]


@pytest.fixture
def workflow(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setattr(ranking.encoder, "scores", lambda _, items: [8] * len(items))
    calls = Counter()
    lock = Lock()

    def handle(request):
        payload = json.loads(request.content)
        schema = payload["text"]["format"]["name"]
        with lock:
            calls[schema] += 1
        if schema == "Plan":
            output = {"topic": "rag", "alternatives": [], "clarification": None}
        else:
            data = json.loads(payload["input"])
            if schema == "Reviews":
                output = {"reviews": [
                    dict(arxiv_id=p["arxiv_id"], relevance=99, contribution=90, distinctiveness=80,
                         educational_value=90, emerging_coverage=70, role="method", reason="useful")
                    for p in data["papers"]
                ]}
            elif schema == "Analysis":
                assert "accuracy was 92%" in data["abstract"]
                output = sample().model_dump()
            elif schema == "Landscape":
                output = example(list(data["papers"])).model_dump()
            else:
                assert schema == "Roadmap"
                output = path(list(data["papers"])).model_dump()
        return httpx2.Response(200, json={
            "id": "resp_test", "object": "response", "status": "completed",
            "usage": {"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
            "output": [{"type": "message", "id": "msg_test", "status": "completed",
                        "role": "assistant", "content": [{"type": "output_text",
                        "text": json.dumps(output), "annotations": []}]}],
        })

    def sdk(**kwargs):
        return OpenAI(http_client=httpx2.Client(transport=httpx2.MockTransport(handle)), **kwargs)

    monkeypatch.setattr(budget, "OpenAI", sdk)

    def run(n):
        items = [paper(f"2001.{i:05}v1") for i in range(n)]
        for item in items:
            item.summary = "accuracy was 92%"
        monkeypatch.setattr(retrieval, "fetch", lambda *_: items)
        return TestClient(main.app).post(URL, json={"query": "rag"})

    return run, calls


@pytest.mark.parametrize("count,status", [(0, "no_results"), (4, "summaries_only"),
                                          (5, "limited"), (20, "complete")])
def test_end_to_end(workflow, count, status):
    run, calls = workflow
    response = run(count)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == status and len(data["records"]) == count
    assert bool(data["landscape"]) == bool(data["reading_path"]) == (count >= 5)
    if count >= 5:
        keys = {key for row in data["records"] for key in row["evidence_ids"]}
        assert set(data["landscape"]["overview"][0]["evidence"]) <= keys
    assert calls["Analysis"] == count
    with db.engine.connect() as conn:
        rows = conn.exec_driver_sql("SELECT DISTINCT search_id FROM api_usage").all()
        assert rows == [(data["search_id"],)]
    assert 0 < data["estimated_cost_usd"] < 0.10
    before = calls.copy()
    assert run(count).json()["estimated_cost_usd"] == 0
    assert calls == before


def test_partial_and_budget(monkeypatch):
    selections = [r.selection for r in records(6)]

    def extract(p, budget):
        if p == selections[0].paper:
            raise ValueError("bad quote")
        return sample()

    def exhausted(*args):
        raise BudgetError("spent")

    monkeypatch.setattr(research, "analyze", extract)
    monkeypatch.setattr(research, "synthesize", exhausted)
    monkeypatch.setattr(research, "guide", lambda _, rs, b: path([r.selection.paper.arxiv_id for r in rs]))
    result = research.build("topic", selections, Budget())
    assert result.status == "partial"
    assert [i.reason for i in result.issues] == ["validation", "budget"]
    assert result.landscape is None and result.reading_path
    assert [r.selection for r in result.records] == selections[1:]


def test_no_budget(workflow, monkeypatch):
    monkeypatch.setenv("MAX_SEARCH_COST_USD", "0")
    run, calls = workflow
    assert run(10).status_code == 402
    assert not calls


@pytest.mark.parametrize("failures,attempts,usable", [(1, 6, 5), (3, 7, 4), (4, 7, 3)])
def test_local_backfill(monkeypatch, failures, attempts, usable):
    monkeypatch.delenv("OHARA_PROVIDER")
    items = records(10)
    calls = []

    def analyze(p, budget):
        calls.append(p.arxiv_id)
        if len(calls) <= failures:
            raise research.models.ModelError("offline")
        return sample()

    monkeypatch.setattr(research, "analyze", analyze)
    monkeypatch.setattr(research, "synthesize", lambda *_: example(calls[failures:]))
    monkeypatch.setattr(research, "guide", lambda *_: path(calls[failures:]))
    monkeypatch.setattr(research, "compare_findings", lambda *args: args[2])
    result = research.build("rag", [r.selection for r in items], Budget())
    assert result.status == "partial" and result.issues[0].reason == "provider"
    assert len(calls) == result.selected == attempts
    assert len(result.records) == usable and bool(result.landscape) == (usable == 5)


def test_local_outage_after_success(monkeypatch):
    monkeypatch.delenv("OHARA_PROVIDER")
    items = [r.selection for r in records()]

    def offline(*_):
        raise research.models.ModelError("offline")

    monkeypatch.setattr(research, "analyze", offline)
    with pytest.raises(research.models.ModelError):
        research.build("rag", items, Budget())
    monkeypatch.setattr(research, "analyze", lambda p, b: sample() if p == items[0].paper else offline())
    assert len(research.build("rag", items, Budget()).records) == 1


def test_failed_comparison_preserves_map(monkeypatch):
    monkeypatch.delenv("OHARA_PROVIDER")
    items = [r.selection for r in records()]
    ids = [r.paper.arxiv_id for r in items]
    monkeypatch.setattr(research, "analyze", lambda *_: sample())
    monkeypatch.setattr(research, "synthesize", lambda *_: example(ids))
    monkeypatch.setattr(research, "guide", lambda *_: path(ids))

    def invalid(*_):
        raise ValueError("unsupported comparison")

    monkeypatch.setattr(research, "compare_findings", invalid)
    result = research.build("rag", items, Budget())
    assert result.status == "partial" and result.issues[0].stage == "comparison"
    assert result.landscape == example(ids) and result.reading_path == path(ids)
