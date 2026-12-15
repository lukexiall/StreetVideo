"""Figure 4 redrawn in direct terms: pedestrians counted in extreme heat per 100 in a usual hour.

Usage: python3 analysis/plot_canopy_direct.py <melbourne_final_dir> <out_dir>

Reads the saved model outputs (no refitting):
  reviewer/R1_canopy_curve.csv  spline curve of the heat effect by footpath canopy (% change, 95% CI)
  R4_canopy_bands.csv           canopy-group estimates (loss %, 95% CI)
  reviewer/R1_cutpoints.csv     below-cut-point vs other footpaths (log-points, 95% CI)
Panel a: 100 + % change = pedestrians counted in an extreme-heat hour for every 100 in a usual (matched) hour.
Panel b: log-points converted to % difference: how many fewer pedestrians footpaths below each cut-off had in
extreme heat, compared with other footpaths (each relative to its own usual hour).
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RES, OUT = sys.argv[1:3]
os.makedirs(OUT, exist_ok=True)
curve = pd.read_csv(f"{RES}/reviewer/R1_canopy_curve.csv")
bands = pd.read_csv(f"{RES}/R4_canopy_bands.csv")
cuts = pd.read_csv(f"{RES}/reviewer/R1_cutpoints.csv")

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": "#e3e3e3", "pdf.fonttype": 42, "axes.unicode_minus": False})
INK, MUTED, GRID, BARE, SHADE = "#1a1a1a", "#5f5f5f", "#e3e3e3", "#c08a00", "#00805a"
fig = plt.figure(figsize=(190 / 25.4, 95 / 25.4))
gs = fig.add_gridspec(1, 2, width_ratios=[1.6, 1], wspace=0.35)
a = fig.add_subplot(gs[0, 0]); cp = fig.add_subplot(gs[0, 1])

# panel a
a.axhline(100, color="#9a9a9a", lw=0.8, ls="--")
a.text(64, 99.2, "Usual hour = 100", ha="right", va="top", fontsize=7, color=MUTED)
a.fill_between(curve.canopy, 100 + curve.lo, 100 + curve.hi, color=SHADE, alpha=0.18, lw=0)
a.plot(curve.canopy, 100 + curve.pct, color=SHADE, lw=2, label="Smooth fit (spline), 95% CI")
mids = {"0-5": 2.5, "5-10": 7.5, "10-20": 15, "20-30": 25, "30+": 40}
for rr in bands.itertuples():
    xm = mids[rr.band]
    a.errorbar(xm, 100 - rr.loss, yerr=[[rr.hi - rr.loss], [rr.loss - rr.lo]], fmt="o", ms=4,
               color=BARE if xm < 10 else INK, elinewidth=1, capsize=0, zorder=3)
a.errorbar([], [], fmt="o", ms=4, color=INK, label="Canopy groups (Table 3)")
y0 = 100 + curve.loc[curve.canopy == 0, "pct"].iloc[0]
y20 = 100 + curve.loc[curve.canopy == 20, "pct"].iloc[0]
a.text(0.8, 77.5, f"No canopy: {y0:.0f}", fontsize=8, fontweight="bold", color=BARE)
a.text(20, y20 + 4.4, f"20% canopy: {y20:.0f}", ha="center", fontsize=8, fontweight="bold", color=SHADE)
a.set_ylim(76, 103); a.set_xlim(0, 65)
a.set_ylabel("Pedestrians counted in an extreme-heat hour\n(per 100 in a usual hour)", color=MUTED)
a.set_xlabel("Tree canopy over the counted footpath, 2021 (%)", color=MUTED)
a.legend(frameon=False, loc="lower right", fontsize=7)
a.set_title("a  Pedestrians in extreme heat, by footpath canopy", loc="left", fontweight="bold",
            color=INK, fontsize=8.5)

# panel b
pct = 100 * (np.exp(cuts.est / 100) - 1)
lo, hi = 100 * (np.exp(cuts.lo / 100) - 1), 100 * (np.exp(cuts.hi / 100) - 1)
yy = np.arange(len(cuts))[::-1]
cp.errorbar(pct, yy, xerr=[pct - lo, hi - pct], fmt="o", color=BARE, ms=5, elinewidth=1.3, capsize=0)
for i, r in enumerate(cuts.itertuples()):
    cp.text(0.9, yy[i], f"{abs(pct.iloc[i]):.0f}% fewer\n(p = {r.p:.3f}, n = {r.n_below})",
            va="center", fontsize=6.6, color=INK)
cp.set_yticks(yy, [f"Below {k}%" for k in cuts.cut])
cp.axvline(0, color="#e6e6e6", lw=0.5, zorder=0); cp.set_xlim(-11, 9.5)
cp.set_xlabel("Pedestrians in extreme heat, compared with\nfootpaths with more canopy (%)", color=MUTED)
cp.set_title("b  Low-canopy footpaths, by cut-off", loc="left", fontweight="bold",
             color=INK, fontsize=8.5)
for ax in (a, cp):
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(length=0, colors=MUTED)
a.grid(axis="y", color=GRID, lw=0.5)
fig.savefig(f"{OUT}/Fig4_canopy_direct.png", dpi=600, facecolor="white", bbox_inches="tight")
fig.savefig(f"{OUT}/Fig4_canopy_direct.pdf", facecolor="white", bbox_inches="tight")
print("saved", flush=True)
