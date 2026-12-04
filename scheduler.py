from input import Input, Airport, Gate, Airplane, time
from typing import Dict, List, Self, Tuple
from bisect import bisect_left


class AirplaneSample:
    airport: Airport
    airplane: Airplane
    
    tim: time
    holdup_time: time
    weight: float

    def __init__(self, airport: Airport, airplane: Airplane) -> None:
        self.airport = airport
        self.airplane = airplane
        if airplane.route[0] == airport:
            self.tim = airplane.departure_time
            self.holdup_time = airplane.preparation_time
            self.weight = airplane.departure_weight
        else:
            self.tim = airplane.arrival_time
            self.holdup_time = airplane.cleanup_time
            self.weight = airplane.arrival_weight

class Schedule:
    arrivals: List[Tuple[AirplaneSample, Gate]]
    departures: List[Tuple[AirplaneSample, Gate]]

class Scheduler:
    lagr_coeffcient: float
    input: Input

    def __init__(self, input: Input, lagr_coefficient: float = 2.0) -> None:
        self.input = input
        self.lagr_coefficient = lagr_coefficient

    def schedule(self):
        input = self.input


        ### TODO: Lookup table for airplane samples Airplane -> (departing | arriving) -> Sample
        sample_lookup = None

        airport_schedules: Dict[Airport, Schedule] = {}

        for airport in input.airports:
            ### TODO: Change samples initialization to fit sample_lookup
            samples = list(map(
                lambda a: AirplaneSample(airport, a),
                filter(
                    lambda a: a.route[0] == airport or a.route[1] == airport,
                    input.airplanes
                )
            ))
            samples.sort(key=lambda aps: aps.tim)


            optimal: List[List[Tuple[float, AirplaneSample|None]]] = [[(0.0, None) for _ in samples] for _ in range(airport.gates)]
            previous_dict: List[Dict[AirplaneSample, AirplaneSample|None]] = [{} for _ in range(airport.gates)]

            for gate in range(airport.gates):
                if len(samples) == 0:
                    break

                optimal[gate][0] = (samples[0].weight, samples[0])

                previous_dict[gate][samples[0]] = None

                for j in range(1, len(samples)):
                    previous_j = bisect_left(
                        samples[:j], 
                        samples[j].tim - samples[j].holdup_time, 
                        key=lambda a: a.tim
                    )
                    previous = samples[previous_j]
                    if previous_j == 0 and previous.tim <= samples[j].tim - samples[j].holdup_time:
                        weight = samples[j].weight + optimal[gate][j-1][0]
                    else:
                        previous = None
                        weight = samples[j].weight

                    previous_dict[gate][samples[j]] = previous

                    if weight > optimal[gate][j-1][0]:
                        optimal[gate][j] = (weight, samples[j])
                    else:
                        optimal[gate][j] = optimal[gate][j-1]

                ### Remove chosen from samples
                current = optimal[gate][-1][1]
                while current != None:
                    samples.remove(current)
                    current = previous_dict[gate][current]


        ### TODO: Reconstruct arrivals and departures from optimal


        for airport, schedule in airport_schedules.items():
            ### TODO: Adjust sample_lookup with lagrangian
            pass

    ### TODO: Iterate lagrangian




        
                    




