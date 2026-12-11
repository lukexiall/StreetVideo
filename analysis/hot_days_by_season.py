"""Hottest 10% of days: daily pedestrian counts on hot days, by warm season.

Usage: python3 analysis/hot_days_by_season.py <analysis_panel_csv_gz> <weather_hourly_csv_gz> <out_dir>

Hot day = warm-season day (November-March) whose daily maximum temperature (all 24 hours, local time) is in the top
10% of all warm-season days from November 2009 to March 2026. Outcome = daily total count at a sensor over
08:00-18:59 (sensor-days with all 11 hours in the analysis panel). Model (Poisson, PPML):
  count ~ hot + daily weather | sensor x year-month x weekday, errors clustered by sensor and date.
Daily weather: total precipitation, mean wind speed and mean relative humidity over 08:00-18:59.
Variants: separate hot-day effect for each warm season; linear trend per decade (season - 2015); three periods
(2009-2014, 2015-2019 reference, 2022-2026). Run on the 25 sensors counted in all three periods and on all sensors.
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf
from scipy import stats

PANEL, WEATHER, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)

# --- hot days from the full hourly weather record
w = pd.read_csv(WEATHER, parse_dates=["time"])
w["date"] = w.time.dt.normalize()
dmax = w.groupby("date").temperature_2m.max().rename("tmax").reset_index()
m_ = dmax.date.dt.month
dmax = dmax[m_.isin([11, 12, 1, 2, 3])]
dmax = dmax[(dmax.date >= "2009-11-01") & (dmax.date <= "2026-03-31")]
THR = dmax.tmax.quantile(0.90)
print(f"hot-day threshold (P90 of warm-season daily max, Nov 2009 - Mar 2026): {THR:.1f} degC; "
      f"{(dmax.tmax > THR).sum()} of {len(dmax)} days")

# --- daily sensor totals
p = pd.read_csv(PANEL, parse_dates=["dt"])
p["date"] = p.dt.dt.normalize()
g = p.groupby(["sensor", "date"])
d = g.agg(count=("count", "sum"), n=("count", "size"), precipitation=("precipitation", "sum"),
          wind=("wind_speed_10m", "mean"), rh=("relative_humidity_2m", "mean")).reset_index()
d = d[d.n == 11].merge(dmax, on="date", how="inner")
d["hot"] = (d.tmax > THR).astype(int)
d["season"] = np.where(d.date.dt.month >= 11, d.date.dt.year, d.date.dt.year - 1)
d = d[d.season <= 2025]
d["yr"] = (d.season - 2015) / 10.0
d["date_id"] = d.date.dt.strftime("%Y%m%d").astype(int)
d["stratum"] = (d.sensor.astype(str) + "_" + d.date.dt.strftime("%Y-%m") + "_" + d.date.dt.dayofweek.astype(str))
PER = {"early": (2009, 2014), "mid": (2015, 2019), "late": (2022, 2026)}  # calendar years, as in the main text
d["period"] = "none"
for k, (a, b) in PER.items():
    d.loc[d.date.dt.year.between(a, b), "period"] = k
bal = set.intersection(*[set(d[d.period == k].sensor) for k in PER])
CTRL = "precipitation + wind + rh"


def matched(x):
    k = x.groupby("stratum").hot.nunique()
    return x[x.stratum.isin(k[k > 1].index)].copy()


def fit(f, x):
    return pf.fepois(f, data=x, vcov={"CRV1": "sensor+date_id"})


summ, seas = [], []
for label, x in [("25 common sensors", d[d.sensor.isin(bal)]), ("all sensors", d)]:
    x = matched(x)
    # overall
    t = fit(f"count ~ hot + {CTRL} | stratum", x).tidy().loc["hot"]
    summ.append({"sample": label, "term": "hot day, all seasons", "est_logpts": 100 * t["Estimate"],
                 "pct": 100 * (np.exp(t["Estimate"]) - 1), "lo": 100 * t["2.5%"], "hi": 100 * t["97.5%"],
                 "p": t["Pr(>|t|)"], "sensors": x.sensor.nunique(), "sensor_days": len(x),
                 "hot_days": x.loc[x.hot == 1, "date"].nunique()})
    # linear trend
    t = fit(f"count ~ hot + hot:yr + {CTRL} | stratum", x).tidy().loc["hot:yr"]
    summ.append({"sample": label, "term": "hot day x decade (linear trend)", "est_logpts": 100 * t["Estimate"],
                 "lo": 100 * t["2.5%"], "hi": 100 * t["97.5%"], "p": t["Pr(>|t|)"]})
    # three periods
    y = x[x.period != "none"].copy()
    for k in ["early", "late"]:
        y[k] = (y.period == k).astype(int)
    m = fit(f"count ~ hot + hot:early + hot:late + {CTRL} | stratum", y)
    cf = m.coef(); V = pd.DataFrame(m._vcov, index=cf.index, columns=cf.index); t = m.tidy()
    for k in ["early", "mid", "late"]:
        names = ["hot"] + ([f"hot:{k}"] if k != "mid" else [])
        est = cf[names].sum()
        summ.append({"sample": label, "term": f"hot day, {dict(early='2009-2014', mid='2015-2019', late='2022-2026')[k]}",
                     "est_logpts": 100 * est, "pct": 100 * (np.exp(est) - 1),
                     "hot_days": y.loc[(y.hot == 1) & (y.period == k), "date"].nunique()})
    for k in ["early", "late"]:
        r = t.loc[f"hot:{k}"]
        summ.append({"sample": label, "term": f"change vs 2015-2019: {k}", "est_logpts": 100 * r["Estimate"],
                     "lo": 100 * r["2.5%"], "hi": 100 * r["97.5%"], "p": r["Pr(>|t|)"]})
    b = cf[["hot:early", "hot:late"]].values
    W = float(b @ np.linalg.inv(V.loc[["hot:early", "hot:late"], ["hot:early", "hot:late"]].values) @ b)
    summ.append({"sample": label, "term": "three periods equal (Wald chi2, df 2)", "est_logpts": W,
                 "p": stats.chi2.sf(W, 2)})
    # by season
    ss = sorted(x.season.unique())
    have = [s for s in ss if x.loc[(x.season == s), "hot"].sum() > 0]
    for s in have:
        x[f"h{s}"] = ((x.hot == 1) & (x.season == s)).astype(int)
    t = fit("count ~ " + " + ".join(f"h{s}" for s in have) + f" + {CTRL} | stratum", x).tidy()
    for s in have:
        r = t.loc[f"h{s}"]
        hd = x.loc[(x.hot == 1) & (x.season == s)]
        seas.append({"sample": label, "season": f"{s}/{str(s + 1)[2:]}", "hot_days": hd.date.nunique(),
                     "mean_tmax_hot_days": hd.drop_duplicates("date").tmax.mean(),
                     "pct": 100 * (np.exp(r["Estimate"]) - 1), "lo": 100 * (np.exp(r["2.5%"]) - 1),
                     "hi": 100 * (np.exp(r["97.5%"]) - 1), "p": r["Pr(>|t|)"]})

summ = pd.DataFrame(summ); seas = pd.DataFrame(seas)
summ.to_csv(f"{OUT}/hot_days_summary.csv", index=False)
seas.to_csv(f"{OUT}/hot_days_by_season.csv", index=False)
pd.set_option("display.width", 200)
print(summ.round(3).to_string())
print(seas.round(1).to_string())
