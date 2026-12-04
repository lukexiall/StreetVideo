"""Figure 5 redrawn in direct terms: pedestrians counted per 100 in an hour below 22 degC, by temperature.

Usage: python3 analysis/plot_dose_direct.py <dose_response_dir> <out_dir>

Reads dose_response.csv (written by dose_response.py; no refitting) and plots 100 + % change for bare (< 10% canopy)
and shaded (10%+) footpaths, 2 degC bins, with 95% CIs.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

IN, OUT = sys.argv[1:3]
os.makedirs(OUT, exist_ok=True)
res = pd.read_csv(f"{IN}/dose_response.csv")
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": "#e3e3e3", "pdf.fonttype": 42})
INK, MUTED, GRID, BARE, SHADE = "#1a1a1a", "#5f5f5f", "#e3e3e3", "#c08a00", "#00805a"
fig, ax = plt.subplots(figsize=(140 / 25.4, 85 / 25.4))
x = np.r_[21, res.mid.values]
ax.axhline(100, color="#9a9a9a", lw=0.8, ls="--")
ax.text(x[-1] + 1.8, 101.2, "Below 22 °C = 100", ha="right", va="bottom", fontsize=7, color=MUTED)
for col, key, lab in [(SHADE, "shaded", "Shaded footpath (10%+ canopy)"), (BARE, "bare", "Bare footpath (< 10% canopy)")]:
    y = 100 + np.r_[0, res[key].values]
    lo, hi = 100 + np.r_[0, res[f"{key}_lo"].values], 100 + np.r_[0, res[f"{key}_hi"].values]
    ax.fill_between(x, lo, hi, color=col, alpha=0.18, lw=0)
    ax.plot(x, y, color=col, lw=2, marker="o", ms=4, label=lab)
    ax.text(x[-1] + 0.4, y[-1], f"{y[-1]:.0f}", color=col, va="center", fontsize=8.5, fontweight="bold")
ax.set_xlabel("Hourly air temperature (°C)", color=MUTED)
ax.set_ylabel("Pedestrians counted per hour\n(per 100 in an hour below 22 °C)", color=MUTED)
ax.set_xticks([21] + list(res.mid), ["<22"] + [f"{m:g}" for m in res.mid[:-1]] + ["38+"])
ax.set_xlim(20.5, x[-1] + 2)
ax.set_ylim(52, 104)
ax.legend(frameon=False, loc="lower left")
ax.grid(axis="y", color=GRID, lw=0.5); ax.set_axisbelow(True); ax.tick_params(length=0, colors=MUTED)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
ax.set_title("Fewer pedestrians as it gets hotter, fewest on bare footpaths", loc="left", fontweight="bold",
             color=INK, fontsize=9)
fig.tight_layout()
fig.savefig(f"{OUT}/Fig5_temperature_direct.png", dpi=600, facecolor="white")
fig.savefig(f"{OUT}/Fig5_temperature_direct.pdf", facecolor="white")
print("saved", flush=True)
