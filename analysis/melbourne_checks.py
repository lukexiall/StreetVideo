"""Extra checks before submission (Melbourne only).

Usage: python3 analysis/melbourne_checks.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <out_dir>

C1 Threshold: bare-vs-rest at cut-points 5/10/15/20% canopy, and a piecewise (hinge) model with a
   knot at each of those values; report the slope below and above the knot.
C2 Displacement: (a) hot days vs matched days for daytime (08-18), evening (19-22) and whole-day totals;
   (b) all-sensor network total per hour (do losses on one street reappear on others?).
C3 Placebo: among ordinary hours, does "tomorrow at this hour is extreme heat" predict counts today?
C4 Temperature check: Open-Meteo hourly temperature vs City of Melbourne street microclimate sensors.
C5 Heterogeneity: weekday vs weekend; morning / midday / afternoon; commercial vs other sensors.
"""
import glob
import os
import sys

import holidays
import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
VC = {"CRV1": "sensor+date_id"}
CTRL = cl.CTRL
res = []


def pct(x):
    return 100 * (np.exp(x) - 1)


def log(check, label, est, se, p, note=""):
    res.append({"check": check, "label": label, "pct_or_points": pct(est) if note != "slope" else 100 * est,
                "ci_low": pct(est - 1.96 * se) if note != "slope" else 100 * (est - 1.96 * se),
                "ci_high": pct(est + 1.96 * se) if note != "slope" else 100 * (est + 1.96 * se), "p": p, "note": note})
    r = res[-1]
    print(f"{check} {label:<58} {r['pct_or_points']:7.2f} [{r['ci_low']:6.2f}, {r['ci_high']:6.2f}] p={p:.4f}", flush=True)


def matched(d, flag="heat"):
    mix = d.groupby("stratum")[flag].agg(["min", "max"])
    return d[d.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]


raw, w, st = cl.melbourne(RAW, INV)
c, p90 = cl.prepare(raw, w, st)
inv = pd.read_csv(INV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
c = c.dropna(subset=["canopy"])
m = matched(c)

# ---- C1 threshold -------------------------------------------------------------------------
for k in (5, 10, 15, 20):
    d = m.assign(bare=(m.canopy < k).astype(int))
    t = pf.fepois(f"count ~ heat + heat:bare + heat:log_seats + heat:bld_10 + {CTRL} | stratum", data=d, vcov=VC).tidy()
    r = t.loc["heat:bare"]
    log("C1", f"bare (<{k}%) vs rest: extra change in heat", r.Estimate, r["Std. Error"], r["Pr(>|t|)"],
        f"{(fpc.fp_sameside_segment_2021.reindex(c.sensor.unique()) < k).sum()} bare sensors")
for k in (5, 10, 15, 20):
    d = m.assign(below=np.minimum(m.canopy, k) / 10, above=np.maximum(m.canopy - k, 0) / 10)
    t = pf.fepois(f"count ~ heat + heat:below + heat:above + heat:log_seats + heat:bld_10 + {CTRL} | stratum",
                  data=d, vcov=VC).tidy()
    for term, nm in [("heat:below", f"hinge {k}%: slope below knot (per 10 pts)"), ("heat:above", f"hinge {k}%: slope above knot (per 10 pts)")]:
        r = t.loc[term]
        log("C1", nm, r.Estimate, r["Std. Error"], r["Pr(>|t|)"], "slope")

# ---- C2 displacement: daily totals ----------------------------------------------------------
old = raw.copy()
old = old[old.dt.dt.month.isin(cl.WARM) & ~old.dt.between(*cl.COVID)]
hol = holidays.Australia(subdiv="VIC", years=range(2009, 2027))
old["date"] = old.dt.dt.normalize()
old = old[~old.date.dt.date.isin(hol)]
old["h"] = old.dt.dt.hour
day = old.assign(win=np.select([old.h.between(8, 18), old.h.between(19, 22)], ["day", "evening"], "other"))
day = day[day.win != "other"].groupby(["sensor", "date", "win"])["count"].sum().unstack()
day = day.dropna()
day = day[day.day > 0]
day["whole"] = day.day + day.evening
ww = w.drop_duplicates("time").assign(dt=lambda x: pd.to_datetime(x.time))
ww["date"], ww["h"] = ww.dt.dt.normalize(), ww.dt.dt.hour
ww = ww.join(p90.rename("p90"), on="h")
ww["hot_hour"] = (ww.temperature_2m > ww.p90) & ww.h.between(12, 17)
dd = ww.groupby("date").agg(hot_hours=("hot_hour", "sum"), rain=("precipitation", "sum"),
                            wind=("wind_speed_10m", "mean"), rh=("relative_humidity_2m", "mean"))
dd["hot_day"] = (dd.hot_hours >= 3).astype(int)
day = day.reset_index().merge(dd, left_on="date", right_index=True)
day["stratum"] = day.sensor.astype(str) + "_" + day.date.dt.strftime("%Y%m") + "_" + day.date.dt.weekday.astype(str)
day["date_id"] = day.date.dt.strftime("%Y%m%d")
day = day[day.sensor.isin(c.sensor.unique())]
mix = day.groupby("stratum").hot_day.agg(["min", "max"])
day = day[day.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
for col, lab in [("day", "hot day: daytime total 08-18"), ("evening", "hot day: evening total 19-22"),
                 ("whole", "hot day: whole day 08-22")]:
    t = pf.fepois(f"{col} ~ hot_day + rain + wind + rh | stratum", data=day, vcov=VC).tidy().loc["hot_day"]
    log("C2", lab, t.Estimate, t["Std. Error"], t["Pr(>|t|)"], f"{day.sensor.nunique()} sensors")

# network total per hour across sensors that are present in that hour (balanced: sensors with full coverage)
yrs = c.groupby("sensor").dt.agg(lambda s: s.dt.year.nunique())
net = c.groupby(["dt"]).agg(count=("count", "sum"), n=("sensor", "nunique")).reset_index()
net = net.merge(c.drop_duplicates("dt")[["dt", "heat", "precipitation", "wind_speed_10m", "relative_humidity_2m", "date_id"]], on="dt")
net["stratum"] = net.dt.dt.strftime("%Y%m") + "_" + net.dt.dt.weekday.astype(str) + "_" + net.dt.dt.hour.astype(str)
net["log_n"] = np.log(net.n)
mix = net.groupby("stratum").heat.agg(["min", "max"])
net = net[net.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
t = pf.fepois(f"count ~ heat + log_n + {CTRL} | stratum", data=net, vcov={"CRV1": "date_id"}).tidy().loc["heat"]
log("C2", "network: total of all sensors, extreme-heat hour", t.Estimate, t["Std. Error"], t["Pr(>|t|)"], "controls for number of sensors")

# ---- C3 placebo: tomorrow's heat ---------------------------------------------------------------
lead = ww.set_index("dt")
lead_heat = ((lead.temperature_2m > lead.p90) & lead.index.month.isin(cl.WARM)).astype(int)
c["heat_tomorrow"] = (c.dt + pd.Timedelta(hours=24)).map(lead_heat).fillna(0).astype(int)
pl = c[c.heat == 0]
pl = matched(pl, "heat_tomorrow")
t = pf.fepois(f"count ~ heat_tomorrow + {CTRL} | stratum", data=pl, vcov=VC).tidy().loc["heat_tomorrow"]
log("C3", "placebo: ordinary hour, tomorrow is extreme heat", t.Estimate, t["Std. Error"], t["Pr(>|t|)"])

# ---- C4 temperature check -------------------------------------------------------------------
mc = pd.read_csv(f"{RAW}/microclimate_sensors_data.csv", usecols=["device_id", "received_at", "sensorlocation", "airtemperature"])
mc = mc[~mc.sensorlocation.astype(str).str.contains("rooftop", case=False)]
mc["dt"] = pd.to_datetime(mc.received_at, utc=True).dt.tz_convert("Australia/Melbourne").dt.tz_localize(None).dt.floor("h")
mh = mc.groupby("dt").airtemperature.mean().rename("street_temp")
cmp_ = ww.set_index("dt")[["temperature_2m", "p90"]].join(mh, how="inner").dropna()
cmp_ = cmp_[cmp_.index.month.isin(cl.WARM) & cmp_.index.hour.isin(range(8, 19))]
r = cmp_.temperature_2m.corr(cmp_.street_temp)
rmse = np.sqrt(((cmp_.temperature_2m - cmp_.street_temp) ** 2).mean())
bias = (cmp_.street_temp - cmp_.temperature_2m).mean()
agree = ((cmp_.temperature_2m > cmp_.p90) == (cmp_.street_temp > cmp_.p90 + bias)).mean()
c4 = {"hours_compared": len(cmp_), "first": str(cmp_.index.min()), "last": str(cmp_.index.max()),
      "street_sensors": int(mc.device_id.nunique()), "correlation": round(r, 3), "rmse_degC": round(rmse, 2),
      "mean_street_minus_openmeteo_degC": round(bias, 2), "extreme_heat_class_agreement": round(agree, 3)}
pd.Series(c4).to_csv(f"{OUT}/C4_temperature_check.csv", header=["value"])
print("C4", c4, flush=True)

# ---- C5 heterogeneity -----------------------------------------------------------------------
m2 = m.copy()
m2["weekend"] = (m2.dt.dt.weekday >= 5).astype(int)
m2["tod"] = np.select([m2.hour <= 11, m2.hour <= 15], ["morning 08-11", "midday 12-15"], "afternoon 16-18")
m2["commercial"] = np.where(m2.sensor.map(inv.cafe_seats_50m) > 0, "commercial", "other")
for var, levels in [("weekend", [0, 1]), ("tod", ["morning 08-11", "midday 12-15", "afternoon 16-18"]),
                    ("commercial", ["commercial", "other"])]:
    for lv in levels:
        d = m2[m2[var] == lv]
        dm = matched(d)
        t = pf.fepois(f"count ~ heat + {CTRL} | stratum", data=dm, vcov=VC).tidy().loc["heat"]
        nm = {0: "weekday", 1: "weekend"}.get(lv, lv) if var == "weekend" else lv
        log("C5", f"extreme heat effect: {nm}", t.Estimate, t["Std. Error"], t["Pr(>|t|)"])

pd.DataFrame(res).to_csv(f"{OUT}/checks_summary.csv", index=False)
print("saved", OUT)

# ---- C3b placebo controlling for today's temperature (heatwave days cluster) ------------------
pl = pl.assign(t_band=pd.cut(pl.temperature_2m, [-50, 20, 25, 28, 31, 60], labels=["lt20", "20_25", "25_28", "28_31", "ge31"]).astype(str))
t = pf.fepois(f"count ~ heat_tomorrow + i(t_band, ref='lt20') + {CTRL} | stratum", data=pl, vcov=VC).tidy().loc["heat_tomorrow"]
log("C3", "placebo, controlling for today's temperature band", t.Estimate, t["Std. Error"], t["Pr(>|t|)"])
pd.DataFrame(res).to_csv(f"{OUT}/checks_summary.csv", index=False)
