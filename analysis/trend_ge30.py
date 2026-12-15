"""Change over time using 30 degC or more as the hot band (exploratory check, not in the manuscript).

Usage: python3 analysis/trend_ge30.py <melbourne_raw_dir> <inventory_csv> <out_dir>

Same pooled model as trend_pooled_bands.py, but with two hot bands: 25-30 degC and 30 degC or more
(30-35 and >= 35 merged). Reference: hours below 25 degC, period 2015-2019. Same 25 sensors; also all sensors.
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
rows = []
for sample, d in [("25 common sensors", c[c.sensor.isin(bal)].copy()), ("all sensors", c.copy())]:
    d["b25_30"] = (d.band == "25_30").astype(int)
    d["bge30"] = d.band.isin(["30_35", "ge35"]).astype(int)
    for p in ["early", "late"]:
        d[p] = (d.period == p).astype(int)
    k = d.groupby("stratum").band.nunique()
    d = d[d.stratum.isin(k[k > 1].index)]
    BT = " + ".join(f"b{b} + b{b}:early + b{b}:late" for b in ["25_30", "ge30"])
    m = pf.fepois(f"count ~ {BT} + {cl.CTRL} | stratum", data=d, vcov={"CRV1": "sensor+date_id"})
    coef = m.coef(); V = pd.DataFrame(m._vcov, index=coef.index, columns=coef.index); P = m.pvalue()
    for b in ["25_30", "ge30"]:
        r = {"sample": sample, "sensors": d.sensor.nunique(), "band": b}
        for p in PER:
            names = [f"b{b}"] + ([f"b{b}:{p}"] if p != "mid" else [])
            r[f"pct_{LAB[p]}"] = 100 * (np.exp(coef[names].sum()) - 1)
        for p in ["early", "late"]:
            r[f"{p}_minus_mid_logpts"] = 100 * coef[f"b{b}:{p}"]; r[f"{p}_minus_mid_p"] = P[f"b{b}:{p}"]
        rows.append(r)
out = pd.DataFrame(rows)
out.to_csv(f"{OUT}/trend_ge30.csv", index=False)
print(out.round(3).to_string())
