from concurrent.futures import ThreadPoolExecutor
from threading import Event

import arxiv
import pytest
import requests
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend import db, main, retrieval

URL = "/api/v1/retrieval"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(retrieval.client, "delay_seconds", 0)
    monkeypatch.setattr(retrieval.client._session, "send", lambda *a, **kw: pytest.fail("network call"))
    return TestClient(main.app)


def paper(key):
    return arxiv.Result(
        entry_id=f"http://arxiv.org/abs/{key}",
        title="a   title",
        summary="first\nline",
        authors=[arxiv.Result.Author("A. Author")],
        categories=["cs.CL"],
    )


def test_validation(api):
    for query in ["  ", "!!!", "a" * 241]:
        assert api.post(URL, json={"query": query}).status_code == 422
    assert api.post(URL, json={"query": "IR"}).json()["clarification"]


def test_versions_cache_and_expiry(api, monkeypatch):
    items = [paper("cs/0401001v2"), paper("cs/0401001v10"), paper("cs/0401001v1")]
    monkeypatch.setattr(retrieval, "fetch", lambda *_: items)
    response = api.post(URL, json={"query": " RAG "}).json()
    p, = response["papers"]
    assert p["arxiv_id"] == "cs/0401001" and p["version"] == 10
    assert p["abstract"] == "first line" and p["authors"] == ["A. Author"]
    assert p["pdf_url"] == "https://arxiv.org/pdf/cs/0401001v10"
    items.clear()
    assert api.post(URL, json={"query": "rag"}).json()["cached"]
    with db.engine.begin() as conn:
        conn.execute(text("UPDATE retrievals SET fetched_at=0"))
    assert api.post(URL, json={"query": "rag"}).json()["papers"] == []


def test_failed_refresh_preserves_cache(api, monkeypatch):
    def fetch(_, order):
        if order == "earliest":
            raise requests.Timeout()
        return [paper("2005.11401v1")]

    monkeypatch.setattr(retrieval, "fetch", lambda *_: [paper("2005.11401v3")])
    api.post(URL, json={"query": "rag"})
    monkeypatch.setattr(retrieval, "fetch", fetch)
    refresh = {"query": "rag", "force_refresh": True}
    assert api.post(URL, json=refresh).json()["failed_queries"] == 1
    monkeypatch.setattr(retrieval, "fetch", lambda *_: fetch("", "earliest"))
    assert api.post(URL, json=refresh).status_code == 503
    assert api.post(URL, json={"query": "rag"}).json()["papers"][0]["version"] == 3


def test_candidate_mix(api, monkeypatch):
    calls = []

    def fetch(query, order):
        calls.append(order)
        return [paper(f"2501.{len(calls)}{i:04}v1") for i in range(100)]

    monkeypatch.setattr(retrieval, "fetch", fetch)
    papers = api.post(URL, json={"query": "rag"}).json()["papers"]
    assert len(set(p["arxiv_id"] for p in papers)) == 150
    assert calls == ["relevance", "relevance", "earliest", "submittedDate", "relevance"]
    assert {p["arxiv_id"][5] for p in papers} == set("12345")


@pytest.mark.parametrize("body", [b"<html>maintenance</html>", b"<feed", b"<feed/>",
    b'<feed xmlns="http://www.w3.org/2005/Atom"><totalResults>1</totalResults><entry/></feed>'])
def test_bad_feed_preserves_complete_cache(api, monkeypatch, body):
    with monkeypatch.context() as patch:
        patch.setattr(retrieval, "fetch", lambda *_: [paper("2005.11401v1")])
        api.post(URL, json={"query": "rag"})

    def respond(*args, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response._content = body
        return response

    session = retrieval.client._session
    monkeypatch.delattr(session, "send")
    monkeypatch.setattr(session.get_adapter("https://"), "send", respond)
    assert api.post(URL, json={"query": "rag", "force_refresh": True}).status_code == 503
    assert len(api.post(URL, json={"query": "rag"}).json()["papers"]) == 1


def test_planner_cache_identity(api, monkeypatch):
    monkeypatch.setattr(retrieval, "fetch", lambda *_: [paper("2005.11401v1")])
    monkeypatch.setattr(retrieval, "plan_query", lambda q, budget: retrieval.planner.Plan(
        topic=q, alternatives=[], clarification=None
    ))
    assert not retrieval.retrieve("rag").cached
    assert retrieval.retrieve("rag").cached
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    assert not retrieval.retrieve("rag").cached
    monkeypatch.setenv("OHARA_PLANNER_MODEL", "another")
    assert not retrieval.retrieve("rag").cached
    monkeypatch.setattr(retrieval.planner, "PLAN_VERSION", 99)
    assert not retrieval.retrieve("rag").cached


def test_cached_read_during_search(api, monkeypatch):
    started, release = Event(), Event()

    def wait_for_fetch(*args):
        started.set()
        assert release.wait(5)
        return []

    monkeypatch.setattr(retrieval, "fetch", lambda *_: [paper("2005.11401v1")])
    retrieval.retrieve("rag")
    monkeypatch.setattr(retrieval, "fetch", wait_for_fetch)
    with ThreadPoolExecutor(3) as pool:
        first = pool.submit(retrieval.retrieve, "gnn")
        assert started.wait(2)
        second = pool.submit(retrieval.retrieve, "gnn")
        try:
            assert pool.submit(retrieval.retrieve, "rag").result(timeout=2).cached
        finally:
            release.set()
        assert not first.result().cached and second.result().cached


def test_mixed_refresh_keeps_previous_cache(api, monkeypatch):
    items = [paper("2005.11401v3")]
    monkeypatch.setattr(retrieval, "fetch", lambda *_: items)
    retrieval.retrieve("rag")
    items[:] = [paper("2005.11401v1"), paper("invalid")]
    refreshed = retrieval.retrieve("rag", refresh=True)
    assert refreshed.failed_queries == 5 and refreshed.papers[0].version == 1
    assert retrieval.retrieve("rag").papers[0].version == 3


def test_bad_date_is_a_retrieval_failure(api, monkeypatch):
    monkeypatch.setattr(retrieval, "fetch", lambda *_: retrieval.datetime.fromisoformat("bad-date"))
    response = api.post(URL, json={"query": "rag"})
    assert response.status_code == 503 and "arxiv" in response.json()["detail"].lower()
