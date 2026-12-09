"""Generate sample flights (input data for the scheduling algorithm).

Each flight has an origin, a destination and a departure window
[earliest_dep, latest_dep]. All times are UTC minutes from the start of
the simulated day (0 = 00:00 UTC).

Steps
1. Split N flights between origin airports by daily passenger volume.
2. For each origin, split its flights between its nonstop destinations.
3. For each origin, split its flights between local hours using the
   hourly departure distribution, then spread them inside each hour.
4. Give each flight a departure window: scheduled time + max allowed delay.

Usage:  python generate_flights.py --n 100 --seed 0 --out flights.csv
"""

import argparse
import csv
import random
from dataclasses import dataclass, asdict

from flight_times import FLIGHT_TIMES, flight_time
from departure_distribution import DAILY_DEPARTURES, UTC_OFFSET, hourly_weights

# ---------------------------------------------------------------- settings
DEFAULT_N = 100

# TODO: replace with real weekly frequencies per route (origin, destination).
# Routes not listed get weight 1.0, i.e. destinations are equally likely.
ROUTE_WEIGHTS: dict[tuple[str, str], float] = {}

# Max allowed delay (minutes) before a flight counts as cancelled.
SHORT_HAUL_LIMIT = 6 * 60      # flights up to 6h are "short haul"
MAX_DELAY_SHORT = 2 * 60
MAX_DELAY_LONG = 4 * 60


# ---------------------------------------------------------------- data type
@dataclass
class Flight:
    flight_id: str
    origin: str
    destination: str
    earliest_dep: int   # UTC minutes = scheduled departure
    latest_dep: int     # UTC minutes = scheduled + max delay


# ---------------------------------------------------------------- helpers
def allocate(weights: list[float], n: int, rng: random.Random) -> list[int]:
    """Split n items between buckets in proportion to weights.

    Systematic sampling: each bucket gets floor or ceil of its expected
    share (never a random pile-up), and the seed decides the rounding.
    """
    total = sum(weights)
    if n == 0 or total == 0:
        return [0] * len(weights)
    step = total / n
    point = rng.random() * step
    counts = [0] * len(weights)
    cumulative = 0.0
    for i, w in enumerate(weights):
        cumulative += w
        while point < cumulative and sum(counts) < n:
            counts[i] += 1
            point += step
    return counts


def destinations(origin: str) -> list[str]:
    return sorted(d for (o, d) in FLIGHT_TIMES if o == origin)


def max_delay(duration: int) -> int:
    return MAX_DELAY_SHORT if duration <= SHORT_HAUL_LIMIT else MAX_DELAY_LONG


def spread_in_hour(hour: int, k: int, rng: random.Random) -> list[int]:
    """k local departure minutes inside one hour, one per equal slot."""
    slot = 60 / k
    return [hour * 60 + int((i + rng.random()) * slot) for i in range(k)]


def to_utc(local_minute: int, airport: str) -> int:
    return (local_minute - UTC_OFFSET[airport] * 60) % 1440


# ---------------------------------------------------------------- main logic
def generate_flights(n: int = DEFAULT_N, seed: int = 0) -> list[Flight]:
    rng = random.Random(seed)
    airports = sorted(DAILY_DEPARTURES)

    # 1. flights per origin airport
    per_airport = allocate([DAILY_DEPARTURES[a] for a in airports], n, rng)

    flights: list[Flight] = []
    for origin, k in zip(airports, per_airport):
        if k == 0:
            continue

        # 2. which destination each flight goes to
        dests = destinations(origin)
        dest_counts = allocate([ROUTE_WEIGHTS.get((origin, d), 1.0) for d in dests], k, rng)
        route_list = [d for d, c in zip(dests, dest_counts) for _ in range(c)]
        rng.shuffle(route_list)

        # 3. departure times (local), spread by hour, then converted to UTC
        hour_counts = allocate(hourly_weights(origin), k, rng)
        local_times = [m for h, c in enumerate(hour_counts) if c for m in spread_in_hour(h, c, rng)]

        # 4. build flights
        for dest, local in zip(route_list, local_times):
            dep = to_utc(local, origin)
            delay = max_delay(flight_time(origin, dest))
            flights.append(Flight("", origin, dest, dep, dep + delay))

    flights.sort(key=lambda f: f.earliest_dep)
    for i, f in enumerate(flights, 1):
        f.flight_id = f"F{i:03d}"
    return flights


def save_csv(flights: list[Flight], path: str) -> None:
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(asdict(flights[0])))
        writer.writeheader()
        writer.writerows(asdict(x) for x in flights)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--n", type=int, default=DEFAULT_N, help="number of flights")
    parser.add_argument("--seed", type=int, default=0, help="random seed")
    parser.add_argument("--out", default="flights.csv", help="output CSV path")
    args = parser.parse_args()

    result = generate_flights(args.n, args.seed)
    save_csv(result, args.out)
    print(f"{len(result)} flights -> {args.out}")