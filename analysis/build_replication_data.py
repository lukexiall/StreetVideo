"""Rebuild the Melbourne replication files and print the sample counts quoted in Section 2.1.

Usage: python3 analysis/build_replication_data.py <melbourne_raw_dir> <sensor_inventory_csv> <footpath_canopy_csv> <out_dir>
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

RAW, INV, FPC, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
counts, w, state = cl.melbourne(RAW, INV)
counts = counts.sort_values(["sensor", "dt"])
counts.to_csv(f"{OUT}/melbourne_hourly_counts_outdoor_2009_2026.csv.gz", index=False)
c, p90 = cl.prepare(counts, w, state)
fpc = pd.read_csv(FPC).set_index("location_id")
c = c[c.sensor.map(fpc.fp_sameside_segment_2021).notna()]
mix = c.groupby("stratum").heat.agg(["min", "max"])
c["matched"] = c.stratum.isin(mix[(mix["min"] == 0) & (mix["max"] == 1)].index).astype(int)
cols = ["sensor", "dt", "count", "temperature_2m", "p90", "heat", "band", "precipitation", "wind_speed_10m",
        "relative_humidity_2m", "stratum", "matched"]
c.sort_values(["sensor", "dt"])[cols].to_csv(f"{OUT}/melbourne_analysis_panel.csv.gz", index=False)
m = c[c.matched == 1]
print(f"hourly records (outdoor sensors): {len(counts):,}")
print(f"analysis panel: {len(c):,} sensor-hours, {c.sensor.nunique()} sensors, {c.date.nunique():,} days, "
      f"{c['count'].sum() / 1e6:.0f} million passes")
print(f"matched: {len(m):,} sensor-hours, {m.sensor.nunique()} sensors, {m.date.nunique():,} days")
print(f"first/last date: {c.dt.min()} / {c.dt.max()}")
