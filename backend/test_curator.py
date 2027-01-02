from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend import budget, curator, main, ranking
from backend.retrieval import Result
from backend.test_ranking import papers


@pytest.fixture
def api(monkeypatch):
    pool = papers(45)
    monkeypatch.setattr(main, "retrieve", lambda *_: Result(topic="rag", papers=pool))
    monkeypatch.setattr(ranking.encoder, "scores", lambda *_: [8] * len(pool))
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    client = MagicMock()
    monkeypatch.setattr(budget, "OpenAI", lambda **kwargs: client)
    parse = client.__enter__.return_value.responses.parse
    reviews = [
        curator.Review(
            arxiv_id=c.paper.arxiv_id,
            relevance=90,
            contribution=70,
            distinctiveness=60,
            educational_value=80,
            emerging_coverage=50,
            role="method",
            reason="explains the approach",
        )
        for c in ranking.shortlist(ranking.semantic_order("rag", pool))
    ]
    parse.return_value.status = "completed"
    parse.return_value.usage = None
    parse.return_value.output_parsed = curator.Reviews(reviews=reviews)
    return TestClient(main.app), reviews, parse


def test_hybrid(api):
    client, reviews, parse = api
    reviews[0].relevance = 59
    reviews[-1].role = "survey"
    reviews[-1].relevance = 65
    result = client.post("/api/v1/ranking", json={"query": "rag"}).json()
    assert result["mode"] == "hybrid"
    assert result["shortlisted"] == 40 and len(result["papers"]) == 20
    assert result["papers"][0]["curator_score"] == 75
    assert result["papers"][-1]["role"] == "survey"
    assert reviews[0].arxiv_id not in [p["paper"]["arxiv_id"] for p in result["papers"]]
    assert parse.call_args.kwargs["store"] is False


@pytest.mark.parametrize("bad_id", ["invented", "2001.00001"])
def test_invalid_review_ids(api, bad_id):
    client, reviews, _ = api
    reviews[0].arxiv_id = bad_id
    assert client.post("/api/v1/ranking", json={"query": "rag"}).status_code == 502


def test_no_key(api, monkeypatch):
    client, _, parse = api
    monkeypatch.delenv("OPENAI_API_KEY")
    result = client.post("/api/v1/ranking", json={"query": "rag"}).json()
    assert result["mode"] == "local" and len(result["papers"]) == 20
    parse.assert_not_called()


def test_clarification(api, monkeypatch):
    client, _, parse = api
    monkeypatch.setattr(main, "retrieve", lambda *_: Result(topic="ir", clarification="which field?"))
    result = client.post("/api/v1/ranking", json={"query": "ir"}).json()
    assert result["mode"] == "skipped" and result["clarification"]
    parse.assert_not_called()


def test_broken_model(monkeypatch):
    from onnxruntime.capi.onnxruntime_pybind11_state import InvalidProtobuf

    client = TestClient(main.app)
    monkeypatch.setattr(main, "retrieve", lambda *_: Result(topic="rag", papers=papers(1)))
    monkeypatch.setattr(ranking.encoder, "load", MagicMock(side_effect=InvalidProtobuf("bad weights")))
    assert client.post("/api/v1/ranking", json={"query": "rag"}).status_code == 503


def test_weak_matches_skip_paid_review(api, monkeypatch):
    client, _, parse = api
    monkeypatch.setattr(ranking.encoder, "scores", lambda _, pool: [-1] * len(pool))
    body = client.post("/api/v1/ranking", json={"query": "rag"}).json()
    assert body["status"] == "insufficient_relevance" and not body["papers"]
    parse.assert_not_called()
    monkeypatch.setattr(main, "retrieve", lambda *_: Result(topic="empty"))
    assert client.post("/api/v1/ranking", json={"query": "empty"}).json()["status"] == "no_results"


@pytest.mark.parametrize("failure", ["missing", "incomplete", "empty"])
def test_unusable_reviews_never_cached(api, failure):
    client, _, parse = api
    if failure == "missing":
        parse.return_value.output_parsed.reviews.pop()
    elif failure == "incomplete":
        parse.return_value.status = "incomplete"
    else:
        parse.return_value.output_parsed = None
    for _ in range(2):
        assert client.post("/api/v1/ranking", json={"query": "rag"}).status_code == 502
    assert parse.call_count == 6


def test_paid_cache_and_budget(api, monkeypatch):
    client, _, parse = api
    url = "/api/v1/ranking"
    query = {"query": "rag"}
    assert client.post(url, json=query).status_code == 200
    monkeypatch.setenv("MAX_SEARCH_COST_USD", "0")
    assert client.post(url, json=query).status_code == 200
    pool = papers(45)
    pool[0].version = 2
    monkeypatch.setattr(main, "retrieve", lambda *_: Result(topic="rag", papers=pool))
    assert client.post(url, json=query).status_code == 402
    assert parse.call_count == 1


def test_repair_curator_ids(api):
    client, reviews, parse = api
    good = parse.return_value
    bad = MagicMock(status="completed", usage=None, output_parsed=curator.Reviews(reviews=reviews[:-1]))
    parse.side_effect = [bad, good]
    assert client.post("/api/v1/ranking", json={"query": "rag"}).status_code == 200
    assert parse.call_count == 2
    assert "missing" in parse.call_args.kwargs["instructions"]


@pytest.mark.parametrize("position", [1, 5])
def test_duplicate_abstract_across_batches(monkeypatch, position):
    monkeypatch.delenv("OHARA_PROVIDER")
    pool = papers(7)
    pool[0].abstract = "we study how retrieval models use evidence to answer questions " * 2 + "across five datasets"
    pool[position].abstract = pool[0].abstract.upper() + " today."
    candidates = [ranking.Candidate(paper=p, score=9, reason="match") for p in pool]

    def review(_, batch, budget):
        return [curator.Review(arxiv_id=c.paper.arxiv_id, relevance=99 if c.paper == pool[0] else 80,
                               contribution=70, distinctiveness=80, educational_value=80,
                               emerging_coverage=70, role="method", reason="match") for c in batch]

    monkeypatch.setattr(curator, "review_batch", review)
    picks = curator.curate("rag", candidates)
    assert [p.paper for p in picks] == [p for p in pool if p != pool[position]]


def test_balanced_picks_reserve_early_work_and_overview():
    pool = papers(14)
    pool[0].title = "survey of unrelated work"
    pool[1].title = "earlier work on image retrieval"
    pool[2].title = "an overview of image retrieval"
    pool[3].title = "image retrieval: an embedding approach"
    pool[4].title = "benchmarking image retrieval"
    pool[5].title = "image retrieval: a taxonomy"
    ranked = [ranking.Candidate(paper=p, score=score, reason="match") for p, score in
              zip(pool, [3, 7, 7, 7, 7] + [10] * 9)]
    ranked.sort(key=lambda c: -c.score)
    picks = curator.direct_picks("image retrieval", ranked, balanced=True)
    assert [p.paper for p in picks] == [pool[i] for i in (2, 1, 3, 4, 6, 5, 7)]
    assert picks[0].role == "survey" and picks[3].role == "evaluation"


@pytest.mark.parametrize("balanced", [True, False])
def test_direct_picks_skip_weak_and_repeated_abstracts(balanced):
    pool = papers(4)
    pool[0].abstract = pool[1].abstract = " ".join(str(i) for i in range(20))
    ranked = [ranking.Candidate(paper=p, score=score, reason="match")
              for p, score in zip(pool, [9, 8, 5, 2])]
    assert [p.paper for p in curator.direct_picks("topic", ranked, balanced=balanced)] == [pool[0], pool[2]]
    assert not curator.direct_picks("topic", [], balanced=balanced)


def test_reserved_slots_keep_topic_qualifiers():
    pool = papers(4)
    pool[0].title = "review of large models"
    pool[1].title = "scaling large models"
    pool[2].title = "survey of small models"
    pool[3].title = "training small models"
    ranked = [ranking.Candidate(paper=p, score=7, reason="match") for p in pool]
    picks = curator.direct_picks("small models", ranked, balanced=True)
    assert [p.paper for p in picks[:2]] == pool[2:]
    assert curator.title_terms("diffusion policies") == curator.title_terms("diffusion policy")
