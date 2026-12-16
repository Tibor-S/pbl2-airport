"""Simulate one day of the planned schedule under real weather.

1. Plan: sample flights (sampling.py) and assign gates with LagrScheduler.
2. Run the day in time order (UTC timestamps). For every flight:
   - departure: wait while the origin airport is closed, add weather delays
     (de-icing, low visibility, ...), and hold it at the gate if the destination
     will be closed when it gets there (ground delay). More than MAX_DEP_DELAY
     minutes late -> cancelled.
   - gate: keep the planned gate if it is still free, else move to another free
     gate that fits the aircraft, else wait for one.
   - arrival: hold in the air while the destination is closed, at most
     MAX_HOLD minutes, else divert. Then add arrival weather delays and find a gate.
3. Print a summary and the disrupted flights, and save every event with its
   UTC timestamp to a CSV file.

Weather comes from weather_data.py (METAR from IEM, cached in weather_cache/).
What the weather means is decided in weather_rules.py.

Usage:
    python simulate.py --date 2026-12-01 --sample-size 500
    python simulate.py --date 2026-12-01 --sample-size 500 --seed 3 --gate-count 0.5 --log
    python simulate.py --date 2026-12-01 --no-weather        # same plan, no weather (baseline)
"""

from __future__ import annotations

import argparse
import csv
import heapq
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import args
from gates import SIZE_RANK, can_use
from input import Airplane, Airport, Input
from weather_data import UTC, WeatherDB
from weather_rules import Assessment, assess

MAX_DEP_DELAY = 180   # minutes; a departure later than this is cancelled
MAX_HOLD = 60         # minutes an arriving aircraft can hold before it diverts
ON_TIME = 15          # minutes; up to this late still counts as on time


# ---------------------------------------------------------------- weather
class Weather:
    """Weather answers on the shared minute axis (minute 0 = day 00:00 UTC)."""

    def __init__(self, day: date, db: Optional[WeatherDB], airports: List[str]) -> None:
        self.base = datetime(day.year, day.month, day.day, tzinfo=UTC)
        self.db = db
        self._cache: Dict[Tuple[str, datetime], Assessment] = {}
        if db is not None:
            db.load(airports, day - timedelta(1), day + timedelta(2))

    def dt(self, minutes: float) -> datetime:
        return self.base + timedelta(minutes=minutes)

    def minutes(self, when: datetime) -> float:
        return (when - self.base).total_seconds() / 60

    def at(self, airport: str, minutes: float) -> Assessment:
        if self.db is None:
            return Assessment()
        obs = self.db.observation(airport, self.dt(minutes))
        key = (airport, obs.time)
        if key not in self._cache:
            self._cache[key] = assess(airport, obs)
        return self._cache[key]

    def first_open(self, airport: str, minutes: float, limit: float) -> Optional[float]:
        """First minute >= minutes when the airport is open, if within limit."""
        if not self.at(airport, minutes).closed:
            return minutes
        if self.db is None:
            return minutes
        for obs in self.db.observations(airport, self.dt(minutes), self.dt(minutes + limit)):
            t = self.minutes(obs.time)
            if t > minutes and not self.at(airport, t).closed:
                return t
        return None


# ---------------------------------------------------------------- gates
class Gates:
    """Who is at which gate, with the real (simulated) times."""

    def __init__(self, airports: List[Airport]) -> None:
        self.airport = {a.name: a for a in airports}
        self.busy: Dict[str, Dict[int, List[Tuple[float, float, str]]]] = {
            a.name: defaultdict(list) for a in airports}

    def free(self, ap: str, gate: int, start: float, end: float) -> bool:
        return all(e < start or end < s for s, e, _ in self.busy[ap][gate])

    def pick(self, ap: str, aircraft: str, start: float, end: float, preferred: Optional[int]) -> Optional[int]:
        airport = self.airport[ap]
        if preferred is not None and self.free(ap, preferred, start, end):
            return preferred
        fitting = [g for g, size in enumerate(airport.gate_sizes) if can_use(size, aircraft)]
        fitting.sort(key=lambda g: (SIZE_RANK[airport.gate_sizes[g]], g))   # smallest that fits first
        return next((g for g in fitting if self.free(ap, g, start, end)), None)

    def earliest(self, ap: str, aircraft: str, start: float, length: float) -> Tuple[float, int]:
        """Earliest time >= start when some fitting gate is free for `length` minutes."""
        airport = self.airport[ap]
        ends = sorted(e + 1 for g, size in enumerate(airport.gate_sizes) if can_use(size, aircraft)
                      for _, e, _ in self.busy[ap][g] if e + 1 > start)
        for t in [start] + ends:
            g = self.pick(ap, aircraft, t, t + length, None)
            if g is not None:
                return t, g
        raise RuntimeError(f"no gate at {ap} fits {aircraft}")

    def take(self, ap: str, gate: int, start: float, end: float, flight: str) -> None:
        self.busy[ap][gate].append((start, end, flight))


# ---------------------------------------------------------------- results
@dataclass
class FlightResult:
    plane: Airplane
    planned_dep_gate: Optional[int] = None
    planned_arr_gate: Optional[int] = None
    status: str = "NOT_PLANNED"     # NOT_PLANNED | CANCELLED | DIVERTED | ARRIVED
    reason: str = ""
    dep_time: Optional[float] = None          # actual take-off
    dep_gate: Optional[int] = None
    arr_time: Optional[float] = None          # actual time at the arrival gate
    arr_gate: Optional[int] = None
    notes: List[str] = field(default_factory=list)

    @property
    def dep_delay(self) -> Optional[float]:
        return None if self.dep_time is None else self.dep_time - self.plane.departure_time

    @property
    def arr_delay(self) -> Optional[float]:
        return None if self.arr_time is None else self.arr_time - self.plane.arrival_time


@dataclass
class Event:
    time: float
    airport: str
    flight: str
    kind: str
    gate: Optional[int] = None
    detail: str = ""


# ---------------------------------------------------------------- simulation
class Simulation:
    def __init__(self, inp: Input, plan: Dict[Airport, object], weather: Weather) -> None:
        self.inp = inp
        self.weather = weather
        self.gates = Gates(inp.airports)
        self.events: List[Event] = []
        self.results: Dict[str, FlightResult] = {p.name: FlightResult(p) for p in inp.airplanes}

        for airport, schedule in plan.items():
            for sample, gate in schedule.departures:
                self.results[sample.airplane.name].planned_dep_gate = gate
            for sample, gate in schedule.arrivals:
                self.results[sample.airplane.name].planned_arr_gate = gate

    def log(self, time: float, airport: str, flight: str, kind: str, gate=None, detail="") -> None:
        self.events.append(Event(time, airport, flight, kind, gate, detail))

    # -- departure
    def departure_time(self, plane: Airplane, t: float, notes: List[str]) -> Optional[float]:
        """Earliest take-off >= t allowed by the weather at both ends, or None (cancel)."""
        origin, dest = plane.route[0].name, plane.route[1].name
        flight_time = plane.arrival_time - plane.departure_time
        limit = plane.departure_time + MAX_DEP_DELAY
        for _ in range(10):
            start = t
            opened = self.weather.first_open(origin, t, limit - t)
            if opened is None:
                notes.append(f"{origin} closed ({','.join(self.weather.at(origin, t).reasons)})")
                return None
            if opened > t:
                notes.append(f"{origin} closed until {clock(self.weather, opened)} "
                             f"({','.join(self.weather.at(origin, t).reasons)})")
                t = opened
            here = self.weather.at(origin, t)
            if here.dep_delay:
                notes.append(f"{origin} +{here.dep_delay}m ({','.join(here.reasons)})")
                t += here.dep_delay
            eta = t + flight_time
            landing = self.weather.first_open(dest, eta, max(0.0, limit - t))
            if landing is None:
                notes.append(f"{dest} closed at arrival ({','.join(self.weather.at(dest, eta).reasons)})")
                return None
            if landing > eta:
                notes.append(f"ground delay: {dest} closed until {clock(self.weather, landing)} "
                             f"({','.join(self.weather.at(dest, eta).reasons)})")
                t += landing - eta
            if t == start or not self.weather.at(origin, t).closed:
                return t
        return t

    def depart(self, r: FlightResult) -> None:
        plane = r.plane
        origin = plane.route[0].name
        planned = plane.departure_time
        start = planned - plane.preparation_time      # boarding starts at the gate
        ready = planned                               # ready to leave, before weather
        gate_notes: List[str] = []

        while True:
            weather_notes: List[str] = []
            t = self.departure_time(plane, ready, weather_notes)
            r.notes = gate_notes + weather_notes
            if t is None or t - planned > MAX_DEP_DELAY:
                r.status = "CANCELLED"
                last = r.notes[-1] if t is None and r.notes else f"over {MAX_DEP_DELAY}m late"
                before = [n for n in r.notes if n != last]
                r.reason = last + (f" (after: {'; '.join(before)})" if before else "")
                self.log(planned, origin, plane.name, "CANCELLED", None, r.reason)
                return
            # the aircraft stays at its gate from boarding until take-off
            gate = self.gates.pick(origin, plane.aircraft, start, t, r.planned_dep_gate)
            if gate is not None:
                break
            # no gate free: boarding starts later, then the weather is checked again from there
            free_at, _ = self.gates.earliest(origin, plane.aircraft, start, t - start)
            shift = free_at - start
            gate_notes.append(f"waited {shift:.0f}m for a gate at {origin}")
            start = free_at
            ready += shift

        self.gates.take(origin, gate, start, t, plane.name)
        self.log(start, origin, plane.name, "BOARDING", gate,
                 "gate change" if gate != r.planned_dep_gate else "")
        self.after_departure(r, t, gate)

    def after_departure(self, r: FlightResult, t: float, gate: int) -> None:
        plane = r.plane
        origin = plane.route[0].name
        r.dep_time, r.dep_gate = t, gate
        if t > plane.departure_time:
            self.log(plane.departure_time, origin, plane.name, "DELAYED", gate,
                     f"+{t - plane.departure_time:.0f}m: " + "; ".join(r.notes))
        self.log(t, origin, plane.name, "DEPARTED", gate, f"to {plane.route[1].name}")
        eta = t + (plane.arrival_time - plane.departure_time)
        heapq.heappush(self.queue, (eta, next(self.seq), "ARR", plane.name))

    # -- arrival
    def arrive(self, r: FlightResult, eta: float) -> None:
        plane = r.plane
        dest = plane.route[1].name
        landing = self.weather.first_open(dest, eta, MAX_HOLD)
        if landing is None:
            r.status = "DIVERTED"
            r.reason = f"{dest} closed > {MAX_HOLD}m ({','.join(self.weather.at(dest, eta).reasons)})"
            self.log(eta, dest, plane.name, "DIVERTED", None, r.reason)
            return
        if landing > eta:
            r.notes.append(f"held {landing - eta:.0f}m over {dest}")
            self.log(eta, dest, plane.name, "HOLDING", None, f"{dest} closed ({','.join(self.weather.at(dest, eta).reasons)})")
        here = self.weather.at(dest, landing)
        if here.arr_delay:
            r.notes.append(f"{dest} +{here.arr_delay}m ({','.join(here.reasons)})")
        t = landing + here.arr_delay
        self.log(t, dest, plane.name, "LANDED", None, ",".join(here.reasons))

        cleanup = plane.cleanup_time
        gate = self.gates.pick(dest, plane.aircraft, t, t + cleanup, r.planned_arr_gate)
        if gate is None:
            free_at, gate = self.gates.earliest(dest, plane.aircraft, t, cleanup)
            r.notes.append(f"waited {free_at - t:.0f}m for a gate at {dest}")
            self.log(t, dest, plane.name, "GATE_WAIT", None, f"{free_at - t:.0f}m")
            t = free_at
        self.gates.take(dest, gate, t, t + cleanup, plane.name)
        r.arr_time, r.arr_gate, r.status = t, gate, "ARRIVED"
        self.log(t, dest, plane.name, "AT_GATE", gate, "gate change" if gate != r.planned_arr_gate else "")
        self.log(t + cleanup, dest, plane.name, "GATE_FREE", gate)

    # -- main loop
    def run(self) -> None:
        import itertools
        self.seq = itertools.count()
        self.queue: List[Tuple[float, int, str, str]] = []
        for r in self.results.values():
            p = r.plane
            if r.planned_dep_gate is None or r.planned_arr_gate is None:
                self.log(p.departure_time, p.route[0].name, p.name, "NOT_PLANNED", None, "no gate in the plan")
                continue
            heapq.heappush(self.queue, (p.departure_time - p.preparation_time, next(self.seq), "DEP", p.name))
        while self.queue:
            t, _, kind, name = heapq.heappop(self.queue)
            if kind == "DEP":
                self.depart(self.results[name])
            else:
                self.arrive(self.results[name], t)
        self.events.sort(key=lambda e: e.time)


# ---------------------------------------------------------------- output
def clock(weather: Weather, minutes: Optional[float]) -> str:
    if minutes is None:
        return "-"
    return weather.dt(minutes).strftime("%m-%d %H:%MZ")


def summary(sim: Simulation, weather: Weather, day: date) -> None:
    rs = list(sim.results.values())
    planned = [r for r in rs if r.status != "NOT_PLANNED"]
    departed = [r for r in planned if r.dep_time is not None]
    arrived = [r for r in planned if r.status == "ARRIVED"]
    cancelled = [r for r in planned if r.status == "CANCELLED"]
    diverted = [r for r in planned if r.status == "DIVERTED"]
    gate_changes = sum(1 for e in sim.events if e.detail == "gate change")
    gate_waits = sum(1 for r in planned for n in r.notes if n.startswith("waited"))

    def avg(xs):
        xs = list(xs)
        return sum(xs) / len(xs) if xs else 0.0

    print(f"\n{'=' * 60}\nSimulated day: {day} (UTC)")
    print(f"Flights sampled:          {len(rs)}")
    print(f"Planned (gate both ends): {len(planned)}")
    print(f"Departed:                 {len(departed)}")
    print(f"   on time (<= {ON_TIME}m):     {sum(1 for r in departed if r.dep_delay <= ON_TIME)}")
    print(f"   average delay:         {avg(r.dep_delay for r in departed):.1f} min")
    print(f"   max delay:             {max((r.dep_delay for r in departed), default=0):.0f} min")
    print(f"Arrived at gate:          {len(arrived)}")
    print(f"   on time (<= {ON_TIME}m):     {sum(1 for r in arrived if r.arr_delay <= ON_TIME)}")
    print(f"   average delay:         {avg(r.arr_delay for r in arrived):.1f} min")
    print(f"Cancelled:                {len(cancelled)}")
    for reason, n in Counter(short_reason(r.reason) for r in cancelled).most_common():
        print(f"   {n:>4}  {reason}")
    print(f"Diverted:                 {len(diverted)}")
    print(f"Gate changes:             {gate_changes}")
    print(f"Waited for a gate:        {gate_waits}")
    planned_people = sum(r.plane.people for r in planned)
    delivered = sum(r.plane.people for r in arrived)
    print(f"Passengers planned:       {planned_people}")
    print(f"Passengers delivered:     {delivered} ({100 * delivered / planned_people if planned_people else 0:.1f}%)")

    if weather.db is not None:
        print("\nWeather that day (hours closed / slowed, 00-24Z):")
        for a in sim.inp.airports:
            closed, slow, why = 0, 0, Counter()
            for h in range(24):
                w = weather.at(a.name, h * 60 + 30)
                closed += w.closed
                slow += (not w.closed) and bool(w.reasons)
                why.update(w.reasons)
            print(f"   {a.name}: closed {closed:>2}h, slowed {slow:>2}h   {', '.join(f'{k}x{v}' for k, v in why.most_common(4))}")


def short_reason(reason: str) -> str:
    return reason.split(" until")[0].split(" (")[0]


def disrupted_table(sim: Simulation, weather: Weather, limit: int) -> None:
    rows = [r for r in sim.results.values()
            if r.status in ("CANCELLED", "DIVERTED") or (r.dep_delay or 0) > ON_TIME or (r.arr_delay or 0) > ON_TIME]
    rows.sort(key=lambda r: r.plane.departure_time)
    print(f"\nDisrupted flights ({len(rows)}){'' if len(rows) <= limit else f', first {limit}'}:")
    print(f"   {'Flight':<7}{'Route':<10}{'Planned dep':<14}{'Actual dep':<14}{'Dep +':>6}  "
          f"{'At gate':<14}{'Arr +':>6}  {'Status':<10}Reason")
    for r in rows[:limit]:
        p = r.plane
        dd = '' if r.dep_delay is None else f'{r.dep_delay:.0f}'
        ad = '' if r.arr_delay is None else f'{r.arr_delay:.0f}'
        why = r.reason if r.status != "ARRIVED" else "; ".join(r.notes)
        print(f"   {p.name:<7}{p.route[0].name + '-' + p.route[1].name:<10}{clock(weather, p.departure_time):<14}"
              f"{clock(weather, r.dep_time):<14}{dd:>6}  {clock(weather, r.arr_time):<14}{ad:>6}  {r.status:<10}{why}")


def save_events(sim: Simulation, weather: Weather, path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "airport", "flight", "event", "gate", "gate_size", "detail"])
        for e in sim.events:
            size = "" if e.gate is None else sim.gates.airport[e.airport].gate_sizes[e.gate]
            w.writerow([weather.dt(e.time).strftime("%Y-%m-%d %H:%M"), e.airport, e.flight, e.kind,
                        "" if e.gate is None else e.gate, size, e.detail])


def save_flights(sim: Simulation, weather: Weather, path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["flight", "origin", "destination", "aircraft", "people", "status",
                    "planned_dep_utc", "actual_dep_utc", "dep_delay_min", "dep_gate",
                    "planned_arr_utc", "actual_at_gate_utc", "arr_delay_min", "arr_gate", "reason"])
        for r in sorted(sim.results.values(), key=lambda r: r.plane.departure_time):
            p = r.plane
            fmt = lambda m: "" if m is None else weather.dt(m).strftime("%Y-%m-%d %H:%M")
            w.writerow([p.name, p.route[0].name, p.route[1].name, p.aircraft, p.people, r.status,
                        fmt(p.departure_time), fmt(r.dep_time), "" if r.dep_delay is None else round(r.dep_delay),
                        "" if r.dep_gate is None else r.dep_gate,
                        fmt(p.arrival_time), fmt(r.arr_time), "" if r.arr_delay is None else round(r.arr_delay),
                        "" if r.arr_gate is None else r.arr_gate,
                        r.reason if r.status != "ARRIVED" else "; ".join(r.notes)])


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", required=True, type=date.fromisoformat, help="day to simulate, e.g. 2026-12-01 (UTC)")
    ap.add_argument("--sample-size", type=int, default=500)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--gate-count", type=float, default=1.0)
    ap.add_argument("--iterations", type=int, default=1000, help="Lagrangian iterations for the plan")
    ap.add_argument("--cache", default="weather_cache", help="folder with the METAR cache")
    ap.add_argument("--no-weather", action="store_true", help="ignore the weather (baseline)")
    ap.add_argument("--log", action="store_true", help="print every event")
    ap.add_argument("--show", type=int, default=40, help="disrupted flights to print")
    ap.add_argument("--events", default="sim_events.csv")
    ap.add_argument("--flights", default="sim_flights.csv")
    a = ap.parse_args()

    args.SEED, args.GATE_COUNT = a.seed, a.gate_count
    from scheduler import LagrScheduler   # after args are set
    inp = Input.generate(n=a.sample_size, seed=a.seed)
    lagr = LagrScheduler(inp, args.LAGR_COEFFICIENT)
    plan = lagr.schedule(a.iterations)

    db = None if a.no_weather else WeatherDB(a.cache)
    weather = Weather(a.date, db, [x.name for x in inp.airports])
    sim = Simulation(inp, plan, weather)
    sim.run()

    if a.log:
        print("All times UTC.")
        for e in sim.events:
            g = "" if e.gate is None else f"gate {e.gate}"
            print(f"{clock(weather, e.time)}  {e.airport}  {e.flight:<6} {e.kind:<11} {g:<8} {e.detail}")
    summary(sim, weather, a.date)
    disrupted_table(sim, weather, a.show)
    save_events(sim, weather, a.events)
    save_flights(sim, weather, a.flights)
    print(f"\nSaved {len(sim.events)} events to {a.events} and {len(sim.results)} flights to {a.flights}")


if __name__ == "__main__":
    main()
