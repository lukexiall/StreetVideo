"""Hourly temperature, precipitation, wind, humidity from Open-Meteo archive for one point, 2009-2026.
Resumable per year. Usage: python3 analysis/download_city_weather.py <lat> <lon> <out_csv> <cache_dir>"""
import csv, json, os, sys, time, urllib.request
LAT, LON, OUT, CACHE = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
os.makedirs(CACHE, exist_ok=True)
V = "temperature_2m,precipitation,wind_speed_10m,relative_humidity_2m"
U = ("https://archive-api.open-meteo.com/v1/archive?latitude={la}&longitude={lo}&start_date={s}&end_date={e}"
     "&hourly=" + V + "&timezone=auto")
for y in range(2009, 2027):
    f = f"{CACHE}/{y}.csv"
    if os.path.exists(f):
        continue
    s, e = f"{y}-01-01", (f"{y}-12-31" if y < 2026 else "2026-11-15")
    for i in range(25):
        try:
            d = json.load(urllib.request.urlopen(U.format(la=LAT, lo=LON, s=s, e=e), timeout=120)); break
        except Exception as ex:
            print(y, "retry", ex, flush=True); time.sleep(min(30 * (i + 1), 300))
    else:
        sys.exit(f"{y}: gave up")
    h = d["hourly"]
    with open(f, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["time"] + V.split(","))
        w.writerows(zip(h["time"], *[h[v] for v in V.split(",")]))
    print(y, "ok", d.get("timezone"), flush=True); time.sleep(6)
with open(OUT, "w", newline="") as out:
    w = csv.writer(out); w.writerow(["time"] + V.split(","))
    for y in range(2009, 2027):
        with open(f"{CACHE}/{y}.csv") as fh:
            r = csv.reader(fh); next(r); w.writerows(r)
print("done", OUT)
