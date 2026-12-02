"""Canopy share of all land within 50, 100 and 250 m of each outdoor sensor (2021 canopy map).

Usage: python3 analysis/buffer_canopy.py <melbourne_raw_dir> <inventory_csv> <out_csv>
"""
import glob
import sys

import geopandas as gpd
import pandas as pd

RAW, INV, OUT = sys.argv[1:4]
inv = pd.read_csv(INV)
ids = set(inv.loc[inv.location_type == "Outdoor", "location_id"])
sh = gpd.read_file(glob.glob(f"{RAW}/sensor_locations_shp/**/*.shp", recursive=True)[0]).to_crs(7855)
sh["location_id"] = sh.location_id.astype(int)
sh = sh[sh.location_id.isin(ids)].drop_duplicates("location_id")
bbox = tuple(sh.to_crs(4326).total_bounds + [-0.004, -0.004, 0.004, 0.004])
can = gpd.read_file(f"{RAW}/canopy_full/canopy_2021.geojson", bbox=bbox, columns=[]).to_crs(7855).geometry.union_all()
rows = []
for r in sh.itertuples():
    d = {"location_id": r.location_id}
    for rad in (50, 100, 250):
        b = r.geometry.buffer(rad)
        d[f"all_land_{rad}m"] = round(100 * b.intersection(can).area / b.area, 2)
    rows.append(d)
pd.DataFrame(rows).to_csv(OUT, index=False)
print(pd.DataFrame(rows).describe().round(1))
