"""Run the whole Melbourne analysis, from download to results, in order.

Usage (from the repository root):
    python3 analysis/run_melbourne.py            # all steps
    python3 analysis/run_melbourne.py --from 5   # start at step 5 (data already downloaded)

Needs: python3 with pandas, geopandas, pyfixest, holidays, matplotlib, scipy, pyarrow; curl.
All data are open: City of Melbourne Open Data and the Open-Meteo historical weather archive.
Outputs go to melbourne_data/ (data, not in git) and analysis/output/ (results).
"""
import argparse
import os
import subprocess
import sys

RAW = "melbourne_data/raw"
OUT = "analysis/output"
PY = [sys.executable, "-I"]
MEL = "https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets"


def run(cmd):
    print("\n$", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def geojson(ds):
    os.makedirs(f"{RAW}/{ds}", exist_ok=True)
    run(["curl", "-sSL", "--fail", "--retry", "6", "--retry-all-errors", "-o", f"{RAW}/{ds}/{ds}.geojson",
         f"{MEL}/{ds}/exports/geojson"])


STEPS = [
    ("Download pedestrian counts, sensor locations, trees, cafes, buildings", lambda: run(PY + ["download_data.py"])),
    ("Download hourly temperature (Open-Meteo, 2009-2026)", lambda: run(PY + ["download_weather.py"])),
    ("Download hourly rain, wind, humidity", lambda: run(PY + ["analysis/download_weather_controls.py",
                                                               f"{RAW}/weather_hourly_controls.csv", "melbourne_data/weather_controls_cache"])),
    ("Download complete canopy maps 2011/2018/2021 (shapefile export stops at 50,000) and footpaths/road segments",
     lambda: ([run(PY + ["analysis/download_canopy_full.py", ds, f"{RAW}/canopy_full/canopy_{yr}.geojson"])
               for yr, ds in [(2011, "tree-canopies-2011-urban-forest"),
                              (2018, "tree-canopies-2018-entire-municipal-area-urban-forest"),
                              (2021, "tree-canopies-2021-urban-forest")]],
              [geojson(ds) for ds in ["footpaths", "road-segment"]])),
    ("Data quality checks", lambda: run(PY + ["analysis/data_checks.py", RAW])),
    ("Canopy within 25/50 m of each sensor", lambda: run(PY + ["analysis/canopy_screen.py", RAW, "melbourne_data/canopy_by_sensor.csv"])),
    ("Sensor inventory (indoor/outdoor, coverage, heat hours, cafes, buildings)",
     lambda: run(PY + ["analysis/sensor_inventory.py", RAW, "melbourne_data/canopy_by_sensor.csv", f"{OUT}/sensor_inventory.csv"])),
    ("Footpath canopy on the counted side of each sensor's street segment",
     lambda: run(PY + ["analysis/footpath_canopy.py", RAW, f"{OUT}/footpath_canopy.csv"])),
    ("Main results R1-R4, robustness, figures",
     lambda: run(PY + ["analysis/melbourne_results.py", RAW, f"{OUT}/sensor_inventory.csv", f"{OUT}/footpath_canopy.csv",
                       f"{OUT}/melbourne_final"])),
    ("Within-sensor canopy change 2011-2021",
     lambda: run(PY + ["analysis/model_canopy_change.py", RAW, f"{OUT}/sensor_inventory.csv", f"{OUT}/footpath_canopy.csv",
                       f"{OUT}/melbourne_final"])),
    ("Checks: threshold, displacement, placebo, temperature, subgroups",
     lambda: run(PY + ["analysis/melbourne_checks.py", RAW, f"{OUT}/sensor_inventory.csv", f"{OUT}/footpath_canopy.csv",
                       f"{OUT}/melbourne_final/checks"])),
    ("When shade helps most (by time and temperature)",
     lambda: run(PY + ["analysis/shade_when.py", RAW, f"{OUT}/sensor_inventory.csv", f"{OUT}/footpath_canopy.csv",
                       f"{OUT}/melbourne_final/shade_when"])),
]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", type=int, default=1)
    a = ap.parse_args()
    for i, (name, fn) in enumerate(STEPS, 1):
        if i < a.start:
            continue
        print(f"\n===== Step {i}/{len(STEPS)}: {name} =====", flush=True)
        fn()
    print("\nDone. Results: analysis/output/melbourne_final/")
