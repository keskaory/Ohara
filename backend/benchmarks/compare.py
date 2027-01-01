import argparse
import csv
from pathlib import Path
from time import perf_counter

import arxiv

from backend import db
from backend.curator import curate
from backend.ranking import semantic_order, shortlist
from backend.retrieval import Result, cache_key, normalize

HERE = Path(__file__).parent
QUERIES = {
    "rag": ("rag", "retrieval-augmented generation"),
    "gnn": ("gnn", "graph neural networks"),
    "diffusion-policy": ("diffusion policy learning", "diffusion policy"),
}


def load_pool(name, query, topic, client):
    ids = (HERE / f"{name}.txt").read_text().splitlines()
    with db.engine.connect() as connection:
        row = connection.exec_driver_sql(
            "SELECT result FROM retrievals WHERE query IN (?, ?) ORDER BY fetched_at DESC", (cache_key(query), query)
        ).scalar()
    if row:
        cached = Result.model_validate_json(row)
        if ids == [p.url.split("/abs/")[1] for p in cached.papers]:
            return Result(topic=topic, papers=cached.papers)

    papers = {}
    for start in range(0, len(ids), 50):
        for item in client.results(arxiv.Search(id_list=ids[start:start + 50])):
            papers[item.get_short_id()] = normalize(item)
    missing = [key for key in ids if not papers.get(key)]
    if missing:
        raise SystemExit(f"missing versions for {name}: {missing}")
    return Result(topic=topic, papers=[papers[key] for key in ids])


def compare(name, result, llm):
    with (HERE / "reference.csv").open() as file:
        refs = {r["arxiv_id"] for r in csv.DictReader(file) if r["topic"] == name}

    def report(method, papers):
        hits = sum(p.arxiv_id in refs for p in papers[:20])
        print(f"{name} {method}: {hits}/{len(refs)} references in first {min(20, len(papers))}")

    report("retrieval", result.papers)
    start = perf_counter()
    ranked = semantic_order(result.topic, result.papers)
    candidates = shortlist(ranked)
    print(f"local ranking: {perf_counter() - start:.2f}s")
    report("minilm", [c.paper for c in ranked])
    report("diversified", [c.paper for c in candidates])
    if llm:
        by_id = {c.paper.arxiv_id: c for c in ranked}
        original = [by_id[p.arxiv_id] for p in result.papers[:40]]
        for label, pool in [("llm", original), ("hybrid", candidates)]:
            report(label, [c.paper for c in curate(result.topic, pool)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", action="store_true", help="also run the configured curator (paid with openai)")
    args = parser.parse_args()
    client = arxiv.Client()
    for name, (query, topic) in QUERIES.items():
        compare(name, load_pool(name, query, topic, client), args.llm)
