cd /home/user/StreetVideo
until [ -f melbourne_data/raw_era5/weather_hourly.csv ]; do sleep 20; done
R=melbourne_data/raw_era5; O=analysis/output/era5_check; I=analysis/output/sensor_inventory.csv; F=analysis/output/footpath_canopy.csv
mkdir -p $O
python3 -I analysis/melbourne_results.py $R $I $F $O/results > $O/log_results.txt 2>&1 &
python3 -I analysis/trend_checks.py $R $I $O/trend > $O/log_trend.txt 2>&1 &
python3 -I analysis/canopy_shape.py $R $I $F $O/shape > $O/log_shape.txt 2>&1 &
python3 -I analysis/melbourne_checks.py $R $I $F $O/checks > $O/log_checks.txt 2>&1 &
wait
echo ALLDONE
