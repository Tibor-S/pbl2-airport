"""Sort generated flights and show times as HH:MM for easier reading.

Order: origin airport -> departure time -> flight time.
Times in the output are HH:MM (UTC). "+1" means the next day.
dep_local is the scheduled departure in the origin's local time.

Usage:  python sort_flights.py --in flights.csv --out flights_by_origin.csv
"""

import argparse
import csv

from flight_times import flight_time
from departure_distribution import UTC_OFFSET


def hhmm(minutes: int) -> str:
    """UTC minutes -> 'HH:MM', with '+1' if it falls on the next day."""
    day, m = divmod(minutes, 1440)
    text = f"{m // 60:02d}:{m % 60:02d}"
    return text + (f" +{day}" if day else "")


def sort_by_origin(rows: list[dict]) -> list[dict]:
    """Sort by origin, then earliest departure, then flight time."""
    return sorted(
        rows,
        key=lambda r: (
            r["origin"],
            int(r["earliest_dep"]),
            flight_time(r["origin"], r["destination"]),
        ),
    )


def readable(row: dict) -> dict:
    dep = int(row["earliest_dep"])
    local = (dep + UTC_OFFSET[row["origin"]] * 60) % 1440
    return {
        "flight_id": row["flight_id"],
        "origin": row["origin"],
        "destination": row["destination"],
        "dep_utc": hhmm(dep),
        "latest_dep_utc": hhmm(int(row["latest_dep"])),
        "dep_local": hhmm(local),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--in", dest="src", default="flights.csv", help="input CSV")
    parser.add_argument("--out", default="flights_by_origin.csv", help="output CSV")
    args = parser.parse_args()

    with open(args.src, newline="") as f:
        rows = list(csv.DictReader(f))

    result = [readable(r) for r in sort_by_origin(rows)]
    with open(args.out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(result[0]))
        writer.writeheader()
        writer.writerows(result)

    print(f"{len(rows)} flights sorted -> {args.out}")