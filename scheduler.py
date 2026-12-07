from input import Input, Airport, Gate, Airplane, time
from typing import Dict, List, Self, Tuple, Set
from bisect import bisect_left


class AirplaneSample:
    airport: Airport
    airplane: Airplane
    
    tim: time
    holdup_time: time
    weight: float

    def __init__(self, airport: Airport, airplane: Airplane):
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

    @classmethod
    def pair(cls, airplane: Airplane):
        return (cls(airplane.route[0], airplane), cls(airplane.route[1], airplane))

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


        ### DONE: Lookup table for airplane samples Airplane -> (departing | arriving) -> Sample
        sample_lookup: Dict[Airplane, Tuple[AirplaneSample, AirplaneSample]] = {} # Airplane -> (departing ap. arriving ap)
        for airplane in input.airplanes:
            sample_lookup[airplane] = AirplaneSample.pair(airplane)

        ### Done: Iterate lagrangian
        for i in range(100):
            airport_schedules: Dict[Airport, Schedule] = {}

            for airport in input.airports:
                ### DONE: Change samples initialization to fit sample_lookup
                samples = list(map(
                    lambda a: sample_lookup[a][0] if a.route[0] == airport else sample_lookup[a][1],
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

                    ### Done: Reconstruct arrivals and departures from optimal
                    airport_schedules[airport] = self.reconstruct_opt(gate, previous_dict, optimal[gate][-1][1])

            adjusted = False
            for airport, schedule in airport_schedules.items():
                ### Done: Adjust sample_lookup with lagrangian

                for arr_sample, _ in schedule.arrivals:
                    airplane = arr_sample.airplane
                    departing_schedule = airport_schedules[airplane.route[0]].departures
                    if not airplane in departing_schedule:
                        adjusted = True
                        departing, arriving = sample_lookup[airplane]
                        departing.weight *= self.lagr_coeffcient
                        arriving.weight /= self.lagr_coeffcient

                for dep_sample, _ in schedule.arrivals:
                    airplane = dep_sample.airplane
                    arriving_schedule = airport_schedules[airplane.route[1]].arrivals
                    if not airplane in arriving_schedule:
                        adjusted = True
                        departing, arriving = sample_lookup[airplane]
                        arriving.weight *= self.lagr_coeffcient
                        departing.weight /= self.lagr_coeffcient

            if not adjusted:
                break

            return airport_schedules


    @classmethod
    def reconstruct_opt(cls, gate: int, previous_dict: List[Dict[AirplaneSample, AirplaneSample|None]], current: AirplaneSample|None) -> Schedule:
        if current == None:
            return Schedule()
        elif current.airport == current.airplane.route[0]:
            schedule = cls.reconstruct_opt(gate, previous_dict, previous_dict[gate][current])
            schedule.departures.append((current, gate))
            return schedule
        else:
            schedule = cls.reconstruct_opt(gate, previous_dict, previous_dict[gate][current])
            schedule.arrivals.append((current, gate))
            return schedule



        
                    




