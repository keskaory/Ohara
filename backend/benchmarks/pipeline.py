"""run the local research route against the three pinned arxiv pools."""

import argparse
import csv
import json
import os
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from fastapi import HTTPException

from backend import db, main, models
from backend.benchmarks.compare import HERE, QUERIES, load_pool
from backend.budget import Budget


def measure(name, query, topic, live, output=None):
    budget = Budget()
    report = {"topic": name, "source": "live" if live else "fixed"}
    retrieve = main.retrieve
    rank = main.run_ranking

    def timed_rank(request, tracker, strategy, report_progress):
        report["ranking"] = strategy
        ranking = rank(request, tracker, strategy, report_progress)
        report["ranking_s"] = ranking.ranking_ms / 1000
        return ranking

    def timed_retrieval(q, refresh, tracker):
        start = perf_counter()
        try:
            pool = retrieve(q, refresh, tracker) if live else load_pool(name, q, topic)
            report["papers"] = len(pool.papers)
            report["failed_queries"] = pool.failed_queries
            return pool
        finally:
            report["pool_s"] = round(perf_counter() - start, 2)

    start = perf_counter()
    result = None
    with (patch.object(main, "retrieve", timed_retrieval), patch.object(main, "run_ranking", timed_rank),
          patch.object(main, "Budget", return_value=budget)):
        try:
            result = main.research_topic(main.Search(query=query, force_refresh=live))
            report.update(status=result.status, analyzed=len(result.records),
                          clusters=len(result.landscape.clusters) if result.landscape else 0,
                          steps=len(result.reading_path.steps) if result.reading_path else 0,
                          issues=[i.model_dump() for i in result.issues])
        except (HTTPException, models.ModelError) as exc:
            report.update(status="failed", error=str(exc))
    report["total_s"] = round(perf_counter() - start, 2)
    report["model_load_s"] = round(budget.stats.pop("load_ns", 0) / 1e9, 2)
    report["validation_failures"] = budget.validation_errors.total()
    report["errors"] = budget.validation_errors
    report["retries"] = budget.stats["retries"]
    if result is not None:
        ids = [r.selection.paper.arxiv_id for r in result.records]
        with (HERE / "reference.csv").open() as file:
            refs = {r["arxiv_id"] for r in csv.DictReader(file) if r["topic"] == name}
        claims = [c for row in result.records for c in row.analysis.claims]
        report.update(ids=ids, references=len(refs.intersection(ids)), claims=len(claims),
                      verbatim_summaries=sum(c.summary == c.quote for c in claims))
        if result.landscape:
            report["group_sizes"] = [len(c.paper_ids) for c in result.landscape.clusters]
        if output:
            output.mkdir(parents=True, exist_ok=True)
            (output / f"{name}.json").write_text(result.model_dump_json(), encoding="utf-8")
    return {**report, **budget.stats}


def run(live=False, output=None, ranking="full"):
    with patch.dict(os.environ, OHARA_PROVIDER="ollama", OHARA_LOCAL_RANKING=ranking), patch.object(
        db, "cached_model", return_value=None
    ), patch.object(db, "save_model"):
        for name, (query, topic) in QUERIES.items():
            report = measure(name, query, topic, live, output)
            print(json.dumps(report), flush=True)
            if output:
                output.mkdir(parents=True, exist_ok=True)
                (output / f"{name}.metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="refresh arxiv instead of using pinned papers")
    parser.add_argument("--output", type=Path, help="save research responses for evidence review")
    parser.add_argument("--ranking", choices=["full", "light", "minilm", "balanced"], default="full")
    args = parser.parse_args()
    run(args.live, args.output, args.ranking)
