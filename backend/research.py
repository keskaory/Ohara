from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from openai import OpenAIError
from pydantic import BaseModel

from backend import models
from backend.analysis import analyze
from backend.budget import Budget, BudgetError
from backend.curator import Recommendation
from backend.landscape import Landscape, Record, Roadmap, compare_findings, guide, synthesize


class Issue(BaseModel):
    stage: Literal["analyst", "synthesis", "comparison", "guide"]
    reason: Literal["budget", "provider", "validation"]
    paper_id: str | None = None


class Research(BaseModel):
    topic: str
    search_id: str
    status: Literal["complete", "limited", "summaries_only", "partial", "clarification",
                    "no_results", "insufficient_relevance"]
    coverage: str = "Selected arXiv abstracts only. Findings reflect this sample."
    clarification: str | None = None
    failed_queries: int = 0
    selected: int = 0
    records: list[Record] = []
    issues: list[Issue] = []
    landscape: Landscape | None = None
    reading_path: Roadmap | None = None
    estimated_cost_usd: float = 0


def no_progress(stage, status, papers=None):
    pass


def build(topic: str, papers: list[Recommendation], budget: Budget, failed_queries=0,
          report=no_progress) -> Research:
    report("extraction", "running", 0)
    result = Research(topic=topic, search_id=budget.id, status="complete",
                      failed_queries=failed_queries)

    def extract(selection):
        key = selection.paper.arxiv_id
        try:
            return Record(selection=selection, analysis=analyze(selection.paper, budget))
        except (BudgetError, ValueError, OpenAIError, models.ModelError) as exc:
            return issue("analyst", exc, key)

    def collect(items):
        for item in items:
            result.selected += 1
            if isinstance(item, Issue):
                result.issues.append(item)
            else:
                result.records.append(item)
                report("extraction", "running", len(result.records))
            if local and len(result.records) == 5:
                break

    local = models.provider() == "ollama"
    if local:
        # two spare candidates for failed extractions, with no speculative gpu calls.
        collect(map(extract, papers[:7]))
    else:
        with ThreadPoolExecutor(max_workers=5) as pool:
            collect(pool.map(extract, papers))

    if not result.records:
        if any(i.reason == "budget" for i in result.issues):
            raise BudgetError("Search budget exhausted during paper analysis.")
        if local and any(i.reason == "provider" for i in result.issues):
            raise models.ModelError("Could not analyze papers. Check Ollama and the analyst model.")
        raise ValueError("no validated analyses")

    report("extraction", "completed", len(result.records))
    if len(result.records) < 5:
        result.status = "summaries_only"
        report("synthesis", "skipped", 0)
    else:
        report("synthesis", "running")
        if len(result.records) < 10:
            result.status = "limited"
            result.coverage = "Limited coverage. Fewer than ten selected arXiv abstracts."
        for stage, field, task in [
            ("synthesis", "landscape", synthesize),
            ("guide", "reading_path", guide),
        ]:
            try:
                setattr(result, field, task(topic, result.records, budget))
            except (BudgetError, ValueError, OpenAIError, models.ModelError) as exc:
                result.issues.append(issue(stage, exc))
        if local and result.landscape:
            try:
                result.landscape = compare_findings(topic, result.records, result.landscape, budget)
            except (models.ModelError, ValueError) as exc:
                result.issues.append(issue("comparison", exc))

        status = "partial" if any(i.stage != "analyst" for i in result.issues) else "completed"
        report("synthesis", status, len(result.records) if result.landscape else 0)

    if result.issues or failed_queries:
        result.status = "partial"
    result.estimated_cost_usd = budget.spent / 1_000_000_000
    return result


def issue(stage, exc, paper_id=None):
    reason = "validation"
    if isinstance(exc, BudgetError):
        reason = "budget"
    elif isinstance(exc, (OpenAIError, models.ModelError)):
        reason = "provider"
    return Issue(stage=stage, paper_id=paper_id, reason=reason)
