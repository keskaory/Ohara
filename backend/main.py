import os
import re
from time import perf_counter
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from openai import OpenAIError
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from backend.budget import Budget, BudgetError
from backend.curator import Recommendation, curate, direct_picks, quick_picks
from backend import db, encoder, models, research
from backend.ranking import semantic_order, shortlist
from backend.retrieval import Result, retrieve

app = FastAPI(title="Ohara")


@app.exception_handler(models.ModelError)
async def model_error(request: Request, exc: models.ModelError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(BudgetError)
async def budget_error(request: Request, exc: BudgetError):
    return JSONResponse(status_code=402, content={"detail": str(exc)})


@app.get("/api/v1/health")
def health():
    try:
        with db.engine.connect() as connection:
            connection.exec_driver_sql("SELECT id, query, job_id FROM landscapes LIMIT 0")
            connection.exec_driver_sql("SELECT id, status, result FROM jobs LIMIT 0")
            connection.exec_driver_sql("SELECT job_id, stage, papers FROM job_events LIMIT 0")
            connection.exec_driver_sql("SELECT query, result, fetched_at FROM retrievals LIMIT 0")
            connection.exec_driver_sql("SELECT key, result FROM model_cache LIMIT 0")
            connection.exec_driver_sql("SELECT search_id, cost_nano_usd FROM api_usage LIMIT 0")
    except SQLAlchemyError as exc:
        raise HTTPException(503, "Database unavailable") from exc
    return {"status": "ok"}


class Search(BaseModel):
    query: str = Field(min_length=1, max_length=240)
    force_refresh: bool = False


@app.post("/api/v1/retrieval")
def search(request: Search) -> Result:
    return run_search(request, Budget())


def run_search(request: Search, budget: Budget) -> Result:
    query = " ".join(request.query.casefold().split())
    if not re.search(r"[^\W_]", query):
        raise HTTPException(422, "Enter a research topic.")
    try:
        return retrieve(query, request.force_refresh, budget)
    except ConnectionError as exc:
        raise HTTPException(503, "Could not reach arXiv. Try again later.") from exc
    except (OpenAIError, ValueError) as exc:
        raise HTTPException(502, "Could not plan this search. Try rephrasing it.") from exc


class Ranking(BaseModel):
    topic: str
    clarification: str | None
    failed_queries: int
    retrieval_cached: bool
    candidates: int
    shortlisted: int
    mode: Literal["local", "hybrid", "skipped"]
    status: Literal["ranked", "clarification", "no_results", "insufficient_relevance"]
    ranking_ms: int
    papers: list[Recommendation]


@app.post("/api/v1/ranking")
def rank(request: Search) -> Ranking:
    return run_ranking(request, Budget())


def run_ranking(request: Search, budget: Budget, strategy="full") -> Ranking:
    result = run_search(request, budget)
    started = perf_counter()
    try:
        ranked = semantic_order(result.topic, result.papers)
    except encoder.EncoderError as exc:
        raise HTTPException(503, "Could not load or run MiniLM.") from exc

    mode = "local" if result.papers else "skipped"
    direct = strategy in ("minilm", "balanced")
    candidates = (direct_picks(result.topic, ranked, balanced=strategy == "balanced") if direct
                  else shortlist(ranked, compact=strategy == "light"))
    if direct:
        papers = candidates
    elif candidates and models.enabled():
        try:
            select = quick_picks if strategy == "light" else curate
            papers = select(result.topic, candidates, budget)
        except (OpenAIError, ValueError) as exc:
            raise HTTPException(502, "Could not validate the paper rankings.") from exc
        mode = "hybrid"
    else:
        papers = [Recommendation(paper=c.paper, score=c.score, reason=c.reason) for c in candidates[:20]]
    status = "ranked" if papers else "insufficient_relevance"
    if not result.papers:
        status = "clarification" if result.clarification else "no_results"
    return Ranking(
        status=status,
        topic=result.topic,
        clarification=result.clarification,
        failed_queries=result.failed_queries,
        retrieval_cached=result.cached,
        candidates=len(result.papers),
        shortlisted=len(candidates),
        mode=mode,
        ranking_ms=round((perf_counter() - started) * 1000),
        papers=papers,
    )


@app.post("/api/v1/research")
def research_topic(request: Search) -> research.Research:
    if not models.enabled():
        raise HTTPException(503, "Set OPENAI_API_KEY in .env and restart Ohara to analyze papers.")
    budget = Budget()
    strategy = "full"
    if models.provider() == "ollama":
        strategy = os.getenv("OHARA_LOCAL_RANKING", "full")
        if strategy not in ("full", "light", "minilm", "balanced"):
            raise models.ModelError("Set OHARA_LOCAL_RANKING to full, light, minilm or balanced.")
    ranking = run_ranking(request, budget, strategy)
    if not ranking.papers:
        return research.Research(
            topic=ranking.topic, search_id=budget.id, status=ranking.status,
            clarification=ranking.clarification, failed_queries=ranking.failed_queries,
            estimated_cost_usd=budget.spent / 1_000_000_000,
        )
    try:
        return research.build(ranking.topic, ranking.papers, budget, ranking.failed_queries)
    except (ValueError, OpenAIError) as exc:
        raise HTTPException(502, "Could not validate any paper analyses.") from exc
