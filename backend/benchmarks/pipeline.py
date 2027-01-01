"""run the local research route against the three pinned arxiv pools."""

import argparse
import json
import os
from time import perf_counter
from unittest.mock import patch

from fastapi import HTTPException

from backend import db, main, models
from backend.benchmarks.compare import QUERIES, load_pool
from backend.budget import Budget


def measure(name, query, topic, live):
    budget = Budget()
    report = {"topic": name, "source": "live" if live else "fixed"}
    retrieve = main.retrieve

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
    with patch.object(main, "retrieve", timed_retrieval), patch.object(main, "Budget", return_value=budget):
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
    return {**report, **budget.stats}


def run(live=False):
    with patch.dict(os.environ, OHARA_PROVIDER="ollama"), patch.object(
        db, "cached_model", return_value=None
    ), patch.object(db, "save_model"):
        for name, (query, topic) in QUERIES.items():
            print(json.dumps(measure(name, query, topic, live)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="refresh arxiv instead of using pinned papers")
    run(parser.parse_args().live)
