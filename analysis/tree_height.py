"""Tree crown heights from the City of Melbourne 2018 3D point cloud, for crowns near the 100 outdoor sensors.

Usage: python3 analysis/tree_height.py <melbourne_raw_dir> <inventory_csv> <las_dir> <out_gpkg>

Per tile (1 m grid):
  surface  = highest point in each 1 m cell (photogrammetric point cloud, May 2018, 7.5 cm GSD)
  ground   = lowest point in each 5 m cell, then the minimum over a 25 m window (bare-earth approximation),
             smoothed; height above ground = surface - ground.
Per crown (2021 canopy polygons within 160 m of a sensor): top height = 95th percentile of heights inside the crown;
base height assumed 0.4 x top (min 2 m), a common clear-trunk ratio for street trees.
Output: crowns with top_h, base_h, n_cells; used by shadow_model.py --crowns.
"""
import glob
import os
import sys

import geopandas as gpd
import laspy
import numpy as np
import pandas as pd
import shapely
from rasterio import features
from rasterio.transform import from_origin
from scipy import ndimage

RAW, INV, LAS, OUT = sys.argv[1:5]
CRS = 7855
inv = pd.read_csv(INV)
inv = inv[inv.location_type == "Outdoor"]
s = gpd.GeoDataFrame(geometry=gpd.points_from_xy(inv.longitude, inv.latitude), crs=4326).to_crs(CRS)
area = s.buffer(160).union_all()
bbox = tuple(gpd.GeoSeries([area], crs=CRS).to_crs(4326).total_bounds)
can = gpd.read_file(f"{RAW}/canopy_full/canopy_2021.geojson", bbox=bbox, columns=[]).to_crs(CRS)
can = can.explode(index_parts=False).reset_index(drop=True)
can = can[can.intersects(area)].reset_index(drop=True)
can["cid"] = np.arange(1, len(can) + 1)
print(f"crowns near sensors: {len(can)}", flush=True)
heights = {}
for f in sorted(glob.glob(f"{LAS}/*.las")):
    las = laspy.read(f)
    x, y, z = np.asarray(las.x), np.asarray(las.y), np.asarray(las.z)
    x0, y1 = np.floor(x.min()), np.ceil(y.max())
    nx, ny = int(np.ceil(x.max() - x0)) + 1, int(np.ceil(y1 - y.min())) + 1
    ix, iy = ((x - x0)).astype(int), ((y1 - y)).astype(int)
    surf = np.full((ny, nx), -np.inf)
    np.maximum.at(surf, (iy, ix), z)
    # ground: min in 5 m cells, then min filter 25 m, then mean smoothing
    gx, gy = ix // 5, iy // 5
    g = np.full((ny // 5 + 1, nx // 5 + 1), np.inf)
    np.minimum.at(g, (gy, gx), z)
    g[np.isinf(g)] = np.nan
    gfill = np.where(np.isnan(g), np.nanmax(g), g)
    gmin = ndimage.minimum_filter(gfill, size=5)
    gs = ndimage.uniform_filter(gmin, size=3)
    ground = np.kron(gs, np.ones((5, 5)))[:ny, :nx]
    chm = surf - ground
    chm[~np.isfinite(chm)] = np.nan
    tr = from_origin(x0, y1, 1, 1)
    tb = shapely.box(x0, y1 - ny, x0 + nx, y1)
    sub = can[can.intersects(tb)]
    if len(sub) == 0:
        continue
    lab = features.rasterize(zip(sub.geometry, sub.cid), out_shape=(ny, nx), transform=tr, fill=0, all_touched=False,
                             dtype="int32")
    m = (lab > 0) & np.isfinite(chm)
    for cid, hv in pd.Series(chm[m]).groupby(lab[m]):
        heights.setdefault(cid, []).append(hv.values)
    print(os.path.basename(f), f"{len(x)/1e6:.1f} M points, crowns {len(sub)}", flush=True)
rows = []
for cid, parts in heights.items():
    v = np.concatenate(parts)
    v = v[(v > 0) & (v < 60)]
    if len(v):
        rows.append({"cid": cid, "top_h": float(np.percentile(v, 95)), "n_cells": len(v)})
h = pd.DataFrame(rows)
can = can.merge(h, on="cid", how="left")
med = can.top_h.median()
can["measured"] = can.top_h.notna() & (can.n_cells >= 3)
can.loc[~can.measured, "top_h"] = med
can["top_h"] = can.top_h.clip(3, 40)
can["base_h"] = np.maximum(2.0, 0.4 * can.top_h)
can.to_file(OUT)
print(f"measured {can.measured.mean():.0%} of crowns; top height median {can.top_h.median():.1f} m, "
      f"p10 {can.top_h.quantile(0.1):.1f}, p90 {can.top_h.quantile(0.9):.1f}", flush=True)
