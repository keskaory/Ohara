from json import dumps, loads
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient

from backend import budget, db, landscape, main, models, ranking, retrieval
from backend.analysis import LocalAnalysis, SentenceClaim, analyze
from backend.benchmarks import local as benchmark, pipeline
from backend.budget import Budget
from backend.retrieval import cache_key
from backend.test_analysis import sample
from backend.test_landscape import example, path, records
from backend.test_retrieval import paper
from backend.test_ranking import papers


@pytest.fixture
def local(monkeypatch):
    monkeypatch.delenv("OHARA_PROVIDER")
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    monkeypatch.setattr(budget, "OpenAI", Mock(side_effect=AssertionError("paid call")))
    session = MagicMock()
    monkeypatch.setattr(models.requests, "Session", lambda: session)
    client = session.__enter__.return_value
    client.get.return_value.json.return_value = {"models": [{"name": "gemma3:4b"}]}
    return client


def response(sentence=1, summary="accuracy was 92%"):
    analysis = LocalAnalysis(
        claims=[SentenceClaim(kind="result", summary=summary, sentence=sentence)],
        interpretation=sample().interpretation,
    )
    return {"done": True, "message": {"content": analysis.model_dump_json()}}


def test_default_model_retries_invalid_evidence_and_caches(local, monkeypatch):
    paper = papers(1)[0]
    paper.abstract = "Accuracy was 92%. More work remains."
    local.post.return_value.json.side_effect = [
        response(3), response(1, "accuracy was 95%"), response(), response()
    ]
    tracker = Budget()
    result = analyze(paper, tracker)
    assert result.claims[0].quote == "Accuracy was 92%."
    assert analyze(paper, tracker) == result
    assert local.post.call_count == 3
    assert local.post.call_args.args[0] == "http://127.0.0.1:11434/api/chat"
    assert local.post.call_args.kwargs["json"]["model"] == "gemma3:4b"
    assert models.model_for("synthesis") == models.model_for("guide") == "gemma3:4b"
    assert tracker.spent == 0
    monkeypatch.setenv("OHARA_OLLAMA_ANALYST_MODEL", "other")
    local.get.return_value.json.return_value = {"models": [{"name": "other"}]}
    assert analyze(paper, tracker) == result
    assert local.post.call_count == 4


@pytest.mark.parametrize("tags", [[], [{"name": "gemma3:4b", "remote_host": "remote"}]])
def test_missing_or_remote_model_never_falls_back(local, tags):
    local.get.return_value.json.return_value = {"models": tags}
    with pytest.raises(models.ModelError):
        analyze(papers(1)[0], Budget())
    local.post.assert_not_called()


def test_provider_selection_is_explicit_and_scopes_cache(local, monkeypatch):
    key = cache_key("rag")
    monkeypatch.setenv("OHARA_PROVIDER", "openai")
    monkeypatch.setenv("OHARA_PLANNER_MODEL", "gemma3:4b")
    assert cache_key("rag") != key
    monkeypatch.setenv("OHARA_PROVIDER", "typo")
    with pytest.raises(models.ModelError):
        models.enabled()


def local_map():
    return landscape.LocalMap(
        overview="overview", sources=["A", "B"],
        clusters=[
            landscape.LocalCluster(name="methods", central_question="what works?",
                                   description="shared approach", papers=list("ABE")),
            landscape.LocalCluster(name="evaluation", central_question="how well?",
                                   description="shared task", papers=list("CD")),
        ],
        links=[landscape.LocalLink(source="B", target="A", relation="alternative", explanation="other method")],
    )


def test_local_search_without_key(local, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    items = [paper(f"2001.{n:05}v1") for n in range(7)]
    for item in items:
        item.summary = "accuracy was 92%"
    monkeypatch.setattr(retrieval, "fetch", lambda *_: items)
    monkeypatch.setattr(ranking.encoder, "scores", lambda _, rows: [8] * len(rows))
    monkeypatch.setenv("OHARA_OLLAMA_SYNTHESIS_MODEL", "qwen3:8b")
    monkeypatch.setenv("OHARA_OLLAMA_GUIDE_MODEL", "qwen3:8b")
    local.get.return_value.json.return_value["models"].append({"name": "qwen3:8b"})
    batches = []

    def chat(url, *, json, **kwargs):
        payload = loads(json["messages"][1]["content"])
        schema = json["format"]["title"]
        if schema == "Reviews":
            batches.append(len(payload["papers"]))
            output = dumps({"reviews": [
                dict(arxiv_id=p["arxiv_id"], relevance=90, contribution=80, distinctiveness=80,
                     educational_value=90, emerging_coverage=75, role="method", reason="useful")
                for p in payload["papers"]
            ]})
        elif schema == "LocalAnalysis":
            output = response()["message"]["content"]
        elif schema == "Comparison":
            output = dumps({"tensions": [], "open_problems": []})
        else:
            assert json["model"] == "qwen3:8b"
            result = local_map() if schema == "LocalMap" else path(list(payload["papers"]))
            output = result.model_dump_json()
        return Mock(json=lambda: {"done": True, "message": {"content": output}})

    local.post.side_effect = chat
    client = TestClient(main.app)
    for _ in range(2):
        result = client.post("/api/v1/research", json={"query": "rag"})
        assert result.status_code == 200, result.text
        data = result.json()
        assert data["status"] == "limited" and len(data["records"]) == 5
        assert data["landscape"] and data["reading_path"] and data["estimated_cost_usd"] == 0
    assert batches == [5, 2]
    assert local.post.call_count == 10


def test_benchmark_forces_local_and_bypasses_cache(monkeypatch):
    pool = papers(5)
    for item, key in zip(pool, benchmark.IDS, strict=True):
        item.arxiv_id = key
    monkeypatch.setattr(benchmark, "load_pool", lambda *_: Mock(papers=pool))
    calls = []

    def check(*args):
        assert models.provider() == "ollama"
        assert benchmark.db.cached_model("anything") is None
        stage = "analyst" if len(args) == 2 else "synthesis"
        calls.append((stage, models.model_for(stage)))
        return sample()

    monkeypatch.setattr(benchmark, "analyze", check)
    monkeypatch.setattr(benchmark, "synthesize", check)
    benchmark.run()
    assert calls == [(stage, model) for model in ("qwen3:8b", "gemma3:4b")
                     for stage in ("analyst", "synthesis")]
    assert models.provider() == "openai"


def test_drop_unsupported_claim_before_caching(local):
    item = papers(1)[0]
    item.abstract = "accuracy was 92%"
    mixed = response()
    payload = loads(mixed["message"]["content"])
    payload["claims"].append({"kind": "metric", "summary": "accuracy was 99%", "sentence": 1})
    mixed["message"]["content"] = dumps(payload)
    local.post.return_value.json.return_value = mixed
    for _ in range(2):
        assert analyze(item, Budget()) == sample()
    assert local.post.call_count == 1
    with db.engine.connect() as connection:
        cached = connection.exec_driver_sql("select result from model_cache").scalar()
    assert "99%" not in cached


def test_local_results_keep_scope_and_require_evidence_of_improvement(local):
    item = papers(1)[0]
    item.abstract = "We evaluate the model. It outperforms the baseline on most tasks."
    mixed = response(2, "It outperforms the baseline on most tasks.")
    payload = loads(mixed["message"]["content"])
    payload["claims"].extend([
        {"kind": "result", "summary": "Robustness improved.", "sentence": 1},
        {"kind": "result", "summary": "It outperforms the baseline on all tasks.", "sentence": 2},
    ])
    mixed["message"]["content"] = dumps(payload)
    local.post.return_value.json.return_value = mixed
    assert [c.summary for c in analyze(item, Budget()).claims] == [
        "It outperforms the baseline on most tasks."
    ]


@pytest.mark.parametrize("quote,summary", [
    ("The method outperforms the baseline by over 30%.", "The method outperforms the baseline by 30%."),
    ("We tested algorithms on five dimensions.", "We tested five algorithms."),
    ("The average increase was 12%.", "The increase was 12%."),
    ("The change was 12%.", "The change was significant at 12%."),
])
def test_local_result_preserves_numeric_scope_in_cache(local, quote, summary):
    item = papers(1)[0]
    item.abstract = quote
    local.post.return_value.json.return_value = response(1, summary)
    for _ in range(2):
        assert analyze(item, Budget()).claims[0].summary == item.abstract
    assert local.post.call_count == 1


def test_local_map_uses_original_method_keys(local):
    rows = records()
    for row in rows:
        claim = row.analysis.claims[0].model_copy(update={"kind": "method"})
        row.analysis.claims.append(claim)
    tracker = Mock()
    tracker.parse.return_value = local_map()
    tracker.parse.return_value.overview = "overview [A, B]."
    tracker.parse.return_value.clusters[0].description = "a method with [CLS] tokens [A]."
    output = landscape.synthesize("rag", rows, tracker)
    assert output.overview[0].text == "overview."
    assert output.clusters[0].description.text == "a method with [CLS] tokens."
    assert output.clusters[0].description.evidence == [rows[i].evidence_ids[1] for i in (0, 1, 4)]
    link = output.inferred_links[0]
    assert link.explanation.evidence == [rows[1].evidence_ids[1], rows[0].evidence_ids[1]]
    assert link.explanation.basis == "interpretation"
    assert all(len(row.analysis.claims) == 2 for row in rows)


def test_pipeline_benchmark_never_uses_paid_settings(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    monkeypatch.setattr(pipeline, "load_pool", lambda *_: Mock(papers=papers(5), failed_queries=0))

    def research(request):
        assert models.provider() == "ollama"
        assert db.cached_model("ignored") is None
        tracker = main.Budget()
        assert len(main.retrieve(request.query, request.force_refresh, tracker).papers) == 5
        tracker.stats["load_ns"] = 500_000_000
        tracker.invalid_output("curator", "missing id", retry=True)
        tracker.invalid_output("curator", "missing id", retry=False)
        return main.research.Research(topic=request.query, search_id=tracker.id, status="partial")

    monkeypatch.setattr(main, "research_topic", research)
    pipeline.run(output=tmp_path)
    reports = [loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [r["topic"] for r in reports] == ["rag", "gnn", "diffusion-policy"]
    for report in reports:
        assert loads((tmp_path / (report["topic"] + ".metrics.json")).read_text()) == report
        assert report["model_load_s"] == 0.5
        assert report["errors"] == {"curator: missing id": 2}
        assert report["validation_failures"] == 2 and report["retries"] == 1
    assert models.provider() == "openai"


def test_live_benchmark_uses_search_route_and_refreshes(monkeypatch, capsys):
    fetch = Mock(return_value=[])
    monkeypatch.setattr(retrieval, "fetch", fetch)
    monkeypatch.setattr(pipeline, "load_pool", Mock(side_effect=AssertionError("pinned pool")))
    pipeline.run(live=True)
    reports = [loads(line) for line in capsys.readouterr().out.splitlines()]
    assert fetch.call_count == 15
    assert all(r["source"] == "live" and r["status"] == "no_results" for r in reports)


def test_local_map_rejects_one_group_for_every_paper():
    data = local_map().model_dump()
    data["clusters"] = data["clusters"][:1]
    data["clusters"][0]["papers"] = list("ABCDE")
    with pytest.raises(ValueError, match="clusters"):
        landscape.LocalMap.model_validate(data)


@pytest.mark.parametrize("fault", ["missing", "overlap", "self_link", "one_source"])
def test_local_map_keeps_evidence_checks(local, fault):
    bad = local_map()
    if fault == "missing":
        bad.clusters[0].papers.pop()
    if fault == "overlap":
        bad.clusters[1].papers.append("A")
    if fault == "self_link":
        bad.links[0].source = bad.links[0].target
    if fault == "one_source":
        bad.sources = ["A", "A"]
    tracker = Mock(spec=Budget)
    tracker.parse.side_effect = [bad, bad, local_map()]
    assert landscape.synthesize("rag", records(), tracker)
    assert tracker.parse.call_count == 3
    if fault == "missing":
        first, second = [call.kwargs["instructions"] for call in tracker.parse.call_args_list[1:]]
        assert "missing paper letters E" in first and "list with E" not in first
        assert "list with E" in second


def test_benchmark_records_reference_hits_and_evidence(monkeypatch, tmp_path):
    items = records()
    items[0].selection.paper.arxiv_id = "2005.11401"
    pool = Mock(papers=papers(5), failed_queries=0)
    monkeypatch.setattr(pipeline, "load_pool", lambda *_: pool)
    monkeypatch.setattr(main, "run_ranking", lambda request, tracker, strategy, report: Mock(
        papers=[row.selection for row in items], topic="rag", failed_queries=0, ranking_ms=1234,
    ))
    result = main.research.Research(topic="rag", search_id="test", status="partial", records=items)
    result.landscape = example([r.selection.paper.arxiv_id for r in items])
    monkeypatch.setattr(main.research, "build", lambda *_: result)
    monkeypatch.setenv("OHARA_PROVIDER", "ollama")
    report = pipeline.measure("rag", "rag", "rag", False, tmp_path)
    assert report["references"] == 1 and report["ranking_s"] == 1.234
    assert report["claims"] == 5 and report["ids"][0] == "2005.11401"
    assert report["verbatim_summaries"] == 5 and report["group_sizes"] == [5]
    assert loads((tmp_path / "rag.json").read_text())["records"][0]["evidence_ids"] == ["2005.11401:1"]


@pytest.mark.parametrize("strategy", ["light", "minilm", "balanced"])
def test_fast_ranking_keeps_analysis_and_validation(strategy, local, monkeypatch):
    monkeypatch.setenv("OHARA_LOCAL_RANKING", strategy)
    pool = papers(40)
    pool[30].title = "a survey of rag"
    if strategy == "balanced":
        pool[16].title = "rag: foundations"
    monkeypatch.setattr(main, "retrieve", lambda *_: retrieval.Result(topic="rag", papers=pool))
    monkeypatch.setattr(ranking.encoder, "scores", lambda *_: list(range(40, 0, -1)))
    picks = [dict(number=n, role="method", score=90, reason="compares retrieval") for n in range(1, 8)]
    replies = []
    for numbers in ([picks[0], picks[0]], [dict(picks[0], number=13)], picks):
        replies.append(Mock(json=lambda batch=numbers: {
            "done": True, "message": {"content": dumps({"picks": batch})}
        }))
    local.post.side_effect = replies
    build = Mock(return_value=main.research.Research(topic="rag", search_id="test", status="limited"))
    monkeypatch.setattr(main.research, "build", build)
    for _ in range(2):
        main.research_topic(main.Search(query="rag"))
    selected = build.call_args.args[1]
    assert len(selected) == 7
    if strategy == "balanced":
        local.post.assert_not_called()
        assert selected[0].paper == pool[16]
        assert selected[1].paper == pool[0]
        return
    assert selected[0].paper == pool[0]
    if strategy == "light":
        assert local.post.call_count == 3
        payload = loads(local.post.call_args.kwargs["json"]["messages"][1]["content"])
        assert len(payload["papers"]) == 12
        assert pool[30].title in [row[0] for row in payload["papers"].values()]
    else:
        local.post.assert_not_called()
        assert [p.paper for p in selected] == pool[:7]


def test_unknown_ranking_rejected_before_search(local, monkeypatch):
    monkeypatch.setenv("OHARA_LOCAL_RANKING", "typo")
    response = TestClient(main.app).post("/api/v1/research", json={"query": "rag"})
    assert response.status_code == 503
    local.post.assert_not_called()
