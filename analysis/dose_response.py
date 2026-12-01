"""Temperature dose-response curve, bare vs shaded footpaths (Melbourne).

Usage: python3 analysis/dose_response.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <out_dir>

Hourly temperature in 2 degC bins (reference < 22 degC). Matched strata (sensor x year-month x weekday x hour)
with at least two bins. Model: count ~ bin_k + bin_k:bare + weather controls | stratum.
Shaded curve = bin_k; bare curve = bin_k + bin_k:bare (variance from the joint covariance).
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
VC = {"CRV1": "sensor+date_id"}
EDGES = [22, 24, 26, 28, 30, 32, 34, 36, 38]

c, _ = cl.prepare(*cl.melbourne(RAW, INV))
fpc = pd.read_csv(FPC).set_index("location_id")
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c = c.dropna(subset=["canopy"])
c["bare"] = (c.canopy < 10).astype(int)
c["bin"] = np.digitize(c.temperature_2m, EDGES)  # 0 = < 22
k = c.groupby("stratum").bin.nunique()
c = c[c.stratum.isin(k[k > 1].index)]
names = []
for i in range(1, len(EDGES) + 1):
    c[f"t{i}"] = (c.bin == i).astype(int)
    names.append(f"t{i}")
terms = " + ".join(f"{n} + {n}:bare" for n in names)
fit = pf.fepois(f"count ~ {terms} + {cl.CTRL} | stratum", data=c, vcov=VC)
t, V = fit.tidy(), fit._vcov
idx = list(t.index)
rows = []
for i, n in enumerate(names, 1):
    a, b_ = idx.index(n), idx.index(f"{n}:bare")
    e1, e2 = t.Estimate.iloc[a], t.Estimate.iloc[b_]
    s1, s12 = np.sqrt(V[a, a]), np.sqrt(V[a, a] + V[b_, b_] + 2 * V[a, b_])
    lo_edge = EDGES[i - 1]
    hi_edge = EDGES[i] if i < len(EDGES) else 41
    rows.append({"bin": f"{lo_edge}-{hi_edge if i < len(EDGES) else ''}", "mid": (lo_edge + hi_edge) / 2,
                 "hours": int(c.drop_duplicates("dt").bin.eq(i).sum()),
                 "shaded": 100 * (np.exp(e1) - 1), "shaded_lo": 100 * (np.exp(e1 - 1.96 * s1) - 1),
                 "shaded_hi": 100 * (np.exp(e1 + 1.96 * s1) - 1),
                 "bare": 100 * (np.exp(e1 + e2) - 1), "bare_lo": 100 * (np.exp(e1 + e2 - 1.96 * s12) - 1),
                 "bare_hi": 100 * (np.exp(e1 + e2 + 1.96 * s12) - 1), "p_gap": t["Pr(>|t|)"].iloc[b_]})
    r = rows[-1]
    print(f"{r['bin']:<6} hours {r['hours']:5d}  shaded {r['shaded']:6.1f}  bare {r['bare']:6.1f}  p_gap={r['p_gap']:.3f}", flush=True)
res = pd.DataFrame(rows)
res.to_csv(f"{OUT}/dose_response.csv", index=False)

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": "#e3e3e3", "pdf.fonttype": 42})
INK, MUTED, GRID, BARE, SHADE = "#1a1a1a", "#5f5f5f", "#e3e3e3", "#c08a00", "#00805a"
fig, ax = plt.subplots(figsize=(140 / 25.4, 85 / 25.4))
x = np.r_[21, res.mid.values]
for col, key, lab in [(BARE, "bare", "Bare footpath (< 10% canopy)"), (SHADE, "shaded", "Shaded footpath (10%+)")]:
    y = np.r_[0, res[key].values]
    lo, hi = np.r_[0, res[f"{key}_lo"].values], np.r_[0, res[f"{key}_hi"].values]
    ax.fill_between(x, lo, hi, color=col, alpha=0.18, lw=0)
    ax.plot(x, y, color=col, lw=2, marker="o", ms=4, label=lab)
    ax.text(x[-1] + 0.4, y[-1], f"{y[-1]:.0f}%".replace("-", "−"), color=col, va="center", fontsize=8, fontweight="bold")
ax.axhline(0, color="#9a9a9a", lw=0.6)
ax.set_xlabel("Hourly air temperature (°C); reference < 22 °C", color=MUTED)
ax.set_ylabel("Change in hourly pedestrian count (%)", color=MUTED)
ax.set_xticks([21] + list(res.mid), ["<22"] + [f"{m:g}" for m in res.mid[:-1]] + ["38+"])
ax.set_xlim(20.5, x[-1] + 2)
ax.legend(frameon=False, loc="lower left")
ax.grid(axis="y", color=GRID, lw=0.5); ax.set_axisbelow(True); ax.tick_params(length=0, colors=MUTED)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
ax.set_title("Walking falls as it gets hotter, faster on bare footpaths", loc="left", fontweight="bold", color=INK, fontsize=9)
fig.tight_layout()
fig.savefig(f"{OUT}/fig_dose_response.png", dpi=600, facecolor="white")
fig.savefig(f"{OUT}/fig_dose_response.pdf", facecolor="white")
print("saved", flush=True)
