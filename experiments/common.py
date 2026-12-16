"""Shared helpers for the weather experiments. Run scripts from the repository root, e.g.
    python experiments/compare_plans.py
They read weather only from weather_cache/ (download it first with weather_data.py)."""
from __future__ import annotations

import os
import statistics as st
import sys
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import args                      # noqa: E402
from input import Input          # noqa: E402
import simulate as S             # noqa: E402
from weather_data import AIRPORTS, WeatherDB   # noqa: E402


def setup(seed: int = 0, gate_count: float = 1.0, n: int = 500):
    """Sample the flights. Must run before the scheduler is imported."""
    args.SEED, args.GATE_COUNT = seed, gate_count
    return Input.generate(n=n, seed=seed)


def offline_db(cache: str = "weather_cache") -> WeatherDB:
    """WeatherDB that never downloads: a missing day raises LookupError."""
    db = WeatherDB(os.path.join(ROOT, cache))
    def no_download(*a, **k):
        raise LookupError("not in weather_cache")
    db._download = no_download
    return db


def cached_days(db: WeatherDB) -> list[date]:
    """Days that can be simulated: every airport has the day before and two days after."""
    have = set()
    for f in os.listdir(db.cache):
        if f.endswith(".csv") and "_" in f:
            ap, d = f[:-4].split("_", 1)
            have.add((ap, date.fromisoformat(d)))
    ds = sorted({d for _, d in have})
    return [d for d in ds if all((ap, d + timedelta(k)) in have for ap in AIRPORTS for k in (-1, 0, 1, 2))]


def plan(inp: Input, expect: dict | None = None, use_weight=True, use_buffer=True, iterations=1000):
    """Gate plan from LagrScheduler. With expect = {flight: (p_loss, dep_delay, arr_delay)}:
    weight = people * (1 - p_loss) and gate time + expected delay. Flight data is restored afterwards."""
    from scheduler import LagrScheduler
    saved = {p.name: (p.people, p.departure_time, p.preparation_time, p.cleanup_time) for p in inp.airplanes}
    if expect:
        for p in inp.airplanes:
            pl, ed, ea = expect[p.name]
            if use_weight:
                p.people = p.people * (1 - pl)
            if use_buffer:
                p.departure_time += ed          # gate held ed minutes past departure
                p.preparation_time += ed
                p.cleanup_time += ea            # arrival gate held ea minutes longer
    res = LagrScheduler(inp, args.LAGR_COEFFICIENT).schedule(iterations)
    for p in inp.airplanes:
        p.people, p.departure_time, p.preparation_time, p.cleanup_time = saved[p.name]
    return res


def replay(inp: Input, w: S.Weather) -> dict:
    """Each flight alone (no gate effects) in one day's weather -> {flight: (lost, dep_delay, arr_delay)}."""
    sim, out = S.Simulation(inp, {}, w), {}
    for p in inp.airplanes:
        t = sim.departure_time(p, p.departure_time, [])
        if t is None or t - p.departure_time > S.MAX_DEP_DELAY:
            out[p.name] = (1, None, None); continue
        eta = t + (p.arrival_time - p.departure_time)
        land = w.first_open(p.route[1].name, eta, S.MAX_HOLD)
        if land is None:
            out[p.name] = (1, t - p.departure_time, None); continue
        out[p.name] = (0, t - p.departure_time, land + w.at(p.route[1].name, land).arr_delay - p.arrival_time)
    return out


def expectation(inp: Input, outcomes: dict, days: list[date], target: date, gap: int = 3) -> dict:
    """Per flight (p_loss, mean dep delay, mean arr delay) from the other days, leaving out |day - target| <= gap."""
    train = [d for d in days if abs((d - target).days) > gap]
    out = {}
    for p in inp.airplanes:
        o = [outcomes[d][p.name] for d in train]
        deps = [x[1] for x in o if x[0] == 0]
        arrs = [x[2] for x in o if x[0] == 0]
        out[p.name] = (sum(x[0] for x in o) / len(o), st.mean(deps) if deps else 0.0,
                       max(0.0, st.mean(arrs)) if arrs else 0.0)
    return out


def run(inp: Input, planres, w: S.Weather) -> tuple[S.Simulation, dict]:
    """Execute a plan in one day's weather and summarise it."""
    sim = S.Simulation(inp, planres, w)
    sim.run()
    rs = [r for r in sim.results.values() if r.status != "NOT_PLANNED"]
    arr = [r for r in rs if r.status == "ARRIVED"]
    dep = [r for r in rs if r.dep_time is not None]
    moved = {e.flight for e in sim.events if e.detail == "gate change"}
    return sim, dict(
        flights=len(rs),
        people=sum(r.plane.people for r in rs),
        delivered=sum(r.plane.people for r in arr),
        cancelled=sum(r.status == "CANCELLED" for r in rs),
        diverted=sum(r.status == "DIVERTED" for r in rs),
        late15=sum(r.arr_delay > 15 for r in arr),
        late60=sum(r.arr_delay > 60 for r in arr),
        late15_people=sum(r.plane.people for r in arr if r.arr_delay > 15),
        dep_delay=st.mean(r.dep_delay for r in dep) if dep else 0.0,
        arr_delay=st.mean(max(0.0, r.arr_delay) for r in arr) if arr else 0.0,
        gate_changed=len(moved),
        gate_waits=sum(1 for r in rs for n in r.notes if n.startswith("waited")),
    )
