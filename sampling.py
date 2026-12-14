"""Generate sample flights (input data for the scheduling algorithm).

Each flight has an origin, a destination and a fixed departure time
(dep_local, HH:MM in the ORIGIN airport's local time). If a flight is
delayed, later flights may be cancelled - that is handled by the algorithm.

Steps
1. Split N flights between origin airports by daily passenger volume.
2. For each origin, split its flights between its nonstop destinations.
3. For each flight, pick a local departure hour at random using the hourly
   distribution. When an hour already has more flights than its expected
   share, its weight is multiplied by DECAY, so it becomes less likely.
   The minute inside the hour is random (no two flights from the same
   airport get the same minute).
4. Match destinations to departure times in time order. A destination that
   already left less than ROUTE_GAP minutes ago gets its weight multiplied
   by ROUTE_DECAY, so the same route rarely departs twice in a row.

Usage:  python sampling.py --n 500 --seed 0 --out flights.csv
"""

import argparse
import csv
import random
from dataclasses import dataclass, asdict

from flight_times import FLIGHT_TIMES
from departure_distribution import DAILY_DEPARTURES, UTC_OFFSET, hourly_weights

# ---------------------------------------------------------------- settings
DEFAULT_N = 500

# TODO: replace with real weekly frequencies per route (origin, destination).
# Routes not listed get weight 1.0, i.e. destinations are equally likely.
ROUTE_WEIGHTS: dict[tuple[str, str], float] = {}

# Penalty for an hour that already has more flights than its expected share:
# weight x DECAY per extra flight. 1.0 = fully independent, smaller = stronger.
DECAY = 0.5

# Penalty for the same route departing again soon: if a destination left
# less than ROUTE_GAP minutes ago, its weight is multiplied by ROUTE_DECAY.
ROUTE_GAP = 60
ROUTE_DECAY = 0.03


# ---------------------------------------------------------------- data type
@dataclass
class Flight:
    flight_id: str
    origin: str
    destination: str
    dep_local: str   # "HH:MM", local time at the origin airport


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


def sample_local_times(origin: str, k: int, rng: random.Random) -> list[int]:
    """k local departure times (minutes after local midnight) for one airport.

    Each flight is sampled on its own. Once an hour has more flights than
    its expected share (k x hourly share), its weight is multiplied by DECAY
    for every extra flight, so departures rarely pile up while the overall
    hourly pattern stays the same.
    """
    base = hourly_weights(origin)
    expected = [b * k for b in base]
    picked = [0] * 24
    used: set[int] = set()
    times = []
    for _ in range(k):
        weights = [b * DECAY ** max(0.0, c - e) for b, c, e in zip(base, picked, expected)]
        hour = rng.choices(range(24), weights=weights)[0]
        picked[hour] += 1

        minute = hour * 60 + rng.randrange(60)
        for _ in range(60):              # avoid the exact same minute
            if minute not in used:
                break
            minute = hour * 60 + rng.randrange(60)
        used.add(minute)
        times.append(minute)
    return times


def assign_destinations(dest_counts: dict[str, int], times: list[int],
                        rng: random.Random) -> list[tuple[str, int]]:
    """Pair each departure time with a destination.

    Times are visited in order. A destination is picked with weight equal to
    the flights it still has left; if it already departed less than
    ROUTE_GAP minutes ago, the weight is multiplied by ROUTE_DECAY.
    Every destination still gets exactly dest_counts[d] flights.
    """
    left = dict(dest_counts)
    last: dict[str, int] = {}
    pairs = []
    for t in sorted(times):
        dests = [d for d, c in left.items() if c > 0]
        weights = [
            left[d] * (ROUTE_DECAY if d in last and t - last[d] < ROUTE_GAP else 1.0)
            for d in dests
        ]
        dest = rng.choices(dests, weights=weights)[0]
        left[dest] -= 1
        last[dest] = t
        pairs.append((dest, t))
    return pairs


def hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


# ---------------------------------------------------------------- main logic
def generate_flights(n: int = DEFAULT_N, seed: int = 0) -> list[Flight]:
    rng = random.Random(seed)
    airports = sorted(DAILY_DEPARTURES)

    # 1. flights per origin airport
    per_airport = allocate([DAILY_DEPARTURES[a] for a in airports], n, rng)

    drafts: list[tuple[int, str, str, int]] = []   # (utc_order, origin, dest, local_minute)
    for origin, k in zip(airports, per_airport):
        if k == 0:
            continue

        # 2. which destination each flight goes to
        dests = destinations(origin)
        counts = allocate([ROUTE_WEIGHTS.get((origin, d), 1.0) for d in dests], k, rng)
        dest_counts = dict(zip(dests, counts))

        # 3. departure times in local time (independent, with decaying weights)
        local_times = sample_local_times(origin, k, rng)

        # 4. match destinations to times, spreading out the same route
        for dest, local in assign_destinations(dest_counts, local_times, rng):
            utc_order = (local - UTC_OFFSET[origin] * 60)
            drafts.append((utc_order, origin, dest, local))

    # IDs follow the real (UTC) order of departures across all airports
    drafts.sort()
    return [Flight(f"F{i:03d}", o, d, hhmm(local)) for i, (_, o, d, local) in enumerate(drafts, 1)]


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