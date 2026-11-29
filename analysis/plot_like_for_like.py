"""Figure: like-for-like street comparison by temperature band.

Usage: python3 analysis/plot_like_for_like.py <like_for_like_bands.csv> <out_png>
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

D, OUT = sys.argv[1], sys.argv[2]
font_manager.fontManager.addfont("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
plt.rcParams.update({"font.family": "WenQuanYi Zen Hei", "font.size": 11, "axes.unicode_minus": False})
INK, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"

d = pd.read_csv(D)
panels = [
    ("A  CBD 主购物步行街", [
        ("Melbourne Bourke St Mall (2022+)", "墨尔本 Bourke St Mall（2 个点）", BLUE),
        ("Brisbane Queen St Mall", "布里斯班 Queen St Mall（6 个点）", AQUA)]),
    ("B  CBD 繁忙商业街", [
        ("Melbourne busy CBD streets (2022+)", "墨尔本 CBD 商业街（28 个点）", BLUE),
        ("Sydney CBD (4 sensors)", "悉尼 CBD（4 个点）", ORANGE),
        ("Brisbane Edward/Charlotte St", "布里斯班 Edward/Charlotte St（1 个点）", AQUA)]),
]
order, xlab = ["25_30", "30_35", "ge35"], ["25–30 °C", "30–35 °C", "35 °C 以上"]

fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.6), sharey=True)
fig.patch.set_facecolor("white")
for ax, (title, groups) in zip(axes, panels):
    n = len(groups)
    for j, (key, lab, col) in enumerate(groups):
        g = d[d.group == key].set_index("band").loc[order]
        x = np.arange(3) + (j - (n - 1) / 2) * 0.2
        ax.vlines(x, g.lo, g.hi, color=col, lw=2)
        ax.plot(x, g.pct, "o", ms=8, color=col, mec="white", mew=2, label=lab)
        ax.text(x[-1] + 0.06, g.pct.iloc[-1], f"{g.pct.iloc[-1]:.0f}%", va="center", color=INK, fontsize=10)
    ax.axhline(0, color=MUTED, lw=1)
    ax.set_xticks(range(3))
    ax.set_xticklabels(xlab, color=INK)
    ax.set_xlim(-0.5, 2.65)
    ax.set_ylim(-46, 6)
    ax.set_title(title, loc="left", color=INK, fontsize=12.5, fontweight="bold")
    ax.legend(frameon=False, loc="lower left", fontsize=9.5)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0)
axes[0].set_ylabel("人流变化（%，与同点位同月同星期同钟点、25 °C 以下的小时相比）", color=MUTED, fontsize=9.5)
axes[0].text(2.0, 4, "35 °C 以上：墨尔本比布里斯班\n多降 14 个百分点（p = 0.007）", color=INK, fontsize=9.5, ha="center")
axes[1].text(2.0, 4, "35 °C 以上：墨尔本比悉尼\n多降 12 个百分点（p = 0.035）", color=INK, fontsize=9.5, ha="center")
fig.suptitle("同类街道比较：同样的高温，墨尔本的街道仍然降得最多", x=0.01, ha="left", color=INK, fontsize=14, fontweight="bold")
fig.text(0.01, 0.01, "暖季（11–3 月）8:00–18:59，排除 COVID 期间与公众假期；墨尔本只用 2022 年以后的数据，悉尼 2020–2025，布里斯班 2022–2026。"
         "Poisson 固定效应模型，控制降雨、风速、湿度；线段 = 95% 置信区间。35 °C 以上的天数少（墨尔本 19 天、布里斯班 12 天、悉尼 7 天）。初步结果。",
         color=MUTED, fontsize=8, wrap=True)
fig.tight_layout(rect=(0, 0.07, 1, 0.95), w_pad=2)
fig.savefig(OUT, dpi=200, facecolor="white")
print("saved", OUT)
