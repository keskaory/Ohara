import re
import time
from datetime import datetime
from functools import partial
from threading import Lock

import arxiv
import requests
from pydantic import BaseModel
from sqlalchemy import text

from backend import db
from backend.planner import plan_query, searches

# one shared client keeps arxiv requests three seconds apart across searches.
lock = Lock()
client = arxiv.Client(page_size=100, delay_seconds=3, num_retries=1)
# arxiv 4.1 has no public timeout option.
client._session.get = partial(client._session.get, timeout=20)


class Paper(BaseModel):
    arxiv_id: str
    version: int
    title: str
    authors: list[str]
    abstract: str
    categories: list[str]
    published: datetime
    updated: datetime
    url: str
    pdf_url: str


class Result(BaseModel):
    topic: str
    clarification: str | None = None
    cached: bool = False
    failed_queries: int = 0
    papers: list[Paper] = []


def normalize(item: arxiv.Result) -> Paper | None:
    match = re.fullmatch(r"(\d{4}\.\d{4,5}|[a-zA-Z.-]+/\d{7})(?:v(\d+))?", item.get_short_id())
    if not match or not item.summary.strip() or not item.title.strip():
        return None
    paper_id, version = match.groups()
    return Paper(
        arxiv_id=paper_id,
        version=int(version or 1),
        title=" ".join(item.title.split()),
        authors=[author.name for author in item.authors],
        abstract=" ".join(item.summary.split()),
        categories=item.categories,
        published=item.published,
        updated=item.updated,
        url=f"https://arxiv.org/abs/{match[0]}",
        pdf_url=f"https://arxiv.org/pdf/{match[0]}",
    )


def fetch(query: str, order: str):
    if order == "earliest":
        return list(client.results(arxiv.Search(
            query=query, sort_by=arxiv.SortCriterion.SubmittedDate,
            sort_order=arxiv.SortOrder.Ascending, max_results=30,
        )))
    search = arxiv.Search(query=query, sort_by=arxiv.SortCriterion(order))
    return list(client.results(search))


def retrieve(query: str, refresh: bool = False) -> Result:
    with lock:
        if not refresh:
            with db.engine.connect() as conn:
                saved = conn.scalar(
                    text("SELECT result FROM retrievals WHERE query=:query AND fetched_at > :cutoff"),
                    {"query": query, "cutoff": int(time.time()) - 86400},
                )
            if saved:
                return Result.model_validate_json(saved).model_copy(update={"cached": True})

        plan = plan_query(query)
        result = Result(topic=plan.topic, clarification=plan.clarification)
        if plan.clarification:
            return result

        selected = {}
        overflow = {}
        for expression, order, limit in searches(plan):
            try:
                items = fetch(expression, order)
            except (arxiv.ArxivError, requests.RequestException):
                result.failed_queries += 1
                continue

            for item in items:
                paper = normalize(item)
                if not paper:
                    continue
                key = paper.arxiv_id
                previous = selected.get(key) or overflow.get(key)
                if previous and previous.version > paper.version:
                    paper = previous
                if key in selected:
                    selected[key] = paper
                elif limit:
                    selected[key] = paper
                    overflow.pop(key, None)
                    limit -= 1
                else:
                    overflow[key] = paper

        result.papers = list(selected.values()) + list(overflow.values())[:150 - len(selected)]
        if result.failed_queries:
            if not result.papers:
                raise ConnectionError("arxiv unavailable")
            return result

        with db.engine.begin() as conn:
            conn.execute(
                text("INSERT OR REPLACE INTO retrievals (query, result, fetched_at) VALUES (:q, :r, :t)"),
                {"q": query, "r": result.model_dump_json(), "t": int(time.time())},
            )
        return result
