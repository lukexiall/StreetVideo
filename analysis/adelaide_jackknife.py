"""Adelaide: leave-one-hot-day-out and leave-one-street-out checks for the shade result.

Usage: python3 analysis/adelaide_jackknife.py <observations_xlsx> <table_s4_bom_xlsx> <segments_js> <out_dir>
Re-estimates (i) summer hot x bare and (ii) all-season hot x canopy per 10 pts (volume, Poisson, segment x season x window FE),
dropping one hot observation day (max >= 30 degC) at a time, then one street at a time.
"""
import json
import os
import re
import sys

import numpy as np
import pandas as pd
import pyfixest as pf

from adelaide_sessions import add_zero_sessions

OBS, S4, SEGJS, OUT = sys.argv[1:5]
b = pd.read_excel(S4, "BoM daily", header=2)
b.columns = ["date", "tmin", "tmax", "rain", "t09", "t15", "t0915"]
b["date"] = pd.to_datetime(b.date, errors="coerce")
seg = pd.DataFrame(json.loads(re.search(r"SEGMENT_DATA = (\[.*?\]);", open(SEGJS).read(), re.S).group(1))).set_index("seg")
s = add_zero_sessions(pd.read_excel(OBS, "Pedestrians"), OBS).drop_duplicates("session")
s["date"] = pd.to_datetime(s.date)
s = s.merge(b, on="date", how="left")
s["volume"] = s.pedestrian_volume_session
s["bare"] = (s.segment.map(seg.canopy) < 10).astype(int)
s["can10"] = s.segment.map(seg.canopy) / 10
s["weekend"] = (s.day_type == "weekend").astype(int)
s["wet"] = (s.rain > 0.2).astype(int)
s["school_hol"] = ((s.date >= "2025-12-13") | s.date.between("2025-09-27", "2025-10-12")).astype(int)
s["pub_hol"] = s.date.isin(pd.to_datetime(["2025-10-06", "2025-12-24", "2025-12-25", "2025-12-26", "2025-12-31", "2026-01-01"])).astype(int)
s["hot"] = (s.tmax >= 30).astype(int)
s["fe"] = s.segment + "_" + s.season + "_" + s.period
CTRL = "weekend + wet + school_hol + pub_hol"
VC = {"CRV1": "date"}


def est(d):
    r1 = pf.fepois(f"volume ~ hot + hot:bare + {CTRL} | fe", data=d[d.season == "summer"], vcov=VC).tidy().loc["hot:bare"]
    r2 = pf.fepois(f"volume ~ hot + hot:can10 + {CTRL} | fe", data=d, vcov=VC).tidy().loc["hot:can10"]
    return 100 * (np.exp(r1.Estimate) - 1), r1["Pr(>|t|)"], 100 * (np.exp(r2.Estimate) - 1), r2["Pr(>|t|)"]


rows = [("none (all data)", *est(s))]
for dt in sorted(s[s.hot == 1].date.unique()):
    rows.append((f"drop {pd.Timestamp(dt).date()} ({s[s.date == dt].street.iloc[0]}, max {s[s.date == dt].tmax.iloc[0]:.1f})",
                 *est(s[s.date != dt])))
for st in sorted(s.street.unique()):
    rows.append((f"drop street {st}", *est(s[s.street != st])))
res = pd.DataFrame(rows, columns=["dropped", "summer_hot_x_bare_pct", "p_bare", "hot_x_canopy10_pct", "p_canopy"])
res.round(3).to_csv(f"{OUT}/adelaide_jackknife.csv", index=False)
print(res.round(3).to_string(index=False))
d = res.iloc[1:15]
print(f"\nleave-one-hot-day-out: bare {d.summer_hot_x_bare_pct.min():.1f} to {d.summer_hot_x_bare_pct.max():.1f}% "
      f"(p<0.05 in {(d.p_bare < 0.05).sum()}/14, all negative: {(d.summer_hot_x_bare_pct < 0).all()}); "
      f"canopy {d.hot_x_canopy10_pct.min():.1f} to {d.hot_x_canopy10_pct.max():.1f}% (p<0.05 in {(d.p_canopy < 0.05).sum()}/14)")
