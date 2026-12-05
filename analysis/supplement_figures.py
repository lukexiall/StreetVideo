"""Supplementary Figures S1-S4, redrawn with neutral labels for the journal submission.

Usage: python3 analysis/supplement_figures.py <spec_curve_csv> <out_dir>

Figures S1, S2 and S4 plot the estimates reported in the supplementary tables (values copied below from the model
outputs behind Tables S9, S16 and S23); Figure S3 is drawn from spec_curve.csv written by analysis/spec_curve.py.
Font: Liberation Sans (metric-compatible with Arial). No titles inside the figures; captions carry the titles.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SPEC, OUT = sys.argv[1:3]
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": "Liberation Sans", "font.size": 10})
INK, MUTED, GRID, BARE, SHADE = "#1a1a1a", "#5f5f5f", "#e3e3e3", "#c08a00", "#1f8a5b"


def clean(ax):
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=MUTED)


def paired(ax, labels, bare, shaded, notes, ymax):
    x = np.arange(len(labels))
    w = 0.38
    ax.bar(x - w / 2, bare, w, color=BARE, label="Bare footpath (< 10% canopy)")
    ax.bar(x + w / 2, shaded, w, color=SHADE, label="Shaded footpath (10% or more)")
    for i in range(len(x)):
        ax.text(x[i] - w / 2, bare[i] + 0.4, f"{bare[i]:.1f}", ha="center", fontsize=9, color=INK)
        ax.text(x[i] + w / 2, shaded[i] + 0.4, f"{shaded[i]:.1f}", ha="center", fontsize=9, color=INK)
        ax.text(x[i], max(bare[i], shaded[i]) + 0.075 * ymax, notes[i], ha="center", fontsize=8.5, color=MUTED, linespacing=1.1)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, ymax)
    clean(ax)


# Figure S1: gap by temperature band and by time in extreme-heat hours (Table S9)
fig, (a, b) = plt.subplots(1, 2, figsize=(180 / 25.4, 90 / 25.4), gridspec_kw={"width_ratios": [3, 5]})
paired(a, ["25–30 °C", "30–35 °C", "≥ 35 °C"], [5.9, 16.6, 32.5], [5.0, 13.2, 29.0],
       ["gap 0.9\np = 0.21", "gap 3.4\np = 0.031", "gap 3.5\np = 0.16"], 42)
a.set_ylabel("Fewer pedestrians per 100\nin a usual hour", color=MUTED)
a.set_title("a  By temperature band", loc="left", fontsize=10, color=INK)
paired(b, ["Weekday", "Weekend", "Morning\n08–11", "Midday\n12–15", "Afternoon\n16–18"],
       [12.6, 21.0, 6.6, 18.7, 15.6], [9.4, 16.9, 5.4, 14.3, 11.8],
       ["gap 3.1\np = 0.010", "gap 4.1\np = 0.011", "gap 1.2\np = 0.083", "gap 4.4\np = 0.016", "gap 3.8\np = 0.001"], 28)
b.set_title("b  Extreme-heat hours, by time", loc="left", fontsize=10, color=INK)
h, l = b.get_legend_handles_labels()
fig.legend(h, l, frameon=False, fontsize=8.5, loc="lower center", ncol=2)
fig.tight_layout(rect=(0, 0.07, 1, 1))
fig.savefig(f"{OUT}/FigS1_gap_by_temperature_and_time.png", dpi=600, facecolor="white")
fig.savefig(f"{OUT}/FigS1_gap_by_temperature_and_time.pdf", facecolor="white")
plt.close(fig)

# Figure S2: sun test (Table S16)
fig, a = plt.subplots(figsize=(150 / 25.4, 80 / 25.4))
paired(a, ["Cloudy", "Partly sunny", "Sunny"], [7.3, 14.2, 20.4], [5.3, 10.5, 16.3],
       ["gap 2.0, p = 0.015", "gap 3.7, p = 0.001", "gap 4.1, p = 0.087"], 26)
a.set_ylabel("Fewer pedestrians per 100\nin a usual hour", color=MUTED)
a.set_xlabel("Extreme-heat hours, thirds of direct solar radiation", color=MUTED)
a.legend(frameon=False, fontsize=8.5, loc="upper left")
fig.tight_layout()
fig.savefig(f"{OUT}/FigS2_sun_test.png", dpi=600, facecolor="white")
fig.savefig(f"{OUT}/FigS2_sun_test.pdf", facecolor="white")
plt.close(fig)

# Figure S3: specification curve
res = pd.read_csv(SPEC).sort_values("est").reset_index(drop=True)
fig, (a, b) = plt.subplots(2, 1, figsize=(180 / 25.4, 130 / 25.4), sharex=True, gridspec_kw={"height_ratios": [1.3, 1]})
x = np.arange(len(res))
sig = (res.p < 0.05).values
a.vlines(x, res.lo, res.hi, color=np.where(sig, BARE, "#b5b5b5"), lw=0.9)
a.scatter(x, res.est, s=9, color=np.where(sig, BARE, "#8a8a8a"), zorder=3)
a.axhline(0, color="#9a9a9a", lw=0.6)
main = res[(res.heat == "P90") & (res.year == 2021) & (res.measure == "segment") & (res.cut == 10) & (res.controls == "base")].index
a.scatter(main, res.loc[main, "est"], s=40, facecolor="none", edgecolor=INK, lw=1.1, zorder=4)
a.set_ylabel("Bare minus shaded footpaths\nin extreme heat (log-points)", color=MUTED)
clean(a)
rowsdef = [("Heat P90", res.heat == "P90"), ("Heat P95", res.heat == "P95"), ("Canopy 2021", res.year == 2021),
           ("Canopy 2018", res.year == 2018), ("Segment", res.measure == "segment"), ("Within 25 m", res.measure == "25 m"),
           ("Within 50 m", res.measure == "50 m"), ("Bare < 5%", res.cut == 5), ("Bare < 10%", res.cut == 10),
           ("Bare < 15%", res.cut == 15), ("Bare < 20%", res.cut == 20), ("Base controls", res.controls == "base"),
           ("+ 5D and building shade", res.controls == "5D")]
ys, labels = [], []
for i, (lab, mask) in enumerate(rowsdef):
    yy = len(rowsdef) - i
    b.scatter(x[mask.values], np.full(mask.sum(), yy), s=4, marker="s", color=INK)
    ys.append(yy)
    labels.append(lab)
b.set_yticks(ys, labels, fontsize=8)
b.set_xticks([])
for sp in ("top", "right", "bottom"):
    b.spines[sp].set_visible(False)
b.tick_params(length=0, colors=MUTED)
fig.tight_layout(h_pad=0.4)
fig.savefig(f"{OUT}/FigS3_specification_curve.png", dpi=600, facecolor="white")
fig.savefig(f"{OUT}/FigS3_specification_curve.pdf", facecolor="white")
plt.close(fig)

# Figure S4: uniform-warming scenarios (Table S23)
sc = ["Today", "+1 °C", "+1.5 °C", "+2 °C", "+3 °C"]
fewer = [2.55, 3.15, 3.50, 3.87, 4.74]
extra = [164, 200, 220, 242, 291]
fig, (a, b) = plt.subplots(1, 2, figsize=(180 / 25.4, 75 / 25.4))
a.bar(sc, fewer, color="#4a4a4a", width=0.6)
for i, v in enumerate(fewer):
    a.text(i, v + 0.08, f"{v:.2f} M", ha="center", fontsize=9, color=INK)
a.set_ylabel("Fewer counted passes per summer\n(million, 100 sensors)", color=MUTED)
a.set_title("a  Fewer counted passes in hot hours", loc="left", fontsize=10, color=INK)
a.set_ylim(0, 5.5)
clean(a)
b.bar(sc, extra, color=SHADE, width=0.6)
for i, v in enumerate(extra):
    b.text(i, v + 5, f"{v} k", ha="center", fontsize=9, color=INK)
b.set_ylabel("Extra counted passes per summer\n(thousand)", color=MUTED)
b.set_title("b  If the 35 bare footpaths had 10% canopy", loc="left", fontsize=10, color=INK)
b.set_ylim(0, 340)
clean(b)
fig.tight_layout()
fig.savefig(f"{OUT}/FigS4_warming_scenarios.png", dpi=600, facecolor="white")
fig.savefig(f"{OUT}/FigS4_warming_scenarios.pdf", facecolor="white")
plt.close(fig)
print("saved", flush=True)
