from input import Input, Airport, Gate, Airplane, time
from typing import Dict, List, Self, Tuple, Set
from bisect import bisect_left


class AirplaneSample:
    airport: Airport
    airplane: Airplane

    def __init__(self, airport: Airport, airplane: Airplane):
        self.airport = airport
        self.airplane = airplane

    @classmethod
    def pair(cls, airplane: Airplane):
        return (cls(airplane.route[0], airplane), cls(airplane.route[1], airplane))

    def departing(self):
        return self.airplane.route[0] == self.airport
    
    def arriving(self):
        return not self.departing()

    def get_time(self):
        return self.airplane.departure_time if self.departing() else self.airplane.arrival_time

    def set_time(self, tim: time):
        if self.departing():
            self.airplane.departure_time = tim
        else:
            self.airplane.arrival_time = tim

    def get_holdup_time(self):
        return self.airplane.preparation_time if self.departing() else self.airplane.cleanup_time

    def set_holdup_time(self, holdup_time: time):
        if self.departing():
            self.airplane.preparation_time = holdup_time
        else:
            self.airplane.cleanup_time = holdup_time

    def get_weight(self):
        return self.airplane.departure_weight if self.departing() else self.airplane.arrival_weight

    def set_weight(self, weight: float):
        if self.departing():
            self.airplane.departure_weight = weight
        else:
            self.airplane.arrival_weight = weight

    def get_available_time(self):
        if self.departing():
            return self.get_time()
        else:
            return self.get_time() + self.get_holdup_time()

    def get_required_time(self):
        if self.departing():
            return self.get_time() - self.get_holdup_time()
        else:
            return self.get_time()


class Schedule:
    arrivals: List[Tuple[AirplaneSample, Gate]]
    departures: List[Tuple[AirplaneSample, Gate]]

    def __init__(self) -> None:
        self.arrivals = []
        self.departures = []

class SampleLookup:
    airport: Dict[Airport, List[AirplaneSample]]
    airplane: Dict[Airplane, Tuple[AirplaneSample, AirplaneSample]]

    def __init__(self, input: Input) -> None:
        self.airplane = {}
        for airplane in input.airplanes:
            self.airplane[airplane] = AirplaneSample.pair(airplane)

        self.airport = {}
        for airport in input.airports:
            samples = list(map(
                lambda a: self.airplane[a][0] if a.route[0] == airport else self.airplane[a][1],
                filter(
                    lambda a: a.route[0] == airport or a.route[1] == airport,
                    input.airplanes
                )
            ))
            samples.sort(key=lambda aps: aps.get_required_time())
            self.airport[airport] = samples


class WIScheduler:
    airport: Airport
    sample_lookup: SampleLookup
    schedule: Schedule

    def __init__(self, airport: Airport, sample_lookup: SampleLookup) -> None:
        self.airport = airport
        self.sample_lookup = sample_lookup
        self.schedule = Schedule()

    def reschedule(self):
        airport, samples = self.airport, self.sample_lookup.airport[self.airport]

        optimal: List[List[Tuple[float, AirplaneSample|None]]] = [[(0.0, None) for _ in samples] for _ in range(airport.gates)]
        previous_dict: List[Dict[AirplaneSample, AirplaneSample|None]] = [{} for _ in range(airport.gates)]

        for gate in range(airport.gates):
            if len(samples) == 0:
                break

            optimal[gate][0] = (samples[0].get_weight(), samples[0])

            previous_dict[gate][samples[0]] = None

            for j in range(1, len(samples)):
                previous_j = bisect_left(
                    samples, 
                    samples[j].get_required_time(), 
                    hi=j,
                    key=lambda a: a.get_available_time()
                )
                if previous_j == 0 :
                    previous = None
                    weight = samples[j].get_weight()
                else:
                    previous = samples[previous_j-1]
                    weight = samples[j].get_weight() + optimal[gate][j-1][0]

                previous_dict[gate][samples[j]] = previous

                if weight > optimal[gate][j-1][0]:
                    optimal[gate][j] = (weight, samples[j])
                else:
                    optimal[gate][j] = optimal[gate][j-1]

            current = optimal[gate][-1][1]
            while current != None:
                samples.remove(current)
                current = previous_dict[gate][current]

            self.schedule = self.reconstruct_opt(gate, previous_dict, optimal[gate][-1][1])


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


class LagrScheduler:
    airport_scheduler: Dict[Airport, WIScheduler]
    sample_lookup: SampleLookup
    lagr_coefficient: float

    def __init__(self, input: Input, lagr_coefficient = 2.0) -> None:
        self.airport_scheduler = {}
        self.sample_lookup = SampleLookup(input)
        self.lagr_coefficient = lagr_coefficient
        for airport in self.sample_lookup.airport.keys():
            self.airport_scheduler[airport] = WIScheduler(airport, self.sample_lookup)

    def schedule(self):
        for i in range(1000):
            for _, scheduler in self.airport_scheduler.items():
                scheduler.reschedule()

            adjusted = False
            for _, scheduler in self.airport_scheduler.items():
                schedule = scheduler.schedule

                for arr_sample, _ in schedule.arrivals:
                    airplane = arr_sample.airplane
                    departing_schedule = self.airport_scheduler[airplane.route[0]].schedule.departures
                    if not airplane in departing_schedule:
                        adjusted = True
                        departing, arriving = self.sample_lookup.airplane[airplane]
                        departing.set_weight(departing.get_weight() * self.lagr_coefficient)
                        arriving.set_weight(arriving.get_weight() / self.lagr_coefficient)

                for dep_sample, _ in schedule.arrivals:
                    airplane = dep_sample.airplane
                    arriving_schedule = self.airport_scheduler[airplane.route[1]].schedule.arrivals
                    if not airplane in arriving_schedule:
                        adjusted = True
                        departing, arriving = self.sample_lookup.airplane[airplane]
                        arriving.set_weight(arriving.get_weight() * self.lagr_coefficient)
                        departing.set_weight(departing.get_weight() / self.lagr_coefficient)

            if not adjusted:
                break
