from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient

from backend import db, jobs, main
from backend.research import Research
from backend.test_landscape import example, path, records


def result(job_id, status="limited"):
    rows = records()
    ids = [r.selection.paper.arxiv_id for r in rows]
    return Research(topic="rag", search_id=job_id, status=status, records=rows,
                    landscape=example(ids), reading_path=path(ids))


def test_duplicate_submission_and_restart():
    with ThreadPoolExecutor(4) as pool:
        runs = list(pool.map(lambda _: jobs.enqueue("rag", False), range(4)))
    job_id = runs[0][0]
    assert all(key == job_id for key, _ in runs)
    assert sum(created for _, created in runs) == 1
    jobs.start(job_id)
    jobs.progress(job_id, "retrieval", "completed", 150)
    queued, _ = jobs.enqueue("gnn", False)
    jobs.interrupt_unfinished()
    jobs.interrupt_unfinished()
    assert [e.status for e in jobs.events(job_id)] == ["queued", "running", "completed", "failed"]
    assert jobs.events(queued)[-1].status == "failed"
    assert jobs.enqueue("rag", False)[1]


def test_refresh_keeps_last_good_map_and_previous_results():
    def saved():
        with db.engine.connect() as conn:
            return conn.exec_driver_sql("SELECT id, job_id FROM landscapes").one()

    first, _ = jobs.enqueue("rag", False)
    jobs.finish(first, result(first))
    key, active = saved()
    assert active == first
    bad, _ = jobs.enqueue("rag", True)
    jobs.fail(bad, "offline")
    partial, _ = jobs.enqueue("rag", True)
    jobs.finish(partial, result(partial, "partial"))
    assert saved() == (key, first)
    new, _ = jobs.enqueue("rag", True)
    jobs.finish(new, result(new))
    assert saved() == (key, new)
    with db.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT count(result) FROM jobs").scalar() == 3


def test_submit_returns_before_work_finishes_and_survives_restart(monkeypatch):
    started, release = Event(), Event()

    def search(request, budget, report):
        started.set()
        assert release.wait(5)
        return result(budget.id)

    monkeypatch.setattr(main, "run_research", search)
    with TestClient(main.app) as client:
        assert client.post("/api/v1/jobs", json={"query": "!!!"}).status_code == 422
        first = client.post("/api/v1/jobs", json={"query": "  RAG "})
        assert first.status_code == 202 and started.wait(2)
        key = first.json()["id"]
        url = "/api/v1/jobs/" + key
        try:
            assert client.get(url).json()["status"] == "running"
            assert client.get(url + "/result").status_code == 409
            assert client.post("/api/v1/jobs", json={"query": "rag"}).json() == {"id": key, "created": False}
        finally:
            release.set()
    with TestClient(main.app) as client:
        assert client.get("/api/v1/jobs").json()[0]["status"] == "finished"
        saved, = client.get("/api/v1/landscapes").json()
        assert saved["job_id"] == key
        data = client.get("/api/v1/landscapes/" + saved["id"]).json()
        assert data == client.get(url + "/result").json()
        assert data["search_id"] == key
        for endpoint in ("jobs/missing", "jobs/missing/result", "landscapes/missing"):
            assert client.get("/api/v1/" + endpoint).status_code == 404


def test_failed_job_is_visible_and_does_not_stop_queue(monkeypatch):
    monkeypatch.setenv("OHARA_PROVIDER", "ollama")
    retrieve = main.retrieve

    def fetch(query, refresh, budget):
        if query == "rag":
            raise ConnectionError()
        return retrieve(query, refresh, budget)

    monkeypatch.setattr(main, "retrieve", fetch)
    with TestClient(main.app) as client:
        bad, good = [client.post("/api/v1/jobs", json={"query": q}).json()["id"] for q in ("rag", "ir")]
    with TestClient(main.app) as client:
        failed = client.get("/api/v1/jobs/" + bad).json()
        assert failed["status"] == "failed" and "arXiv" in failed["error"]
        assert client.get(f"/api/v1/jobs/{good}/result").json()["status"] == "clarification"
        assert client.get("/api/v1/landscapes").json() == []
