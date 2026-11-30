"""Simple canopy figure: heat-related change in pedestrian counts for low / medium / high footpath canopy.

Usage: python3 analysis/plot_canopy_groups.py <model_sample.parquet> <out_dir>
Sensors are split into thirds by counted-side footpath canopy on their street segment (2021).
Model: Poisson, matched strata, heat x canopy group, plus heat x cafe seats and heat x building cover,
weather controls; SE clustered by sensor and date. Writes canopy_groups.csv and two PNGs (English, Chinese).
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyfixest as pf
from matplotlib import font_manager

SAMPLE, OUT = sys.argv[1], sys.argv[2]
d = pd.read_parquet(SAMPLE)
sens = d.drop_duplicates("sensor").set_index("sensor").fp_sameside_segment_2021
cuts = sens.quantile([1 / 3, 2 / 3]).values
grp = pd.cut(sens, [-1, cuts[0], cuts[1], 101], labels=["low", "mid", "high"]).astype(str)
d["cgroup"] = d.sensor.map(grp)
ctrl = "precipitation + wind_speed_10m + relative_humidity_2m"
m = pf.fepois(f"count ~ heat:C(cgroup) + heat:log_seats + heat:bld_10 + {ctrl} | stratum",
              data=d, vcov={"CRV1": "sensor+date_id"})
t = m.tidy()
rows = []
for g in ["low", "mid", "high"]:
    r = t.loc[[i for i in t.index if i.startswith("heat:C(cgroup)") and g in i][0]]
    s = sens[grp == g]
    rows.append({"group": g, "sensors": len(s), "canopy_min": s.min(), "canopy_max": s.max(), "canopy_median": s.median(),
                 "pct": 100 * (np.exp(r.Estimate) - 1), "lo": 100 * (np.exp(r.Estimate - 1.96 * r["Std. Error"]) - 1),
                 "hi": 100 * (np.exp(r.Estimate + 1.96 * r["Std. Error"]) - 1)})
res = pd.DataFrame(rows)
res.to_csv(f"{OUT}/canopy_groups.csv", index=False)
print(res.round(1).to_string(index=False))

font_manager.fontManager.addfont("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
INK, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
COLS = ["#b6d5f8", "#519ced", "#1757ac"]
LAB = {"en": [f"Few trees\n({res.canopy_min[0]:.0f}–{res.canopy_max[0]:.0f}% canopy)",
              f"Some trees\n({res.canopy_min[1]:.0f}–{res.canopy_max[1]:.0f}%)",
              f"Many trees\n({res.canopy_min[2]:.0f}–{res.canopy_max[2]:.0f}%)"],
       "zh": [f"树少\n（树冠 {res.canopy_min[0]:.0f}–{res.canopy_max[0]:.0f}%）",
              f"中等\n（{res.canopy_min[1]:.0f}–{res.canopy_max[1]:.0f}%）",
              f"树多\n（{res.canopy_min[2]:.0f}–{res.canopy_max[2]:.0f}%）"]}
YL = {"en": "Fewer pedestrians in extreme-heat hours (%)", "zh": "极端高温小时，行人减少（%）"}
NOTE = {"en": "Each group = about a third of Melbourne's 100 outdoor sensors, by tree canopy over the counted footpath. Lines = 95% confidence intervals.",
        "zh": "按传感器计数一侧人行道的树冠，把墨尔本 100 个室外传感器分成三组。线段 = 95% 置信区间。"}
for lang in ["en", "zh"]:
    plt.rcParams.update({"font.family": "WenQuanYi Zen Hei" if lang == "zh" else "DejaVu Sans", "font.size": 14,
                         "axes.unicode_minus": False})
    fig, ax = plt.subplots(figsize=(10, 6))
    x = np.arange(3)
    loss = -res.pct
    ax.bar(x, loss, width=0.55, color=COLS, edgecolor="white", linewidth=2)
    ax.vlines(x, -res.hi, -res.lo, color=INK, lw=1.6)
    for i, v in enumerate(loss):
        ax.text(x[i] + 0.3, v, f"{v:.0f}%", va="center", color=INK, fontsize=16, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(LAB[lang], color=INK)
    ax.set_ylabel(YL[lang], color=MUTED, fontsize=13)
    ax.set_ylim(0, max(-res.lo) * 1.15)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0)
    fig.text(0.01, 0.015, NOTE[lang], color=MUTED, fontsize=10, wrap=True)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(f"{OUT}/canopy_groups_{lang}.png", dpi=200, facecolor="white")
    plt.close(fig)
print("saved")
