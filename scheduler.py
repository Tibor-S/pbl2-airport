from input import Input, Airport, Gate, Airplane, time
from gates import can_use
from typing import Any, Dict, List, Optional, Tuple, Set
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

            gate_size = airport.gate_sizes[gate]
            fitting = [a for a in remaining if can_use(gate_size, a.airplane.aircraft)]
            chosen = self.best_for_one_gate(fitting)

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
    iterations: int
    best_score: int

    def __init__(self, input: Input, lagr_coefficient = 2.0) -> None:
        self.input = input
        self.airport_scheduler = {}
        self.sample_lookup = SampleLookup(input)
        self.lagr_coefficient = lagr_coefficient
        self.iterations = 0
        self.best_score = 0
        for airport in self.sample_lookup.airport.keys():
            self.airport_scheduler[airport] = WIScheduler(airport, self.sample_lookup)

    def reset_weights(self) -> None:
        for airplane in self.input.airplanes:
            airplane.departure_weight = float(airplane.people)
            airplane.arrival_weight = float(airplane.people)

    def schedule(self, max_iterations: int = 100) -> Dict[Airport, Schedule]:
        self.reset_weights()
        best: Dict[Airport, Schedule] = {}
        self.best_score = -1

        for i in range(max_iterations):
            for _, scheduler in self.airport_scheduler.items():
                scheduler.reschedule()

            # Which airplanes got a gate at their origin / destination
            departed: Set[Airplane] = set()
            arrived: Set[Airplane] = set()
            for _, scheduler in self.airport_scheduler.items():
                departed.update(sample.airplane for sample, _ in scheduler.schedule.departures)
                arrived.update(sample.airplane for sample, _ in scheduler.schedule.arrivals)

            # Keep the best round: people on airplanes that got a gate at both ends
            score = sum(airplane.people for airplane in departed & arrived)
            if score > self.best_score:
                self.best_score = score
                best = {airport: scheduler.schedule for airport, scheduler in self.airport_scheduler.items()}

            # The step shrinks every round (2, 1.5, 1.33, ... for coefficient 2),
            # so weights settle instead of flipping back and forth forever.
            step = 1 + (self.lagr_coefficient - 1) / (i + 1)

            adjusted = False
            for airplane, (departing, arriving) in self.sample_lookup.airplane.items():
                if airplane in arrived and airplane not in departed:
                    adjusted = True
                    departing.set_weight(departing.get_weight() * step)
                    arriving.set_weight(arriving.get_weight() / step)
                elif airplane in departed and airplane not in arrived:
                    adjusted = True
                    arriving.set_weight(arriving.get_weight() * step)
                    departing.set_weight(departing.get_weight() / step)

            self.iterations = i + 1
            if not adjusted:
                break

        for airport, scheduler in self.airport_scheduler.items():
            scheduler.schedule = best.get(airport, Schedule())
        self.rem_incomplete_routes()
        self.reset_weights()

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


# (required_time, available_time, aircraft size) of one gate visit
type GateUse = Tuple[time, time, str]

class BruteForceScheduler:
    """Exact optimum by trying every subset of airplanes.

    An airplane counts only if it gets a gate both at its origin (departure)
    and at its destination (arrival). The goal is to maximise the total
    number of people on the airplanes that fly.

    A set of airplanes fits at an airport if every gate visit can be put on
    a gate that is big enough (gates.can_use) and no two visits on one gate
    overlap (intervals are [required_time, available_time], touching counts
    as overlap, same as WIScheduler). Exponential: only use it on small inputs.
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

    def schedule(self, start_from: Optional[List[Airplane]] = None) -> Dict[Airport, Schedule]:
        """start_from: optional airplanes of a valid schedule (e.g. LagrScheduler's).
        The search only looks for something better, so a good start is much faster."""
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

        # used[airport]: gate visits of the chosen airplanes, gates[airport]: the gate of each
        used: Dict[Airport, List[GateUse]] = {a: [] for a in self.input.airports}
        gates: Dict[Airport, List[int]] = {a: [] for a in self.input.airports}
        chosen: List[Airplane] = []
        self.best_weight, self.best_airplanes = 0.0, []
        if start_from:
            self.best_weight, self.best_airplanes = float(sum(a.people for a in start_from)), list(start_from)

        # Depth-first search with an explicit stack instead of recursion.
        # ("visit", i, weight, blocked): decide airplanes[i], `weight` people chosen so far.
        #     blocked: bitmask of airplanes that can no longer fit (adding planes
        #     never makes room, so once blocked they stay blocked further down).
        # ("undo", i, 0.0, old): take airplanes[i] back out after its "flies" branch;
        #     old holds the gate lists to put back if adding it moved other planes.
        stack: List[Tuple[str, int, float, Any]] = [("visit", 0, 0.0, 0)]
        while stack:
            action, i, weight, old = stack.pop()
            if action == "undo":
                origin, destination = airplanes[i].route
                chosen.pop()
                for airport, old_gates in ((destination, old[1]), (origin, old[0])):
                    used[airport].pop()
                    if old_gates is not None:
                        gates[airport] = old_gates
                    else:
                        gates[airport].pop()
                continue

            if weight > self.best_weight:
                self.best_weight, self.best_airplanes = weight, list(chosen)
            if i == len(airplanes) or weight + suffix[i] <= self.best_weight:
                continue

            # Upper bound: people on the remaining airplanes that still fit on their own
            blocked: int = old
            bound = weight
            for j in range(i, len(airplanes)):
                if blocked >> j & 1:
                    continue
                if self.fits_now(airplanes[j], used, gates):
                    bound += airplanes[j].people
                else:
                    blocked |= 1 << j
            if bound <= self.best_weight or blocked >> i & 1:
                if bound > self.best_weight:
                    stack.append(("visit", i + 1, weight, blocked))   # airplane i can't fly
                continue

            airplane = airplanes[i]
            departing, arriving = self.sample_lookup.airplane[airplane]
            dep = (departing.get_required_time(), departing.get_available_time(), airplane.aircraft)
            arr = (arriving.get_required_time(), arriving.get_available_time(), airplane.aircraft)
            origin, destination = airplane.route

            # Pushed in reverse order: "flies" runs first, then undo, then "does not fly".
            stack.append(("visit", i + 1, weight, blocked))           # airplane does not fly
            dep_gates = self.place(used[origin], gates[origin], dep, origin)
            if dep_gates is None:
                continue
            arr_gates = self.place(used[destination], gates[destination], arr, destination)
            if arr_gates is None:
                continue

            old_gates = []
            for airport, use, new_gates in ((origin, dep, dep_gates), (destination, arr, arr_gates)):
                used[airport].append(use)
                if isinstance(new_gates, int):          # placed without moving anyone
                    gates[airport].append(new_gates)
                    old_gates.append(None)
                else:                                   # had to move planes between gates
                    old_gates.append(gates[airport])
                    gates[airport] = new_gates
            chosen.append(airplane)
            stack.append(("undo", i, 0.0, (old_gates[0], old_gates[1])))
            stack.append(("visit", i + 1, weight + airplane.people, blocked))   # airplane flies

        for airport, result in self.airport_scheduler.items():
            result.schedule = self.assign_gates(airport, self.best_airplanes)
        return {airport: r.schedule for airport, r in self.airport_scheduler.items()}

    def fits_now(self, airplane: Airplane, used: Dict[Airport, List[GateUse]], gates: Dict[Airport, List[int]]) -> bool:
        """True if airplane could be added to the current choice on its own."""
        departing, arriving = self.sample_lookup.airplane[airplane]
        origin, destination = airplane.route
        dep = (departing.get_required_time(), departing.get_available_time(), airplane.aircraft)
        arr = (arriving.get_required_time(), arriving.get_available_time(), airplane.aircraft)
        return (self.place(used[origin], gates[origin], dep, origin) is not None
                and self.place(used[destination], gates[destination], arr, destination) is not None)

    @classmethod
    def place(cls, uses: List[GateUse], gate_of: List[int], new: GateUse, airport: Airport) -> Optional[int | List[int]]:
        """Find room for new at airport, next to uses (which sit on gates gate_of).

        Returns a gate number if new fits on a gate without moving anyone,
        a whole new gate list (for uses + [new]) if planes had to be moved,
        or None if it does not fit at all.
        """
        start, end, size = new
        for g, gate_size in enumerate(airport.gate_sizes):
            if not can_use(gate_size, size):
                continue
            if all(gate_of[k] != g or e < start or end < s for k, (s, e, _) in enumerate(uses)):
                return g
        return cls.gate_assignment(uses + [new], airport.gate_sizes)

    @staticmethod
    def gate_assignment(uses: List[GateUse], gate_sizes: List[str]) -> Optional[List[int]]:
        """A gate for every use (big enough, no overlaps), or None if there is none.

        Backtracking over uses in start order. Two gates of the same size that
        are free from the same time are interchangeable, so only one is tried.
        """
        order = sorted(range(len(uses)), key=lambda k: uses[k][0])
        busy_until: List[Optional[time]] = [None] * len(gate_sizes)   # None = never used
        gate_of: List[int] = [-1] * len(uses)

        # Explicit stack again: (position in order, next gate to try there)
        pos, next_gate = 0, 0
        undo: List[Tuple[int, Optional[time]]] = []   # (gate, its busy_until before)
        while 0 <= pos < len(order):
            start, end, size = uses[order[pos]]
            tried = set()
            placed = False
            for g in range(next_gate, len(gate_sizes)):
                free = busy_until[g] is None or busy_until[g] < start # type: ignore
                key = (gate_sizes[g], busy_until[g] if busy_until[g] is None or busy_until[g] >= start else "free") # type: ignore
                if not free or not can_use(gate_sizes[g], size) or key in tried:
                    continue
                tried.add(key)
                undo.append((g, busy_until[g]))
                busy_until[g] = end
                gate_of[order[pos]] = g
                pos, next_gate, placed = pos + 1, 0, True
                break
            if not placed:
                # back up: free the previous use's gate and try the gate after it
                if not undo:
                    return None
                pos -= 1
                g, before = undo.pop()
                busy_until[g] = before
                next_gate = g + 1
        return gate_of

    def assign_gates(self, airport: Airport, flying: List[Airplane]) -> Schedule:
        """Give each chosen sample at this airport a gate number."""
        flying_set = set(flying)
        samples: List[AirplaneSample] = [
            s for s in self.sample_lookup.airport[airport] if s.airplane in flying_set
        ]
        uses = [(s.get_required_time(), s.get_available_time(), s.airplane.aircraft) for s in samples]
        gate_of = self.gate_assignment(uses, airport.gate_sizes)
        assert gate_of is not None, "search only keeps sets that fit"

        schedule = Schedule()
        for s, gate in zip(samples, gate_of):
            if s.departing():
                schedule.departures.append((s, gate))
            else:
                schedule.arrivals.append((s, gate))
        return schedule