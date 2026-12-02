"""Direct test of differences between canopy-measurement scales (Melbourne).

Usage: python3 analysis/scale_difference.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <buffer_canopy_csv> <out_dir>

For each scale k (footpath, all land within 50/100/250 m), low_k = the 35 sensors with the least canopy at that scale.
Stacked estimation: the matched sample is copied once per scale; each copy has its own strata fixed effects and
its own heat, heat x low_k, heat x controls and weather terms. Standard errors are clustered by sensor and date across
copies, so the covariance between scale estimates is estimated and differences can be tested directly.
Reported: each scale's estimate, and footpath minus each buffer with 95% CI and p.
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf
from scipy.stats import norm

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, BUF, OUT = sys.argv[1:6]
os.makedirs(OUT, exist_ok=True)
inv = pd.read_csv(INV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
buf = pd.read_csv(BUF).set_index("location_id")
c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c = c[c.sensor.isin(buf.index)].copy()
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)].copy()
scales = {"fp": fpc.fp_sameside_segment_2021, "b50": buf.all_land_50m, "b100": buf.all_land_100m, "b250": buf.all_land_250m}
parts = []
for k, ser in scales.items():
    sv = ser.reindex(m.sensor.unique())
    low = sv.rank(method="first") <= 35
    d = m[["count", "heat", "stratum", "sensor", "date_id", "log_seats", "bld_10", "precipitation", "wind_speed_10m",
           "relative_humidity_2m"]].copy()
    d["copy"] = k
    d["st"] = k + "_" + d.stratum
    for kk in scales:
        on = int(kk == k)
        d[f"h_{kk}"] = d.heat * on
        d[f"lo_{kk}"] = d.heat * d.sensor.map(low).astype(int) * on
        d[f"s_{kk}"] = d.log_seats * d.heat * on
        d[f"b_{kk}"] = d.bld_10 * d.heat * on
        for w_ in ["precipitation", "wind_speed_10m", "relative_humidity_2m"]:
            d[f"{w_[:4]}_{kk}"] = d[w_] * on
    parts.append(d)
st = pd.concat(parts, ignore_index=True)
terms = []
for kk in scales:
    terms += [f"h_{kk}", f"lo_{kk}", f"s_{kk}", f"b_{kk}", f"prec_{kk}", f"wind_{kk}", f"rela_{kk}"]
fit = pf.fepois("count ~ " + " + ".join(terms) + " | st", data=st, vcov={"CRV1": "sensor+date_id"})
t, V = fit.tidy(), fit._vcov
idx = {kk: list(t.index).index(f"lo_{kk}") for kk in scales}
rows = []
for kk in scales:
    i = idx[kk]
    rows.append({"comparison": f"{kk} estimate", "est": 100 * t.Estimate.iloc[i], "lo": 100 * (t.Estimate.iloc[i] - 1.96 * np.sqrt(V[i, i])),
                 "hi": 100 * (t.Estimate.iloc[i] + 1.96 * np.sqrt(V[i, i])), "p": t["Pr(>|t|)"].iloc[i]})
for kk in ["b50", "b100", "b250"]:
    i, j = idx["fp"], idx[kk]
    dlt = t.Estimate.iloc[i] - t.Estimate.iloc[j]
    se = np.sqrt(V[i, i] + V[j, j] - 2 * V[i, j])
    rows.append({"comparison": f"footpath minus {kk}", "est": 100 * dlt, "lo": 100 * (dlt - 1.96 * se), "hi": 100 * (dlt + 1.96 * se),
                 "p": 2 * norm.sf(abs(dlt / se))})
r = pd.DataFrame(rows)
r.round(4).to_csv(f"{OUT}/scale_difference.csv", index=False)
print(r.round(3).to_string(index=False))
