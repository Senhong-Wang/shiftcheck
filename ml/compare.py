"""Compare two allocation policies on the same simulated parts under the same cap."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import groupby
from math import isfinite
from warnings import catch_warnings, simplefilter

from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from shiftcheck import rank_parts
from simulation import DRIFT_START, LAST_REFERENCE, LAST_SHIFT, Reading, simulate

BUDGET = 8
SEEDS = range(4100, 4132)
WINDOWS = {
    "all": range(LAST_REFERENCE + 1, LAST_SHIFT + 1),
    "stable": range(LAST_REFERENCE + 1, DRIFT_START),
    "drift": range(DRIFT_START, LAST_SHIFT + 1),
}


@dataclass(frozen=True)
class Allocation:
    shift: int
    parts: frozenset[int]
    rule: frozenset[int]
    model: frozenset[int]


@dataclass(frozen=True)
class Result:
    seed: int
    window: str
    inspections: int
    defects: int
    rule_misses: int
    model_misses: int
    changed: int
    gained: int
    lost: int

    @property
    def difference(self) -> int:
        return self.rule_misses - self.model_misses


def features(rows: Sequence[Reading]) -> list[tuple[int, int]]:
    if any(row.station not in ("A", "B") for row in rows):
        raise ValueError("This experiment expects presses A and B")
    return [(row.force_n, int(row.station == "B")) for row in rows]


def fit(history: list[Reading], labels: Mapping[int, bool]) -> Pipeline:
    if any(row.shift > LAST_REFERENCE for row in history):
        raise ValueError("Training rows must be historical")
    if set(labels) != {row.part_id for row in history}:
        raise ValueError("Provide labels for exactly the historical parts")
    y = [labels[row.part_id] for row in history]
    if any(type(label) is not bool for label in y) or len(set(y)) != 2:
        raise ValueError("Training requires both classes of boolean outcomes")
    estimator = make_pipeline(
        StandardScaler(),
        LogisticRegression(C=1, solver="lbfgs", tol=1e-9, max_iter=500),
    )
    with catch_warnings():
        simplefilter("error", ConvergenceWarning)
        return estimator.fit(features(history), y)


def allocate(readings: list[Reading], history_labels: Mapping[int, bool]) -> tuple[Pipeline, list[Allocation]]:
    """Take historical labels only. Freeze the SQL and model picks before scoring."""
    ranked = rank_parts(readings)
    history = [r for r in readings if r.shift <= LAST_REFERENCE]
    later = [r for r in readings if r.shift > LAST_REFERENCE]
    model = fit(history, history_labels)
    values = model.decision_function(features(later))
    scores = {r.part_id: value for r, value in zip(later, values, strict=True)}
    if not all(map(isfinite, scores.values())):
        raise ValueError("Non-finite model score")

    selections = []
    for shift, rows in groupby(ranked, key=lambda row: row.shift):
        group = list(rows)
        parts = frozenset(row.part_id for row in group)
        rule = frozenset(row.part_id for row in group if row.centered_rank <= BUDGET)
        ordered = sorted(parts, key=lambda part: (-scores[part], part))
        selections.append(Allocation(shift, parts, rule, frozenset(ordered[:BUDGET])))
    return model, selections


def score(seed: int, window: str, allocations: Sequence[Allocation],
          outcomes: Mapping[int, bool]) -> Result:
    """Count replacements once, distinguishing defects gained from defects given up."""
    inspections = defects = rule_misses = model_misses = changed = gained = lost = 0
    for row in allocations:
        if row.shift not in WINDOWS[window]:
            continue
        slots = min(BUDGET, len(row.parts))
        if (len(row.rule) != slots or len(row.model) != slots
                or not (row.rule | row.model) <= row.parts):
            raise ValueError("Selections must respect the same per-shift budget and scope")
        if any(type(outcomes.get(part)) is not bool for part in row.parts):
            raise ValueError("Incomplete or invalid evaluation labels")
        bad = {part for part in row.parts if outcomes[part]}
        inspections += slots
        defects += len(bad)
        rule_misses += len(bad - row.rule)
        model_misses += len(bad - row.model)
        changed += len(row.model - row.rule)
        gained += len(bad & (row.model - row.rule))
        lost += len(bad & (row.rule - row.model))
    if not inspections or gained - lost != rule_misses - model_misses:
        raise ValueError("Empty window or inconsistent replacement accounting")
    return Result(seed, window, inspections, defects, rule_misses, model_misses, changed, gained, lost)


def compare(seed: int) -> list[Result]:
    readings, outcomes = simulate(seed)
    history = {r.part_id: outcomes[r.part_id] for r in readings if r.shift <= LAST_REFERENCE}
    _, allocations = allocate(readings, history)
    return [score(seed, window, allocations, outcomes) for window in WINDOWS]
