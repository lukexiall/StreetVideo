# Replication data (Melbourne)

Snapshot taken 4 December 2026 and updated 11 December 2026 with the counts for 1 November 2022 to 31 December 2024 that the City of Melbourne released in December 2026, so that results can be checked even if the open-data portals change. Rebuild with `python3 analysis/build_replication_data.py melbourne_data/raw analysis/output/sensor_inventory.csv analysis/output/footpath_canopy.csv replication_data`.

| File | Rows | What it is |
|---|---|---|
| `melbourne_hourly_counts_outdoor_2009_2026.csv.gz` | 6,692,568 | Hourly pedestrian counts at the 100 outdoor sensors (City of Melbourne Pedestrian Counting System; 2009–2022 archive + 1 Nov 2022–31 Dec 2024 file + latest file, de-duplicated). Columns: sensor, dt (local time), count. |
| `melbourne_analysis_panel.csv.gz` | 1,059,018 | Analysis sample (Nov–Mar, 08:00–18:59, excl. 1 Mar 2020–31 Dec 2021, Victorian public holidays and zero-count sensor-days), with weather, extreme-heat flag (above the warm-season 90th percentile for that hour), temperature band, matched stratum (sensor × year-month × weekday × hour) and `matched` = 1 for the 360,240 sensor-hours used in the main model. |
| `weather_hourly_open_meteo.csv.gz` | — | Hourly weather from the Open-Meteo historical archive used in all models. |

Sensor-level measures are in `analysis/output/`:
footpath and buffer canopy (`footpath_canopy.csv`, `melbourne_final/scale/`), inventory with café seats and building cover (`sensor_inventory.csv`),
5D measures (`melbourne_final/fived/fived_by_sensor.csv`), overhead cover (`melbourne_final/overhead_cover/overhead_cover_by_sensor.csv`).

Large source layers (canopy polygons 2011/2018/2021, footpaths, building footprints, CLUE, GTFS, 2018 point cloud) are openly available from the
City of Melbourne Open Data portal and Public Transport Victoria; `download_data.py` and `download_weather.py` fetch them.

Adelaide field observations are not included: under the ethics approval (Bellberry Human Research Ethics Committee, No. 2025-05-851-A-1) they are available from the
corresponding author on request.
