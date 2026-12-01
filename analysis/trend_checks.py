"""Is Melbourne becoming more sensitive to heat? Checks on the R3 trend (same 25 sensors, 2009-2026).

Usage: python3 analysis/trend_checks.py <melbourne_raw_dir> <inventory_csv> <out_dir>

Pooled model on the 25 sensors active in all three periods (2009-14, 2015-19, 2022-26):
  count ~ band dummies (25-30, 30-35, >=35 vs < 25 degC) x period (ref 2015-19) + weather | stratum
The >=35 x 2022-26 term is the change in the hot-hour loss vs 2015-19 (log-points), date-clustered.
Checks:
 T0 baseline pooled model
 T1 who walks: weekday commute hours (08-09, 17-18), weekday other hours, weekends
 T2 how hot: control for degrees above 35 within the >=35 band (slope common to all periods)
 T3 COVID: drop Jan-Feb 2022 (Omicron wave); drop all of 2022
 T4 rain placebo: does the response to rain also change in 2022-26? (more optional walkers would react more to rain too)
 T5 all sensors active in each period (not only the balanced 25)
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
c["rain"] = (c.precipitation >= 0.5).astype(int)
c["above35"] = np.clip(c.temperature_2m - 35, 0, None)
rows = []
BT = " + ".join(f"b{b} + b{b}:early + b{b}:late" for b in ["25_30", "30_35", "ge35"])


def fit(label, d, extra="", key="bge35:late", note=""):
    k = d.groupby("stratum").band.nunique()
    d = d[d.stratum.isin(k[k > 1].index)]
    t = pf.fepois(f"count ~ {BT}{extra} + {cl.CTRL} | stratum", data=d, vcov=VC).tidy()
    r = t.loc[key]
    base = t.loc["bge35"]
    rows.append({"check": label, "term": key, "change_logpts": 100 * r.Estimate, "se": 100 * r["Std. Error"],
                 "p": r["Pr(>|t|)"], "ge35_2015_19_pct": 100 * (np.exp(base.Estimate) - 1),
                 "ge35_2022_26_pct": 100 * (np.exp(base.Estimate + t.loc["bge35:late"].Estimate) - 1),
                 "sensors": d.sensor.nunique(), "note": note})
    x = rows[-1]
    print(f"{label:<46} >=35 loss 2015-19 {x['ge35_2015_19_pct']:6.1f}% -> 2022-26 {x['ge35_2022_26_pct']:6.1f}% | "
          f"change {x['change_logpts']:6.1f} log-pts p={x['p']:.4f}", flush=True)
    return t


b25 = c[c.sensor.isin(bal)]
print(f"balanced sensors: {len(bal)}", flush=True)
fit("T0 baseline (same 25 sensors)", b25)

wd = b25.dt.dt.weekday < 5
commute = wd & b25.hour.isin([8, 9, 17, 18])
fit("T1 weekday commute hours (08-09, 17-18)", b25[commute])
fit("T1 weekday other hours (10-16)", b25[wd & ~b25.hour.isin([8, 9, 17, 18])])
fit("T1 weekends", b25[~wd])

hot = b25[b25.band == "ge35"].drop_duplicates("dt")
print("mean temperature in >=35 hours:", hot.groupby("period").temperature_2m.mean().round(2).to_dict(),
      "| hours:", hot.groupby("period").size().to_dict(), flush=True)
fit("T2 + degrees above 35 (common slope)", b25, extra=" + above35")
t = fit("T2 + degrees above 35 (slope by period)", b25, extra=" + above35 + above35:early + above35:late")
print("   slope above 35 per degC (log-pts): 2015-19 %.1f, change 2022-26 %.1f (p=%.3f), change 2009-14 %.1f (p=%.3f)" % (
    100*t.loc["above35"].Estimate, 100*t.loc["above35:late"].Estimate, t.loc["above35:late"]["Pr(>|t|)"],
    100*t.loc["above35:early"].Estimate, t.loc["above35:early"]["Pr(>|t|)"]), flush=True)
for T in [36, 38, 40]:
    v = (t.loc["bge35:late"].Estimate + t.loc["above35:late"].Estimate * (T - 35))
    print(f"   implied 2022-26 minus 2015-19 at {T} degC: {100*v:.1f} log-pts", flush=True)
rows.append({"check": "T2 slope above 35, change 2022-26 (per degC)", "term": "above35:late",
             "change_logpts": 100*t.loc["above35:late"].Estimate, "se": 100*t.loc["above35:late"]["Std. Error"],
             "p": t.loc["above35:late"]["Pr(>|t|)"]})

fit("T3 drop Jan-Feb 2022 (Omicron)", b25[~((b25.dt.dt.year == 2022) & b25.dt.dt.month.isin([1, 2]))])
fit("T3 drop all of 2022", b25[b25.dt.dt.year != 2022])

t = fit("T4 rain placebo: rain x period", b25, extra=" + rain + rain:early + rain:late", key="rain:late")
r = t.loc["rain"]
print(f"   rain effect 2015-19 {100*(np.exp(r.Estimate)-1):.1f}%, 2022-26 {100*(np.exp(r.Estimate+t.loc['rain:late'].Estimate)-1):.1f}%; "
      f">=35 x late with rain control {100*t.loc['bge35:late'].Estimate:.1f} log-pts p={t.loc['bge35:late']['Pr(>|t|)']:.4f}", flush=True)
for b in ["25_30", "30_35"]:
    print(f"   band {b} x late: {100*t.loc[f'b{b}:late'].Estimate:.1f} log-pts p={t.loc[f'b{b}:late']['Pr(>|t|)']:.4f}", flush=True)

fit("T5 all sensors active in each period", c, note="unbalanced")
pd.DataFrame(rows).to_csv(f"{OUT}/trend_checks.csv", index=False)
print("saved", flush=True)
