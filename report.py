"""Run ShiftCheck or reproduce its published artifacts with Python 3.12."""

import argparse
import csv
from dataclasses import astuple, fields
from io import StringIO
from pathlib import Path

from chart import capacity_chart
from shiftcheck import Counts, audit, rank_parts, total
from simulation import DRIFT_START, SEED, simulate

BUDGET = 8
RESULTS = Path(__file__).with_name("results")


def table(row: Counts) -> str:
    lines = [
        "| Selection | Found | Missed | Miss rate |",
        "| --- | ---: | ---: | ---: |",
    ]
    for name, missed in [
        ("Uniform sample (expected)", row.uniform_misses),
        ("Highest force", row.raw_misses),
        ("Highest excess over station mean", row.centered_misses),
        ("Perfect ordering (bound)", row.minimum_misses),
    ]:
        rate = f"{missed / row.defects:.1%}" if row.defects else "n/a"
        fmt = ".1f" if isinstance(missed, float) else "d"
        lines.append(f"| {name} | {row.defects - missed:{fmt}} | {missed:{fmt}} | {rate} |")
    return "\n".join(lines)


def csv_text(key: str, rows: dict[int, Counts]) -> str:
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([key, *(f.name for f in fields(Counts))])
    for index, row in rows.items():
        writer.writerow([index, *(round(x, 6) if isinstance(x, float) else x for x in astuple(row))])
    return buffer.getvalue()


def outputs() -> dict[str, str]:
    readings, outcomes = simulate()
    ranked = rank_parts(readings)
    rows = audit(ranked, outcomes, BUDGET)
    sweep = {k: total(audit(ranked, outcomes, k)) for k in range(25)}
    return {
        "capacity.svg": capacity_chart(rows, BUDGET),
        "shifts.csv": csv_text("shift", rows),
        "budgets.csv": csv_text("budget_per_shift", sweep),
    }


def run(budget: int, seed: int) -> None:
    readings, outcomes = simulate(seed)
    rows = audit(rank_parts(readings), outcomes, budget)
    summary = total(rows)
    print(f"Seed {seed} | {len(rows)} evaluation shifts | {summary.parts} parts | "
          f"{summary.defects} defects | {summary.inspected} inspections")
    print(table(summary))
    pooled = max(0, summary.defects - summary.inspected)
    print(f"Minimum missed with {budget} slots per shift: {summary.minimum_misses}. "
          f"Pooling the same checks across shifts would imply {pooled}.")
    # Keep part IDs, labels and noise identical. Only B's final sensor offset changes.
    clean, _ = simulate(seed, drift_n=0)
    control = audit(rank_parts(clean), outcomes, budget)
    for label, sample in [("No drift", control), ("B drift +65 N", rows)]:
        late = total({s: c for s, c in sample.items() if s >= DRIFT_START})
        print(f"{label} | shifts {DRIFT_START} onward | "
              f"centered rule missed {late.centered_misses} of {late.defects}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget", type=int, default=BUDGET, help="inspection slots per shift")
    parser.add_argument("--seed", type=int, default=SEED)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="compare published artifacts to a fresh run")
    group.add_argument("--write", action="store_true", help="regenerate the default plot and CSVs")
    args = parser.parse_args()
    if args.budget < 0:
        parser.error("budget must be nonnegative")
    if not (args.check or args.write):
        run(args.budget, args.seed)
        return
    if (args.budget, args.seed) != (BUDGET, SEED):
        parser.error("the published artifacts use the default budget and seed")
    if args.write:
        RESULTS.mkdir(exist_ok=True)
    for name, content in outputs().items():
        target = RESULTS / name
        if args.write:
            target.write_text(content, encoding="utf-8", newline="\n")
        elif not target.is_file() or target.read_text(encoding="utf-8") != content:
            raise SystemExit(f"Missing or outdated results/{name}")
        print(f"{'Wrote' if args.write else 'Verified'} results/{name}")


if __name__ == "__main__":
    main()
