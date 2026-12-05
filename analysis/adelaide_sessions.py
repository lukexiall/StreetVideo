"""Shared helper: add observed sessions with no recorded pedestrians (volume 0) to the Adelaide pedestrian table.

The 'Sessions' sheet lists all 2,700 scheduled sessions. Sessions with no pedestrian records (no pedestrians passed)
are added with pedestrian_volume_session = 0 and no duration, and flagged zero_session = 1. Segment attributes
(street, 5D measures) are copied from the same segment; seasonal GVI from the 'GVI' sheet.
"""
import numpy as np
import pandas as pd


def add_zero_sessions(p, obs_path):
    ss = pd.read_excel(obs_path, "Sessions")
    gvi = pd.read_excel(obs_path, "GVI")
    p = p.copy()
    p["zero_session"] = 0
    miss = ss[~ss.session.isin(p.session)]
    rows = []
    for r in miss.itertuples():
        t = p[p.segment == r.segment].iloc[0].copy()
        for k in ("session", "season", "date", "period", "day_type"):
            t[k] = getattr(r, k)
        t["GVI_seasonal"] = gvi[(gvi.segment == r.segment) & (gvi.season == r.season)].GVI_seasonal.iloc[0]
        t["pedestrian_volume_session"] = 0
        t["duration_s"] = np.nan
        t["departure_status"] = np.nan
        t["zero_session"] = 1
        rows.append(t)
    if rows:
        p = pd.concat([p, pd.DataFrame(rows)], ignore_index=True)
    return p
