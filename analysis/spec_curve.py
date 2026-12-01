"""Specification curve for the bare-footpath penalty in extreme heat (Melbourne).

Usage: python3 analysis/spec_curve.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <melbourne_final_dir> <out_dir>

Choices crossed (4 x 3 x 2 x 2 x 2 = 96 models):
  bare cut-point      5 / 10 / 15 / 20 % canopy
  canopy measure      counted-side segment / counted side within 25 m / within 50 m
  canopy map          2018 / 2021
  heat definition     hourly 90th / 95th percentile
  controls            cafe seats + building cover / + all 5D and building-shade controls
Estimate: heat:bare in the matched Poisson model (log-points, 95% CI).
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

RAW, INV, FPC, RES, OUT = sys.argv[1:6]
os.makedirs(OUT, exist_ok=True)
VC = {"CRV1": "sensor+date_id"}

c, _ = cl.prepare(*cl.melbourne(RAW, INV))
thr = pd.read_csv(f"{RES}/heat_thresholds_by_hour.csv").set_index("hour")
c["heat95"] = (c.temperature_2m > c.hour.map(thr.p95_degC)).astype(int)
inv = pd.read_csv(INV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c = c[c.sensor.isin(fpc.index)]
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
fd = pd.read_csv(f"{RES}/fived/fived_by_sensor.csv").set_index("location_id")
fd["log_businesses_100m"] = np.log1p(fd.businesses_100m)
fd["log_dist_tram_m"] = np.log1p(fd.dist_tram_m)
FV = ["floor_area_ratio_100m", "land_use_entropy_100m", "log_businesses_100m", "street_segments_200m",
      "log_dist_tram_m", "dist_townhall_m", "bldg_height_30m", "tall_share_30m"]
for v in FV:
    x = c.sensor.map(fd[v]).astype(float)
    c[f"z_{v}"] = (x - x.mean()) / x.std()
MEAS = {"segment": "fp_sameside_segment_{y}", "25 m": "fp_sameside_25m_{y}", "50 m": "fp_sameside_50m_{y}"}
rows = []
for heat in ["heat", "heat95"]:
    mix = c.groupby("stratum")[heat].agg(["min", "max"])
    m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)].copy()
    m["H"] = m[heat]
    for yr in [2018, 2021]:
        for mk, col in MEAS.items():
            can = m.sensor.map(fpc[col.format(y=yr)])
            for k in [5, 10, 15, 20]:
                m["bare"] = (can < k).astype(int)
                d = m[can.notna()]
                for ctrl in ["base", "5D"]:
                    extra = "" if ctrl == "base" else " + " + " + ".join(f"H:z_{v}" for v in FV)
                    f = f"count ~ H + H:bare + H:log_seats + H:bld_10{extra} + {cl.CTRL} | stratum"
                    t = pf.fepois(f, data=d, vcov=VC).tidy().loc["H:bare"]
                    rows.append({"heat": "P90" if heat == "heat" else "P95", "year": yr, "measure": mk, "cut": k, "controls": ctrl,
                                 "est": 100 * t.Estimate, "lo": 100 * (t.Estimate - 1.96 * t["Std. Error"]),
                                 "hi": 100 * (t.Estimate + 1.96 * t["Std. Error"]), "p": t["Pr(>|t|)"],
                                 "bare_sensors": int(d[d.bare == 1].sensor.nunique())})
                    r = rows[-1]
                    print(f"{r['heat']} {yr} {mk:<7} <{k:>2}% {ctrl:<4} {r['est']:6.2f} [{r['lo']:6.2f},{r['hi']:6.2f}] p={r['p']:.3f}", flush=True)
res = pd.DataFrame(rows)
res.to_csv(f"{OUT}/spec_curve.csv", index=False)
print(f"{len(res)} models; negative: {(res.est < 0).mean():.0%}; p<0.05 and negative: {((res.p < 0.05) & (res.est < 0)).mean():.0%}; "
      f"median {res.est.median():.2f}", flush=True)

# ---- figure ---------------------------------------------------------------------------------------
res = res.sort_values("est").reset_index(drop=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
INK, MUTED, GRID, BARE = "#1a1a1a", "#5f5f5f", "#e3e3e3", "#c08a00"
fig, (a, b) = plt.subplots(2, 1, figsize=(190 / 25.4, 130 / 25.4), sharex=True, gridspec_kw={"height_ratios": [1.3, 1]})
x = np.arange(len(res))
sig = (res.p < 0.05).values
a.vlines(x, res.lo, res.hi, color=np.where(sig, BARE, "#b5b5b5"), lw=0.9)
a.scatter(x, res.est, s=9, color=np.where(sig, BARE, "#8a8a8a"), zorder=3)
a.axhline(0, color="#9a9a9a", lw=0.6)
main = res[(res.heat == "P90") & (res.year == 2021) & (res.measure == "segment") & (res.cut == 10) & (res.controls == "base")].index
a.scatter(main, res.loc[main, "est"], s=40, facecolor="none", edgecolor=INK, lw=1.1, zorder=4)
a.set_ylabel("Extra loss on bare footpaths\nin extreme heat (log-points)", color=MUTED)
a.set_title(f"Specification curve: {len(res)} models; {((res.est < 0) & sig).sum()} negative and p < 0.05 (gold); "
            "circle = main model", loc="left", color=INK, fontweight="bold", fontsize=8.5)
for sp in ("top", "right"):
    a.spines[sp].set_visible(False)
a.grid(axis="y", color=GRID, lw=0.5); a.tick_params(length=0, colors=MUTED)
labels, ys = [], []
rowsdef = [("Heat P90", res.heat == "P90"), ("Heat P95", res.heat == "P95"), ("Canopy 2021", res.year == 2021),
           ("Canopy 2018", res.year == 2018), ("Segment", res.measure == "segment"), ("Within 25 m", res.measure == "25 m"),
           ("Within 50 m", res.measure == "50 m"), ("Bare < 5%", res.cut == 5), ("Bare < 10%", res.cut == 10),
           ("Bare < 15%", res.cut == 15), ("Bare < 20%", res.cut == 20), ("Base controls", res.controls == "base"),
           ("+ 5D & building shade", res.controls == "5D")]
for i, (lab, mask) in enumerate(rowsdef):
    yy = len(rowsdef) - i
    b.scatter(x[mask.values], np.full(mask.sum(), yy), s=4, marker="s", color=INK)
    labels.append(lab); ys.append(yy)
b.set_yticks(ys, labels, fontsize=7); b.set_xticks([])
for sp in ("top", "right", "bottom"):
    b.spines[sp].set_visible(False)
b.tick_params(length=0, colors=MUTED)
fig.tight_layout(h_pad=0.4)
fig.savefig(f"{OUT}/fig_spec_curve.png", dpi=600, facecolor="white")
fig.savefig(f"{OUT}/fig_spec_curve.pdf", facecolor="white")
print("saved", flush=True)
