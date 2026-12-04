"""Reader-friendly version of the AEDA date list.

Usage: python3 analysis/aeda_friendly_xlsx.py <date_list_xlsx from aeda_date_list.py> <out_xlsx>

Sheet 1 "Start here": three short steps.
Sheet 2 "Dates": one list (summer, date, day, max temp, hot/comparison) with an empty "Daily footfall" column.
Sheet 3 "Summary": one row per summer; numbers fill in automatically from the Dates sheet (AVERAGEIFS / COUNTIFS),
so the only task is to paste daily totals. The daily column can be deleted before sending if preferred
(copy the Summary sheet as values first).
"""
import sys

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

SRC, OUT = sys.argv[1:3]
sheets = pd.read_excel(SRC, sheet_name=None)
d = pd.concat([g.assign(summer=k) for k, g in sheets.items() if k not in ("Notes", "Summary")], ignore_index=True)
d["date"] = pd.to_datetime(d.date)
d = d.sort_values("date")
d["kind"] = d.type.map(lambda t: "Hot day" if t.startswith("hot") else "Comparison day")

HEAD = PatternFill("solid", fgColor="1F4E79"); HOT = PatternFill("solid", fgColor="FDE9D9")
FILL = PatternFill("solid", fgColor="FFF2CC"); GREY = PatternFill("solid", fgColor="F2F2F2")
WHITE = Font(bold=True, color="FFFFFF"); B = Font(bold=True)
thin = Side(style="thin", color="D9D9D9"); BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
wb = Workbook()

s = wb.active; s.title = "Start here"
lines = [("Rundle Mall – summer footfall on hot days", Font(bold=True, size=14)),
         ("", None),
         ("What we are asking for", B),
         ("Average daily footfall on hot days (35 °C or above) and on ordinary comparison days, for each summer.", None),
         ("", None),
         ("Three steps", B),
         ("1.  Go to the 'Dates' sheet and paste the total daily footfall for Rundle Mall in the yellow column.", None),
         ("     Leave a cell blank if the data for that day are missing or unreliable.", None),
         ("2.  The 'Summary' sheet then fills in by itself.", None),
         ("3.  Send us the 'Summary' sheet only. Feel free to skip any summers you do not have.", None),
         ("", None),
         ("Optional: the share of daily footfall between 11 am and 4 pm (second yellow column).", None),
         ("", None),
         ("How the dates were chosen", B),
         ("Hot day: maximum temperature of 35 °C or above (Bureau of Meteorology, Adelaide West Terrace, station 023000).", None),
         ("Comparison day: the same day of the week one or two weeks before or after a hot day, below 30 °C.", None),
         ("Public holidays and 24 December – 1 January are left out.", None)]
for i, (txt, f) in enumerate(lines, 1):
    c = s.cell(row=i, column=1, value=txt)
    if f:
        c.font = f
s.column_dimensions["A"].width = 110

t = wb.create_sheet("Dates")
cols = ["Summer", "Date", "Day", "Max temp (°C)", "Type", "Daily footfall", "Share 11 am–4 pm (%, optional)"]
t.append(cols)
for r in d.itertuples():
    t.append([r.summer, r.date.to_pydatetime(), r.date.strftime("%A"), round(r.max_temp_c, 1), r.kind, None, None])
for c in t[1]:
    c.fill, c.font, c.alignment = HEAD, WHITE, Alignment(horizontal="center", wrap_text=True)
for row in t.iter_rows(min_row=2):
    row[1].number_format = "d mmm yyyy"
    if row[4].value == "Hot day":
        for c in row[:5]:
            c.fill = HOT
    row[5].fill = row[6].fill = FILL
    for c in row:
        c.border = BOX
for col, w in zip("ABCDEFG", [10, 14, 12, 13, 16, 16, 18]):
    t.column_dimensions[col].width = w
t.freeze_panes = "A2"; t.auto_filter.ref = f"A1:G{t.max_row}"
n = t.max_row

m = wb.create_sheet("Summary")
hdr = ["Summer", "Hot days (n)", "Average daily footfall, hot days", "Comparison days (n)",
       "Average daily footfall, comparison days", "Difference (%)", "Share 11 am–4 pm, hot days (%)",
       "Share 11 am–4 pm, comparison days (%)"]
m.append(hdr)
rng = lambda col: f"Dates!${col}$2:${col}${n}"
for i, sm in enumerate(sorted(d.summer.unique()), 2):
    hot = f'{rng("A")},"{sm}",{rng("E")},"Hot day"'
    cmp_ = f'{rng("A")},"{sm}",{rng("E")},"Comparison day"'
    m.append([sm,
              f'=COUNTIFS({hot},{rng("F")},"<>")',
              f'=IFERROR(ROUND(AVERAGEIFS({rng("F")},{hot}),0),"")',
              f'=COUNTIFS({cmp_},{rng("F")},"<>")',
              f'=IFERROR(ROUND(AVERAGEIFS({rng("F")},{cmp_}),0),"")',
              f'=IFERROR(ROUND(100*(C{i}/E{i}-1),1),"")',
              f'=IFERROR(ROUND(AVERAGEIFS({rng("G")},{hot}),1),"")',
              f'=IFERROR(ROUND(AVERAGEIFS({rng("G")},{cmp_}),1),"")'])
for c in m[1]:
    c.fill, c.font, c.alignment = HEAD, WHITE, Alignment(horizontal="center", vertical="center", wrap_text=True)
m.row_dimensions[1].height = 45
for row in m.iter_rows(min_row=2):
    for c in row:
        c.border, c.fill = BOX, GREY
        c.alignment = Alignment(horizontal="center")
    row[0].font = B
for col, w in zip("ABCDEFGH", [11, 12, 20, 15, 22, 14, 18, 20]):
    m.column_dimensions[col].width = w
m.cell(row=m.max_row + 2, column=1, value="Grey cells calculate automatically from the 'Dates' sheet.").font = Font(italic=True, color="595959")
wb.save(OUT)
print(len(d), "dates;", d.summer.nunique(), "summers")
