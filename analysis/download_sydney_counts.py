"""Download City of Sydney 'Automatic Hourly Pedestrian Count' and sensor sites from the ArcGIS FeatureServer.
Usage: python3 analysis/download_sydney_counts.py <out_dir>"""
import csv, json, sys, time, urllib.parse, urllib.request
OUT = sys.argv[1]
BASE = "https://services1.arcgis.com/cNVyNtjGVZybOQWZ/arcgis/rest/services/{svc}/FeatureServer/0/query"
def get(u):
    for i in range(8):
        try: return json.load(urllib.request.urlopen(u, timeout=120))
        except Exception as e: print("retry", e, flush=True); time.sleep(5 * (i + 1))
    raise SystemExit("gave up")
for svc, name in [("Automatic_Walking_Count_Sites", "sites"), ("Automatic_Hourly_Pedestrian_Count", "hourly_counts")]:
    rows, off = [], 0
    while True:
        q = urllib.parse.urlencode({"where": "1=1", "outFields": "*", "f": "json", "resultOffset": off,
                                    "resultRecordCount": 2000, "returnGeometry": "true", "outSR": 4326})
        d = get(BASE.format(svc=svc) + "?" + q)
        feats = d.get("features", [])
        for f in feats:
            a = dict(f["attributes"]); g = f.get("geometry") or {}
            a["x"], a["y"] = g.get("x"), g.get("y"); rows.append(a)
        off += len(feats)
        if not feats or not d.get("exceededTransferLimit"):
            break
        if off % 20000 == 0: print(name, off, flush=True)
    with open(f"{OUT}/{name}.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(name, "saved", len(rows), flush=True)
