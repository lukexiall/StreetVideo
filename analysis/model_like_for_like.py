"""Like-for-like street comparison across Melbourne, Sydney and Brisbane.

Usage: python3 analysis/model_like_for_like.py <melbourne_raw_dir> <melbourne_inventory_csv> <city_data_dir> <out_dir>

Groups (set in advance):
- Main CBD pedestrian shopping mall: Melbourne Bourke Street Mall (sensors 1, 2) vs
  Brisbane Queen Street Mall (6 sensors).
- Busy CBD commercial streets: Melbourne outdoor sensors in the CBD core with cafe/restaurant
  seats within 50 m and mean daytime count >= 500/h (malls excluded); Sydney's 4 CBD sensors;
  Brisbane's Edward St / Charlotte St corner.
Melbourne is restricted to 2022 onwards to match the Sydney/Brisbane periods; the mall group is
also estimated with Melbourne 2009-2026 as a check.
Effects are by temperature band (vs < 25 degC), within sensor x year-month x weekday x hour strata.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import citylib as cl  # noqa: E402

MEL_RAW, MEL_INV, CITY, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)

inv = pd.read_csv(MEL_INV)
out_mel = inv[inv.location_type == "Outdoor"]
MEL_MALL = [1, 2]
MEL_BUSY = out_mel[out_mel.cbd_core_approx & (out_mel.cafe_seats_50m > 0) & (out_mel.mean_daytime_count >= 500)
                   & ~out_mel.location_id.isin(MEL_MALL)].location_id.tolist()
print("Melbourne busy CBD commercial sensors:", len(MEL_BUSY), sorted(MEL_BUSY), flush=True)

mel, mel_p90 = cl.prepare(*cl.melbourne(MEL_RAW, MEL_INV))
syd, _ = cl.prepare(*cl.sydney(CITY))
bris_raw, bw, bst = cl.brisbane(CITY, with_names=True)
names = bris_raw.drop_duplicates("sensor").set_index("sensor")
bris, _ = cl.prepare(bris_raw.drop(columns=["location", "sensor_location"]), bw, bst)
bris["location"] = bris.sensor.map(names.location)
bris["sensor_location"] = bris.sensor.map(names.sensor_location)

mel22 = mel[mel.dt >= "2022-01-01"]
runs = [
    ("Main mall", "Melbourne Bourke St Mall (2022+)", mel22[mel22.sensor.isin(MEL_MALL)]),
    ("Main mall", "Melbourne Bourke St Mall (2009-2026)", mel[mel.sensor.isin(MEL_MALL)]),
    ("Main mall", "Brisbane Queen St Mall", bris[bris.location == "Queen St Mall"]),
    ("Busy CBD street", "Melbourne busy CBD streets (2022+)", mel22[mel22.sensor.isin(MEL_BUSY)]),
    ("Busy CBD street", "Sydney CBD (4 sensors)", syd),
    ("Busy CBD street", "Brisbane Edward/Charlotte St", bris[bris.location == "Other - City"]),
    ("Other", "Brisbane Brunswick St & Chinatown malls", bris[bris.location.isin(["Brunswick St Mall", "Chinatown Mall"])]),
]
res = []
for grp, label, d in runs:
    try:
        r = cl.band_effects(d, label)
        r.insert(0, "comparison", grp)
        r["mean_daytime_count"] = round(d["count"].mean())
        res.append(r)
        print(r[["group", "band", "pct", "lo", "hi", "hours_in_band", "days_in_band", "sensors"]].round(1).to_string(index=False), flush=True)
    except Exception as e:
        print(label, "FAILED:", e, flush=True)
res = pd.concat(res)
res.to_csv(f"{OUT}/like_for_like_bands.csv", index=False)
print("saved", f"{OUT}/like_for_like_bands.csv")
