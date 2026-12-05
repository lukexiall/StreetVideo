"""Adelaide replication: heat, tree shade, pedestrian volume and lingering (author's field observations, 2025-26).

Usage: python3 analysis/adelaide_heat.py <observations_xlsx> <table_s4_bom_xlsx> <segments_js> <out_dir>

Data: 100 segments on 4 Adelaide main streets (Hindley, Gouger, Hutt, Melbourne St), 108 observation days
(21 Jul 2025 - 8 Jan 2026), each segment 3 days per season x 3 windows (06:00-09:30, 11:00-14:30, 16:00-19:30).
Session volume = pedestrians recorded in the window; lingering = duration_s per pedestrian (departure_status 0 = censored).
Temperature: BoM Adelaide (West Terrace, 023000) daily maximum; robustness with the 09:00 (morning) / 15:00 (other) reading.
Canopy: 2022 canopy cover per segment (thesis Table D.2); bare = < 10%.

Design (mirrors Melbourne): fixed effects for segment x season x window, so each segment-window is compared with
itself on the other days of the same season. Controls: weekend, rain, school holiday, public holiday.
Models
 V1 volume ~ daily-max bands (25-30, 30-35, >=35 vs < 25 degC)                       Poisson, SE by date
 V2 volume ~ hot day (max >= 30) + hot x bare  (and x canopy per 10 pts, x GVI per 10 pts)
 V3 volume, hot day by window (morning / noon / late afternoon)
 L1 lingering: log(duration) ~ hot + hot x bare (OLS FE; time ratio = exp(b)); SE by date
 L2 lingering: Weibull AFT with the same terms and segment x season x window strata dummies absorbed by demeaning? ->
    reported as a robustness check with lifelines if installed (no FE, segment covariates).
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
os.makedirs(OUT, exist_ok=True)

b = pd.read_excel(S4, "BoM daily", header=2)
b.columns = ["date", "tmin", "tmax", "rain", "t09", "t15", "t0915"]
b["date"] = pd.to_datetime(b.date, errors="coerce")
b = b.dropna(subset=["date"])
seg = pd.DataFrame(json.loads(re.search(r"SEGMENT_DATA = (\[.*?\]);", open(SEGJS).read(), re.S).group(1)))
seg = seg.set_index("seg")
p = add_zero_sessions(pd.read_excel(OBS, "Pedestrians"), OBS)
p["date"] = pd.to_datetime(p.date)
p = p.merge(b, on="date", how="left")
p["canopy"] = p.segment.map(seg.canopy)
p["bare"] = (p.canopy < 10).astype(int)
p["can10"] = p.canopy / 10
p["gvi10"] = p.GVI_seasonal / 10
p["weekend"] = (p.day_type == "weekend").astype(int)
p["wet"] = (p.rain > 0.2).astype(int)
p["school_hol"] = (p.date >= "2025-12-13").astype(int) | p.date.between("2025-09-27", "2025-10-12").astype(int)
pub = pd.to_datetime(["2025-10-06", "2025-12-24", "2025-12-25", "2025-12-26", "2025-12-31", "2026-01-01"])
p["pub_hol"] = p.date.isin(pub).astype(int)
p["t_sess"] = np.where(p.period == "morning", p.t09, p.t15)
p["band"] = pd.cut(p.tmax, [-50, 25, 30, 35, 60], right=False, labels=["lt25", "25_30", "30_35", "ge35"]).astype(str)
for k in ["25_30", "30_35", "ge35"]:
    p[f"b{k}"] = (p.band == k).astype(int)
p["hot"] = (p.tmax >= 30).astype(int)
p["fe"] = p.segment + "_" + p.season + "_" + p.period
CTRL = "weekend + wet + school_hol + pub_hol"
s = p.drop_duplicates("session").copy()
s["volume"] = s.pedestrian_volume_session
print(f"sessions {len(s)}, pedestrians {len(p)}, hot-day sessions {s.hot.sum()} on {s[s.hot==1].date.nunique()} days, "
      f"segments with a hot day {s[s.hot==1].segment.nunique()}; bare segments {s.drop_duplicates('segment').bare.sum()}", flush=True)
rows = []


def add(model, term, t, note=""):
    r = t.loc[term]
    rows.append({"model": model, "term": term, "est": r.Estimate, "se": r["Std. Error"], "p": r["Pr(>|t|)"],
                 "ratio_pct": 100 * (np.exp(r.Estimate) - 1), "note": note})
    print(f"{model:<44} {term:<16} {100*(np.exp(r.Estimate)-1):7.1f}%  (b={r.Estimate:.3f}, se={r['Std. Error']:.3f}) "
          f"p={r['Pr(>|t|)']:.4f} {note}", flush=True)


VC = {"CRV1": "date"}
t = pf.fepois(f"volume ~ b25_30 + b30_35 + bge35 + {CTRL} | fe", data=s, vcov=VC).tidy()
for k in ["b25_30", "b30_35", "bge35"]:
    add("V1 volume, daily max band vs <25", k, t)
s["above25"] = np.clip(s.tmax - 25, 0, None)
t = pf.fepois(f"volume ~ above25 + {CTRL} | fe", data=s, vcov=VC).tidy()
add("V1 volume, per degC of daily max above 25", "above25", t)
s["sess_above25"] = np.clip(s.t_sess - 25, 0, None)
t = pf.fepois(f"volume ~ sess_above25 + {CTRL} | fe", data=s, vcov=VC).tidy()
add("V1 volume, per degC of session temp above 25", "sess_above25", t, "09:00 / 15:00 BoM")

for lab, term in [("bare", "hot:bare"), ("canopy per 10 pts", "hot:can10"), ("GVI per 10 pts", "hot:gvi10")]:
    t = pf.fepois(f"volume ~ hot + {term} + {CTRL} | fe", data=s, vcov=VC).tidy()
    add(f"V2 volume, hot day (max>=30) x {lab}", "hot", t)
    add(f"V2 volume, hot day (max>=30) x {lab}", term, t)
t = pf.fepois(f"volume ~ hot + hot:bare + {CTRL} | fe", data=s[s.season == "summer"], vcov=VC).tidy()
add("V2 summer only: hot x bare", "hot:bare", t)
for per in ["morning", "noon", "late_afternoon"]:
    d = s[s.period == per]
    t = pf.fepois(f"volume ~ hot + hot:bare + {CTRL} | fe", data=d, vcov=VC).tidy()
    add(f"V3 window {per}", "hot", t)
    add(f"V3 window {per}", "hot:bare", t)

# ---- lingering ---------------------------------------------------------------------------------
p = p[p.zero_session == 0].copy()  # lingering uses recorded pedestrians only
p["logdur"] = np.log(p.duration_s)
VCL = {"CRV1": "date"}
for lab, term in [("bare", "hot:bare"), ("canopy per 10 pts", "hot:can10"), ("GVI per 10 pts", "hot:gvi10")]:
    t = pf.feols(f"logdur ~ hot + {term} + {CTRL} | fe", data=p, vcov=VCL).tidy()
    add(f"L1 lingering log(duration) x {lab}", "hot", t, "time ratio")
    add(f"L1 lingering log(duration) x {lab}", term, t, "time ratio")
t = pf.feols(f"logdur ~ hot + hot:bare + {CTRL} | fe", data=p[p.departure_status == 1], vcov=VCL).tidy()
add("L1 completed stays only (uncensored)", "hot:bare", t, "time ratio")
for per in ["morning", "noon", "late_afternoon"]:
    t = pf.feols(f"logdur ~ hot + hot:bare + {CTRL} | fe", data=p[p.period == per], vcov=VCL).tidy()
    add(f"L1 lingering, window {per}", "hot", t, "time ratio")
    add(f"L1 lingering, window {per}", "hot:bare", t, "time ratio")
# ---- 5D controls as in Xia et al. (2026, Cities): FAR, functional mix, H/W, footpath width, seating, outdoor dining,
# crossing, POI density, bus stop -- each interacted with hot (segment FE already absorb their main effects)
FIVE_D = ["FAR", "functional_mix", "HW_ratio", "footpath_m", "seating", "outdoor_dining", "crossing", "POI_per100m", "bus_stop"]
for v in FIVE_D:
    s[f"z_{v}"] = (s[v] - s[v].mean()) / s[v].std()
    p[f"z_{v}"] = (p[v] - p[v].mean()) / p[v].std()
Z5 = " + ".join(f"hot:z_{v}" for v in FIVE_D)
for lab, term in [("bare", "hot:bare"), ("canopy per 10 pts", "hot:can10")]:
    t = pf.fepois(f"volume ~ hot + {term} + {Z5} + {CTRL} | fe", data=s, vcov=VC).tidy()
    add(f"V2 + hot x 5D (Xia et al. 2026): x {lab}", term, t)
    t = pf.fepois(f"volume ~ hot + {term} + {Z5} + {CTRL} | fe", data=s[s.season == "summer"], vcov=VC).tidy()
    add(f"V2 summer + hot x 5D: x {lab}", term, t)
pd.DataFrame(rows).to_csv(f"{OUT}/adelaide_heat_models.csv", index=False)

# descriptive: mean volume and median duration, hot vs other days in summer, by bare
sm = s[s.season == "summer"].groupby(["bare", "hot"]).volume.mean().unstack().round(1)
lm = p[p.season == "summer"].groupby(["bare", "hot"]).duration_s.median().unstack().round(1)
print("summer mean session volume (rows bare 0/1, cols hot 0/1):\n", sm.to_string(), flush=True)
print("summer median lingering seconds:\n", lm.to_string(), flush=True)
sm.to_csv(f"{OUT}/summer_volume_descriptive.csv"); lm.to_csv(f"{OUT}/summer_lingering_descriptive.csv")
print("saved", flush=True)
