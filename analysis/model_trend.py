"""Melbourne: has the heat sensitivity of street activity changed over time?

Usage: python3 analysis/model_trend.py <melbourne_raw_dir> <inventory_csv> <out_dir>

(1) Temperature-band effects (vs < 25 degC) for outdoor sensors in three periods:
    2009-2014, 2015-2019, 2022-2026 (COVID years excluded by citylib). Estimated for all outdoor
    sensors active in each period, and for a balanced panel of sensors active in all three periods.
Note: the 34 indoor sensors in the location list have no records in the public hourly count
files, so an indoor-venue comparison is not possible with these data.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
inv = pd.read_csv(INV)

# ---- (1) trend, outdoor ----------------------------------------------------
mel, _ = cl.prepare(*cl.melbourne(RAW, INV))
periods = {"2009-2014": ("2009-01-01", "2014-12-31 23:00"), "2015-2019": ("2015-01-01", "2019-12-31 23:00"),
           "2022-2026": ("2022-01-01", "2026-12-31 23:00")}
active = {p: set(mel[mel.dt.between(*r)].sensor.unique()) for p, r in periods.items()}
balanced = set.intersection(*active.values())
print("outdoor sensors per period:", {p: len(s) for p, s in active.items()}, "| in all three:", len(balanced), flush=True)
res = []
for p, r in periods.items():
    d = mel[mel.dt.between(*r)]
    for label, dd in [(f"all sensors {p}", d), (f"balanced {p}", d[d.sensor.isin(balanced)])]:
        b = cl.band_effects(dd, label)
        b["period"], b["panel"] = p, label.split()[0]
        res.append(b)
        print(b[["group", "band", "pct", "lo", "hi", "days_in_band", "sensors"]].round(1).to_string(index=False), flush=True)
pd.concat(res).to_csv(f"{OUT}/trend_bands.csv", index=False)

print("saved")
