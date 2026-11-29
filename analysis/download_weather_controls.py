"""Hourly precipitation, wind and humidity for Melbourne CBD (Open-Meteo archive), 2009-2026.

Resumable: each year is cached as <cache_dir>/<year>.csv and skipped if present.
Usage: python3 analysis/download_weather_controls.py <out_csv> <cache_dir>
"""
import csv
import json
import os
import sys
import time
import urllib.request

OUT, CACHE = sys.argv[1], sys.argv[2]
os.makedirs(CACHE, exist_ok=True)
U = ("https://archive-api.open-meteo.com/v1/archive?latitude=-37.814&longitude=144.963&start_date={s}&end_date={e}"
     "&hourly=precipitation,wind_speed_10m,relative_humidity_2m&timezone=Australia%2FMelbourne")
HDR = ["time", "precipitation", "wind_speed_10m", "relative_humidity_2m"]

for y in range(2009, 2027):
    f = f"{CACHE}/{y}.csv"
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
    h = d["hourly"]
    with open(f, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HDR)
        w.writerows(zip(h["time"], h["precipitation"], h["wind_speed_10m"], h["relative_humidity_2m"]))
    print(y, "ok", flush=True)
    time.sleep(5)

with open(OUT, "w", newline="") as out:
    w = csv.writer(out)
    w.writerow(HDR)
    for y in range(2009, 2027):
        with open(f"{CACHE}/{y}.csv") as fh:
            r = csv.reader(fh)
            next(r)
            w.writerows(r)
print("done", OUT)
