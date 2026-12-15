"""Supplementary Figures S1-S4, redrawn with neutral labels for the journal submission.

Usage: python3 analysis/supplement_figures.py <melbourne_final_dir> <out_dir>

All four figures read the model outputs directly:
  S1  shade_when/shade_by_temperature.csv and shade_when/shade_when.csv (analysis/shade_when.py; Table S8)
  S2  sun_test/sun_test.csv (analysis/sun_test.py; Table S11)
  S3  spec_curve/spec_curve.csv (analysis/spec_curve.py)
  S4  value_future/value_and_future.csv (analysis/value_and_future.py; Table S15)
Font: Liberation Sans (metric-compatible with Arial). No titles inside the figures; captions carry the titles.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RES, OUT = sys.argv[1:3]
SPEC = f"{RES}/spec_curve/spec_curve.csv"
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": "Liberation Sans", "font.size": 10, "axes.unicode_minus": False})
INK, MUTED, GRID, BARE, SHADE = "#1a1a1a", "#5f5f5f", "#e3e3e3", "#c08a00", "#1f8a5b"


def clean(ax):
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=MUTED)


def fp(p):
    r = round(p, 3)
    if r == 0:
        return "p < 0.001"
    return f"p = {p:.2f}" if p >= 0.1 else f"p = {r:.3f}"


def gaps(df, sep="\n"):
    return [f"gap {g:.1f}{sep}{fp(p)}" for g, p in zip(df.gap_points, df.p_gap)]


def paired(ax, labels, bare, shaded, notes, ymax):
    x = np.arange(len(labels))
    w = 0.38
    ax.bar(x - w / 2, bare, w, color=BARE, label="Low-canopy footpath (< 10% canopy)")
    ax.bar(x + w / 2, shaded, w, color=SHADE, label="Higher-canopy footpath (10% or more)")
    for i in range(len(x)):
        ax.text(x[i] - w / 2, bare[i] + 0.4, f"{bare[i]:.1f}", ha="center", fontsize=9, color=INK)
        ax.text(x[i] + w / 2, shaded[i] + 0.4, f"{shaded[i]:.1f}", ha="center", fontsize=9, color=INK)
        ax.text(x[i], max(bare[i], shaded[i]) + 0.075 * ymax, notes[i], ha="center", fontsize=8.5, color=MUTED, linespacing=1.1)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, ymax)
    clean(ax)


# Figure S1: gap by temperature band and by time in extreme-heat hours (Table S8)
fig, (a, b) = plt.subplots(1, 2, figsize=(180 / 25.4, 90 / 25.4), gridspec_kw={"width_ratios": [3, 5]})
tb = pd.read_csv(f"{RES}/shade_when/shade_by_temperature.csv").set_index("band").loc[["25-30 degC", "30-35 degC", "35 degC and above"]]
paired(a, ["25-30 °C", "30-35 °C", "≥ 35 °C"], tb.bare_loss.values, tb.shaded_loss.values, gaps(tb), 42)
a.set_ylabel("Fewer pedestrians per 100\nin a usual hour", color=MUTED)
a.set_title("a  By temperature band", loc="left", fontsize=10, color=INK)
tt = pd.read_csv(f"{RES}/shade_when/shade_when.csv").set_index("group").loc[["weekday", "weekend", "morning 08-11", "midday 12-15", "afternoon 16-18"]]
paired(b, ["Weekday", "Weekend", "Morning\n08-11", "Midday\n12-15", "Afternoon\n16-18"],
       tt.bare_loss.values, tt.shaded_loss.values, gaps(tt), 28)
b.set_title("b  Extreme-heat hours, by time", loc="left", fontsize=10, color=INK)
h, l = b.get_legend_handles_labels()
fig.legend(h, l, frameon=False, fontsize=8.5, loc="lower center", ncol=2)
fig.tight_layout(rect=(0, 0.07, 1, 1))
fig.savefig(f"{OUT}/FigS1_gap_by_temperature_and_time.png", dpi=600, facecolor="white")
fig.savefig(f"{OUT}/FigS1_gap_by_temperature_and_time.pdf", facecolor="white")
plt.close(fig)

# Figure S2: sun test (Table S11)
fig, a = plt.subplots(figsize=(150 / 25.4, 80 / 25.4))
st = pd.read_csv(f"{RES}/sun_test/sun_test.csv").set_index("sun").loc[["cloudy", "partly", "sunny"]]
paired(a, ["Cloudy", "Partly sunny", "Sunny"], st.bare_loss.values, st.shaded_loss.values, gaps(st, ", "), 26)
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
a.set_ylabel("Low-canopy minus higher-canopy\nfootpaths in extreme heat (log-points)", color=MUTED)
clean(a)
rowsdef = [("Heat P90", res.heat == "P90"), ("Heat P95", res.heat == "P95"), ("Canopy 2021", res.year == 2021),
           ("Canopy 2018", res.year == 2018), ("Segment", res.measure == "segment"), ("Within 25 m", res.measure == "25 m"),
           ("Within 50 m", res.measure == "50 m"), ("Cut-off < 5%", res.cut == 5), ("Cut-off < 10%", res.cut == 10),
           ("Cut-off < 15%", res.cut == 15), ("Cut-off < 20%", res.cut == 20), ("Base controls", res.controls == "base"),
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

# Figure S4: uniform-warming scenarios (Table S15)
sc = ["Today", "+1 °C", "+1.5 °C", "+2 °C", "+3 °C"]
vf = pd.read_csv(f"{RES}/value_future/value_and_future.csv").set_index("warming_degC").loc[[0.0, 1.0, 1.5, 2.0, 3.0]]
fewer = list(vf.passes_lost_per_season.values / 1e6)
fig, a = plt.subplots(figsize=(110 / 25.4, 75 / 25.4))
a.bar(sc, fewer, color="#4a4a4a", width=0.6)
for i, v in enumerate(fewer):
    a.text(i, v + 0.08, f"{v:.2f} M", ha="center", fontsize=9, color=INK)
a.set_ylabel("Fewer counted passes per summer\n(million, 100 sensors)", color=MUTED)
a.set_ylim(0, 5.5)
clean(a)
fig.tight_layout()
fig.savefig(f"{OUT}/FigS4_warming_scenarios.png", dpi=600, facecolor="white")
fig.savefig(f"{OUT}/FigS4_warming_scenarios.pdf", facecolor="white")
plt.close(fig)
print("saved", flush=True)
