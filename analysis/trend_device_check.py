"""Does the post-COVID trend survive sensor hardware changes? (check on trend_checks.py T0)

Usage: python3 analysis/trend_device_check.py <melbourne_raw_dir> <inventory_csv> <sensor_meta_csv> <out_dir>

Seven of the 25 sensors active in all three periods had their counting device replaced, upgraded or moved between
the 2015-19 and 2022-26 periods (City of Melbourne sensor-location notes, read from <sensor_meta_csv>, column "note"):
  5 Princes Bridge (device replaced, date not given), 6 Flinders Underpass (upgraded 8/09/2021),
  11 Docklands Waterfront City (replaced 22/03/2019), 14 Sandridge Bridge (relocated 2/10/2019),
  17 Collins Place South (upgraded 26/02/2020), 29 St Kilda Rd-Alexandra Gardens (laser to 3D, 19/12/2019),
  39 Alfred Place (upgraded 4/12/2019).
Five more had a "Pushbox Upgrade" in July 2023 (communications box; counted separately).
Same pooled model as trend_checks.py T0:
  count ~ band dummies x period (ref 2015-19) + weather | sensor x year-month x weekday x hour; date- and sensor-clustered.
D0 all 25; D1 without the 7 device changes; D2 also without the 5 pushbox upgrades; D3 only the 7 changed sensors.
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, META, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
VC = {"CRV1": "sensor+date_id"}
PER = {"early": ("2009-01-01", "2014-12-31 23:00"), "mid": ("2015-01-01", "2019-12-31 23:00"),
       "late": ("2022-01-01", "2026-12-31 23:00")}

c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c["period"] = np.select([c.dt.between(*PER["early"]), c.dt.between(*PER["mid"]), c.dt.between(*PER["late"])],
                        ["early", "mid", "late"], "none")
c = c[c.period != "none"].copy()
bal = set.intersection(*[set(c[c.period == p].sensor) for p in PER])
for b in ["25_30", "30_35", "ge35"]:
    c[f"b{b}"] = (c.band == b).astype(int)
for p in ["early", "late"]:
    c[p] = (c.period == p).astype(int)
BT = " + ".join(f"b{b} + b{b}:early + b{b}:late" for b in ["25_30", "30_35", "ge35"])

meta = pd.read_csv(META).set_index("location_id")
note = meta.note.fillna("").reindex(sorted(bal)).fillna("")
pushbox = {s for s, n in note.items() if "Pushbox" in n}
device = {s for s, n in note.items() if n and s not in pushbox}
print("balanced:", len(bal), "| device/location change:", sorted(device), "| pushbox only:", sorted(pushbox), flush=True)
for s in sorted(device | pushbox):
    print(f"   {s:>4} {meta.loc[s, 'sensor_desc']}: {note[s]}", flush=True)
rows = []


def fit(label, sensors):
    d = c[c.sensor.isin(sensors)]
    k = d.groupby("stratum").band.nunique()
    d = d[d.stratum.isin(k[k > 1].index)]
    t = pf.fepois(f"count ~ {BT} + {cl.CTRL} | stratum", data=d, vcov=VC).tidy()
    b, ch = t.loc["bge35"], t.loc["bge35:late"]
    rows.append({"check": label, "sensors": d.sensor.nunique(), "ge35_2015_19_pct": 100 * (np.exp(b.Estimate) - 1),
                 "ge35_2022_26_pct": 100 * (np.exp(b.Estimate + ch.Estimate) - 1),
                 "change_logpts": 100 * ch.Estimate, "se": 100 * ch["Std. Error"], "p": ch["Pr(>|t|)"]})
    x = rows[-1]
    print(f"{label:<52} n={x['sensors']:>2} | >=35: {x['ge35_2015_19_pct']:6.1f}% -> {x['ge35_2022_26_pct']:6.1f}% | "
          f"change {x['change_logpts']:6.1f} log-pts (se {x['se']:.1f}) p={x['p']:.4f}", flush=True)


fit("D0 all 25 sensors", bal)
fit("D1 without 7 device/location changes", bal - device)
fit("D2 without device changes and pushbox upgrades", bal - device - pushbox)
fit("D3 only the 7 changed sensors", device)
pd.DataFrame(rows).to_csv(f"{OUT}/trend_device_check.csv", index=False)
print("saved", flush=True)
