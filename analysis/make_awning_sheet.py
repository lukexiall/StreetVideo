"""Build a coding sheet for street-view checks of awnings/verandahs at each outdoor sensor.

Usage: python3 analysis/make_awning_sheet.py <raw_dir> <inventory_csv> <footpath_canopy_csv> <out_csv>
Fill in the empty columns by opening the street_view_link for each sensor.
"""
import glob, sys
import geopandas as gpd, pandas as pd
RAW, INV, FPC, OUT = sys.argv[1:5]
s = gpd.read_file(glob.glob(f"{RAW}/sensor_locations_shp/**/*.shp", recursive=True)[0])
s["location_id"] = s.location_id.astype(int)
s["lat"], s["lon"] = s.geometry.y.round(7), s.geometry.x.round(7)
inv = pd.read_csv(INV)[["location_id", "location_type", "mean_daytime_count", "cafe_seats_50m", "cbd_core_approx",
                        "heat_days_excl_covid"]]
fpc = pd.read_csv(FPC)[["location_id", "segment_street", "segment_from", "segment_to", "fp_sameside_segment_2021"]]
d = (s[["location_id", "sensor_desc", "direction_1", "direction_2", "lat", "lon"]]
     .merge(inv, on="location_id").merge(fpc, on="location_id"))
d = d[d.location_type == "Outdoor"].drop(columns="location_type")
d["street_view_link"] = ("https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=" +
                         d.lat.astype(str) + "," + d.lon.astype(str))
d["map_link"] = "https://www.google.com/maps/search/?api=1&query=" + d.lat.astype(str) + "," + d.lon.astype(str)
d = d.rename(columns={"fp_sameside_segment_2021": "footpath_canopy_pct_2021"})
fill = {
    "fill_street_type": "mall / main street / side street / laneway / park-riverside / bridge / station / other",
    "fill_counted_side": "which footpath the sensor counts: N / S / E / W / both / unclear",
    "fill_awning_cover": "awning or verandah over the counted footpath near the sensor: none / partial (<50%) / most (>=50%)",
    "fill_awning_type": "verandah / cantilever awning / arcade or mall roof / building overhang / none",
    "fill_tree_shade": "trees over the counted footpath: none / some / a lot",
    "fill_imagery_date": "street view image date shown in the viewer (month year)",
    "fill_changed_since_2009": "any obvious change (works, new building, awning added/removed): yes / no / unsure",
    "fill_notes": "free text",
}
for k in fill: d[k] = ""
d = d.sort_values(["cbd_core_approx", "mean_daytime_count"], ascending=[False, False])
guide = pd.DataFrame([{"location_id": "GUIDE", "sensor_desc": k, "street_view_link": v} for k, v in fill.items()])
pd.concat([guide, d], ignore_index=True).to_csv(OUT, index=False, encoding="utf-8-sig")
print("saved", OUT, len(d), "sensors")
