"""5D built environment at several scales, validation, trip-purpose classes, and the heat/shade models (Melbourne).

Usage: python3 analysis/fived_v2.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <melbourne_final_dir> <out_dir>

Indicators per sensor (MGA55 metres). Block data (CLUE 2024) are apportioned to a buffer by area share.
  Meso, buffers 100 / 200 (main) / 400 m:
    D1 density      jobs_ha (all jobs per ha), dwellings_ha (residential dwellings 2024 per ha)
    D2 diversity    land_use_mix: Shannon entropy of floor space in 9 use groups / ln(9)
    D3 destinations consumer_jobs_ha: retail + food & beverage + arts & recreation + accommodation jobs per ha
  Micro, 25 / 50 (main) / 100 m:
    D4 design       intersections (street segments within 200 m, block-size proxy), footpath_width_m (counted side,
                    2 x area / perimeter), hw_ratio (mean building height within the radius / road corridor width)
    shade           bldg_shade (mean share of footpath in building shadow, 08-18, Nov-Mar; shadow_model.py)
  Distance:
    D5 transit      dist_train_m (metro train stations, PTV GTFS), dist_tram_m (tram stops, PTV GTFS); dist_centre_m
Validation: log(usual daytime count) on standardised 5D (200 m / 50 m), HC1 SEs; VIF.
Trip purpose (behaviour, 2015-2019 counts where available, else 2022-2026):
    commute_index = weekday mean at 08,09,17,18 / weekday mean 11-14; weekend_ratio = weekend / weekday mean 10-18
    k-means (k = 3) on the two log-ratios -> commuter / mixed / leisure.
Models:
    M1 bare penalty, two-way FE (date-hour + sensor x year-month x hour), heat x all 5D at each scale combination
    M2 heat effect by trip purpose (matched strata)
    M3 bare penalty by trip purpose (two-way FE)
    M4 change in >=35 degC loss 2022-26 vs 2015-19 by trip purpose (sensors active in each period)
"""
import glob
import os
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, RES, OUT = sys.argv[1:6]
os.makedirs(OUT, exist_ok=True)
CRS = 7855
V2 = {"CRV1": "sensor+date_id"}

inv = pd.read_csv(INV)
inv = inv[inv.location_type == "Outdoor"]
s = gpd.GeoDataFrame(inv[["location_id"]], geometry=gpd.points_from_xy(inv.longitude, inv.latitude), crs=4326).to_crs(CRS)

# ---- layers -------------------------------------------------------------------------------------
blocks = gpd.read_file(f"{RAW}/clue/blocks.geojson")[["block_id", "geometry"]].to_crs(CRS)
blocks["block_id"] = blocks.block_id.astype(int)
blocks["barea"] = blocks.area
fs = pd.read_csv(f"{RAW}/clue/floor-space-by-use-by-block.csv")
fs = fs[fs.census_year == fs.census_year.max()].groupby("block_id").sum(numeric_only=True)
GROUPS = {"office": ["office"], "retail": ["retail_shop", "retail_stall", "retail_showroom", "retail_cars"],
          "residential": ["house_townhouse", "residential_apartment", "student_accommodation", "institutional_accommodation"],
          "accommodation": ["commercial_accommodation"], "education": ["educational_research"],
          "culture_entertainment": ["entertainment_recreation_indoor", "performances_conferences_ceremonies", "public_display_area"],
          "community_health": ["community_use", "hospital_clinic"],
          "open_space": ["park_reserve", "square_promenade", "sports_and_recreation_outdoor"],
          "industrial": ["manufacturing", "wholesale", "storage", "workshop_studio", "transport_storage_uncovered"]}
fsg = pd.DataFrame({g: fs[[c for c in cols if c in fs.columns]].sum(axis=1) for g, cols in GROUPS.items()})
jb = pd.read_csv(f"{RAW}/clue/employment-by-block-by-clue-industry.csv")
jb = jb[jb.census_year == jb.census_year.max()].groupby("block_id").sum(numeric_only=True)
jb["consumer"] = jb[["retail_trade", "food_and_beverage_services", "arts_and_recreation_services", "accommodation"]].sum(axis=1)
bvals = blocks.set_index("block_id").join(fsg).join(jb[["total_jobs_in_block", "consumer"]]).fillna(0)
bvals = gpd.GeoDataFrame(bvals, geometry="geometry", crs=CRS)
dw = pd.read_csv(f"{RAW}/clue/residential-dwellings.csv", usecols=["census_year", "dwelling_number", "longitude", "latitude"])
dw = dw[dw.census_year == dw.census_year.max()].dropna()
dw = gpd.GeoDataFrame(dw, geometry=gpd.points_from_xy(dw.longitude, dw.latitude), crs=4326).to_crs(CRS)


def stops(mode, train=False):
    t = pd.read_csv(f"{RAW}/gtfs/m{mode}/stops.txt")
    if train:
        t = t[t.stop_name.str.contains("Station", case=False, na=False)]
    return gpd.GeoSeries(gpd.points_from_xy(t.stop_lon, t.stop_lat), crs=4326).to_crs(CRS).union_all()


train, tram = stops(2, train=True), stops(3)
seg = gpd.read_file(f"{RAW}/road-segment/road-segment.geojson", columns=[]).to_crs(CRS)
corr = gpd.read_file(f"{RAW}/road-corridors/road-corridors.geojson", columns=[]).to_crs(CRS)
corr = corr[corr.geometry.notna() & corr.geom_type.isin(["Polygon", "MultiPolygon"])]
bld = gpd.read_file(f"{RAW}/building_footprints_2023_shp/2023-building-footprints.shp", columns=["footprint_e"]).to_crs(CRS)
bld["h"] = pd.to_numeric(bld.footprint_e, errors="coerce").clip(lower=0).fillna(0)
fp = gpd.read_file(f"{RAW}/footpaths/footpaths.geojson", columns=[]).to_crs(CRS)
sens_shp = gpd.read_file(glob.glob(f"{RAW}/sensor_locations_shp/**/*.shp", recursive=True)[0]).to_crs(CRS)
pieces = gpd.GeoDataFrame(geometry=list(fp.geometry.buffer(0.3).union_all().geoms), crs=CRS)
pieces["geometry"] = pieces.buffer(-0.3)
pieces = pieces[~pieces.is_empty].reset_index(drop=True)
psi = pieces.sindex
centre = gpd.GeoSeries(gpd.points_from_xy([144.9666], [-37.8149]), crs=4326).to_crs(CRS).iloc[0]
sh = pd.read_csv(f"{RES}/shadow/shade_by_hour.csv")
bshade = sh[sh.sun_elev > 2].groupby("location_id").bldg_shade.mean()
print("layers loaded", flush=True)


def meso(pt, r):
    buf = pt.buffer(r)
    a = buf.area / 1e4
    x = gpd.clip(bvals, buf)
    w = (x.area / x.barea).values[:, None]
    v = (x[list(GROUPS) + ["total_jobs_in_block", "consumer"]].values * w).sum(axis=0)
    g = dict(zip(list(GROUPS) + ["jobs", "consumer"], v))
    fl = np.array([g[k] for k in GROUPS])
    p = fl / fl.sum() if fl.sum() > 0 else fl
    ent = float(-(p[p > 0] * np.log(p[p > 0])).sum() / np.log(len(GROUPS)))
    return {f"jobs_ha_{r}": g["jobs"] / a, f"consumer_jobs_ha_{r}": g["consumer"] / a, f"land_use_mix_{r}": ent,
            f"dwellings_ha_{r}": dw[dw.within(buf)].dwelling_number.sum() / a}


def micro(pt, r):
    buf = pt.buffer(r)
    piece = pieces.geometry.iloc[psi.nearest(pt, return_all=False)[1][0]].intersection(buf)
    width = 2 * piece.area / piece.length if piece.length > 0 else np.nan
    cb = gpd.clip(bld, buf)
    h = (cb.area * cb.h).sum() / cb.area.sum() if cb.area.sum() > 0 else 0.0
    cc = gpd.clip(corr, buf)
    cw = (2 * cc.area / cc.length).max() if len(cc) else np.nan
    return {f"footpath_width_m_{r}": width, f"hw_ratio_{r}": h / cw if cw and cw > 0 else np.nan}


rows = []
for r in s.itertuples():
    p = r.geometry
    d = {"location_id": r.location_id, "dist_train_m": p.distance(train), "dist_tram_m": p.distance(tram),
         "dist_centre_m": p.distance(centre), "intersections_200": int(seg.intersects(p.buffer(200)).sum()),
         "bldg_shade": bshade.get(r.location_id, np.nan)}
    for rr in (100, 200, 400):
        d.update(meso(p, rr))
    for rr in (25, 50, 100):
        d.update(micro(p, rr))
    rows.append(d)
fd = pd.DataFrame(rows)

# ---- trip purpose from counts --------------------------------------------------------------------
raw, w, st = cl.melbourne(RAW, INV)
raw = raw.dropna(subset=["count"])
raw = raw[~raw.dt.between(*cl.COVID)]
raw["h"], raw["wd"], raw["y"] = raw.dt.dt.hour, raw.dt.dt.weekday < 5, raw.dt.dt.year
feat = []
for sid, d in raw.groupby("sensor"):
    d = d[d.y.between(2015, 2019)] if (d.y.between(2015, 2019)).sum() > 5000 else d[d.y >= 2022]
    wdm = d[d.wd].groupby("h")["count"].mean()
    if len(wdm) < 20:
        continue
    peak = wdm.reindex([8, 9, 17, 18]).mean() / wdm.reindex(range(11, 15)).mean()
    we = d[~d.wd & d.h.between(10, 18)]["count"].mean() / d[d.wd & d.h.between(10, 18)]["count"].mean()
    feat.append({"location_id": sid, "commute_index": peak, "weekend_ratio": we})
feat = pd.DataFrame(feat).replace([np.inf, -np.inf], np.nan).dropna()
X = np.log(feat[["commute_index", "weekend_ratio"]].values)
X = (X - X.mean(0)) / X.std(0)
best = None
rng = np.random.default_rng(7)
for _ in range(50):  # simple k-means with restarts
    cen = X[rng.choice(len(X), 3, replace=False)]
    for _ in range(100):
        lab = np.argmin(((X[:, None, :] - cen[None]) ** 2).sum(-1), 1)
        new = np.array([X[lab == k].mean(0) if (lab == k).any() else cen[k] for k in range(3)])
        if np.allclose(new, cen):
            break
        cen = new
    sse = ((X - cen[lab]) ** 2).sum()
    if best is None or sse < best[0]:
        best = (sse, lab.copy(), cen.copy())
_, lab, cen = best
order = {"commuter": int(np.argmax(cen[:, 0] - cen[:, 1])), "leisure": int(np.argmax(cen[:, 1] - cen[:, 0]))}
order["mixed"] = ({0, 1, 2} - set(order.values())).pop()
inv_order = {v: k for k, v in order.items()}
feat["purpose"] = [inv_order[k] for k in lab]
fd = fd.merge(feat, on="location_id", how="left")
fd.round(4).to_csv(f"{OUT}/fived_v2_by_sensor.csv", index=False)
print(feat.groupby("purpose")[["commute_index", "weekend_ratio"]].median().round(2).assign(n=feat.purpose.value_counts()).to_string(),
      flush=True)

# ---- validation ---------------------------------------------------------------------------------
r1 = pd.read_csv(f"{RES}/R1_people_per_sensor.csv").set_index("sensor")
fd["log_volume"] = np.log(fd.location_id.map(r1.normal))
VAL = ["jobs_ha_200", "dwellings_ha_200", "land_use_mix_200", "consumer_jobs_ha_200", "intersections_200",
       "footpath_width_m_50", "hw_ratio_50", "dist_train_m", "dist_tram_m"]
v = fd.dropna(subset=VAL + ["log_volume"]).copy()
for c_ in VAL:
    v[f"z_{c_}"] = (v[c_] - v[c_].mean()) / v[c_].std()
fit = pf.feols("log_volume ~ " + " + ".join(f"z_{c_}" for c_ in VAL), data=v, vcov="hetero")
vt = fit.tidy()
vt.to_csv(f"{OUT}/validation_volume_model.csv")
print(f"validation: n = {len(v)}, R2 = {fit._r2:.2f}", flush=True)
print(vt[["Estimate", "Std. Error", "Pr(>|t|)"]].round(3).to_string(), flush=True)
Z = v[[f"z_{c_}" for c_ in VAL]].values
vif = {}
for i, c_ in enumerate(VAL):
    y_, Xo = Z[:, i], np.column_stack([np.ones(len(Z)), np.delete(Z, i, 1)])
    b_ = np.linalg.lstsq(Xo, y_, rcond=None)[0]
    r2 = 1 - ((y_ - Xo @ b_) ** 2).sum() / ((y_ - y_.mean()) ** 2).sum()
    vif[c_] = 1 / (1 - r2)
pd.Series(vif, name="VIF").round(2).to_csv(f"{OUT}/validation_vif.csv")
print("VIF:", {k: round(x, 1) for k, x in vif.items()}, flush=True)

# ---- panel ---------------------------------------------------------------------------------------
c, _ = cl.prepare(raw.assign(count=raw["count"]) if False else cl.melbourne(RAW, INV)[0], w, st)
fpc = pd.read_csv(FPC).set_index("location_id")
iv = inv.set_index("location_id")
c = c[c.sensor.isin(fd.location_id)].copy()
c["bare"] = (c.sensor.map(fpc.fp_sameside_segment_2021) < 10).astype(int)
c["log_seats"] = np.log1p(c.sensor.map(iv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
c["purpose"] = c.sensor.map(fd.set_index("location_id").purpose)
c["dth"] = c.dt.dt.strftime("%Y%m%d%H")
c["sym_h"] = c.sensor.astype(str) + "_" + c.dt.dt.strftime("%Y%m") + "_" + c.hour.astype(str)
fdi = fd.set_index("location_id")
models = []


def zcols(cols):
    out = []
    for col in cols:
        x = c.sensor.map(fdi[col]).astype(float)
        x = np.log1p(x) if col.startswith(("jobs", "dwellings", "consumer", "dist")) else x
        x = x.fillna(x.mean())
        c[f"z_{col}"] = (x - x.mean()) / x.std()
        out.append(f"heat:z_{col}")
    return " + ".join(out)


for meso_r in (100, 200, 400):
    for micro_r in (25, 50, 100):
        cols = [f"jobs_ha_{meso_r}", f"dwellings_ha_{meso_r}", f"land_use_mix_{meso_r}", f"consumer_jobs_ha_{meso_r}",
                "intersections_200", f"footpath_width_m_{micro_r}", f"hw_ratio_{micro_r}", "dist_train_m", "dist_tram_m",
                "dist_centre_m", "bldg_shade"]
        t = pf.fepois(f"count ~ heat:bare + heat:log_seats + {zcols(cols)} | dth + sym_h", data=c, vcov=V2).tidy().loc["heat:bare"]
        models.append({"model": "M1 multiscale", "meso_m": meso_r, "micro_m": micro_r, "est_logpts": 100 * t.Estimate,
                       "se": 100 * t["Std. Error"], "p": t["Pr(>|t|)"]})
        print(f"M1 meso {meso_r} micro {micro_r}: heat x bare {100*t.Estimate:.2f} (se {100*t['Std. Error']:.2f}) p={t['Pr(>|t|)']:.4f}",
              flush=True)

mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
for pur in ["commuter", "mixed", "leisure"]:
    d = m[m.purpose == pur]
    t = pf.fepois(f"count ~ heat + {cl.CTRL} | stratum", data=d, vcov=V2).tidy().loc["heat"]
    models.append({"model": "M2 heat effect", "purpose": pur, "sensors": d.sensor.nunique(), "est_logpts": 100 * t.Estimate,
                   "pct": 100 * (np.exp(t.Estimate) - 1), "se": 100 * t["Std. Error"], "p": t["Pr(>|t|)"]})
    print(f"M2 {pur:<9} ({d.sensor.nunique()} sensors): heat {100*(np.exp(t.Estimate)-1):.1f}% p={t['Pr(>|t|)']:.4f}", flush=True)
    d2 = c[c.purpose == pur]
    t = pf.fepois("count ~ heat:bare + heat:log_seats | dth + sym_h", data=d2, vcov=V2).tidy().loc["heat:bare"]
    models.append({"model": "M3 bare penalty", "purpose": pur, "sensors": d2.sensor.nunique(),
                   "bare_sensors": int(d2.drop_duplicates("sensor").bare.sum()), "est_logpts": 100 * t.Estimate,
                   "se": 100 * t["Std. Error"], "p": t["Pr(>|t|)"]})
    print(f"M3 {pur:<9} bare {int(d2.drop_duplicates('sensor').bare.sum())}: heat x bare {100*t.Estimate:.2f} p={t['Pr(>|t|)']:.4f}",
          flush=True)

c["late"] = (c.dt >= "2022-01-01").astype(int)
c["early"] = (c.dt < "2015-01-01").astype(int)
for b in ["25_30", "30_35", "ge35"]:
    c[f"b{b}"] = (c.band == b).astype(int)
BT = " + ".join(f"b{b} + b{b}:early + b{b}:late" for b in ["25_30", "30_35", "ge35"])
for pur in ["commuter", "mixed", "leisure"]:
    d = c[c.purpose == pur]
    k = d.groupby("stratum").band.nunique()
    d = d[d.stratum.isin(k[k > 1].index)]
    t = pf.fepois(f"count ~ {BT} + {cl.CTRL} | stratum", data=d, vcov=V2).tidy()
    r = t.loc["bge35:late"]
    models.append({"model": "M4 trend >=35 late vs 2015-19", "purpose": pur, "sensors": d.sensor.nunique(),
                   "est_logpts": 100 * r.Estimate, "se": 100 * r["Std. Error"], "p": r["Pr(>|t|)"],
                   "ge35_2015_19_pct": 100 * (np.exp(t.loc["bge35"].Estimate) - 1),
                   "ge35_2022_26_pct": 100 * (np.exp(t.loc["bge35"].Estimate + r.Estimate) - 1)})
    x = models[-1]
    print(f"M4 {pur:<9}: >=35 loss {x['ge35_2015_19_pct']:.1f}% -> {x['ge35_2022_26_pct']:.1f}%, change {x['est_logpts']:.1f} "
          f"p={x['p']:.4f}", flush=True)
pd.DataFrame(models).to_csv(f"{OUT}/fived_v2_models.csv", index=False)
print("saved", flush=True)
