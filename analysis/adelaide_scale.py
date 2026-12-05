"""Adelaide: does the canopy-measurement scale matter, as in Melbourne?

Usage: python3 analysis/adelaide_scale.py <observations_xlsx> <table_s4_bom_xlsx> <segments_js> <reconstructed_csv> <canopy_tif> <out_dir>

Scales: segment canopy (thesis, measured on the ~20 m segment) and canopy share of all land within 50, 100 and 250 m
of the reconstructed segment centre (DEW 2022 canopy, 0.5 m). For each scale, low = the 52 segments with the least
canopy (the number below 10% on the thesis measure). Volume model as in adelaide_heat.py (segment x season x window
fixed effects, date-clustered), hot day = max >= 30 degC. Stacked model gives the difference segment minus buffer.
Placement check: Gouger Street re-placed from the published G1 coordinate (138.5941, -34.9304), numbered westward.
"""
import json
import os
import re
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import pyfixest as pf

from adelaide_sessions import add_zero_sessions
import rasterio
from rasterio.windows import from_bounds
from scipy.stats import norm

OBS, S4, SEGJS, REC, TIF, OUT = sys.argv[1:7]
os.makedirs(OUT, exist_ok=True)
b = pd.read_excel(S4, "BoM daily", header=2)
b.columns = ["date", "tmin", "tmax", "rain", "t09", "t15", "t0915"]
b["date"] = pd.to_datetime(b.date, errors="coerce")
seg = pd.DataFrame(json.loads(re.search(r"SEGMENT_DATA = (\[.*?\]);", open(SEGJS).read(), re.S).group(1))).set_index("seg")
rec = pd.read_csv(REC).set_index("segment")
src = rasterio.open(TIF)


def buffers(x, y):
    out = {}
    for rad in (50, 100, 250):
        w = from_bounds(x - rad, y - rad, x + rad, y + rad, src.transform)
        a_ = src.read(1, window=w) == 1
        yy, xx = np.mgrid[0:a_.shape[0], 0:a_.shape[1]]
        X, Y = src.window_transform(w) * (xx + 0.5, yy + 0.5)
        out[rad] = 100 * a_[(X - x) ** 2 + (Y - y) ** 2 <= rad ** 2].mean()
    return out


# alternative Gouger placement anchored at the published G1 point, numbered westward along the street axis
alt = rec.copy()
gg = rec[rec.street == "gouger"]
u = np.array([gg.x.iloc[-1] - gg.x.iloc[0], gg.y.iloc[-1] - gg.y.iloc[0]]); u /= np.linalg.norm(u)
if u[0] > 0:
    u = -u
p0 = gpd.GeoSeries(gpd.points_from_xy([138.5941], [-34.9304]), crs=4326).to_crs(7854).iloc[0]
for k, sid in enumerate(sorted(gg.index, key=lambda s: int(re.sub(r"\D", "", s)))):
    c = np.array([p0.x, p0.y]) + u * (20 * k + 10)
    bb = buffers(*c)
    alt.loc[sid, ["x", "y", "all_land_50m", "all_land_100m", "all_land_250m"]] = [c[0], c[1], bb[50], bb[100], bb[250]]

s = add_zero_sessions(pd.read_excel(OBS, "Pedestrians"), OBS).drop_duplicates("session")
s["date"] = pd.to_datetime(s.date)
s = s.merge(b, on="date", how="left")
s["volume"] = s.pedestrian_volume_session
s["weekend"] = (s.day_type == "weekend").astype(int)
s["wet"] = (s.rain > 0.2).astype(int)
s["school_hol"] = ((s.date >= "2025-12-13") | s.date.between("2025-09-27", "2025-10-12")).astype(int)
s["pub_hol"] = s.date.isin(pd.to_datetime(["2025-10-06", "2025-12-24", "2025-12-25", "2025-12-26", "2025-12-31", "2026-01-01"])).astype(int)
s["hot"] = (s.tmax >= 30).astype(int)
s["fe"] = s.segment + "_" + s.season + "_" + s.period
NLOW = int((seg.canopy < 10).sum())
CT = ["weekend", "wet", "school_hol", "pub_hol"]
res = []
for placement, R in [("free fit", rec), ("Gouger anchored at published G1", alt)]:
    scales = {"segment": seg.canopy, "b50": R.all_land_50m, "b100": R.all_land_100m, "b250": R.all_land_250m}
    parts = []
    for k, ser in scales.items():
        low = ser.rank(method="first") <= NLOW
        d = s[["volume", "hot", "fe", "segment", "date"] + CT].copy()
        d["st"] = k + "_" + d.fe
        for kk in scales:
            on = int(kk == k)
            d[f"h_{kk}"] = d.hot * on
            d[f"lo_{kk}"] = d.hot * d.segment.map(low).astype(int) * on
            for c_ in CT:
                d[f"{c_}_{kk}"] = d[c_] * on
        parts.append(d)
    st = pd.concat(parts, ignore_index=True)
    terms = [f"{p}_{kk}" for kk in scales for p in ["h", "lo"] + CT]
    fit = pf.fepois("volume ~ " + " + ".join(terms) + " | st", data=st, vcov={"CRV1": "date"})
    t, V = fit.tidy(), fit._vcov
    ix = {kk: list(t.index).index(f"lo_{kk}") for kk in scales}
    for kk in scales:
        i = ix[kk]
        res.append({"placement": placement, "comparison": f"{kk}: low vs rest", "est_logpts": 100 * t.Estimate.iloc[i],
                    "lo": 100 * (t.Estimate.iloc[i] - 1.96 * np.sqrt(V[i, i])), "hi": 100 * (t.Estimate.iloc[i] + 1.96 * np.sqrt(V[i, i])),
                    "p": t["Pr(>|t|)"].iloc[i]})
    for kk in ["b50", "b100", "b250"]:
        i, j = ix["segment"], ix[kk]
        dl = t.Estimate.iloc[i] - t.Estimate.iloc[j]
        se = np.sqrt(V[i, i] + V[j, j] - 2 * V[i, j])
        res.append({"placement": placement, "comparison": f"segment minus {kk}", "est_logpts": 100 * dl, "lo": 100 * (dl - 1.96 * se),
                    "hi": 100 * (dl + 1.96 * se), "p": 2 * norm.sf(abs(dl / se))})
    cr = pd.DataFrame({k: v.reindex(seg.index) for k, v in scales.items()}).corr().loc["segment"].round(2).to_dict()
    sd = pd.DataFrame({k: v.reindex(seg.index) for k, v in scales.items()}).std().round(1).to_dict()
    print(placement, "| corr with segment canopy:", cr, "| SD:", sd, flush=True)
r = pd.DataFrame(res)
r.round(4).to_csv(f"{OUT}/adelaide_scale.csv", index=False)
print(r.round(3).to_string(index=False))
