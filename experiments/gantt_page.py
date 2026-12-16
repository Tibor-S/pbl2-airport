"""Build experiments/gantt.html: gate Gantt charts for chosen airport-days (weather-blind vs
weather-expected plan, before/after weather), plus daily delays and cancellations of the
weather-blind plan over every cached day. Reads experiments/compare_plans.json if present.

    python experiments/gantt_page.py
Edit CASES below to choose other airport-days.
"""
import json, os
from datetime import date
import common as C

# (day, airport, UTC offset of local time, local start hour, local end hour, title, button label)
CASES = [
    (date(2026, 12, 5), "ICN", 9, 10, 20, "Incheon (ICN), 5 Dec 2026", "ICN 5 Dec · thunderstorm"),
    (date(2026, 11, 7), "LHR", 0, 4, 14, "London Heathrow (LHR), 7 Nov 2026", "LHR 7 Nov · dense fog"),
]
SEED, GATE_COUNT, SAMPLE = 0, 1.0, 500
HERE = os.path.dirname(os.path.abspath(__file__))

inp = C.setup(SEED, GATE_COUNT, SAMPLE)
db = C.offline_db()
days = C.cached_days(db)
names = [x.name for x in inp.airports]
weather = {d: C.S.Weather(d, db, names) for d in days}
SIZE = {"SMALL": "Small", "LARGE": "Large", "SUPER": "Super"}
CLOSED = {"TS": "Thunderstorm", "VIS<200": "Dense fog", "+SN": "Heavy snow", "FZRA": "Freezing rain",
          "GR": "Hail", "XWIND>35": "Crosswind", "WIND>50": "Gale"}


def wx_label(o, a):
    if a.closed: return CLOSED.get(a.reasons[0], a.reasons[0])
    if o.has("TS", vicinity=True): return "Storms nearby"
    if o.has("SN"): return "Snow"
    if o.has("RA", min_intensity="+"): return "Heavy rain"
    if o.has("RA", min_intensity=""): return "Rain"
    if o.has("RA", "DZ"): return "Light rain"
    if o.has("FG"): return "Fog"
    if o.vis_m < 5000 or o.has("BR", "HZ"): return "Mist"
    c = o.ceiling_ft
    return "Cloudy" if c is not None and c < 3000 else "Clear"


def scenario(day, ap, off, ls, le, planres, expect):
    w = weather[day]
    sim, _ = C.run(inp, planres, w)
    A = sim.gates.airport[ap]
    lo, hi = (ls - off) * 60, (le - off) * 60
    gates = [{"id": g, "label": f"{SIZE[s]} {sum(x == s for x in A.gate_sizes[:g + 1])}"} for g, s in enumerate(A.gate_sizes)]
    bars = []
    for r in sim.results.values():
        p = r.plane
        for kind in ("dep", "arr"):
            if p.route[0 if kind == "dep" else 1].name != ap: continue
            pg = r.planned_dep_gate if kind == "dep" else r.planned_arr_gate
            ps, pe = (p.departure_time - p.preparation_time, p.departure_time) if kind == "dep" else (p.arrival_time, p.arrival_time + p.cleanup_time)
            act = None
            for g, lst in sim.gates.busy[ap].items():
                for s, e, f in lst:
                    if f == p.name and ((kind == "dep" and r.dep_time is not None and abs(e - r.dep_time) < 1e-6)
                                        or (kind == "arr" and r.arr_time is not None and abs(s - r.arr_time) < 1e-6)):
                        act = (g, s, e)
            if max(pe, act[2] if act else pe) < lo or min(ps, act[1] if act else ps) > hi: continue
            b = {"flight": p.name, "kind": kind, "other": p.route[1 if kind == "dep" else 0].name,
                 "aircraft": SIZE[p.aircraft], "people": p.people, "plan_gate": pg,
                 "plan": [round(ps - lo, 1), round(pe - lo, 1)], "status": r.status,
                 "reason": r.reason if r.status in ("CANCELLED", "DIVERTED") else "; ".join(r.notes)}
            if act:
                b["gate"], b["act"] = act[0], [round(act[1] - lo, 1), round(act[2] - lo, 1)]
                b["delay"] = round((r.dep_delay if kind == "dep" else r.arr_delay) or 0)
            if expect:
                pl, ed, ea = expect[p.name]
                b["exp"] = {"p_loss": round(pl, 3), "dep": round(ed, 1), "arr": round(ea, 1)}
            bars.append(b)
    return {"gates": gates, "bars": bars}


blind = C.plan(inp)
outcomes = {d: C.replay(inp, weather[d]) for d in days}
cases = []
for day, ap, off, ls, le, title, short in CASES:
    expect = C.expectation(inp, outcomes, days, day)
    planD = C.plan(inp, expect)
    w = weather[day]
    wx = []
    for h in range(ls, le):
        t = (h - off) * 60 + 30
        o, a = db.observation(ap, w.dt(t)), w.at(ap, t)
        wx.append({"hour": h, "label": wx_label(o, a), "closed": a.closed, "slow": bool(a.reasons) and not a.closed, "reasons": a.reasons})
    cases.append({"title": title, "short": short, "airport": ap, "local_start": ls, "local_end": le, "weather": wx,
                  "B": scenario(day, ap, off, ls, le, blind, None), "D": scenario(day, ap, off, ls, le, planD, expect)})
    print("case", title)

daily = []
for d in days:
    sim, r = C.run(inp, blind, weather[d])
    lost = [x for x in sim.results.values() if x.status in ("CANCELLED", "DIVERTED")]
    causes = sorted({x.reason.split(" until")[0].split(" (")[0].split(" at ")[0].split(" >")[0] for x in lost})
    daily.append({"d": str(d), "n": r["flights"], "late": r["late15"], "late60": r["late60"],
                  "cx": r["cancelled"] + r["diverted"], "pax": r["people"], "got": r["delivered"],
                  "latep": r["late15_people"], "why": causes})
print("daily", len(daily), "days")

cmp_file = os.path.join(HERE, "compare_plans.json")
data = {"cases": cases, "compare": json.load(open(cmp_file)) if os.path.exists(cmp_file) else None}
page = open(os.path.join(HERE, "gantt_template.html"), encoding="utf-8").read()
page = page.replace("__DATA__", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
page = page.replace("__DAILY__", json.dumps({"sampled": SAMPLE, "days": daily}, separators=(",", ":")).replace("</", "<\\/"))
out = os.path.join(HERE, "gantt.html")
open(out, "w", encoding="utf-8").write(page)
print("saved", out)
