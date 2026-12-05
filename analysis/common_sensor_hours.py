"""Sensor-hours per period for the 25 common sensors (Table S6), from the analysis sample.

Usage: python3 analysis/common_sensor_hours.py <melbourne_raw_dir> <inventory_csv> <out_csv>
Sample as in citylib.prepare (November-March, 08:00-18:59, COVID period and public holidays excluded).
Periods as in trend_checks.py.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, OUT = sys.argv[1:4]
PER = {"early": ("2009-01-01", "2014-12-31 23:00"), "mid": ("2015-01-01", "2019-12-31 23:00"),
       "late": ("2022-01-01", "2026-12-31 23:00")}
c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c["period"] = np.select([c.dt.between(*PER[k]) for k in PER], list(PER), "none")
n = c[c.period != "none"].groupby(["sensor", "period"]).size().unstack()[list(PER)]
n.dropna().astype(int).to_csv(OUT)
print(n.dropna().astype(int).to_string(), flush=True)
