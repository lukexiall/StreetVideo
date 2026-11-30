"""Melbourne-only results: every table and figure for the heat x pedestrian x canopy study.

Usage: python3 analysis/melbourne_results.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <out_dir>

Inputs are built by earlier steps (see analysis/run_melbourne.py). Design (fixed in advance):
- Sample: 100 outdoor sensors; warm season Nov-Mar; 08:00-18:59; excludes 2020-03-01..2021-12-31
  (COVID), Victorian public holidays, sensor-days with zero daytime total.
- Extreme-heat hour: temperature above the warm-season 90th percentile for that hour of day (2009-2026).
- Comparison: Poisson model, one fixed effect per sensor x year-month x weekday x hour; controls for
  rain, wind, humidity; standard errors clustered by sensor and by date.
Outputs:
  R1 heat effect (all years, and 2022+); R2 temperature bands; R3 trend by period (same 25 sensors);
  R4 canopy: continuous main measure + canopy bands with people kept; robustness checks;
  results_summary.csv and plain-language figures (fig_*.png).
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
CTRL = cl.CTRL
rows = []


def pct(est):
    return 100 * (np.exp(est) - 1)


def add(result, label, est, se, p, n_obs, n_sensors, note=""):
    rows.append({"result": result, "label": label, "pct_change": pct(est), "ci_low": pct(est - 1.96 * se),
                 "ci_high": pct(est + 1.96 * se), "p": p, "n_obs": n_obs, "sensors": n_sensors, "note": note})
    print(f"{result:<4} {label:<45} {pct(est):6.1f}%  [{pct(est-1.96*se):6.1f}, {pct(est+1.96*se):6.1f}]  p={p:.4f}", flush=True)


def matched(d, flag="heat"):
    mix = d.groupby("stratum")[flag].agg(["min", "max"])
    return d[d.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]


# ---- data -------------------------------------------------------------------------------
c, p90 = cl.prepare(*cl.melbourne(RAW, INV))
w = pd.read_csv(f"{RAW}/weather_hourly.csv").drop_duplicates("time")
w["dt"] = pd.to_datetime(w.time)
p95 = w[w.dt.dt.month.isin(cl.WARM)].groupby(w.dt.dt.hour).temperature_2m.quantile(0.95)
c["heat95"] = (c.temperature_2m > c.hour.map(p95)).astype(int)
inv = pd.read_csv(INV).set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m))
c["log_seats"] -= c.log_seats.mean()
c["bld_10"] = (c.sensor.map(inv.building_cover_50m) - c.sensor.map(inv.building_cover_50m).mean()) / 10
c = c.dropna(subset=["canopy"])
print(f"sample: {len(c):,} sensor-hours, {c.sensor.nunique()} sensors, {c.date.nunique()} days, "
      f"P90 threshold at 3pm {p90.loc[15]:.1f} degC", flush=True)
pd.DataFrame({"hour": p90.index, "p90_degC": p90.values, "p95_degC": p95.reindex(p90.index).values}).to_csv(
    f"{OUT}/heat_thresholds_by_hour.csv", index=False)

# ---- R1: overall heat effect --------------------------------------------------------------
for lab, d in [("all years 2009-2026", c), ("2022 onwards", c[c.dt >= "2022-01-01"])]:
    m = matched(d)
    t = pf.fepois(f"count ~ heat + {CTRL} | stratum", data=m, vcov=VC).tidy().loc["heat"]
    add("R1", f"Extreme heat (P90), {lab}", t.Estimate, t["Std. Error"], t["Pr(>|t|)"], len(m), m.sensor.nunique())
# raw people numbers (matched strata, no model)
m = matched(c)
g = m.groupby(["stratum", "heat"])["count"].mean().unstack().dropna()
raw = pd.DataFrame({"normal": g[0], "hot": g[1]})
raw["sensor"] = raw.index.str.split("_").str[0].astype(int)
per = raw.groupby("sensor")[["normal", "hot"]].mean()
per["name"] = inv.reindex(per.index).sensor_desc
per.sort_values("normal", ascending=False).round(0).to_csv(f"{OUT}/R1_people_per_sensor.csv")
print(f"R1 raw: average sensor-hour {per.normal.mean():.0f} normal vs {per.hot.mean():.0f} in extreme heat; "
      f"all 100 sensors together {per.normal.sum() - per.hot.sum():.0f} fewer people per extreme-heat hour", flush=True)

# ---- R2: temperature bands ------------------------------------------------------------------
bands = {}
for lab, d in [("all years", c), ("2022+", c[c.dt >= "2022-01-01"])]:
    b = cl.band_effects(d, lab)
    bands[lab] = b
    for _, r in b.iterrows():
        add("R2", f"{r.band} vs <25 degC, {lab}", r.est, r.se, np.nan, np.nan, r.sensors, f"{r.days_in_band} days")

# ---- R3: trend by period, same sensors ------------------------------------------------------
periods = {"2009-2014": ("2009-01-01", "2014-12-31 23:00"), "2015-2019": ("2015-01-01", "2019-12-31 23:00"),
           "2022-2026": ("2022-01-01", "2026-12-31 23:00")}
active = [set(c[c.dt.between(*r)].sensor) for r in periods.values()]
bal = set.intersection(*active)
trend = {}
for p_, r in periods.items():
    d = c[c.dt.between(*r) & c.sensor.isin(bal)]
    b = cl.band_effects(d, p_)
    trend[p_] = b
    for _, x in b.iterrows():
        add("R3", f"{x.band} vs <25 degC, {p_} (same {len(bal)} sensors)", x.est, x.se, np.nan, np.nan, x.sensors,
            f"{x.days_in_band} days")
from scipy.stats import norm  # noqa: E402
a, b_ = trend["2022-2026"].set_index("band").loc["ge35"], trend["2015-2019"].set_index("band").loc["ge35"]
z = (a.est - b_.est) / np.hypot(a.se, b_.se)
print(f"R3 test >=35 degC, 2022-26 vs 2015-19: {a.pct - b_.pct:+.1f} points, p={2 * norm.sf(abs(z)):.4f}", flush=True)
rows.append({"result": "R3", "label": "Difference >=35 degC, 2022-2026 minus 2015-2019 (points)", "pct_change": a.pct - b_.pct,
             "p": 2 * norm.sf(abs(z))})

# ---- R4: canopy ---------------------------------------------------------------------------
m = matched(c)
m["canopy10"] = (m.canopy - m.canopy.mean()) / 10
t = pf.fepois(f"count ~ heat + heat:canopy10 + heat:log_seats + heat:bld_10 + {CTRL} | stratum", data=m, vcov=VC).tidy()
r = t.loc["heat:canopy10"]
rows.append({"result": "R4", "label": "Main measure: per +10 points footpath canopy (log points x100)",
             "pct_change": 100 * r.Estimate, "ci_low": 100 * (r.Estimate - 1.96 * r["Std. Error"]),
             "ci_high": 100 * (r.Estimate + 1.96 * r["Std. Error"]), "p": r["Pr(>|t|)"]})
print(f"R4 continuous: {100*r.Estimate:+.2f} per 10 points, p={r['Pr(>|t|)']:.3f}", flush=True)

EDGES, LABS = [-1, 5, 10, 20, 30, 101], ["0-5", "5-10", "10-20", "20-30", "30+"]


def canopy_bands(d, label):
    sens = d.drop_duplicates("sensor").set_index("sensor").canopy
    band = pd.cut(sens, EDGES, labels=LABS).astype(str)
    d = d.copy()
    for k, lb in enumerate(LABS[1:], 1):
        d[f"is_b{k}"] = (d.sensor.map(band) == lb).astype(int)
    terms = " + ".join(f"heat:is_b{k}" for k in range(1, len(LABS)))
    t = pf.fepois(f"count ~ heat + {terms} + heat:log_seats + heat:bld_10 + {CTRL} | stratum", data=d, vcov=VC)
    td, V = t.tidy(), t._vcov
    names = list(td.index)
    out = []
    for k, lb in enumerate(LABS):
        vec = np.zeros(len(names))
        vec[names.index("heat")] = 1
        if k:
            vec[names.index(f"heat:is_b{k}")] = 1
        est = float(vec @ td.Estimate.values)
        se = float(np.sqrt(vec @ V @ vec))
        out.append({"band": lb, "sensors": int((band == lb).sum()), "loss": -pct(est), "lo": -pct(est + 1.96 * se),
                    "hi": -pct(est - 1.96 * se), "p_vs_bare": np.nan if k == 0 else td.loc[f"heat:is_b{k}", "Pr(>|t|)"]})
        add("R4", f"canopy {lb}% ({label})", est, se, out[-1]["p_vs_bare"], len(d), out[-1]["sensors"])
    o = pd.DataFrame(out)
    base = d[d.heat == 1]["count"].mean()
    o["people_kept_per_hour_vs_bare"] = base * (o.loss.iloc[0] - o.loss) / 100
    o["mean_count_heat_hours"] = round(base)
    return o


dose = canopy_bands(m, "main")
dose.to_csv(f"{OUT}/R4_canopy_bands.csv", index=False)

# ---- robustness -----------------------------------------------------------------------------
rob = []
for lab, d, flag in [("excl. Jan-Feb 2022 (Omicron)", c[~c.dt.between("2022-01-01", "2022-02-28 23:00")], "heat"),
                     ("stricter heat: 95th percentile", c.assign(heat=c.heat95), "heat")]:
    mm = matched(d, flag)
    t = pf.fepois(f"count ~ heat + {CTRL} | stratum", data=mm, vcov=VC).tidy().loc["heat"]
    add("ROB", f"R1 heat effect, {lab}", t.Estimate, t["Std. Error"], t["Pr(>|t|)"], len(mm), mm.sensor.nunique())
    o = canopy_bands(mm, lab)
    rob.append(o.assign(check=lab))
pd.concat(rob).to_csv(f"{OUT}/robustness_canopy_bands.csv", index=False)

pd.DataFrame(rows).to_csv(f"{OUT}/results_summary.csv", index=False)
for k, v in bands.items():
    v.to_csv(f"{OUT}/R2_temperature_bands_{k.replace(' ', '_').replace('+', 'plus')}.csv", index=False)
pd.concat([v.assign(period=k) for k, v in trend.items()]).to_csv(f"{OUT}/R3_trend_bands.csv", index=False)

# ---- plain-language figures ("of every 100 people") ----------------------------------------
INK, MUTED, LOST = "#191919", "#666666", "#e3e6ea"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 15})


def per100(rows_, title, note, fname, colors):
    n = len(rows_)
    fig, ax = plt.subplots(figsize=(12.5, 1.0 * n + 1.9))
    for i, (lab, loss_) in enumerate(rows_):
        y = n - 1 - i
        still = int(round(100 - loss_))
        ax.barh(y, still, color=colors[i] if isinstance(colors, list) else colors, height=0.62)
        ax.barh(y, 100 - still, left=still, color=LOST, height=0.62)
        ax.text(2, y, f"{still} still walk", va="center", color="white", fontsize=15, fontweight="bold")
        ax.text(101.5, y, f"{100 - still} stay away", va="center", color=MUTED, fontsize=14)
    ax.set_yticks(range(n))
    ax.set_yticklabels([lab for lab, _ in rows_][::-1], color=INK)
    ax.set_xlim(0, 122)
    ax.set_xticks([])
    for sp in ("top", "right", "bottom", "left"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(length=0)
    fig.suptitle(title, x=0.01, ha="left", color=INK, fontsize=17, fontweight="bold")
    fig.text(0.01, 0.02, note, color=MUTED, fontsize=11)
    fig.tight_layout(rect=(0, 0.06, 1, 0.93))
    fig.savefig(f"{OUT}/{fname}", dpi=200, facecolor="white")
    plt.close(fig)


bl = bands["all years"].set_index("band")
per100([("25–30 °C", -bl.loc["25_30", "pct"]), ("30–35 °C", -bl.loc["30_35", "pct"]), ("35 °C and above", -bl.loc["ge35", "pct"])],
       "Melbourne: of every 100 people who usually walk here, on hot hours…",
       "Each sensor compared with itself in hours below 25 °C, same month, weekday and hour. 100 sensors, 2009–2026.",
       "fig1_temperature.png", ["#84b9f3", "#257de0", "#0f4a96"])
per100([(f"{p_}", -trend[p_].set_index("band").loc["ge35", "pct"]) for p_ in periods],
       "Melbourne, above 35 °C: of every 100 people who usually walk here…",
       f"The same {len(bal)} sensors in each period. COVID years 2020–2021 left out.",
       "fig2_trend.png", ["#84b9f3", "#257de0", "#0f4a96"])
labs = {"0-5": "Bare footpath (0–5% tree shade)", "5-10": "5–10% tree shade", "10-20": "10–20% tree shade",
        "20-30": "20–30% tree shade", "30+": "30%+ tree shade"}
per100([(labs[r_.band], r_.loss) for r_ in dose.itertuples()],
       "Melbourne, extreme heat: of every 100 people who usually walk here…",
       "Tree shade = tree canopy over the counted footpath on the sensor's street segment (2021). 100 sensors.",
       "fig3_canopy.png", "#1f8a5a")
print("saved", OUT)
