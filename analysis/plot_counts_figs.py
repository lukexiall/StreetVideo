"""Figures 2 and 3 in count terms (change in hourly pedestrian counts, %), for the manuscript.

Usage: python3 analysis/plot_counts_figs.py <melbourne_final_dir> <out_dir>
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
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
INK, MUTED, GRID = "#1a1a1a", "#5f5f5f", "#e3e3e3"
LAB = {"25_30": "25–30 °C", "30_35": "30–35 °C", "ge35": "≥ 35 °C"}


def style(ax):
    ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True); ax.tick_params(length=0, colors=MUTED)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(GRID)
    ax.axhline(0, color="#9a9a9a", lw=0.7)


r2 = pd.read_csv(f"{RES}/R2_temperature_bands_all_years.csv")
fig, ax = plt.subplots(figsize=(6.2, 3.6))
x = np.arange(len(r2))
ax.errorbar(x, r2.pct, yerr=[r2.pct - r2.lo, r2.hi - r2.pct], fmt="o", color="#4a4a4a", ms=6, elinewidth=1.6, capsize=0)
for xi, v in zip(x, r2.pct):
    ax.text(xi + 0.1, v, f"{v:.1f}%".replace("-", "−"), va="center", color=INK, fontsize=9)
ax.set_xticks(x, [LAB[b] for b in r2.band]); ax.set_xlim(-0.5, 2.7); ax.set_ylim(-36, 2)
ax.set_ylabel("Change in hourly pedestrian count (%)\nvs hours below 25 °C", color=MUTED)
style(ax)
fig.tight_layout(); fig.savefig(f"{OUT}/fig2_counts_by_temperature.png", dpi=600, facecolor="white"); fig.savefig(f"{OUT}/fig2_counts_by_temperature.pdf", facecolor="white")

# pooled model (same as Table 2): band x period estimates from analysis/trend_pooled_bands.py
r3 = pd.read_csv(f"{RES}/trend_pooled/pooled_band_period.csv")
fig, ax = plt.subplots(figsize=(6.8, 3.8))
cols = {"2009-2014": "#b9b9b9", "2015-2019": "#7d7d7d", "2022-2026": "#262626"}
for k, (per, col) in enumerate(cols.items()):
    d = r3[r3.period == per].set_index("band").loc[["25_30", "30_35", "ge35"]]
    xx = np.arange(3) + (k - 1) * 0.22
    ax.errorbar(xx, d.pct, yerr=[d.pct - d.lo, d.hi - d.pct], fmt="o", color=col, ms=5, elinewidth=1.3, capsize=0,
                label=per.replace("-", "–"))
    ax.text(xx[-1], d.lo.iloc[-1] - 1.2, f"{d.pct.iloc[-1]:.0f}%".replace("-", "−"), ha="center", va="top", fontsize=8, color=INK)
ax.set_xticks(range(3), [LAB[b] for b in ["25_30", "30_35", "ge35"]]); ax.set_ylim(-48, 2)
ax.set_ylabel("Change in hourly pedestrian count (%)\nvs hours below 25 °C", color=MUTED)
ax.legend(frameon=False, loc="lower left", title="Same 25 sensors", title_fontsize=8, fontsize=8)
style(ax)
fig.tight_layout(); fig.savefig(f"{OUT}/fig3_counts_trend.png", dpi=600, facecolor="white"); fig.savefig(f"{OUT}/fig3_counts_trend.pdf", facecolor="white")
print("saved")
