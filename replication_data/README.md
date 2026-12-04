# Replication data (Melbourne)

Snapshot taken 4 December 2026 so that results can be checked even if the open-data portals change.

| File | Rows | What it is |
|---|---|---|
| `melbourne_hourly_counts_outdoor_2009_2026.csv.gz` | 5,366,865 | Hourly pedestrian counts at the 100 outdoor sensors (City of Melbourne Pedestrian Counting System; 2009–2022 archive + latest file, de-duplicated). Columns: sensor, dt (local time), count. |
| `melbourne_analysis_panel.csv.gz` | 809,376 | Analysis sample (Nov–Mar, 08:00–18:59, excl. 1 Mar 2020–31 Dec 2021, Victorian public holidays and zero-count sensor-days), with weather, extreme-heat flag (above the warm-season 90th percentile for that hour), temperature band, matched stratum (sensor × year-month × weekday × hour) and `matched` = 1 for the 301,467 sensor-hours used in the main model. |
| `weather_hourly_open_meteo.csv.gz` | — | Hourly weather from the Open-Meteo historical archive used in all models. |

Sensor-level measures are in `analysis/output/`:
footpath and buffer canopy (`footpath_canopy.csv`, `melbourne_final/scale/`), inventory with café seats and building cover (`sensor_inventory.csv`),
5D measures (`melbourne_final/fived/fived_by_sensor.csv`), overhead cover (`melbourne_final/overhead_cover/overhead_cover_by_sensor.csv`).

Large source layers (canopy polygons 2011/2018/2021, footpaths, building footprints, CLUE, GTFS, 2018 point cloud) are openly available from the
City of Melbourne Open Data portal and Public Transport Victoria; `download_data.py` and `download_weather.py` fetch them.

Adelaide field observations are not included: under the University of Adelaide ethics approval (No. 2025–05-851) they are available from the
corresponding author on request.
