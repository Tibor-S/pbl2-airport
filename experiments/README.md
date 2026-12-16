# Weather experiments

Scripts that run the gate plan from `scheduler.py` in real weather, using `simulate.py` and
`weather_rules.py`. Run them from the repository root. They read weather only from
`weather_cache/`, so download it first:

```
python weather_data.py download 2026-11-01 2026-12-14
```

| Script | What it does | Output |
|---|---|---|
| `blind_impact.py` | Plans once without weather, then runs that plan on every cached day. Per day: flights, delayed (> 15 min arrival), cancelled, passengers arrived. | `experiments/blind_impact.csv` |
| `compare_plans.py` | Weather-blind plan vs weather-expected plan on every cached day. The expected plan uses the other days' weather (more than 3 days away) for each flight's cancel probability and mean delay: weight = people × (1 − p_cancel), gate time + expected delay. `--mode weight` or `--mode buffer` uses only one of the two. `--max-days 2` for a quick test. | `experiments/compare_plans.json` |
| `gantt_page.py` | Builds the Gantt chart page for the airport-days in `CASES`, plus daily delay and cancellation charts. Includes the plan comparison if `compare_plans.json` exists. | `experiments/gantt.html` |

All three take the same flights as `main.py`: 500 sampled, seed 0, gate count 1.0 by default
(`--seed`, `--gate-count`, `--sample-size`).

`common.py` holds the shared parts: offline weather, cached days, planning with expected
values, one-flight replay and the per-day summary.

Results with the Nov 1 – Dec 14 2026 weather (41 simulated days, seed 0, gate count 1.0):
477 flights a day, 5.1% delayed, 0.046% cancelled (cancellations on 4 of 41 days), 0.06% of
passengers lost. The weather-expected plan carried about 877 fewer passengers a day than the
weather-blind plan.
