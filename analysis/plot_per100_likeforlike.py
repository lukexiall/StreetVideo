"""Plain-language Result 2: same kind of street, above 35 degC, 'of every 100 people who usually walk here'.

Usage: python3 analysis/plot_per100_likeforlike.py <like_for_like_bands.csv> <out_dir>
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
d = d[d.band == "ge35"].set_index("group")
loss = lambda g: -100 * (np.exp(d.loc[g, "est"]) - 1)
font_manager.fontManager.addfont("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
INK, MUTED, LOST = "#191919", "#666666", "#e3e6ea"
COL = {"Melbourne": "#257de0", "Sydney": "#f47230", "Brisbane": "#00b894"}

ROWS = [("Main shopping street", "Melbourne", "Melbourne Bourke St Mall (2022+)", "Bourke St Mall"),
        ("Main shopping street", "Brisbane", "Brisbane Queen St Mall", "Queen St Mall"),
        ("Busy city streets", "Melbourne", "Melbourne busy CBD streets (2022+)", None),
        ("Busy city streets", "Sydney", "Sydney CBD (4 sensors)", None),
        ("Busy city streets", "Brisbane", "Brisbane Edward/Charlotte St", None)]
T = {"en": dict(font="DejaVu Sans", title="Same kind of street, above 35 °C: of every 100 people who usually walk here…",
                grp={"Main shopping street": "Main pedestrian shopping streets", "Busy city streets": "Busy CBD main streets"},
                city={"Melbourne": "Melbourne", "Sydney": "Sydney", "Brisbane": "Brisbane"},
                still="{} still walk", lost="{} stay home",
                note="Each street is compared with itself on cooler days (below 25 °C), same month, weekday and hour. 2022 onwards."),
     "zh": dict(font="WenQuanYi Zen Hei", title="同一类街道，35 °C 以上：平时走过这里的每 100 个人……",
                grp={"Main shopping street": "主购物步行街", "Busy city streets": "繁忙商业街"},
                city={"Melbourne": "墨尔本", "Sydney": "悉尼", "Brisbane": "布里斯班"},
                still="还有 {} 人在走", lost="{} 人没来",
                note="每条街都和它自己在凉快日子（25 °C 以下）的同月、同星期几、同钟点比较。2022 年以后的数据。")}

for lang, L in T.items():
    plt.rcParams.update({"font.family": L["font"], "font.size": 15, "axes.unicode_minus": False})
    fig, ax = plt.subplots(figsize=(12.5, 7.2))
    ys, labels = [], []
    y = 0
    prev = None
    for grp, city, key, street in ROWS[::-1]:
        if prev is not None and grp != prev:
            y += 0.7
        still = int(round(100 - loss(key)))
        ax.barh(y, still, color=COL[city], height=0.62)
        ax.barh(y, 100 - still, left=still, color=LOST, height=0.62)
        ax.text(2, y, L["still"].format(still), va="center", color="white", fontsize=15, fontweight="bold")
        ax.text(101.5, y, L["lost"].format(100 - still), va="center", color=MUTED, fontsize=14)
        lab = L["city"][city] + (f" · {street}" if street else "")
        ys.append(y)
        labels.append(lab)
        prev = grp
        y += 1
    ax.set_yticks(ys)
    ax.set_yticklabels(labels, color=INK)
    # group headings
    for grp in ["Main shopping street", "Busy city streets"]:
        gy = [yy for yy, r in zip(ys, ROWS[::-1]) if r[0] == grp]
        ax.text(0, max(gy) + 0.55, L["grp"][grp], color=INK, fontsize=15, fontweight="bold")
    ax.set_xlim(0, 122)
    ax.set_ylim(-0.6, max(ys) + 1.0)
    ax.set_xticks([])
    for sp in ("top", "right", "bottom", "left"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(length=0)
    fig.suptitle(L["title"], x=0.01, ha="left", color=INK, fontsize=17, fontweight="bold")
    fig.text(0.01, 0.02, L["note"], color=MUTED, fontsize=11)
    fig.tight_layout(rect=(0, 0.05, 1, 0.94))
    fig.savefig(f"{OUT}/per100_likeforlike_{lang}.png", dpi=200, facecolor="white")
    plt.close(fig)
    print("saved", lang)
