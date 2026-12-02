"""Heat effect by tree canopy x overhead cover group (point-cloud cover v2).

Usage: python3 analysis/cover_groups.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <cover_csv> <out_csv>
Groups: canopy < 10% vs >= 10%, crossed with overhead cover < 25% vs >= 25%. Matched model, heat x group
(reference: canopy >= 10% and cover < 25%), heat x cafe seats and building cover, weather.
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, COV, OUT = sys.argv[1:6]
inv = pd.read_csv(INV).set_index("location_id")
cov = pd.read_csv(COV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c = c[c.sensor.isin(cov.index)].copy()
can = c.sensor.map(fpc.fp_sameside_segment_2021)
cv = c.sensor.map(cov.cover_share)
c["grp"] = np.select([(can < 10) & (cv >= .25), (can < 10) & (cv < .25), (can >= 10) & (cv >= .25)],
                     ["bare_covered", "bare_uncovered", "shaded_covered"], "shaded_uncovered")
for g in ["bare_covered", "bare_uncovered", "shaded_covered"]:
    c[g] = (c.grp == g).astype(int)
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
t = pf.fepois(f"count ~ heat + heat:bare_covered + heat:bare_uncovered + heat:shaded_covered + heat:log_seats + heat:bld_10 + {cl.CTRL} | stratum",
              data=m, vcov={"CRV1": "sensor+date_id"}).tidy()
rows = [{"group": "shaded_uncovered (ref)", "n": m[m.grp == "shaded_uncovered"].sensor.nunique(),
         "heat_effect_pct": 100 * (np.exp(t.loc["heat"].Estimate) - 1), "diff_logpts": 0, "p": np.nan}]
for g in ["bare_covered", "bare_uncovered", "shaded_covered"]:
    rows.append({"group": g, "n": m[m.grp == g].sensor.nunique(),
                 "heat_effect_pct": 100 * (np.exp(t.loc["heat"].Estimate + t.loc[f"heat:{g}"].Estimate) - 1),
                 "diff_logpts": 100 * t.loc[f"heat:{g}"].Estimate, "p": t.loc[f"heat:{g}"]["Pr(>|t|)"]})
r = pd.DataFrame(rows)
r.round(3).to_csv(OUT, index=False)
print(r.round(3).to_string(index=False))
