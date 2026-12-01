"""Within-sensor test: is the heat loss smaller in the hours when the counted footpath is in shade?

Usage: python3 analysis/shade_within.py <melbourne_raw_dir> <inventory_csv> <shade_by_hour_csv> <out_dir>

Each sensor's footpath shade changes over the day as the sun moves (shadow_model.py).
Model (matched extreme-heat strata):
  count ~ heat x shade(sensor, month, hour) + heat x sensor + heat x hour + heat x month + weather | stratum
heat x sensor absorbs every fixed feature of a street (its trees, shops, type of walker);
heat x hour absorbs the common daily pattern of the heat effect. The shade term is identified only from
hour-to-hour changes in shade on the same footpath that differ from the average daily pattern.
Shade split: tree-only shade (tree shadow not already in building shadow) and building shade.
"""
import os
import sys

import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, SH, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
VC = {"CRV1": "sensor+date_id"}

c, _ = cl.prepare(*cl.melbourne(RAW, INV))
sh = pd.read_csv(SH)
c["month"] = c.dt.dt.month
c = c.merge(sh, left_on=["sensor", "month", "hour"], right_on=["location_id", "month", "hour"], how="inner")
mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)].copy()
for v in ["any_shade", "tree_only_shade", "bldg_shade", "tree_shade"]:
    m[f"{v}10"] = m[v] * 10   # per 10 percentage points of footpath in shade
print(f"sensors {m.sensor.nunique()}, rows {len(m)}; within-sensor SD of shade across hours "
      f"{m.groupby('sensor').any_shade.std().mean():.3f}", flush=True)
FE = f"heat:C(sensor) + heat:C(hour) + heat:C(month) + {cl.CTRL} | stratum"
rows = []
for lab, terms in [("any shade", ["any_shade10"]), ("tree-only + building", ["tree_only_shade10", "bldg_shade10"]),
                   ("tree shade only term", ["tree_shade10"])]:
    f = "count ~ " + " + ".join(f"heat:{t}" for t in terms) + " + " + FE
    t = pf.fepois(f, data=m, vcov=VC).tidy()
    for term in terms:
        r = t.loc[f"heat:{term}"]
        rows.append({"model": lab, "term": term, "est_logpts_per10": 100 * r.Estimate, "se": 100 * r["Std. Error"],
                     "p": r["Pr(>|t|)"]})
        print(f"{lab:<22} heat x {term:<18} {100*r.Estimate:6.2f} log-pts per 10 pts shade (se {100*r['Std. Error']:.2f}) "
              f"p={r['Pr(>|t|)']:.4f}", flush=True)
pd.DataFrame(rows).to_csv(f"{OUT}/shade_within.csv", index=False)
print("saved", flush=True)
