import re

from pydantic import BaseModel

from backend import encoder
from backend.retrieval import Paper


# midpoint between nearby classification papers and forecasting papers, rounded down.
MIN_SCORE = 2.5


class Candidate(BaseModel):
    paper: Paper
    score: float
    reason: str


def semantic_order(topic: str, papers: list[Paper]) -> list[Candidate]:
    if not papers:
        return []
    scores = encoder.scores(topic, papers)
    ranked = sorted(zip(papers, scores, strict=True), key=lambda pair: -pair[1])
    return [Candidate(paper=p, score=s, reason=f"semantic match for {topic}") for p, s in ranked]


def shortlist(ranked: list[Candidate], *, compact=False) -> list[Candidate]:
    if not ranked:
        return []
    # raw minilm logits, not probabilities. skip weak matches even in reserved slots.
    eligible = [c for c in ranked if c.score >= MIN_SCORE]
    surveys, studies = [], []
    for c in eligible:
        if re.search(r"\b(survey|review|tutorial)\b", c.paper.title, re.I):
            surveys.append(c)
        else:
            studies.append(c)

    selected = {}
    categories = set()

    def take(pool, count, reason=None):
        for c in pool:
            if c.paper.arxiv_id in selected:
                continue
            selected[c.paper.arxiv_id] = c.model_copy(update={"reason": reason}) if reason else c
            categories.update(c.paper.categories[:1])
            count -= 1
            if count == 0:
                return

    dated = sorted(studies, key=lambda c: c.paper.published)
    early_surveys = sorted(surveys, key=lambda c: c.paper.published)
    for size in ((12,) if compact else (20, 40)):
        take(studies, 6 if compact else 14)
        take(surveys, 1, "survey or review of the topic")
        take(early_surveys, 1, "early survey or review in this collection")
        take(dated, 2, "earlier work in this collection")
        take(reversed(dated), 1, "recent work in this collection")
        other = (c for c in studies if c.paper.categories and c.paper.categories[0] not in categories)
        take(other, 1, "covers another arXiv category")
        if len(selected) < size:
            take(eligible, size - len(selected))
    return list(selected.values())
