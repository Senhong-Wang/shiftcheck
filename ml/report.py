"""Run the fixed panel from the repository root with python -m ml.report."""

import argparse
import csv
from dataclasses import astuple, fields
from io import StringIO
from pathlib import Path
from statistics import mean

from ml.compare import SEEDS, WINDOWS, Result, allocate, compare
from simulation import LAST_REFERENCE, SEED, simulate

HERE = Path(__file__).parent


def explain(seed: int, shift: int) -> str:
    """Trace replacements in a single batch. Only reveal outcomes for frozen picks."""
    readings, outcomes = simulate(seed)
    history = [r for r in readings if r.shift <= LAST_REFERENCE]
    pipe, decisions = allocate(readings, {r.part_id: outcomes[r.part_id] for r in history})
    row = next(item for item in decisions if item.shift == shift)
    batch = {r.part_id: r for r in readings if r.shift == shift}
    reference = {s: mean(r.force_n for r in history if r.station == s) for s in ("A", "B")}
    # Undo standardization. The intercept and column means cancel in pairwise ranks.
    force, station = pipe[1].coef_[0] / pipe[0].scale_
    lines = [
        f"Seed {seed} | shift {shift} | {len(row.rule & row.model)} of {len(row.rule)} picks shared",
        f"Rule adjustment for press B: subtract {reference['B'] - reference['A']:.2f} N",
    ]
    if force > 0:
        lines.append(f"Model adjustment for press B: subtract {-station / force:.2f} N")
    else:
        lines.append("Model force slope is nonpositive. No equivalent increasing force ranking.")
    for part in sorted(row.rule ^ row.model):
        reading = batch[part]
        chosen = "Rule" if part in row.rule else "Model"
        outcome = "defective" if outcomes[part] else "clear"
        lines.append(f"{chosen} only | part {part} | press {reading.station} | {reading.force_n} N | {outcome}")
    return "\n".join(lines)


def csv_text(rows: list[Result]) -> str:
    out = StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([f.name for f in fields(Result)] + ["rule_minus_model_misses"])
    for row in rows:
        writer.writerow([*astuple(row), row.difference])
    return out.getvalue()


def summary(rows: list[Result]) -> str:
    lines = [
        "| Window | Checks per policy | Defects | Rule misses | Model misses | Mean gain | Range | Wins / ties / losses |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    swaps = [
        "| Window | Replaced slots | Defects gained | Defects lost | Net gain |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for window in WINDOWS:
        sample = [r for r in rows if r.window == window and r.seed != SEED]
        if sorted(r.seed for r in sample) != list(SEEDS):
            raise ValueError(f"Missing, duplicate or unexpected seed in {window}")
        differences = [r.difference for r in sample]
        wins = sum(d > 0 for d in differences)
        ties = differences.count(0)
        losses = len(sample) - wins - ties
        checks = sum(r.inspections for r in sample)
        defects = sum(r.defects for r in sample)
        rule = sum(r.rule_misses for r in sample)
        model = sum(r.model_misses for r in sample)
        lines.append(
            f"| {window} | {checks:,} | {defects:,} | {rule:,} | {model:,} | {mean(differences):+.4f} "
            f"| {min(differences):+d} to {max(differences):+d} | {wins} / {ties} / {losses} |"
        )
        changed = sum(r.changed for r in sample)
        gained = sum(r.gained for r in sample)
        lost = sum(r.lost for r in sample)
        swaps.append(f"| {window} | {changed} | {gained} | {lost} | {gained - lost:+d} |")
    return "\n".join([*lines, "", *swaps])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="regenerate paired.csv")
    mode.add_argument("--check", action="store_true", help="check the CSV and published tables")
    mode.add_argument("--explain", nargs=2, type=int, metavar=("SEED", "SHIFT"),
                      help="show the differing picks in a single evaluation shift")
    args = parser.parse_args()
    if args.explain:
        if args.explain[1] not in WINDOWS["all"]:
            parser.error("choose an evaluation shift from 49 through 72")
        print(explain(*args.explain))
        return
    rows = [r for seed in [SEED, *SEEDS] for r in compare(seed)]
    tables = summary(rows)
    print("Previously seen example")
    for row in rows[:len(WINDOWS)]:
        print(row)
    print("\n32 paired simulations\n")
    print(tables)
    path = HERE / "paired.csv"
    if args.write:
        path.write_text(csv_text(rows), encoding="utf-8", newline="\n")
    if args.check:
        if path.read_text(encoding="utf-8") != csv_text(rows):
            raise SystemExit("The per-seed report differs from the saved CSV")
        report = (HERE / "README.md").read_text(encoding="utf-8")
        if tables not in report or explain(4101, 59) not in report:
            raise SystemExit("The tables or replacement example differ from the published report")


if __name__ == "__main__":
    main()
