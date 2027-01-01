from unittest.mock import Mock

import pytest

from backend import landscape as ls
from backend.budget import Budget
from backend.curator import Recommendation
from backend.test_analysis import sample
from backend.test_ranking import papers


def records(count=5):
    return [
        ls.Record(selection=Recommendation(paper=p, score=8, reason="match"), analysis=sample())
        for p in papers(count)
    ]


def example(ids):
    finding = ls.Finding(text="reported accuracy", basis="synthesis", evidence=[i + ":1" for i in ids[:2]])
    cluster = ls.Cluster(
        name="comparison", central_question="how accurate?", description=finding,
        paper_ids=ids, representative=ids[0],
    )
    link = ls.Link(source=ids[0], target=ids[1], relation="alternative", explanation=finding)
    return ls.Landscape(
        overview=[finding], clusters=[cluster], inferred_links=[link], tensions=[], open_problems=[]
    )


def path(ids):
    return ls.Roadmap(steps=[
        ls.Step(paper_id=key, objective="compare", why_next="builds on earlier material",
                requires=ids[max(0, i-1):i])
        for i, key in enumerate(ids[:5])
    ])


@pytest.fixture
def ids():
    return [p.arxiv_id for p in papers(5)]


def test_reuse_validated_outputs(ids):
    budget = Mock(spec=Budget)
    budget.parse.side_effect = [example(ids), path(ids)]
    for _ in range(2):
        assert ls.synthesize("topic", records(), budget) == example(ids)
        assert ls.guide("topic", records(), budget) == path(ids)
    assert budget.parse.call_count == 2


@pytest.mark.parametrize("fault", [
    "missing", "invented", "duplicate", "foreign", "self", "endpoint", "number", "tension",
])
def test_reject_invalid_landscape(ids, fault):
    result = example(ids)
    cluster = result.clusters[0]
    link = result.inferred_links[0]
    if fault == "missing":
        cluster.paper_ids.pop()
    if fault == "invented":
        result.overview[0].evidence.append("made-up:1")
    if fault == "duplicate":
        cluster.paper_ids.append(ids[0])
    if fault == "foreign":
        cluster.representative = "unknown"
    if fault == "self":
        link.source = link.target
    if fault == "endpoint":
        link.target = ids[3]
    if fault == "number":
        result.overview[0].text = "accuracy was 96%"
    if fault == "tension":
        result.tensions.append(ls.Finding(text="tradeoff", basis="interpretation", evidence=[ids[0]+":1"]))
    with pytest.raises(ValueError):
        ls.validate_landscape(result, set(ids), ls.evidence_index(records()))


@pytest.mark.parametrize("fault", ["cycle", "unknown", "duplicate"])
def test_reading_dependencies(ids, fault):
    result = path(ids)
    if fault == "cycle":
        result.steps[0].requires = [ids[2]]
    else:
        result.steps[0].paper_id = "unknown" if fault == "unknown" else ids[-1]
    with pytest.raises(ValueError):
        ls.validate_roadmap(result, set(ids))


def test_reported_gap_requires_explicit_limitation(ids):
    result = example(ids)
    gap = ls.Finding(text="unresolved", basis="reported", evidence=[ids[0] + ":1"])
    result.open_problems.append(gap)
    evidence = ls.evidence_index(records())
    with pytest.raises(ValueError, match="limitation"):
        ls.validate_landscape(result, set(ids), evidence)
    gap.basis = "hypothesis"
    ls.validate_landscape(result, set(ids), evidence)


@pytest.mark.parametrize("field", ["name", "central_question", "link"])
def test_unsupported_cluster_or_link(ids, field):
    result = example(ids)
    if field == "link":
        result.inferred_links[0].explanation.basis = "reported"
    else:
        setattr(result.clusters[0], field, "why did accuracy rise 88%?")
    with pytest.raises(ValueError):
        ls.validate_landscape(result, set(ids), ls.evidence_index(records()))


def test_comparison_only_uses_results_and_limitations(ids):
    rows = records()
    rows[0].analysis.claims.append(sample().claims[0].model_copy(
        update={"kind": "limitation", "quote": "limited to this sample"}))
    rows[1].analysis.claims.append(sample().claims[0].model_copy(update={"kind": "method"}))
    gap = ls.QuoteFinding(text="limited sample", quotes=[2])
    tension = ls.QuoteFinding(text="different results", quotes=[1, 3])
    tracker = Mock()
    tracker.parse.return_value = ls.Comparison(tensions=[tension], open_problems=[gap])
    base = example(ids)
    output = ls.compare_findings("rag", rows, base, tracker)
    assert output.tensions[0].evidence == [ids[0]+":1", ids[1]+":1"]
    assert output.open_problems[0].evidence == [ids[0]+":2"]
    assert output.open_problems[0].basis == "reported"
    assert not base.tensions and '"method"' not in tracker.parse.call_args.kwargs["input"]
    for bad in [1, 0, 99]:
        gap.quotes = [bad]
        with pytest.raises(ValueError, match="only .* are limitation quotes"):
            ls.compare_findings("different topic", rows, base, tracker)
    gap.quotes = [2]
    tension.quotes = [1, 1]
    with pytest.raises(ValueError):
        ls.compare_findings("same paper", rows, base, tracker)


def test_inverted_map_metric(ids):
    result = example(ids)
    result.overview[0].text = "error was 92%"
    with pytest.raises(ValueError, match="metric"):
        ls.validate_landscape(result, set(ids), ls.evidence_index(records()))
