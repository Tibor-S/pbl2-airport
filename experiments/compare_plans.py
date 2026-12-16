"""Weather-blind plan vs weather-expected plan, both run in real weather.

For each cached day, the weather-expected plan uses the other days' weather (more than
3 days away) to estimate, per flight, the cancel probability and mean delays, and plans with
weight = people * (1 - p_cancel) and gate time + expected delay.

    python experiments/compare_plans.py [--mode both|weight|buffer] [--seed 0] [--gate-count 1.0]
"""
import argparse, json, os, statistics as st
import common as C

ap = argparse.ArgumentParser()
ap.add_argument("--mode", choices=["both", "weight", "buffer"], default="both")
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--gate-count", type=float, default=1.0)
ap.add_argument("--sample-size", type=int, default=500)
ap.add_argument("--max-days", type=int, default=0, help="only the first N days (quick test)")
a = ap.parse_args()

inp = C.setup(a.seed, a.gate_count, a.sample_size)
db = C.offline_db()
days = C.cached_days(db)
eval_days = days[:a.max_days] if a.max_days else days   # training always uses every cached day
names = [x.name for x in inp.airports]
weather = {d: C.S.Weather(d, db, names) for d in days}
outcomes = {d: C.replay(inp, weather[d]) for d in days}

blind = C.plan(inp)
B, D = {}, {}
for d in eval_days:
    _, B[d] = C.run(inp, blind, weather[d])
    expect = C.expectation(inp, outcomes, days, d)
    planD = C.plan(inp, expect, use_weight=a.mode != "buffer", use_buffer=a.mode != "weight")
    _, D[d] = C.run(inp, planD, weather[d])
    print(f"{d}  blind {B[d]['delivered']:>7} arrived  {B[d]['gate_waits']:>2} waited | "
          f"expected {D[d]['delivered']:>7} arrived  {D[d]['gate_waits']:>2} waited", flush=True)

print(f"\n{len(eval_days)} days, mode={a.mode}   (daily means)")
print(f"{'':<16}{'blind':>12}{'expected':>12}")
for k in ["flights", "delivered", "cancelled", "late15", "dep_delay", "arr_delay", "gate_changed", "gate_waits"]:
    print(f"{k:<16}{st.mean(B[d][k] for d in eval_days):>12.1f}{st.mean(D[d][k] for d in eval_days):>12.1f}")
diff = [D[d]["delivered"] - B[d]["delivered"] for d in eval_days]
print(f"\nexpected - blind passengers a day: {st.mean(diff):+.0f}  (better {sum(x > 0 for x in diff)}, worse {sum(x < 0 for x in diff)} days)")

keys = ["flights", "delivered", "cancelled", "late15", "dep_delay", "gate_changed", "gate_waits"]
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "compare_plans.json")
json.dump({"mode": a.mode, "days": len(eval_days), "seed": a.seed, "gate_count": a.gate_count,
           "blind": {k: st.mean(B[d][k] for d in eval_days) for k in keys},
           "expected": {k: st.mean(D[d][k] for d in eval_days) for k in keys}}, open(out, "w"), indent=1)
print("saved", out)
