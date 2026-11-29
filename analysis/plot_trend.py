"""Figure: Melbourne heat sensitivity by period (balanced panel of sensors active in all periods).

Usage: python3 analysis/plot_trend.py <trend_bands.csv> <out_png>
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
PERIODS = [("2009-2014", "#84b9f3"), ("2015-2019", "#257de0"), ("2022-2026", "#0f4a96")]
order, xlab = ["25_30", "30_35", "ge35"], ["25–30 °C", "30–35 °C", "35 °C 以上"]

t = pd.read_csv(D)
t = t[t.panel == "balanced"]
n = int(t.sensors.iloc[0])

fig, ax = plt.subplots(figsize=(8.6, 5.6))
fig.patch.set_facecolor("white")
for j, (p, col) in enumerate(PERIODS):
    g = t[t.period == p].set_index("band").loc[order]
    x = np.arange(3) + (j - 1) * 0.2
    ax.vlines(x, g.lo, g.hi, color=col, lw=2)
    ax.plot(x, g.pct, "o", ms=8, color=col, mec="white", mew=2, label=f"{p}（35 °C 以上 {int(g.days_in_band.iloc[-1])} 天）")
    if j == 0:
        ax.text(x[-1] - 0.06, g.pct.iloc[-1], f"{g.pct.iloc[-1]:.0f}%", va="center", ha="right", color=INK, fontsize=10)
    else:
        ax.text(x[-1] + 0.06, g.pct.iloc[-1], f"{g.pct.iloc[-1]:.0f}%", va="center", color=INK, fontsize=10)
ax.axhline(0, color=MUTED, lw=1)
ax.set_xticks(range(3))
ax.set_xticklabels(xlab, color=INK)
ax.set_xlim(-0.5, 2.6)
ax.set_ylim(-48, 4)
ax.set_ylabel("人流变化（%，与同点位同月同星期同钟点、25 °C 以下的小时相比）", color=MUTED, fontsize=9.5)
ax.legend(frameon=False, loc="lower left", fontsize=10)
ax.text(2.0, -8, "35 °C 以上：2022–2026 比 2015–2019\n多降 11 个百分点（p = 0.005）", color=INK, fontsize=9.5, ha="center", va="top")
ax.set_title(f"墨尔本街道越来越怕热：2019 年前十年稳定，COVID 后明显加剧", loc="left", color=INK, fontsize=13, fontweight="bold")
ax.grid(axis="y", color=GRID, lw=0.8)
ax.set_axisbelow(True)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.spines["left"].set_color(GRID)
ax.spines["bottom"].set_color(GRID)
ax.tick_params(colors=MUTED, length=0)
fig.text(0.01, 0.01, f"同一批 {n} 个在三个时期都有数据的室外传感器；暖季（11–3 月）8:00–18:59，2020–2021 年（COVID）与公众假期排除；"
         "Poisson 固定效应模型，控制降雨、风速、湿度；线段 = 95% 置信区间。初步结果。", color=MUTED, fontsize=8, wrap=True)
fig.tight_layout(rect=(0, 0.06, 1, 1))
fig.savefig(OUT, dpi=200, facecolor="white")
print("saved", OUT)
