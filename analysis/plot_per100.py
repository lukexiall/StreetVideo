"""Plain-language figures: 'of every 100 people who normally walk here, how many still walk in extreme heat?'

Usage: python3 analysis/plot_per100.py <analysis_output_dir> <out_dir>
Reads canopy_dose.csv (Melbourne, by footpath canopy) and the >=35 degC band for each city.
Each row is a 100% bar: dark = people still walking, light = people lost.
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

A, OUT = sys.argv[1], sys.argv[2]
font_manager.fontManager.addfont("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
INK, MUTED, LOST = "#191919", "#666666", "#e3e6ea"

dose = pd.read_csv(f"{A}/v2_footpath_controls/canopy_dose.csv")
b = pd.concat([pd.read_csv(f"{A}/cities/temperature_bands_melbourne_2022plus.csv"),
               pd.read_csv(f"{A}/cities/temperature_bands_by_city.csv").query("city != 'Melbourne'")])
b = b[b.band == "ge35"].copy()
b["loss"] = -100 * (np.exp(b.est) - 1)
city_loss = {"Melbourne": b[b.city == "Melbourne 2022+"].loss.iloc[0], "Sydney": b[b.city == "Sydney"].loss.iloc[0],
             "Brisbane": b[b.city == "Brisbane"].loss.iloc[0]}

TXT = {
    "en": dict(
        cities=dict(title="Above 35 °C: of every 100 people who normally walk here…",
                    rows=[("Melbourne", "Melbourne"), ("Sydney", "Sydney"), ("Brisbane", "Brisbane")],
                    still="{} still walk", lost="{} stay away",
                    note="Same street, same month, weekday and hour, compared with hours below 25 °C. 2022 onwards."),
        canopy=dict(title="Melbourne, extreme heat: of every 100 people who usually walk here…",
                    rows=[("0-5", "Bare footpath (0–5% tree shade)"), ("5-10", "5–10% tree shade"),
                          ("10-20", "10–20% tree shade"), ("20-30", "20–30% tree shade"), ("30+", "30%+ tree shade")],
                    still="{} still walk", lost="{} stay away",
                    note="Tree shade = tree canopy over the footpath next to each sensor. 100 sensors."),
        font="DejaVu Sans"),
    "zh": dict(
        cities=dict(title="35 °C 以上：平时走过这里的每 100 个人……",
                    rows=[("Melbourne", "墨尔本"), ("Sydney", "悉尼"), ("Brisbane", "布里斯班")],
                    still="还有 {} 人在走", lost="{} 人没来",
                    note="同一条街、同月、同星期几、同钟点，与 25 °C 以下的小时相比。2022 年以后的数据。"),
        canopy=dict(title="墨尔本，极端高温时：平时走过这里的每 100 个人……",
                    rows=[("0-5", "几乎没有树荫（0–5%）"), ("5-10", "树荫 5–10%"),
                          ("10-20", "树荫 10–20%"), ("20-30", "树荫 20–30%"), ("30+", "树荫 30% 以上")],
                    still="还有 {} 人在走", lost="{} 人没来",
                    note="树荫 = 传感器旁边人行道上方的树冠覆盖。墨尔本 100 个传感器。"),
        font="WenQuanYi Zen Hei"),
}


def draw(spec, values, color, fname, font):
    plt.rcParams.update({"font.family": font, "font.size": 15, "axes.unicode_minus": False})
    n = len(spec["rows"])
    fig, ax = plt.subplots(figsize=(12.5, 1.0 * n + 1.8))
    for i, (key, lab) in enumerate(spec["rows"]):
        y = n - 1 - i
        still = int(round(100 - values[key]))
        ax.barh(y, still, color=color, height=0.62)
        ax.barh(y, 100 - still, left=still, color=LOST, height=0.62)
        ax.text(2, y, spec["still"].format(still), va="center", color="white", fontsize=15, fontweight="bold")
        ax.text(101.5, y, spec["lost"].format(100 - still), va="center", ha="left", color=MUTED, fontsize=14)
    ax.set_yticks(range(n))
    ax.set_yticklabels([lab for _, lab in spec["rows"]][::-1], color=INK)
    ax.set_xlim(0, 122)
    ax.set_xticks([])
    for sp in ("top", "right", "bottom", "left"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(length=0)
    fig.suptitle(spec["title"], x=0.01, ha="left", color=INK, fontsize=17, fontweight="bold")
    fig.text(0.01, 0.02, spec["note"], color=MUTED, fontsize=11)
    fig.tight_layout(rect=(0, 0.07, 1, 0.93))
    fig.savefig(f"{OUT}/{fname}", dpi=200, facecolor="white")
    plt.close(fig)
    print("saved", fname)


canopy_vals = dict(zip(dose.canopy_band, dose.loss_pct))
for lang, T in TXT.items():
    draw(T["cities"], city_loss, "#257de0", f"per100_cities_{lang}.png", T["font"])
    draw(T["canopy"], canopy_vals, "#1f8a5a", f"per100_canopy_{lang}.png", T["font"])
