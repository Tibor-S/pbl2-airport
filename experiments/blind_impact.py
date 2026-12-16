"""How much does the weather hurt the weather-blind plan?

Plans once without weather, then runs that plan in every cached day of real weather.
Prints per-day flights, delays (>15 min arrival), cancellations and passengers, plus
probabilities, and saves one row per day to experiments/blind_impact.csv.

    python experiments/blind_impact.py [--seed 0] [--gate-count 1.0] [--sample-size 500]
"""
import argparse, csv, os, statistics as st
import common as C

ap = argparse.ArgumentParser()
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--gate-count", type=float, default=1.0)
ap.add_argument("--sample-size", type=int, default=500)
a = ap.parse_args()

inp = C.setup(a.seed, a.gate_count, a.sample_size)
db = C.offline_db()
days = C.cached_days(db)
names = [x.name for x in inp.airports]
planres = C.plan(inp)
_, base = C.run(inp, planres, C.S.Weather(days[0], None, names))

rows = []
print(f"{'day':<11}{'flights':>8}{'delayed':>9}{'cancel':>8}{'passengers':>12}{'lost':>7}")
for d in days:
    _, r = C.run(inp, planres, C.S.Weather(d, db, names))
    r["day"] = str(d); r["lost"] = r["people"] - r["delivered"]; rows.append(r)
    print(f"{r['day']:<11}{r['flights']:>8}{r['late15']:>9}{r['cancelled'] + r['diverted']:>8}{r['delivered']:>12}{r['lost']:>7}")

N, fd = len(rows), sum(r["flights"] for r in rows)
late, cx = sum(r["late15"] for r in rows), sum(r["cancelled"] + r["diverted"] for r in rows)
print(f"\n{N} days, {base['flights']} flights a day (of {a.sample_size} sampled), {base['people']} passengers planned")
print(f"delayed  : {late / N:.1f} a day ({late / fd:.1%}), worst {max(r['late15'] for r in rows)}")
print(f"cancelled: {cx / N:.2f} a day ({cx / fd:.3%}), on {sum(r['cancelled'] + r['diverted'] > 0 for r in rows)} of {N} days")
print(f"lost     : {st.mean(r['lost'] for r in rows):.0f} passengers a day ({st.mean(r['lost'] for r in rows) / base['people']:.2%}), worst {max(r['lost'] for r in rows)}")
print(f"P(flight >1 h late) {sum(r['late60'] for r in rows) / fd:.2%}, gate changed {st.mean(r['gate_changed'] for r in rows):.1f} flights a day")

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blind_impact.csv")
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["day"] + [k for k in rows[0] if k != "day"])
    w.writeheader(); w.writerows(rows)
print("saved", out)
