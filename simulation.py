"""Fictional press line. The inspector sees a force measurement, never a defect label."""

from dataclasses import dataclass
from random import Random

SEED = 20261229
LAST_REFERENCE = 48
DRIFT_START = 65
LAST_SHIFT = 72


@dataclass(frozen=True, slots=True)
class Reading:
    shift: int
    part_id: int
    station: str
    force_n: int


def simulate(seed: int = SEED, *, drift_n: int = 65) -> tuple[list[Reading], dict[int, bool]]:
    """Return pre-inspection readings and a separate, complete set of audit outcomes."""
    rng = Random(seed)
    readings = []
    outcomes = {}
    for shift in range(1, LAST_SHIFT + 1):
        for index in range(rng.randint(160, 240)):
            part_id = len(readings) + 1
            station = "AB"[index % 2]
            misaligned = rng.random() < 0.03
            scratched = rng.random() < 0.01
            # B has a different baseline. Late in the run only its sensor changes.
            offset = 70 if station == "B" else 0
            drift = drift_n if station == "B" and shift >= DRIFT_START else 0
            force = 1000 + offset + drift + 65 * misaligned + rng.gauss(0, 26)
            readings.append(Reading(shift, part_id, station, round(force)))
            outcomes[part_id] = misaligned or scratched
    return readings, outcomes
