"""Footpath-level canopy for each pedestrian sensor.

Usage: python3 analysis/footpath_canopy.py <raw_dir> <out_csv>

Measures (2018 and 2021 canopy maps):
- same-side footpath canopy (main): footpath polygons are dissolved into connected pieces.
  A block's footpaths form one piece; footpaths across the road are a separate piece.
  The piece nearest the sensor is the counted side. We clip it to the sensor's street
  segment (road-segment polygon buffered by 20 m) and, as alternatives, to 25 m and
  50 m circles along it, then take % of that footpath area under canopy.
- both-sides footpath canopy within 50 m: all footpath area within 50 m.
Also reports street name / from-to of the nearest road segment and QA distances.
"""
import glob
import os
import sys

import geopandas as gpd
import pandas as pd

RAW, OUT = sys.argv[1], sys.argv[2]

s = gpd.read_file(glob.glob(f"{RAW}/sensor_locations_shp/**/*.shp", recursive=True)[0]).to_crs(7855)
s["location_id"] = s.location_id.astype(int)
bbox = tuple(s.to_crs(4326).total_bounds + [-0.003, -0.003, 0.003, 0.003])

fp = gpd.read_file(f"{RAW}/footpaths/footpaths.geojson").to_crs(7855)
pieces = gpd.GeoDataFrame(geometry=list(fp.geometry.buffer(0.3).union_all().geoms), crs=7855)
pieces["geometry"] = pieces.buffer(-0.3)
pieces = pieces[~pieces.is_empty].reset_index(drop=True)
fp_all = fp.geometry.union_all()
print("footpath pieces:", len(pieces), flush=True)

seg = gpd.read_file(f"{RAW}/road-segment/road-segment.geojson").to_crs(7855)

canopy = {}
for yr in (2011, 2018, 2021):
    full = f"{RAW}/canopy_full/canopy_{yr}.geojson"   # complete layer; shapefile export is capped at 50,000
    f = full if os.path.exists(full) else glob.glob(f"{RAW}/tree_canopies_{yr}_shp/**/*.shp", recursive=True)[0]
    canopy[yr] = gpd.read_file(f, bbox=bbox).to_crs(7855).geometry.union_all()


def pct(area_geom, yr):
    a = area_geom.area
    return round(area_geom.intersection(canopy[yr]).area / a * 100, 1) if a > 1 else None


sidx = pieces.sindex
rows = []
for _, r in s.iterrows():
    p = r.geometry
    i = sidx.nearest(p, return_all=False)[1][0]
    piece = pieces.geometry.iloc[i]
    d_fp = p.distance(piece)
    sj = seg.distance(p).sort_values().index[0]
    sg = seg.loc[sj]
    seg_zone = sg.geometry.buffer(20)
    row = {"location_id": r.location_id, "dist_to_footpath_m": round(d_fp, 1),
           "segment_street": sg.get("streetname"), "segment_from": sg.get("streetfrom"),
           "segment_to": sg.get("streetto"), "segment_length_m": sg.get("seg_length"),
           "dist_to_segment_m": round(sg.geometry.distance(p), 1)}
    same_seg = piece.intersection(seg_zone)
    row["fp_area_sameside_segment_m2"] = round(same_seg.area, 0)
    for yr in (2011, 2018, 2021):
        row[f"fp_sameside_segment_{yr}"] = pct(same_seg, yr)
        for rad in (25, 50):
            row[f"fp_sameside_{rad}m_{yr}"] = pct(piece.intersection(p.buffer(rad)), yr)
        row[f"fp_bothsides_50m_{yr}"] = pct(fp_all.intersection(p.buffer(50)), yr)
    rows.append(row)

out = pd.DataFrame(rows)
out.to_csv(OUT, index=False)
print("saved", OUT, len(out))
print(out.describe().T[["count", "50%", "max"]].round(1).to_string())
