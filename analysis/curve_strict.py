"""Re-estimate the whole canopy curve under strict designs (Melbourne).

Usage: python3 analysis/curve_strict.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <melbourne_final_dir> <out_dir>

Canopy: four-knot restricted cubic spline (2.5/10/20/40%), interacted with extreme heat.
Designs:
  A matched strata (main)                                  | stratum FE
  B two-way FE: date-hour + sensor x year-month x hour     | heat main effect absorbed; spline x heat identified
  C B + heat x all 5D measures and building shade
  D B with time-matched canopy (2011 map for 2009-14, 2018 for 2015-19, 2021 for 2022-26)
Reported for each: change in the heat effect from 0% to 20% canopy and from 20% to 45% (log-points, 95% CI, p),
and the Wald test of the nonlinear spline terms. Sample sizes are reported.
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf
from scipy.stats import chi2, norm

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, RES, OUT = sys.argv[1:6]
os.makedirs(OUT, exist_ok=True)
K = np.array([2.5, 10, 20, 40])
VC = {"CRV1": "sensor+date_id"}


def rcs(x, k=K):
    x = np.asarray(x, float)
    p3 = lambda u: np.clip(u, 0, None) ** 3
    out = [x / 10]
    for j in range(len(k) - 2):
        out.append((p3(x - k[j]) - p3(x - k[-2]) * (k[-1] - k[j]) / (k[-1] - k[-2])
                    + p3(x - k[-1]) * (k[-2] - k[j]) / (k[-1] - k[-2])) / (k[-1] - k[0]) ** 2)
    return np.column_stack(out)


inv = pd.read_csv(INV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c = c[c.sensor.isin(fpc.index)].copy()
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c = c.dropna(subset=["canopy"])
print(f"analysis sample: {len(c):,} sensor-hours, {c.sensor.nunique()} sensors, {c.date.nunique()} days", flush=True)
yr = c.dt.dt.year + (c.dt.dt.month >= 11)
c["canopy_t"] = np.select([yr <= 2014, yr <= 2019], [c.sensor.map(fpc.fp_sameside_segment_2011), c.sensor.map(fpc.fp_sameside_segment_2018)],
                          c.canopy)
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
fd = pd.read_csv(f"{RES}/fived/fived_by_sensor.csv").set_index("location_id")
fd["log_businesses_100m"] = np.log1p(fd.businesses_100m); fd["log_dist_tram_m"] = np.log1p(fd.dist_tram_m)
FV = ["floor_area_ratio_100m", "land_use_entropy_100m", "log_businesses_100m", "street_segments_200m",
      "log_dist_tram_m", "dist_townhall_m", "bldg_height_30m", "tall_share_30m"]
for v in FV:
    x = c.sensor.map(fd[v]).astype(float); c[f"z_{v}"] = (x - x.mean()) / x.std()
Z = " + ".join(f"heat:z_{v}" for v in FV)
c["dth"] = c.dt.dt.strftime("%Y%m%d%H")
c["sym_h"] = c.sensor.astype(str) + "_" + c.dt.dt.strftime("%Y%m") + "_" + c.hour.astype(str)
for src, pre in [("canopy", "s"), ("canopy_t", "t")]:
    B = rcs(c[src].values)
    for j in range(3):
        c[f"{pre}{j}"] = B[:, j]
mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
print(f"matched sample (main model): {len(m):,} sensor-hours, {m.sensor.nunique()} sensors, {m.date.nunique()} days", flush=True)
G = rcs(np.array([0.0, 20.0, 45.0]))
rows = []


def report(label, fit, pre, n):
    t, V = fit.tidy(), fit._vcov
    nm = [f"heat:{pre}{j}" for j in range(3)]
    ix = [list(t.index).index(x) for x in nm]
    bb, VV = t.Estimate.values[ix], V[np.ix_(ix, ix)]
    out = {"design": label, "n_sensor_hours": n}
    for a_, b_, key in [(0, 1, "0_to_20"), (1, 2, "20_to_45")]:
        d = G[b_] - G[a_]
        e, se = d @ bb, np.sqrt(d @ VV @ d)
        out[f"change_{key}"] = round(100 * e, 2); out[f"ci_{key}"] = f"{100*(e-1.96*se):.1f} to {100*(e+1.96*se):.1f}"
        out[f"p_{key}"] = round(2 * norm.sf(abs(e / se)), 4)
    w = bb[1:] @ np.linalg.inv(VV[1:, 1:]) @ bb[1:]
    out["nonlinear_p"] = round(1 - chi2.cdf(w, 2), 5)
    rows.append(out)
    print(out, flush=True)


SP = "heat:s0 + heat:s1 + heat:s2"
report("A matched strata (main)", pf.fepois(f"count ~ heat + {SP} + heat:log_seats + heat:bld_10 + {cl.CTRL} | stratum", data=m, vcov=VC), "s", len(m))
report("B two-way FE (date-hour; sensor x year-month x hour)",
       pf.fepois(f"count ~ {SP} + heat:log_seats + heat:bld_10 | dth + sym_h", data=c, vcov=VC), "s", len(c))
report("C two-way FE + 5D and building shade",
       pf.fepois(f"count ~ {SP} + heat:log_seats + heat:bld_10 + {Z} | dth + sym_h", data=c, vcov=VC), "s", len(c))
report("D two-way FE, time-matched canopy",
       pf.fepois("count ~ heat:t0 + heat:t1 + heat:t2 + heat:log_seats + heat:bld_10 | dth + sym_h", data=c, vcov=VC), "t", len(c))
pd.DataFrame(rows).to_csv(f"{OUT}/curve_strict.csv", index=False)
print("saved", flush=True)
