"""Figure of the v2 model results (heat effect, and heat x footpath canopy across measures).

Usage: python3 analysis/plot_results.py <model_results.csv> <out_png>
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

RES, OUT = sys.argv[1], sys.argv[2]
font_manager.fontManager.addfont("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
plt.rcParams.update({"font.family": "WenQuanYi Zen Hei", "font.size": 11, "axes.unicode_minus": False})
INK, MUTED, GRID, ACCENT = "#191919", "#666666", "#e5e5e5", "#257de0"

r = pd.read_csv(RES)
r["lo"], r["hi"] = r.Estimate - 1.96 * r["Std. Error"], r.Estimate + 1.96 * r["Std. Error"]

fig, (a1, a2) = plt.subplots(2, 1, figsize=(8.2, 7.6), gridspec_kw={"height_ratios": [1, 2.6]})
fig.patch.set_facecolor("white")

# ---- panel A: heat effect --------------------------------------------------
heat = [("全部 100 个室外点位", r[(r.model == "M1 heat only") & (r.term == "heat")].iloc[0]),
        ("其中 66 个商业点位", r[(r.model == "M4 M3, commercial only") & (r.term == "heat")].iloc[0])]
for i, (lab, row) in enumerate(heat):
    y = len(heat) - 1 - i
    pct = lambda v: 100 * (np.exp(v) - 1)
    a1.plot([pct(row.lo), pct(row.hi)], [y, y], color=ACCENT, lw=2, solid_capstyle="round")
    a1.plot(pct(row.Estimate), y, "o", ms=9, color=ACCENT, mec="white", mew=2)
    a1.text(pct(row.hi) + 0.6, y, f"{pct(row.Estimate):.1f}%", va="center", color=INK, fontsize=11)
a1.set_yticks(range(len(heat)))
a1.set_yticklabels([h[0] for h in heat][::-1], color=INK)
a1.axvline(0, color=MUTED, lw=1)
a1.set_xlim(-18, 2)
a1.set_ylim(-0.6, len(heat) - 0.4)
a1.set_xlabel("极端高温小时的人流变化（%，与同点位同月同星期同钟点的普通小时相比）", color=MUTED, fontsize=10)
a1.set_title("A  极端高温时，行人少了约 12%", loc="left", color=INK, fontsize=13, fontweight="bold")

# ---- panel B: heat x canopy -------------------------------------------------
rows = [
    ("主指标：计数一侧本路段人行道", "M3 M2 + heat x cafes, buildings", "heat:fp_seg", True),
    ("同上，不控制餐饮和建筑", "M2 heat x footpath canopy (segment)", "heat:fp_seg", False),
    ("同上，只看商业点位", "M4 M3, commercial only", "heat:fp_seg", False),
    ("同侧人行道 25 米内", "R1 same-side footpath 25 m", "heat:fp_25", False),
    ("同侧人行道 50 米内", "R2 same-side footpath 50 m", "heat:fp_50", False),
    ("两侧人行道 50 米内", "R3 both-sides footpath 50 m", "heat:fp_both50", False),
    ("50 米圆形范围（全部树冠）", "R4 plain 50 m circle", "heat:circle50", False),
    ("主指标，改用 2018 年树冠", "R5 segment footpath, 2018 map", "heat:fp_seg_2018", False),
]
for i, (lab, model, term, main) in enumerate(rows):
    row = r[(r.model == model) & (r.term == term)].iloc[0]
    y = len(rows) - 1 - i
    col = ACCENT if main else MUTED
    a2.plot([100 * row.lo, 100 * row.hi], [y, y], color=col, lw=2, solid_capstyle="round")
    a2.plot(100 * row.Estimate, y, "o", ms=9 if main else 7, color=col, mec="white", mew=2)
    p = row["Pr(>|t|)"]
    a2.text(4.6, y, f"{100*row.Estimate:+.1f}   p={p:.2f}", va="center", color=INK if main else MUTED, fontsize=10)
a2.set_yticks(range(len(rows)))
a2.set_yticklabels([x[0] for x in rows][::-1], color=INK)
for t, (_, _, _, main) in zip(a2.get_yticklabels(), rows[::-1]):
    t.set_fontweight("bold" if main else "normal")
a2.axvline(0, color=MUTED, lw=1)
a2.set_xlim(-2, 6.6)
a2.set_xticks([-2, 0, 2, 4])
a2.set_ylim(-0.6, len(rows) - 0.4)
a2.set_xlabel("树冠每多 10 个百分点，高温降幅减少多少（百分点，约值）；0 以右 = 树冠多的点位降得少", color=MUTED, fontsize=10)
a2.set_title("B  树冠多的点位降得略少，但差异很小，多数不显著", loc="left", color=INK, fontsize=13, fontweight="bold")

for a in (a1, a2):
    a.grid(axis="x", color=GRID, lw=0.8)
    a.set_axisbelow(True)
    for s in ("top", "right", "left"):
        a.spines[s].set_visible(False)
    a.spines["bottom"].set_color(GRID)
    a.tick_params(axis="y", length=0)
    a.tick_params(axis="x", colors=MUTED)

fig.text(0.01, 0.005, "墨尔本 100 个室外行人计数点，暖季（11–3 月）8:00–18:59，2009–2026，排除 COVID 期间与公众假期。"
         "Poisson 固定效应模型，控制降雨、风速、湿度；线段 = 95% 置信区间。初步结果。",
         color=MUTED, fontsize=8.5, wrap=True)
fig.tight_layout(rect=(0, 0.04, 1, 1), h_pad=2.5)
fig.savefig(OUT, dpi=200, facecolor="white")
print("saved", OUT)
