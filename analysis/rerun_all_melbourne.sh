#!/usr/bin/env bash
# Re-run every Melbourne analysis used in the manuscript and supplement, in dependency order.
# Run from the repository root after the raw data are in melbourne_data/raw (see run_melbourne.py).
# Logs go to analysis/output/rerun_logs/.
set -u
cd "$(dirname "$0")/.."
R=melbourne_data/raw; I=analysis/output/sensor_inventory.csv; F=analysis/output/footpath_canopy.csv
M=analysis/output/melbourne_final; L=analysis/output/rerun_logs
PY="python3 -I"
mkdir -p $L
run() { local name=$1; shift; echo "[$(date +%H:%M:%S)] start $name"; "$@" > $L/$name.log 2>&1 && echo "[$(date +%H:%M:%S)] done  $name" || echo "[$(date +%H:%M:%S)] FAIL  $name"; }

# phase 1
run melbourne_results $PY analysis/melbourne_results.py $R $I $F $M &
run fived_controls $PY analysis/fived_controls.py $R $I $F $M/fived &
run melbourne_checks $PY analysis/melbourne_checks.py $R $I $F $M/checks &
run shade_when $PY analysis/shade_when.py $R $I $F $M/shade_when &
wait
# phase 2
run trend_checks $PY analysis/trend_checks.py $R $I $M/trend_checks &
run trend_pooled_bands $PY analysis/trend_pooled_bands.py $R $I $M/trend_pooled &
run trend_device_check $PY analysis/trend_device_check.py $R $I melbourne_data/canopy_by_sensor.csv $M/trend_device &
run canopy_shape $PY analysis/canopy_shape.py $R $I $F $M/canopy_shape &
wait
# phase 3
run dose_response $PY analysis/dose_response.py $R $I $F $M/dose_response &
run sun_test $PY analysis/sun_test.py $R $I $F $M/sun_test &
run model_canopy_change $PY analysis/model_canopy_change.py $R $I $F analysis/output/canopy_change &
run scale_difference $PY analysis/scale_difference.py $R $I $F $M/scale/buffer_canopy.csv $M/scale &
wait
# phase 4
run curve_strict $PY analysis/curve_strict.py $R $I $F $M $M/curve_strict &
run fived_v2 $PY analysis/fived_v2.py $R $I $F $M $M/fived_v2 &
run spec_curve $PY analysis/spec_curve.py $R $I $F $M $M/spec_curve &
run value_and_future $PY analysis/value_and_future.py $R $M $F $M/value_future &
wait
# phase 5
run covered_sites_checks $PY analysis/covered_sites_checks.py $R $I $F $M $M/reviewer &
run rigor_checks $PY analysis/rigor_checks.py $R $I $F $M $M/rigor &
run shade_within $PY analysis/shade_within.py $R $I $M/shadow/shade_by_hour.csv $M/shadow &
run shade_within_v2 $PY analysis/shade_within.py $R $I $M/shadow_v2/shade_by_hour.csv $M/shadow_v2 &
wait
# phase 6
run rigor_two_step $PY analysis/rigor_two_step.py $M/rigor/per_sensor_heat_effects.csv $M/R1_people_per_sensor.csv $M/rigor &
run awning_pointcloud $PY analysis/awning_pointcloud.py $R $I $F $R/pointcloud/las $M/overhead_cover &
run common_sensor_hours $PY analysis/common_sensor_hours.py $R $I $M/trend_device/common_sensor_hours.csv &
run glmm_export $PY analysis/glmm_export.py $R $I $F melbourne_data/glmm_data.csv.gz &
wait
run cover_groups $PY analysis/cover_groups.py $R $I $F $M/overhead_cover/overhead_cover_by_sensor.csv $M/overhead_cover/cover_groups.csv &
run glmm_fit Rscript analysis/glmm_fit.R melbourne_data/glmm_data.csv.gz $M/glmm &
# ERA5-only weather check (same scripts on melbourne_data/raw_era5)
E=melbourne_data/raw_era5; O=analysis/output/era5_check
run era5_results $PY analysis/melbourne_results.py $E $I $F $O/results &
run era5_trend $PY analysis/trend_checks.py $E $I $O/trend &
wait
run era5_shape $PY analysis/canopy_shape.py $E $I $F $O/shape &
run era5_checks $PY analysis/melbourne_checks.py $E $I $F $O/checks &
wait
echo ALLDONE
