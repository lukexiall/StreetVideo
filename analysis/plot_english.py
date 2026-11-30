"""English versions of the result figures, for slides.

Usage: python3 analysis/plot_english.py <analysis_output_dir> <out_dir>
Reads: v2_footpath_controls/model_results.csv, cities/temperature_bands_melbourne_2022plus.csv,
cities/temperature_bands_by_city.csv, cities/like_for_like_bands.csv, melbourne_trend/trend_bands.csv
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

A, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13, "axes.unicode_minus": False})
INK, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
BANDS, BLAB = ["25_30", "30_35", "ge35"], ["25–30 °C", "30–35 °C", "≥35 °C"]


def style(ax, grid_axis="y"):
    ax.grid(axis=grid_axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0)


def bands_plot(ax, series, ylabel=True):
    n = len(series)
    for j, (g, lab, col) in enumerate(series):
        g = g.set_index("band").loc[BANDS]
        x = np.arange(3) + (j - (n - 1) / 2) * 0.2
        pct = 100 * (np.exp(g.est) - 1)
        lo, hi = 100 * (np.exp(g.est - 1.96 * g.se) - 1), 100 * (np.exp(g.est + 1.96 * g.se) - 1)
        ax.vlines(x, lo, hi, color=col, lw=2.2)
        ax.plot(x, pct, "o", ms=9, color=col, mec="white", mew=2, label=lab)
        ax.text(x[-1] + 0.07, pct.iloc[-1], f"{pct.iloc[-1]:.0f}%", va="center", color=INK, fontsize=12)
    ax.axhline(0, color=MUTED, lw=1)
    ax.set_xticks(range(3))
    ax.set_xticklabels(BLAB, color=INK)
    ax.set_xlim(-0.5, 2.65)
    ax.set_ylim(-48, 5)
    if ylabel:
        ax.set_ylabel("Change in hourly pedestrian count (%)\nvs. hours below 25 °C", color=MUTED, fontsize=12)
    ax.legend(frameon=False, loc="lower left", fontsize=12)
    style(ax)


def save(fig, name):
    fig.savefig(f"{OUT}/{name}", dpi=200, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print("saved", name)


# 1. three cities, absolute temperature bands
b = pd.concat([pd.read_csv(f"{A}/cities/temperature_bands_melbourne_2022plus.csv"),
               pd.read_csv(f"{A}/cities/temperature_bands_by_city.csv").query("city != 'Melbourne'")])
fig, ax = plt.subplots(figsize=(10, 6))
bands_plot(ax, [(b[b.city == "Melbourne 2022+"], "Melbourne (100 sensors, 2022+)", BLUE),
                (b[b.city == "Sydney"], "Sydney (4 sensors)", ORANGE),
                (b[b.city == "Brisbane"], "Brisbane (15 sensors)", AQUA)])
save(fig, "fig_three_cities.png")

# 2. like-for-like
d = pd.read_csv(f"{A}/cities/like_for_like_bands.csv")
fig, (a1, a2) = plt.subplots(1, 2, figsize=(14, 6), sharey=True)
bands_plot(a1, [(d[d.group == "Melbourne Bourke St Mall (2022+)"], "Melbourne Bourke St Mall (2)", BLUE),
                (d[d.group == "Brisbane Queen St Mall"], "Brisbane Queen St Mall (6)", AQUA)])
a1.set_title("Main pedestrian shopping streets", loc="left", color=INK, fontsize=15, fontweight="bold")
bands_plot(a2, [(d[d.group == "Melbourne busy CBD streets (2022+)"], "Melbourne busy CBD streets (28)", BLUE),
                (d[d.group == "Sydney CBD (4 sensors)"], "Sydney CBD (4)", ORANGE),
                (d[d.group == "Brisbane Edward/Charlotte St"], "Brisbane Edward/Charlotte St (1)", AQUA)], ylabel=False)
a2.set_title("Busy CBD main streets", loc="left", color=INK, fontsize=15, fontweight="bold")
save(fig, "fig_like_for_like.png")

# 3. Melbourne trend (balanced panel)
t = pd.read_csv(f"{A}/melbourne_trend/trend_bands.csv").query("panel == 'balanced'")
fig, ax = plt.subplots(figsize=(10, 6))
bands_plot(ax, [(t[t.period == "2009-2014"], "2009–2014", "#84b9f3"),
                (t[t.period == "2015-2019"], "2015–2019", BLUE),
                (t[t.period == "2022-2026"], "2022–2026", "#0f4a96")])
save(fig, "fig_trend.png")

# 4. canopy interaction across measures
r = pd.read_csv(f"{A}/v2_footpath_controls/model_results.csv")
rows = [("Main: counted-side footpath, segment", "M3 M2 + heat x cafes, buildings", "heat:fp_seg", True),
        ("Same, without cafe/building controls", "M2 heat x footpath canopy (segment)", "heat:fp_seg", False),
        ("Same, commercial sensors only", "M4 M3, commercial only", "heat:fp_seg", False),
        ("Same-side footpath within 25 m", "R1 same-side footpath 25 m", "heat:fp_25", False),
        ("Same-side footpath within 50 m", "R2 same-side footpath 50 m", "heat:fp_50", False),
        ("Both-sides footpath within 50 m", "R3 both-sides footpath 50 m", "heat:fp_both50", False),
        ("50 m circle, all canopy", "R4 plain 50 m circle", "heat:circle50", False),
        ("Main measure, 2018 canopy map", "R5 segment footpath, 2018 map", "heat:fp_seg_2018", False)]
fig, ax = plt.subplots(figsize=(11, 6.2))
for i, (lab, m, term, main) in enumerate(rows):
    x = r[(r.model == m) & (r.term == term)].iloc[0]
    y = len(rows) - 1 - i
    col = BLUE if main else MUTED
    ax.plot([100 * (x.Estimate - 1.96 * x["Std. Error"]), 100 * (x.Estimate + 1.96 * x["Std. Error"])], [y, y],
            color=col, lw=2.2, solid_capstyle="round")
    ax.plot(100 * x.Estimate, y, "o", ms=9 if main else 7, color=col, mec="white", mew=2)
    ax.text(4.6, y, f"{100 * x.Estimate:+.1f}   p = {x['Pr(>|t|)']:.2f}", va="center", color=INK if main else MUTED, fontsize=12)
ax.set_yticks(range(len(rows)))
ax.set_yticklabels([x[0] for x in rows][::-1], color=INK)
ax.get_yticklabels()[-1].set_fontweight("bold")
ax.axvline(0, color=MUTED, lw=1)
ax.set_xlim(-2, 6.6)
ax.set_xticks([-2, 0, 2, 4])
ax.set_xlabel("Smaller heat loss per +10 points of canopy (percentage points)", color=MUTED, fontsize=12)
style(ax, "x")
save(fig, "fig_canopy.png")
