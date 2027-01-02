import asyncio
import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from functools import partial
from time import perf_counter
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from openai import OpenAIError
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from backend.budget import Budget, BudgetError
from backend.curator import Recommendation, curate, direct_picks, quick_picks
from backend import db, encoder, jobs, models, research
from backend.ranking import semantic_order, shortlist
from backend.retrieval import Result, retrieve


@asynccontextmanager
async def lifespan(app):
    jobs.interrupt_unfinished()
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="research") as worker:
        app.state.worker = worker
        yield


app = FastAPI(title="Ohara", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_methods=["GET", "POST"], allow_headers=["Last-Event-ID"],
)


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


def normalize_query(query):
    query = " ".join(query.casefold().split())
    if not re.search(r"[^\W_]", query):
        raise HTTPException(422, "Enter a research topic.")
    return query


def run_search(request: Search, budget: Budget) -> Result:
    query = normalize_query(request.query)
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


def run_ranking(request: Search, budget: Budget, strategy="full", report=research.no_progress) -> Ranking:
    report("retrieval", "running")
    result = run_search(request, budget)
    report("retrieval", "completed", len(result.papers))
    if result.papers:
        report("ranking", "running")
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
    else:
        report("ranking", "completed", len(papers))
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
    return run_research(request, Budget())


def run_research(request, budget, report=research.no_progress):
    if not models.enabled():
        raise HTTPException(503, "Set OPENAI_API_KEY in .env and restart Ohara to analyze papers.")
    strategy = "full"
    if models.provider() == "ollama":
        strategy = os.getenv("OHARA_LOCAL_RANKING", "full")
        if strategy not in ("full", "light", "minilm", "balanced"):
            raise models.ModelError("Set OHARA_LOCAL_RANKING to full, light, minilm or balanced.")
    ranking = run_ranking(request, budget, strategy, report)
    if not ranking.papers:
        return research.Research(
            topic=ranking.topic, search_id=budget.id, status=ranking.status,
            clarification=ranking.clarification, failed_queries=ranking.failed_queries,
            estimated_cost_usd=budget.spent / 1_000_000_000,
        )
    try:
        return research.build(ranking.topic, ranking.papers, budget, ranking.failed_queries, report)
    except (ValueError, OpenAIError) as exc:
        raise HTTPException(502, "Could not validate any paper analyses.") from exc


def process_job(job_id, request):
    try:
        jobs.start(job_id)
        result = run_research(request, Budget(job_id), partial(jobs.progress, job_id))
        jobs.finish(job_id, result)
    except HTTPException as exc:
        jobs.fail(job_id, exc.detail)
    except (BudgetError, models.ModelError) as exc:
        jobs.fail(job_id, str(exc))
    except Exception:
        logging.exception("research job %s failed", job_id)
        jobs.fail(job_id, "Search failed. Check the API logs.")


@app.post("/api/v1/jobs", status_code=202)
def submit_job(request: Search):
    query = normalize_query(request.query)
    job_id, created = jobs.enqueue(query, request.force_refresh)
    if created:
        app.state.worker.submit(process_job, job_id, request)
    return {"id": job_id, "created": created}


@app.get("/api/v1/jobs")
def recent_jobs():
    with db.engine.connect() as conn:
        return conn.exec_driver_sql(
            "SELECT id, query, status, error, created_at FROM jobs ORDER BY rowid DESC LIMIT 50"
        ).mappings().all()


@app.get("/api/v1/jobs/{job_id}")
def job_status(job_id: str):
    with db.engine.connect() as conn:
        row = conn.exec_driver_sql(
            "SELECT id, query, force_refresh, status, error, created_at FROM jobs WHERE id=?", (job_id,)
        ).mappings().first()
    if not row:
        raise HTTPException(404, "Unknown job.")
    return {**row, "events": jobs.events(job_id)}


@app.get("/api/v1/jobs/{job_id}/events", response_class=StreamingResponse)
def job_events(job_id: str, last_event_id: int = Header(0, ge=0)):
    history = jobs.events(job_id)
    if not history:
        raise HTTPException(404, "Unknown job.")
    if last_event_id > history[-1].id:
        raise HTTPException(400, "Event cursor is ahead of the job.")
    if last_event_id == history[-1].id and history[-1].status in ("finished", "failed"):
        return Response(status_code=204)

    async def stream():
        rows = [row for row in history if row.id > last_event_id]
        cursor = last_event_id
        idle = 0
        while True:
            for row in rows:
                cursor = row.id
                yield f"id: {cursor}\ndata: {json.dumps(dict(row))}\n\n"
                if row.status in ("finished", "failed"):
                    return
            idle = 0 if rows else idle + 1
            if idle == 30:
                yield ": keep-alive\n\n"
                idle = 0
            await asyncio.sleep(0.5)
            rows = await asyncio.to_thread(jobs.events, job_id, cursor)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/v1/jobs/{job_id}/result", response_model=research.Research)
def job_result(job_id: str):
    with db.engine.connect() as conn:
        row = conn.exec_driver_sql("SELECT result FROM jobs WHERE id=?", (job_id,)).first()
    if not row:
        raise HTTPException(404, "Unknown job.")
    if not row.result:
        raise HTTPException(409, "No result available for this job.")
    return Response(row.result, media_type="application/json")


@app.get("/api/v1/landscapes")
def library():
    with db.engine.connect() as conn:
        return conn.exec_driver_sql(
            "SELECT l.id, l.topic, l.query, l.job_id, j.created_at AS searched_at "
            "FROM landscapes l JOIN jobs j ON j.id=l.job_id ORDER BY j.rowid DESC"
        ).mappings().all()


@app.get("/api/v1/landscapes/{landscape_id}", response_model=research.Research)
def saved_map(landscape_id: str):
    with db.engine.connect() as conn:
        result = conn.exec_driver_sql(
            "SELECT j.result FROM jobs j JOIN landscapes l ON l.job_id=j.id WHERE l.id=?",
            (landscape_id,),
        ).scalar()
    if result is None:
        raise HTTPException(404, "Unknown landscape.")
    return Response(result, media_type="application/json")
