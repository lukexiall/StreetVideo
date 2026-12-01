"""Journal-style figures (Sustainable Cities and Society) and the graphical abstract, redrawn from result CSVs.

Usage: python3 analysis/publication_figures.py <melbourne_final_dir> <out_dir>

Figures are 190 mm wide (double column), 8-9 pt text, saved as vector PDF and 600 dpi PNG.
Graphical abstract: 13 x 5 cm at 2656 x 1062 px (Elsevier minimum 1328 x 531 px).
Colours: bare #c08a00 / shaded #00805a (validated: CVD dE >= 11, normal dE >= 20).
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
MM = 1 / 25.4
INK, MUTED, GRID, NEUT = "#1a1a1a", "#5f5f5f", "#e3e3e3", "#4a4a4a"
BARE, SHADE = "#c08a00", "#00805a"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.titlesize": 9, "axes.labelsize": 8,
                     "xtick.labelsize": 7.5, "ytick.labelsize": 7.5, "axes.edgecolor": GRID, "axes.linewidth": 0.6,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.labelcolor": MUTED, "pdf.fonttype": 42})


def style(ax, grid="y"):
    ax.grid(axis=grid, color=GRID, lw=0.5); ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(length=0)


def title(ax, letter, text):
    ax.set_title(f"{letter}  {text}", loc="left", fontweight="bold", color=INK, pad=6)


def save(fig, name):
    fig.savefig(f"{OUT}/{name}.pdf", facecolor="white")
    fig.savefig(f"{OUT}/{name}.png", dpi=600, facecolor="white")
    plt.close(fig)
    print("saved", name, flush=True)


BAND_LAB = {"25_30": "25–30 °C", "30_35": "30–35 °C", "ge35": "≥ 35 °C"}

# ---- Figure 2: temperature bands and trend ---------------------------------------------------
r2 = pd.read_csv(f"{RES}/R2_temperature_bands_all_years.csv")
r3 = pd.read_csv(f"{RES}/R3_trend_bands.csv")
fig, (a, b) = plt.subplots(1, 2, figsize=(190 * MM, 72 * MM), gridspec_kw={"width_ratios": [1, 1.5]})
x = np.arange(len(r2))
a.errorbar(x, r2.pct, yerr=[r2.pct - r2.lo, r2.hi - r2.pct], fmt="o", color=NEUT, ms=5, capsize=0, elinewidth=1.4)
for xi, v in zip(x, r2.pct):
    a.text(xi + 0.12, v, f"{v:.1f}%".replace("-", "−"), va="center", color=INK, fontsize=7.5)
a.set_xticks(x, [BAND_LAB[k] for k in r2.band]); a.set_xlim(-0.5, 2.7)
a.axhline(0, color="#9a9a9a", lw=0.6); a.set_ylim(-36, 2)
a.set_ylabel("Change in hourly count vs < 25 °C (%)")
style(a); title(a, "a", "By temperature, 100 sensors")

periods = ["2009-2014", "2015-2019", "2022-2026"]
pshade = ["#b9b9b9", "#7d7d7d", "#262626"]
for k, (per, col) in enumerate(zip(periods, pshade)):
    d = r3[r3.period == per].set_index("band").loc[["25_30", "30_35", "ge35"]]
    xx = np.arange(3) + (k - 1) * 0.22
    b.errorbar(xx, d.pct, yerr=[d.pct - d.lo, d.hi - d.pct], fmt="o", color=col, ms=4.5, capsize=0, elinewidth=1.2,
               label=per.replace("-", "–"))
d = r3[(r3.band == "ge35")].set_index("period")
for k, per in enumerate(periods):
    b.text(2 + (k - 1) * 0.22, d.loc[per, "lo"] - 1.2, f"{d.loc[per, 'pct']:.0f}".replace("-", "−"), ha="center", va="top", fontsize=7, color=INK)
b.set_xticks(range(3), [BAND_LAB[k] for k in ["25_30", "30_35", "ge35"]])
b.axhline(0, color="#9a9a9a", lw=0.6); b.set_ylim(-48, 2)
b.legend(frameon=False, loc="lower left", fontsize=7.5, title="Same 25 sensors", title_fontsize=7.5)
style(b); title(b, "b", "Over time, same 25 sensors")
fig.tight_layout(w_pad=2.5)
save(fig, "Fig2_temperature_trend")

# ---- Figure 3: canopy bands ----------------------------------------------------------------
r4 = pd.read_csv(f"{RES}/R4_canopy_bands.csv")
fig, ax = plt.subplots(figsize=(140 * MM, 72 * MM))
x = np.arange(len(r4))
cols = [BARE if bnd in ("0-5", "5-10") else SHADE for bnd in r4.band]
for xi, row, c in zip(x, r4.itertuples(), cols):
    ax.errorbar(xi, -row.loss, yerr=[[row.hi - row.loss], [row.loss - row.lo]], fmt="o", color=c, ms=5.5, capsize=0, elinewidth=1.5)
    ax.text(xi + 0.13, -row.loss, f"−{row.loss:.1f}%", va="center", fontsize=7.5, color=INK)
    p = row.p_vs_bare
    if pd.notna(p):
        ax.text(xi, -row.hi - 0.7, f"p = {p:.3f}", ha="center", va="top", fontsize=6.8, color=MUTED)
ax.set_xticks(x, [f"{bnd.replace('-', '–')}%\n(n = {n})" for bnd, n in zip(r4.band.str.replace("30+", "30+", regex=False), r4.sensors)])
ax.axhline(0, color="#9a9a9a", lw=0.6); ax.set_ylim(-25.5, 0.5); ax.set_xlim(-0.5, len(r4) - 0.3)
ax.set_ylabel("Change in hourly count, extreme heat (%)")
ax.set_xlabel("Tree canopy on the counted footpath (2021)")
ax.text(0.5, -24.3, "Bare (< 10%)", color=BARE, ha="center", fontsize=7.5, fontweight="bold")
ax.text(3, -24.3, "Shaded (10%+)", color=SHADE, ha="center", fontsize=7.5, fontweight="bold")
style(ax); title(ax, "", "Extreme-heat loss by footpath tree canopy (p vs 0–5%)")
fig.tight_layout()
save(fig, "Fig3_canopy_bands")

# ---- Figure 4: when shade helps --------------------------------------------------------------
sw = pd.read_csv(f"{RES}/shade_when/shade_when.csv")
st = pd.read_csv(f"{RES}/shade_when/shade_by_temperature.csv")
fig, (a, b) = plt.subplots(1, 2, figsize=(190 * MM, 70 * MM), gridspec_kw={"width_ratios": [3, 5]})


def pairs(ax, labs, bare, shade, p):
    x = np.arange(len(labs))
    ax.bar(x - 0.19, bare, 0.36, color=BARE, label="Bare (< 10% canopy)")
    ax.bar(x + 0.19, shade, 0.36, color=SHADE, label="Shaded (10%+)")
    for xi, bv, sv, pv in zip(x, bare, shade, p):
        ax.text(xi - 0.19, bv + 0.4, f"{bv:.0f}", ha="center", fontsize=7, color=INK)
        ax.text(xi + 0.19, sv + 0.4, f"{sv:.0f}", ha="center", fontsize=7, color=INK)
        ax.text(xi, max(bv, sv) + 2.6, f"p = {pv:.2f}" if pv >= 0.01 else f"p = {pv:.3f}", ha="center", fontsize=6.6, color=MUTED)
    ax.set_xticks(x, labs)
    ax.set_ylim(0, max(bare.max(), shade.max()) + 6)
    style(ax)


pairs(a, ["25–30 °C", "30–35 °C", "≥ 35 °C"], st.bare_loss.values, st.shaded_loss.values, st.p_gap.values)
a.set_ylabel("Fewer walkers per 100 usual (%)")
title(a, "a", "By temperature")
s2 = sw.iloc[1:]
pairs(b, ["Weekday", "Weekend", "Morning\n08–11", "Midday\n12–15", "Afternoon\n16–18"],
      s2.bare_loss.values, s2.shaded_loss.values, s2.p_gap.values)
b.legend(frameon=False, loc="upper right", fontsize=7.5)
title(b, "b", "Extreme-heat hours, by time")
fig.tight_layout(w_pad=2.5)
save(fig, "Fig4_shade_when")

# ---- Graphical abstract --------------------------------------------------------------------
r1 = pd.read_csv(f"{RES}/results_summary.csv")
fig = plt.figure(figsize=(130 * MM, 52 * MM))
fig.text(0.03, 0.92, "Heat, tree shade and walking in Melbourne", fontsize=10.5, fontweight="bold", color=INK, va="top")
fig.text(0.03, 0.835, "100 pedestrian sensors · hourly counts 2009–2026 · matched within sensor, month, weekday and hour",
         fontsize=6.3, color=MUTED, va="top")
# panel 1: temperature bands as "of every 100"
ax1 = fig.add_axes([0.05, 0.25, 0.38, 0.40])
vals = 100 + r2.pct.values
ax1.bar(range(3), 100 - vals, 0.6, color=NEUT)
for i, v in enumerate(100 - vals):
    ax1.text(i, v + 1.2, f"{v:.0f}", ha="center", fontsize=8, fontweight="bold", color=INK)
ax1.set_xticks(range(3), ["25–30 °C", "30–35 °C", "≥ 35 °C"], fontsize=6.8)
ax1.set_yticks([]); ax1.set_ylim(0, 40)
style(ax1); ax1.grid(False); ax1.spines["left"].set_visible(False)
ax1.set_title("Hotter = fewer walkers\nof every 100, how many stay away", fontsize=7.3, color=INK, loc="left")
# panel 2: bare vs shaded
ax2 = fig.add_axes([0.57, 0.25, 0.38, 0.40])
bare_v = r4.loc[r4.band == "0-5", "loss"].iloc[0]
sh_v = r4.loc[r4.band == "10-20", "loss"].iloc[0]
ax2.bar([0, 1], [bare_v, sh_v], 0.6, color=[BARE, SHADE])
for i, v in enumerate([bare_v, sh_v]):
    ax2.text(i, v + 0.6, f"{v:.0f}", ha="center", fontsize=8, fontweight="bold", color=INK)
ax2.set_xticks([0, 1], ["Bare footpath\n(0–5% canopy)", "Some shade\n(10–20%)"], fontsize=6.8)
ax2.set_yticks([]); ax2.set_ylim(0, 20)
style(ax2); ax2.grid(False); ax2.spines["left"].set_visible(False)
ax2.set_title("In extreme heat, shade keeps people\nof every 100, how many stay away", fontsize=7.3, color=INK, loc="left")
fig.text(0.97, 0.025, "The first 10% of canopy does most of the work; the gap is largest at midday and at weekends.",
         fontsize=6.2, color=MUTED, ha="right")
fig.savefig(f"{OUT}/graphical_abstract.png", dpi=520, facecolor="white")
fig.savefig(f"{OUT}/graphical_abstract.pdf", facecolor="white")
print("saved graphical_abstract", flush=True)
