"""Study-area map: City of Melbourne, 2021 tree canopy, footpaths and the 100 outdoor pedestrian sensors.

Usage: python3 analysis/study_area_map.py <melbourne_raw_dir> <inventory_csv> <footpath_canopy_csv> <out_png>

Panel a: whole municipality (street corridors, canopy, sensors coloured by counted-side footpath canopy).
Panel b: central city (Hoddle Grid) zoom with footpaths.
"""
import os
import sys

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

RAW, INV, FPC, OUT = sys.argv[1:5]
CRS = 7855  # GDA2020 / MGA zone 55 (metres)

inv = pd.read_csv(INV)
inv = inv[inv.location_type == "Outdoor"]
fpc = pd.read_csv(FPC)[["location_id", "fp_sameside_segment_2021"]]
s = inv.merge(fpc, on="location_id").dropna(subset=["fp_sameside_segment_2021"])
s = gpd.GeoDataFrame(s, geometry=gpd.points_from_xy(s.longitude, s.latitude), crs=4326).to_crs(CRS)
s["bare"] = s.fp_sameside_segment_2021 < 10
print(len(s), "sensors;", int(s.bare.sum()), "bare", flush=True)

roads = gpd.read_file(f"{RAW}/road-corridors/road-corridors.geojson", columns=[]).to_crs(CRS)
canopy = gpd.read_file(f"{RAW}/canopy_full/canopy_2021.geojson", columns=[], engine="pyogrio").to_crs(CRS)
foot = gpd.read_file(f"{RAW}/footpaths/footpaths.geojson", columns=[]).to_crs(CRS)
print("layers loaded", flush=True)

INK, MUTED = "#191919", "#666666"
ROAD, FOOT, TREE = "#eeece7", "#b9b4a8", "#7fb77e"
BARE, SHADE = "#c9a227", "#1f6f4a"

zx0, zy0 = gpd.GeoSeries(gpd.points_from_xy([144.9505], [-37.8215]), crs=4326).to_crs(CRS).iloc[0].coords[0]
zx1, zy1 = gpd.GeoSeries(gpd.points_from_xy([144.9745], [-37.8060]), crs=4326).to_crs(CRS).iloc[0].coords[0]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12})
fig, axes = plt.subplots(1, 2, figsize=(16, 8.2), gridspec_kw={"width_ratios": [1.05, 1]})


def sensors(ax, size):
    for bare, col in [(True, BARE), (False, SHADE)]:
        d = s[s.bare == bare]
        ax.scatter(d.geometry.x, d.geometry.y, s=size, c=col, edgecolor="white", linewidth=1.2, zorder=5)


def scalebar(ax, length, label):
    x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
    x, y = x0 + 0.05 * (x1 - x0), y0 + 0.05 * (y1 - y0)
    ax.plot([x, x + length], [y, y], color=INK, lw=3, solid_capstyle="butt", zorder=6)
    ax.text(x + length / 2, y + 0.015 * (y1 - y0), label, ha="center", va="bottom", color=INK, fontsize=11, zorder=6)
    ax.annotate("N", xy=(x1 - 0.06 * (x1 - x0), y1 - 0.05 * (y1 - y0)),
                xytext=(x1 - 0.06 * (x1 - x0), y1 - 0.14 * (y1 - y0)), ha="center", fontsize=13, fontweight="bold",
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.6), color=INK, zorder=6)


# panel a: municipality
ax = axes[0]
roads.plot(ax=ax, color=ROAD, linewidth=0)
canopy.plot(ax=ax, color=TREE, linewidth=0)
sensors(ax, 46)
bx0, by0, bx1, by1 = roads.total_bounds
pad = 300
ax.set_xlim(bx0 - pad, bx1 + pad); ax.set_ylim(by0 - pad, by1 + pad)
ax.add_patch(Rectangle((zx0, zy0), zx1 - zx0, zy1 - zy0, fill=False, ec=INK, lw=1.4, ls="--", zorder=6))
ax.text(zx1 + 120, zy1 - 120, "b", fontsize=14, fontweight="bold", color=INK, va="top", zorder=6)
scalebar(ax, 2000, "2 km")

# panel b: central city
ax = axes[1]
clip = (zx0, zy0, zx1, zy1)
roads.cx[zx0:zx1, zy0:zy1].plot(ax=ax, color=ROAD, linewidth=0)
foot.cx[zx0:zx1, zy0:zy1].plot(ax=ax, color=FOOT, linewidth=0)
canopy.cx[zx0:zx1, zy0:zy1].plot(ax=ax, color=TREE, linewidth=0, alpha=0.9)
sensors(ax, 90)
ax.set_xlim(zx0, zx1); ax.set_ylim(zy0, zy1)
scalebar(ax, 500, "500 m")

for ax in axes:
    ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([]); ax.set_xlabel(""); ax.set_ylabel("")
    for sp in ax.spines.values():
        sp.set_color("#d0d0d0")

n_b, n_s = int(s.bare.sum()), int((~s.bare).sum())
handles = [Line2D([], [], marker="o", ls="", ms=10, mfc=BARE, mec="white", label=f"Sensor, low-canopy footpath (< 10%), n = {n_b}"),
           Line2D([], [], marker="o", ls="", ms=10, mfc=SHADE, mec="white", label=f"Sensor, higher-canopy footpath (10%+), n = {n_s}"),
           Patch(fc=TREE, label="Tree canopy 2021"), Patch(fc=FOOT, label="Footpath"), Patch(fc=ROAD, label="Street corridor")]
fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False, fontsize=12.2, bbox_to_anchor=(0.5, 0.01))
# layout as revised by the authors: equal-height panels, titles on one line, larger legend
axes[0].set_position([0.040, 0.107, 0.399, 0.781]); axes[0].set_anchor("N")
axes[1].set_position([0.490, 0.112, 0.466, 0.771]); axes[1].set_anchor("N")
fig.text(0.040, 0.945, "a  City of Melbourne", fontsize=20, fontweight="bold", color=INK, va="center")
fig.text(0.490, 0.945, "b  Central city", fontsize=20, fontweight="bold", color=INK, va="center")
fig.savefig(OUT, dpi=600, facecolor="white"); fig.savefig(os.path.splitext(OUT)[0] + ".pdf", facecolor="white")
print("saved", OUT)
