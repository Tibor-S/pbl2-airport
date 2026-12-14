from __future__ import annotations
from typing import Dict, List, Tuple
from gates import GATES
from flight_times import FLIGHT_TIMES
import csv
import random

type time = float
type Gate = int

class Airport:
    name: str
    popularity: int
    planes: List[Airplane]
    gates: int

    def __init__(self, name: str, gates: int) -> None:
        self.name = name
        self.gates = gates
        self.popularity = 0
        self.planes = []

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

    def __init__(
        self, 
        name,
        route,
        people,
        departure_time,
        arrival_time,
        preparation_time,
        cleanup_time
    ) -> None:
        self.name = name
        self.route = route
        self.people = people
        self.departure_time = departure_time
        self.arrival_time = arrival_time
        self.preparation_time = preparation_time
        self.cleanup_time = cleanup_time
        self.time_until_arrival = self.arrival_time - self.preparation_time

        self.departure_weight = people
        self.arrival_weight = people


class Input:
    airports: List[Airport]
    airplanes: List[Airplane]

    def __init__(self):
        self.airports = []
        self.airplanes = []

        for port, gates in GATES.items():
            total_gates = 0
            for _, c in gates.items():
                total_gates += c

            self.airports.append(Airport(port, total_gates))
            
        with open('flights.csv', 'r') as f:
            cf = csv.DictReader(f)
            count = 25 #cf.line_num
            i = 0
            for r in cf.reader:
                if i == 0:
                    i += 1
                    continue
                if i >= count:
                    break
                name = r[0]
                src = Airport('null', 0)
                dst = Airport('null', 0)
                for ap in self.airports:
                    if ap.name == r[1]:
                        src = ap
                    if ap.name == r[2]:
                        dst = ap

                dep_time_str = r[3].split(':')
                dep_time = float(dep_time_str[0]) + float(dep_time_str[1]) / 60
                arr_time = dep_time + FLIGHT_TIMES[(src.name, dst.name)] / 60

                airplane = Airplane(name, (src, dst), int(400 * random.random()), dep_time, arr_time, 1.0, 1.0)

                self.airplanes.append(airplane)

                i += 1


                


if __name__ == '__main__':
    i = Input()

    print('Airports:')
    for ap in i.airports:
        print(ap.name)

    for ap in i.airplanes:
        print(ap.name, ap.route[0].name, '->', ap.route[1].name, ap.departure_weight)