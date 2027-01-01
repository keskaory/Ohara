import re
from collections import Counter

from pydantic import BaseModel

from backend import encoder
from backend.retrieval import Paper


class Candidate(BaseModel):
    paper: Paper
    score: float
    reason: str


def shortlist(topic: str, papers: list[Paper]) -> list[Candidate]:
    if not papers:
        return []
    scores = encoder.scores(topic, papers)
    ranked = sorted(zip(papers, scores, strict=True), key=lambda pair: -pair[1])
    selected = {}
    categories = Counter()

    def take(pool, count, reason):
        for paper, score in pool:
            if paper.arxiv_id in selected or score <= 0:
                continue
            selected[paper.arxiv_id] = Candidate(paper=paper, score=score, reason=reason)
            categories.update(paper.categories[:1])
            count -= 1
            if count == 0:
                break

    surveys = [(p, s) for p, s in ranked if re.search(r"\b(survey|review|tutorial)\b", p.title, re.I)]
    dated = sorted(ranked, key=lambda pair: pair[0].published)
    for size in (20, 40):
        take(ranked, 14, "high semantic match to the topic")
        take(surveys, 2, "survey or review of the topic")
        take(dated, 2, "earlier work in this collection")
        take(reversed(dated), 1, "recent work in this collection")
        other = ((p, s) for p, s in ranked if p.categories and not categories[p.categories[0]])
        take(other, 1, "covers another arXiv category")
        if len(selected) < size:
            take(ranked, size - len(selected), "high semantic match to the topic")
    return list(selected.values())
