from typing import Dict, List, Tuple

type time = float
type Gate = int
type Airplane = None # type: ignore placeholder

class Airport:
    name: str
    popularity: int
    planes: List[Airplane]
    gates: int

class Airplane:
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
        route,
        people,
        departure_time,
        arrival_time,
        preparation_time,
    ) -> None:

        self.route = route
        self.people = people
        self.departure_time = departure_time
        self.arrival_time = arrival_time
        self.preparation_time = preparation_time
        self.time_until_arrival = self.arrival_time - self.preparation_time

        self.weight = self.people

class Input:
    airports: List[Airport]
    airport_edges: List[List[bool]]
    airplanes: List[Airplane]


