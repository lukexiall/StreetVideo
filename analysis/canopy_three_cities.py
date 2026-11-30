"""Rough three-city canopy check with one consistent tree-cover source (ESA WorldCover 2021, 10 m).

Usage: python3 analysis/canopy_three_cities.py <melbourne_raw_dir> <inventory_csv> <city_data_dir> <footpath_canopy_csv> <out_dir>

For every sensor: share of 10 m pixels classed 'tree cover' (class 10) within 50 m, and the
sensor's own heat effect (extreme-heat hours vs matched ordinary hours, each city's own 90th
percentile, Poisson with sensor x year-month x weekday x hour strata, weather controls).
Descriptive only: Sydney has 4 sensors and Brisbane 15, too few for a within-city test.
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
import rasterio
from rasterio.windows import from_bounds

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

MEL_RAW, INV, CITY, FPC, OUT = sys.argv[1:6]
os.makedirs(OUT, exist_ok=True)
TILE = "/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{}_Map.tif"


def tile_name(lat, lon):
    la, lo = int(np.floor(lat / 3) * 3), int(np.floor(lon / 3) * 3)
    return f"{'S' if la < 0 else 'N'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}"


def tree_share(lat, lon, radius=50.0):
    dlat, dlon = radius / 111320 * 1.3, radius / (111320 * np.cos(np.radians(lat))) * 1.3
    with rasterio.open(TILE.format(tile_name(lat, lon))) as r:
        win = from_bounds(lon - dlon, lat - dlat, lon + dlon, lat + dlat, r.transform)
        a = r.read(1, window=win, boundless=True, fill_value=0)
        t = r.window_transform(win)
    rows, cols = np.indices(a.shape)
    xs, ys = rasterio.transform.xy(t, rows.ravel(), cols.ravel())
    dx = (np.array(xs) - lon) * 111320 * np.cos(np.radians(lat))
    dy = (np.array(ys) - lat) * 111320
    inside = (dx ** 2 + dy ** 2) <= radius ** 2
    v = a.ravel()[inside]
    return 100 * (v == 10).mean()


# ---- sensor locations ------------------------------------------------------
inv = pd.read_csv(INV)
s = gpd.read_file(glob.glob(f"{MEL_RAW}/sensor_locations_shp/**/*.shp", recursive=True)[0])
s["location_id"] = s.location_id.astype(int)
mel_pts = pd.DataFrame({"city": "Melbourne", "sensor": s.location_id.astype(str), "lat": s.geometry.y, "lon": s.geometry.x})
mel_pts = mel_pts[mel_pts.sensor.isin(inv[inv.location_type == "Outdoor"].location_id.astype(str))]
syd = pd.read_csv(f"{CITY}/sydney/sites.csv")
syd_pts = pd.DataFrame({"city": "Sydney", "sensor": syd.SiteID, "lat": syd.y, "lon": syd.x, "name": syd.Location})
b = pd.read_csv(f"{CITY}/brisbane/pedestrian_movement_counts.csv", sep=None, engine="python",
                usecols=lambda c: c.lstrip("﻿") in ("sensor_location_guid", "lat", "lon", "location", "sensor_location"))
b.columns = [c.lstrip("﻿") for c in b.columns]
b = b.drop_duplicates("sensor_location_guid")
bri_pts = pd.DataFrame({"city": "Brisbane", "sensor": b.sensor_location_guid, "lat": b.lat, "lon": b.lon,
                        "name": b.location + " – " + b.sensor_location})
pts = pd.concat([mel_pts, syd_pts, bri_pts], ignore_index=True)
pts["esa_tree_50m"] = [tree_share(la, lo) for la, lo in zip(pts.lat, pts.lon)]
print(pts.groupby("city").esa_tree_50m.describe().round(1).to_string(), flush=True)

# validation against Melbourne's footpath canopy
fpc = pd.read_csv(FPC)
v = pts[pts.city == "Melbourne"].merge(fpc.assign(sensor=fpc.location_id.astype(str)), on="sensor")
print("Melbourne: corr(ESA tree 50 m, footpath canopy segment) =", round(v.esa_tree_50m.corr(v.fp_sameside_segment_2021), 2),
      "| corr with both-sides footpath 50 m =", round(v.esa_tree_50m.corr(v.fp_bothsides_50m_2021), 2), flush=True)

# ---- per-sensor heat effects -----------------------------------------------
eff = []
for city, (raw, w, st) in [("Melbourne", cl.melbourne(MEL_RAW, INV)), ("Sydney", cl.sydney(CITY)),
                           ("Brisbane", cl.brisbane(CITY))]:
    c, _ = cl.prepare(raw, w, st)
    mix = c.groupby("stratum").heat.agg(["min", "max"])
    c = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
    c["sensor_c"] = c.sensor.astype(str)
    t = pf.fepois(f"count ~ heat:C(sensor_c) + {cl.CTRL} | stratum", data=c, vcov={"CRV1": "date_id"}).tidy()
    for term, r in t.iterrows():
        if term.startswith("heat:C(sensor_c)"):
            sid = term.split("[")[-1].rstrip("]").replace("T.", "")
            eff.append({"city": city, "sensor": sid, "heat_loss_pct": -100 * (np.exp(r.Estimate) - 1),
                        "se": r["Std. Error"], "mean_count": c[c.sensor_c == sid]["count"].mean()})
    print(city, "sensor effects:", sum(e["city"] == city for e in eff), flush=True)
eff = pd.DataFrame(eff)
d = pts.merge(eff, on=["city", "sensor"])
d.to_csv(f"{OUT}/canopy_three_cities.csv", index=False)

# simple summary: low (<10%) vs higher tree cover, per city
d["tree_group"] = np.where(d.esa_tree_50m < 10, "<10% trees", ">=10% trees")
summ = d.groupby(["city", "tree_group"]).agg(sensors=("sensor", "size"), mean_loss=("heat_loss_pct", "mean"),
                                             mean_tree=("esa_tree_50m", "mean")).round(1)
summ.to_csv(f"{OUT}/canopy_three_cities_summary.csv")
print(summ.to_string())

# ---- figure ------------------------------------------------------------------
COL = {"Melbourne": "#257de0", "Sydney": "#f47230", "Brisbane": "#00b894"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13})
fig, ax = plt.subplots(figsize=(10.5, 6.2))
for city in ["Melbourne", "Sydney", "Brisbane"]:
    g = d[d.city == city]
    ax.scatter(g.esa_tree_50m, g.heat_loss_pct, s=np.clip(g.mean_count / 8, 25, 260), color=COL[city],
               alpha=0.55 if city == "Melbourne" else 0.9, edgecolor="white", linewidth=1,
               label=f"{city} ({len(g)} sensors)")
ax.axhline(0, color="#666666", lw=1)
ax.set_xlabel("Tree cover within 50 m of the sensor (%, ESA WorldCover 2021)", color="#666666")
ax.set_ylabel("Fewer pedestrians in extreme-heat hours (%)", color="#666666")
ax.legend(frameon=False, loc="upper right")
ax.grid(color="#e5e5e5", lw=0.8)
ax.set_axisbelow(True)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
fig.text(0.01, 0.01, "Each dot = one sensor; dot size = typical footfall. Rough check with one satellite source for all cities; "
         "Sydney and Brisbane have too few sensors for a formal test.", color="#666666", fontsize=10, wrap=True)
fig.tight_layout(rect=(0, 0.06, 1, 1))
fig.savefig(f"{OUT}/canopy_three_cities.png", dpi=200, facecolor="white")
print("saved")
