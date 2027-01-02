from uuid import uuid4

from backend import db
from backend.research import Research


def event(conn, job_id, stage, status, papers=None):
    conn.exec_driver_sql(
        "INSERT INTO job_events (job_id, stage, status, papers) VALUES (?, ?, ?, ?)",
        (job_id, stage, status, papers),
    )


def enqueue(query, refresh):
    job_id = uuid4().hex
    with db.engine.begin() as conn:
        inserted = conn.exec_driver_sql(
            "INSERT INTO jobs (id, query, force_refresh, status) VALUES (?, ?, ?, 'queued') "
            "ON CONFLICT DO NOTHING", (job_id, query, refresh),
        ).rowcount
        if not inserted:
            active = conn.exec_driver_sql(
                "SELECT id, force_refresh FROM jobs WHERE query=? AND status IN ('queued','running')", (query,)
            ).one()
            if refresh and not active.force_refresh:
                raise ValueError("A search is already running. Refresh once it finishes.")
            return active.id, False
        event(conn, job_id, "job", "queued")
    return job_id, True


def start(job_id):
    with db.engine.begin() as conn:
        conn.exec_driver_sql("UPDATE jobs SET status='running' WHERE id=?", (job_id,))
        event(conn, job_id, "job", "running")


def progress(job_id, stage, status, papers=None):
    with db.engine.begin() as conn:
        event(conn, job_id, stage, status, papers)


def finish(job_id, result: Research):
    with db.engine.begin() as conn:
        conn.exec_driver_sql("UPDATE jobs SET status='finished', result=? WHERE id=?",
                             (result.model_dump_json(), job_id))
        if result.status in ("complete", "limited") and result.landscape and result.reading_path:
            conn.exec_driver_sql(
                "INSERT INTO landscapes (id, query, topic, job_id) "
                "SELECT ?, query, ?, id FROM jobs WHERE id=? "
                "ON CONFLICT(query) DO UPDATE SET topic=excluded.topic, job_id=excluded.job_id",
                (uuid4().hex, result.topic, job_id),
            )
        event(conn, job_id, "job", "finished", len(result.records))


def fail(job_id, message):
    with db.engine.begin() as conn:
        conn.exec_driver_sql("UPDATE jobs SET status='failed', error=? WHERE id=?", (message, job_id))
        event(conn, job_id, "job", "failed")


def interrupt_unfinished():
    # don't replay potentially paid calls after a crash.
    with db.engine.connect() as conn:
        ids = conn.exec_driver_sql("SELECT id FROM jobs WHERE status IN ('queued','running')").scalars().all()
    for job_id in ids:
        fail(job_id, "Search interrupted. Submit it again to retry.")


def snapshot(job_id):
    with db.engine.connect() as conn:
        # sqlite needs an explicit read transaction to keep status and events in sync.
        conn.exec_driver_sql("BEGIN")
        row = conn.exec_driver_sql(
            "SELECT id, query, force_refresh, status, error, created_at FROM jobs WHERE id=?", (job_id,)
        ).mappings().first()
        if row:
            return {**row, "events": read_events(conn, job_id, 0)}


def read_events(conn, job_id, after):
    return conn.exec_driver_sql(
        "SELECT id, stage, status, papers, created_at FROM job_events "
        "WHERE job_id=? AND id>? ORDER BY id", (job_id, after),
    ).mappings().all()


def events(job_id, after=0):
    with db.engine.connect() as conn:
        return read_events(conn, job_id, after)
