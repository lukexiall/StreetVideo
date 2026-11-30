"""Simple version of the rough three-city canopy check: grouped bars per city.

Usage: python3 analysis/plot_canopy_three_cities_simple.py <canopy_three_cities.csv> <out_dir>
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

D, OUT = sys.argv[1], sys.argv[2]
d = pd.read_csv(D)
d["grp"] = np.where(d.esa_tree_50m < 10, "few", "more")
s = d.groupby(["city", "grp"]).agg(n=("sensor", "size"), loss=("heat_loss_pct", "mean")).reset_index()
cities = ["Melbourne", "Sydney", "Brisbane"]
font_manager.fontManager.addfont("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
INK, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
COL = {"few": "#b6d5f8", "more": "#1757ac"}
T = {"en": dict(city={"Melbourne": "Melbourne", "Sydney": "Sydney", "Brisbane": "Brisbane"},
                grp={"few": "Few trees (under 10%)", "more": "More trees (10% or more)"},
                y="Fewer pedestrians in extreme heat (%)", n="{} sensors",
                note="Tree cover from satellite (10 m pixels), which misses many street trees. Sydney and Brisbane have very few sensors in the 'more trees' group, so no conclusion is possible."),
     "zh": dict(city={"Melbourne": "墨尔本", "Sydney": "悉尼", "Brisbane": "布里斯班"},
                grp={"few": "树少（低于 10%）", "more": "树多（10% 以上）"},
                y="极端高温时行人减少（%）", n="{} 个传感器",
                note="树木覆盖来自卫星图（10 米格子），很多行道树拍不出来。悉尼和布里斯班“树多”的传感器太少，无法下结论。")}
for lang, L in T.items():
    plt.rcParams.update({"font.family": "WenQuanYi Zen Hei" if lang == "zh" else "DejaVu Sans", "font.size": 14,
                         "axes.unicode_minus": False})
    fig, ax = plt.subplots(figsize=(10, 6))
    x = np.arange(len(cities))
    for k, g in enumerate(["few", "more"]):
        vals = [s[(s.city == c) & (s.grp == g)] for c in cities]
        h = [v.loss.iloc[0] if len(v) else 0 for v in vals]
        n = [int(v.n.iloc[0]) if len(v) else 0 for v in vals]
        xs = x + (k - 0.5) * 0.36
        ax.bar(xs, h, width=0.34, color=COL[g], edgecolor="white", linewidth=2, label=L["grp"][g])
        for xi, hi, ni in zip(xs, h, n):
            ax.text(xi, hi + 0.3, f"{hi:.0f}%", ha="center", color=INK, fontsize=15, fontweight="bold")
            ax.text(xi, hi + 1.4, L["n"].format(ni), ha="center", color=MUTED, fontsize=11)
    ax.set_xticks(x)
    ax.set_xticklabels([L["city"][c] for c in cities], color=INK, fontsize=15)
    ax.set_ylabel(L["y"], color=MUTED, fontsize=13)
    ax.set_ylim(0, 18)
    ax.legend(frameon=False, loc="upper right")
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0)
    fig.text(0.01, 0.015, L["note"], color=MUTED, fontsize=10.5, wrap=True)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(f"{OUT}/canopy_three_cities_simple_{lang}.png", dpi=200, facecolor="white")
    plt.close(fig)
print(s.round(1).to_string(index=False))
