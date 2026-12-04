"""Do counts jump when a sensor's counting device is changed?

Usage: python3 analysis/device_jump_check.py <hourly_counts_csv_gz> <out_dir>

For each of the 25 common sensors whose City of Melbourne note gives a dated device change (replacement, upgrade or
relocation), daily counts are expressed relative to the 18 common sensors without a device change:
  r(day) = log(sensor daily count) - log(sum of the 18 reference sensors' daily counts, same day)
Days with zero or missing counts at the sensor, or fewer than 15 reference sensors reporting, are dropped. The jump is
mean r over the 56 days after the change minus the 56 days before (the 3 days either side of the change are skipped),
with a Welch standard error, reported as a % change. As a benchmark, the same statistic is computed for each of the 18
reference sensors at the same dates (each against the other 17), giving the spread expected without a device change.
Princes Bridge (sensor 5) has no dated change and is not tested.
"""
import os
import sys

import numpy as np
import pandas as pd

SRC, OUT = sys.argv[1:3]
os.makedirs(OUT, exist_ok=True)
CHANGES = {6: ("Flinders Underpass - Myki Barriers", "2021-09-08", "upgraded"),
           11: ("Docklands Waterfront City Building Side", "2019-03-22", "replaced"),
           14: ("Sandridge Bridge", "2019-10-02", "relocated"),
           17: ("Collins Place (South)", "2020-02-26", "upgraded"),
           29: ("St Kilda Rd-Alexandra Gardens", "2019-12-19", "laser to 3D"),
           39: ("Alfred Place", "2019-12-04", "upgraded")}
CHANGED = set(CHANGES) | {5}
COMMON = [1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 14, 17, 18, 19, 20, 21, 23, 24, 25, 27, 29, 30, 31, 39]

h = pd.read_csv(SRC, parse_dates=["dt"])
h = h[h.sensor.isin(COMMON)]
d = h.assign(day=h.dt.dt.normalize()).groupby(["sensor", "day"])["count"].agg(["sum", "size"]).reset_index()
d = d[d["size"] >= 20]  # near-complete days only
w = d.pivot(index="day", columns="sensor", values="sum")
ref_all = [s for s in COMMON if s not in CHANGED and s in w.columns]
print("reference sensors:", len(ref_all), ref_all, flush=True)


def jump(sensor, refs, date, win=56, gap=3):
    t = pd.Timestamp(date)
    r = w[refs]
    ok = (r > 0).sum(axis=1) >= min(15, len(refs) - 2)
    y = np.log(w[sensor].where(w[sensor] > 0)) - np.log(r.where(r > 0).sum(axis=1).where(ok))
    pre = y[(y.index >= t - pd.Timedelta(days=win + gap)) & (y.index < t - pd.Timedelta(days=gap))].dropna()
    post = y[(y.index > t + pd.Timedelta(days=gap)) & (y.index <= t + pd.Timedelta(days=win + gap))].dropna()
    if len(pre) < 20 or len(post) < 20:
        return np.nan, np.nan, len(pre), len(post)
    diff = post.mean() - pre.mean()
    se = np.sqrt(pre.var() / len(pre) + post.var() / len(post))
    return diff, se, len(pre), len(post)


rows = []
for s, (name, date, kind) in CHANGES.items():
    diff, se, n0, n1 = jump(s, ref_all, date)
    bench = []
    for r in ref_all:
        b, _, _, _ = jump(r, [x for x in ref_all if x != r], date)
        if not np.isnan(b):
            bench.append(b)
    bench = np.array(bench)
    rows.append({"sensor": s, "name": name, "date": date, "change": kind, "days_before": n0, "days_after": n1,
                 "jump_pct": 100 * (np.exp(diff) - 1) if not np.isnan(diff) else np.nan,
                 "ci_lo": 100 * (np.exp(diff - 1.96 * se) - 1) if not np.isnan(diff) else np.nan,
                 "ci_hi": 100 * (np.exp(diff + 1.96 * se) - 1) if not np.isnan(diff) else np.nan,
                 "reference_jumps_abs_median_pct": 100 * (np.exp(np.median(np.abs(bench))) - 1) if len(bench) else np.nan,
                 "reference_jumps_abs_max_pct": 100 * (np.exp(np.max(np.abs(bench))) - 1) if len(bench) else np.nan,
                 "share_reference_larger": float(np.mean(np.abs(bench) >= abs(diff))) if len(bench) and not np.isnan(diff) else np.nan})
    x = rows[-1]
    print(f"{s:>3} {name:<40} {date} {kind:<11} days {n0}/{n1} jump {x['jump_pct']:6.1f}% "
          f"[{x['ci_lo']:.1f}, {x['ci_hi']:.1f}] | reference |jump| median {x['reference_jumps_abs_median_pct']:.1f}% "
          f"max {x['reference_jumps_abs_max_pct']:.1f}% | share of reference sensors with a larger jump {x['share_reference_larger']:.2f}",
          flush=True)
pd.DataFrame(rows).to_csv(f"{OUT}/device_jump_check.csv", index=False)
print("saved", flush=True)
