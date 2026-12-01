"""Reviewer-proofing checks for the shade (bare-footpath) result (Melbourne, 100 outdoor sensors).

Usage: python3 analysis/rigor_checks.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <melbourne_final_dir> <out_dir>

A  Two-way fixed effects: date-hour FE (absorbs everything that hits the whole city in a given hour: events,
   holidays, school terms, weather, COVID residue) + sensor x year-month x hour FE. The heat main effect is absorbed;
   heat x bare is identified from different responses of bare vs shaded footpaths in the same hour.
B  Time-matched canopy: 2011 map for 2009-2014, 2018 map for 2015-2019, 2021 map for 2022-2026.
C  Apparent temperature: extreme heat = apparent temperature above its hourly 90th percentile.
D  Inference: (i) clusters by street (sensors on the same street not independent) + date;
   (ii) two-step: one heat effect per sensor, then weighted regression on bare + controls, with a
   10,000-draw permutation test that reshuffles which sensors are bare.
E  Multiple testing: Benjamini-Hochberg q-values for the subgroup tests (shade_when, C5).
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, RES, OUT = sys.argv[1:6]
os.makedirs(OUT, exist_ok=True)
rows = []


def log(part, label, est, se, p, n=None):
    rows.append({"part": part, "label": label, "est_logpts": 100 * est, "ci_low": 100 * (est - 1.96 * se),
                 "ci_high": 100 * (est + 1.96 * se), "p": p, "note": n})
    print(f"{part} {label:<64} {100*est:6.2f} [{100*(est-1.96*se):6.2f}, {100*(est+1.96*se):6.2f}] p={p:.4f}", flush=True)


c, _ = cl.prepare(*cl.melbourne(RAW, INV))
inv = pd.read_csv(INV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c = c[c.sensor.isin(fpc.index)].copy()
c["can21"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c = c.dropna(subset=["can21"])
c["bare"] = (c.can21 < 10).astype(int)
yr = c.dt.dt.year + (c.dt.dt.month >= 11)  # season year (Nov-Dec belong to next summer)
cy = np.select([yr <= 2014, yr <= 2019], [2011, 2018], 2021)
c["can_t"] = np.select([cy == 2011, cy == 2018], [c.sensor.map(fpc.fp_sameside_segment_2011), c.sensor.map(fpc.fp_sameside_segment_2018)],
                       c.can21)
c["bare_t"] = (c.can_t < 10).astype(int)
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
fd = pd.read_csv(f"{RES}/fived/fived_by_sensor.csv").set_index("location_id")
fd["log_businesses_100m"] = np.log1p(fd.businesses_100m); fd["log_dist_tram_m"] = np.log1p(fd.dist_tram_m)
FV = ["floor_area_ratio_100m", "land_use_entropy_100m", "log_businesses_100m", "street_segments_200m",
      "log_dist_tram_m", "dist_townhall_m", "bldg_height_30m", "tall_share_30m"]
for v in FV:
    x = c.sensor.map(fd[v]).astype(float); c[f"z_{v}"] = (x - x.mean()) / x.std()
Z = " + ".join(f"heat:z_{v}" for v in FV)
c["street"] = c.sensor.map(fpc.segment_street).fillna("unknown").astype(str)
c["dth"] = c.dt.dt.strftime("%Y%m%d%H")
c["sym_h"] = c.sensor.astype(str) + "_" + c.dt.dt.strftime("%Y%m") + "_" + c.hour.astype(str)
# apparent temperature heat flag
sun = pd.read_csv(f"{RAW}/weather_hourly_sun.csv").drop_duplicates("time")
sun["dt"] = pd.to_datetime(sun.time)
sun = sun[sun.dt.dt.month.isin(cl.WARM)]
sun["hour"] = sun.dt.dt.hour
p90a = sun.groupby("hour").apparent_temperature.quantile(0.9)
sun["heat_at"] = (sun.apparent_temperature > sun.hour.map(p90a)).astype(int)
c = c.merge(sun[["dt", "heat_at"]], on="dt", how="left")
print(f"rows {len(c)}, sensors {c.sensor.nunique()}, streets {c.street.nunique()}, bare (2021) {c.drop_duplicates('sensor').bare.sum()}, "
      f"sensors whose bare status changes over time {(c.groupby('sensor').bare_t.nunique() > 1).sum()}", flush=True)
FE2 = "dth + sym_h"
V2 = {"CRV1": "sensor+date_id"}
VS = {"CRV1": "street+date_id"}

# ---- A two-way FE ---------------------------------------------------------------------------
for lab, f in [("A two-way FE: heat x bare", f"count ~ heat:bare + heat:log_seats + heat:bld_10 | {FE2}"),
               ("A two-way FE: heat x bare, + 5D & building shade", f"count ~ heat:bare + heat:log_seats + heat:bld_10 + {Z} | {FE2}")]:
    t = pf.fepois(f, data=c, vcov=V2).tidy().loc["heat:bare"]
    log("A", lab, t.Estimate, t["Std. Error"], t["Pr(>|t|)"])
c["can10"] = c.can21 / 10
t = pf.fepois(f"count ~ heat:can10 + heat:log_seats + heat:bld_10 + {Z} | {FE2}", data=c, vcov=V2).tidy().loc["heat:can10"]
log("A", "two-way FE: heat x canopy per 10 pts, + 5D", t.Estimate, t["Std. Error"], t["Pr(>|t|)"])

# ---- B time-matched canopy -------------------------------------------------------------------
t = pf.fepois(f"count ~ heat:bare_t + heat:log_seats + heat:bld_10 | {FE2}", data=c, vcov=V2).tidy().loc["heat:bare_t"]
log("B", "time-matched canopy (2011/2018/2021): heat x bare", t.Estimate, t["Std. Error"], t["Pr(>|t|)"])
for per, lo, hi in [("2009-2014", 0, 2014), ("2015-2019", 2015, 2019), ("2022-2026", 2020, 2030)]:
    d = c[(yr >= lo).values & (yr <= hi).values]
    t = pf.fepois(f"count ~ heat:bare_t + heat:log_seats + heat:bld_10 | {FE2}", data=d, vcov=V2).tidy().loc["heat:bare_t"]
    log("B", f"time-matched canopy, {per} only (sensors {d.sensor.nunique()})", t.Estimate, t["Std. Error"], t["Pr(>|t|)"])

# ---- C apparent temperature ----------------------------------------------------------------
ca = c.dropna(subset=["heat_at"]).copy()
ca["heat"] = ca.heat_at.astype(int)
t = pf.fepois(f"count ~ heat:bare + heat:log_seats + heat:bld_10 | {FE2}", data=ca, vcov=V2).tidy().loc["heat:bare"]
log("C", "apparent temperature P90: heat x bare (two-way FE)", t.Estimate, t["Std. Error"], t["Pr(>|t|)"])
ca["stratum2"] = ca.stratum
mix = ca.groupby("stratum").heat.agg(["min", "max"])
cm = ca[ca.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
t = pf.fepois(f"count ~ heat + {cl.CTRL} | stratum", data=cm, vcov=V2).tidy().loc["heat"]
log("C", "apparent temperature P90: main heat effect (matched)", t.Estimate, t["Std. Error"], t["Pr(>|t|)"])

# ---- D inference ----------------------------------------------------------------------------
t = pf.fepois(f"count ~ heat:bare + heat:log_seats + heat:bld_10 | {FE2}", data=c, vcov=VS).tidy().loc["heat:bare"]
log("D", "two-way FE, SE clustered by street + date", t.Estimate, t["Std. Error"], t["Pr(>|t|)"], f"{c.street.nunique()} streets")
mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
per = []
for sid, d in m.groupby("sensor"):
    try:
        r = pf.fepois(f"count ~ heat + {cl.CTRL} | stratum", data=d, vcov={"CRV1": "date_id"}).tidy().loc["heat"]
        per.append({"sensor": sid, "b": r.Estimate, "se": r["Std. Error"]})
    except Exception:
        pass
per = pd.DataFrame(per)
per["bare"] = per.sensor.map(lambda s: int(fpc.fp_sameside_segment_2021[s] < 10))
per["log_seats"] = np.log1p(per.sensor.map(inv.cafe_seats_50m)); per["bld_10"] = per.sensor.map(inv.building_cover_50m) / 10
per = per[per.se > 0].dropna()
per.to_csv(f"{OUT}/per_sensor_heat_effects.csv", index=False)
W = 1 / per.se ** 2
X = np.column_stack([np.ones(len(per)), per.bare, per.log_seats, per.bld_10])


def wls(Xm, y, w):
    Xw = Xm * np.sqrt(w)[:, None]; yw = y * np.sqrt(w)
    beta, *_ = np.linalg.lstsq(Xw, yw, rcond=None)
    res = yw - Xw @ beta
    XtX = np.linalg.inv(Xw.T @ Xw)
    meat = (Xw * res[:, None]).T @ (Xw * res[:, None])
    return beta, np.sqrt(np.diag(XtX @ meat @ XtX))   # HC0 robust


beta, se = wls(X, per.b.values, W.values)
rng = np.random.default_rng(2026)
perm = np.array([wls(np.column_stack([X[:, 0], rng.permutation(per.bare.values), X[:, 2], X[:, 3]]), per.b.values, W.values)[0][1]
                 for _ in range(10000)])
p_perm = (np.abs(perm) >= abs(beta[1])).mean()
from scipy.stats import norm
log("D", f"two-step: per-sensor heat effect on bare (n={len(per)}), robust SE", beta[1], se[1], 2 * (1 - norm.cdf(abs(beta[1] / se[1]))))
log("D", "two-step: permutation test (10,000 reshuffles of bare)", beta[1], se[1], p_perm, "p is permutation p")
print(f"per-sensor heat effects: median {100*per.b.median():.1f} log-pts; bare median {100*per[per.bare==1].b.median():.1f}, "
      f"shaded median {100*per[per.bare==0].b.median():.1f}", flush=True)

# ---- E multiple testing ---------------------------------------------------------------------
def bh(p):
    p = np.asarray(p); n = len(p); o = np.argsort(p)
    q = np.empty(n); q[o] = np.minimum.accumulate((p[o] * n / np.arange(1, n + 1))[::-1])[::-1]
    return np.minimum(q, 1)


sw = pd.concat([pd.read_csv(f"{RES}/shade_when/shade_when.csv").rename(columns={"group": "test"}),
                pd.read_csv(f"{RES}/shade_when/shade_by_temperature.csv").rename(columns={"band": "test"})])
sw["q_BH"] = bh(sw.p_gap.values)
sw[["test", "gap_points", "p_gap", "q_BH"]].to_csv(f"{OUT}/multiple_testing_shade_when.csv", index=False)
print(sw[["test", "gap_points", "p_gap", "q_BH"]].round(3).to_string(index=False), flush=True)
c5 = pd.read_csv(f"{RES}/checks/checks_summary.csv")
c5 = c5[c5.check == "C5"].copy(); c5["q_BH"] = bh(c5.p.values)
c5[["label", "pct_or_points", "p", "q_BH"]].to_csv(f"{OUT}/multiple_testing_C5.csv", index=False)
pd.DataFrame(rows).to_csv(f"{OUT}/rigor_checks.csv", index=False)
print("saved", flush=True)
