"""Same heat model in Melbourne, Sydney and Brisbane.

Usage: python3 analysis/model_cities.py <melbourne_raw_dir> <melbourne_inventory_csv> <city_data_dir> <out_dir>

Identical design in every city:
- warm season (Nov-Mar), 08:00-18:59 local time; excludes 2020-03-01..2021-12-31 (COVID),
  state public holidays, sensor-days with a zero daytime total, and estimated/masked values.
- extreme-heat hour = temperature above that city's own warm-season 90th percentile for the
  same hour of day (Open-Meteo, 2009-2026).
- Poisson model with one fixed effect per sensor x year-month x weekday x hour stratum,
  controls for precipitation, wind speed and relative humidity.
- standard errors clustered by date (Sydney has only 4 sensors, so sensor clusters are not usable;
  the same choice is applied to all cities for comparability).
Also estimates the heat effect by hour of day and by temperature band.
"""
import glob
import re
import os
import sys

import holidays
import numpy as np
import pandas as pd
import pyfixest as pf

MEL_RAW, MEL_INV, CITY, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
WARM = [11, 12, 1, 2, 3]
COVID = (pd.Timestamp("2020-03-01"), pd.Timestamp("2021-12-31 23:00"))


def melbourne():
    old = pd.read_csv(glob.glob(f"{MEL_RAW}/pedestrian_counts_2009_2022/*.csv")[0],
                      usecols=["Year", "Month", "Mdate", "Time", "Sensor_ID", "Hourly_Counts"])
    old["dt"] = pd.to_datetime(old.Year.astype(str) + "-" + old.Month + "-" + old.Mdate.astype(str),
                               format="%Y-%B-%d") + pd.to_timedelta(old.Time, unit="h")
    old = old.rename(columns={"Sensor_ID": "sensor", "Hourly_Counts": "count"})
    new = pd.read_csv(f"{MEL_RAW}/pedestrian_counts_latest.csv",
                      usecols=["location_id", "sensing_date", "hourday", "pedestriancount"])
    new["dt"] = pd.to_datetime(new.sensing_date) + pd.to_timedelta(new.hourday, unit="h")
    new = new.rename(columns={"location_id": "sensor", "pedestriancount": "count"})
    c = pd.concat([old[["sensor", "dt", "count"]], new[["sensor", "dt", "count"]]]).drop_duplicates(["sensor", "dt"])
    inv = pd.read_csv(MEL_INV)
    c = c[c.sensor.isin(inv[inv.location_type == "Outdoor"].location_id)]
    w = pd.read_csv(f"{MEL_RAW}/weather_hourly.csv").merge(
        pd.read_csv(f"{MEL_RAW}/weather_hourly_controls.csv"), on="time")
    return c, w, "VIC"


def sydney():
    s = pd.read_csv(f"{CITY}/sydney/hourly_counts.csv")
    s["dt"] = pd.to_datetime(s.Date, unit="ms")       # stored as local clock time
    c = s.rename(columns={"Location_code": "sensor", "TotalCount": "count"})[["sensor", "dt", "count"]]
    # Park Street (A004) under-counted by about half, 3 Jul - 11 Nov 2022 (City of Sydney note)
    bad = (c.sensor == "A004") & c.dt.between("2022-07-03", "2022-11-11 23:00")
    c = c[~bad]
    return c, pd.read_csv(f"{CITY}/sydney/weather_hourly.csv"), "NSW"


def brisbane():
    b = pd.read_csv(f"{CITY}/brisbane/pedestrian_movement_counts.csv", sep=None, engine="python")
    b.columns = [x.lstrip("﻿") for x in b.columns]
    b = b[(b.is_computed == 0) & b.prefix.isna()]     # drop estimated and masked (<25) values
    b["dt"] = pd.to_datetime(b.date) + pd.to_timedelta(b.time_bucket_hours.str[:2].astype(int), unit="h")
    c = b.rename(columns={"sensor_location_guid": "sensor"})[["sensor", "dt", "count"]]
    return c, pd.read_csv(f"{CITY}/brisbane/weather_hourly.csv"), "QLD"


def prepare(c, w, state):
    c = c.dropna(subset=["count"]).copy()
    c = c[c.dt.dt.month.isin(WARM) & c.dt.dt.hour.between(8, 18) & ~c.dt.between(*COVID)]
    hol = holidays.Australia(subdiv=state, years=range(2009, 2027))
    c["date"] = c.dt.dt.normalize()
    c = c[~c.date.dt.date.isin(hol)]
    c = c[c.groupby(["sensor", "date"])["count"].transform("sum") > 0]
    w = w.drop_duplicates("time").copy()
    w["dt"] = pd.to_datetime(w.time)
    w["hour"] = w.dt.dt.hour
    p90 = w[w.dt.dt.month.isin(WARM)].groupby("hour").temperature_2m.quantile(0.9).rename("p90")
    w = w.join(p90, on="hour")
    w["heat"] = (w.temperature_2m > w.p90).astype(int)
    c = c.merge(w[["dt", "hour", "temperature_2m", "p90", "heat", "precipitation", "wind_speed_10m",
                   "relative_humidity_2m"]], on="dt")
    c["stratum"] = (c.sensor.astype(str) + "_" + c.dt.dt.strftime("%Y%m") + "_" +
                    c.dt.dt.weekday.astype(str) + "_" + c.hour.astype(str))
    c["date_id"] = c.date.dt.strftime("%Y%m%d")
    return c, p90


CTRL = "precipitation + wind_speed_10m + relative_humidity_2m"
results, bands, hours, info = [], [], [], []
for city, loader in [("Melbourne", melbourne), ("Sydney", sydney), ("Brisbane", brisbane)]:
    raw, w, state = loader()
    c, p90 = prepare(raw, w, state)
    mix = c.groupby("stratum").heat.agg(["min", "max"])
    m_s = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
    info.append({"city": city, "sensors": m_s.sensor.nunique(), "first": c.dt.min().date(), "last": c.dt.max().date(),
                 "sensor_hours": len(m_s), "heat_hours": int(m_s.heat.sum()), "heat_days": m_s[m_s.heat == 1].date.nunique(),
                 "p90_15h_degC": round(p90.loc[15], 1)})
    print(info[-1], flush=True)
    m = pf.fepois(f"count ~ heat + {CTRL} | stratum", data=m_s, vcov={"CRV1": "date_id"})
    t = m.tidy().loc["heat"]
    results.append({"city": city, "est": t.Estimate, "se": t["Std. Error"], "p": t["Pr(>|t|)"]})

    # by hour of day (heat x hour), same sample
    m_s = m_s.assign(hcat=m_s.hour.astype(str).str.zfill(2))
    mh = pf.fepois(f"count ~ heat:C(hcat) + {CTRL} | stratum", data=m_s, vcov={"CRV1": "date_id"}).tidy()
    for term, r in mh.iterrows():
        if term.startswith("heat:"):
            lvl = re.search(r"\[(?:T\.)?([^\]]+)\]", term).group(1)
            hours.append({"city": city, "hour": int(lvl), "est": r.Estimate, "se": r["Std. Error"]})

    # by temperature band (all hours; reference = below 25 degC)
    cb = c.copy()
    cb["band"] = pd.cut(cb.temperature_2m, [-50, 25, 30, 35, 60], labels=["lt25", "25_30", "30_35", "ge35"]).astype(str)
    mix2 = cb.groupby("stratum").band.nunique()
    cb = cb[cb.stratum.isin(mix2[mix2 > 1].index)]
    mb = pf.fepois(f"count ~ i(band, ref='lt25') + {CTRL} | stratum", data=cb, vcov={"CRV1": "date_id"}).tidy()
    for term, r in mb.iterrows():
        if "band" in term:
            lvl = re.search(r"(?:::|\[(?:T\.)?)([^\]]+)\]?$", term).group(1).rstrip("]")
            bands.append({"city": city, "band": lvl, "est": r.Estimate, "se": r["Std. Error"],
                          "hours_in_band": int((cb.band == lvl).sum())})

res = pd.DataFrame(results)
res["pct"] = 100 * (np.exp(res.est) - 1)
res["lo"] = 100 * (np.exp(res.est - 1.96 * res.se) - 1)
res["hi"] = 100 * (np.exp(res.est + 1.96 * res.se) - 1)
res = res.merge(pd.DataFrame(info), on="city")
res.to_csv(f"{OUT}/heat_by_city.csv", index=False)
pd.DataFrame(hours).to_csv(f"{OUT}/heat_by_city_hour.csv", index=False)
pd.DataFrame(bands).to_csv(f"{OUT}/temperature_bands_by_city.csv", index=False)
print(res.round(3).to_string(index=False))
print(pd.DataFrame(bands).assign(pct=lambda d: 100 * (np.exp(d.est) - 1)).round(2).to_string(index=False))
