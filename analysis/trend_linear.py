"""Linear trend across warm seasons in the temperature-band effects (same design as the pooled trend model).

Usage: python3 analysis/trend_linear.py <melbourne_raw_dir> <inventory_csv> <out_dir>

Model: count ~ band + band x (season - 2015) / 10 + weather | stratum, errors clustered by sensor and date.
season = warm-season start year (November-March; January-March belong to the season that began the previous
November). The band x year term is the change per decade in each band effect (log-points). Run on the 25 sensors
counted in all three periods (main) and on all sensors. Also writes a separate >= 35 degC estimate for each warm
season (band x season terms), for description only.
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
PER = {"early": ("2009-01-01", "2014-12-31 23:00"), "mid": ("2015-01-01", "2019-12-31 23:00"),
       "late": ("2022-01-01", "2026-12-31 23:00")}
BANDS = ["25_30", "30_35", "ge35"]

c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c["period"] = np.select([c.dt.between(*v) for v in PER.values()], list(PER), "none")
c = c[c.period != "none"].copy()
c["season"] = np.where(c.dt.dt.month >= 11, c.dt.dt.year, c.dt.dt.year - 1)
c["yr"] = (c.season - 2015) / 10.0
for b in BANDS:
    c[f"b{b}"] = (c.band == b).astype(int)
bal = set.intersection(*[set(c[c.period == p].sensor) for p in PER])


def keep_matched(d):
    k = d.groupby("stratum").band.nunique()
    return d[d.stratum.isin(k[k > 1].index)].copy()


rows = []
for label, d in [("25 common sensors", c[c.sensor.isin(bal)]), ("all sensors", c)]:
    d = keep_matched(d)
    BT = " + ".join(f"b{b} + b{b}:yr" for b in BANDS)
    m = pf.fepois(f"count ~ {BT} + {cl.CTRL} | stratum", data=d, vcov={"CRV1": "sensor+date_id"})
    t = m.tidy()
    for b in BANDS:
        r = t.loc[f"b{b}:yr"]
        rows.append({"sample": label, "band": b, "sensors": d.sensor.nunique(),
                     "seasons": f"{d.season.min()}/{d.season.min() + 1}-{d.season.max()}/{d.season.max() + 1}",
                     "level_2015_logpts": 100 * t.loc[f"b{b}", "Estimate"],
                     "change_per_decade_logpts": 100 * r["Estimate"], "se": 100 * r["Std. Error"],
                     "lo": 100 * r["2.5%"], "hi": 100 * r["97.5%"], "p": r["Pr(>|t|)"]})
res = pd.DataFrame(rows)
res.to_csv(f"{OUT}/trend_linear.csv", index=False)
print(res.round(3).to_string())

# separate >= 35 degC estimate per warm season (25 common sensors), description only
d = keep_matched(c[c.sensor.isin(bal)])
seasons = sorted(d.season.unique())
for s in seasons:
    d[f"g{s}"] = ((d.band == "ge35") & (d.season == s)).astype(int)
have = [s for s in seasons if d.loc[d.season == s, "bge35"].sum() > 0]
GT = " + ".join(f"g{s}" for s in have)
m = pf.fepois(f"count ~ b25_30 + b30_35 + {GT} + {cl.CTRL} | stratum", data=d, vcov={"CRV1": "sensor+date_id"})
t = m.tidy()
out = []
for s in have:
    x = d[(d.season == s) & (d.bge35 == 1)]
    r = t.loc[f"g{s}"]
    out.append({"season": f"{s}/{str(s + 1)[2:]}", "hot_days": x.date.nunique(), "hot_hours": x.dt.nunique(),
                "pct": 100 * (np.exp(r["Estimate"]) - 1), "lo": 100 * (np.exp(r["2.5%"]) - 1),
                "hi": 100 * (np.exp(r["97.5%"]) - 1)})
out = pd.DataFrame(out)
out.to_csv(f"{OUT}/trend_by_season_ge35.csv", index=False)
print(out.round(1).to_string())
