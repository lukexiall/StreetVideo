"""Hourly shade on each sensor's counted footpath from buildings and trees (sun-position shadow casting).

Usage: python3 analysis/shadow_model.py <melbourne_raw_dir> <inventory_csv> <out_csv> [crowns_gpkg]

With crowns_gpkg (tree_height.py), each crown uses its measured top height and base height; otherwise 3 m / 9 m.

Footpath: the counted-side footpath piece nearest the sensor, within 50 m of it (as in footpath_canopy.py).
Sun: NOAA solar-position equations, 15th of Nov-Mar, mid-hour 08:30-18:30 local daylight time (UTC+11).
Shadows (flat ground):
  building part with height h -> convex hull of its footprint and the footprint moved h/tan(elevation) away from the sun
  tree crown (2021 canopy polygon) -> hull of the crown moved for crown base 3 m and crown top 9 m (assumed)
Output per sensor x month x hour: sun elevation/azimuth, share of footpath in building shade, in tree shade,
in any shade, and tree-only shade (tree shade not already in building shade).
"""
import glob
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

RAW, INV, OUT = sys.argv[1:4]
CROWNS = sys.argv[4] if len(sys.argv) > 4 else None
CRS = 7855
LAT, LON = -37.814, 144.963
CROWN = (3.0, 9.0)
MONTHS, HOURS = [11, 12, 1, 2, 3], list(range(8, 19))


def sun_position(month, hour_local, tz=11.0, day=15, year=2021):
    """NOAA approximation; returns elevation, azimuth (deg, clockwise from north)."""
    doy = pd.Timestamp(year, month, day).dayofyear
    t = hour_local + 0.5 - tz  # UTC hours, mid-hour
    g = 2 * np.pi / 365 * (doy - 1 + (t - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g) - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
    dec = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g) + 0.000907 * np.sin(2 * g)
           - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    tst = t * 60 + eqt + 4 * LON
    ha = np.radians(tst / 4 - 180)
    lat = np.radians(LAT)
    cosz = np.sin(lat) * np.sin(dec) + np.cos(lat) * np.cos(dec) * np.cos(ha)
    zen = np.arccos(np.clip(cosz, -1, 1))
    elev = 90 - np.degrees(zen)
    az = np.degrees(np.arctan2(np.sin(ha), np.cos(ha) * np.sin(lat) - np.tan(dec) * np.cos(lat))) + 180
    return elev, az % 360


def shadows(geoms, heights, elev, az):
    """Vectorised shadow polygons: hull of footprint and footprint moved by height/tan(elev) away from the sun."""
    L = np.asarray(heights) / np.tan(np.radians(elev))
    dx, dy = -L * np.sin(np.radians(az)), -L * np.cos(np.radians(az))
    moved = np.array([shapely.transform(g, lambda c, a=a, b=b: c + [a, b]) for g, a, b in zip(geoms, dx, dy)])
    return shapely.convex_hull(shapely.union(geoms, moved))


inv = pd.read_csv(INV)
out_ids = set(inv.loc[inv.location_type == "Outdoor", "location_id"])
s = gpd.read_file(glob.glob(f"{RAW}/sensor_locations_shp/**/*.shp", recursive=True)[0]).to_crs(CRS)
s["location_id"] = s.location_id.astype(int)
s = s[s.location_id.isin(out_ids)].drop_duplicates("location_id")
bbox = tuple(s.to_crs(4326).total_bounds + [-0.004, -0.004, 0.004, 0.004])

fp = gpd.read_file(f"{RAW}/footpaths/footpaths.geojson", bbox=bbox).to_crs(CRS)
pieces = gpd.GeoDataFrame(geometry=list(fp.geometry.buffer(0.3).union_all().geoms), crs=CRS)
pieces["geometry"] = pieces.buffer(-0.3)
pieces = pieces[~pieces.is_empty].reset_index(drop=True)
bld = gpd.read_file(f"{RAW}/building_footprints_2023_shp/2023-building-footprints.shp", columns=["footprint_e"], bbox=bbox).to_crs(CRS)
bld["h"] = pd.to_numeric(bld.footprint_e, errors="coerce").fillna(0)
bld = bld[bld.h > 1].explode(index_parts=False).reset_index(drop=True)
if CROWNS:
    can = gpd.read_file(CROWNS)[["top_h", "base_h", "geometry"]].to_crs(CRS)
else:
    can = gpd.read_file(f"{RAW}/canopy_full/canopy_2021.geojson", bbox=bbox, columns=[]).to_crs(CRS)
    can = can.explode(index_parts=False).reset_index(drop=True)
    can["base_h"], can["top_h"] = CROWN[0], CROWN[1]
can["geometry"] = shapely.simplify(can.geometry.values, 0.3)
print(f"sensors {len(s)}, footpath pieces {len(pieces)}, building parts {len(bld)}, crowns {len(can)}", flush=True)
bsi, csi, psi = bld.sindex, can.sindex, pieces.sindex
SUN = {(m, h): sun_position(m, h) for m in MONTHS for h in HOURS}

rows = []
for n, r in enumerate(s.itertuples(), 1):
    p = r.geometry
    piece = pieces.geometry.iloc[psi.nearest(p, return_all=False)[1][0]]
    area = piece.intersection(p.buffer(50))
    A = area.area
    near = area.buffer(250)
    bi = bsi.query(near, predicate="intersects")
    ci = csi.query(area.buffer(40), predicate="intersects")
    bg, bh = bld.geometry.values[bi], bld.h.values[bi]
    cg = can.geometry.values[ci]
    cb_, ct_ = can.base_h.values[ci], can.top_h.values[ci]
    for (m, h), (el, az) in SUN.items():
        row = {"location_id": r.location_id, "month": m, "hour": h, "sun_elev": round(el, 1), "sun_az": round(az, 1),
               "footpath_m2": round(A, 0)}
        if el <= 2:
            row.update(bldg_shade=1.0, tree_shade=0.0, any_shade=1.0, tree_only_shade=0.0)
        else:
            sb = shapely.union_all(shadows(bg, bh, el, az)) if len(bg) else shapely.Polygon()
            if len(cg):
                lo, hi = shadows(cg, cb_, el, az), shadows(cg, ct_, el, az)
                st = shapely.union_all(np.r_[cg, lo, hi])
            else:
                st = shapely.Polygon()
            ab, at = area.intersection(sb), area.intersection(st)
            row.update(bldg_shade=round(ab.area / A, 3), tree_shade=round(at.area / A, 3),
                       any_shade=round(area.intersection(shapely.union(sb, st)).area / A, 3),
                       tree_only_shade=round(at.difference(sb).area / A, 3))
        rows.append(row)
    if n % 10 == 0:
        print(f"{n}/{len(s)} sensors", flush=True)
res = pd.DataFrame(rows)
res.to_csv(OUT, index=False)
print(res.groupby("hour")[["bldg_shade", "tree_shade", "any_shade", "tree_only_shade"]].mean().round(2).to_string(), flush=True)
print("within-sensor SD of any_shade across hours (mean over sensors):",
      round(res[res.sun_elev > 2].groupby("location_id").any_shade.std().mean(), 3), flush=True)
print("saved", OUT)
