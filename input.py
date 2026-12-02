from typing import Dict, List, Tuple
from datetime import time

type Gate = int
type Airplane = None # type: ignore placeholder

class Airport:
    name: str
    popularity: int
    planes: List[Airplane]

class Airplane:
    route: Tuple[Airport, Airport]
    time_until_arrival: time
    departure_window: Tuple[time, time]
    arrival_window: Tuple[time, time]
    weight: float

class Input:
    airports: List[Airport]
    airport_edges: List[List[bool]]
    airplanes: List[Airplane]
