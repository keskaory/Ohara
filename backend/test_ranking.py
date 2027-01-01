from datetime import datetime, timedelta

from backend import ranking
from backend.retrieval import Paper


def papers(count):
    start = datetime(2020, 1, 1)
    return [
        Paper(
            arxiv_id=f"2001.{i:05}",
            version=1,
            title=f"paper {i}",
            abstract="abstract",
            authors=["author"],
            categories=["cs.CL"],
            published=start + timedelta(days=i),
            updated=start + timedelta(days=i),
            url=f"https://arxiv.org/abs/2001.{i:05}",
            pdf_url=f"https://arxiv.org/pdf/2001.{i:05}",
        )
        for i in range(count)
    ]


def test_shortlist(monkeypatch):
    pool = papers(100)
    pool[75].title = "a survey of retrieval"
    pool[76].categories = ["cs.IR"]
    scores = [8 - abs(i - 49) / 20 for i in range(99)] + [1]
    monkeypatch.setattr(ranking.encoder, "scores", lambda *_: scores)
    ranked = ranking.shortlist(ranking.semantic_order("retrieval", pool))
    assert len(ranked) == len({p.paper.arxiv_id for p in ranked}) == 40
    assert ranked[0].paper == pool[49]
    top = [candidate.paper for candidate in ranked[:20]]
    assert all(pool[i] in top for i in [0, 75, 76, 98])
    assert pool[99] not in top


def test_small_pool(monkeypatch):
    assert ranking.shortlist([]) == []
    monkeypatch.setattr(ranking.encoder, "scores", lambda *_: [-4, 2])
    assert [c.score for c in ranking.shortlist(ranking.semantic_order("rag", papers(2)))] == [2]
