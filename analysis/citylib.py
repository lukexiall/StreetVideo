"""Shared loaders and preparation for the multi-city heat x pedestrian analyses.

Design (identical in every city):
- warm season (Nov-Mar), 08:00-18:59 local time; excludes 2020-03-01..2021-12-31 (COVID),
  state public holidays, sensor-days with a zero daytime total, and estimated/masked values.
- extreme-heat hour = temperature above that city's own warm-season 90th percentile for the
  same hour of day (Open-Meteo, 2009-2026).
- strata = sensor x year-month x weekday x hour.
"""
import glob

import holidays
import numpy as np
import pandas as pd
import pyfixest as pf

WARM = [11, 12, 1, 2, 3]
COVID = (pd.Timestamp("2020-03-01"), pd.Timestamp("2021-12-31 23:00"))
CTRL = "precipitation + wind_speed_10m + relative_humidity_2m"
BANDS = [-50, 25, 30, 35, 60]
BAND_LABELS = ["lt25", "25_30", "30_35", "ge35"]


def melbourne(mel_raw, mel_inv):
    old = pd.read_csv(glob.glob(f"{mel_raw}/pedestrian_counts_2009_2022/*.csv")[0],
                      usecols=["Year", "Month", "Mdate", "Time", "Sensor_ID", "Hourly_Counts"])
    old["dt"] = pd.to_datetime(old.Year.astype(str) + "-" + old.Month + "-" + old.Mdate.astype(str),
                               format="%Y-%B-%d") + pd.to_timedelta(old.Time, unit="h")
    old = old.rename(columns={"Sensor_ID": "sensor", "Hourly_Counts": "count"})
    new = pd.read_csv(f"{mel_raw}/pedestrian_counts_latest.csv",
                      usecols=["location_id", "sensing_date", "hourday", "pedestriancount"])
    new["dt"] = pd.to_datetime(new.sensing_date) + pd.to_timedelta(new.hourday, unit="h")
    new = new.rename(columns={"location_id": "sensor", "pedestriancount": "count"})
    # 1 Nov 2022 - 31 Dec 2024, released by the City of Melbourne in Dec 2026 to fill the gap between the two files
    # (attachment of the counts-per-hour dataset; identical to the latest file where the two overlap)
    gap_files = glob.glob(f"{mel_raw}/pedestrian_counts_2022_2024/*.csv")
    parts = [old[["sensor", "dt", "count"]]]
    if gap_files:
        gap = pd.read_csv(gap_files[0])
        gap.columns = [x.strip().lstrip("\ufeff") for x in gap.columns]
        gap["dt"] = pd.to_datetime(gap.Sensing_Date) + pd.to_timedelta(gap.HourDay, unit="h")
        gap = gap.rename(columns={"Location_ID": "sensor", "PedestrianCount": "count"})
        parts.append(gap[["sensor", "dt", "count"]])
    parts.append(new[["sensor", "dt", "count"]])
    c = pd.concat(parts).drop_duplicates(["sensor", "dt"])
    inv = pd.read_csv(mel_inv)
    c = c[c.sensor.isin(inv[inv.location_type == "Outdoor"].location_id)]
    w = pd.read_csv(f"{mel_raw}/weather_hourly.csv").merge(
        pd.read_csv(f"{mel_raw}/weather_hourly_controls.csv"), on="time")
    return c, w, "VIC"


def sydney(city_dir):
    s = pd.read_csv(f"{city_dir}/sydney/hourly_counts.csv")
    s["dt"] = pd.to_datetime(s.Date, unit="ms")       # stored as local clock time
    c = s.rename(columns={"Location_code": "sensor", "TotalCount": "count"})[["sensor", "dt", "count"]]
    # Park Street (A004) under-counted by about half, 3 Jul - 11 Nov 2022 (City of Sydney note)
    bad = (c.sensor == "A004") & c.dt.between("2022-07-03", "2022-11-11 23:00")
    return c[~bad], pd.read_csv(f"{city_dir}/sydney/weather_hourly.csv"), "NSW"


def brisbane(city_dir, with_names=False):
    b = pd.read_csv(f"{city_dir}/brisbane/pedestrian_movement_counts.csv", sep=None, engine="python")
    b.columns = [x.lstrip("﻿") for x in b.columns]
    b = b[(b.is_computed == 0) & b.prefix.isna()]     # drop estimated and masked (<25) values
    b["dt"] = pd.to_datetime(b.date) + pd.to_timedelta(b.time_bucket_hours.str[:2].astype(int), unit="h")
    c = b.rename(columns={"sensor_location_guid": "sensor"})
    cols = ["sensor", "dt", "count"] + (["location", "sensor_location"] if with_names else [])
    return c[cols], pd.read_csv(f"{city_dir}/brisbane/weather_hourly.csv"), "QLD"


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
    c["band"] = pd.cut(c.temperature_2m, BANDS, labels=BAND_LABELS).astype(str)
    return c, p90


def band_effects(c, label):
    """Poisson FE: change in counts by temperature band vs < 25 degC, within strata."""
    k = c.groupby("stratum").band.nunique()
    cb = c[c.stratum.isin(k[k > 1].index)]
    present = [b for b in BAND_LABELS[1:] if (cb.band == b).any()]
    t = pf.fepois(f"count ~ i(band, ref='lt25') + {CTRL} | stratum", data=cb, vcov={"CRV1": "date_id"}).tidy()
    rows = []
    for term, r in t.iterrows():
        lvl = next((b for b in present if b in term), None)
        if lvl:
            rows.append({"group": label, "band": lvl, "est": r.Estimate, "se": r["Std. Error"],
                         "hours_in_band": int((cb.band == lvl).sum()), "sensors": cb.sensor.nunique(),
                         "days_in_band": cb[cb.band == lvl].date.nunique()})
    d = pd.DataFrame(rows)
    d["pct"] = 100 * (np.exp(d.est) - 1)
    d["lo"] = 100 * (np.exp(d.est - 1.96 * d.se) - 1)
    d["hi"] = 100 * (np.exp(d.est + 1.96 * d.se) - 1)
    return d
