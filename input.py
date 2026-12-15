"""Data types the scheduler works on: Airport, Airplane and Input.

An Input is one problem instance. Build one with
    Input.generate(n=500, seed=0)    # sample n flights in memory
    Input.from_csv("flights.csv")    # read flights made by sampling.py

All times are minutes on one shared UTC axis (see build_input.py).
"""

from __future__ import annotations
from typing import List, Optional, Tuple

type time = float
type Gate = int


class Airport:
    name: str
    popularity: int
    planes: List[Airplane]
    gates: int
    gates_by_size: dict[str, int]
    gate_sizes: List[str]  # size of each gate, smallest first

    def __init__(
        self,
        name: str,
        gates: int,
        popularity: int = 0,
        gates_by_size: Optional[dict[str, int]] = None,
    ) -> None:
        self.name = name
        self.gates = gates
        self.popularity = popularity
        self.planes = []
        self.gates_by_size = gates_by_size if gates_by_size is not None else {"SMALL": gates}
        self.gate_sizes = [size for size, count in self.gates_by_size.items() for _ in range(count)]

    def __repr__(self) -> str:
        return f"Airport({self.name}, gates={self.gates})"


class Airplane:
    name: str
    route: Tuple[Airport, Airport]
    people: int

    departure_time: time
    preparation_time: time

    arrival_time: time
    cleanup_time: time

    arrival_weight: float # variable weight
    departure_weight: float # variable weight
    time_until_arrival: time

    aircraft: str  # "SMALL" | "LARGE" | "SUPER"
    seats: int

    def __init__(
        self,
        name: str,
        route: Tuple[Airport, Airport],
        people: int,
        departure_time: time,
        arrival_time: time,
        preparation_time: time,
        cleanup_time: time,
        aircraft: str = "SMALL",
        seats: int = 0,
    ) -> None:
        self.name = name
        self.route = route
        self.people = people
        self.departure_time = departure_time
        self.arrival_time = arrival_time
        self.preparation_time = preparation_time
        self.cleanup_time = cleanup_time
        self.time_until_arrival = self.arrival_time - self.preparation_time
        self.aircraft = aircraft
        self.seats = seats if seats else people

        self.departure_weight = float(people)
        self.arrival_weight = float(people)

    @property
    def flight_id(self) -> str:
        return self.name

    def __repr__(self) -> str:
        return f"Airplane({self.name}, {self.route[0].name}->{self.route[1].name})"


class Input:
    airports: List[Airport]
    airport_edges: List[List[bool]]  # airport_edges[i][j]: route airports[i] -> airports[j] exists
    airplanes: List[Airplane]

    def __init__(
        self,
        airports: Optional[List[Airport]] = None,
        airplanes: Optional[List[Airplane]] = None,
        airport_edges: Optional[List[List[bool]]] = None,
    ) -> None:
        self.airports = airports if airports is not None else []
        self.airplanes = airplanes if airplanes is not None else []
        self.airport_edges = airport_edges if airport_edges is not None else []

    @classmethod
    def generate(cls, n: int = 500, seed: int = 0) -> Input:
        """Sample n flights (sampling.py) and turn them into an Input."""
        from build_input import generate_input
        return generate_input(n, seed)

    @classmethod
    def from_csv(cls, path: str = "flights.csv") -> Input:
        """Read flights saved by `python sampling.py` and turn them into an Input."""
        from build_input import load_input
        return load_input(path)


if __name__ == '__main__':
    import sys

    n = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    i = Input.generate(n)

    print('Airports:')
    for ap in i.airports:
        print(f'{ap.name}: {ap.gates} gates {ap.gates_by_size}')

    print('Airplanes:')
    for ap in i.airplanes:
        print(ap.name, ap.route[0].name, '->', ap.route[1].name,
              f'dep {ap.departure_time} arr {ap.arrival_time}', ap.aircraft, ap.people)
