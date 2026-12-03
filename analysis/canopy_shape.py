"""Robustness of the nonlinear canopy shape (Melbourne, matched extreme-heat model).

Usage: python3 analysis/canopy_shape.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <out_dir>

Heat effect as a function of footpath canopy, estimated with:
  restricted cubic splines with different knots (fixed 2.5/10/20/40; 5/15/30/50; 3 knots 5/15/35; 5 knots
  2.5/7.5/15/25/40; Harrell percentile knots 5/35/65/95 of the sensor distribution), piecewise linear with knots at
  10 and 20%, and a linear term. Controls: heat x cafe seats, heat x building cover, weather.
Reported: predicted change at 0, 5, 10, 20, 30 and 45% canopy, Wald p for nonlinearity, and the drop from 0% to 20%.
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf
from scipy.stats import chi2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
inv = pd.read_csv(INV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c = c.dropna(subset=["canopy"])
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)].copy()
sens = fpc.fp_sameside_segment_2021.reindex(m.sensor.unique())


def rcs(x, k):
    x = np.asarray(x, float); k = np.asarray(k, float)
    p3 = lambda u: np.clip(u, 0, None) ** 3
    out = [x]
    for j in range(len(k) - 2):
        out.append((p3(x - k[j]) - p3(x - k[-2]) * (k[-1] - k[j]) / (k[-1] - k[-2])
                    + p3(x - k[-1]) * (k[-2] - k[j]) / (k[-1] - k[-2])) / (k[-1] - k[0]) ** 2)
    return np.column_stack(out)


def pw(x, k=(10, 20)):
    x = np.asarray(x, float)
    return np.column_stack([x] + [np.clip(x - kk, 0, None) for kk in k])


SPECS = {"RCS knots 2.5/10/20/40 (main)": lambda x: rcs(x, [2.5, 10, 20, 40]),
         "RCS knots 5/15/30/50": lambda x: rcs(x, [5, 15, 30, 50]),
         "RCS 3 knots 5/15/35": lambda x: rcs(x, [5, 15, 35]),
         "RCS 5 knots 2.5/7.5/15/25/40": lambda x: rcs(x, [2.5, 7.5, 15, 25, 40]),
         "RCS percentile knots (5/35/65/95th)": lambda x: rcs(x, np.percentile(sens, [5, 35, 65, 95])),
         "Piecewise linear, knots 10 and 20": lambda x: pw(x),
         "Linear": lambda x: np.asarray(x, float)[:, None]}
GRID = np.array([0, 5, 10, 20, 30, 45], float)
rows = []
for name, f in SPECS.items():
    B = f(m.canopy.values)
    cols = [f"z{j}" for j in range(B.shape[1])]
    for j, cc in enumerate(cols):
        m[cc] = B[:, j]
    fit = pf.fepois("count ~ heat + " + " + ".join(f"heat:{cc}" for cc in cols)
                    + f" + heat:log_seats + heat:bld_10 + {cl.CTRL} | stratum", data=m, vcov={"CRV1": "sensor+date_id"})
    t, V = fit.tidy(), fit._vcov
    names = ["heat"] + [f"heat:{cc}" for cc in cols]
    ix = [list(t.index).index(n) for n in names]
    beta, Vs = t.Estimate.values[ix], V[np.ix_(ix, ix)]
    X = np.column_stack([np.ones(len(GRID)), f(GRID)])
    est = X @ beta
    se = np.sqrt(np.einsum("ij,jk,ik->i", X, Vs, X))
    r = {"spec": name}
    for g_, e_, s_ in zip(GRID, est, se):
        r[f"at_{int(g_)}"] = round(100 * (np.exp(e_) - 1), 1)
        r[f"ci_{int(g_)}"] = f"{100*(np.exp(e_-1.96*s_)-1):.1f} to {100*(np.exp(e_+1.96*s_)-1):.1f}"
    d = X[3] - X[0]
    dl, dse = d @ beta, np.sqrt(d @ Vs @ d)
    r["gain_0_to_20_logpts"] = round(100 * dl, 1)
    r["gain_0_to_20_p"] = round(2 * (1 - __import__("scipy").stats.norm.cdf(abs(dl / dse))), 4)
    d2 = X[5] - X[3]
    r["change_20_to_45_logpts"] = round(100 * (d2 @ beta), 1)
    r["change_20_to_45_p"] = round(2 * (1 - __import__("scipy").stats.norm.cdf(abs((d2 @ beta) / np.sqrt(d2 @ Vs @ d2)))), 4)
    if len(cols) > 1:
        nl = ix[2:]
        w = t.Estimate.values[nl] @ np.linalg.inv(V[np.ix_(nl, nl)]) @ t.Estimate.values[nl]
        r["nonlinear_p"] = round(1 - chi2.cdf(w, len(nl)), 5)
    rows.append(r)
    print(name, {k: r[k] for k in r if k.startswith(("at_", "gain", "change", "nonlinear"))}, flush=True)
pd.DataFrame(rows).to_csv(f"{OUT}/canopy_shape.csv", index=False)
print("saved", flush=True)
