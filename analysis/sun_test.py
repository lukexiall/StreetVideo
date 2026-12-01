"""Mechanism test: does the shade benefit appear only when the sun is out?

Usage: python3 analysis/sun_test.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <out_dir>

Extreme-heat hours are split by direct solar radiation (Open-Meteo, W/m2, mean of the preceding hour):
  cloudy (lowest third of extreme-heat hours), partly sunny (middle third), sunny (top third).
Model (matched strata as in the main analysis):
  count ~ heat_k + heat_k:bare (k = cloudy, partly, sunny) + heat:log_seats + heat:bld_10
          + direct_radiation/100 + (direct_radiation/100):bare + weather controls | stratum
heat_k:bare = extra loss on bare footpaths (< 10% canopy) in extreme-heat hours of that sun level.
If tree shade is the mechanism, the bare-footpath penalty should be large when sunny and near zero when cloudy.
Also: continuous version with heat:bare:direct_radiation.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
VC = {"CRV1": "sensor+date_id"}


def pct(x):
    return 100 * (np.exp(x) - 1)


c, _ = cl.prepare(*cl.melbourne(RAW, INV))
sun = pd.read_csv(f"{RAW}/weather_hourly_sun.csv").drop_duplicates("time")
sun["dt"] = pd.to_datetime(sun.time)
c = c.merge(sun[["dt", "direct_radiation", "shortwave_radiation", "cloud_cover"]], on="dt", how="left")
inv = pd.read_csv(INV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c = c.dropna(subset=["canopy", "direct_radiation"])
c["bare"] = (c.canopy < 10).astype(int)
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
c["dr"] = c.direct_radiation / 100

mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)].copy()
hh = m[m.heat == 1].drop_duplicates("dt")
cuts = hh.direct_radiation.quantile([1 / 3, 2 / 3]).values
print(f"extreme-heat hours: {len(hh)}; direct radiation tertile cuts {cuts.round(0)} W/m2; "
      f"mean cloud cover by tertile:", flush=True)
lev = np.select([m.direct_radiation <= cuts[0], m.direct_radiation <= cuts[1]], ["cloudy", "partly"], "sunny")
for k in ["cloudy", "partly", "sunny"]:
    m[f"heat_{k}"] = ((m.heat == 1) & (lev == k)).astype(int)
    sel = hh[np.select([hh.direct_radiation <= cuts[0], hh.direct_radiation <= cuts[1]], ["cloudy", "partly"], "sunny") == k]
    print(f"  {k}: {len(sel)} hours, direct radiation {sel.direct_radiation.mean():.0f} W/m2, cloud {sel.cloud_cover.mean():.0f}%, "
          f"temp {sel.temperature_2m.mean():.1f} degC", flush=True)

terms = " + ".join(f"heat_{k} + heat_{k}:bare" for k in ["cloudy", "partly", "sunny"])
fit = pf.fepois(f"count ~ {terms} + heat:log_seats + heat:bld_10 + dr + dr:bare + {cl.CTRL} | stratum", data=m, vcov=VC)
t, V = fit.tidy(), fit._vcov
names = list(t.index)
rows = []
for k in ["cloudy", "partly", "sunny"]:
    i, j = names.index(f"heat_{k}"), names.index(f"heat_{k}:bare")
    e1, e2 = t.Estimate.iloc[i], t.Estimate.iloc[j]
    rows.append({"sun": k, "shaded_loss": -pct(e1), "bare_loss": -pct(e1 + e2), "gap_points": -pct(e1 + e2) + pct(e1),
                 "gap_logpts": 100 * e2, "gap_ci_low": 100 * (e2 - 1.96 * np.sqrt(V[j, j])),
                 "gap_ci_high": 100 * (e2 + 1.96 * np.sqrt(V[j, j])), "p_gap": t["Pr(>|t|)"].iloc[j]})
    r = rows[-1]
    print(f"{k:<7} shaded {r['shaded_loss']:5.1f}%  bare {r['bare_loss']:5.1f}%  gap {r['gap_points']:4.1f} pts  p={r['p_gap']:.4f}", flush=True)
res = pd.DataFrame(rows)
# difference sunny - cloudy in the bare penalty
i, j = names.index("heat_sunny:bare"), names.index("heat_cloudy:bare")
d = t.Estimate.iloc[i] - t.Estimate.iloc[j]
se = np.sqrt(V[i, i] + V[j, j] - 2 * V[i, j])
from scipy.stats import norm
p_diff = 2 * (1 - norm.cdf(abs(d / se)))
print(f"sunny minus cloudy bare penalty: {100*d:.1f} log-points, p = {p_diff:.4f}", flush=True)
res["p_sunny_vs_cloudy"] = p_diff
res.to_csv(f"{OUT}/sun_test.csv", index=False)

# continuous: does the bare penalty grow with direct radiation?
fit2 = pf.fepois(f"count ~ heat + heat:bare + heat:dr + heat:bare:dr + heat:log_seats + heat:bld_10 + dr + dr:bare + {cl.CTRL} | stratum",
                 data=m, vcov=VC)
r2 = fit2.tidy().loc["heat:bare:dr"]
print(f"continuous: extra bare penalty per +100 W/m2 direct radiation in heat = {100*r2.Estimate:.2f} log-pts, p = {r2['Pr(>|t|)']:.4f}", flush=True)
pd.DataFrame([{"term": "heat:bare:dr (per 100 W/m2)", "est_logpts": 100 * r2.Estimate, "se": 100 * r2["Std. Error"],
               "p": r2["Pr(>|t|)"]}]).to_csv(f"{OUT}/sun_test_continuous.csv", index=False)

# ---- figure ---------------------------------------------------------------------------------
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13})
INK, MUTED, GRID, BARE, SHADE = "#1a1a1a", "#5f5f5f", "#e3e3e3", "#c08a00", "#00805a"
fig, ax = plt.subplots(figsize=(10, 5.6))
x = np.arange(3)
ax.bar(x - 0.19, res.bare_loss, 0.36, color=BARE, label="Bare footpath (< 10% tree canopy)")
ax.bar(x + 0.19, res.shaded_loss, 0.36, color=SHADE, label="Shaded footpath (10%+)")
for xi, r in zip(x, res.itertuples()):
    ax.text(xi - 0.19, r.bare_loss + 0.4, f"{r.bare_loss:.0f}", ha="center", fontsize=12, fontweight="bold", color=INK)
    ax.text(xi + 0.19, r.shaded_loss + 0.4, f"{r.shaded_loss:.0f}", ha="center", fontsize=12, fontweight="bold", color=INK)
    ax.text(xi, max(r.bare_loss, r.shaded_loss) + 2.4, f"gap {r.gap_points:.1f} (p = {r.p_gap:.2f})" if r.p_gap >= 0.01
            else f"gap {r.gap_points:.1f} (p = {r.p_gap:.3f})", ha="center", fontsize=11, color=MUTED)
ax.set_xticks(x, ["Cloudy\nextreme-heat hours", "Partly sunny", "Sunny\nextreme-heat hours"])
ax.set_ylim(0, max(res.bare_loss.max(), res.shaded_loss.max()) + 6)
ax.set_ylabel("Of every 100 usual walkers, how many stay away", color=MUTED, fontsize=11)
ax.set_title("The shade gap grows with sunshine", loc="left", fontweight="bold", color=INK)
ax.legend(frameon=False, loc="upper left", fontsize=11)
ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True); ax.tick_params(length=0, colors=MUTED)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
fig.text(0.01, 0.01, f"Extreme-heat hours split into thirds by direct sunlight. Sunny minus cloudy gap: p = {p_diff:.3f}.",
         color=MUTED, fontsize=10)
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(f"{OUT}/fig_sun_test.png", dpi=200, facecolor="white")
print("saved", flush=True)

# ---- separate sun from temperature: add heat x bare x temperature (centred within extreme heat) -----------
m["tc"] = (m.temperature_2m - hh.temperature_2m.mean()) * m.heat
fit3 = pf.fepois(f"count ~ {terms} + tc + tc:bare + heat:log_seats + heat:bld_10 + dr + dr:bare + {cl.CTRL} | stratum",
                 data=m, vcov=VC)
t3, V3 = fit3.tidy(), fit3._vcov
n3 = list(t3.index)
rows3 = []
for k in ["cloudy", "partly", "sunny"]:
    j = n3.index(f"heat_{k}:bare")
    rows3.append({"sun": k, "gap_logpts_temp_adjusted": 100 * t3.Estimate.iloc[j], "p": t3["Pr(>|t|)"].iloc[j]})
    print(f"temp-adjusted {k:<7} bare penalty {100*t3.Estimate.iloc[j]:5.1f} log-pts p={t3['Pr(>|t|)'].iloc[j]:.4f}", flush=True)
rt = t3.loc["tc:bare"]
print(f"temp-adjusted: extra bare penalty per +1 degC within extreme heat {100*rt.Estimate:.2f} log-pts p={rt['Pr(>|t|)']:.4f}", flush=True)
i, j = n3.index("heat_sunny:bare"), n3.index("heat_cloudy:bare")
d = t3.Estimate.iloc[i] - t3.Estimate.iloc[j]; se = np.sqrt(V3[i, i] + V3[j, j] - 2 * V3[i, j])
print(f"temp-adjusted sunny minus cloudy: {100*d:.1f} log-pts p={2*(1-norm.cdf(abs(d/se))):.4f}", flush=True)
pd.DataFrame(rows3).to_csv(f"{OUT}/sun_test_temperature_adjusted.csv", index=False)
