import arxiv
import pytest
import requests
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from backend import db, main, retrieval

URL = "/api/v1/retrieval"


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    engine = create_engine(f"sqlite:///{tmp_path / 'library.db'}")
    monkeypatch.setattr(db, "engine", engine)
    command.upgrade(Config(str(db.ROOT / "alembic.ini")), "head")
    monkeypatch.setattr(retrieval, "fetch", lambda *_: pytest.fail("unexpected network call"))
    yield TestClient(main.app)
    engine.dispose()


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
    items = [paper("cs/0401001v2"), paper("cs/0401001v10"), paper("cs/0401001v1"), paper("invalid")]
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
