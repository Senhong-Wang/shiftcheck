"""Tests for chronology, inspection capacity, scoring and reproducibility."""

import sqlite3
import unittest
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from statistics import mean
from xml.etree import ElementTree

from chart import capacity_chart
from report import BUDGET, table
from shiftcheck import Counts, audit, rank_parts, total
from simulation import DRIFT_START, LAST_REFERENCE, LAST_SHIFT, Reading, simulate


class AllocationTests(unittest.TestCase):
    def setUp(self):
        # A is 10 N above its reference and B is only 5 N above its own.
        self.readings = [
            Reading(1, 1, "A", 100), Reading(1, 2, "B", 200),
            Reading(2, 3, "A", 110), Reading(2, 4, "B", 205),
        ]

    def test_station_reference_can_reverse_a_raw_ranking(self):
        first, second = rank_parts(self.readings, cutoff=1)
        self.assertEqual((first.raw_rank, second.raw_rank), (2, 1))
        self.assertEqual((first.centered_rank, second.centered_rank), (1, 2))

    def test_later_readings_cannot_change_earlier_rankings(self):
        before = rank_parts(self.readings, cutoff=1)
        later = Reading(3, 5, "A", 9000)
        after = rank_parts([later, *self.readings], cutoff=1)
        self.assertEqual(before, after[:2])
        self.assertEqual((after[-1].raw_rank, after[-1].centered_rank), (1, 1))

    def test_equal_forces_break_ties_by_part_id_in_any_input_order(self):
        tied = self.readings + [Reading(2, 5, "A", 110)]
        rows = rank_parts(tied, cutoff=1)
        self.assertEqual(rows, rank_parts(tied[::-1], cutoff=1))
        self.assertEqual([r.centered_rank for r in rows], [1, 3, 2])
        self.assertEqual([r.raw_rank for r in rows], [2, 1, 3])

    def test_new_stations_and_empty_splits_fail_explicitly(self):
        with self.assertRaisesRegex(ValueError, "reference"):
            rank_parts(self.readings + [Reading(2, 9, "C", 100)], cutoff=1)
        for cutoff in [0, 2]:
            with self.subTest(cutoff=cutoff), self.assertRaises(ValueError):
                rank_parts(self.readings, cutoff)

    def test_invalid_records_are_rejected_before_ranking(self):
        for bad in [Reading(2, 4, "A", 100), Reading(2, 5, "A", 0),
                    Reading(0, 5, "A", 10), Reading(2, 5, " ", 10)]:
            with self.subTest(record=bad), self.assertRaises(sqlite3.IntegrityError):
                rank_parts(self.readings + [bad], cutoff=1)

    def test_missing_labels_cannot_silently_count_as_good_parts(self):
        rows = rank_parts(self.readings, cutoff=1)
        for labels in [{3: False}, {3: True, 4: "false"}]:
            with self.subTest(labels=labels), self.assertRaises(ValueError):
                audit(rows, labels, 1)

    def test_labels_change_only_the_measured_outcome(self):
        rows = rank_parts(self.readings, cutoff=1)
        a = audit(rows, {3: True, 4: False}, 1)[2]
        b = audit(rows, {3: False, 4: True}, 1)[2]
        self.assertEqual(a, Counts(2, 1, 1, 0.5, 1, 0, 0))
        self.assertEqual(b, Counts(2, 1, 1, 0.5, 0, 1, 0))


class BudgetTests(unittest.TestCase):
    def setUp(self):
        # The busy shift has three defects. The quiet one has none.
        self.ranked = rank_parts([
            Reading(1, 1, "A", 1),
            Reading(2, 2, "A", 9), Reading(2, 3, "A", 8),
            Reading(2, 4, "A", 7), Reading(2, 5, "A", 6),
            Reading(3, 6, "A", 5), Reading(3, 7, "A", 4),
        ], cutoff=1)
        self.labels = {2: True, 3: True, 4: True, 5: False, 6: False, 7: False}

    def test_unused_capacity_cannot_move_across_shifts(self):
        shifts = audit(self.ranked, self.labels, 2)
        stats = total(shifts)
        self.assertEqual(stats.inspected, 4)
        self.assertEqual(max(0, stats.defects - stats.inspected), 0)
        self.assertEqual(stats.minimum_misses, 1)
        self.assertEqual(stats.centered_misses, 1)
        self.assertIn("33.3%", table(stats))
        self.assertIn("n/a", table(shifts[3]))

    def test_expected_uniform_misses_equal_enumeration(self):
        for k in range(5):
            samples = combinations([2, 3, 4, 5], k)
            expected = mean(3 - sum(self.labels[p] for p in sample) for sample in samples)
            self.assertAlmostEqual(audit(self.ranked, self.labels, k)[2].uniform_misses, expected)

    def test_empty_and_oversized_allowances(self):
        self.assertEqual(total(audit(self.ranked, self.labels, 0)), Counts(6, 3, 0, 3, 3, 3, 3))
        self.assertEqual(total(audit(self.ranked, self.labels, 99)), Counts(6, 3, 6, 0, 0, 0, 0))

    def test_invalid_allowances(self):
        for invalid in [-1, 1.5, True]:
            with self.subTest(budget=invalid), self.assertRaises(ValueError):
                audit(self.ranked, self.labels, invalid)


class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readings, cls.labels = simulate()
        cls.ranked = rank_parts(cls.readings)

    def test_holdout_has_only_later_shifts_and_identical_slots(self):
        rows = audit(self.ranked, self.labels, BUDGET)
        self.assertEqual(set(rows), set(range(LAST_REFERENCE + 1, LAST_SHIFT + 1)))
        self.assertEqual(sum(r.shift > LAST_REFERENCE for r in self.readings), len(self.ranked))
        for shift, counts in rows.items():
            group = [r for r in self.ranked if r.shift == shift]
            for rank in ("raw_rank", "centered_rank"):
                self.assertEqual(sum(getattr(p, rank) <= BUDGET for p in group), counts.inspected)

    def test_more_slots_never_increase_misses_or_beat_the_bound(self):
        previous = audit(self.ranked, self.labels, 0)
        for k in range(1, 25):
            current = audit(self.ranked, self.labels, k)
            for shift, row in current.items():
                for field in ("uniform_misses", "raw_misses", "centered_misses"):
                    self.assertLessEqual(getattr(row, field), getattr(previous[shift], field))
                    self.assertGreaterEqual(getattr(row, field), row.minimum_misses)
            previous = current

    def test_drift_changes_only_late_station_b_readings(self):
        clean, labels = simulate(drift_n=0)
        self.assertEqual(self.labels, labels)
        for actual, control in zip(self.readings, clean, strict=True):
            change = 65 if actual.shift >= DRIFT_START and actual.station == "B" else 0
            self.assertEqual(actual, replace(control, force_n=control.force_n + change))

    def test_published_results_match_the_example(self):
        rows = audit(self.ranked, self.labels, BUDGET)
        result = total(rows)
        readme = Path(__file__).with_name("README.md").read_text(encoding="utf-8")
        self.assertIn(table(result), readme)
        root = ElementTree.fromstring(capacity_chart(rows, BUDGET))
        blocks = [el for el in root.findall(".//{*}rect") if el.get("width") == "24"]
        self.assertEqual(len(blocks), result.inspected + result.minimum_misses)


if __name__ == "__main__":
    unittest.main()
