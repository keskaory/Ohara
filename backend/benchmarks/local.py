"""compare installed models on the same reference rag abstracts, without paid calls."""

import os
from time import perf_counter
from unittest.mock import patch

import arxiv

from backend import db
from backend.analysis import Analysis, Claim, LearningNotes, analyze
from backend.benchmarks.compare import load_pool
from backend.budget import Budget
from backend.curator import Recommendation
from backend.landscape import Record, synthesize
from backend.models import ModelError

IDS = ("2005.11401", "2210.02928", "2305.06983", "2309.15217", "2312.10997")


def fixture(paper):
    # hold synthesis inputs fixed so extraction errors don't change the comparison.
    sentence = paper.abstract.split(". ", 1)[0] + "."
    return Record(
        selection=Recommendation(paper=paper, score=0, reason="benchmark"),
        analysis=Analysis(
            claims=[Claim(kind="method" if paper.arxiv_id == IDS[3] else "problem",
                          summary=sentence, quote=sentence)],
            interpretation=LearningNotes(difficulty="beginner", prerequisites=[], concepts=[],
                                         why_read="benchmark"),
        ),
    )


def compare():
    pool = load_pool("rag", "rag", "retrieval-augmented generation", arxiv.Client())
    papers = {p.arxiv_id: p for p in pool.papers}
    records = [fixture(papers[key]) for key in IDS]
    for model in ("qwen3:8b", "gemma3:4b"):
        for stage, task in [
            ("analyst", lambda: analyze(papers[IDS[0]], Budget())),
            ("synthesis", lambda: synthesize("retrieval-augmented generation", records, Budget())),
        ]:
            os.environ[f"OHARA_OLLAMA_{stage.upper()}_MODEL"] = model
            start = perf_counter()
            try:
                output = task().model_dump_json()
            except (ValueError, ModelError) as exc:
                output = f"failed: {exc}"
            print(model, stage, round(perf_counter() - start, 2), output, flush=True)


def run():
    with patch.dict(os.environ, OHARA_PROVIDER="ollama"), patch.object(
        db, "cached_model", return_value=None
    ), patch.object(db, "save_model"):
        compare()


if __name__ == "__main__":
    run()
