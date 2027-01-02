from concurrent.futures import ThreadPoolExecutor

from backend import db, jobs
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
