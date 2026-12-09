import json, sys, copy
from docx import Document
from docx.shared import Pt, Cm, Mm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

STRUCT, FIGDIR, OUT = sys.argv[1:4]
o = json.load(open(STRUCT, encoding='utf-8'))
T = {k: o[i]['rows'] for k, i in {'S1': 28, 'S2': 30, 'S2a': 32, 'S2b': 34, 'S3': 37, 'S4': 39, 'S5': 41, 'S6': 43, 'S7': 45, 'S8': 48,
                                    'S9': 51, 'S10': 53, 'S12': 56, 'S16': 59, 'S17': 62, 'S18': 64, 'S12b': 67, 'S14': 70,
                                    'S11': 73, 'S13': 76, 'S15': 79}.items()}

doc = Document()
st = doc.styles['Normal']
st.font.name = 'Arial'; st.font.size = Pt(12)
st.element.rPr.rFonts.set(qn('w:eastAsia'), 'Arial')
st.paragraph_format.line_spacing = 1.08
st.paragraph_format.space_after = Pt(6)
for h in ('Heading 1', 'Heading 2', 'Heading 3', 'Title'):
    s = doc.styles[h]; s.font.name = 'Arial'; s.font.size = Pt(12); s.font.bold = True; s.font.color.rgb = RGBColor(0, 0, 0)
    s.font.italic = False
    rpr = s.element.get_or_add_rPr(); rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rpr.insert(0, rf)
    for a in ('w:ascii', 'w:hAnsi', 'w:eastAsia', 'w:cs'):
        rf.set(qn(a), 'Arial')
    for a in ('w:asciiTheme', 'w:hAnsiTheme', 'w:eastAsiaTheme', 'w:cstheme'):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    s.paragraph_format.space_before = Pt(12); s.paragraph_format.space_after = Pt(6)
    s.paragraph_format.line_spacing = 1.08
doc.styles['Heading 3'].font.italic = True; doc.styles['Heading 3'].font.bold = False

sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(215.9), Mm(279.4)
for m in ('left_margin', 'right_margin', 'top_margin', 'bottom_margin'):
    setattr(sec, m, Cm(2.54))


def page_number(section):
    p = section.footer.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run()
    for t, txt in (('begin', None), (None, 'PAGE'), ('end', None)):
        if t:
            e = OxmlElement('w:fldChar'); e.set(qn('w:fldCharType'), t); r._r.append(e)
        else:
            e = OxmlElement('w:instrText'); e.set(qn('xml:space'), 'preserve'); e.text = txt; r._r.append(e)
    r.font.name = 'Arial'; r.font.size = Pt(12)




def para(text, bold_lead=None, style=None, align=None, space_after=6, keep=False, spacing=None):
    p = doc.add_paragraph(style=style)
    if bold_lead:
        r = p.add_run(bold_lead); r.bold = True
    p.add_run(text)
    p.paragraph_format.space_after = Pt(space_after)
    if spacing:
        p.paragraph_format.line_spacing = spacing
    if align:
        p.alignment = align
    if keep:
        p.paragraph_format.keep_with_next = True
    return p


def H(text, level=1):
    return doc.add_heading(text, level=level)


def border(cell, top=None, bottom=None):
    tcPr = cell._tc.get_or_add_tcPr()
    b = OxmlElement('w:tcBorders')
    for side, val in (('top', top), ('bottom', bottom), ('left', None), ('right', None)):
        e = OxmlElement(f'w:{side}')
        if val:
            e.set(qn('w:val'), 'single'); e.set(qn('w:sz'), str(val)); e.set(qn('w:color'), '000000')
        else:
            e.set(qn('w:val'), 'nil')
        b.append(e)
    tcPr.append(b)


def table(label, title, rows, widths, note=None, align_first_left=True):
    if label is None:
        cap = doc.add_paragraph(); cap.paragraph_format.keep_with_next = True
        cap.paragraph_format.space_before = Pt(8); cap.paragraph_format.space_after = Pt(4); cap.paragraph_format.line_spacing = 1.0
        r = cap.add_run(title); r.italic = True
        return _body(rows, widths, note, align_first_left)
    cap = doc.add_paragraph(); cap.paragraph_format.keep_with_next = True
    cap.paragraph_format.space_before = Pt(12); cap.paragraph_format.space_after = Pt(4); cap.paragraph_format.line_spacing = 1.0
    r = cap.add_run(label + '. '); r.bold = True
    cap.add_run(title)
    return _body(rows, widths, note, align_first_left)


def _body(rows, widths, note, align_first_left):
    nr, nc = len(rows), len(rows[0])
    t = doc.add_table(rows=nr, cols=nc)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    tblPr = t._tbl.tblPr
    lay = OxmlElement('w:tblLayout'); lay.set(qn('w:type'), 'fixed'); tblPr.append(lay)
    tw = OxmlElement('w:tblW'); tw.set(qn('w:w'), str(int(sum(widths) * 567))); tw.set(qn('w:type'), 'dxa')
    old = tblPr.find(qn('w:tblW'))
    if old is not None: tblPr.remove(old)
    tblPr.append(tw)
    grid = t._tbl.tblGrid
    for k, gc in enumerate(grid.findall(qn('w:gridCol'))):
        gc.set(qn('w:w'), str(int(widths[k] * 567)))
    for i, row in enumerate(rows):
        tr = t.rows[i]._tr
        if i == 0:
            trPr = tr.get_or_add_trPr(); h = OxmlElement('w:tblHeader'); trPr.append(h)
        cs = OxmlElement('w:cantSplit'); tr.get_or_add_trPr().append(cs)
        for j, val in enumerate(row):
            c = t.cell(i, j); c.width = Cm(widths[j])
            p = c.paragraphs[0]; p.paragraph_format.line_spacing = 1.0; p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(2)
            if i == 0:
                p.paragraph_format.keep_with_next = True
            run = p.add_run(val); run.font.size = Pt(12)
            if i == 0:
                run.bold = True
            if j > 0 or not align_first_left:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            border(c, top=8 if i == 0 else None, bottom=6 if i == 0 else (8 if i == nr - 1 else None))
    if note:
        n = doc.add_paragraph(); n.paragraph_format.line_spacing = 1.0; n.paragraph_format.space_before = Pt(4)
        n.paragraph_format.space_after = Pt(12)
        r = n.add_run('Note: '); r.italic = True
        n.add_run(note)
    return t


def panels(label, title, blocks, note):
    """One table number with panels A, B, C: blocks = [(panel title, rows, widths)]."""
    for k, (pt, rows, widths) in enumerate(blocks):
        if k == 0:
            cap = doc.add_paragraph(); cap.paragraph_format.keep_with_next = True
            cap.paragraph_format.space_before = Pt(12); cap.paragraph_format.space_after = Pt(4); cap.paragraph_format.line_spacing = 1.0
            r = cap.add_run(label + '. '); r.bold = True
            cap.add_run(title)
        table(None, pt, rows, widths, note if k == len(blocks) - 1 else None)


def figure(label, title, path, width_cm=16):
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(path, width=Cm(width_cm))
    c = doc.add_paragraph(); c.paragraph_format.space_after = Pt(12); c.paragraph_format.line_spacing = 1.0
    r = c.add_run(label + '. '); r.bold = True
    c.add_run(title)


def drop_rows(rows, starts):
    return [r for r in rows if not any(r[0].startswith(s) for s in starts)]


# ------------------------------------------------------------------ title
t = doc.add_paragraph(); r = t.add_run('Supplementary Material'); r.bold = True
t = doc.add_paragraph(); r = t.add_run('Nonlinear associations between footpath tree canopy and pedestrian counts in extreme heat: Evidence from Melbourne')
para('Section S1 describes the data. Section S2 gives methods that are summarised in the main text. Sections S3 to S5 report '
     'additional results, Section S6 contains the supplementary figures and Section S7 describes the code. Tables and figures are '
     'numbered in the order in which the main text cites them.')

# ------------------------------------------------------------------ S1
H('S1 Data', 1)
para('Table S1 lists each data source, its coverage and how it was processed. The main text (Section 2.1) describes the study '
     'area and the analysis sample.')
S1 = [['Data', 'Source and coverage', 'Processing'],
      ['Pedestrian counts', 'City of Melbourne Pedestrian Counting System; hourly, 2009–2026; the downloaded files contain no counts from 1 November 2022 to 21 November 2024 (the archive file is labelled to 14 December 2022 but ends on 31 October 2022)',
       '100 outdoor sensors of 134 with coordinates; 34 indoor sensors excluded. Outdoor sensors with records: 25 in 2009–2014, 48 in 2015–2019 and 100 in 2022–2026. Sensors are mounted overhead and count passes by direction. An hour with no passes is recorded as zero.'],
      ['Analysis sample', 'Derived from the counts',
       'November–March, 08:00–18:59. Excludes 1 March 2020 to 31 December 2021, Victorian public holidays and sensor-days with zero counts throughout the daytime window. 809,376 sensor-hours on 1,924 days.'],
      ['Weather', 'Open-Meteo historical archive; hourly; CBD point (−37.814, 144.963)',
       'Temperature, precipitation, wind speed, relative humidity, direct and shortwave radiation, cloud cover and apparent temperature, in local time. Hourly 90th-percentile thresholds range from about 21 °C at night to 31.7 °C at 15:00.'],
      ['Temperature check', 'City of Melbourne microclimate sensors; nine street-level sensors',
       'Warm-season daytime hours: r = 0.88 and RMSE 2.75 °C. Street sensors were 0.93 °C warmer on average. Extreme-heat classification agreed in 95% of hours.'],
      ['Tree canopy', 'City of Melbourne Tree Canopies 2011 (aerial photography with LiDAR), 2018 (aerial photography) and 2021 (multispectral imagery)',
       'Downloaded as tiled GeoJSON because shapefile exports stop at 50,000 features. Tiles were de-duplicated and checked against the published totals of 410, 421 and 442 ha.'],
      ['Counted footpath', 'City of Melbourne footpaths and road segments',
       'Footpath polygons were merged into connected pieces (0.3 m buffer). The piece nearest each sensor, clipped to its road segment buffered by 20 m, is the counted side. Canopy share is canopy area divided by footpath area.'],
      ['Built environment', 'City of Melbourne CLUE 2024, 2023 building footprints, footpaths, road segments, corridors and café seats; Public Transport Victoria GTFS stops',
       '5D measures, building cover and building shade (main text, Section 2.2).'],
      ['Tree heights', 'City of Melbourne 3D point cloud, May 2018, 7.5 cm ground sampling', 'Section S2.5.'],
      ['Adelaide observations', 'Xia et al. (2026); Bureau of Meteorology station 023000 (West Terrace)',
       '100 segments of about 20 m on four streets; 108 days from 21 July 2025 to 8 January 2026; 2,700 twenty-minute sessions (four with no pedestrians); 138,873 pedestrian records. Daily maximum, 09:00 and 15:00 temperature and rainfall. Segment canopy (2022) from the study segment table.']]
table('Table S1', 'Data sources and processing.', S1, [3.2, 5.4, 7.4])

# ------------------------------------------------------------------ S2
H('S2 Methods', 1)
H('S2.1 Common sensors and equipment changes', 2)
para('The temporal comparison uses all 25 outdoor sensors with recorded counts in 2009–2014, 2015–2019 and 2022–2026 '
     '(Table S6). Period coverage is based on recorded counts rather than metadata installation dates. City of Melbourne '
     'sensor notes record a device change or relocation at seven of the 25 sensors: St Kilda Rd–Alexandra Gardens (laser to '
     '3D, 2019), Docklands Waterfront City (replacement, 2019), Alfred Place (upgrade, 2019), Collins Place South (upgrade, '
     '2020), Flinders Underpass (upgrade, 2021), Princes Bridge (replacement, date not given) and Sandridge Bridge '
     '(relocation, 2019). Five further sensors have a 2023 “Pushbox Upgrade” entry.')
para('The trend model was repeated without the seven sensors (18 remain), then also without the five Pushbox sensors '
     '(13 remain), and separately for the seven changed sensors (Table S5, Panel B). All versions use hours below 25 °C as the '
     'baseline within each period. For the six changes with a date, daily counts at the sensor were compared with the sum '
     'of the 18 unchanged sensors in the 56 days after and the 56 days before the change, skipping three days on either '
     'side (Table S6). The matched strata compare hours within the same sensor and month, so a constant shift in count '
     'level is absorbed.')
H('S2.2 Additional checks', 2)
para('Table S2 lists the additional checks, what each changes relative to the main model and where its result is reported.')
S2 = [['Check', 'What changes', 'Results'],
      ['Canopy thresholds', 'Bare-versus-rest contrasts at 5, 10, 15 and 20% canopy; hinge models with a knot at each value', 'Table S4'],
      ['Displacement', 'Hot days (three or more extreme-heat hours between 12:00 and 17:59) against matched days for daytime, evening and whole-day totals; hourly network total of all sensors with year-month × weekday × hour strata and the log number of active sensors', 'Table S4'],
      ['Placebo', 'Among non-extreme hours, an indicator that the same hour tomorrow is extreme heat, with and without today’s temperature band', 'Table S4'],
      ['Canopy change within sensor', 'Canopy assigned by period (2011, 2018 and 2021 maps); heat × sensor and heat × period terms, so the canopy term uses only change at the same sensor', 'Table S4'],
      ['Shape of the canopy curve', 'Other knot positions, three and five knots, percentile-based knots and piecewise linear terms', 'Table S7'],
      ['Two-way fixed effects', 'Date-hour and sensor × year-month × hour fixed effects; the canopy terms are identified from different responses in the same hour', 'Tables S7, S12'],
      ['Time-matched canopy', 'Canopy map matched to each period', 'Tables S7, S12'],
      ['Apparent temperature', 'Extreme heat defined from apparent temperature above its hourly 90th percentile', 'Table S12'],
      ['Street clustering', 'Errors clustered by street (43 streets) and date', 'Table S12'],
      ['Location-level analysis', 'A heat effect per sensor from the matched model, then a regression on bare, café seats and building cover with equal, inverse-variance or volume weights; 10,000 permutations of the bare label', 'Table S12'],
      ['Specification curve', '4 cut-points × 3 canopy measures (footpath, 25 m, 50 m) × 2 canopy maps × 2 heat definitions × 2 control sets = 96 models', 'Figure S3'],
      ['Multiple testing', 'Benjamini–Hochberg q-values for subgroup tests', 'Table S8'],
      ['Measurement scale', 'The matched sample is stacked once per scale, with scale-specific strata and terms; errors clustered by sensor and date across copies; low canopy = the 35 sensors with the least canopy at each scale', 'Table S13'],
      ['Covered sites', 'Excluding stations, underpasses and bridges, then also named awnings, car parks, malls, markets and covered laneways; a frontage-share proxy; overhead cover from the point cloud', 'Table S12']]
table('Table S2', 'Additional checks.', S2, [3.6, 9.8, 2.6])
H('S2.3 Location types', 2)
para('For each sensor, counts from 2015–2019 were used, or from 2022–2026 for sensors with fewer than 5,000 earlier hours. '
     'The commute index is the mean weekday count at 08:00, 09:00, 17:00 and 18:00 divided by the mean weekday count at '
     '11:00–14:00. The weekend ratio is the mean weekend count divided by the mean weekday count over 10:00–18:00. Both were '
     'log-transformed and standardised, and k-means clustering with three groups was run with 50 random starts. Clusters '
     'were labelled by their centres: commuter (low weekend ratio; n = 19; medians 1.12 and 0.35), '
     'leisure (low commute index; n = 48; 0.77 and 0.99) and mixed (similar commute index to commuter, higher weekend ratio; n = 33; 1.14 and 1.06).')
H('S2.4 Shadow model and sun test', 2)
para('Solar position was calculated with the NOAA equations for the 15th of each month from November to March, at the middle '
     'of each hour (UTC+11). Building parts higher than 1 m cast the convex hull of the footprint and of the footprint moved '
     'away from the sun by height / tan(elevation). Tree crowns cast hulls for the crown base (0.4 × crown top, at least 2 m) '
     'and the crown top, and the crown itself counts as shade. The footpath area is the counted piece within 50 m of the '
     'sensor. For each sensor, month and hour, the model gives building shade, tree shade, any shade and tree-only shade '
     '(tree shade outside building shade). The mean within-sensor standard deviation of shade across hours was 0.16.')
para('The within-footpath model interacts heat with shade and adds heat × sensor, heat × hour and heat × month terms, '
     'with weather controls and the main strata. For the sun test, extreme-heat hours were split into thirds of direct '
     'radiation (cut-points 370 and 666 W/m²; mean cloud cover 66%, 44% and 29%). Each third was interacted with bare '
     'footpaths, with direct radiation and direct radiation × bare as controls.')
H('S2.5 Tree heights and overhead cover', 2)
para('Tree heights come from the City of Melbourne 2018 point cloud. Only the 41 of 215 tiles within 120 m of a sensor '
     'were processed. In each 1 m cell, the surface is the highest point. The ground is the lowest point in each 5 m cell, '
     'taken as the minimum over 25 m and smoothed. Crown top is the 95th percentile of height inside each 2021 canopy '
     'polygon. 62% of crowns had at least three measured cells (median 9.4 m; 10th–90th percentile 4.0–17.5 m); the rest '
     'were set to the median.')
para('Overhead cover was detected on the counted footpath within 25 m of the sensor. A 0.5 m cell counts as cover when its '
     'highest point is 2.4–7 m above the local ground, it is not green (2G − R − B ≤ 20), it lies outside the 2018 and 2021 '
     'canopy and it is more than 1 m from a building footprint. Local ground is the 10th percentile of surface height on the '
     'path and the road corridor within 15 m. The rules were checked against rendered top-down views and height maps at 26 '
     'sites, including low-canopy sites, sites with the most and least cover and sites where the counted side was unclear. '
     'At all 26 sites the sensor lay on the footpath piece assigned by the algorithm. Overhead structures were also checked in the field on 2–5 December 2026. Structures higher than 7 m are not '
     'counted, so two sensors under the Batman Avenue bridge (123 and 124) have no detected cover; both are in the '
     'transport-structure exclusion set. Mean cover share was 18.5% (median 13%).')
H('S2.6 Multilevel model', 2)
para('The multilevel negative binomial model was fitted with glmmTMB 1.1.8 to the 301,467 sensor-hours in matched strata '
     '(100 sensors, 1,124 days). The model includes heat × canopy spline (same four knots), heat × café seats, heat × building '
     'cover, weather, weekday and hour, with a random intercept and random heat slope for each sensor and random intercepts '
     'for year-month and day. All models converged with a positive-definite Hessian. The day intercepts are random effects, '
     'so the overall heat effect is smaller than in the fixed-effects model and is not comparable in level. Sensor '
     'characteristics that change how counts respond to heat could affect the canopy terms in either model. The comparison '
     'of interest is whether the two models give a similar canopy curve (Table S9).')
H('S2.7 Warming scenarios', 2)
para('The number of fewer counted passes per summer sums, over the temperature bands, the hours in each band times the band '
     'estimate times the summed usual hourly count of all sensors (65,504 passes). Warming adds 1, 1.5, 2 or 3 °C to every hour of the 17 complete summers from 2009/10 to 2025/26 and '
     'assumes that pedestrians respond to each band as they do now. Passes are not unique people, and the scenarios are '
     'illustrative (Table S15).')
H('S2.8 Adelaide models', 2)
para('The Adelaide models use segment × season × window fixed effects, controls for weekend, rain (> 0.2 mm), school '
     'holidays (27 September to 12 October 2025 and from 13 December 2025) and public holidays, and date-clustered errors. '
     'A hot day has a Bureau of Meteorology daily maximum of 30 °C or more (14 observation days). Session temperature is the '
     '09:00 reading for the morning window and the 15:00 reading otherwise. Lingering is the log of observed segment '
     'duration, reported as a time ratio. For the 5D check, each of the nine measures of Xia et al. (2026) was standardised '
     'and interacted with hot days.')
para('For the scale comparison (Table S13, Panel B), 20 m segments were placed along a straight centreline of each street (DIT road '
     'centrelines). The placement whose canopy in the DEW 2022 urban canopy map (0.5 m) best matched the observed segment '
     'canopy was kept (r = 0.81 for Hindley, 0.61 for Gouger, 0.58 for Hutt and 0.51 for Melbourne Street; 0.77 overall). '
     'A second placement anchored Gouger Street at the published coordinate of its first segment.')

# ------------------------------------------------------------------ S3 Melbourne results
H('S3 Additional Melbourne results', 1)
panels('Table S3', 'Change in hourly counts by temperature.', [
    ('Panel A. Temperature bands, relative to hours below 25 °C', T['S1'], [3.6, 2.6, 3.4, 2.6, 3.4]),
    ('Panel B. 2 °C bins, shaded and bare footpaths, relative to hours below 22 °C', T['S5'], [3.0, 2.6, 3.0, 3.0, 3.0])],
    'Matched model. Panel A: in extreme-heat hours, counts were 9.8% lower on weekdays and 17.8% lower at weekends; 5.4% lower in the morning, 14.6% at midday and 12.6% in the afternoon; and 9.3% lower at sensors with café seats within 50 m and 18.8% lower at other sensors (all p < 0.001; Benjamini–Hochberg q < 0.001). Panel B: % change on shaded (10% canopy or more) and bare footpaths; p tests the difference between them. Figure 5 of the main text plots Panel B.')
s4 = [r[:] for r in T['S3']]
s4[1][0] = 'Bare < 5% vs rest (23 bare sensors)'
s4[2][0] = 'Bare < 10% vs rest (35 bare sensors)'
s4[3][0] = 'Bare < 15% vs rest (44 bare sensors)'
s4[4][0] = 'Bare < 20% vs rest (55 bare sensors)'
s4[5][0] = 'Hinge at 10%: slope below the knot, per 10 points'
s4[6][0] = 'Hinge at 10%: slope above the knot, per 10 points'
s4[7][0] = 'Hot day: daytime total, 08–18'
s4[8][0] = 'Hot day: evening total, 19–22'
s4[9][0] = 'Hot day: whole day, 08–22'
s4[10][0] = 'Network total of all sensors, extreme-heat hours'
s4[11][0] = 'Placebo: the same hour tomorrow is extreme heat'
s4[12][0] = 'Placebo, controlling for today’s temperature band'
s4[13][0] = 'Canopy change within sensor, per 10 points (48 sensors)'
table('Table S4', 'Canopy thresholds, displacement, placebo and canopy change within sensors.', s4, [8.2, 2.4, 3.4, 2.0],
      'Threshold rows give the % difference in extreme heat between bare and other footpaths. Methods are in Table S2.')
s5 = drop_rows(T['S2'], ['Weekday', 'Weekends'])
s5[0] = ['Check', '2015–2019', '2022–2026', 'Change', 'p']
s5 = [[c.replace('Rain placebo: rain × 2022–26 (rain −6.6% → −19.3%)', 'Rain × 2022–2026 (rain: −6.6% to −19.3%)').replace('Baseline pooled model', 'Pooled model (main)').replace('+ degrees above 35 °C by period: slope change per °C', '+ degrees above 35 °C by period: change in slope per °C') for c in r] for r in s5]
s5.append(['ERA5 weather only', '−28.2%', '−36.8%', '−12.8', '0.008'])
s6 = [r[:] for r in T['S2a']]
s6[2][0] = 'Without the seven changed sensors'; s6[3][0] = 'Also without the five Pushbox sensors'; s6[4][0] = 'The seven changed sensors only'
s6[1][0] = 'All 25 common sensors (same model as Panel A, first row)'; s6[0][0] = 'Sensors'
panels('Table S5', 'Checks on the change over time at 35 °C or more.', [
    ('Panel A. Model checks', s5, [7.4, 2.3, 2.3, 2.0, 2.0]),
    ('Panel B. Sensors with documented equipment changes', s6, [7.2, 1.2, 2.8, 2.8, 2.0])],
    'Percentages compare hours of 35 °C or more with hours below 25 °C in each period. Change and p refer to the period interaction (log-points). 25 common sensors unless stated. In Panel B, the period interaction was −10.7 log-points with all 25 sensors and −11.4 log-points without the seven changed sensors (Section S2.1). Results by time of week are in Table 2 of the main text. The rows “Drop all of 2022” (25 sensors) and “All sensors active in each period” (100 sensors) are separate models whose estimates agree to one decimal place (−27.90% vs −27.88%; −35.34% vs −35.32%; −10.90 vs −10.89 log-points; p = 0.024 vs 0.020). ERA5 weather only: hourly temperature, rain, wind and humidity from the Open-Meteo archive with models = era5 (download_weather_era5.py), with thresholds recomputed. With ERA5 weather, the extreme-heat effect was −11.9% (main −11.7%), bare footpaths had 3.8% fewer pedestrians than shaded footpaths in extreme heat (p = 0.006; main 3.9%), and the 0–20% canopy difference was 7.8% (p = 0.001; main 8.2%).')

# landscape section for Table S6
new = doc.add_section(); new.orientation = WD_ORIENT.LANDSCAPE; new.page_width, new.page_height = Mm(279.4), Mm(215.9)
s7 = [r[:] for r in T['S2b']]
s7[0] = ['ID', 'Location', 'First record', 'Sensor-hours 2009–2014', 'Sensor-hours 2015–2019', 'Sensor-hours 2022–2026', 'Installed (metadata)', 'Device note (metadata)', 'Count shift at change']
table('Table S6', 'The 25 sensors counted in all three periods.', s7, [1.1, 5.0, 2.2, 2.4, 2.4, 2.4, 2.6, 4.0, 3.0],
      'First record is the first hourly count in the published files. Sensor-hours are the analysis sample in each period (November–March, 08:00–18:59, excluding public holidays); 2022–2026 covers January–March 2022, 22 November 2024 to 31 March 2025, November 2025 to March 2026 and 1–15 November 2026. The November 2026 hours are in the full dataset but in no model: they had no extreme-heat hours (maximum 28.0 °C), and no matched stratum contained more than one temperature band. Installation date and device note come from the City of Melbourne sensor-location metadata. Count shift is the change in daily counts at the sensor relative to the 18 sensors without a device note, 56 days after against 56 days before the change (95% CI). Over the same windows, the median absolute shift at the 18 reference sensors was 5–13%. Alfred Place (39) has records from August 2014; its 2019 metadata date is a device upgrade. Pushbox upgrades concern the communications box. Sensors were selected on data coverage only, not on heat effects or canopy.')
new = doc.add_section(); new.orientation = WD_ORIENT.PORTRAIT; new.page_width, new.page_height = Mm(215.9), Mm(279.4)

s8 = [r[:] for r in T['S16']]
s8[0] = ['Specification', '0%', '10%', '20%', '45%', '0→20% (log-points)', 'Nonlinear p']
s8[1][0] = 'RCS, knots 2.5/10/20/40 (main)'
s11 = [r[:] for r in T['S18']]
s11 = [[c.replace('A Matched strata (main)', 'Matched strata (main)').replace('B Two-way FE (date-hour; sensor × year-month × hour)', 'Two-way FE').replace('C B + 5D and building shade', 'Two-way FE + 5D and building shade').replace('D B with time-matched canopy (2011/2018/2021)', 'Two-way FE, time-matched canopy') for c in r] for r in s11]
s11[0] = ['Design', 'Sensor-hours', '0% → 20%', 'p', '20% → 45%', 'p', 'Nonlinear p']
panels('Table S7', 'Robustness of the canopy curve.', [
    ('Panel A. Alternative curve shapes: predicted % change in extreme-heat hours', s8, [3.6, 2.0, 2.0, 2.0, 2.0, 2.6, 1.8]),
    ('Panel B. Stricter designs: change in the heat effect between canopy levels (log-points, 95% CI)', s11, [3.2, 2.0, 3.0, 1.7, 3.0, 1.5, 1.6])],
    'Matched model with heat × café seats, heat × building cover and weather unless stated. Panel A: Wald χ² for the nonlinear terms of the main spline 19.0 (df 2); across the nonlinear specifications, the change from 20% to 45% canopy ranged from −0.7 to −2.7 log-points (p = 0.03–0.72). Panel B: four-knot spline; two-way FE = date-hour and sensor × year-month × hour fixed effects. The 0–20% difference is consistent across designs; above 20% the estimates are small and imprecise.')
s9 = [r[:] for r in T['S4']]
s9[0] = ['Hours', 'Bare', 'Shaded', 'Gap', 'p', 'q']
table('Table S8', 'Fewer pedestrians per 100 in a usual hour, on bare and shaded footpaths.', s9, [5.0, 2.0, 2.0, 2.0, 2.0, 2.0],
      'Bare = less than 10% canopy; shaded = 10% or more. q = Benjamini–Hochberg q-value. Rows by time refer to extreme-heat hours. See also Figure S1.')
s9m = [[c.replace('6.7 / 6.1', '6.75 / 6.08').replace('| 19%', '19%') for c in r] for r in T['S17']]
s9m = [[('18.8%' if c == '19%' else c) for c in r] for r in s9m]
table('Table S9', 'Multilevel negative binomial model compared with the fixed-effects model.', s9m, [6.4, 5.0, 4.6],
      'Methods are in Section S2.6. Heat effects are not comparable in level between the two models. Share explained = 1 − (6.08 / 6.75)².')
loc = [r for r in T['S12'] if r[0].startswith('Location type')]
loc = [[r[0].replace('Location type: ', '').replace('heat effect', 'Heat effect').replace('low-canopy', 'Low-canopy'), r[1], r[2]] for r in loc]
D5 = [['Measure', 'Bare (median, n = 35)', 'Shaded (median, n = 65)', 'Standardised difference'],
      ['Jobs per ha (200 m)', '467', '596', '−0.12'], ['Dwellings per ha (200 m)', '68', '59', '+0.07'],
      ['Land-use mix (200 m)', '0.56', '0.54', '−0.01'], ['Retail, food and leisure jobs per ha (200 m)', '89', '85', '−0.01'],
      ['Street segments within 200 m', '38', '36', '+0.01'], ['Footpath width, m (50 m)', '3.6', '4.1', '+0.17'],
      ['Height-to-width ratio (50 m)', '0.69', '0.63', '+0.08'], ['Distance to train station, m', '371', '285', '+0.42'],
      ['Distance to tram stop, m', '70', '81', '−0.32'], ['Building shade share', '0.57', '0.51', '+0.13']]
panels('Table S10', 'Built environment and location types.', [
    ('Panel A. 5D measures and usual pedestrian volume', T['S6'], [8.0, 3.0, 2.5, 2.5]),
    ('Panel B. Bare-footpath difference with all 5D and building-shade controls at different scales', T['S7'], [3.0, 4.3, 4.3, 4.3]),
    ('Panel C. Heat effect and low-canopy difference by location type', [['Comparison', 'Estimate', 'p']] + loc, [11.0, 2.8, 2.2]),
    ('Panel D. 5D profiles of bare and shaded footpaths', D5, [7.0, 3.0, 3.0, 3.0])],
    'Panel A: regression of log usual pedestrian volume on standardised 5D measures (n = 100, R² = 0.55, robust standard errors); VIF = variance inflation factor. Panel B: log-points, two-way fixed effects with heat × all nine 5D measures and building shade at each combination of scales. With eight single-scale measures (floor-area ratio, land-use entropy and businesses within 100 m, street segments within 200 m, distance to tram, distance to centre, mean building height and tall-building share) added one at a time to the matched model, the estimates were: density −3.7, diversity −3.9, destinations −4.0, design −4.0, distance to tram −3.9, distance to centre −4.4, mean building height −3.7 and tall-building share −3.7; with all together −4.1 (all p ≤ 0.010). Panel C: log-points, pooled matched model; location types are defined in Section S2.3. Panel D: standardised difference = difference in means divided by the pooled standard deviation (bare minus shaded).')
s16 = [r[:] for r in T['S9']]
s16 = [[c.replace('Gap, cloudy extreme-heat hours (points; bare 7.3 vs shaded 5.3)', 'Gap, cloudy extreme-heat hours (bare 7.3, shaded 5.3)').replace('Gap, partly sunny (14.2 vs 10.5)', 'Gap, partly sunny (bare 14.2, shaded 10.5)').replace('Gap, sunny (20.4 vs 16.3)', 'Gap, sunny (bare 20.4, shaded 16.3)') for c in r] for r in s16]
table('Table S11', 'Sun test and within-footpath shadow test.', s16, [10.6, 2.8, 2.6],
      'Gap rows: fewer pedestrians per 100 in a usual hour, bare minus shaded footpaths. Other rows in log-points; within-footpath rows per 10 points of footpath in shade. Methods are in Section S2.4. See also Figure S2.')
s17 = [r[:] for r in T['S8']]
s17 = [[c.replace('Two-step', 'Location level').replace('Specification curve: 96 models', 'Specification curve, 96 models').replace('median −3.9', 'Median −3.9').replace('all negative', 'All negative') for c in r] for r in s17]
cov = [r for r in T['S12'] if r[0].startswith('Cover:')]
s18 = [['Group or check', 'n', 'Extreme-heat effect', 'Difference (log-points)', 'p']]
s18 += [['Excluding stations, underpasses and bridges (27 bare)', '85', '–', cov[0][1], cov[0][2]],
        ['Also excluding named awnings, car parks, malls, markets and covered laneways (19 bare)', '71', '–', cov[1][1], cov[1][2]],
        ['Main model + heat × frontage share within 2 m of buildings', '100', '–', cov[2][1], cov[2][2]]]
for r in T['S14'][1:]:
    s18.append([r[0].replace('Group (canopy / overhead cover)', '').replace('≥ 10% / < 25% (reference)', 'Canopy ≥ 10%, cover < 25% (reference)').replace('≥ 10% / ≥ 25%', 'Canopy ≥ 10%, cover ≥ 25%').replace('< 10% / < 25%', 'Canopy < 10%, cover < 25%').replace('< 10% / ≥ 25%', 'Canopy < 10%, cover ≥ 25%'), r[1], r[2], r[3], r[4]])
panels('Table S12', 'Robustness of the bare-footpath difference and covered sites.', [
    ('Panel A. Designs, inference and specification curve', s17, [7.6, 2.6, 3.2, 2.6]),
    ('Panel B. Covered sites and overhead cover', s18, [7.6, 1.4, 2.6, 2.6, 1.8])],
    'Log-points; bare = less than 10% canopy. Panel A: “5D” in the design rows means the eight single-scale built-environment measures listed in the Table S10 note. Time-matched rows by period count the sensors that contribute to the estimate in that period. Location-level rows give permutation p-values. Median per-sensor heat effect by quartile of usual volume (shaded vs bare, log-points): quietest (10–190 passes per hour) −10.2 vs −18.6; second (197–446) −12.8 vs −15.1; third (448–833) −8.2 vs −12.5; busiest (842–2,822) −13.0 vs −11.4. Panel B: difference rows in the first block compare bare with other footpaths. Overhead cover is detected from the 2018 point cloud (Section S2.5). One sensor has no cover estimate, so the four groups sum to 99. 28 sensors had at least 25% cover, including 15 of the 34 low-canopy sensors with a cover estimate.')
panels('Table S13', 'Difference between canopy-measurement scales in Melbourne and Adelaide.', [
    ('Panel A. Melbourne', T['S12b'], [6.4, 2.6, 4.2, 2.8]),
    ('Panel B. Adelaide', T['S15'], [5.2, 2.4, 3.2, 2.4, 2.8])],
    'Log-points. Panel A: low canopy = the 35 sensors with the least canopy at each scale; stacked model (Table S2). Correlation of footpath canopy with the canopy share of all land within 50, 100 and 250 m: 0.65, 0.54 and 0.33. Linear slopes per standard deviation of canopy (log-points): footpath 0.97 (p = 0.14), 50 m 1.08 (p = 0.17), 100 m 0.37 (p = 0.68), 250 m 0.96 (p = 0.24). Of the 35 sensors with the least footpath canopy, 28, 25 and 18 were also among the 35 lowest within 50, 100 and 250 m; the 35 lowest at 50, 100 and 250 m had median footpath canopy of 2.5%, 3.6% and 8.7%. Panel B: low canopy = the 52 segments with the least canopy at each scale; stacked Poisson model with segment × season × window fixed effects and date-clustered errors. Segment placement is described in Section S2.8. With four streets, low-canopy sets at 100–250 m largely coincide with whole streets, so the scales cannot be separated. In the free fit, the 100 m and 250 m measures select the same 52 segments, so their estimates are identical.')

# ------------------------------------------------------------------ S4 Adelaide
H('S4 Additional Adelaide results', 1)
s21 = [r[:] for r in T['S13']]
s21[2][0] = 'Each of 14 hot days, one at a time (range)'
s21.insert(4, ['8 Jan 2026 (Hindley, max 43.3 °C; hottest day)', '−16.7', '0.054', '+8.9', '0.043'])
panels('Table S14', 'Adelaide models and leave-one-out checks.', [
    ('Panel A. Models', [r for r in T['S11'] if 'GVI' not in r[1]], [5.6, 5.2, 3.0, 2.2]),
    ('Panel B. Leave-one-out checks, % change in volume', s21, [5.4, 3.0, 2.8, 2.8, 2.0])],
    'Segment × season × window fixed effects with controls and date-clustered errors (Section S2.8). Panel A: volume is the % change in session count (Poisson); lingering is the % change in duration (time ratio − 1). In summer, shaded segments had on average 29.5 pedestrians per 20-minute session on other days and 42.1 on hot days; bare segments had 64.4 and 68.8. Median lingering was 18.4 s on other days and 15.6–15.7 s on hot days in both groups. Panel B: the low-canopy estimate stayed negative when any single hot day was dropped but lost significance without 7 January 2026 on Hindley Street; the canopy gradient was more stable.')

# ------------------------------------------------------------------ S5 warming
H('S5 Warming scenarios', 1)
s23 = [r[:3] for r in T['S10']]
s23[0] = ['Scenario', 'Hours 25–30 / 30–35 / ≥ 35 °C', 'Fewer counted passes']
table('Table S15', 'Uniform-warming scenarios.', s23, [3.4, 5.0, 4.2],
      'Per summer, 100 sensors, 08:00–18:59, November–March. Methods and assumptions are in Section S2.7. See also Figure S4.')

# ------------------------------------------------------------------ S6 figures
H('S6 Supplementary figures', 1)
figure('Figure S1', 'Fewer pedestrians per 100 in a usual hour on bare (< 10% canopy) and shaded footpaths, (a) by temperature band and (b) by time in extreme-heat hours. Values are in Table S8.', f'{FIGDIR}/FigS1_gap_by_temperature_and_time.png')
figure('Figure S2', 'Sun test: fewer pedestrians per 100 in a usual hour on bare and shaded footpaths, by thirds of direct solar radiation in extreme-heat hours. The difference between the sunny and cloudy gaps was not significant (p = 0.39; Table S11).', f'{FIGDIR}/FigS2_sun_test.png', 14)
figure('Figure S3', 'Specification curve: difference between bare and shaded footpaths in extreme heat in 96 models (log-points, 95% CI). Gold = p < 0.05; circle = main model. The lower panel shows the choices in each model.', f'{FIGDIR}/FigS3_specification_curve.png')
figure('Figure S4', 'Uniform-warming scenarios: fewer counted passes in hours of 25 °C or more per summer across 100 sensors. Values are in Table S15.', f'{FIGDIR}/FigS4_warming_scenarios.png')

# ------------------------------------------------------------------ S7 code
H('S7 Code and reproducibility', 1)
para('All Melbourne analyses run from open data with Python (pandas, geopandas, pyfixest, shapely, laspy and rasterio); the '
     'multilevel model uses R (glmmTMB). Exclusion flags per sensor are provided as a CSV file with the code. Adelaide observation data and the analysis '
     'code are available from the corresponding author on reasonable request.')
para('The main pipeline (download, data checks, canopy, footpath canopy, main '
     'results and canopy change within sensors) is run_melbourne.py. Supplementary results come from the following scripts: '
     'thresholds, displacement and placebo (Table S4), melbourne_checks.py; change over time and equipment checks '
     '(Tables S5 and S6), trend_checks.py, trend_device_check.py, device_jump_check.py and common_sensor_hours.py; canopy curve (Table S7), '
     'canopy_shape.py and curve_strict.py; 2 °C bins (Table S3), dose_response.py; multilevel model (Table S9), '
     'glmm_export.py and glmm_fit.R; 5D measures and location types (Table S10), fived_controls.py and fived_v2.py; shadow '
     'model, tree heights and sun test (Table S11), shadow_model.py, shade_within.py, tree_height.py, '
     'download_pointcloud_tiles.py and sun_test.py; robustness and covered sites (Table S12), rigor_checks.py, '
     'rigor_two_step.py, covered_sites_checks.py and awning_pointcloud.py; measurement scale (Table S13), scale_difference.py and '
     'adelaide_scale.py; specification curve (Figure S3), spec_curve.py; Adelaide models (Table S14), adelaide_heat.py; '
     'warming scenarios (Table S15), value_and_future.py; supplementary figures, supplement_figures.py.')

doc.core_properties.title = 'Supplementary Material'
doc.core_properties.comments = ''
import datetime
doc.core_properties.created = doc.core_properties.modified = datetime.datetime(2026, 12, 5)
doc.core_properties.author = ''
doc.core_properties.last_modified_by = ''
doc.save(OUT)

# terminology pass: low-canopy (< 10%) and higher-canopy (>= 10%) footpaths; named control sets
import re, html, zipfile, shutil
TERMS = [(r'\b([Bb])are–shaded\b', lambda m: ('L' if m.group(1) == 'B' else 'l') + 'ow-canopy'),
         (r'\bbare and shaded\b', 'low-canopy and higher-canopy'), (r'\bBare and shaded\b', 'Low-canopy and higher-canopy'),
         (r'\b([Bb])are vs shaded\b', lambda m: ('L' if m.group(1) == 'B' else 'l') + 'ow-canopy vs higher-canopy'),
         (r'\bshaded vs bare\b', 'higher-canopy vs low-canopy'), (r'\(bare minus shaded\)', '(low-canopy minus higher-canopy)'),
         (r'\bshaded (footpaths?|segments?|sensors?|ones)\b', r'higher-canopy \1'), (r'\bShaded (footpaths?|segments?|sensors?)\b', r'Higher-canopy \1'),
         (r'\bbare (footpaths?|segments?|sensors?|label)\b', r'low-canopy \1'), (r'\bBare (footpaths?|segments?|sensors?)\b', r'Low-canopy \1'),
         (r'\bBare-footpath\b', 'Low-canopy'), (r'× bare\b', '× low-canopy'), (r'\bon bare\b', 'on low-canopy'),
         (r'regression on bare,', 'regression on low canopy,'), (r'compare bare with', 'compare low-canopy footpaths with'),
         (r'bare = less than 10% canopy', 'low-canopy = less than 10% canopy'),
         (r'Two-way FE \+ 5D and building shade', 'Two-way FE + single-scale controls'),
         (r'with all 5D and building-shade controls at different scales', 'with the multi-scale control set'),
         (r'“5D” in the design rows means the eight', '“single-scale controls” means the eight'),
         (r'Bare-versus-rest contrasts at', 'Contrasts of low-canopy footpaths with the rest at'),
         (r'\bBare < (\d+)% vs rest', r'Below \1% vs rest'), (r'\bbare and other\b', 'low-canopy and other'),
         (r'Bare = less than 10% canopy; shaded = 10% or more', 'Low canopy = less than 10% canopy; higher canopy = 10% or more'),
         (r'\(bare ([\d.]+), shaded ([\d.]+)\)', r'(low-canopy \1, higher-canopy \2)'), (r'\bbare minus\b', 'low-canopy minus'),
         (r'\bbare-footpath difference', 'low-canopy difference'), (r'\((\d+) bare\)', r'(\1 low-canopy)'), (r'\(shaded\)', '(higher canopy)'),
         (r'\bshaded and low-canopy', 'higher-canopy and low-canopy'), (r'\bshaded \(', 'higher-canopy ('),
         (r'\bBare\b', 'Low canopy'), (r'\bShaded\b', 'Higher canopy'), (r'\bbare\b', 'low-canopy'), (r'\bshaded\b(?! by)', 'higher-canopy'), (r'regression on low-canopy,', 'regression on a low-canopy indicator,')]
def _fix(t):
    t = html.unescape(t)
    for a, b in TERMS:
        t = re.sub(a, b, t)
    return html.escape(t, quote=False)
tmp = OUT + '.tmp'
with zipfile.ZipFile(OUT) as zin, zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zout:
    for it in zin.infolist():
        data = zin.read(it.filename)
        if it.filename == 'word/document.xml':
            x = data.decode('utf-8')
            x = re.sub(r'(<w:t(?: [^>]*)?>)([^<]*)(</w:t>)', lambda m: m.group(1) + _fix(m.group(2)) + m.group(3), x)
            data = x.encode('utf-8')
        zout.writestr(it, data)
shutil.move(tmp, OUT)
print('saved', OUT)
