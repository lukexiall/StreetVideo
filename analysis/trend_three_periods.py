"""Three-period comparison at each temperature band (same 25 sensors, same model as trend_pooled_bands.py).

Usage: python3 analysis/trend_three_periods.py <melbourne_raw_dir> <inventory_csv> <out_csv>

count ~ band x period (reference 2015-2019) + weather | stratum, errors clustered by sensor and date.
Reports every pairwise period difference for each band and a joint Wald test that the three periods are equal.
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf
from scipy import stats

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, OUT = sys.argv[1:4]
PER = {"early": ("2009-01-01", "2014-12-31 23:00"), "mid": ("2015-01-01", "2019-12-31 23:00"),
       "late": ("2022-01-01", "2026-12-31 23:00")}
LAB = {"early": "2009-2014", "mid": "2015-2019", "late": "2022-2026"}
BANDS = ["25_30", "30_35", "ge35"]

c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c["period"] = np.select([c.dt.between(*v) for v in PER.values()], list(PER), "none")
c = c[c.period != "none"].copy()
bal = set.intersection(*[set(c[c.period == p].sensor) for p in PER])
d = c[c.sensor.isin(bal)].copy()
for b in BANDS:
    d[f"b{b}"] = (d.band == b).astype(int)
for p in ["early", "late"]:
    d[p] = (d.period == p).astype(int)
k = d.groupby("stratum").band.nunique()
d = d[d.stratum.isin(k[k > 1].index)]
BT = " + ".join(f"b{b} + b{b}:early + b{b}:late" for b in BANDS)
m = pf.fepois(f"count ~ {BT} + {cl.CTRL} | stratum", data=d, vcov={"CRV1": "sensor+date_id"})
coef = m.coef(); V = pd.DataFrame(m._vcov, index=coef.index, columns=coef.index)


def lin(w):
    names = list(w); a = np.array([w[n] for n in names])
    est = float(a @ coef[names].values); se = float(np.sqrt(a @ V.loc[names, names].values @ a))
    return est, se


rows = []
for b in BANDS:
    level = {"mid": {f"b{b}": 1}, "early": {f"b{b}": 1, f"b{b}:early": 1}, "late": {f"b{b}": 1, f"b{b}:late": 1}}
    r = {"band": b}
    for p in PER:
        e, s = lin(level[p]); r[f"pct_{LAB[p]}"] = 100 * (np.exp(e) - 1)
    for name, w in [("early_minus_mid", {f"b{b}:early": 1}), ("late_minus_mid", {f"b{b}:late": 1}),
                    ("late_minus_early", {f"b{b}:late": 1, f"b{b}:early": -1})]:
        e, s = lin(w)
        r[f"{name}_logpts"] = 100 * e; r[f"{name}_p"] = 2 * stats.norm.sf(abs(e / s))
    names = [f"b{b}:early", f"b{b}:late"]
    bb = coef[names].values; W = float(bb @ np.linalg.inv(V.loc[names, names].values) @ bb)
    r["joint_chi2_df2"] = W; r["joint_p"] = stats.chi2.sf(W, 2)
    rows.append(r)
res = pd.DataFrame(rows)
res.to_csv(OUT, index=False)
print(res.round(3).T.to_string())
