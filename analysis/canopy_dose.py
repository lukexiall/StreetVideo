"""Melbourne: heat-related loss by footpath-canopy band, converted to pedestrians retained.

Usage: python3 analysis/canopy_dose.py <model_sample.parquet> <out_dir>
Bands (counted-side footpath canopy on the segment, 2021): 0-5, 5-10, 10-20, 20-30, 30+ %.
Same Poisson matched model as the main analysis, heat x band, with heat x cafe seats and
heat x building cover. 'People retained' uses the mean count in extreme-heat daytime hours
across all sensors, so it is per sensor per extreme-heat hour, for a typical busy footpath.
"""
import sys
import numpy as np, pandas as pd, pyfixest as pf
S, OUT = sys.argv[1], sys.argv[2]
d = pd.read_parquet(S)
edges, labs = [-1, 5, 10, 20, 30, 101], ["0-5", "5-10", "10-20", "20-30", "30+"]
sens = d.drop_duplicates("sensor").set_index("sensor").fp_sameside_segment_2021
band = pd.cut(sens, edges, labels=labs).astype(str)
d["cband"] = d.sensor.map(band)
ctrl = "precipitation + wind_speed_10m + relative_humidity_2m"
t = pf.fepois(f"count ~ heat:C(cband) + heat:log_seats + heat:bld_10 + {ctrl} | stratum", data=d,
              vcov={"CRV1": "sensor+date_id"}).tidy()
base = d[d.heat == 1]["count"].mean()
rows = []
for b in labs:
    r = t.loc[[i for i in t.index if i.startswith("heat:C(cband)") and f"[{b}]" in i.replace("T.", "")][0]]
    rows.append({"canopy_band": b, "sensors": int((band == b).sum()), "loss_pct": -100 * (np.exp(r.Estimate) - 1),
                 "lo": -100 * (np.exp(r.Estimate + 1.96 * r["Std. Error"]) - 1),
                 "hi": -100 * (np.exp(r.Estimate - 1.96 * r["Std. Error"]) - 1)})
res = pd.DataFrame(rows)
ref = res.loss_pct.iloc[0]
res["loss_avoided_vs_0_5_pts"] = ref - res.loss_pct
res["share_of_loss_avoided"] = 100 * res.loss_avoided_vs_0_5_pts / ref
res["people_per_heat_hour_retained"] = base * res.loss_avoided_vs_0_5_pts / 100
heat_hours_per_year = d[d.heat == 1].groupby(d.dt.dt.year).dt.nunique().mean() if "dt" in d else np.nan
res["mean_count_in_heat_hours"] = round(base)
res.to_csv(f"{OUT}/canopy_dose.csv", index=False)
print(res.round(1).to_string(index=False))
print("mean pedestrians per sensor-hour in extreme heat:", round(base))

# ---- p-values vs the 0-5% band, and figures ---------------------------------
for k, b in enumerate(labs[1:], 1):
    d[f"is_b{k}"] = (d.cband == b).astype(int)
terms = " + ".join(f"heat:is_b{k}" for k in range(1, len(labs)))
t2 = pf.fepois(f"count ~ heat + {terms} + heat:log_seats + heat:bld_10 + {ctrl} | stratum", data=d,
               vcov={"CRV1": "sensor+date_id"}).tidy()
res["p_vs_0_5"] = [np.nan] + [t2.loc[f"heat:is_b{k}", "Pr(>|t|)"] for k in range(1, len(labs))]
res.to_csv(f"{OUT}/canopy_dose.csv", index=False)
print(res[["canopy_band", "loss_pct", "p_vs_0_5"]].round(3).to_string(index=False))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
font_manager.fontManager.addfont("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
INK, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
cols = ["#b6d5f8", "#84b9f3", "#519ced", "#2370cd", "#1757ac"]
T = {"en": dict(x=[f"{b}%" for b in labs], xl="Tree canopy over the footpath", yl="Fewer pedestrians in extreme-heat hours (%)",
                kept="+{:.0f} people/hour", note=f"Melbourne, 100 outdoor sensors. Numbers above bars: pedestrians kept per sensor per extreme-heat hour vs. bare footpaths (average {round(base)}/hour). Lines = 95% CI."),
     "zh": dict(x=[f"{b}%" for b in labs], xl="人行道树冠覆盖", yl="极端高温小时，行人减少（%）",
                kept="多留 {:.0f} 人/小时", note=f"墨尔本 100 个室外传感器。柱上数字：与“几乎没树”相比，每个传感器每个极端高温小时多留住的行人（平均每小时 {round(base)} 人）。线段 = 95% 置信区间。")}
for lang, L in T.items():
    plt.rcParams.update({"font.family": "WenQuanYi Zen Hei" if lang == "zh" else "DejaVu Sans", "font.size": 14, "axes.unicode_minus": False})
    fig, ax = plt.subplots(figsize=(11, 6.2))
    x = np.arange(len(labs))
    ax.bar(x, res.loss_pct, width=0.6, color=cols, edgecolor="white", linewidth=2)
    ax.vlines(x, res.lo, res.hi, color=INK, lw=1.6)
    for i, r in res.iterrows():
        ax.text(i, r.hi + 2.2, f"{r.loss_pct:.0f}%", ha="center", color=INK, fontsize=16, fontweight="bold")
        if i > 0:
            ax.text(i, r.hi + 0.6, L["kept"].format(r.people_per_heat_hour_retained), ha="center", color="#1757ac", fontsize=12)
    ax.set_xticks(x); ax.set_xticklabels(L["x"], color=INK)
    ax.set_xlabel(L["xl"], color=MUTED); ax.set_ylabel(L["yl"], color=MUTED, fontsize=13)
    ax.set_ylim(0, res.hi.max() + 5)
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(GRID); ax.spines["bottom"].set_color(GRID); ax.tick_params(colors=MUTED, length=0)
    fig.text(0.01, 0.015, L["note"], color=MUTED, fontsize=10, wrap=True)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(f"{OUT}/canopy_dose_{lang}.png", dpi=200, facecolor="white"); plt.close(fig)
print("saved figures")
