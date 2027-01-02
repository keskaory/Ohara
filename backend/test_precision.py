import csv
from pathlib import Path

from backend.benchmarks.precision import precision_at


def test_precision_counts_missing_slots_and_stops_at_20():
    assert precision_at(["a"], {"a": 1}, 5) == 0.2
    assert precision_at(["a"], {"a": 1}, 20) == 0.05
    assert precision_at(list(range(21)), {i: int(i >= 4) for i in range(21)}, 20) == 0.8


def test_eval_pools_are_disjoint():
    with Path(__file__).parent.joinpath("benchmarks/relevance.csv").open() as file:
        rows = list(csv.DictReader(file))
    assert len({r["version_id"].split("v")[0] for r in rows}) == len(rows)
    dev = {r["topic"] for r in rows if r["split"] == "calibration"}
    held = {r["topic"] for r in rows if r["split"] == "holdout"}
    assert dev and held and dev.isdisjoint(held)
