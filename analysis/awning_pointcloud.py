"""Detect overhead cover (awnings, verandahs, canopies, station roofs) above each sensor's counted footpath
from the City of Melbourne 2018 3D point cloud, and test the shade result with it.

Usage: python3 analysis/awning_pointcloud.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <las_dir> <out_dir>

Footpath: counted-side piece within 25 m of the sensor (the area people walk past the counter).
Per 0.5 m cell: highest point (height above a 25 m-window ground estimate) and its colour.
Overhead cover cell (v2) = height 2.4-7 m above the footpath ground (10th percentile on the path and road corridor within 15 m), more than 1 m from a
building footprint,, not vegetation (excess green 2G-R-B <= 20 on 0-255 scale), outside
2018 and 2021 canopy polygons and outside building footprints (the building itself is not cover over the path).
cover_share = covered cells / footpath cells. Also tree share from the same data (vegetation cells 2.4-40 m).
Models (matched, as main): bare penalty + heat x cover_share; excluding sensors with cover_share >= 0.25.
"""
import glob
import os
import sys

import geopandas as gpd
import laspy
import numpy as np
import pandas as pd
import pyfixest as pf
import shapely
from rasterio import features
from rasterio.transform import from_origin
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, LAS, OUT = sys.argv[1:6]
os.makedirs(OUT, exist_ok=True)
CRS, RES = 7855, 0.5
inv = pd.read_csv(INV)
inv = inv[inv.location_type == "Outdoor"].set_index("location_id")
sh = gpd.read_file(glob.glob(f"{RAW}/sensor_locations_shp/**/*.shp", recursive=True)[0]).to_crs(CRS)
sh["location_id"] = sh.location_id.astype(int)
sh = sh[sh.location_id.isin(inv.index)].drop_duplicates("location_id").set_index("location_id")
bbox = tuple(sh.to_crs(4326).total_bounds + [-0.003, -0.003, 0.003, 0.003])
fp = gpd.read_file(f"{RAW}/footpaths/footpaths.geojson", bbox=bbox, columns=[]).to_crs(CRS)
pieces = gpd.GeoDataFrame(geometry=list(fp.geometry.buffer(0.3).union_all().geoms), crs=CRS)
pieces["geometry"] = pieces.buffer(-0.3)
pieces = pieces[~pieces.is_empty].reset_index(drop=True)
psi = pieces.sindex
corr = gpd.read_file(f"{RAW}/road-corridors/road-corridors.geojson", bbox=bbox, columns=[]).to_crs(CRS)
corr = corr[corr.geom_type.isin(["Polygon", "MultiPolygon"])]
bld = gpd.read_file(f"{RAW}/building_footprints_2023_shp/2023-building-footprints.shp", columns=[], bbox=bbox).to_crs(CRS)
can = pd.concat([gpd.read_file(f"{RAW}/canopy_full/canopy_{y}.geojson", bbox=bbox, columns=[]).to_crs(CRS) for y in (2018, 2021)])
tiles = gpd.read_file(f"{RAW}/pointcloud/tiles.gpkg").to_crs(CRS)
area = {}
for sid, r in sh.iterrows():
    piece = pieces.geometry.iloc[psi.nearest(r.geometry, return_all=False)[1][0]].intersection(r.geometry.buffer(25))
    area[sid] = piece
rows = []
for name in sorted(set(tiles.name)):
    f = f"{LAS}/{name}.las"
    if not os.path.exists(f):
        continue
    tb = tiles[tiles.name == name].geometry.iloc[0]
    sids = [s for s, a in area.items() if a.intersects(tb)]
    if not sids:
        continue
    las = laspy.read(f)
    x, y, z = np.asarray(las.x), np.asarray(las.y), np.asarray(las.z)
    rr, gg, bb = (np.asarray(getattr(las, c)).astype(float) for c in ("red", "green", "blue"))
    if max(rr.max(), gg.max(), bb.max()) > 255:
        rr, gg, bb = rr / 256, gg / 256, bb / 256
    x0, y1 = np.floor(x.min()), np.ceil(y.max())
    nx, ny = int(np.ceil((x.max() - x0) / RES)) + 1, int(np.ceil((y1 - y.min()) / RES)) + 1
    ix, iy = ((x - x0) / RES).astype(int), ((y1 - y) / RES).astype(int)
    flat = iy * nx + ix
    order = np.lexsort((z, flat))            # highest point per cell = last in each group
    last = np.r_[flat[order][1:] != flat[order][:-1], True]
    top = order[last]
    surf = np.full(ny * nx, np.nan); surf[flat[top]] = z[top]
    exg = np.full(ny * nx, np.nan); exg[flat[top]] = 2 * gg[top] - rr[top] - bb[top]
    surf, exg = surf.reshape(ny, nx), exg.reshape(ny, nx)
    g = np.full(ny * nx, np.inf); np.minimum.at(g, flat, z); g = g.reshape(ny, nx)
    g[np.isinf(g)] = np.nanmax(z)
    ground = ndimage.uniform_filter(ndimage.minimum_filter(g, size=int(25 / RES)), size=int(5 / RES))
    h = surf - ground
    tr = from_origin(x0, y1, RES, RES)
    tbox = shapely.box(x0, y1 - ny * RES, x0 + nx * RES, y1)
    def mask(gs):
        gs = [gg_ for gg_ in gs if gg_ is not None and not gg_.is_empty and gg_.intersects(tbox)]
        return features.rasterize(((gg_, 1) for gg_ in gs), out_shape=(ny, nx), transform=tr, fill=0, dtype="uint8").astype(bool) if gs else np.zeros((ny, nx), bool)
    bq = bld.geometry.values[bld.sindex.query(tbox, predicate="intersects")]
    bmask = mask(list(bq))
    bmask1 = mask([g_.buffer(1.0) for g_ in bq])
    cmask = mask(list(can.geometry.values[can.sindex.query(tbox, predicate="intersects")]))
    for sid in sids:
        fm = mask([area[sid].intersection(tbox)]) & np.isfinite(h)
        if fm.sum() < 4:
            continue
        # v2: ground = 10th percentile of surface heights on the footpath itself (fixes bridges and slopes);
        # exclude cells within 1 m of a building footprint (facade smear in photogrammetric clouds); cover 2.4-7 m
        zf = surf[fm]
        rz = mask([area[sid].buffer(15).intersection(corr.geometry.union_all()).intersection(tbox)]) & np.isfinite(surf) & ~bmask
        g0 = np.nanpercentile(np.r_[zf, surf[rz]], 10)
        hv, ev = zf - g0, exg[fm]
        veg = ev > 20
        near_b = bmask1[fm]
        cover = (hv >= 2.4) & (hv <= 7) & ~veg & ~cmask[fm] & ~near_b
        tree = (hv >= 2.4) & (hv <= 40) & (veg | cmask[fm])
        rows.append({"location_id": sid, "tile": name, "cells": int(fm.sum()), "cover_cells": int(cover.sum()),
                     "tree_cells": int(tree.sum())})
    print(name, "sensors", len(sids), flush=True)
a = pd.DataFrame(rows).groupby("location_id")[["cells", "cover_cells", "tree_cells"]].sum()
a["cover_share"] = a.cover_cells / a.cells
a["pc_tree_share"] = a.tree_cells / a.cells
a["canopy_2021"] = a.index.map(pd.read_csv(FPC).set_index("location_id").fp_sameside_segment_2021)
a["sensor_desc"] = a.index.map(inv.sensor_desc)
a.round(3).to_csv(f"{OUT}/overhead_cover_by_sensor.csv")
print(a.cover_share.describe().round(3).to_dict(), flush=True)
print("sensors with cover >= 25%:", (a.cover_share >= 0.25).sum(), "; among canopy < 10%:",
      ((a.cover_share >= 0.25) & (a.canopy_2021 < 10)).sum(), flush=True)
print("corr point-cloud tree share vs 2021 footpath canopy:", round(a.pc_tree_share.corr(a.canopy_2021 / 100), 2), flush=True)
print(a.sort_values("cover_share", ascending=False).head(15)[["sensor_desc", "canopy_2021", "cover_share", "pc_tree_share"]].round(2).to_string(), flush=True)

# ---- models -----------------------------------------------------------------------------------
c, _ = cl.prepare(*cl.melbourne(RAW, INV))
fpc = pd.read_csv(FPC).set_index("location_id")
c = c[c.sensor.isin(a.index)].copy()
c["canopy"] = c.sensor.map(fpc.fp_sameside_segment_2021)
c["bare"] = (c.canopy < 10).astype(int)
c["log_seats"] = np.log1p(c.sensor.map(inv.cafe_seats_50m)); c["log_seats"] -= c.log_seats.mean()
b = c.sensor.map(inv.building_cover_50m); c["bld_10"] = (b - b.mean()) / 10
c["cover10"] = c.sensor.map(a.cover_share) * 10
c["covered_bare"] = ((c.canopy < 10) | (c.sensor.map(a.cover_share) >= 0.25)).astype(int)
c["bare_uncovered"] = ((c.canopy < 10) & (c.sensor.map(a.cover_share) < 0.25)).astype(int)
mix = c.groupby("stratum").heat.agg(["min", "max"])
m = c[c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index)]
VC = {"CRV1": "sensor+date_id"}
BASE = f"heat:log_seats + heat:bld_10 + {cl.CTRL} | stratum"
res = []
for lab, f, d, term in [
        ("main (same sensors)", f"count ~ heat + heat:bare + {BASE}", m, "heat:bare"),
        ("+ heat x overhead cover (per 10 pts)", f"count ~ heat + heat:bare + heat:cover10 + {BASE}", m, "heat:bare"),
        ("  heat x overhead cover (per 10 pts)", f"count ~ heat + heat:bare + heat:cover10 + {BASE}", m, "heat:cover10"),
        ("excluding sensors with overhead cover >= 25%", f"count ~ heat + heat:bare + {BASE}",
         m[m.sensor.map(a.cover_share) < 0.25], "heat:bare"),
        ("bare AND uncovered vs rest", f"count ~ heat + heat:bare_uncovered + {BASE}", m, "heat:bare_uncovered")]:
    t = pf.fepois(f, data=d, vcov=VC).tidy().loc[term]
    res.append({"model": lab, "est_logpts": 100 * t.Estimate, "se": 100 * t["Std. Error"], "p": t["Pr(>|t|)"],
                "sensors": d.sensor.nunique(), "bare": int(d.drop_duplicates("sensor").bare.sum())})
    print(f"{lab:<48} {100*t.Estimate:6.2f} (se {100*t['Std. Error']:.2f}) p={t['Pr(>|t|)']:.4f} n={d.sensor.nunique()}", flush=True)
pd.DataFrame(res).to_csv(f"{OUT}/overhead_cover_models.csv", index=False)
print("saved", flush=True)
