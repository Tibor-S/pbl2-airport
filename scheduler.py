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
        airport = self.airport
        # Work on a copy: the shared lookup must stay intact for later iterations.
        remaining = sorted(self.sample_lookup.airport[airport], key=lambda a: a.get_available_time())
        schedule = Schedule()

        for gate in range(airport.gates):
            if len(remaining) == 0:
                break

            chosen = self.best_for_one_gate(remaining)

            for sample in chosen:
                if sample.departing():
                    schedule.departures.append((sample, gate))
                else:
                    schedule.arrivals.append((sample, gate))

            chosen_ids = set(map(id, chosen))
            remaining = [a for a in remaining if id(a) not in chosen_ids]

        self.schedule = schedule

    @staticmethod
    def best_for_one_gate(samples: List[AirplaneSample]) -> List[AirplaneSample]:
        """Weighted Interval Scheduling for one gate.

        samples must be sorted by end time (get_available_time).
        Returns the max-weight set of non-overlapping samples.
        """
        n = len(samples)
        ends = [a.get_available_time() for a in samples]

        # p[j]: number of samples among the first j that end before sample j starts
        p = [0] * n
        for j in range(n):
            p[j] = bisect_left(ends, samples[j].get_required_time(), hi=j)

        # optimal[k]: best total weight using only the first k samples
        optimal = [0.0] * (n + 1)
        for j in range(n):
            take = samples[j].get_weight() + optimal[p[j]]
            optimal[j + 1] = max(optimal[j], take)

        chosen: List[AirplaneSample] = []
        k = n
        while k > 0:
            j = k - 1
            if samples[j].get_weight() + optimal[p[j]] > optimal[k - 1]:
                chosen.append(samples[j])
                k = p[j]
            else:
                k -= 1
        chosen.reverse()
        return chosen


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

    def schedule(self, max_iterations: int = 100) -> Dict[Airport, Schedule]:
        for i in range(max_iterations):
            for _, scheduler in self.airport_scheduler.items():
                scheduler.reschedule()

            # Which airplanes got a gate at their origin / destination
            departed: Set[Airplane] = set()
            arrived: Set[Airplane] = set()
            for _, scheduler in self.airport_scheduler.items():
                departed.update(sample.airplane for sample, _ in scheduler.schedule.departures)
                arrived.update(sample.airplane for sample, _ in scheduler.schedule.arrivals)

            adjusted = False
            for airplane, (departing, arriving) in self.sample_lookup.airplane.items():
                if airplane in arrived and airplane not in departed:
                    adjusted = True
                    departing.set_weight(departing.get_weight() * self.lagr_coefficient)
                    arriving.set_weight(arriving.get_weight() / self.lagr_coefficient)
                elif airplane in departed and airplane not in arrived:
                    adjusted = True
                    arriving.set_weight(arriving.get_weight() * self.lagr_coefficient)
                    departing.set_weight(departing.get_weight() / self.lagr_coefficient)

            self.iterations = i + 1
            if not adjusted:
                break

        return {airport: scheduler.schedule for airport, scheduler in self.airport_scheduler.items()}
