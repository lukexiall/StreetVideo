"""Economic value of shade and a simple future-warming scenario (Melbourne, 100 outdoor sensors).

Usage: python3 analysis/value_and_future.py <melbourne_raw_dir> <melbourne_final_dir> <footpath_canopy_csv> <out_dir>

Inputs already estimated elsewhere:
  R2 temperature-band effects (all years), shade_by_temperature gaps (bare vs shaded), and the
  per-sensor 'normal' hourly count in matched strata (R1_people_per_sensor.csv).
Steps
 1. Hours per warm season (Nov-Mar, 08:00-18:59) in each band (25-30, 30-35, >=35 degC), complete seasons only.
 2. Counted passes lost per season = sum over bands of hours x band loss x sum of sensors' normal hourly count.
 3. Shade gain = passes kept per season if the 35 bare sensors (<10% canopy) lost at the shaded rate.
 4. Delta-method warming: add +1, +1.5, +2, +3 degC to every hour, recount band hours, repeat 2-3
    (no adaptation; behaviour held at 2009-2026 average).
 5. Value (illustrative): passes x km per pass x ATAP walking health benefit per km.
Counts are passes at sensors, not unique people: one walk can pass several sensors.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RAW, RES, FPC, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)

# ---- assumptions (edit here) ---------------------------------------------------------------
KM_PER_PASS = {"low": 0.25, "central": 0.5, "high": 1.0}    # walking distance represented by one counted pass
USD_PER_KM = {"low": 1.018, "central": 1.349, "high": 1.680}  # ATAP M4 walking health benefit range, AUD/km [verify year]
WARMING = [0.0, 1.0, 1.5, 2.0, 3.0]

w = pd.read_csv(f"{RAW}/weather_hourly.csv", parse_dates=["time"])
w = w[w.time.dt.month.isin([11, 12, 1, 2, 3]) & w.time.dt.hour.between(8, 18)].copy()
w["season"] = np.where(w.time.dt.month >= 11, w.time.dt.year, w.time.dt.year - 1)
full = w.groupby("season").size()
keep = full[full >= 0.95 * full.max()].index
w = w[w.season.isin(keep)]
print(f"complete warm seasons: {keep.min()}/{keep.min()+1} to {keep.max()}/{keep.max()+1} (n = {len(keep)})", flush=True)

r2 = pd.read_csv(f"{RES}/R2_temperature_bands_all_years.csv").set_index("band")
loss = (-r2.pct / 100).to_dict()                       # share of passes lost vs < 25 degC
st = pd.read_csv(f"{RES}/shade_when/shade_by_temperature.csv")
st["band"] = ["25_30", "30_35", "ge35"]
gap = (st.set_index("band").gap_points / 100).to_dict()  # extra share lost on bare vs shaded

per = pd.read_csv(f"{RES}/R1_people_per_sensor.csv")
fpc = pd.read_csv(FPC).set_index("location_id").fp_sameside_segment_2021
per["bare"] = per.sensor.map(fpc) < 10
N_ALL, N_BARE = per.normal.sum(), per.loc[per.bare, "normal"].sum()
print(f"normal hourly passes: all 100 sensors {N_ALL:.0f}; 35 bare sensors {N_BARE:.0f} ({per.bare.sum()} sensors)", flush=True)


def band_hours(t):
    b = pd.cut(t, [-99, 25, 30, 35, 99], right=False, labels=["lt25", "25_30", "30_35", "ge35"])
    return b.value_counts().reindex(["25_30", "30_35", "ge35"]) / len(keep)


rows = []
for d in WARMING:
    h = band_hours(w.temperature_2m + d)
    lost = sum(h[b] * loss[b] * N_ALL for b in h.index)
    kept = sum(h[b] * gap[b] * N_BARE for b in h.index)
    kept_sig = sum(h[b] * gap[b] * N_BARE for b in ["30_35", "ge35"])
    rows.append({"warming_degC": d, "hours_25_30": h["25_30"], "hours_30_35": h["30_35"], "hours_ge35": h["ge35"],
                 "passes_lost_per_season": lost, "passes_kept_if_bare_shaded": kept, "passes_kept_30plus_only": kept_sig})
res = pd.DataFrame(rows)
base = res.iloc[0]
res["lost_vs_now"] = res.passes_lost_per_season / base.passes_lost_per_season
for k in ["low", "central", "high"]:
    res[f"value_kept_AUD_{k}"] = res.passes_kept_if_bare_shaded * KM_PER_PASS[k] * USD_PER_KM[k]
    res[f"value_lost_AUD_{k}"] = res.passes_lost_per_season * KM_PER_PASS[k] * USD_PER_KM[k]
res.round(1).to_csv(f"{OUT}/value_and_future.csv", index=False)
pd.Series({**{f"km_per_pass_{k}": v for k, v in KM_PER_PASS.items()}, **{f"AUD_per_km_{k}": v for k, v in USD_PER_KM.items()},
           "seasons": f"{keep.min()}-{keep.max()+1}", "normal_hourly_passes_all": N_ALL, "normal_hourly_passes_bare": N_BARE}
          ).to_csv(f"{OUT}/assumptions.csv", header=["value"])
for r in res.itertuples():
    print(f"+{r.warming_degC:.1f} degC: hours 25-30 {r.hours_25_30:5.0f}, 30-35 {r.hours_30_35:4.0f}, >=35 {r.hours_ge35:4.0f} | "
          f"lost {r.passes_lost_per_season/1e6:5.2f} M passes ({r.lost_vs_now:.2f}x) | kept by shading bare "
          f"{r.passes_kept_if_bare_shaded/1e3:6.0f} k | value kept AUD {r.value_kept_AUD_low/1e3:.0f}-{r.value_kept_AUD_high/1e3:.0f} k", flush=True)

# ---- plain-language figure -------------------------------------------------------------------
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13})
INK, MUTED, GRID, NEUT, SHADE = "#1a1a1a", "#5f5f5f", "#e3e3e3", "#4a4a4a", "#00805a"
fig, (a, b) = plt.subplots(1, 2, figsize=(15, 5.8))
lab = ["Today"] + [f"+{d:g} °C" for d in WARMING[1:]]
x = np.arange(len(res))
a.bar(x, res.passes_lost_per_season / 1e6, 0.6, color=NEUT)
for xi, v, r in zip(x, res.passes_lost_per_season / 1e6, res.lost_vs_now):
    a.text(xi, v + 0.04, f"{v:.1f} M" + ("" if xi == 0 else f"\n×{r:.1f}"), ha="center", va="bottom", fontsize=12, color=INK)
a.set_xticks(x, lab); a.set_ylim(0, res.passes_lost_per_season.max() / 1e6 * 1.3)
a.set_title("a  Walks lost to heat each summer", loc="left", fontweight="bold", color=INK)
a.set_ylabel("Counted passes lost, 100 sensors (million)", color=MUTED)
b.bar(x, res.passes_kept_if_bare_shaded / 1e3, 0.6, color=SHADE)
for xi, v in zip(x, res.passes_kept_if_bare_shaded / 1e3):
    b.text(xi, v + 2, f"{v:.0f} k", ha="center", va="bottom", fontsize=12, color=INK)
b.set_xticks(x, lab); b.set_ylim(0, res.passes_kept_if_bare_shaded.max() / 1e3 * 1.25)
b.set_title("b  Walks kept if the 35 bare footpaths had 10%+ shade", loc="left", fontweight="bold", color=INK)
b.set_ylabel("Counted passes kept per summer (thousand)", color=MUTED)
for ax in (a, b):
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True); ax.tick_params(length=0, colors=MUTED)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(GRID)
fig.text(0.01, 0.01, f"Warm season Nov–Mar, 08:00–18:59, average of {len(keep)} summers. Future = every hour warmer by the amount shown, "
         "people react as in 2009–2026. A pass is one person walking past one sensor.", color=MUTED, fontsize=10)
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(f"{OUT}/fig6_value_future.png", dpi=200, facecolor="white")
print("saved", flush=True)
