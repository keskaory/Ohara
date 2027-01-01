from unittest.mock import Mock

import pytest

from backend.analysis import Analysis, Claim, LearningNotes, analyze, check_claim
from backend.budget import Budget, BudgetError
from backend.test_ranking import papers


def sample():
    return Analysis(
        claims=[Claim(kind="result", summary="accuracy was 92%", quote="accuracy was 92%")],
        interpretation=LearningNotes(
            difficulty="beginner", prerequisites=[], concepts=["accuracy"], why_read="compare methods"
        ),
    )


def test_analysis_repair_and_reuse(monkeypatch):
    paper = papers(1)[0]
    paper.abstract = "test accuracy was 92% on this split"
    fake, wrong = sample(), sample()
    fake.claims[0].quote = "accuracy was 95%"
    wrong.claims[0].summary = "accuracy was 2%"
    budget = Mock(spec=Budget)
    budget.parse.side_effect = [fake, wrong, sample(), sample(), sample()]
    assert analyze(paper, budget) == analyze(paper, budget) == sample()
    assert budget.parse.call_count == 3
    paper.version += 1
    analyze(paper, budget)
    monkeypatch.setenv("OHARA_ANALYST_MODEL", "new")
    analyze(paper, budget)
    assert budget.parse.call_count == 5


def test_bad_quotes_are_never_saved():
    budget = Mock(spec=Budget)
    budget.parse.return_value = sample()
    with pytest.raises(ValueError, match="quote"):
        analyze(papers(1)[0], budget)
    assert budget.parse.call_count == 3
    budget.parse.side_effect = BudgetError("limit")
    with pytest.raises(BudgetError):
        analyze(papers(1)[0], budget)
    assert budget.parse.call_count == 4


@pytest.mark.parametrize("summary,quote", [
    ("92% error", "accuracy was 92%"),
    ("precision was 80%", "recall was 80%"),
    ("latency increased", "latency fell"),
    ("B outperforms A", "A beats B"),
])
def test_misleading_claims(summary, quote):
    with pytest.raises(ValueError):
        check_claim(summary, quote)
    check_claim(quote, quote)
