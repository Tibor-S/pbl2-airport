"""Turn the sampled flights (flights.csv) into an Input for the scheduler.

What it does for every flight
- departure_time: dep_local converted to UTC minutes, so all airports share
  one time axis (can be negative or above 1440 for the day before / after).
- arrival_time  : departure_time + flight time (flight_times.py).
- people        : passengers from flights.csv.
- preparation_time / cleanup_time: how long the aircraft sits at the gate
  before departure / after arrival (PREPARATION_TIME / CLEANUP_TIME by size).
- departure_weight = arrival_weight = people (starting weights).
Extra fields kept for later: flight_id, aircraft, seats.

For every airport
- gates   : total scaled gates (gates.scaled_gates(n)).
            gates_by_size keeps SMALL / LARGE / SUPER counts, and
            gate_sizes lists the size of each gate (smallest first), e.g.
            ["SMALL", ..., "LARGE", ..., "SUPER"]. With gates.can_use the
            scheduler can check which aircraft fits which gate.
- popularity: daily departing passengers (departure_distribution.py).
- planes  : empty for now (initial fleet is not decided yet).

Usage:
    from build_input import load_input
    inp = load_input("flights.csv")

    python build_input.py flights.csv      # print a short summary
"""

import csv
import sys

from input import Input, Airport, Airplane
from flight_times import AIRPORTS, FLIGHT_TIMES
from departure_distribution import DAILY_DEPARTURES, UTC_OFFSET
from gates import scaled_gates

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


def make_airports(n_flights: int) -> dict[str, Airport]:
    gates = scaled_gates(n_flights)
    airports = {}
    for name in AIRPORTS:
        a = Airport()
        a.name = name
        a.popularity = DAILY_DEPARTURES[name]
        a.planes = []
        g = gates[name]
        a.gates_by_size = g
        a.gates = sum(g.values())
        # one entry per gate, smallest first: gate i takes size gate_sizes[i]
        a.gate_sizes = ["SMALL"] * g["SMALL"] + ["LARGE"] * g["LARGE"] + ["SUPER"] * g["SUPER"]
        airports[name] = a
    return airports


def make_airplane(row: dict, airports: dict[str, Airport]) -> Airplane:
    origin, dest, size = row["origin"], row["destination"], row["aircraft"]
    departure = to_utc_minutes(origin, row["dep_local"])
    arrival = departure + FLIGHT_TIMES[(origin, dest)]
    people = int(row["passengers"])

    plane = Airplane(
        route=(airports[origin], airports[dest]),
        people=people,
        departure_time=departure,
        arrival_time=arrival,
        preparation_time=PREPARATION_TIME[size],
    )
    plane.cleanup_time = CLEANUP_TIME[size]
    plane.departure_weight = float(people)
    plane.arrival_weight = float(people)
    # extra information, not used by the scheduler yet
    plane.flight_id = row["flight_id"]
    plane.aircraft = size
    plane.seats = int(row["seats"])
    return plane


def load_input(path: str = "flights.csv") -> Input:
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    if "passengers" not in rows[0]:
        raise ValueError(f"{path} has no passengers column. Run `python sampling.py` again.")

    airports = make_airports(len(rows))
    inp = Input()
    inp.airports = [airports[name] for name in AIRPORTS]
    inp.airport_edges = [[(a, b) in FLIGHT_TIMES for b in AIRPORTS] for a in AIRPORTS]
    inp.airplanes = [make_airplane(r, airports) for r in rows]
    return inp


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