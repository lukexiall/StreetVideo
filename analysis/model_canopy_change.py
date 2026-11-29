"""Within-sensor test: when footpath canopy at a sensor changes, does its heat response change?

Usage: python3 analysis/model_canopy_change.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <out_dir>

Canopy is time-varying by period, from the complete canopy maps:
  2009-2014 -> 2011 map, 2015-2019 -> 2018 map, 2022-2026 -> 2021 map.
Model (Poisson, matched strata sensor x year-month x weekday x hour):
  count ~ heat:sensor + heat:period + heat:canopy_t + weather | stratum
heat:sensor absorbs every fixed difference between streets in their heat response;
heat:period absorbs city-wide changes over time (e.g. the post-COVID increase). The canopy
term is therefore identified only from changes in canopy at the same sensor across periods.
Note: the three maps used different imagery (2008 aerial + LiDAR; 2018 aerial; 2021
multispectral), so part of any measured change can be a mapping difference.
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
mel, _ = cl.prepare(*cl.melbourne(RAW, INV))
mel["period"] = np.select([mel.dt.dt.year <= 2014, mel.dt.dt.year <= 2019], ["p2011", "p2018"], "p2021")
fpc = pd.read_csv(FPC).set_index("location_id")

rows = []
for measure in ["fp_sameside_segment", "fp_sameside_50m", "fp_bothsides_50m"]:
    d = mel.copy()
    d["canopy_t"] = [fpc.at[s, f"{measure}_{p[1:]}"] if s in fpc.index else np.nan for s, p in zip(d.sensor, d.period)]
    d = d.dropna(subset=["canopy_t"])
    multi = d.groupby("sensor").period.nunique()
    d = d[d.sensor.isin(multi[multi >= 2].index)]
    mix = d.groupby("stratum").heat.agg(["min", "max"])
    d = d[d.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
    d["canopy10"] = d.canopy_t / 10
    d["sensor_c"] = d.sensor.astype(str)
    chg = d.groupby("sensor").canopy_t.agg(lambda x: x.max() - x.min())
    m = pf.fepois(f"count ~ heat:C(sensor_c) + heat:C(period) + heat:canopy10 + {cl.CTRL} | stratum",
                  data=d, vcov={"CRV1": "sensor+date_id"})
    t = m.tidy().loc["heat:canopy10"]
    rows.append({"measure": measure, "est": t.Estimate, "se": t["Std. Error"], "p": t["Pr(>|t|)"],
                 "sensors": d.sensor.nunique(), "sensors_change_ge5": int((chg >= 5).sum()),
                 "sensors_change_ge10": int((chg >= 10).sum()), "n_obs": len(d)})
    print(rows[-1], flush=True)
r = pd.DataFrame(rows)
r["pp_per_10"] = 100 * r.est
r["lo"], r["hi"] = 100 * (r.est - 1.96 * r.se), 100 * (r.est + 1.96 * r.se)
r.to_csv(f"{OUT}/canopy_change_within_sensor.csv", index=False)
print(r.round(3).to_string(index=False))
