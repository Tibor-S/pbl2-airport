"""Number of international contact gates at our 8 airports (2026).

Each gate is counted once, by the largest aircraft size it can take:
- SMALL: ICAO Code C (A320, B737)
- LARGE: Code D-E (B787, B777, A350)
- SUPER: Code F (A380, B747-8)

A gate can take its own size and anything smaller:
SMALL gate -> SMALL / LARGE gate -> SMALL, LARGE / SUPER gate -> all.

Values given as a range in the source use the midpoint of the range
(SIN, LHR, ARN). Change them here if better data comes in.
"""

GATES: dict[str, dict[str, int]] = {
    "ICN": {"SMALL": 41, "LARGE": 80, "SUPER": 24},
    "KIX": {"SMALL": 2, "LARGE": 32, "SUPER": 4},
    "BKK": {"SMALL": 4, "LARGE": 49, "SUPER": 14},
    "SIN": {"SMALL": 24, "LARGE": 68, "SUPER": 19},  # SMALL 17-30, LARGE 62-75
    "DXB": {"SMALL": 6, "LARGE": 30, "SUPER": 39},
    "LHR": {"SMALL": 30, "LARGE": 55, "SUPER": 30},  # ~25-35, ~50-60, ~28-31
    "ARN": {"SMALL": 28, "LARGE": 6, "SUPER": 1},    # SMALL ~27-30
    "LAX": {"SMALL": 12, "LARGE": 19, "SUPER": 8},
}

SIZE_RANK: dict[str, int] = {"SMALL": 1, "LARGE": 2, "SUPER": 3}


def can_use(gate_size: str, aircraft_size: str) -> bool:
    """True if an aircraft of aircraft_size fits a gate of gate_size."""
    return SIZE_RANK[gate_size] >= SIZE_RANK[aircraft_size]