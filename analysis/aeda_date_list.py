"""Date list for the AEDA (Rundle Mall) summary request.

Usage: python3 analysis/aeda_date_list.py <bom_daily_max_csv> <out_xlsx> [first_summer_start_year]

Input: Bureau of Meteorology Climate Data Online daily maximum temperature, station 023000 (Adelaide West Terrace),
       CSV as downloaded (columns include Year, Month, Day, "Maximum temperature (Degree C)").
Summer = 1 November to 31 March.
Hot day: maximum >= 35 degC.
Comparison days for each hot day: the same weekday 7 and 14 days before and after (up to four), kept only if the
maximum was below 30 degC, the day is in the same summer, is not a South Australian public holiday, is not itself
within 1 day of a hot day, and is not 24-31 December or 1 January (Christmas trading).
Hot days on public holidays or 24 Dec - 1 Jan are also left out. Each comparison day is listed once per summer.
Output: one sheet per summer (date, weekday, max temp, type, matched hot day) plus a summary sheet and a notes sheet.
"""
import sys

import holidays
import pandas as pd

SRC, OUT = sys.argv[1:3]
FIRST = int(sys.argv[3]) if len(sys.argv) > 3 else 2015
b = pd.read_csv(SRC)
tcol = [c for c in b.columns if "Maximum temperature" in c][0]
b["date"] = pd.to_datetime(dict(year=b.Year, month=b.Month, day=b.Day))
b = b.set_index("date")[tcol].astype(float).rename("tmax").dropna()
hol = holidays.Australia(subdiv="SA", years=range(FIRST, 2028))


def summer(d):
    return d.year if d.month >= 11 else d.year - 1


def excluded(d):
    return d in hol or (d.month == 12 and d.day >= 24) or (d.month == 1 and d.day == 1)


s = b[b.index.month.isin([11, 12, 1, 2, 3])]
s = s[s.index.map(summer) >= FIRST]
hot = s[(s >= 35) & ~s.index.map(excluded)]
near_hot = set()
for d in s[s >= 35].index:
    near_hot.update([d - pd.Timedelta(days=1), d, d + pd.Timedelta(days=1)])
rows = []
for d, t in hot.items():
    rows.append({"date": d, "type": "hot (max >= 35 °C)", "max_temp_c": t, "matched_hot_day": d})
    for k in (-14, -7, 7, 14):
        c = d + pd.Timedelta(days=k)
        if c in s.index and summer(c) == summer(d) and s[c] < 30 and not excluded(c) and c not in near_hot:
            rows.append({"date": c, "type": "comparison", "max_temp_c": s[c], "matched_hot_day": d})
r = pd.DataFrame(rows)
r["summer"] = r.date.map(lambda d: f"{summer(d)}–{str(summer(d) + 1)[2:]}")
r["weekday"] = r.date.dt.day_name()
cmp_ = r[r.type == "comparison"].drop_duplicates("date")
r = pd.concat([r[r.type != "comparison"], cmp_]).sort_values(["summer", "date"])
summ = r.groupby(["summer", "type"]).date.nunique().unstack().fillna(0).astype(int)
with pd.ExcelWriter(OUT) as w:
    pd.DataFrame({"Notes": [
        "Rundle Mall summary request: list of dates, 1 November – 31 March each summer.",
        "Hot day: daily maximum of 35 °C or above, Bureau of Meteorology, Adelaide (West Terrace) station 023000.",
        "Comparison days: same weekday 7 and 14 days before and after each hot day, maximum below 30 °C, "
        "not a public holiday, not 24 December – 1 January, not next to a hot day.",
        "Requested for each summer: number of hot days with valid data; average daily footfall on hot days; "
        "average daily footfall on comparison days; number of comparison days.",
        "Optional: share of daily footfall between 11 am and 4 pm, for hot days and for comparison days.",
        "Please leave out any dates affected by sensor outages and let us know which ones."]}).to_excel(w, sheet_name="Notes", index=False)
    summ.to_excel(w, sheet_name="Summary")
    for k, g in r.groupby("summer"):
        g.assign(date=g.date.dt.strftime("%Y-%m-%d"), matched_hot_day=g.matched_hot_day.dt.strftime("%Y-%m-%d"))[
            ["date", "weekday", "max_temp_c", "type", "matched_hot_day"]].to_excel(w, sheet_name=k, index=False)
print(summ)
