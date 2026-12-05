"""Pre-submission responses to anticipated reviewer comments (Melbourne).

Usage: python3 analysis/covered_sites_checks.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <melbourne_final_dir> <out_dir>

R1 Cut-points: heat effect as a smooth function of footpath canopy (restricted cubic spline, knots 2.5/10/20/40%),
   with 95% CI, sensor counts per 5% bin, and bare-vs-rest contrasts at 5/10/15/20% (matched model).
R2 Covered footpaths: bare penalty excluding (E1) transport structures (station, underpass, bridge) and
   (E2) also named awnings, car parks, malls, markets and covered laneways (rule fixed before estimation);
   and adding heat x frontage share (share of counted footpath within 2 m of a building, verandah proxy).
   Also writes a priority street-view checklist: all sensors < 5% canopy, then 10 random sensors >= 10%.
R4 Trip purpose: formal tests of group differences in the heat effect and in the bare penalty.
R5 Measurement scale: same sample and model, footpath canopy vs canopy share of all land within 50/100/250 m
   (250 m = scale of earlier Melbourne work). For each: lowest-35 vs rest contrast and per-SD slope.
"""
import glob
import os
import sys

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyfixest as pf
from scipy.stats import chi2, norm

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, RES, OUT = sys.argv[1:6]
os.makedirs(OUT, exist_ok=True)
VC = {"CRV1": "sensor+date_id"}
CRS = 7855
rows = []


def log(sec, label, est, se, p, note=""):
    rows.append({"section": sec, "label": label, "est": est, "se": se, "p": p, "note": note})
    print(f"{sec} {label:<62} {est:7.2f} (se {se:.2f}) p={p:.4f} {note}", flush=True)


inv = pd.read_csv(INV)
inv = inv[inv.location_type == "Outdoor"].set_index("location_id")
fpc = pd.read_csv(FPC).set_index("location_id")
c, _ = cl.prepare(*cl.melbourne(RAW, INV))
c = c[c.sensor.isin(inv.index)].copy()
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c = c.dropna(subset=["canopy"])
c["bare"] = (c.canopy < 10).astype(int)
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)].copy()
BASE = f"heat:log_seats + heat:bld_10 + {cl.CTRL} | stratum"


def fit(f, d=None):
    return pf.fepois(f, data=m if d is None else d, vcov=VC)


# ---- R1 continuous curve ---------------------------------------------------------------------
K = np.array([2.5, 10, 20, 40])


def rcs(x, k=K):
    x = np.asarray(x, float)
    def p3(u): return np.clip(u, 0, None) ** 3
    out = [x]
    kk, km1 = k[-1], k[-2]
    for j in range(len(k) - 2):
        out.append((p3(x - k[j]) - p3(x - km1) * (kk - k[j]) / (kk - km1) + p3(x - kk) * (km1 - k[j]) / (kk - km1)) / (kk - k[0]) ** 2)
    return np.column_stack(out)


B = rcs(m.canopy.values)
for j in range(B.shape[1]):
    m[f"s{j}"] = B[:, j]
ft = fit("count ~ heat + " + " + ".join(f"heat:s{j}" for j in range(B.shape[1])) + f" + {BASE}")
t, V = ft.tidy(), ft._vcov
names = ["heat"] + [f"heat:s{j}" for j in range(B.shape[1])]
idx = [list(t.index).index(n) for n in names]
beta, Vs = t.Estimate.values[idx], V[np.ix_(idx, idx)]
grid = np.arange(0, 60.5, 0.5)
X = np.column_stack([np.ones(len(grid)), rcs(grid)])
est, se = X @ beta, np.sqrt(np.einsum("ij,jk,ik->i", X, Vs, X))
curve = pd.DataFrame({"canopy": grid, "pct": 100 * (np.exp(est) - 1), "lo": 100 * (np.exp(est - 1.96 * se) - 1),
                      "hi": 100 * (np.exp(est + 1.96 * se) - 1)})
curve.to_csv(f"{OUT}/R1_canopy_curve.csv", index=False)
nl = [list(t.index).index(f"heat:s{j}") for j in range(1, B.shape[1])]
w = t.Estimate.values[nl] @ np.linalg.inv(V[np.ix_(nl, nl)]) @ t.Estimate.values[nl]
log("R1", "non-linearity (spline terms beyond linear), Wald chi2", w, 0, 1 - chi2.cdf(w, len(nl)), f"df={len(nl)}")
for cval in (0, 5, 10, 20, 30, 45):
    r = curve.loc[curve.canopy == cval].iloc[0]
    print(f"   canopy {cval:>2}%: heat effect {r.pct:6.1f}% [{r.lo:6.1f}, {r.hi:6.1f}]", flush=True)
cuts = []
for k in (5, 10, 15, 20):
    m["cut"] = (m.canopy < k).astype(int)
    r = fit(f"count ~ heat + heat:cut + {BASE}").tidy().loc["heat:cut"]
    cuts.append({"cut": k, "est": 100 * r.Estimate, "lo": 100 * (r.Estimate - 1.96 * r["Std. Error"]),
                 "hi": 100 * (r.Estimate + 1.96 * r["Std. Error"]), "p": r["Pr(>|t|)"],
                 "n_below": int((fpc.fp_sameside_segment_2021.reindex(m.sensor.unique()) < k).sum())})
    log("R1", f"below {k}% vs rest (log-points)", 100 * r.Estimate, 100 * r["Std. Error"], r["Pr(>|t|)"])
cuts = pd.DataFrame(cuts)
cuts.to_csv(f"{OUT}/R1_cutpoints.csv", index=False)
r4 = pd.read_csv(f"{RES}/R4_canopy_bands.csv")

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": "#e3e3e3", "pdf.fonttype": 42})
INK, MUTED, GRID, BARE, SHADE = "#1a1a1a", "#5f5f5f", "#e3e3e3", "#c08a00", "#00805a"
fig = plt.figure(figsize=(190 / 25.4, 95 / 25.4))
gs = fig.add_gridspec(2, 2, width_ratios=[1.7, 1], height_ratios=[3, 1], hspace=0.08, wspace=0.28)
a = fig.add_subplot(gs[0, 0]); h = fig.add_subplot(gs[1, 0], sharex=a); cp = fig.add_subplot(gs[:, 1])
a.fill_between(curve.canopy, curve.lo, curve.hi, color=SHADE, alpha=0.18, lw=0)
a.plot(curve.canopy, curve.pct, color=SHADE, lw=2, label="Smooth fit (spline), 95% CI")
mids = {"0-5": 2.5, "5-10": 7.5, "10-20": 15, "20-30": 25, "30+": 40}
for rr in r4.itertuples():
    xm = mids[rr.band]
    a.errorbar(xm, -rr.loss, yerr=[[rr.hi - rr.loss], [rr.loss - rr.lo]], fmt="o", ms=4, color=BARE if xm < 10 else INK,
               elinewidth=1, capsize=0, zorder=3)
a.errorbar([], [], fmt="o", ms=4, color=INK, label="Canopy groups (Table 3)")
a.axvspan(0, 10, color=BARE, alpha=0.06, lw=0)
a.set_ylabel("Change in hourly count,\nextreme heat (%)", color=MUTED)
a.set_ylim(-24, 0); a.set_xlim(0, 65)
a.legend(frameon=False, loc="lower right", fontsize=7)
a.set_title("a  Heat loss by footpath canopy", loc="left", fontweight="bold", color=INK, fontsize=9)
cnt = pd.cut(fpc.fp_sameside_segment_2021.reindex(m.sensor.unique()), np.arange(0, 70, 5), right=False).value_counts().sort_index()
h.bar(np.arange(2.5, 67.5, 5)[:len(cnt)], cnt.values, width=4.2, color="#9a9a9a")
for x_, v_ in zip(np.arange(2.5, 67.5, 5)[:len(cnt)], cnt.values):
    if v_:
        h.text(x_, v_ + 0.3, str(v_), ha="center", fontsize=6.5, color=MUTED)
h.set_ylabel("Sensors", color=MUTED); h.set_xlabel("Tree canopy over the counted footpath, 2021 (%)", color=MUTED)
h.set_ylim(0, cnt.max() + 4)
cp.errorbar(cuts.est, np.arange(len(cuts))[::-1], xerr=[cuts.est - cuts.lo, cuts.hi - cuts.est], fmt="o", color=BARE, ms=5,
            elinewidth=1.3, capsize=0)
for i, r in enumerate(cuts.itertuples()):
    cp.text(r.hi + 0.4, len(cuts) - 1 - i, f"{r.est:.1f}  (p = {r.p:.3f}, n = {r.n_below})".replace("-", "\u2212"), va="center", fontsize=6.8, color=INK)
cp.set_yticks(np.arange(len(cuts))[::-1], [f"< {k}%" for k in cuts.cut])
cp.axvline(0, color="#9a9a9a", lw=0.6); cp.set_xlim(-11, 6)
cp.set_xlabel("Extra loss below cut-point (log-points)", color=MUTED)
cp.set_title("b  Alternative cut-points", loc="left", fontweight="bold", color=INK, fontsize=9)
for ax in (a, h, cp):
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(length=0, colors=MUTED)
a.grid(axis="y", color=GRID, lw=0.5); plt.setp(a.get_xticklabels(), visible=False)
fig.savefig(f"{OUT}/fig_canopy_curve.png", dpi=600, facecolor="white", bbox_inches="tight")
fig.savefig(f"{OUT}/fig_canopy_curve.pdf", facecolor="white", bbox_inches="tight")

# ---- R2 covered footpaths ---------------------------------------------------------------------
desc = inv.sensor_desc.fillna("")
E1 = desc.str.contains("Station|Underpass|Myki|Bridge|I-Hub Southern Cross", case=False)
E2 = E1 | desc.str.contains("Awning|Car Park|Mall|QVM|QV Market|Degraves|Arcade|Toilet|Promenade", case=False)
pd.DataFrame({"sensor_desc": desc, "E1_transport": E1, "E2_covered_or_structure": E2,
              "canopy": fpc.fp_sameside_segment_2021.reindex(inv.index)}).to_csv(f"{OUT}/R2_exclusion_flags.csv")
m["bare"] = (m.canopy < 10).astype(int)
for lab, ex in [("all sensors", pd.Series(False, index=inv.index)), ("excl. E1 transport structures", E1),
                ("excl. E2 transport + awning/car park/mall/market/laneway", E2)]:
    d = m[~m.sensor.map(ex).fillna(False)]
    r = fit(f"count ~ heat + heat:bare + {BASE}", d).tidy().loc["heat:bare"]
    log("R2", f"bare penalty, {lab} (n = {d.sensor.nunique()}, bare {d.drop_duplicates('sensor').bare.sum()})",
        100 * r.Estimate, 100 * r["Std. Error"], r["Pr(>|t|)"])
# frontage share: counted footpath within 2 m of a building footprint (verandah proxy)
sh = gpd.read_file(glob.glob(f"{RAW}/sensor_locations_shp/**/*.shp", recursive=True)[0]).to_crs(CRS)
sh["location_id"] = sh.location_id.astype(int)
sh = sh[sh.location_id.isin(inv.index)].drop_duplicates("location_id")
bbox = tuple(sh.to_crs(4326).total_bounds + [-0.003, -0.003, 0.003, 0.003])
fp = gpd.read_file(f"{RAW}/footpaths/footpaths.geojson", bbox=bbox, columns=[]).to_crs(CRS)
pieces = gpd.GeoDataFrame(geometry=list(fp.geometry.buffer(0.3).union_all().geoms), crs=CRS)
pieces["geometry"] = pieces.buffer(-0.3)
pieces = pieces[~pieces.is_empty].reset_index(drop=True)
psi = pieces.sindex
bld = gpd.read_file(f"{RAW}/building_footprints_2023_shp/2023-building-footprints.shp", columns=["footprint_e"], bbox=bbox).to_crs(CRS)
bld = bld[pd.to_numeric(bld.footprint_e, errors="coerce") > 3]
bsi = bld.sindex
can = gpd.read_file(f"{RAW}/canopy_full/canopy_2021.geojson", bbox=bbox, columns=[]).to_crs(CRS)
can_u = can.geometry.union_all()
front, bufc = {}, {}
for r in sh.itertuples():
    piece = pieces.geometry.iloc[psi.nearest(r.geometry, return_all=False)[1][0]].intersection(r.geometry.buffer(50))
    near = bld.geometry.iloc[bsi.query(piece.buffer(5), predicate="intersects")]
    front[r.location_id] = piece.intersection(near.buffer(2).union_all()).area / piece.area if len(near) and piece.area > 0 else 0.0
    for rad in (50, 100, 250):
        buf = r.geometry.buffer(rad)
        bufc.setdefault(rad, {})[r.location_id] = 100 * buf.intersection(can_u).area / buf.area
fr = pd.Series(front)
m["front_z"] = m.sensor.map((fr - fr.mean()) / fr.std())
r = fit(f"count ~ heat + heat:bare + heat:front_z + {BASE}").tidy()
log("R2", "bare penalty + heat x frontage share (verandah proxy)", 100 * r.loc["heat:bare"].Estimate,
    100 * r.loc["heat:bare"]["Std. Error"], r.loc["heat:bare"]["Pr(>|t|)"])
log("R2", "  heat x frontage share (per SD)", 100 * r.loc["heat:front_z"].Estimate, 100 * r.loc["heat:front_z"]["Std. Error"],
    r.loc["heat:front_z"]["Pr(>|t|)"])
cl_ = pd.read_csv(f"{RES}/../awning_coding_sheet.csv")
cl_ = cl_[cl_.location_id.astype(str).str.isdigit()].copy()
cl_["location_id"] = cl_.location_id.astype(int)
cl_["frontage_share_2m"] = cl_.location_id.map(fr).round(2)
low = cl_[cl_.footpath_canopy_pct_2021 < 5].sort_values("footpath_canopy_pct_2021")
hi = cl_[cl_.footpath_canopy_pct_2021 >= 10].sample(10, random_state=2026)
pri = pd.concat([low.assign(priority="1: canopy < 5%"), hi.assign(priority="2: random check, canopy >= 10%")])
pri.to_csv(f"{OUT}/R2_priority_streetview_checklist.csv", index=False)
print(f"checklist: {len(low)} low-canopy + {len(hi)} random sensors", flush=True)

# ---- R4 trip purpose differences ----------------------------------------------------------------
pur = pd.read_csv(f"{RES}/fived_v2/fived_v2_by_sensor.csv").set_index("location_id").purpose
m["comm"] = (m.sensor.map(pur) == "commuter").astype(int)
m["leis"] = (m.sensor.map(pur) == "leisure").astype(int)
r = fit(f"count ~ heat + heat:comm + heat:leis + {cl.CTRL} | stratum").tidy()
for term, lab in [("heat:comm", "heat effect: commuter minus mixed"), ("heat:leis", "heat effect: leisure minus mixed")]:
    log("R4", lab, 100 * r.loc[term].Estimate, 100 * r.loc[term]["Std. Error"], r.loc[term]["Pr(>|t|)"])
ft = fit(f"count ~ heat + heat:bare + heat:comm + heat:leis + heat:bare:comm + heat:bare:leis + heat:log_seats + {cl.CTRL} | stratum")
t, V = ft.tidy(), ft._vcov
for term, lab in [("heat:bare:comm", "bare penalty: commuter minus mixed"), ("heat:bare:leis", "bare penalty: leisure minus mixed")]:
    log("R4", lab, 100 * t.loc[term].Estimate, 100 * t.loc[term]["Std. Error"], t.loc[term]["Pr(>|t|)"])
ii = [list(t.index).index(x) for x in ["heat:bare:comm", "heat:bare:leis"]]
wv = t.Estimate.values[ii] @ np.linalg.inv(V[np.ix_(ii, ii)]) @ t.Estimate.values[ii]
log("R4", "bare penalty differs across the three groups (Wald chi2, df 2)", wv, 0, 1 - chi2.cdf(wv, 2))
i1, i2 = ii
dl = t.Estimate.values[i2] - t.Estimate.values[i1]
sd = np.sqrt(V[i2, i2] + V[i1, i1] - 2 * V[i1, i2])
log("R4", "bare penalty: leisure minus commuter", 100 * dl, 100 * sd, 2 * norm.sf(abs(dl / sd)))
log("R4", "bare penalty within mixed (reference)", 100 * t.loc["heat:bare"].Estimate, 100 * t.loc["heat:bare"]["Std. Error"],
    t.loc["heat:bare"]["Pr(>|t|)"])

# ---- R5 measurement scale --------------------------------------------------------------------
meas = {"footpath (counted side)": m.canopy}
for rad in (50, 100, 250):
    meas[f"all land within {rad} m"] = m.sensor.map(pd.Series(bufc[rad]))
sens = m.drop_duplicates("sensor").set_index("sensor")
for lab, v in meas.items():
    sv = v.groupby(m.sensor).first()
    low35 = sv.rank(method="first") <= 35
    m["lowq"] = m.sensor.map(low35).astype(int)
    m["vz"] = (v - sv.mean()) / sv.std()
    r1 = fit(f"count ~ heat + heat:lowq + {BASE}").tidy().loc["heat:lowq"]
    r2 = fit(f"count ~ heat + heat:vz + {BASE}").tidy().loc["heat:vz"]
    log("R5", f"{lab}: lowest 35 vs rest (log-points)", 100 * r1.Estimate, 100 * r1["Std. Error"], r1["Pr(>|t|)"],
        f"mean {sv.mean():.1f}%")
    log("R5", f"{lab}: per SD (log-points)", 100 * r2.Estimate, 100 * r2["Std. Error"], r2["Pr(>|t|)"])
corr = pd.DataFrame({k: v.groupby(m.sensor).first() for k, v in meas.items()}).corr().round(2)
corr.to_csv(f"{OUT}/R5_canopy_measure_correlations.csv")
print(corr.to_string(), flush=True)
pd.DataFrame(rows).to_csv(f"{OUT}/reviewer_round.csv", index=False)
print("saved", flush=True)
