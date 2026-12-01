"""Built-environment (5D) and building-shade controls for the shade analysis (Melbourne, 100 outdoor sensors).

Usage: python3 analysis/fived_controls.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <out_dir>

Per sensor (MGA zone 55 metres):
  Density      floor_area_ratio_100m  sum(footprint area x height / 3.5 m per storey) / buffer area, 100 m
  Diversity    land_use_entropy_100m  Shannon entropy of ANZSIC 2-digit subdivisions of businesses (CLUE 2024), 100 m
  Destinations businesses_100m        number of business establishments (CLUE 2024), 100 m (log in model)
  Design       street_segments_200m   number of street segments (block faces) within 200 m (smaller blocks = more)
  Distance     dist_tram_m            distance to the nearest tram track
  Access       dist_townhall_m        distance to Melbourne Town Hall (central city)
  Building shade  bldg_height_30m     mean building height within 30 m (area-weighted), tall_share_30m (>= 20 m)
Train stations: the City of Melbourne station layer is no longer published (404), so not included.

Models (matched extreme-heat strata, as main analysis): heat + heat:bare + heat:log_seats + heat:bld_10,
then adding heat x each standardised control, one at a time and all together. Reported: the bare-footpath
penalty (log-points and p), and the continuous canopy slope.
"""
import os
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
CRS = 7855
VC = {"CRV1": "sensor+date_id"}

inv = pd.read_csv(INV)
inv = inv[inv.location_type == "Outdoor"]
s = gpd.GeoDataFrame(inv[["location_id"]], geometry=gpd.points_from_xy(inv.longitude, inv.latitude), crs=4326).to_crs(CRS)

bld = gpd.read_file(f"{RAW}/building_footprints_2023_shp/2023-building-footprints.shp", columns=["footprint_e"]).to_crs(CRS)
bld["h"] = pd.to_numeric(bld.footprint_e, errors="coerce").clip(lower=0).fillna(0)
bus = pd.read_csv(f"{RAW}/business-establishments/business.csv",
                  usecols=["census_year", "industry_anzsic4_code", "longitude", "latitude"])
bus = bus[bus.census_year == bus.census_year.max()].dropna()
bus = gpd.GeoDataFrame(bus, geometry=gpd.points_from_xy(bus.longitude, bus.latitude), crs=4326).to_crs(CRS)
bus["sub"] = (pd.to_numeric(bus.industry_anzsic4_code, errors="coerce") // 100).astype("Int64")
seg = gpd.read_file(f"{RAW}/road-segment/road-segment.geojson", columns=[]).to_crs(CRS)
tram = gpd.read_file(f"{RAW}/tram-tracks/tram-tracks.geojson", columns=[]).to_crs(CRS)
town = gpd.GeoSeries(gpd.points_from_xy([144.9666], [-37.8149]), crs=4326).to_crs(CRS).iloc[0]
tram_u = tram.union_all()

rows = []
for r in s.itertuples():
    b100, b30, b200 = r.geometry.buffer(100), r.geometry.buffer(30), r.geometry.buffer(200)
    cb = gpd.clip(bld, b100)
    far = (cb.area * (cb.h / 3.5).clip(lower=1)).sum() / b100.area
    c30 = gpd.clip(bld, b30)
    a30 = c30.area
    h30 = (a30 * c30.h).sum() / a30.sum() if a30.sum() > 0 else 0.0
    tall = a30[c30.h >= 20].sum() / b30.area
    bb = bus[bus.within(b100)]
    p = bb["sub"].value_counts(normalize=True)
    ent = float(-(p * np.log(p)).sum()) if len(p) else 0.0
    rows.append({"location_id": r.location_id, "floor_area_ratio_100m": far, "bldg_height_30m": h30, "tall_share_30m": tall,
                 "businesses_100m": len(bb), "land_use_entropy_100m": ent,
                 "street_segments_200m": int(seg.intersects(b200).sum()),
                 "dist_tram_m": r.geometry.distance(tram_u), "dist_townhall_m": r.geometry.distance(town)})
fd = pd.DataFrame(rows)
fd.round(3).to_csv(f"{OUT}/fived_by_sensor.csv", index=False)
print(fd.describe().T[["mean", "min", "max"]].round(2), flush=True)

# ---- models -----------------------------------------------------------------------------------
c, _ = cl.prepare(*cl.melbourne(RAW, INV))
fpc = pd.read_csv(FPC).set_index("location_id")
iv = inv.set_index("location_id")
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c = c.dropna(subset=["canopy"])
c["bare"] = (c.canopy < 10).astype(int)
c["can10"] = c.canopy / 10
c["log_seats"] = np.log1p(c.sensor.map(iv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(iv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
fdi = fd.set_index("location_id")
fdi["log_businesses_100m"] = np.log1p(fdi.businesses_100m)
fdi["log_dist_tram_m"] = np.log1p(fdi.dist_tram_m)
VARS = {"floor_area_ratio_100m": "Density: floor-area ratio", "land_use_entropy_100m": "Diversity: land-use mix",
        "log_businesses_100m": "Destinations: businesses (log)", "street_segments_200m": "Design: street segments",
        "log_dist_tram_m": "Distance to tram (log)", "dist_townhall_m": "Distance to central city",
        "bldg_height_30m": "Building shade: mean height", "tall_share_30m": "Building shade: tall buildings"}
for v in VARS:
    x = c.sensor.map(fdi[v]).astype(float)
    c[f"z_{v}"] = (x - x.mean()) / x.std()
print("sensors with bare footpaths, mean of each control (z): ",
      c.drop_duplicates("sensor").groupby("bare")[[f"z_{v}" for v in VARS]].mean().round(2).T.to_string(), flush=True)
mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
BASE = f"heat:log_seats + heat:bld_10 + {cl.CTRL} | stratum"
out = []


def run(label, extra):
    for main in ["heat:bare", "heat:can10"]:
        f = f"count ~ heat + {main} + {extra + ' + ' if extra else ''}{BASE}"
        t = pf.fepois(f, data=m, vcov=VC).tidy().loc[main]
        out.append({"model": label, "term": main, "est_logpts": 100 * t.Estimate, "se": 100 * t["Std. Error"],
                    "p": t["Pr(>|t|)"]})
        print(f"{label:<36} {main:<11} {100*t.Estimate:6.2f} (se {100*t['Std. Error']:.2f}) p={t['Pr(>|t|)']:.4f}", flush=True)


run("Baseline (cafe seats, building cover)", "")
for v, lab in VARS.items():
    run(f"+ {lab}", f"heat:z_{v}")
run("+ all 5D and building shade", " + ".join(f"heat:z_{v}" for v in VARS))
pd.DataFrame(out).to_csv(f"{OUT}/fived_models.csv", index=False)
print("saved", flush=True)
