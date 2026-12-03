"""Export the matched Melbourne sample for the mixed (multilevel) model in R.

Usage: python3 analysis/glmm_export.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <out_csv_gz>

Same sample as the fixed-effects model (strata with both extreme-heat and ordinary hours). Footpath canopy is coded
with the same four-knot restricted cubic spline basis (knots 2.5/10/20/40%) used in the main model.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, OUT = sys.argv[1:5]
K = np.array([2.5, 10, 20, 40])


def rcs(x, k=K):
    x = np.asarray(x, float)
    p3 = lambda u: np.clip(u, 0, None) ** 3
    out = [x]
    for j in range(len(k) - 2):
        out.append((p3(x - k[j]) - p3(x - k[-2]) * (k[-1] - k[j]) / (k[-1] - k[-2])
                    + p3(x - k[-1]) * (k[-2] - k[j]) / (k[-1] - k[-2])) / (k[-1] - k[0]) ** 2)
    return np.column_stack(out)


inv = pd.read_csv(INV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c = c.dropna(subset=["canopy"])
mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)].copy()
B = rcs(m.canopy.values)
m["s0"], m["s1"], m["s2"] = B[:, 0] / 10, B[:, 1], B[:, 2]   # s0 = canopy per 10 points
m["bare"] = (m.canopy < 10).astype(int)
ls = np.log1p(m.sensor.map(inv.cafe_seats_50m)); m["log_seats"] = ls - ls.mean()
bc = m.sensor.map(inv.building_cover_50m); m["bld_10"] = (bc - bc.mean()) / 10
for v in ["precipitation", "wind_speed_10m", "relative_humidity_2m"]:
    m[v[:4]] = (m[v] - m[v].mean()) / m[v].std()
m["ym"] = m.dt.dt.strftime("%Y%m")
m["wd"] = m.dt.dt.weekday
m["stratum_id"] = m.stratum
cols = ["count", "heat", "canopy", "s0", "s1", "s2", "bare", "log_seats", "bld_10", "prec", "wind", "rela",
        "sensor", "date_id", "ym", "wd", "hour", "stratum_id"]
m[cols].to_csv(OUT, index=False, compression="gzip")
print(len(m), "rows", m.sensor.nunique(), "sensors", m.date_id.nunique(), "days", flush=True)
