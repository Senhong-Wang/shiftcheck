"""Allocate inspection slots without labels, then audit the frozen rankings."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass, fields
from itertools import groupby
from pathlib import Path

from simulation import LAST_REFERENCE, Reading


@dataclass(frozen=True)
class RankedPart:
    shift: int
    part_id: int
    raw_rank: int
    centered_rank: int


def rank_parts(readings: list[Reading], cutoff: int = LAST_REFERENCE) -> list[RankedPart]:
    """Freeze per-station references at the end of the last historical shift."""
    query = Path(__file__).with_name("rank.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("""
            CREATE TABLE readings (
                shift INTEGER NOT NULL CHECK (shift > 0),
                part_id INTEGER PRIMARY KEY CHECK (part_id > 0),
                station TEXT NOT NULL CHECK (length(trim(station)) > 0),
                force_n INTEGER NOT NULL CHECK (force_n > 0)
            ) STRICT, WITHOUT ROWID
        """)
        db.executemany("INSERT INTO readings VALUES (?, ?, ?, ?)", (
            (r.shift, r.part_id, r.station, r.force_n) for r in readings
        ))
        ranked = []
        for shift, part, baseline, raw, centered in db.execute(query, {"cutoff": cutoff}):
            if baseline is None:
                raise ValueError(f"No historical station reference for part {part}")
            ranked.append(RankedPart(shift, part, raw, centered))
    if not ranked:
        raise ValueError("No evaluation shifts after the cutoff")
    return ranked


@dataclass(frozen=True)
class Counts:
    parts: int
    defects: int
    inspected: int
    uniform_misses: float
    raw_misses: int
    centered_misses: int
    minimum_misses: int


def audit(ranked: list[RankedPart], outcomes: dict[int, bool], budget: int) -> dict[int, Counts]:
    """Reveal outcomes only after allocation. Each selected defect counts once."""
    if type(budget) is not int or budget < 0:
        raise ValueError("The per-shift allowance must be a nonnegative integer")
    results = {}
    for shift, group in groupby(ranked, key=lambda row: row.shift):
        if shift in results:
            raise ValueError("Expected one contiguous group per shift")
        parts = list(group)
        bad = []
        for part in parts:
            label = outcomes.get(part.part_id)
            if type(label) is not bool:
                raise ValueError(f"Missing or invalid outcome for part {part.part_id}")
            if label:
                bad.append(part)
        n, defects = len(parts), len(bad)
        slots = min(budget, n)
        results[shift] = Counts(
            parts=n,
            defects=defects,
            inspected=slots,
            # Each defective part has probability (n - slots) / n of being missed.
            uniform_misses=defects * (n - slots) / n,
            raw_misses=sum(p.raw_rank > slots for p in bad),
            centered_misses=sum(p.centered_rank > slots for p in bad),
            # Perfect ordering still cannot carry unused slots into another shift.
            minimum_misses=max(0, defects - slots),
        )
    return results


def total(rows: dict[int, Counts]) -> Counts:
    """Pool counts before computing rates so that each defective part has equal weight."""
    return Counts(**{
        field.name: sum(getattr(row, field.name) for row in rows.values())
        for field in fields(Counts)
    })
