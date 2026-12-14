"""Sort generated flights for easier reading.

Order: origin airport -> departure time (dep_local) -> flight time.

Usage:  python sort_flight.py --in flights.csv --out flights_by_origin.csv
"""

import argparse
import csv

from flight_times import flight_time


def sort_by_origin(rows: list[dict]) -> list[dict]:
    """Sort by origin, then local departure time, then flight time."""
    return sorted(
        rows,
        key=lambda r: (
            r["origin"],
            r["dep_local"],   # "HH:MM" sorts correctly as text
            flight_time(r["origin"], r["destination"]),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0]) # type: ignore
    parser.add_argument("--in", dest="src", default="flights.csv", help="input CSV")
    parser.add_argument("--out", default="flights_by_origin.csv", help="output CSV")
    args = parser.parse_args()

    with open(args.src, newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)

    with open(args.out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields) # type: ignore
        writer.writeheader()
        writer.writerows(sort_by_origin(rows))

    print(f"{len(rows)} flights sorted -> {args.out}")