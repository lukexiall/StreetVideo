"""ERA5-only hourly weather for Melbourne CBD (Open-Meteo archive, models=era5), 2009-2026.

Weather check: the main analysis uses the archive's default model setting, which can mix sources over time.
This script downloads the same variables from ERA5 only and writes a raw directory in which the weather
files are ERA5 and every other file links to the main raw directory.
Usage: python3 analysis/download_weather_era5.py <main_raw_dir> <era5_raw_dir> <cache_dir>
"""
import csv
import json
import os
import sys
import time
import urllib.request

RAW, ALT, CACHE = [os.path.abspath(a) for a in sys.argv[1:4]]
os.makedirs(CACHE, exist_ok=True)
os.makedirs(ALT, exist_ok=True)
V = "temperature_2m,precipitation,wind_speed_10m,relative_humidity_2m"
U = ("https://archive-api.open-meteo.com/v1/archive?latitude=-37.814&longitude=144.963&start_date={s}&end_date={e}"
     f"&hourly={V}&models=era5&timezone=Australia%2FMelbourne")
for y in range(2009, 2027):
    f = f"{CACHE}/{y}.json"
    if os.path.exists(f):
        continue
    s, e = f"{y}-01-01", (f"{y}-12-31" if y < 2026 else "2026-11-15")
    for i in range(20):
        try:
            d = json.load(urllib.request.urlopen(U.format(s=s, e=e), timeout=120))
            break
        except Exception as ex:
            print(y, "retry", ex, flush=True)
            time.sleep(min(30 * (i + 1), 300))
    else:
        sys.exit(f"{y}: gave up")
    json.dump(d["hourly"], open(f, "w"))
    print(y, "ok", flush=True)
    time.sleep(3)

rows = []
for y in range(2009, 2027):
    h = json.load(open(f"{CACHE}/{y}.json"))
    rows += list(zip(h["time"], h["temperature_2m"], h["precipitation"], h["wind_speed_10m"], h["relative_humidity_2m"]))
for name, cols in [("weather_hourly.csv", [1]), ("weather_hourly_controls.csv", [2, 3, 4])]:
    hdr = ["time"] + [V.split(",")[k - 1] for k in cols]
    with open(f"{ALT}/{name}", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(hdr)
        w.writerows([r[0]] + [r[k] for k in cols] for r in rows)
for n in os.listdir(RAW):
    if n not in ("weather_hourly.csv", "weather_hourly_controls.csv") and not os.path.exists(f"{ALT}/{n}"):
        os.symlink(f"{RAW}/{n}", f"{ALT}/{n}")
print("done", ALT)
