"""Download complete tree-canopy layers from City of Melbourne Open Data.

The portal's shapefile export stops at 50,000 records without warning (2021 has 57,980, 2018 has
54,680). This script exports GeoJSON tile by tile (bounding boxes), splits any tile that returns
the cap, merges the tiles, removes duplicates, and checks the total against the portal's count.

Usage: python3 analysis/download_canopy_full.py <dataset_id> <out_geojson>
"""
import json
import sys
import time
import urllib.parse
import urllib.request

import geopandas as gpd
import pandas as pd

DS, OUT = sys.argv[1], sys.argv[2]
BASE = f"https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/{DS}"
CAP = 50000


def get(url, raw=False):
    for i in range(12):
        try:
            data = urllib.request.urlopen(url, timeout=300).read()
            return data if raw else json.loads(data)
        except Exception as e:
            print("retry", e, flush=True)
            time.sleep(min(10 * (i + 1), 90))
    raise SystemExit("gave up: " + url)


total = get(BASE + "/records?limit=0")["total_count"]
fields = [f["name"] for f in get(BASE)["fields"]]
geo = next(f for f in fields if "geo_shape" in f or f == "geometry") if any(
    "geo_shape" in f or f == "geometry" for f in fields) else "geo_shape"
print(DS, "portal records:", total, "| geometry field:", geo, flush=True)

# City of Melbourne extent (lat/lon), generous
tiles = [(-37.86, 144.89, -37.77, 145.00)]
parts = []
while tiles:
    s, w, n, e = tiles.pop()
    where = f"in_bbox({geo}, {s}, {w}, {n}, {e})"
    cnt = get(BASE + "/records?limit=0&where=" + urllib.parse.quote(where))["total_count"]
    if cnt == 0:
        continue
    if cnt >= CAP * 0.9:
        mlat, mlon = (s + n) / 2, (w + e) / 2
        tiles += [(s, w, mlat, mlon), (s, mlon, mlat, e), (mlat, w, n, mlon), (mlat, mlon, n, e)]
        continue
    raw = get(BASE + "/exports/geojson?where=" + urllib.parse.quote(where), raw=True)
    g = gpd.read_file(raw.decode("utf-8"))
    print(f"tile {s:.3f},{w:.3f},{n:.3f},{e:.3f}: expected {cnt}, got {len(g)}", flush=True)
    parts.append(g)

allg = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=parts[0].crs)
allg["wkb"] = allg.geometry.apply(lambda x: x.wkb if x is not None else None)
allg = allg.drop_duplicates("wkb").drop(columns="wkb")
print("merged unique polygons:", len(allg), "| portal total:", total, flush=True)
if len(allg) < total:
    print("WARNING: fewer polygons than the portal reports", flush=True)
allg.to_file(OUT, driver="GeoJSON")
print("saved", OUT)
