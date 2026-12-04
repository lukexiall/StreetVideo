"""Reader-friendly AEDA workbook: paste one export, get one summary table.

Usage: python3 analysis/aeda_friendly_xlsx.py <date_list_xlsx from aeda_date_list.py> <out_xlsx>

Sheet "Start here": two steps.
Sheet "Paste here": empty; paste a daily export (date, daily footfall, optional 11 am-4 pm share) for any period,
                    in any order, extra days are fine.
Sheet "Summary": one row per summer, filled automatically.
Sheet "Dates (reference)": the selected hot and comparison days; footfall is looked up from "Paste here".
"""
import sys

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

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


def header(ws, height=32):
    for c in ws[1]:
        c.fill, c.font = HEAD, WHITE
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = height


wb = Workbook()
s = wb.active; s.title = "Start here"
lines = [("Rundle Mall – summer footfall on hot days", Font(bold=True, size=14)), ("", None),
         ("Two steps", B),
         ("1.  Paste a daily footfall export (date and total daily footfall) into the 'Paste here' sheet.", None),
         ("     Any period and any order is fine – extra days are simply ignored.", None),
         ("2.  Send us the 'Summary' sheet only (one row per summer). It fills in by itself.", None), ("", None),
         ("Optional: a third column with the share of daily footfall between 11 am and 4 pm.", None),
         ("Please leave out days affected by sensor outages, and skip any summers you do not have.", None), ("", None),
         ("How the days were chosen (see 'Dates (reference)')", B),
         ("Hot day: maximum of 35 °C or above (Bureau of Meteorology, Adelaide West Terrace, station 023000).", None),
         ("Comparison day: same day of the week one or two weeks before or after a hot day, below 30 °C.", None),
         ("Public holidays and 24 December – 1 January are left out.", None)]
for i, (txt, f) in enumerate(lines, 1):
    c = s.cell(row=i, column=1, value=txt)
    if f:
        c.font = f
s.column_dimensions["A"].width = 105

p = wb.create_sheet("Paste here")
p.append(["Date", "Daily footfall", "Share 11 am–4 pm (%, optional)"])
header(p)
for r in range(2, 2002):
    for col in range(1, 4):
        p.cell(row=r, column=col).fill = FILL
    p.cell(row=r, column=1).number_format = "d mmm yyyy"
for col, w in zip("ABC", [14, 16, 22]):
    p.column_dimensions[col].width = w
p.freeze_panes = "A2"

m = wb.create_sheet("Summary")
t = wb.create_sheet("Dates (reference)")
t.append(["Summer", "Date", "Day", "Max temp (°C)", "Type", "Daily footfall", "Share 11 am–4 pm (%)"])
header(t)
for i, r in enumerate(d.itertuples(), 2):
    look = lambda k: (f"=IFERROR(VLOOKUP(B{i},'Paste here'!$A:$C,{k},FALSE),"
                      f"IFERROR(VLOOKUP(TEXT(B{i},\"dd/mm/yyyy\"),'Paste here'!$A:$C,{k},FALSE),\"\"))")
    t.append([r.summer, r.date.to_pydatetime(), r.date.strftime("%A"), round(r.max_temp_c, 1), r.kind, look(2), look(3)])
    row = t[i]
    row[1].number_format = "d mmm yyyy"
    for c in row:
        c.border = BOX
        if r.kind == "Hot day":
            c.fill = HOT
for col, w in zip("ABCDEFG", [10, 14, 12, 13, 16, 15, 20]):
    t.column_dimensions[col].width = w
t.freeze_panes = "A2"
n = t.max_row

m.append(["Summer", "Hot days (n)", "Average daily footfall, hot days", "Comparison days (n)",
          "Average daily footfall, comparison days", "Difference (%)", "Share 11 am–4 pm, hot days (%)",
          "Share 11 am–4 pm, comparison days (%)"])
header(m, 45)
rng = lambda col: f"'Dates (reference)'!${col}$2:${col}${n}"
for i, sm in enumerate(sorted(d.summer.unique()), 2):
    hot = f'{rng("A")},"{sm}",{rng("E")},"Hot day"'
    cmp_ = f'{rng("A")},"{sm}",{rng("E")},"Comparison day"'
    m.append([sm,
              f'=COUNTIFS({hot},{rng("F")},">0")',
              f'=IFERROR(ROUND(AVERAGEIFS({rng("F")},{hot},{rng("F")},">0"),0),"")',
              f'=COUNTIFS({cmp_},{rng("F")},">0")',
              f'=IFERROR(ROUND(AVERAGEIFS({rng("F")},{cmp_},{rng("F")},">0"),0),"")',
              f'=IFERROR(ROUND(100*(C{i}/E{i}-1),1),"")',
              f'=IFERROR(ROUND(AVERAGEIFS({rng("G")},{hot},{rng("G")},">0"),1),"")',
              f'=IFERROR(ROUND(AVERAGEIFS({rng("G")},{cmp_},{rng("G")},">0"),1),"")'])
for row in m.iter_rows(min_row=2):
    for c in row:
        c.border, c.fill, c.alignment = BOX, GREY, Alignment(horizontal="center")
    row[0].font = B
for col, w in zip("ABCDEFGH", [11, 12, 20, 15, 22, 14, 18, 20]):
    m.column_dimensions[col].width = w
m.cell(row=m.max_row + 2, column=1,
       value="This sheet fills in automatically from 'Paste here'. Only these figures need to be sent.").font = Font(italic=True, color="595959")
wb.move_sheet("Summary", offset=-1)
wb.save(OUT)
print(len(d), "dates;", d.summer.nunique(), "summers")
