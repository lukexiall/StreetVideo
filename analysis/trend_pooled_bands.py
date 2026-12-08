"""Band x period estimates from the pooled trend model (same 25 sensors), for Figure 3.

Usage: python3 analysis/trend_pooled_bands.py <melbourne_raw_dir> <inventory_csv> <out_dir>

Same model as T0 in trend_checks.py: count ~ band x period (ref 2015-19) + weather | stratum, errors clustered by
sensor and date. Each band x period estimate is the band term plus its period interaction; CIs use the model
covariance. Also writes the observed coverage of each period (dates, days and sensor-hours by band) in the model sample.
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
LAB = {"early": "2009-2014", "mid": "2015-2019", "late": "2022-2026"}

c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c["period"] = np.select([c.dt.between(*v) for v in PER.values()], list(PER), "none")
c = c[c.period != "none"].copy()
bal = set.intersection(*[set(c[c.period == p].sensor) for p in PER])
d = c[c.sensor.isin(bal)].copy()
for b in ["25_30", "30_35", "ge35"]:
    d[f"b{b}"] = (d.band == b).astype(int)
for p in ["early", "late"]:
    d[p] = (d.period == p).astype(int)
k = d.groupby("stratum").band.nunique()
d = d[d.stratum.isin(k[k > 1].index)]
BT = " + ".join(f"b{b} + b{b}:early + b{b}:late" for b in ["25_30", "30_35", "ge35"])
m = pf.fepois(f"count ~ {BT} + {cl.CTRL} | stratum", data=d, vcov={"CRV1": "sensor+date_id"})
coef = m.coef(); V = pd.DataFrame(m._vcov, index=coef.index, columns=coef.index)

rows = []
for p in PER:
    for b in ["25_30", "30_35", "ge35"]:
        names = [f"b{b}"] + ([f"b{b}:{p}"] if p != "mid" else [])
        est = coef[names].sum(); se = float(np.sqrt(V.loc[names, names].values.sum()))
        rows.append({"period": LAB[p], "band": b, "est": est, "se": se, "pct": 100 * (np.exp(est) - 1),
                     "lo": 100 * (np.exp(est - 1.96 * se) - 1), "hi": 100 * (np.exp(est + 1.96 * se) - 1)})
pd.DataFrame(rows).to_csv(f"{OUT}/pooled_band_period.csv", index=False)
print(pd.DataFrame(rows).round(2).to_string())

cov = []
for p in PER:
    x = d[d.period == p]
    r = {"period": LAB[p], "sensors": x.sensor.nunique(), "first": x.dt.min(), "last": x.dt.max(),
         "warm_season_days": x.date.nunique()}
    for b in ["lt25", "25_30", "30_35", "ge35"]:
        y = x[x.band == b] if b != "lt25" else x[~x.band.isin(["25_30", "30_35", "ge35"])]
        r[f"days_{b}"] = y.date.nunique(); r[f"sensor_hours_{b}"] = len(y); r[f"city_hours_{b}"] = y.dt.nunique()
    cov.append(r)
pd.DataFrame(cov).to_csv(f"{OUT}/pooled_coverage.csv", index=False)
print(pd.DataFrame(cov).T.to_string())
# months observed per period (to report gaps)
mm = d.assign(ym=d.dt.dt.to_period("M")).groupby("period").ym.unique()
for p in PER:
    print(LAB[p], sorted(str(v) for v in mm[p]))
