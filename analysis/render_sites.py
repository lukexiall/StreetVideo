"""Render top-down views of sensor sites from the 2018 point cloud for visual checking.

Usage: python3 analysis/render_sites.py <melbourne_raw_dir> <check_list_csv> <las_dir> <out_dir>

For each sensor: a 50 x 50 m window centred on the sensor.
Left: true-colour image from the highest point in each 0.2 m cell (an orthophoto-like view, May 2018), with the
sensor (red dot), counted footpath within 25 m (yellow outline), 2021 canopy (green outline) and building
footprints (white outline). Right: height above ground (0-15 m), so awnings/verandahs (about 3-6 m) over the
footpath stand out from the ground (0 m) and from buildings (tall).
Panels are combined into contact sheets of 6 sites.
"""
import glob
import os
import sys

import geopandas as gpd
import laspy
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
from scipy import ndimage

RAW, CL, LAS, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
CRS, R, HALF = 7855, 0.5, 22
chk = pd.read_csv(CL)
sh = gpd.read_file(glob.glob(f"{RAW}/sensor_locations_shp/**/*.shp", recursive=True)[0]).to_crs(CRS)
sh["location_id"] = sh.location_id.astype(int)
sh = sh[sh.location_id.isin(chk.location_id)].drop_duplicates("location_id").set_index("location_id")
bbox = tuple(sh.to_crs(4326).total_bounds + [-0.002, -0.002, 0.002, 0.002])
fp = gpd.read_file(f"{RAW}/footpaths/footpaths.geojson", bbox=bbox, columns=[]).to_crs(CRS)
pieces = gpd.GeoDataFrame(geometry=list(fp.geometry.buffer(0.3).union_all().geoms), crs=CRS)
pieces["geometry"] = pieces.buffer(-0.3)
pieces = pieces[~pieces.is_empty].reset_index(drop=True)
corr = gpd.read_file(f"{RAW}/road-corridors/road-corridors.geojson", bbox=bbox, columns=[]).to_crs(CRS)
corr = corr[corr.geom_type.isin(["Polygon", "MultiPolygon"])]
bld = gpd.read_file(f"{RAW}/building_footprints_2023_shp/2023-building-footprints.shp", columns=[], bbox=bbox).to_crs(CRS)
can = gpd.read_file(f"{RAW}/canopy_full/canopy_2021.geojson", bbox=bbox, columns=[]).to_crs(CRS)
tiles = gpd.read_file(f"{RAW}/pointcloud/tiles.gpkg").to_crs(CRS)
cache = {}


def load(name):
    if name not in cache:
        l = laspy.read(f"{LAS}/{name}.las")
        rgb = np.column_stack([l.red, l.green, l.blue]).astype(float)
        if rgb.max() > 255:
            rgb /= 256
        cache.clear()
        cache[name] = (np.asarray(l.x), np.asarray(l.y), np.asarray(l.z), rgb)
    return cache[name]


def render(sid):
    p = sh.geometry[sid]
    win = shapely.box(p.x - HALF, p.y - HALF, p.x + HALF, p.y + HALF)
    xs, ys, zs, cs = [], [], [], []
    for name in tiles[tiles.intersects(win)].name:
        if not os.path.exists(f"{LAS}/{name}.las"):
            continue
        x, y, z, rgb = load(name)
        k = (x > p.x - HALF - 15) & (x < p.x + HALF + 15) & (y > p.y - HALF - 15) & (y < p.y + HALF + 15)
        xs.append(x[k]); ys.append(y[k]); zs.append(z[k]); cs.append(rgb[k])
    x, y, z, rgb = np.concatenate(xs), np.concatenate(ys), np.concatenate(zs), np.concatenate(cs)
    x0, y1 = p.x - HALF - 15, p.y + HALF + 15
    n = int((2 * HALF + 30) / R)
    ix, iy = np.clip(((x - x0) / R).astype(int), 0, n - 1), np.clip(((y1 - y) / R).astype(int), 0, n - 1)
    flat = iy * n + ix
    o = np.lexsort((z, flat)); top = o[np.r_[flat[o][1:] != flat[o][:-1], True]]
    surf = np.full(n * n, np.nan); surf[flat[top]] = z[top]
    img = np.full((n * n, 3), np.nan); img[flat[top]] = rgb[top]
    g = np.full(n * n, np.inf); np.minimum.at(g, flat, z); g = g.reshape(n, n); g[np.isinf(g)] = np.nanmax(z)
    ground = ndimage.uniform_filter(ndimage.minimum_filter(g, size=int(25 / R)), size=int(5 / R))
    h = surf.reshape(n, n) - ground
    img = img.reshape(n, n, 3)
    surf2 = surf.reshape(n, n)
    for ch in range(3):  # fill small gaps
        band = img[:, :, ch]
        band[np.isnan(band)] = ndimage.grey_dilation(np.nan_to_num(band), size=3)[np.isnan(band)]
    c0 = int(15 / R); c1 = c0 + int(2 * HALF / R)
    img, h, surf2 = img[c0:c1, c0:c1] / 255, h[c0:c1, c0:c1], surf2[c0:c1, c0:c1]
    piece = pieces.geometry.iloc[pieces.sindex.nearest(p, return_all=False)[1][0]].intersection(p.buffer(25))
    # v2 cover rule (as awning_pointcloud.py): on the counted footpath, 2.4-7 m above path ground, not green,
    # not within 1 m of a building, not in 2021 canopy
    from rasterio import features
    from rasterio.transform import from_origin
    tr = from_origin(p.x - HALF, p.y + HALF, R, R)
    m_ = int(2 * HALF / R)
    def ras(gs):
        gs = [g_ for g_ in gs if not g_.is_empty]
        return features.rasterize(((g_, 1) for g_ in gs), out_shape=(m_, m_), transform=tr, fill=0, dtype="uint8").astype(bool) if gs else np.zeros((m_, m_), bool)
    fm = ras([piece]) & np.isfinite(surf2)
    bw = ras([g_.buffer(1.0) for g_ in bld.clip(win).geometry])
    cw = ras(list(can.clip(win).geometry))
    exg = 2 * img[:, :, 1] - img[:, :, 0] - img[:, :, 2]
    cover = np.zeros_like(fm)
    if fm.sum() > 4:
        rz = ras([piece.buffer(15).intersection(corr.clip(win).geometry.union_all())]) & np.isfinite(surf2) & ~ras(list(bld.clip(win).geometry))
        g0 = np.nanpercentile(np.r_[surf2[fm], surf2[rz]], 10)
        hr = surf2 - g0
        cover = fm & (hr >= 2.4) & (hr <= 7) & ~(exg > 20 / 255) & ~bw & ~cw
    share = cover.sum() / max(fm.sum(), 1)
    return p, win, np.clip(img, 0, 1), h, piece, cover, share


chk = chk.sort_values(["group", "location_id"]).reset_index(drop=True)
for sheet in range(0, len(chk), 6):
    sub = chk.iloc[sheet:sheet + 6]
    fig, axes = plt.subplots(len(sub), 2, figsize=(9, 4.4 * len(sub)))
    axes = np.atleast_2d(axes)
    for (ax1, ax2), r in zip(axes, sub.itertuples()):
        p, win, img, h, piece, cover, share = render(r.location_id)
        ext = (p.x - HALF, p.x + HALF, p.y - HALF, p.y + HALF)
        ax1.imshow(img, extent=ext)
        ov = np.zeros(cover.shape + (4,)); ov[cover] = [1, 0, 0, 0.55]
        ax1.imshow(ov, extent=ext)
        from matplotlib.colors import ListedColormap, BoundaryNorm
        cm = ListedColormap(["#d9d9d9", "#ff8c00", "#7b3294", "#222222"])
        ax2.imshow(np.nan_to_num(h, nan=0), extent=ext, cmap=cm, norm=BoundaryNorm([-50, 2, 7, 15, 500], 4))
        for ax in (ax1, ax2):
            gpd.GeoSeries([piece]).boundary.plot(ax=ax, color="yellow", lw=1.4)
            bld.clip(win).boundary.plot(ax=ax, color="white", lw=0.5)
            ax.plot(p.x, p.y, "o", color="red", ms=7, mec="white")
            ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_xticks([]); ax.set_yticks([])
        can.clip(win).boundary.plot(ax=ax1, color="lime", lw=0.6)
        ax1.set_title(f"{r.location_id}: {str(r.sensor)[:38]}\ncanopy {r.canopy_2021}% | old cover {r.cover_share} | new cover {share:.2f}",
                      fontsize=8, loc="left")
        ax2.set_title("grey <2 m | orange 2-7 m | purple 7-15 m | black >15 m", fontsize=8, loc="left")
    fig.tight_layout()
    fig.savefig(f"{OUT}/sheet_{sheet // 6 + 1}.png", dpi=75)
    plt.close(fig)
    print("sheet", sheet // 6 + 1, flush=True)
