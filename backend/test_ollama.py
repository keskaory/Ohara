from unittest.mock import MagicMock, Mock

import pytest

from backend import budget, models
from backend.analysis import LocalAnalysis, SentenceClaim, analyze
from backend.budget import Budget
from backend.retrieval import cache_key
from backend.test_analysis import sample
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
    assert models.model_for("synthesis") == models.model_for("guide") == "qwen3:8b"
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
