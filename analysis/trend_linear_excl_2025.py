import sys, numpy as np, pandas as pd, pyfixest as pf
sys.path.insert(0, 'analysis')
import citylib as cl
c, _ = cl.prepare(*cl.melbourne('melbourne_data/raw', 'analysis/output/sensor_inventory.csv'))
PER = {"early": ("2009-01-01", "2014-12-31 23:00"), "mid": ("2015-01-01", "2019-12-31 23:00"), "late": ("2022-01-01", "2026-12-31 23:00")}
c["period"] = np.select([c.dt.between(*v) for v in PER.values()], list(PER), "none")
c = c[c.period != "none"].copy()
c["season"] = np.where(c.dt.dt.month >= 11, c.dt.dt.year, c.dt.dt.year - 1)
c["yr"] = (c.season - 2015) / 10.0
for b in ["25_30", "30_35", "ge35"]: c[f"b{b}"] = (c.band == b).astype(int)
bal = set.intersection(*[set(c[c.period == p].sensor) for p in PER])
for lab, d in [("25 common, excl 2025/26", c[c.sensor.isin(bal) & (c.season != 2025)]), ("all, excl 2025/26", c[c.season != 2025])]:
    k = d.groupby("stratum").band.nunique(); d = d[d.stratum.isin(k[k > 1].index)]
    m = pf.fepois("count ~ b25_30 + b25_30:yr + b30_35 + b30_35:yr + bge35 + bge35:yr + " + cl.CTRL + " | stratum", data=d, vcov={"CRV1": "sensor+date_id"})
    r = m.tidy().loc["bge35:yr"]; print(lab, round(100*r["Estimate"],2), round(100*r["2.5%"],2), round(100*r["97.5%"],2), round(r["Pr(>|t|)"],3))
