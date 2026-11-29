"""Figure: heat and pedestrian counts in Melbourne, Sydney and Brisbane.

Usage: python3 analysis/plot_cities.py <cities_out_dir> <out_png>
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
COL = {"墨尔本": "#257de0", "悉尼": "#f47230", "布里斯班": "#00b894"}

bands = pd.concat([pd.read_csv(f"{D}/temperature_bands_melbourne_2022plus.csv"),
                   pd.read_csv(f"{D}/temperature_bands_by_city.csv").query("city != 'Melbourne'")])
bands["city_cn"] = bands.city.map({"Melbourne 2022+": "墨尔本", "Sydney": "悉尼", "Brisbane": "布里斯班"})
heat = pd.read_csv(f"{D}/heat_by_city.csv")
heat["city_cn"] = heat.city.map({"Melbourne": "墨尔本", "Sydney": "悉尼", "Brisbane": "布里斯班"})

fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 5.4), gridspec_kw={"width_ratios": [1.7, 1]})
fig.patch.set_facecolor("white")

# ---- A: dose-response by absolute temperature ------------------------------
order = ["25_30", "30_35", "ge35"]
xlab = ["25–30 °C", "30–35 °C", "35 °C 以上"]
offs = {"墨尔本": -0.18, "悉尼": 0.0, "布里斯班": 0.18}
for city, g in bands.groupby("city_cn"):
    g = g.set_index("band").loc[order]
    x = np.arange(len(order)) + offs[city]
    pct = 100 * (np.exp(g.est) - 1)
    lo, hi = 100 * (np.exp(g.est - 1.96 * g.se) - 1), 100 * (np.exp(g.est + 1.96 * g.se) - 1)
    a1.vlines(x, lo, hi, color=COL[city], lw=2)
    a1.plot(x, pct, "o", ms=8, color=COL[city], mec="white", mew=2, label=city)
    a1.text(x[-1] + 0.07, pct.iloc[-1], f"{pct.iloc[-1]:.0f}%", va="center", color=INK, fontsize=10)
a1.axhline(0, color=MUTED, lw=1)
a1.set_xticks(range(len(order)))
a1.set_xticklabels(xlab, color=INK)
a1.set_xlim(-0.5, 2.6)
a1.set_ylabel("人流变化（%，与同点位同月同星期同钟点、25 °C 以下的小时相比）", color=MUTED, fontsize=9.5)
a1.set_title("A  越热人越少；同样的气温，墨尔本降得最多", loc="left", color=INK, fontsize=12.5, fontweight="bold")
a1.legend(frameon=False, loc="lower left", fontsize=10)

# ---- B: relative extreme heat (each city's own 90th percentile) -------------
cities = ["墨尔本", "悉尼", "布里斯班"]
for i, city in enumerate(cities):
    r = heat[heat.city_cn == city].iloc[0]
    y = len(cities) - 1 - i
    a2.plot([r.lo, r.hi], [y, y], color=COL[city], lw=2, solid_capstyle="round")
    a2.plot(r.pct, y, "o", ms=9, color=COL[city], mec="white", mew=2)
    a2.text(1.0, y, f"{r.pct:.1f}%", va="center", color=INK, fontsize=10)
a2.set_yticks(range(len(cities)))
labs = []
for city in cities:
    r = heat[heat.city_cn == city].iloc[0]
    labs.append(f"{city}\n门槛 {r.p90_15h_degC:.1f} °C\n{int(r.sensors)} 个点 · {int(r.heat_days)} 个高温日")
a2.set_yticklabels(labs[::-1], color=INK, fontsize=9.5)
a2.axvline(0, color=MUTED, lw=1)
a2.set_xlim(-20, 4)
a2.set_ylim(-0.7, len(cities) - 0.4)
a2.set_xlabel("极端高温小时的人流变化（%）", color=MUTED, fontsize=9.5)
a2.set_title("B  按各城市自己的 90 百分位定义高温", loc="left", color=INK, fontsize=12.5, fontweight="bold")

for a in (a1, a2):
    a.grid(axis="y" if a is a1 else "x", color=GRID, lw=0.8)
    a.set_axisbelow(True)
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
    a.spines["left"].set_color(GRID)
    a.spines["bottom"].set_color(GRID)
    a.tick_params(colors=MUTED, length=0)

fig.text(0.01, 0.01, "暖季（11–3 月）8:00–18:59，排除 COVID 期间与公众假期；Poisson 固定效应模型，控制降雨、风速、湿度；线段 = 95% 置信区间。"
         "A 图墨尔本只用 2022 年以后的数据，与悉尼（2020–2025，4 个点）、布里斯班（2022–2026，15 个点）时间对齐。B 图墨尔本用 2009–2026 年。初步结果。",
         color=MUTED, fontsize=8, wrap=True)
fig.tight_layout(rect=(0, 0.07, 1, 1), w_pad=3)
fig.savefig(OUT, dpi=200, facecolor="white")
print("saved", OUT)
