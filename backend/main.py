from fastapi import FastAPI, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from backend.db import engine

app = FastAPI(title="Ohara")


@app.get("/api/v1/health")
def health():
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT id FROM landscapes LIMIT 1")
    except SQLAlchemyError as exc:
        raise HTTPException(503, "Database unavailable") from exc
    return {"status": "ok"}
