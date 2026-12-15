import args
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

        self.rem_incomplete_routes()

        return {airport: scheduler.schedule for airport, scheduler in self.airport_scheduler.items()}

    def rem_incomplete_routes(self):
        departed: Set[Airplane] = set()
        arrived: Set[Airplane] = set()
        for _, scheduler in self.airport_scheduler.items():
            departed.update(sample.airplane for sample, _ in scheduler.schedule.departures)
            arrived.update(sample.airplane for sample, _ in scheduler.schedule.arrivals)
        incomplete = departed ^ arrived
        for _, scheduler in self.airport_scheduler.items():
            s = scheduler.schedule
            s.arrivals = list(filter(lambda a: not a[0].airplane in incomplete, s.arrivals))
            s.departures = list(filter(lambda a: not a[0].airplane in incomplete, s.departures))
            
class BruteForceAirportResult:
    airport: Airport
    schedule: Schedule

    def __init__(self, airport: Airport) -> None:
        self.airport = airport
        self.schedule = Schedule()


class BruteForceScheduler:
    """Exact optimum by trying every subset of airplanes.

    An airplane counts only if it gets a gate both at its origin (departure)
    and at its destination (arrival). The goal is to maximise the total
    number of people on the airplanes that fly.

    A set of airplanes fits at an airport if, at every moment, the number of
    gate intervals in use is at most airport.gates (intervals are
    [required_time, available_time], touching counts as overlap, same as
    WIScheduler). Exponential: only use it on small inputs.
    """
    airport_scheduler: Dict[Airport, BruteForceAirportResult]
    sample_lookup: SampleLookup
    best_weight: float
    best_airplanes: List[Airplane]
    max_airplanes: int

    def __init__(self, input: Input, max_airplanes: int = 30) -> None:
        self.input = input
        self.sample_lookup = SampleLookup(input)
        self.max_airplanes = max_airplanes
        self.airport_scheduler = {a: BruteForceAirportResult(a) for a in input.airports}
        self.best_weight = 0.0
        self.best_airplanes = []

    def schedule(self) -> Dict[Airport, Schedule]:
        airplanes = sorted(self.input.airplanes, key=lambda a: a.people, reverse=True)
        if len(airplanes) > self.max_airplanes:
            raise ValueError(
                f"{len(airplanes)} airplanes is too many for brute force "
                f"(2^{len(airplanes)} subsets). Raise max_airplanes if you mean it."
            )

        # suffix[i]: people on airplanes[i:], used to skip branches that can't win
        suffix = [0.0] * (len(airplanes) + 1)
        for i in range(len(airplanes) - 1, -1, -1):
            suffix[i] = suffix[i + 1] + airplanes[i].people

        used: Dict[Airport, List[Tuple[time, time]]] = {a: [] for a in self.input.airports}
        chosen: List[Airplane] = []
        self.best_weight, self.best_airplanes = 0.0, []

        # Depth-first search with an explicit stack instead of recursion.
        # ("visit", i, weight): decide airplanes[i], `weight` people chosen so far.
        # ("undo", i, 0.0): take airplanes[i] back out after its "flies" branch.
        stack: List[Tuple[str, int, float]] = [("visit", 0, 0.0)]
        while stack:
            action, i, weight = stack.pop()

            if action == "undo":
                origin, destination = airplanes[i].route
                chosen.pop()
                used[destination].pop()
                used[origin].pop()
                continue

            if weight > self.best_weight:
                self.best_weight, self.best_airplanes = weight, list(chosen)
            if i == len(airplanes) or weight + suffix[i] <= self.best_weight:
                continue

            airplane = airplanes[i]
            departing, arriving = self.sample_lookup.airplane[airplane]
            dep = (departing.get_required_time(), departing.get_available_time())
            arr = (arriving.get_required_time(), arriving.get_available_time())
            origin, destination = airplane.route

            # Pushed in reverse order: "flies" runs first, then undo, then "does not fly".
            stack.append(("visit", i + 1, weight))              # airplane does not fly
            if self.fits(used[origin], dep, origin.gates) and self.fits(used[destination], arr, destination.gates):
                used[origin].append(dep)
                used[destination].append(arr)
                chosen.append(airplane)
                stack.append(("undo", i, 0.0))
                stack.append(("visit", i + 1, weight + airplane.people))   # airplane flies

        for airport, result in self.airport_scheduler.items():
            result.schedule = self.assign_gates(airport, self.best_airplanes)
        return {airport: r.schedule for airport, r in self.airport_scheduler.items()}

    @staticmethod
    def fits(intervals: List[Tuple[time, time]], new: Tuple[time, time], gates: int) -> bool:
        """True if adding new keeps the overlap at every moment <= gates.

        The most intervals overlap at the start of one of them, so it is
        enough to count at new's start and at starts that fall inside new.
        """
        start, end = new
        points = [start] + [s for s, _ in intervals if start <= s <= end]
        for p in points:
            overlap = 1 + sum(1 for s, e in intervals if s <= p <= e)
            if overlap > gates:
                return False
        return True

    def assign_gates(self, airport: Airport, flying: List[Airplane]) -> Schedule:
        """Give each chosen sample at this airport a gate number.

        Samples are handled in order of start time and each takes the first
        gate that is free again; for intervals this never needs more gates
        than the largest overlap, which fits() kept <= airport.gates.
        """
        flying_set = set(flying)
        samples: List[AirplaneSample] = [
            s for s in self.sample_lookup.airport[airport] if s.airplane in flying_set
        ]
        samples.sort(key=lambda s: s.get_required_time())

        gate_free_after: List[time] = []   # end time of the last sample on each gate
        schedule = Schedule()
        for s in samples:
            gate = next(
                (g for g, end in enumerate(gate_free_after) if end < s.get_required_time()),
                len(gate_free_after),
            )
            if gate == len(gate_free_after):
                gate_free_after.append(s.get_available_time())
            else:
                gate_free_after[gate] = s.get_available_time()

            if s.departing():
                schedule.departures.append((s, gate))
            else:
                schedule.arrivals.append((s, gate))
        return schedule