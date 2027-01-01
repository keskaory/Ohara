import re

from fastapi import FastAPI, HTTPException
from openai import OpenAIError
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from backend.db import engine
from backend.retrieval import Result, retrieve

app = FastAPI(title="Ohara")


@app.get("/api/v1/health")
def health():
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT id FROM landscapes LIMIT 1")
    except SQLAlchemyError as exc:
        raise HTTPException(503, "Database unavailable") from exc
    return {"status": "ok"}


class Search(BaseModel):
    query: str = Field(min_length=1, max_length=240)
    force_refresh: bool = False


@app.post("/api/v1/retrieval")
def search(request: Search) -> Result:
    query = " ".join(request.query.casefold().split())
    if not re.search(r"[^\W_]", query):
        raise HTTPException(422, "Enter a research topic.")
    try:
        return retrieve(query, request.force_refresh)
    except ConnectionError as exc:
        raise HTTPException(503, "Could not reach arXiv. Try again later.") from exc
    except (OpenAIError, ValueError) as exc:
        raise HTTPException(502, "Could not plan this search. Try rephrasing it.") from exc
