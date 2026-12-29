"""Tests for fit boundaries, equal budgets and paired evaluation."""

import unittest
from dataclasses import replace

from ml.compare import BUDGET, SEEDS, Allocation, Result, allocate, compare, fit, score
from ml.report import summary
from shiftcheck import audit, rank_parts, total
from simulation import LAST_REFERENCE, SEED, Reading, simulate


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.history = [
            Reading(1, 1, "A", 900), Reading(1, 2, "B", 950),
            Reading(48, 3, "A", 1100), Reading(48, 4, "B", 1150),
        ]
        self.labels = {1: False, 2: False, 3: True, 4: True}
        self.later = [Reading(49, i, "A", 1500) for i in range(5, 15)]

    def test_training_rejects_later_rows_and_extra_labels(self):
        with self.assertRaisesRegex(ValueError, "historical"):
            fit(self.history + self.later, self.labels)
        with self.assertRaisesRegex(ValueError, "exactly"):
            allocate(self.history + self.later, {**self.labels, 5: True})

    def test_invalid_or_incomplete_training_labels_stop_the_run(self):
        for labels in [{1: False}, dict.fromkeys(self.labels, False), {**self.labels, 1: "False"}]:
            with self.subTest(labels=labels), self.assertRaises(ValueError):
                fit(self.history, labels)

    def test_future_shifts_cannot_change_training_or_earlier_selections(self):
        rows = self.history + self.later
        before, first = allocate(rows, self.labels)
        after, later = allocate([*rows, Reading(65, 15, "B", 9000)], self.labels)
        self.assertEqual(list(before[0].mean_), [1025, 0.5])
        self.assertEqual(list(after[0].mean_), [1025, 0.5])
        self.assertEqual(before[1].coef_.tolist(), after[1].coef_.tolist())
        self.assertEqual(first, later[:1])
        self.assertEqual(later[1].model, {15})

    def test_score_ties_use_ascending_part_ids_within_the_shift(self):
        _, (batch,) = allocate(self.history + self.later[::-1], self.labels)
        self.assertEqual(batch.rule, set(range(5, 13)))
        self.assertEqual(batch.model, batch.rule)


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.row = Allocation(49, frozenset(range(10)), frozenset(range(8)), frozenset(range(2, 10)))
        self.labels = {i: i in {0, 3, 8, 9} for i in self.row.parts}

    def test_count_replacements_once_and_exclude_shared_hits_from_gains(self):
        result = score(1, "stable", [self.row], self.labels)
        self.assertEqual(result, Result(1, "stable", 8, 4, 2, 1, 2, 2, 1))
        self.assertEqual(result.difference, 1)

    def test_reject_unequal_budgets_out_of_batch_picks_and_missing_outcomes(self):
        for model in [frozenset(range(7)), frozenset(range(3, 11))]:
            with self.assertRaisesRegex(ValueError, "budget"):
                score(1, "all", [replace(self.row, model=model)], self.labels)
        with self.assertRaisesRegex(ValueError, "evaluation"):
            score(1, "all", [self.row], {**self.labels, 2: None})

    def test_known_seed_stays_out_of_the_fresh_panel(self):
        first = score(SEED, "all", [self.row], self.labels)
        with self.assertRaisesRegex(ValueError, "seed"):
            summary([first] + [replace(first, seed=s) for s in SEEDS[:-1]])
        with self.assertRaisesRegex(ValueError, "seed"):
            summary([first] + [replace(first, seed=s) for s in [*SEEDS, SEEDS[0]]])

    def test_real_model_replays_the_sql_baseline_and_partitions_the_windows(self):
        self.assertNotIn(SEED, SEEDS)
        self.assertEqual(list(SEEDS), list(range(4100, 4132)))
        for seed in [SEED, SEEDS[0]]:
            with self.subTest(seed=seed):
                full, stable, drift = compare(seed)
                readings, outcomes = simulate(seed)
                baseline = total(audit(rank_parts(readings), outcomes, BUDGET))
                self.assertEqual(full.rule_misses, baseline.centered_misses)
                self.assertEqual(full.inspections, baseline.inspected)
                self.assertEqual(stable.inspections, (65 - LAST_REFERENCE - 1) * 8)
                self.assertEqual(drift.inspections, 8 * 8)
                for field in ("inspections", "defects", "rule_misses", "model_misses",
                              "changed", "gained", "lost"):
                    self.assertEqual(getattr(full, field), getattr(stable, field) + getattr(drift, field))
