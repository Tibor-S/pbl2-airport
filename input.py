from typing import Dict, List, Tuple
from datetime import time

type Gate = int

class Airport:
    name: str
    popularity: int


class Airplane:
    route: Tuple[Airport, Airport]
    time_until_arrival: time
    departure_window: Tuple[time, time]
    arrival_window: Tuple[time, time]

class Input:
    airports: List[Tuple[Airport, Gate]]
    planes: List[Airplane]
