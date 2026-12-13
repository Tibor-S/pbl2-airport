"""Number of international contact gates at our 8 airports (2026),
and the same gates scaled down to the size of the simulation.

Each gate is counted once, by the largest aircraft size it can take:
- SMALL: ICAO Code C (A320, B737)
- LARGE: Code D-E (B787, B777, A350)
- SUPER: Code F (A380, B747-8)

A gate can take its own size and anything smaller:
SMALL gate -> SMALL / LARGE gate -> SMALL, LARGE / SUPER gate -> all.

Values given as a range in the source use the midpoint of the range
(SIN, LHR, ARN). Change them here if better data comes in.

Scaling keeps "flights per gate" the same as at the real airport:
    scaled gates = ceil(real gates x sim departures / real daily departures)
sim departures is the expected number of flights from that airport
(n x its share of daily passengers), so it does not change with the seed.
"""

import math

from departure_distribution import DAILY_DEPARTURES

GATES: dict[str, dict[str, int]] = {
    "ICN": {"SMALL": 41, "LARGE": 80, "SUPER": 24},
    "KIX": {"SMALL": 2, "LARGE": 32, "SUPER": 4},
    "BKK": {"SMALL": 4, "LARGE": 49, "SUPER": 14},
    "SIN": {"SMALL": 24, "LARGE": 68, "SUPER": 19},
    "DXB": {"SMALL": 6, "LARGE": 30, "SUPER": 39},
    "LHR": {"SMALL": 30, "LARGE": 55, "SUPER": 30},
    "ARN": {"SMALL": 28, "LARGE": 6, "SUPER": 1},
    "LAX": {"SMALL": 12, "LARGE": 19, "SUPER": 8},
}

# Real daily departures (2025), in the same scope as the gate counts.
# Annual movements (take-offs + landings, cargo included) / 2 / 365.
# LAX: weekly international nonstop flights / 7 (no annual split published).
REAL_DAILY_DEPARTURES: dict[str, float] = {
    "ICN": 425_760 / 730,   # all flights
    "KIX": 167_228 / 730,   # international
    "BKK": 278_450 / 730,   # international
    "SIN": 374_000 / 730,   # all = international
    "DXB": 454_800 / 730,   # all = international
    "LHR": 477_883 / 730,   # all flights
    "ARN": 201_708 / 730,   # all flights (international not found)
    "LAX": 1_135 / 7,       # international
}

SIZE_RANK: dict[str, int] = {"SMALL": 1, "LARGE": 2, "SUPER": 3}


def can_use(gate_size: str, aircraft_size: str) -> bool:
    """True if an aircraft of aircraft_size fits a gate of gate_size."""
    return SIZE_RANK[gate_size] >= SIZE_RANK[aircraft_size]


def sim_departures(airport: str, n: int) -> float:
    """Expected number of departures from airport when n flights are sampled."""
    return n * DAILY_DEPARTURES[airport] / sum(DAILY_DEPARTURES.values())


def scaled_gates(n: int) -> dict[str, dict[str, int]]:
    """Gates per airport and size, scaled to a simulation of n flights."""
    result = {}
    for airport, gates in GATES.items():
        ratio = sim_departures(airport, n) / REAL_DAILY_DEPARTURES[airport]
        result[airport] = {size: math.ceil(count * ratio) for size, count in gates.items()}
    return result


if __name__ == "__main__":
    import sys

    n = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    print(f"scaled gates for {n} flights (SMALL / LARGE / SUPER)")
    for airport, g in scaled_gates(n).items():
        print(f"{airport}: {g['SMALL']} / {g['LARGE']} / {g['SUPER']}  (total {sum(g.values())})")