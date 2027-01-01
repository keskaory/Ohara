import json
import re
import time
from datetime import datetime
from functools import partial
from threading import Lock
from xml.etree import ElementTree

import arxiv
import requests
from pydantic import BaseModel
from sqlalchemy import text

from backend import db, models, planner
from backend.budget import Budget
from backend.planner import plan_query, searches


def validate_feed(response, **kwargs):
    if response.status_code != 200:
        return
    try:
        root = ElementTree.fromstring(response.content)
        total = int(root.findtext("{*}totalResults", "-1"))
    except (ElementTree.ParseError, ValueError) as exc:
        raise requests.RequestException("invalid arxiv feed") from exc
    entries = root.findall("{http://www.w3.org/2005/Atom}entry")
    # the arxiv parser silently drops entries without ids or dates.
    for entry in entries:
        if any(not (entry.findtext("{*}" + field) or "").strip() for field in ("id", "updated", "published")):
            raise requests.RequestException("incomplete arxiv entry")
    if root.tag != "{http://www.w3.org/2005/Atom}feed" or total < 0 or bool(total) != bool(entries):
        raise requests.RequestException("inconsistent arxiv feed")


# one shared client keeps arxiv requests three seconds apart across searches.
lock = Lock()
client = arxiv.Client(page_size=100, delay_seconds=3, num_retries=1)
# arxiv 4.1 has no public timeout option.
client._session.hooks["response"].append(validate_feed)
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


def cache_key(query: str) -> str:
    return json.dumps([planner.PLAN_VERSION, models.provider(), planner.planner_model(), query])


def fetch(query: str, order: str):
    if order == "earliest":
        return list(client.results(arxiv.Search(
            query=query, sort_by=arxiv.SortCriterion.SubmittedDate,
            sort_order=arxiv.SortOrder.Ascending, max_results=30,
        )))
    search = arxiv.Search(query=query, sort_by=arxiv.SortCriterion(order))
    return list(client.results(search))


def collect(plan: planner.Plan) -> Result:
    result = Result(topic=plan.topic, clarification=plan.clarification)
    if plan.clarification:
        return result

    selected = {}
    overflow = {}
    for expression, order, limit in searches(plan):
        try:
            with lock:
                items = fetch(expression, order)
        except (arxiv.ArxivError, requests.RequestException, ValueError):
            result.failed_queries += 1
            continue

        papers = [p for item in items if (p := normalize(item))]
        if len(papers) != len(items):
            result.failed_queries += 1
        for paper in papers:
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
    if result.failed_queries and not result.papers:
        raise ConnectionError("arxiv unavailable")
    return result


def cached_result(key: str) -> Result | None:
    with db.engine.connect() as conn:
        saved = conn.scalar(
            text("SELECT result FROM retrievals WHERE query=:key AND fetched_at > :cutoff"),
            {"key": key, "cutoff": int(time.time()) - 86400},
        )
    if saved:
        return Result.model_validate_json(saved).model_copy(update={"cached": True})


def retrieve(query: str, refresh: bool = False, budget: Budget | None = None) -> Result:
    key = cache_key(query)
    if not refresh and (saved := cached_result(key)):
        return saved
    with db.key_lock(key):
        if not refresh and (saved := cached_result(key)):
            return saved
        result = collect(plan_query(query, budget))
        if not result.failed_queries and not result.clarification:
            with db.engine.begin() as conn:
                conn.execute(
                    text("INSERT OR REPLACE INTO retrievals (query, result, fetched_at) VALUES (:q, :r, :t)"),
                    {"q": key, "r": result.model_dump_json(), "t": int(time.time())},
                )
        return result
