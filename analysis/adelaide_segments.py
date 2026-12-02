"""Reconstruct the 100 Adelaide study segments (20 m each) and measure canopy at several scales.

Usage: python3 analysis/adelaide_segments.py <roads_shp> <canopy_tif> <segments_js> <out_dir>

Street centrelines (DIT Roads, GDA2020) for Hindley, Gouger, Hutt and Melbourne Streets are approximated by a straight
line along each street's principal axis (these streets are straight). Canopy (DEW Urban Canopy Cover 2022, 0.5 m)
is sampled along the line every 1 m, across a band of +/- W m. The study range (n segments x 20 m) is located by
sliding its start along the street in 1 m steps, in both directions, for W in 8..20 m, and choosing the placement
whose 20 m segment canopy best matches the thesis segment canopy (Pearson r). The fit r is reported per street.
For the chosen placement, segment centres are saved, and canopy share of all land within 50, 100 and 250 m of each
centre is computed.
"""
import json
import os
import re
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import from_bounds
from shapely.geometry import LineString, Point

ROADS, TIF, SEGJS, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
CRS = 7854
seg = pd.DataFrame(json.loads(re.search(r"SEGMENT_DATA = (\[.*?\]);", open(SEGJS).read(), re.S).group(1)))
STREETS = {"hindley": ("HINDLEY", ["STREET"]), "gouger": ("GOUGER", ["STREET"]), "hutt": ("HUTT", ["STREET"]),
           "melbourne": ("MELBOURNE", ["STREET"])}
r = gpd.read_file(ROADS, bbox=(138.57, -34.95, 138.63, -34.895)).to_crs(CRS)
src = rasterio.open(TIF)
rows, fits = [], []
for sid, (nm, types) in STREETS.items():
    s = r[(r["name"].str.upper() == nm) & r.roadtype.isin(types)]
    pts = np.vstack([np.asarray(g.coords) for g in s.geometry.explode(index_parts=False)])
    mu = pts.mean(0)
    u = np.linalg.svd(pts - mu)[2][0]
    t = (pts - mu) @ u
    a, b = mu + u * t.min(), mu + u * t.max()
    L = np.linalg.norm(b - a)
    nrm = np.array([-u[1], u[0]])
    xmin, ymin = np.minimum(a, b) - 300; xmax, ymax = np.maximum(a, b) + 300
    win = from_bounds(xmin, ymin, xmax, ymax, src.transform)
    arr = (src.read(1, window=win) == 1).astype(np.float32)
    tr = src.window_transform(win)
    inv = ~tr

    def sample(xy):
        c, rr = inv * (xy[:, 0], xy[:, 1])
        c, rr = c.astype(int), rr.astype(int)
        ok = (rr >= 0) & (rr < arr.shape[0]) & (c >= 0) & (c < arr.shape[1])
        out = np.full(len(xy), np.nan); out[ok] = arr[rr[ok], c[ok]]
        return out

    along = np.arange(0, L, 1.0)
    prof = {}
    for W in range(8, 22, 2):
        off = np.arange(-W, W + 0.01, 0.5)
        P = a[None, None, :] + along[:, None, None] * u[None, None, :] + off[None, :, None] * nrm[None, None, :]
        v = sample(P.reshape(-1, 2)).reshape(len(along), len(off))
        prof[W] = np.nanmean(v, axis=1) * 100
    target = seg[seg.street == sid].sort_values("seg", key=lambda x: x.str.extract(r"(\d+)")[0].astype(int)).canopy.values
    n = len(target)
    best = None
    for W, pr in prof.items():
        for direction in (1, -1):
            p_ = pr if direction == 1 else pr[::-1]
            for st in range(0, int(L) - n * 20):
                vals = np.array([np.nanmean(p_[st + 20 * k: st + 20 * (k + 1)]) for k in range(n)])
                if np.nanstd(vals) == 0:
                    continue
                rc = np.corrcoef(vals, target)[0, 1]
                if best is None or rc > best[0]:
                    best = (rc, W, direction, st, vals)
    rc, W, direction, st, vals = best
    mad = np.mean(np.abs(vals - target))
    fits.append({"street": sid, "segments": n, "street_length_m": round(L), "r": round(rc, 3), "band_halfwidth_m": W,
                 "direction": "west/south->east/north" if direction == 1 else "reversed", "start_m": st, "mean_abs_diff_pts": round(mad, 1)})
    print(fits[-1], flush=True)
    for k in range(n):
        dist = st + 20 * k + 10
        d_ = dist if direction == 1 else L - dist
        c = a + u * d_
        rows.append({"segment": re.sub(r"\d+", "", seg[seg.street == sid].seg.iloc[0]) + str(k + 1), "street": sid, "x": c[0], "y": c[1],
                     "canopy_thesis": target[k], "canopy_reconstructed": round(vals[k], 1)})
cent = pd.DataFrame(rows)
g = gpd.GeoDataFrame(cent, geometry=gpd.points_from_xy(cent.x, cent.y), crs=CRS)
for rad in (50, 100, 250):
    vals = []
    for p in g.geometry:
        w = from_bounds(p.x - rad, p.y - rad, p.x + rad, p.y + rad, src.transform)
        a_ = (src.read(1, window=w) == 1)
        yy, xx = np.mgrid[0:a_.shape[0], 0:a_.shape[1]]
        tr = src.window_transform(w)
        X, Y = tr * (xx + 0.5, yy + 0.5)
        inside = (X - p.x) ** 2 + (Y - p.y) ** 2 <= rad ** 2
        vals.append(100 * a_[inside].mean())
    g[f"all_land_{rad}m"] = np.round(vals, 2)
ll = g.to_crs(4326)
g["lon"], g["lat"] = ll.geometry.x.round(6), ll.geometry.y.round(6)
g.drop(columns="geometry").to_csv(f"{OUT}/adelaide_segments_reconstructed.csv", index=False)
pd.DataFrame(fits).to_csv(f"{OUT}/adelaide_segment_fit.csv", index=False)
print(g[["canopy_thesis", "canopy_reconstructed", "all_land_50m", "all_land_100m", "all_land_250m"]].corr().round(2), flush=True)
