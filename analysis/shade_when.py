"""When does footpath shade matter most? (Melbourne)

Usage: python3 analysis/shade_when.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <out_dir>

'Bare' = counted-side footpath canopy below 10% (2021); 'shaded' = 10% or more.
For each subgroup (weekday/weekend; morning/midday/afternoon) the matched Poisson model is
estimated with heat x bare, plus heat x cafe seats and heat x building cover, weather controls.
Reported: heat effect on shaded footpaths, on bare footpaths, and the gap (bare minus shaded).
Also by temperature band (25-30, 30-35, >=35 vs <25 degC) with band x bare interactions.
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
CTRL = cl.CTRL


def pct(x):
    return 100 * (np.exp(x) - 1)


c, _ = cl.prepare(*cl.melbourne(RAW, INV))
inv = pd.read_csv(INV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c = c.dropna(subset=["canopy"])
c["bare"] = (c.canopy < 10).astype(int)
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
c["weekend"] = np.where(c.dt.dt.weekday >= 5, "weekend", "weekday")
c["tod"] = np.select([c.hour <= 11, c.hour <= 15], ["morning 08-11", "midday 12-15"], "afternoon 16-18")


def matched(d):
    mix = d.groupby("stratum").heat.agg(["min", "max"])
    return d[d.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]


rows = []
for var, lv in [("all", None), ("weekend", "weekday"), ("weekend", "weekend"),
                ("tod", "morning 08-11"), ("tod", "midday 12-15"), ("tod", "afternoon 16-18")]:
    d = matched(c if lv is None else c[c[var] == lv])
    fit = pf.fepois(f"count ~ heat + heat:bare + heat:log_seats + heat:bld_10 + {CTRL} | stratum", data=d, vcov=VC)
    t, V = fit.tidy(), fit._vcov
    names = list(t.index)
    e_sh, e_gap = t.loc["heat", "Estimate"], t.loc["heat:bare", "Estimate"]
    i, j = names.index("heat"), names.index("heat:bare")
    se_sh, se_gap = np.sqrt(V[i, i]), np.sqrt(V[j, j])
    se_bare = np.sqrt(V[i, i] + V[j, j] + 2 * V[i, j])
    rows.append({"group": "all hours" if lv is None else lv,
                 "shaded_loss": -pct(e_sh), "bare_loss": -pct(e_sh + e_gap),
                 "gap_points": -pct(e_sh + e_gap) + pct(e_sh),
                 "gap_logpts_ci_low": 100 * (e_gap - 1.96 * se_gap), "gap_logpts_ci_high": 100 * (e_gap + 1.96 * se_gap),
                 "p_gap": t.loc["heat:bare", "Pr(>|t|)"], "bare_sensors": int(d[d.bare == 1].sensor.nunique()),
                 "shaded_sensors": int(d[d.bare == 0].sensor.nunique())})
    r = rows[-1]
    print(f"{r['group']:<16} shaded {r['shaded_loss']:5.1f}%  bare {r['bare_loss']:5.1f}%  gap {r['gap_points']:4.1f} pts  p={r['p_gap']:.4f}", flush=True)
res = pd.DataFrame(rows)
res.to_csv(f"{OUT}/shade_when.csv", index=False)

# temperature bands x bare
k = c.groupby("stratum").band.nunique()
cb = c[c.stratum.isin(k[k > 1].index)].copy()
for bnd in ["25_30", "30_35", "ge35"]:
    cb[f"b_{bnd}"] = (cb.band == bnd).astype(int)
terms = " + ".join(f"b_{x} + b_{x}:bare" for x in ["25_30", "30_35", "ge35"])
fit = pf.fepois(f"count ~ {terms} + {CTRL} | stratum", data=cb, vcov=VC)
t, V = fit.tidy(), fit._vcov
names = list(t.index)
brows = []
for x, lab in [("25_30", "25-30 degC"), ("30_35", "30-35 degC"), ("ge35", "35 degC and above")]:
    i, j = names.index(f"b_{x}"), names.index(f"b_{x}:bare")
    e1, e2 = t.Estimate.iloc[i], t.Estimate.iloc[j]
    brows.append({"band": lab, "shaded_loss": -pct(e1), "bare_loss": -pct(e1 + e2), "gap_points": -pct(e1 + e2) + pct(e1),
                  "p_gap": t["Pr(>|t|)"].iloc[j]})
    print(f"{lab:<18} shaded {-pct(e1):5.1f}%  bare {-pct(e1+e2):5.1f}%  gap {brows[-1]['gap_points']:4.1f} pts  p={brows[-1]['p_gap']:.4f}", flush=True)
bres = pd.DataFrame(brows)
bres.to_csv(f"{OUT}/shade_by_temperature.csv", index=False)

# ---- figure: of every 100 usual walkers, how many stay away: bare vs shaded ------------------
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 14})
INK, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
BARE, SHADE = "#c9a227", "#1f8a5a"
panels = [("By temperature", bres.band.tolist(), bres.bare_loss.values, bres.shaded_loss.values, bres.p_gap.values),
          ("Extreme-heat hours, by time", res.group.iloc[1:].tolist(), res.bare_loss.iloc[1:].values,
           res.shaded_loss.iloc[1:].values, res.p_gap.iloc[1:].values)]
fig, axes = plt.subplots(1, 2, figsize=(15, 6.2), gridspec_kw={"width_ratios": [3, 5]})
for ax, (title, labs, bare, shade, p) in zip(axes, panels):
    x = np.arange(len(labs))
    ax.bar(x - 0.19, bare, 0.36, color=BARE, label="Bare footpath (<10% tree shade)")
    ax.bar(x + 0.19, shade, 0.36, color=SHADE, label="Shaded footpath (10%+)")
    for xi, bv, sv, pv in zip(x, bare, shade, p):
        ax.text(xi - 0.19, bv + 0.4, f"{bv:.0f}", ha="center", color=INK, fontsize=13, fontweight="bold")
        ax.text(xi + 0.19, sv + 0.4, f"{sv:.0f}", ha="center", color=INK, fontsize=13, fontweight="bold")
        star = "gap p<0.01" if pv < 0.01 else ("gap p<0.05" if pv < 0.05 else "gap n.s.")
        ax.text(xi, max(bv, sv) + 2.6, star, ha="center", color=MUTED, fontsize=11)
    ax.set_xticks(x)
    ax.set_xticklabels([l.replace(" degC", " °C").replace(" 08-11", "\n8–11").replace(" 12-15", "\n12–15").replace(" 16-18", "\n16–18")
                        for l in labs], color=INK)
    ax.set_title(title, loc="left", color=INK, fontsize=15, fontweight="bold")
    ax.set_ylim(0, max(bare.max(), shade.max()) + 6)
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.spines["left"].set_color(GRID); ax.spines["bottom"].set_color(GRID); ax.tick_params(colors=MUTED, length=0)
axes[0].set_ylabel("Of every 100 usual walkers, how many stay away", color=MUTED, fontsize=12)
axes[1].legend(frameon=False, loc="upper right", fontsize=12)
fig.suptitle("When does tree shade help most?", x=0.01, ha="left", color=INK, fontsize=17, fontweight="bold")
fig.text(0.01, 0.01, "Melbourne, 100 sensors. Left: hours in each temperature band vs hours below 25 °C. Right: extreme-heat hours "
         "(local 90th percentile). Same matched model as the main analysis.", color=MUTED, fontsize=10.5)
fig.tight_layout(rect=(0, 0.05, 1, 0.94))
fig.savefig(f"{OUT}/fig4_shade_when.png", dpi=200, facecolor="white")
print("saved")
