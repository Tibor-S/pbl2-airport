"""Turn the sampled flights (flights.csv) into an Input for the scheduler.

What it does for every flight
- departure_time: dep_local converted to UTC minutes, so all airports share
  one time axis (can be negative or above 1440 for the day before / after).
- arrival_time  : departure_time + flight time (flight_times.py).
- people        : passengers from flights.csv.
- preparation_time / cleanup_time: how long the aircraft sits at the gate
  before departure / after arrival (PREPARATION_TIME / CLEANUP_TIME by size).
- departure_weight = arrival_weight = people (starting weights).
Extra fields: name (= flight_id), aircraft, seats.

For every airport
- gates   : total scaled gates (gates.scaled_gates(n)).
            gates_by_size keeps SMALL / LARGE / SUPER counts, and
            gate_sizes lists the size of each gate (smallest first), e.g.
            ["SMALL", ..., "LARGE", ..., "SUPER"]. With gates.can_use the
            scheduler can check which aircraft fits which gate.
- popularity: daily departing passengers (departure_distribution.py).
- planes  : the airplanes that depart from it.

Usage:
    from build_input import load_input, generate_input
    inp = load_input("flights.csv")        # from a CSV made by sampling.py
    inp = generate_input(n=500, seed=0)    # sample in memory, no CSV

    python build_input.py flights.csv      # print a short summary
"""

import csv
import sys
import math 
from dataclasses import asdict

from input import Input, Airport, Airplane
from flight_times import AIRPORTS, FLIGHT_TIMES
from departure_distribution import DAILY_DEPARTURES, UTC_OFFSET
from gates import scaled_gates
from sampling import generate_flights

import args

# Minutes the aircraft occupies the gate before departure
# (boarding, fuelling, loading). Larger aircraft take longer.
PREPARATION_TIME: dict[str, int] = {"SMALL": 60, "LARGE": 90, "SUPER": 120}
# Minutes the aircraft occupies the gate after arrival
# (deplaning, unloading, cleaning).
CLEANUP_TIME: dict[str, int] = {"SMALL": 30, "LARGE": 45, "SUPER": 60}


def to_utc_minutes(airport: str, hhmm: str) -> int:
    """'HH:MM' local time at airport -> minutes on a shared UTC axis."""
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m - UTC_OFFSET[airport] * 60

def use_gate_count(gates_by_size: dict[str, int], fraction: float) -> dict[str, int]:
    """Keep only `fraction` of the gates of each size, rounded down,
    but a size that has gates keeps at least 1."""
    return {
        size: max(1, math.floor(count * fraction)) if count > 0 else 0
        for size, count in gates_by_size.items()
    }

def make_airports(n_flights: int) -> dict[str, Airport]:
    gates = {name: use_gate_count(g, args.GATE_COUNT) for name, g in scaled_gates(n_flights).items()}
    return {
        name: Airport(
            name,
            gates=sum(gates[name].values()),
            popularity=DAILY_DEPARTURES[name],
            gates_by_size=gates[name],
        )
        for name in AIRPORTS
    }


def make_airplane(row: dict, airports: dict[str, Airport]) -> Airplane:
    origin, dest, size = row["origin"], row["destination"], row["aircraft"]
    departure = to_utc_minutes(origin, row["dep_local"])
    arrival = departure + FLIGHT_TIMES[(origin, dest)]

    plane = Airplane(
        name=row["flight_id"],
        route=(airports[origin], airports[dest]),
        people=int(row["passengers"]),
        departure_time=departure,
        arrival_time=arrival,
        preparation_time=PREPARATION_TIME[size],
        cleanup_time=CLEANUP_TIME[size],
        aircraft=size,
        seats=int(row["seats"]),
    )
    airports[origin].planes.append(plane)
    return plane


def build_input(rows: list[dict]) -> Input:
    """Turn flight rows (as in flights.csv) into an Input."""
    if not rows:
        raise ValueError("no flights")
    if "passengers" not in rows[0]:
        raise ValueError("flights have no passengers column. Run `python sampling.py` again.")

    airports = make_airports(len(rows))
    return Input(
        airports=[airports[name] for name in AIRPORTS],
        airplanes=[make_airplane(r, airports) for r in rows],
        airport_edges=[[(a, b) in FLIGHT_TIMES for b in AIRPORTS] for a in AIRPORTS],
    )


def generate_input(n: int = 500, seed: int = 0) -> Input:
    """Sample n flights with sampling.py (no CSV file) and build the Input."""
    flights = generate_flights(n, seed)
    return build_input([{k: str(v) for k, v in asdict(f).items()} for f in flights])


def load_input(path: str = "flights.csv") -> Input:
    with open(path, newline="") as f:
        return build_input(list(csv.DictReader(f)))


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "flights.csv"
    inp = load_input(path)
    print(f"{len(inp.airplanes)} flights, {len(inp.airports)} airports from {path}")
    print(f"total passengers: {sum(p.people for p in inp.airplanes)}")
    for a in inp.airports:
        g = a.gates_by_size
        print(f"{a.name}: gates {a.gates} ({g['SMALL']}/{g['LARGE']}/{g['SUPER']})")
    p = inp.airplanes[0]
    print(f"first flight {p.flight_id}: {p.route[0].name}->{p.route[1].name} "
          f"dep {p.departure_time} arr {p.arrival_time} (UTC min) people {p.people}")