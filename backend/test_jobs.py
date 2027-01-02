import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient

from backend import db, jobs, main, ranking, research, retrieval
from backend.analysis import LocalAnalysis, SentenceClaim
from backend.budget import Budget
from backend.research import Research
from backend.test_analysis import sample
from backend.test_landscape import example, path, records
from backend.test_retrieval import paper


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
            refresh = client.post("/api/v1/jobs", json={"query": "rag", "force_refresh": True})
            assert refresh.status_code == 409
        finally:
            release.set()
    with TestClient(main.app) as client:
        assert client.get("/api/v1/jobs").json()[0]["status"] == "finished"
        saved, = client.get("/api/v1/landscapes").json()
        assert saved["job_id"] == key
        assert saved["paper_count"] == 5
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


def test_event_replay_and_disconnect_cursor():
    client = TestClient(main.app)
    key, _ = jobs.enqueue("rag", False)
    other, _ = jobs.enqueue("gnn", False)
    jobs.start(key)
    jobs.progress(key, "retrieval", "completed", 150)
    jobs.fail(other, "offline")
    jobs.fail(key, "offline")
    url = f"/api/v1/jobs/{key}/events"
    assert client.get("/api/v1/jobs/missing/events").status_code == 404
    res = client.get(url, headers={"Origin": "http://127.0.0.1:3000"})
    assert res.headers["content-type"].startswith("text/event-stream")
    assert res.headers["access-control-allow-origin"] == "http://127.0.0.1:3000"
    events = client.get(f"/api/v1/jobs/{key}").json()["events"]
    assert [e["status"] for e in events] == ["queued", "running", "completed", "failed"]
    assert [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")] == events
    headers = {"Last-Event-ID": str(events[1]["id"])}
    assert client.get(url, headers=headers).text == res.text.split("\n\n", 2)[2]
    assert client.get(url, headers={"Last-Event-ID": str(events[-1]["id"])}).status_code == 204
    assert client.get(url, headers={"Last-Event-ID": "999"}).status_code == 400


def test_refresh_only_reanalyzes_changed_papers(monkeypatch):
    monkeypatch.setenv("OHARA_PROVIDER", "ollama")
    monkeypatch.setenv("OHARA_LOCAL_RANKING", "minilm")
    monkeypatch.setattr(ranking.encoder, "scores", lambda _, rows: [8] * len(rows))
    items = [paper(f"2001.{i:05}v1") for i in range(5)]
    monkeypatch.setattr(retrieval, "fetch", lambda *_: items)
    calls = []

    def parse(self, stage, **kwargs):
        assert stage == "analyst"
        data = json.loads(kwargs["input"])
        calls.append((data["id"], data["version"]))
        return LocalAnalysis(
            claims=[SentenceClaim(kind="method", sentence=1, summary="a method")],
            interpretation=sample().interpretation,
        )

    monkeypatch.setattr(Budget, "parse", parse)
    ids = [p.get_short_id().split("v")[0] for p in items]
    monkeypatch.setattr(research, "synthesize", lambda *_: example(ids))
    monkeypatch.setattr(research, "guide", lambda *_: path(ids))
    monkeypatch.setattr(research, "compare_findings", lambda *args: args[2])
    with TestClient(main.app) as client:
        def run(refresh):
            response = client.post("/api/v1/jobs", json={"query": "rag", "force_refresh": refresh})
            url = "/api/v1/jobs/" + response.json()["id"]
            assert client.get(url + "/events").text.endswith("\n\n")
            data = client.get(url).json()
            assert data["status"] == "finished", data
            return data["events"]

        events = run(False)
        assert [(e["stage"], e["papers"]) for e in events if e["status"] == "completed"] == [
            ("retrieval", 5), ("ranking", 5), ("extraction", 5), ("synthesis", 5),
        ]
        assert len(calls) == 5
        items[0] = paper("2001.00000v2")
        run(True)
        assert len(calls) == 6 and calls[-1] == ("2001.00000", 2)
        saved, = client.get("/api/v1/landscapes").json()
        assert client.get("/api/v1/landscapes/" + saved["id"]).json()["estimated_cost_usd"] == 0
        assert len(calls) == 6
