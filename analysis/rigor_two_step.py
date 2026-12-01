"""Location-level (two-step) analysis of the bare-footpath penalty, with permutation tests.

Usage: python3 analysis/rigor_two_step.py <per_sensor_heat_effects_csv> <R1_people_per_sensor_csv> <out_dir>

Step 1 (rigor_checks.py): one matched heat effect per sensor.
Step 2: regress the 100 effects on bare + cafe seats + building cover, with three weightings:
  equal (each location counts once), inverse variance, and usual pedestrian volume.
Permutation p: 10,000 reshuffles of which sensors are bare.
Also: bare vs shaded median effect by quartile of usual pedestrian volume.
"""
import sys

import numpy as np
import pandas as pd

PER, R1, OUT = sys.argv[1:4]
p = pd.read_csv(PER)
p["normal"] = p.sensor.map(pd.read_csv(R1).set_index("sensor").normal)
X = np.column_stack([np.ones(len(p)), p.bare, p.log_seats, p.bld_10])


def wls(y, Xm, w):
    Xw = Xm * np.sqrt(w)[:, None]
    return np.linalg.lstsq(Xw, y * np.sqrt(w), rcond=None)[0]


rng = np.random.default_rng(2026)
rows = []
for lab, w in [("equal (each location once)", np.ones(len(p))), ("inverse variance", 1 / p.se.values ** 2),
               ("usual pedestrian volume", p.normal.values.astype(float))]:
    b = wls(p.b.values, X, w)[1]
    perm = np.array([wls(p.b.values, np.column_stack([X[:, 0], rng.permutation(p.bare.values), X[:, 2], X[:, 3]]), w)[1]
                     for _ in range(10000)])
    rows.append({"weighting": lab, "bare_penalty_logpts": 100 * b, "perm_p": (np.abs(perm) >= abs(b)).mean()})
    print(f"{lab:<28} {100*b:6.2f} log-pts  permutation p = {rows[-1]['perm_p']:.4f}", flush=True)
pd.DataFrame(rows).to_csv(f"{OUT}/two_step_weighting.csv", index=False)
p["volume_quartile"] = pd.qcut(p.normal, 4, labels=["Q1 quietest", "Q2", "Q3", "Q4 busiest"])
q = p.groupby(["volume_quartile", "bare"], observed=True).b.agg(["median", "count"]).unstack()
q.columns = [f"{a}_{'bare' if b_ else 'shaded'}" for a, b_ in q.columns]
q[["median_bare", "median_shaded"]] *= 100
q["volume_range"] = p.groupby("volume_quartile", observed=True).normal.agg(lambda s: f"{s.min():.0f}-{s.max():.0f}")
q.round(1).to_csv(f"{OUT}/two_step_by_volume.csv")
print(q.round(1).to_string(), flush=True)
