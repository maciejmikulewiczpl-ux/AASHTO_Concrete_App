"""Plain .xlsx batch workbook (no macros, no Excel automation): template, read, run, write Results.

Layout and column meaning come from batch/columns.py, the same spec the TSV route (sheet_io) uses, so
the engine sees identical rows either way. The app calls run_workbook() from its "Run Excel batch"
button; the workbook must be closed in Excel because the Results sheet is written into it.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import zipfile
from typing import NamedTuple

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.packaging.manifest import Manifest
from openpyxl.packaging.relationship import get_dependents, get_rels_path
from openpyxl.packaging.workbook import WorkbookPackage
from openpyxl.reader.excel import _find_workbook_part
from openpyxl.xml.functions import fromstring
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

import csi_import
from batch import columns as C
from batch.form import BARS, from_engine
from batch import runner
from batch.runner import run_rows
from batch.sheet_io import INPUT_UNITS, parse_settings

COMBOS = ("kip|in", "kip|ft", "lbf|in", "lbf|ft")
SHEET_RI, SHEET_CIRC = "Rect & I", "Circular"
SHEET_MAP, SHEET_FORCES = "Frame Map", "CSI Forces Strength"
SHEET_FORCES_EXT, SHEET_FORCES_SVC = "CSI Forces Extreme", "CSI Forces Service"
# Older strength-sheet names (renamed on the next run): single sheet before 2026-12-10, then strength + extreme
LEGACY_FORCES = ("CSI Forces", "CSI Forces Strength-Extreme")
FORCES_SHEETS = ((SHEET_FORCES, runner.STRENGTH), (SHEET_FORCES_EXT, runner.EXTREME),
                 (SHEET_FORCES_SVC, runner.SERVICE))
FORCES_FIRST_ROW = 3      # row 1 = paste note; the CSI table (header + units + data) goes from row 3
# Frame Map: (header, note shown in the units row, width); "Rows checked" is written by the run. Read by
# header; older maps get missing columns on the next run.
LEGACY_MAP_LIMIT = "D/C limit flexure"
MAP_LIMITS = {runner.STRENGTH: "D/C limit flexure (Strength)",
              runner.EXTREME: "D/C limit flexure (Extreme)"}
MAP_COLUMNS = (("Frame", "CSI frame label (Strength)", 14), ("Section ID", "from 'Circular'", 16),
               ("Bent", "optional label", 22), ("Rows checked", "written by the run", 16),
               ("Frame (Extreme)", "blank = Frame", 16), ("Frame (Service)", "blank = Frame", 16),
               *((head, "blank = 1.00 (e.g. 0.86 or 86%)", 30) for head in MAP_LIMITS.values()))
MAP_FRAME_COLS = (("Frame", runner.STRENGTH), ("Frame (Extreme)", runner.EXTREME),
                  ("Frame (Service)", runner.SERVICE))
# Results-sheet columns (sources into C.RESULT_COLUMNS, in display order); the TSV route keeps them all.
# "meta.*" columns exist only on the .xlsx Results sheet (CSI frame / end / case of a circular row).
XLSX_RESULT_SOURCES = (
    "calc.section_id", "meta.bent", "meta.frame", "meta.location", "meta.case", "meta.limit_state",
    "calc.input_row", "calc.status", "calc.message",
    "calc.Pu", "calc.Mu", "calc.phi_Pu", "calc.Mn_Pu", "row.Mr", "calc.dc_M", "meta.dc_limit_flex",
    "calc.Vu", "calc.Vc", "calc.Vs", "calc.Vr", "calc.dc_V",
    "calc.dv_method", "res.shear.dv", "res.flexure.dv_geometric",
    "calc.dv_moment", "res.flexure.dv_resultants",
    "calc.Tu", "calc.Tr", "calc.dc_T",
    "calc.long_dc", "meta.long_mode",
    "calc.Ps", "calc.Ms", "row.crackApplies", "row.crackFss", "row.crackFssUsed", "row.crackFssOver",
    "row.crackS", "row.crackSlim",
    "calc.dc_crack", "row.crackStatus",
    "mphi.service.Ieff", "calc.mphi_Ieff_Ig_service", "mphi_u.service.Ieff", "calc.mphi_Ieff_Ig_Mu",
)
_META_HEADERS = {"meta.bent": "Bent", "meta.frame": "Frame", "meta.location": "Location",
                 "meta.case": "Load case", "meta.limit_state": "Limit state",
                 "meta.dc_limit_flex": "D/C limit flexure", "meta.long_mode": "Check mode"}
LONG_STEEL = "Longitudinal steel"
_META_COLS = {"meta.dc_limit_flex": ("dimensionless", "Flexure"), "meta.long_mode": ("text", LONG_STEEL)}
_XLSX_HEADERS = {"calc.Tr": "Tr", "row.crackS": "s bars", "row.crackSlim": "s,max (crack)",
                 "calc.dc_crack": "D/C crack"}  # the TSV route keeps the full header
RI_LIMIT_STATE = "Strength + Service"  # 'Rect & I' rows carry Pu..Tu and Ps, Ms together
_RC_INDEX = {c.source: i for i, c in enumerate(C.RESULT_COLUMNS)}
XLSX_RESULT_IDX = [_RC_INDEX.get(s) for s in XLSX_RESULT_SOURCES]
XLSX_RESULT_COLUMNS = [
    C.RCol(_META_HEADERS[s], s, *_META_COLS.get(s, ("text", "Row"))) if i is None
    else C.RESULT_COLUMNS[i]._replace(header="D/C longitudinal steel", group=LONG_STEEL) if s == "calc.long_dc"
    else C.RESULT_COLUMNS[i]._replace(group="Effective stiffness") if "mphi" in s
    else C.RESULT_COLUMNS[i]._replace(header=_XLSX_HEADERS.get(s, C.RESULT_COLUMNS[i].header))
    for s, i in zip(XLSX_RESULT_SOURCES, XLSX_RESULT_IDX)]
N_DATA_ROWS = 1000
UNIT_KINDS = tuple(C.UNIT_LABELS)
GREY, GREY_TEXT, HEADER_FILL, GROUP_TEXT = "D9D9D9", "808080", "1F4E78", "1F3F7F"
STATUS_FILL = {"OK": "C6EFCE", "NG": "FFC7CE", "ERROR": "FFEB9C"}
# Look: dark header row, pastel group bands, grey units row, light grid, pale-yellow editable cells.
HEADER_TEXT, UNITS_FILL, UNITS_TEXT, NOTE_TEXT = "FFFFFF", "F2F2F2", "595959", "595959"
INPUT_FILL, GRID, DC_BAD_FILL, DC_BAD_TEXT = "FFF9E5", "D0D7E5", "FFC7CE", "9C0006"
GROUP_FILLS = ("DDEBF7", "E2EFDA", "FFF2CC", "FCE4D6", "EDE7F6", "DEEAF1", "EDEDED")
TAB_COLORS = {"Instructions": "1F4E78", SHEET_RI: "2E75B6", SHEET_CIRC: "2E75B6",
              SHEET_MAP: "7030A0", SHEET_FORCES: "7030A0", SHEET_FORCES_EXT: "7030A0", SHEET_FORCES_SVC: "7030A0",
              "Settings": "BF8F00", "Results": "548235"}
_SIDE = Side(style="thin", color=GRID)
BOX = Border(left=_SIDE, right=_SIDE, top=_SIDE, bottom=_SIDE)
MPHI_NOTE = ("Moment-curvature values (SGS preset, AdSec-style secant EI) are pending verification - "
             "see OPEN_VERIFICATION_ITEMS.md MP1-MP3.")
INSTRUCTIONS = [
    "AASHTO concrete section batch",
    "",
    "1. Settings sheet: every input is in kip, in, ksi (CSI Forces sheets: the paste's own units row). The Results",
    "   force / length units there change only how the Results are shown (e.g. ft for moments in kip-ft).",
    "   Other AASHTO factors keep the app defaults unless you change them there.",
    "2. 'Rect & I' sheet: rectangular / I sections (pick the type in the Section type dropdown; greyed cells do",
    "   not apply to that type). One row per load case. Rows with the same Section ID are load cases of one",
    "   section; geometry and bars are read from that section's first row, later rows need only the ID and demands.",
    "   Each row is checked for strength (Pu, Mu, Vu, Tu) and service (Ps, Ms) together (no Extreme Event rows).",
    "3. Circular sections (five sheets):",
    "   - 'Circular': one row per section definition (Section ID, geometry, bars, hoops) - no demands.",
    "     Section status flags total steel <= 1% or > 4% and insufficient clear spacing by ring. Advisory only.",
    "     The grey columns at its right end are calculated, not inputs: ρ ring 1 / ring 2 / total = As / Ag, and",
    "     s clear ring 1 / ring 2 = clear spacing between adjacent bars / bundles (red below the minimum).",
    "   - 'CSI Forces Strength': paste the CSiBridge 'Element Forces - Frames' table of the Strength",
    "     combinations as copied (header and units rows included) from cell A3. These rows get the flexure,",
    "     shear and torsion checks: Pu = P, Mu = hypot(M2, M3), Vu = hypot(V2, V3), Tu = |T|.",
    "   - 'CSI Forces Extreme': the same table for the Extreme Event combinations. Same checks as Strength",
    "     with the Settings 'Extreme Event' group: φf, φc, φv (default 1.0) and expected steel yield fye for",
    "     flexure (default TRUE; fye from fy: 60 -> 68 ksi, 80 -> 86 ksi, else 68/60·fy).",
    "   - 'CSI Forces Service': the same table for the Service combinations. These rows get the crack control",
    "     (service steel stress fss and bar spacing) check and Ieff at Ms: Ps = P (tension +), Ms = hypot(M2, M3).",
    "     Units are read from each table's units row.",
    "   - 'Frame Map': one row per CSI frame -> Section ID (and an optional Bent label); used by all three sheets.",
    "     'Frame' is the frame label on the Strength sheet; 'Frame (Extreme)' / 'Frame (Service)' give the label on",
    "     those sheets when they come from other models (blank = same as 'Frame'). Set 'D/C limit flexure (Strength)'",
    "     and 'D/C limit flexure (Extreme)' independently (e.g. 0.86 or 86%; each blank defaults to 1.00).",
    "     Older shared limits are copied to both columns. The calculated D/C is unchanged; above its limit the",
    "     row is NG. DC Summary and the flexure chart use each limit state’s own limit. Service is unaffected.",
    "   Each mapped frame is checked at both ends (lowest and highest station) for every load case in each paste.",
    "   Max/Min envelope cases are checked twice (P min and P max, each with the largest |M2|, |M3|, |V2|, |V3|,",
    "   |T| of the envelope - conservative). Results column 'Limit state' tells the two kinds of row apart.",
    "4. Save and CLOSE the workbook, then in the app press 'Run Excel batch' and pick this file.",
    "5. The app writes the Results sheet into this workbook (one row per check; 'Input row' names the sheet",
    "   and row; ERROR rows carry the reason in Message), fills 'Rows checked' on the Frame Map, lists unmapped",
    "   frames and other notes below the results, writes 'DC Summary' (per bent: Strength and Extreme",
    "   flexure, shear, torsion and column longitudinal steel separately, plus Service crack control).",
    "   Each block shows the worst",
    "   D/C relative to its limit, the limit, case and Results link. Red bars exceed the dashed limits.",
    "   Governing check identifies the largest D/C divided by its applicable limit (1.00 = fully utilized),",
    "   also shown in the overall chart. The app saves",
    "   <workbook name>.biaxial.json in the biaxial desktop app (.aashto.json in the legacy runner).",
    "   Transverse bundle: blank or 1 = single; 2 = two touching hoops or stirrups, not spirals.",
    "   Enter legs per stirrup and spacing between pair centres. Verify detailing separately.",
    "",
    "Notes",
    "- Flexure: Mr = φ·Mn at the row's axial load Pu (from the P-M interaction curve, as the app's demand",
    "  table shows); D/C flexure = |Mu| / Mr. Mn at Pu = Mr / φ. Pu: compression negative. D/C shear = |Vu| / Vr,",
    "  D/C torsion = |Tu| / Tr when torsion must be considered; blank below or at threshold, inf at zero resistance.",
    "- Shear capacity for D/C selects the same method for shear status, hoop allocation, torsion resistance",
    "  and longitudinal steel. Simplified uses 45 degrees; check eligibility per 5.7.3.4.1. Change method with Full.",
    "- Circular columns: longitudinal steel D/C includes flexure, axial load and shear (5.7.3.5-1), plus",
    "  torsion when required (5.7.3.6.3-1). Net compression displays as zero. Limit = 1.00, not the flexure limit.",
    "  Settings > Enforce longitudinal steel (Strength / Extreme): TRUE by default. FALSE keeps ratios and",
    "  exceedance highlighting but excludes that check from NG, Max utilization and Governing check.",
    "- Crack control (Art. 5.6.7): D/C crack = bar spacing s / s,max at the row's Ps, Ms. 'Crack check applies'",
    "  is FALSE (D/C crack, s,max blank) when the tension under Ps, Ms is at most 0.8·fr (every mode). 'fss calc.'",
    "  = steel stress from the cracked section under Ps, Ms; 'fss for s,max' depends on Settings 'Crack-control",
    "  mode': actual (default) = the calculated fss; capped = the calculated fss, not more than 0.6·fy;",
    "  simplified = 0.6·fy. In these modes fss > 0.6·fy is a warning only. All modes require s <= s,max.",
    "  strict = use the larger of fss / (0.6·fy) and s / s,max using actual fss. Crack status identifies",
    "  the governing ratio (Stress or Spacing), even when both checks pass.",
    "Analysis Type: Full checks all rows and saves the governing CSI cases for each Frame Map row.",
    "  Governing Cases Only rechecks the last Full flexure, shear, torsion, longitudinal and crack maxima by state.",
    "  Rect & I rows always run. Other settings (including Ieff) apply to the analyzed rows only.",
    "  Results and project are replaced per run. Changed CSI forces or mapping require Full.",
    "  For iteration only: reinforcement or settings can change which cases govern. Verify with Full.",
    "- " + MPHI_NOTE,
]


class WorkbookLocked(RuntimeError):
    pass


def sheet_columns(sheet: str) -> list:
    """Input columns shown on one input sheet (Circular: section type is implied and the demands come
    from the CSI Forces sheet, so neither is shown)."""
    if sheet == SHEET_CIRC:
        # Cover is shared with rect / I; on this sheet it belongs to the circular geometry band.
        return [c._replace(group="Circular") if c.key == "cover" else c for c in C.INPUT_COLUMNS
                if "CIRCULAR" in c.applies and c.key != "sectionType" and c.key not in C.DEMAND_KEYS]
    return [c._replace(choices=("RECTANGULAR", "T-SECTION")) if c.key == "sectionType" else c
            for c in C.INPUT_COLUMNS if c.applies & C.RI]


# Calculated (formula) columns at the right end of the Circular sheet; ignored when the sheet is read.
CIRC_RHO = ("ρ ring 1", "ρ ring 2", "ρ total")
CIRC_RHO_GROUP = "Steel ratio As / Ag (calculated)"
CIRC_SCLEAR = ("s clear ring 1", "s clear ring 2")
CIRC_SCLEAR_GROUP = "Clear spacing between bars / bundles (calculated)"
CIRC_CALC = CIRC_RHO + CIRC_SCLEAR
CIRC_STATUS = "Section status"
_CALC_INPUTS = ("D", "Cover", "Ring 1 bar", "Ring 1 count", "Ring 1 bundle", "Ring 2", "Ring 2 bar",
                "Ring 2 count", "Ring 2 bundle", "Ring 2 diameter", "Stirrup / hoop bar", "Spacing s")
_OPTIONAL_INPUTS = ("Ring 1 bundle orientation", "Ring 2 bundle orientation")  # blank / absent = tangential


def _ag_ref(wb) -> str:
    """Excel expression for the aggregate size ag (Settings value; blank = the 0.75 in default)."""
    if wb is not None and "Settings" in wb.sheetnames:
        ws = wb["Settings"]
        label = next(c.header for c in C.SETTINGS_ROWS if c.key == "ag")
        for r in range(C.SETTINGS_FIRST_ROW, ws.max_row + 1):
            if ws.cell(r, 1).value == label:
                return f"IF(Settings!$B${r}=\"\",0.75,Settings!$B${r})"
    return "0.75"


def _calc_block(ws, first, group, heads, tips, unit, fmt, width, formulas_for_row) -> None:
    hr, fr = C.INPUT_HEADER_ROW, C.INPUT_FIRST_DATA_ROW
    n = len(heads)
    for k in range(n):
        c = ws.cell(hr - 1, first + k)
        c.fill = _fill(GROUP_FILLS[-1])
        c.border = BOX
    band = ws.cell(hr - 1, first, group)
    band.font = Font(bold=True, color=GROUP_TEXT)
    band.alignment = Alignment(horizontal="center", vertical="center")
    if n > 1:
        ws.merge_cells(start_row=hr - 1, start_column=first, end_row=hr - 1, end_column=first + n - 1)
    for k, (head, tip) in enumerate(zip(heads, tips)):
        h = ws.cell(hr, first + k, head)
        _header_cell(h)
        h.comment = Comment(tip, "AASHTO app")
        _units_cell(ws.cell(hr + 1, first + k, unit))
        ws.column_dimensions[get_column_letter(first + k)].width = width
    for r in range(fr, fr + N_DATA_ROWS):
        for k, f in enumerate(formulas_for_row(r)):
            cell = ws.cell(r, first + k, f)
            cell.number_format = fmt
            cell.fill = _fill(UNITS_FILL)
            cell.font = Font(color=NOTE_TEXT, bold=heads[k] == CIRC_RHO[2])
            cell.border = BOX


def _insert_status_column(ws, headers) -> None:
    # openpyxl inserts cells but does not move merged bands, widths or formatting rules.
    fr = C.INPUT_FIRST_DATA_ROW
    for h in CIRC_SCLEAR:
        if h in headers:
            col = get_column_letter(headers[h])
            rng = f"{col}{fr}:{col}{fr + N_DATA_ROWS - 1}"
            if any(str(cf.sqref) == rng for cf in ws.conditional_formatting):
                del ws.conditional_formatting[rng]
    bands = [b for b in ws.merged_cells.ranges if b.min_col >= 2 and b.max_row < C.INPUT_HEADER_ROW]
    for b in bands:
        ws.unmerge_cells(str(b))
    for n in range(ws.max_column, 1, -1):
        old, new = get_column_letter(n), get_column_letter(n + 1)
        if old in ws.column_dimensions:
            dim = ws.column_dimensions.pop(old)
            dim.index, dim.min, dim.max = new, n + 1, n + 1
            ws.column_dimensions[new] = dim
    ws.insert_cols(2)
    for b in bands:
        b.shift(col_shift=1)
        ws.merge_cells(str(b))
    headers.update({h: n + 1 for h, n in headers.items() if n >= 2})
    ws.sheet_view.selection = ws.sheet_view.selection[:1]
    ws.freeze_panes = ws.cell(fr, 3)


def _spacing_failure(ref, ring):
    _, nb, bar, _, _ = ring
    db = f"LOOKUP({bar},CircBarSizes,CircBarDiams)"
    return f"AND(ISNUMBER({ref}),{ref}<MAX(1.5*{db}*SQRT({nb}),1.5*CircAggSize,1.5))"


def _add_circ_calc(ws, ag: str = "0.75") -> bool:
    """Append the calculated blocks a Circular sheet lacks (older workbooks get them on the next run):
    ρ = As / Ag per ring and in total (ring As = count x bundle x bar area), and the clear spacing between
    adjacent bars / bundles of each ring, mirroring circ_engine.circ_layout: s = 2·r·sin(π/n) − w, with
    ring 1 r = D/2 − cover − d_hoop − db/2 − (bundle centroid offset), ring 2 r = Ring 2 diameter / 2, and
    the bundle width w and offset from the bundle orientation (_bundle_width / _bundle_centroid_offset).
    s clear is shaded red below max(1.5·d_eq, 1.5·ag, 1.5 in) (d_eq = db·√bundle), the engine's rule.
    Ring 2 counts only when 'Ring 2' is TRUE; blank bundle = 1, blank ring 2 bar = #8 (the input defaults)."""
    hr, fr = C.INPUT_HEADER_ROW, C.INPUT_FIRST_DATA_ROW
    headers = {_text(ws.cell(hr, c).value).strip(): c for c in range(1, ws.max_column + 1)
               if ws.cell(hr, c).value not in (None, "")}
    if any(h not in headers for h in _CALC_INPUTS):
        return False
    insert = CIRC_STATUS not in headers
    if insert:
        _insert_status_column(ws, headers)
    L = {h: get_column_letter(headers[h]) for h in _CALC_INPUTS + _OPTIONAL_INPUTS if h in headers}
    sizes = sorted(BARS)
    keys = "{" + ",".join(map(str, sizes)) + "}"
    areas = "{" + ",".join(f"{BARS[n]['a']:g}" for n in sizes) + "}"
    diams = "{" + ",".join(f"{BARS[n]['d']:g}" for n in sizes) + "}"

    def num(cell, default):
        return f'IF({cell}="",{default},VALUE({cell}&""))'

    def cells(r):
        return {h: f"{L[h]}{r}" for h in L}

    def ring(g, k):
        """Excel expressions (n, nb, bar, db, on) for ring k = 1 / 2; `on` = ring counted."""
        bar = num(g[f"Ring {k} bar"], 8 if k == 2 else '""')
        on = "TRUE" if k == 1 else f'UPPER({g["Ring 2"]}&"")="TRUE"'
        return g[f"Ring {k} count"], num(g[f"Ring {k} bundle"], 1), bar, f"LOOKUP({bar},{keys},{diams})", on

    def radial(g, k, nb):
        o = g.get(f"Ring {k} bundle orientation")
        return f'AND({nb}>1,LOWER({o}&"")="radial")' if o else "FALSE"

    added = False
    if insert or CIRC_RHO[0] not in headers:
        first = headers.get(CIRC_RHO[0], max(headers.values()) + 1)

        def rho_row(r):
            g = cells(r)
            ag_ = f"(PI()*{g['D']}^2/4)"
            out = []
            for k in (1, 2):
                n, nb, bar, _, on = ring(g, k)
                out.append(f'=IFERROR(IF(OR({g["D"]}="",NOT({on}),{n}="",{n}=0),"",'
                           f'{n}*{nb}*LOOKUP({bar},{keys},{areas})/{ag_}),"")')
            a, b = get_column_letter(first), get_column_letter(first + 1)
            out.append(f'=IF(AND({a}{r}="",{b}{r}=""),"",N({a}{r})+N({b}{r}))')
            return out
        _calc_block(ws, first, CIRC_RHO_GROUP, CIRC_RHO,
                    ("Calculated: Ring 1 count x bundle x bar area / (π·D²/4). Not an input.",
                     "Calculated: Ring 2 count x bundle x bar area / (π·D²/4), only when 'Ring 2' is TRUE. "
                     "Not an input.", "Calculated: ρ ring 1 + ρ ring 2. Not an input."),
                    "%", "0.00%", 11, rho_row)
        headers.update({h: first + k for k, h in enumerate(CIRC_RHO)})
        added = True
    if insert or CIRC_SCLEAR[0] not in headers:
        first = headers.get(CIRC_SCLEAR[0], max(headers.values()) + 1)

        def parts(g, k):
            n, nb, bar, db, on = ring(g, k)
            rad = radial(g, k, nb)
            w = f"IF(AND({rad},{nb}=2),{db},IF({nb}<=1,{db},2*{db}))"
            if k == 1:
                h, sp = g["Stirrup / hoop bar"], g["Spacing s"]
                dtr = (f'IF(OR({h}="",VALUE({h}&"")=0,N({sp})<=0),0,'
                       f'LOOKUP(VALUE({h}&""),{keys},{diams}))')
                off = f"IF({rad},IF({nb}=2,{db}/2,IF({nb}=3,{db}/SQRT(3),0)),IF({nb}=3,{db}*SQRT(3)/6,0))"
                r_ = f'({g["D"]}/2-{g["Cover"]}-{dtr}-{db}/2-{off})'
                blank = f'OR({g["D"]}="",{n}="",{n}<=1)'
            else:
                r_ = f'({g["Ring 2 diameter"]}/2)'
                blank = f'OR(NOT({on}),{n}="",{n}<=1,N({g["Ring 2 diameter"]})<=0)'
            return n, nb, db, w, r_, blank

        def s_row(r):
            g = cells(r)
            out = []
            for k in (1, 2):
                n, nb, db, w, r_, blank = parts(g, k)
                out.append(f'=IFERROR(IF({blank},"",2*{r_}*SIN(PI()/{n})-{w}),"")')
            return out
        _calc_block(ws, first, CIRC_SCLEAR_GROUP, CIRC_SCLEAR,
                    tuple(f"Calculated: chord clear distance between adjacent bars / bundles of ring {k}, "
                          "2·r·sin(π/n) − bundle width (bundle orientation as entered; blank = tangential). "
                          "Red when below max(1.5·d_eq, 1.5·ag, 1.5 in), d_eq = db·√(bars per bundle) "
                          "(Art. 5.10.3.1.5: a bundle counts as one bar of the equivalent area). Not an input."
                          for k in (1, 2)), "in", "0.00", 12, s_row)
        headers.update({h: first + k for k, h in enumerate(CIRC_SCLEAR)})
        added = True
    _sclear_format(ws, [headers[h] for h in CIRC_SCLEAR], ring(cells(fr), 1), ring(cells(fr), 2), ag,
                   keys, diams)
    if insert:
        def status_row(r):
            g = cells(r)
            rho = f"{get_column_letter(headers[CIRC_RHO[2]])}{r}"
            flags = [f'IF({rho}<=1%,"Steel <=1% ",IF({rho}>4%,"Steel >4% ",""))']
            for k, h in enumerate(CIRC_SCLEAR, 1):
                ref = f"{get_column_letter(headers[h])}{r}"
                data = ring(g, k)
                flags.append(f'IF(NOT({data[4]}),"",IF(NOT(ISNUMBER({ref})),"Check ring {k} ",'
                             f'IF({_spacing_failure(ref, data)},"Spacing R{k} ","")))')
            text = "&".join(flags)
            return [f'=IF(A{r}="","",IFERROR(IF(NOT(ISNUMBER({rho})),"Check inputs",'
                    f'IF({text}="","OK",TRIM({text}))),"Check inputs"))']

        _calc_block(ws, 2, "Calculated", (CIRC_STATUS,),
                    ("Advisory: total steel <= 1% or > 4%; spacing below the minimum in ring R1 / R2.",),
                    "", "General", 42, status_row)
        ws.conditional_formatting.add(f"B{fr}:B{fr + N_DATA_ROWS - 1}", FormulaRule(
            formula=[f'AND(B{fr}<>"",B{fr}<>"OK")'], fill=PatternFill(bgColor=DC_BAD_FILL),
            font=Font(bold=True, color=DC_BAD_TEXT)))
    return added


def _sclear_format(ws, cols, ring1, ring2, ag, keys, diams) -> None:
    """(Re)create the red 'below minimum' rule on the s clear columns. Excel rejects array constants
    and other-sheet references inside conditional-format formulas (the workbook opens as corrupt), so
    the bar table and ag go through defined names. Replaces any earlier rule on these columns (workbooks
    written 2026-12-09 carried the rejected form)."""
    from openpyxl.formatting.formatting import ConditionalFormattingList
    wb = ws.parent
    _name(wb, "CircBarSizes", keys)
    _name(wb, "CircBarDiams", diams)
    _name(wb, "CircAggSize", ag)
    fr, lr = C.INPUT_FIRST_DATA_ROW, C.INPUT_FIRST_DATA_ROW + N_DATA_ROWS - 1
    ranges = {f"{get_column_letter(c)}{fr}:{get_column_letter(c)}{lr}" for c in cols}
    old = ws.conditional_formatting
    ws.conditional_formatting = ConditionalFormattingList()
    for cf in old:
        if str(cf.sqref) not in ranges:
            for rule in cf.rules:
                ws.conditional_formatting.add(str(cf.sqref), rule)
    for c, data in zip(cols, (ring1, ring2)):
        col = get_column_letter(c)
        rule = _spacing_failure(f"{col}{fr}", data)
        ws.conditional_formatting.add(f"{col}{fr}:{col}{lr}", FormulaRule(
            formula=[rule], fill=PatternFill(bgColor=DC_BAD_FILL), font=Font(bold=True, color=DC_BAD_TEXT)))


def _unit_formula(kind: str) -> str:
    """Units-row text of an INPUT cell: fixed kip / in / ksi (the Settings units apply to Results only)."""
    if kind.startswith("fixed:"):
        return kind[6:]
    if kind not in UNIT_KINDS:
        return ""
    return C.unit_label(kind, INPUT_UNITS)


def _default_text(col) -> str:
    d = col.default
    if isinstance(d, bool):
        return "TRUE" if d else "FALSE"
    return "" if d is None else str(d)


def _name(wb, name: str, ref: str) -> None:
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


LISTS_FIRST_COL = 7  # '_Lists' columns A-E hold the unit table; dropdown lists start at G
DROPDOWN_SHEETS = ("Settings", SHEET_RI, SHEET_CIRC)


def _upgrade_layout(wb) -> None:
    """Older workbooks: the Settings units used to apply to the inputs too, and the units rows were
    formulas following them. Rename the unit settings and write the fixed input units. An older strength
    sheet ('CSI Forces' before 2026-12-10, 'CSI Forces Strength-Extreme' on 2026-12-10) becomes
    'CSI Forces Strength'; missing 'CSI Forces Extreme' / 'CSI Forces Service' sheets are added after it.
    The Instructions sheet is rewritten with the current text."""
    if "Instructions" in wb.sheetnames:
        _write_instructions(wb["Instructions"])
    if SHEET_MAP in wb.sheetnames:
        _upgrade_map(wb[SHEET_MAP])
    old = next((n for n in LEGACY_FORCES if n in wb.sheetnames), None)
    if old and SHEET_FORCES not in wb.sheetnames:
        ws = wb[old]
        ws.title = SHEET_FORCES
        if _text(ws.cell(1, 1).value).startswith(("Paste the CSiBridge", "Strength / Extreme")):
            _setup_forces(ws, runner.STRENGTH)
    prev = SHEET_FORCES
    for name, limit in FORCES_SHEETS[1:]:
        if prev in wb.sheetnames and name not in wb.sheetnames:
            _setup_forces(wb.create_sheet(name, wb.sheetnames.index(prev) + 1), limit)
        prev = name
    if "Settings" in wb.sheetnames:
        ws = wb["Settings"]
        for r in range(C.SETTINGS_FIRST_ROW, ws.max_row + 1):
            if ws.cell(r, 1).value == C.LEGACY_FLEX_EXP_LABEL:
                ws.cell(r, 4).value = ("Not used since 2026-12-10: expected yield applies to the Extreme rows only - "
                                       "see 'Extreme: expected steel yield (flexure)'")
    if "Settings" in wb.sheetnames:
        ws = wb["Settings"]
        by_key = {s.key: s for s in C.SETTINGS_ROWS}
        by_label = {s.header: s for s in C.SETTINGS_ROWS}
        for r in range(C.SETTINGS_FIRST_ROW, ws.max_row + 1):
            label = ws.cell(r, 1).value
            if label in C.LEGACY_SETTING_LABELS:
                s = by_key[C.LEGACY_SETTING_LABELS[label]]
                ws.cell(r, 1).value = s.header
                ws.cell(r, 4).value = s.note
            elif label in by_label and by_label[label].kind in UNIT_KINDS:
                ws.cell(r, 3).value = _unit_formula(by_label[label].kind)
            elif label in by_label and by_label[label].note:  # notes follow the current rules
                ws.cell(r, 4).value = by_label[label].note
        present = {ws.cell(r, 1).value for r in range(C.SETTINGS_FIRST_ROW, ws.max_row + 1)}
        missing = [s for s in C.SETTINGS_ROWS if s.header not in present]
        if missing:
            r = ws.max_row + 2
            ws.cell(r, 1, "Added by app update (see defaults and notes)").font = \
                Font(bold=True, color=GROUP_TEXT)
            for r, s in enumerate(missing, r + 1):
                ws.cell(r, 1, s.header).alignment = Alignment(indent=1, vertical="center")
                cell = ws.cell(r, 2)
                if s.kind == "bool":
                    cell.value = bool(s.default)
                elif s.kind not in UNIT_KINDS and _default_text(s):
                    cell.number_format = "@"
                    cell.value = _default_text(s)
                cell.fill = _fill(INPUT_FILL)
                cell.alignment = Alignment(horizontal="center", vertical="center")
                if _unit_formula(s.kind):
                    ws.cell(r, 3, _unit_formula(s.kind))
                ws.cell(r, 4, s.note or "").font = Font(color=NOTE_TEXT)
    for sheet in (SHEET_RI, SHEET_CIRC):
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        by_header = {c.header: c for c in sheet_columns(sheet)}
        bundle = next(c for c in by_header.values() if c.key == "trans_bundle")
        if not any(_text(cell.value).strip().lower() == bundle.header.lower() for cell in ws[C.INPUT_HEADER_ROW]):
            # Append rather than shifting existing formulas, ranges and user columns.
            n = ws.max_column + 1
            header = ws.cell(C.INPUT_HEADER_ROW, n, bundle.header)
            _header_cell(header)
            header.comment = Comment(bundle.note + " Blank = 1.", "AASHTO app")
            ws.cell(C.INPUT_HEADER_ROW - 1, n, bundle.group)
            ws.column_dimensions[get_column_letter(n)].width = _col_width(bundle.header)
        for n in range(1, ws.max_column + 1):
            col = by_header.get(ws.cell(C.INPUT_HEADER_ROW, n).value)
            if col is not None and (col.kind in UNIT_KINDS or col.kind.startswith("fixed:")):
                ws.cell(C.INPUT_HEADER_ROW + 1, n).value = _unit_formula(col.kind) or None
            # Circular sheets before 2026-12-09 labelled the Cover column's band "Rect / I geometry".
            if sheet == SHEET_CIRC and col is not None and col.key == "cover":
                band = ws.cell(C.INPUT_HEADER_ROW - 1, n)
                if band.value == "Rect / I geometry":
                    band.value = None
        if sheet == SHEET_CIRC:
            _add_circ_calc(ws, _ag_ref(wb))


def _apply_dropdowns(wb) -> None:
    """(Re)create every choice / TRUE-FALSE dropdown on Settings, 'Rect & I' and 'Circular'.

    Lists point at defined names (ChoiceList1, ...), not at '_Lists'!$G$1:... directly: Excel saves a
    direct cross-sheet list reference in an x14 extension that openpyxl drops when the run rewrites the
    workbook (the dropdowns vanished after the first run). Named lists stay in the standard block, like
    CircSectionIDs. Called by the template and by every run, so older workbooks get their dropdowns back."""
    if "_Lists" in wb.sheetnames:
        lists = wb["_Lists"]
    else:
        lists = wb.create_sheet("_Lists")
        lists.sheet_state = "hidden"
    for row in lists.iter_rows(min_col=LISTS_FIRST_COL):
        for cell in row:
            cell.value = None
    for name in [n for n in wb.defined_names if n.startswith("ChoiceList")]:
        del wb.defined_names[name]
    refs: dict[tuple, str] = {}

    def formula(col) -> str | None:
        if col.choices:
            key = tuple(str(c) for c in col.choices)
            if key not in refs:
                n = len(refs)
                L = get_column_letter(LISTS_FIRST_COL + n)
                for i, v in enumerate(key, 1):
                    lists.cell(i, LISTS_FIRST_COL + n, v).number_format = "@"
                refs[key] = f"ChoiceList{n + 1}"
                _name(wb, refs[key], f"'_Lists'!${L}$1:${L}${len(key)}")
            return refs[key]
        if col.kind == "bool":
            return '"TRUE,FALSE"'
        return None

    targets: dict[str, list] = {s: [] for s in DROPDOWN_SHEETS if s in wb.sheetnames}
    if "Settings" in targets:
        ws = wb["Settings"]
        by_label = {s.header: s for s in C.SETTINGS_ROWS}
        for r in range(C.SETTINGS_FIRST_ROW, ws.max_row + 1):
            s = by_label.get(ws.cell(r, 1).value)
            if s is not None:
                targets["Settings"].append((f"B{r}", s))
                if s.note and not ws.cell(r, 4).value:
                    ws.cell(r, 4, s.note)  # older workbooks: explain the setting
    lr = C.INPUT_FIRST_DATA_ROW + N_DATA_ROWS - 1
    for sheet in (SHEET_RI, SHEET_CIRC):
        if sheet not in targets:
            continue
        ws = wb[sheet]
        by_header = {c.header: c for c in sheet_columns(sheet)}
        for n in range(1, ws.max_column + 1):
            col = by_header.get(ws.cell(C.INPUT_HEADER_ROW, n).value)
            if col is not None:
                L = get_column_letter(n)
                targets[sheet].append((f"{L}{C.INPUT_FIRST_DATA_ROW}:{L}{lr}", col))
    for sheet, items in targets.items():
        ws = wb[sheet]
        ws.data_validations.dataValidation = [
            dv for dv in ws.data_validations.dataValidation if dv.type != "list"]
        for rng, col in items:
            f = formula(col)
            if f:
                dv = DataValidation(type="list", formula1=f, allow_blank=True)
                ws.add_data_validation(dv)
                dv.add(rng)


def _fill(color: str) -> PatternFill:
    return PatternFill("solid", start_color=color, end_color=color)


def _header_cell(cell) -> None:
    cell.font = Font(bold=True, color=HEADER_TEXT)
    cell.fill = _fill(HEADER_FILL)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = BOX


def _units_cell(cell) -> None:
    cell.font = Font(italic=True, color=UNITS_TEXT)
    cell.fill = _fill(UNITS_FILL)
    cell.alignment = Alignment(horizontal="center")
    cell.border = BOX


def _group_band(ws, row: int, groups: list[str]) -> None:
    """Row of merged, colour-banded group labels over runs of equal group names (1-based columns)."""
    start, k = 1, 0
    for n in range(1, len(groups) + 2):
        if n <= len(groups) and groups[n - 1] == groups[start - 1]:
            continue
        for c in range(start, n):
            cell = ws.cell(row, c)
            cell.fill = _fill(GROUP_FILLS[k % len(GROUP_FILLS)])
            cell.border = BOX
        first = ws.cell(row, start, groups[start - 1] or None)
        first.font = Font(bold=True, color=GROUP_TEXT)
        first.alignment = Alignment(horizontal="center", vertical="center")
        if n - 1 > start:
            ws.merge_cells(start_row=row, start_column=start, end_row=row, end_column=n - 1)
        start, k = n, k + 1
    ws.row_dimensions[row].height = 20


def _col_width(header: str, lo: int = 10, hi: int = 18) -> int:
    return max(lo, min(hi, len(header) + 3))


def _write_instructions(ws_i) -> None:
    """(Re)write the Instructions sheet (app-owned text): by the template and by every run, so older
    workbooks follow the current behaviour."""
    for row in ws_i.iter_rows():
        for c in row:
            c.value, c.font, c.fill, c.border = None, Font(), PatternFill(), Border()
    for i, line in enumerate(INSTRUCTIONS, 1):
        ws_i.cell(i, 1, line)
    title = ws_i.cell(1, 1)
    title.font = Font(bold=True, size=16, color=HEADER_TEXT)
    title.fill = _fill(HEADER_FILL)
    title.alignment = Alignment(vertical="center", indent=1)
    ws_i.row_dimensions[1].height = 30
    notes = ws_i.cell(INSTRUCTIONS.index("Notes") + 1, 1)
    notes.font = Font(bold=True, size=12, color=GROUP_TEXT)
    notes.border = Border(bottom=Side(style="medium", color=GROUP_TEXT))
    for i, line in enumerate(INSTRUCTIONS, 1):
        if line[:1].isdigit():
            ws_i.cell(i, 1).font = Font(bold=True)
    ws_i.column_dimensions["A"].width = 120
    ws_i.sheet_view.showGridLines = False


def build_template(path: str) -> str:
    wb = Workbook()
    ws_i = wb.active
    ws_i.title = "Instructions"
    inputs_ri, inputs_ci, fmap, forces, forces_ext, forces_svc, settings, results, lists = (
        wb.create_sheet(n) for n in (SHEET_RI, SHEET_CIRC, SHEET_MAP, SHEET_FORCES, SHEET_FORCES_EXT,
                                     SHEET_FORCES_SVC, "Settings", "Results", "_Lists"))

    _write_instructions(ws_i)

    # _Lists: unit-label table, then one column per dropdown list.
    lists.cell(1, 1, "kind")
    for c, combo in enumerate(COMBOS, 2):
        lists.cell(1, c, combo)
    for r, kind in enumerate(UNIT_KINDS, 2):
        lists.cell(r, 1, kind)
        for c, combo in enumerate(COMBOS, 2):
            lists.cell(r, c, C.UNIT_LABELS[kind][combo])
    last = 1 + len(UNIT_KINDS)
    _name(wb, "UnitKinds", f"'_Lists'!$A$2:$A${last}")
    _name(wb, "UnitCombos", "'_Lists'!$B$1:$E$1")
    _name(wb, "UnitTable", f"'_Lists'!$B$2:$E${last}")

    # Settings: read back by label (column A -> value in column B), so the group heading rows
    # (label only, no value) are ignored by parse_settings.
    for c, h in enumerate(("Setting", "Value", "Units", "Note"), 1):
        _header_cell(settings.cell(C.SETTINGS_FIRST_ROW - 1, c, h))
    settings.row_dimensions[C.SETTINGS_FIRST_ROW - 1].height = 22
    r = C.SETTINGS_FIRST_ROW
    prev_group, k = None, 0
    for s in C.SETTINGS_ROWS:
        if s.group != prev_group:
            head = settings.cell(r, 1, s.group)
            head.font = Font(bold=True, color=GROUP_TEXT)
            head.alignment = Alignment(vertical="center")
            for c in range(1, 5):
                settings.cell(r, c).fill = _fill(GROUP_FILLS[k % len(GROUP_FILLS)])
                settings.cell(r, c).border = BOX
            settings.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
            settings.row_dimensions[r].height = 18
            prev_group, k, r = s.group, k + 1, r + 1
        settings.cell(r, 1, s.header)
        cell, note = settings.cell(r, 2), s.note or ""
        if s.kind == "bool":
            cell.value = bool(s.default)
        elif s.kind in UNIT_KINDS:
            # Left blank on purpose: the default shows in the note and is used when the cell is blank.
            if _default_text(s):
                note = f"Blank = {s.default}. {note}".strip()
        elif _default_text(s):
            cell.number_format = "@"
            cell.value = _default_text(s)
        if s.key == "unit_force":
            _name(wb, "UnitForce", f"Settings!$B${r}")
        if s.key == "unit_length":
            _name(wb, "UnitLength", f"Settings!$B${r}")
        f = _unit_formula(s.kind)
        if f:
            settings.cell(r, 3, f)
        settings.cell(r, 4, note)
        label, unit, note_c = settings.cell(r, 1), settings.cell(r, 3), settings.cell(r, 4)
        label.alignment = Alignment(indent=1, vertical="center")
        cell.fill = _fill(INPUT_FILL)
        cell.alignment = Alignment(horizontal="center", vertical="center")
        unit.font = Font(italic=True, color=UNITS_TEXT)
        unit.alignment = Alignment(horizontal="center", vertical="center")
        note_c.font = Font(color=NOTE_TEXT)
        note_c.alignment = Alignment(wrap_text=True, vertical="center")
        for c_ in (label, cell, unit, note_c):
            c_.border = BOX
        r += 1
    for c, w in enumerate((36, 18, 10, 90), 1):
        settings.column_dimensions[get_column_letter(c)].width = w
    settings.freeze_panes = settings.cell(C.SETTINGS_FIRST_ROW, 1)

    # Input sheets
    hr, fr = C.INPUT_HEADER_ROW, C.INPUT_FIRST_DATA_ROW
    lr = fr + N_DATA_ROWS - 1
    for inputs, sheet in ((inputs_ri, SHEET_RI), (inputs_ci, SHEET_CIRC)):
        cols = sheet_columns(sheet)
        types = ("CIRCULAR",) if sheet == SHEET_CIRC else ("RECTANGULAR", "T-SECTION")
        type_n = next((i for i, c in enumerate(cols, 1) if c.key == "sectionType"), None)
        _group_band(inputs, hr - 1, [c.group for c in cols])
        inputs.row_dimensions[hr].height = 32
        for n, col in enumerate(cols, 1):
            L = get_column_letter(n)
            h = inputs.cell(hr, n, col.header)
            _header_cell(h)
            f = _unit_formula(col.kind)
            _units_cell(inputs.cell(hr + 1, n, f or None))
            na = [t for t in types if t not in col.applies]
            tip = [t for t in (col.note,) if t]
            if _default_text(col):
                tip.append(f"Blank = {_default_text(col)}")
            if col.required:
                tip.append("Required.")
            if na:
                tip.append("Applies to: " + ", ".join(t for t in types if t in col.applies))
            if tip:
                h.comment = Comment("\n".join(tip), "AASHTO app")
            rng = f"{L}{fr}:{L}{lr}"
            if col.kind == "text":
                for row in range(fr, lr + 1):
                    inputs.cell(row, n).number_format = "@"
                    inputs.cell(row, n).border = BOX
            if na and type_n:
                type_L = get_column_letter(type_n)
                conds = ",".join(f'${type_L}{fr}="{t}"' for t in na)
                inputs.conditional_formatting.add(rng, FormulaRule(
                    formula=[f"OR({conds})"], fill=PatternFill(bgColor=GREY), font=Font(color=GREY_TEXT)))
            # Column-level style: Excel applies it to every empty data cell (cheap light grid).
            inputs.column_dimensions[L].border = BOX
            inputs.column_dimensions[L].width = _col_width(col.header)
        inputs.column_dimensions["A"].width = 14
        inputs.freeze_panes = inputs.cell(fr, 2)
        if sheet == SHEET_CIRC:
            _add_circ_calc(inputs, _ag_ref(wb))

    # Frame Map: CSI frame -> circular Section ID (dropdown from the Circular sheet's IDs).
    _group_band(fmap, hr - 1, ["Frame map (circular sections)"] * len(MAP_COLUMNS))
    fmap.row_dimensions[hr].height = 32
    for n, col in enumerate(MAP_COLUMNS, 1):
        _map_column(fmap, n, *col)
    _name(wb, "CircSectionIDs", f"'{SHEET_CIRC}'!$A${fr}:$A${lr}")
    dv = DataValidation(type="list", formula1="CircSectionIDs", allow_blank=True)
    fmap.add_data_validation(dv)
    dv.add(f"B{fr}:B{lr}")
    fmap.freeze_panes = fmap.cell(fr, 1)

    _setup_forces(forces, runner.STRENGTH)
    _setup_forces(forces_ext, runner.EXTREME)
    _setup_forces(forces_svc, runner.SERVICE)

    _results_header(results, None)
    lists.sheet_state = "hidden"
    _apply_dropdowns(wb)
    for name, color in TAB_COLORS.items():
        wb[name].sheet_properties.tabColor = color
    wb.save(path)
    return path


def _map_column(ws, n: int, head: str, note: str, width: int) -> None:
    """One Frame Map column: header, note (units row), width, grid; label columns stored as text."""
    hr, fr = C.INPUT_HEADER_ROW, C.INPUT_FIRST_DATA_ROW
    L = get_column_letter(n)
    _header_cell(ws.cell(hr, n, head))
    _units_cell(ws.cell(hr + 1, n, note))
    ws.column_dimensions[L].width = width
    ws.column_dimensions[L].border = BOX
    if head != "Rows checked" and head not in MAP_LIMITS.values():
        for row in range(fr, fr + N_DATA_ROWS):
            ws.cell(row, n).number_format = "@"


def _upgrade_map(ws) -> None:
    """Preserve shared limits on the first run, then let each limit state vary independently."""
    hr = C.INPUT_HEADER_ROW
    have = {_text(ws.cell(hr, c).value).strip(): c for c in range(1, ws.max_column + 1)}
    if all(head in have for head, _, _ in MAP_COLUMNS):
        return
    n = max((c for h, c in have.items() if h), default=0)
    shared = have.get(LEGACY_MAP_LIMIT)
    for head, note, width in MAP_COLUMNS:
        if head not in have:
            if shared and head == MAP_LIMITS[runner.STRENGTH]:
                _map_column(ws, shared, head, note, width)
            else:
                n += 1
                _map_column(ws, n, head, note, width)
                if shared and head == MAP_LIMITS[runner.EXTREME]:
                    for row in range(C.INPUT_FIRST_DATA_ROW, ws.max_row + 1):
                        source = ws.cell(row, shared)
                        if source.value is not None:
                            ws.cell(row, n).value = source.value
                            ws.cell(row, n).number_format = source.number_format
    for rng in [m for m in ws.merged_cells.ranges if m.min_row <= hr - 1 <= m.max_row]:
        ws.unmerge_cells(str(rng))
    _group_band(ws, hr - 1, ["Frame map (circular sections)"] * n)
    if "Frame" in have:  # older note 'CSI frame label'
        c = next(c for c in range(1, ws.max_column + 1) if _text(ws.cell(hr, c).value).strip() == "Frame")
        ws.cell(hr + 1, c).value = MAP_COLUMNS[0][1]


def _map_cols(ws) -> dict[str, int]:
    """{Frame Map header: 0-based column} (older maps without headers: Frame, Section ID, Bent in A-C)."""
    hr = C.INPUT_HEADER_ROW
    got = {_text(ws.cell(hr, c).value).strip(): c - 1 for c in range(1, ws.max_column + 1)}
    out = {h: got[h] for h, _, _ in MAP_COLUMNS if h in got}
    for k, h in enumerate(("Frame", "Section ID", "Bent")):
        out.setdefault(h, k)
    return out


def _parse_dc_limit(v) -> tuple[float | None, str]:
    """Frame Map 'D/C limit flexure' cell -> (limit, note). Blank -> (None, ''); '86%' / 0.86 -> 0.86;
    a number above 2 is read as a percentage (86 -> 0.86). Not a number, or not in (0, 2] -> (None, note)."""
    t = _text(v).strip()
    if not t:
        return None, ""
    pct = t.endswith("%")
    try:
        x = float(t.rstrip("%").strip())
    except ValueError:
        return None, f"'{t}' is not a number - limit 1.00 used"
    note = ""
    if pct or x > 2:
        if not pct:
            note = f"{t} read as {t}% ({x / 100:.2f})"
        x /= 100
    if not 0 < x <= 2:
        return None, f"'{t}' is not between 0 and 2 - limit 1.00 used"
    return x, note


def _setup_forces(ws, limit: str) -> None:
    """CSI Forces sheet: free paste area; the parser finds the table's header row itself."""
    what = {runner.STRENGTH: "Strength combinations - flexure, shear and torsion checks",
            runner.EXTREME: "Extreme Event combinations - flexure, shear and torsion checks with the Settings "
                            "'Extreme Event' φ and expected yield",
            runner.SERVICE: "Service combinations - crack control (fss, bar spacing) and Ieff at Ms"}[limit]
    note = ws.cell(1, 1, f"{what}. Paste the CSiBridge 'Element Forces - Frames' table here, from cell A3 "
                         "(header and units rows included). Everything from row 3 down is read.")
    note.font = Font(bold=True, color=GROUP_TEXT)
    for c in range(1, 15):
        ws.column_dimensions[get_column_letter(c)].width = 13
    ws.sheet_properties.tabColor = TAB_COLORS[SHEET_FORCES]


def _results_header(ws, unit_line) -> None:
    """unit_line: units in XLSX_RESULT_COLUMNS order, or None."""
    rh = C.RESULTS_HEADER_ROW
    _group_band(ws, rh - 1, [c.group for c in XLSX_RESULT_COLUMNS])
    ws.row_dimensions[rh].height = 32
    for n, col in enumerate(XLSX_RESULT_COLUMNS, 1):
        _header_cell(ws.cell(rh, n, col.header))
        _units_cell(ws.cell(rh + 1, n, (unit_line[n - 1] or None) if unit_line else None))
        ws.column_dimensions[get_column_letter(n)].width = _col_width(col.header, 11, 16)
    widths = {"Section ID": 16, "Bent": 16, "Location": 20, "Load case": 26, "Input row": 16, "Message": 50}
    for n, col in enumerate(XLSX_RESULT_COLUMNS, 1):
        if col.header in widths:
            ws.column_dimensions[get_column_letter(n)].width = widths[col.header]
    note = ws.cell(rh - 1, len(XLSX_RESULT_COLUMNS) + 2, MPHI_NOTE)
    note.font = Font(italic=True, color=NOTE_TEXT)
    ws.sheet_properties.tabColor = TAB_COLORS["Results"]
    ws.freeze_panes = ws.cell(C.RESULTS_FIRST_DATA_ROW, 2)


def _text(v) -> str:
    """Cell value as the text the TSV route expects ('.' decimals, TRUE/FALSE)."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return str(v)


BASELINE = "_GoverningCSI"


class _Job(NamedTuple):
    rows: list            # combined input rows: full header + data rows ('Rect & I' rows, then circular checks)
    settings: list        # Settings rows
    labels: dict          # {combined row number: 'Sheet row N'}
    meta: list            # per combined data row: {} or {"bent", "frame", "location", "case"}
    notes: list           # messages listed below the results
    map_counts: dict      # {Frame Map sheet row: number of checks}
    fingerprint: str
    reduced: bool


def _sheet_rows(ws, sheet: str):
    """-> [(sheet row, {lower-case header: text})] for the non-blank data rows of an input sheet."""
    n_cols = ws.max_column
    header = [_text(ws.cell(C.INPUT_HEADER_ROW, c).value).strip().lower() for c in range(1, n_cols + 1)]
    rho = {h.lower() for h in (*CIRC_CALC, CIRC_STATUS)}
    calc = [h in rho for h in header]
    header = ["" if c else h for h, c in zip(header, calc)]  # calculated columns are not inputs
    if sheet == SHEET_CIRC and any(c.header.lower() in header for c in C.INPUT_COLUMNS if c.key in C.DEMAND_KEYS):
        raise ValueError("The 'Circular' sheet has demand columns (old layout). Create a new workbook with "
                         "'Excel template', copy the section rows to its 'Circular' sheet, paste the CSI forces "
                         "on 'CSI Forces' and map the frames on 'Frame Map'.")
    out = []
    for r, vals in enumerate(ws.iter_rows(min_row=C.INPUT_FIRST_DATA_ROW, max_col=n_cols, values_only=True),
                             C.INPUT_FIRST_DATA_ROW):
        vals = [_text(v) for v in vals]
        if any(v.strip() for v, c in zip(vals, calc) if not c):
            out.append((r, {h: v for h, v in zip(header, vals) if h}))
    return out


def _forces_text(ws) -> str:
    lines = []
    for vals in ws.iter_rows(min_row=FORCES_FIRST_ROW, values_only=True):
        cells = [_text(v).strip() for v in vals]
        while cells and not cells[-1]:
            cells.pop()
        lines.append("\t".join(cells))
    return "\n".join(lines)


def _num_text(v: float) -> str:
    return repr(float(v))


def _station_text(st_in: float, units: dict) -> str:
    v = from_engine(st_in, "length", units)
    return f"{v:.2f}".rstrip("0").rstrip(".") + " " + units["length"]


def frame_end_demands(rows: list, frame: str, units: dict) -> list[tuple[str, str, dict]]:
    """CSI rows (csi_import.ForceRow, kip / kip-in / in) of one frame -> [(location, case label, demand)]
    at the lowest and highest station, demands in engine units (kip, kip-in), Pu < 0 = compression.
    Concurrent rows: one check each. Max/Min envelope rows of one (station, case): two checks, P min and
    P max, each with the largest |M2|, |M3|, |V2|, |V3|, |T| of that envelope."""
    fr = [r for r in rows if r.frame == frame]
    if not fr:
        return []
    stations = sorted({round(r.station_in, 6) for r in fr})
    ends = [stations[0]] if len(stations) == 1 else [stations[0], stations[-1]]
    out = []
    for k, st in enumerate(ends):
        loc = ("I-end" if k == 0 else "J-end") + f" ({_station_text(st, units)})"
        env: dict[str, list] = {}
        order = []
        for r in fr:
            if round(r.station_in, 6) != st:
                continue
            if r.envelope:
                if r.case not in env:
                    env[r.case] = []
                    order.append(r.case)
                env[r.case].append(r)
                continue
            label = f"{r.case} / {r.step_type}" if r.step_type.strip() else r.case
            order.append((label, {"Pu": r.P, "Mu": math.hypot(r.M2, r.M3), "Vu": math.hypot(r.V2, r.V3),
                                  "Tu": abs(r.T)}))
        for item in order:
            if isinstance(item, tuple):
                out.append((loc, item[0], item[1]))
                continue
            g = env[item]
            base = {"Mu": math.hypot(max(abs(x.M2) for x in g), max(abs(x.M3) for x in g)),
                    "Vu": math.hypot(max(abs(x.V2) for x in g), max(abs(x.V3) for x in g)),
                    "Tu": max(abs(x.T) for x in g)}
            p_min, p_max = min(x.P for x in g), max(x.P for x in g)
            if p_min == p_max:
                out.append((loc, f"{item} (envelope)", dict(base, Pu=p_min)))
            else:
                out.append((loc, f"{item} (envelope, P min)", dict(base, Pu=p_min)))
                out.append((loc, f"{item} (envelope, P max)", dict(base, Pu=p_max)))
    return out


def _extreme_note(form: dict) -> str:
    """Results note: the Extreme Event setup the 'CSI Forces Extreme' rows used."""
    phi = {k: (form.get(f"ext_phi_{k}") or "1.0") if form.get(f"ext_phi_{k}_ovr") is True else "1.0" for k in "fcv"}
    if form.get("ext_exp_s") is False:
        fye = "specified fy (expected yield off)"
    elif form.get("ext_fye_ovr") is True and str(form.get("ext_fye") or "").strip():
        fye = f"fye = {form['ext_fye']} ksi (override)"
    else:
        fye = "fye from fy (60 -> 68 ksi, 80 -> 86 ksi, else 68/60·fy)"
    return (f"Extreme Event rows: φf = {phi['f']}, φc = {phi['c']}, φv = {phi['v']}; flexure uses {fye}. "
            "Expected yield is not an AASHTO BDS strength provision (OPEN_VERIFICATION_ITEMS BT4).")


def _read(path: str) -> _Job:
    wb = load_workbook(path, data_only=True)
    full = [c.header for c in C.INPUT_COLUMNS]
    rows, labels, meta, notes, map_counts = [full], {}, [], [], {}

    def add(out: list[str], label: str, m: dict) -> None:
        labels[C.INPUT_FIRST_DATA_ROW + len(rows) - 1] = label
        rows.append(out)
        meta.append(m)

    try:
        legacy = next((n for n in LEGACY_FORCES if n in wb.sheetnames), None)
        forces_names = {SHEET_FORCES: legacy if SHEET_FORCES not in wb.sheetnames and legacy else SHEET_FORCES}
        for name in (SHEET_RI, SHEET_CIRC, SHEET_MAP, forces_names[SHEET_FORCES], "Settings"):
            if name not in wb.sheetnames:
                raise ValueError(f"Workbook has no '{name}' sheet - create it with 'Excel template'")
        ws = wb["Settings"]
        settings = [[_text(v) for v in row] for row in ws.iter_rows(
            min_row=C.SETTINGS_FIRST_ROW - 1, max_col=2, values_only=True)]
        settings_form, units, run = parse_settings(settings)
        for row in settings:
            lab, val = (row + ["", ""])[:2]
            if lab.strip() == C.LEGACY_FLEX_EXP_LABEL and val.strip().upper() == "TRUE":
                notes.append(f"Settings '{C.LEGACY_FLEX_EXP_LABEL} = TRUE' (older workbook) is no longer used: "
                             "Strength rows use the specified fy; expected yield applies to the 'CSI Forces Extreme' "
                             "rows ('Extreme: expected steel yield (flexure)', default TRUE).")
        for row in settings:
            lab, val = (row + ["", ""])[:2]
            if lab.strip() in C.LEGACY_SETTING_LABELS and val.strip().lower() not in ("", "kip", "in"):
                notes.append(f"Settings '{lab.strip()} = {val.strip()}' (older workbook) used to apply to the inputs "
                             "too. Inputs are now always read as kip, in, ksi - check the section inputs; the "
                             "setting now changes only the Results units (renamed 'Results ...').")

        for r, vals in _sheet_rows(wb[SHEET_RI], SHEET_RI):
            add([vals.get(h.lower(), "") for h in full], f"{SHEET_RI} row {r}", {"limit_state": RI_LIMIT_STATE})

        # Circular definitions (first row of an ID wins)
        defs: dict[str, tuple[int, list[str]]] = {}
        id_h, type_i = full[0].lower(), full.index("Section type")
        for r, vals in _sheet_rows(wb[SHEET_CIRC], SHEET_CIRC):
            sid = vals.get(id_h, "").strip()
            if not sid:
                notes.append(f"{SHEET_CIRC} row {r}: Section ID is blank - row ignored")
                continue
            if sid in defs:
                notes.append(f"{SHEET_CIRC} row {r}: Section ID {sid} is already defined on row "
                             f"{defs[sid][0]} - row ignored")
                continue
            out = [vals.get(h.lower(), "") for h in full]
            out[type_i] = "CIRCULAR"
            defs[sid] = (r, out)

        # Frame Map: per row a Strength frame label ('Frame') and optional Extreme / Service labels (blank =
        # 'Frame'), so each force sheet can come from a model with its own frame names.
        fmap = []
        seen: dict[str, dict[str, int]] = {lim: {} for _, lim in MAP_FRAME_COLS}
        ws_map = wb[SHEET_MAP]
        _upgrade_map(ws_map)
        mc = _map_cols(ws_map)
        width = max(mc.values()) + 1
        for r, vals in enumerate(ws_map.iter_rows(min_row=C.INPUT_FIRST_DATA_ROW, max_col=width,
                                                  values_only=True), C.INPUT_FIRST_DATA_ROW):
            get = lambda h: _text(vals[mc[h]]).strip() if h in mc and mc[h] < len(vals) else ""  # noqa: E731
            frame, sid, bent = get("Frame"), get("Section ID"), get("Bent")
            labels_by = {lim: get(h) or frame for h, lim in MAP_FRAME_COLS}
            if not (sid or bent or any(labels_by.values()) or any(get(h) for h in MAP_LIMITS.values())):
                continue
            map_counts[r] = 0
            dup = next(((h, lab, seen[lim][lab]) for h, lim in MAP_FRAME_COLS
                        for lab in (labels_by[lim],) if lab and lab in seen[lim]), None)
            if not any(labels_by.values()) or not sid:
                notes.append(f"{SHEET_MAP} row {r}: a frame label and the Section ID are both required - "
                             "row ignored")
            elif dup:
                notes.append(f"{SHEET_MAP} row {r}: frame {dup[1]} ({dup[0]}) is already mapped on row {dup[2]} - "
                             "row ignored")
            elif sid not in defs:
                notes.append(f"{SHEET_MAP} row {r}: Section ID {sid} is not defined on '{SHEET_CIRC}' - "
                             "row ignored")
            else:
                for lim, lab in labels_by.items():
                    if lab:
                        seen[lim][lab] = r
                flex_limits = {}
                for state, head in MAP_LIMITS.items():
                    flex_limits[state], why = _parse_dc_limit(get(head))
                    if why:
                        notes.append(f"{SHEET_MAP} row {r}: {head} {why}")
                fmap.append((r, labels_by, sid, bent, flex_limits))

        csi: dict[str, list] = {}  # forces sheet -> parsed CSI rows
        digest = hashlib.sha256(b"circular-pm-equilibrium-v1\0")
        digest.update(json.dumps(fmap, sort_keys=True).encode())
        for sheet, limit in FORCES_SHEETS:
            src = forces_names.get(sheet, sheet)
            text = _forces_text(wb[src]) if src in wb.sheetnames else ""
            digest.update(b"\0" + text.rstrip().encode())
            csi[sheet] = []
            if text.strip():
                try:
                    pr = csi_import.parse_csi_frame_forces(text)
                except ValueError as e:
                    raise ValueError(f"'{sheet}' sheet: {e}") from None
                csi[sheet] = pr.rows
                notes += [f"{sheet}: {w}" for w in pr.warnings]
            elif fmap:
                what = {runner.STRENGTH: "no flexure / shear / torsion check",
                        runner.EXTREME: "no Extreme Event check",
                        runner.SERVICE: "no crack-control check"}[limit]
                notes.append(f"'{sheet}' sheet is empty - {what} for circular sections")
        if csi[SHEET_FORCES_EXT] and fmap:
            notes.append(_extreme_note(settings_form))

        bundle_index = full.index("Transverse bundle")
        pairs = sorted(sid for sid, (_, values) in defs.items() if values[bundle_index].strip() not in ("", "1"))
        if pairs:
            digest.update(json.dumps(pairs).encode())
        if pairs or any(row[bundle_index].strip() == "2" for row in rows[1:]):
            notes.append("Paired transverse bars: centre-to-centre station pitch; both bars credited for "
                         "shear, torsion and confinement. Verify detailing and applicability separately.")
        fingerprint = run["shearCapacityMethod"] + ":" + digest.hexdigest()
        reduced = run["analysis_type"] == "Governing Cases Only"
        selected = None
        if reduced:
            if BASELINE not in wb or wb[BASELINE]["A1"].value != fingerprint:
                raise ValueError("No matching CSI baseline. Run Full first and after changing forces, Frame Map, shear method or transverse bundles.")
            selected = {row for row, in wb[BASELINE].iter_rows(min_row=2, max_col=1, values_only=True)}
            if not selected or not all(isinstance(i, int) and i >= 0 for i in selected):
                raise ValueError("No valid governing CSI cases. Run Full first.")
            notes.insert(0, "Governing Cases Only - previous Full maxima; run Full for final verification.")
        offset = 0
        started: set[str] = set()
        for r, labels_by, sid, bent, flex_limits in fmap:
            checks = []
            for sheet, limit in FORCES_SHEETS:
                frame = labels_by.get(limit, "")
                got = frame_end_demands(csi[sheet], frame, units) if frame else []
                if frame and not got and csi[sheet]:
                    notes.append(f"{SHEET_MAP} row {r}: frame {frame} has no rows on '{sheet}'")
                checks += [(limit, frame, *c) for c in got]
            if selected is not None:
                total = len(checks)
                checks = [check for i, check in enumerate(checks, offset) if i in selected]
                offset += total
            if not checks:
                continue
            map_counts[r] = len(checks)
            def_row, def_vals = defs[sid]
            for limit, frame, loc, case, d in checks:
                if sid in started:
                    out = [""] * len(full)
                    out[0], out[type_i] = sid, "CIRCULAR"
                else:
                    out = list(def_vals)
                    started.add(sid)
                keys = ((("Pu", "Pu", "force"), ("Mu", "Mu", "moment"), ("Vu", "Vu", "force"),
                         ("Tu", "Tu", "moment")) if limit in (runner.STRENGTH, runner.EXTREME)
                        else (("Ps", "Pu", "force"), ("Ms", "Mu", "moment")))
                for k, src_k, kind in keys:
                    out[full.index(next(c.header for c in C.INPUT_COLUMNS if c.key == k))] = \
                        _num_text(from_engine(d[src_k], kind, INPUT_UNITS))
                m = {"bent": bent, "frame": frame, "location": loc, "case": case, "limit_state": limit}
                if limit in (runner.STRENGTH, runner.EXTREME):
                    m["long_mode"] = "Enforced" if run[f"long_{limit.lower()}"] else "Report only"
                if flex_limits.get(limit) is not None:
                    m["dc_limit_flex"] = flex_limits[limit]
                add(out, f"{SHEET_CIRC} row {def_row}", m)
        if selected is not None and sum(map_counts.values()) != len(selected):
            raise ValueError("CSI case list no longer matches the baseline. Run Full again.")
        for sid, (r, _) in defs.items():
            if not any(m[2] == sid for m in fmap):
                notes.append(f"{SHEET_CIRC} row {r}: Section {sid} is not mapped to any frame on "
                             f"'{SHEET_MAP}' - not checked")
        for sheet, limit in FORCES_SHEETS:
            unmapped = sorted({x.frame for x in csi[sheet]} - set(seen[limit]))
            if unmapped:
                shown = ", ".join(unmapped[:30]) + (f" ... ({len(unmapped)} in total)" if len(unmapped) > 30 else "")
                notes.append(f"Frames on '{sheet}' not in '{SHEET_MAP}' (not checked): {shown}")
    finally:
        wb.close()
    return _Job(rows, settings, labels, meta, notes, map_counts, fingerprint, reduced)


def read_workbook(path: str) -> tuple[list[list[str]], list[list[str]], dict[int, str]]:
    """-> (combined input rows: full header + 'Rect & I' rows, then one row per circular check built from
    'Circular' + 'Frame Map' + the two CSI Forces sheets, Settings rows, {combined row number: 'Sheet row N'}).
    Combined row n is INPUT_FIRST_DATA_ROW + index."""
    job = _read(path)
    return job.rows, job.settings, job.labels


def _relabel(lines: list[list[str]], labels: dict[int, str]) -> None:
    """Runner row numbers refer to the combined list; show them as 'Sheet row N'."""
    ir = next(i for i, c in enumerate(C.RESULT_COLUMNS) if c.source == "calc.input_row")
    msg = next(i for i, c in enumerate(C.RESULT_COLUMNS) if c.source == "calc.message")
    sub = lambda m: labels.get(int(m.group(1)), m.group(0))  # noqa: E731
    for line in lines[2:]:
        if line[ir].isdigit():
            line[ir] = labels.get(int(line[ir]), line[ir])
        line[msg] = re.sub(r"\brow (\d+)\b", sub, line[msg])


def _result_format(col) -> str:
    """Display format only; the cell keeps the full-precision value."""
    if col.source.startswith("calc.dc_") or col.kind == "dimensionless":
        return "0.000"
    if col.kind.startswith("fixed:in"):
        return "#,##0"
    return "#,##0.0"


def write_results(path: str, lines: list[list[str]], meta: list | None = None, notes: list | None = None,
                  map_counts: dict | None = None, *, job: _Job | None = None) -> None:
    """Replace the Results sheet with the run output (header, units, data lines from run_rows),
    keeping only the XLSX_RESULT_COLUMNS. meta: per data line, the CSI frame / end / case of a circular
    check ({} for 'Rect & I' rows); notes: listed below the results; map_counts: {Frame Map row: checks}."""
    meta = meta or []

    def pick(n: int, line: list[str]) -> list[str]:
        m = meta[n - 2] if n >= 2 and n - 2 < len(meta) else {}
        return ["" if n >= 2 and s == "calc.long_dc" and not m.get("long_mode")
                else line[i] if i is not None else (m.get(s[5:], "") if n >= 2 else "")
                for s, i in zip(XLSX_RESULT_SOURCES, XLSX_RESULT_IDX)]

    lines = [pick(n, line) for n, line in enumerate(lines)]
    wb = load_workbook(path)
    _relink_external_books(wb, path)
    if "Results" in wb.sheetnames:
        idx = wb.sheetnames.index("Results")
        del wb["Results"]
        ws = wb.create_sheet("Results", idx)
    else:
        ws = wb.create_sheet("Results")
    _results_header(ws, lines[1])
    kinds = [c.kind for c in XLSX_RESULT_COLUMNS]
    status_col = next(i for i, c in enumerate(XLSX_RESULT_COLUMNS) if c.source == "calc.status")
    fmts = [_result_format(c) for c in XLSX_RESULT_COLUMNS]
    last_r = C.RESULTS_FIRST_DATA_ROW - 1
    for r, line in enumerate(lines[2:], C.RESULTS_FIRST_DATA_ROW):
        if all(not v for v in line):
            continue
        last_r = r
        for c, (v, kind) in enumerate(zip(line, kinds), 1):
            cell = ws.cell(r, c)
            cell.border = BOX
            if v == "":
                continue
            if kind != "text" and v != "inf":
                try:
                    v = float(v)
                except ValueError:
                    pass
            cell.value = v
            if isinstance(v, float):
                cell.number_format = fmts[c - 1]
        st = ws.cell(r, status_col + 1)
        st.alignment = Alignment(horizontal="center")
        fill = STATUS_FILL.get(line[status_col])
        if fill:
            st.fill = _fill(fill)
            st.font = Font(bold=True)
    if last_r >= C.RESULTS_FIRST_DATA_ROW:
        lim_n = next(n for n, c in enumerate(XLSX_RESULT_COLUMNS, 1) if c.source == "meta.dc_limit_flex")
        for n, col in enumerate(XLSX_RESULT_COLUMNS, 1):
            if col.source.startswith("calc.dc_") or col.source == "calc.long_dc":
                L = get_column_letter(n)
                ws.conditional_formatting.add(f"{L}{C.RESULTS_FIRST_DATA_ROW}:{L}{last_r}", CellIsRule(
                    operator="greaterThan", formula=["1"], fill=PatternFill(bgColor=DC_BAD_FILL),
                    font=Font(bold=True, color=DC_BAD_TEXT)))
            if col.source == "calc.dc_M":  # also above the row's Frame Map limit
                L, LL, r0 = get_column_letter(n), get_column_letter(lim_n), C.RESULTS_FIRST_DATA_ROW
                ws.conditional_formatting.add(f"{L}{r0}:{L}{last_r}", FormulaRule(
                    formula=[f"AND(ISNUMBER({L}{r0}),ISNUMBER({LL}{r0}),{L}{r0}>{LL}{r0})"],
                    fill=PatternFill(bgColor=DC_BAD_FILL), font=Font(bold=True, color=DC_BAD_TEXT)))
    if notes:
        r = last_r + 2
        head = ws.cell(r, 1, "Notes")
        head.font = Font(bold=True, size=12, color=GROUP_TEXT)
        for k, text in enumerate(notes, r + 1):
            ws.cell(k, 1, text).font = Font(color=NOTE_TEXT)
    if (map_counts or job is not None) and SHEET_MAP in wb.sheetnames:
        fm = wb[SHEET_MAP]
        col = _map_cols(fm).get("Rows checked", 3) + 1
        for r in range(C.INPUT_FIRST_DATA_ROW, fm.max_row + 1):
            fm.cell(r, col).value = None
        for r, n in (map_counts or {}).items():
            fm.cell(r, col, n)
    _write_summary(wb, lines)
    if job is not None and job.reduced:
        for sheet in (ws, wb[SUMMARY_SHEET]):
            banner = sheet["A1"]
            banner.value = "Governing Cases Only - verify with Full"
            banner.font = Font(bold=True, color=DC_BAD_TEXT)
            banner.fill = _fill(DC_BAD_FILL)
    elif job is not None:
        if BASELINE in wb:
            del wb[BASELINE]
        if map_counts and not any(line[status_col] == "ERROR" for line in lines[2:]):
            _save_governing(wb, lines, job)
    _upgrade_layout(wb)
    _apply_dropdowns(wb)
    try:
        wb.save(path)
    except PermissionError:
        raise WorkbookLocked(f"Cannot write {os.path.basename(path)} - close it in Excel and run again") from None


def _relink_external_books(wb, path: str) -> None:
    """Keep links to other workbooks (e.g. CSI Forces formulas pointing at an extractor file) valid
    through the openpyxl round trip. openpyxl keeps only the FIRST relationship of each external-link
    part, but Excel may write several and point <externalBook r:id> at a later one (seen with OneDrive
    paths); the re-saved file then has a dangling r:id and Excel refuses to open it."""
    links = [ln for ln in getattr(wb, "_external_links", []) if ln.externalBook is not None]
    if not links:
        return
    try:
        with zipfile.ZipFile(path) as z:
            manifest = Manifest.from_tree(fromstring(z.read("[Content_Types].xml")))
            wb_part = _find_workbook_part(manifest).PartName[1:]
            wb_rels = get_dependents(z, get_rels_path(wb_part)).to_dict()
            refs = WorkbookPackage.from_tree(fromstring(z.read(wb_part))).externalReferences
            parts = [wb_rels[r.id].Target for r in refs if r.id in wb_rels]
            for link, part in zip(wb._external_links, parts):
                if link.externalBook is None:
                    continue
                match = next((r for r in get_dependents(z, get_rels_path(part)) if r.Id == link.externalBook.id),
                             None)
                if match is not None:
                    link.file_link = match
    except (KeyError, ValueError, TypeError, zipfile.BadZipFile):
        pass
    # Fallback (and repair of a file already saved with the mismatch): point the book at the kept rel.
    for link in links:
        if link.file_link is not None and link.externalBook.id != link.file_link.Id:
            link.externalBook.id = link.file_link.Id


def _dc_value(v: str):
    """Results D/C text -> float (inf for 'inf'), or None when blank / not a number."""
    if v == "inf":
        return math.inf
    try:
        return float(v)
    except ValueError:
        return None


SUMMARY_SHEET = "DC Summary"   # Excel sheet names cannot contain '/'
SUMMARY_CHECKS = tuple((check, state, f"D/C {check.lower()}")
                       for check in ("Flexure", "Shear", "Torsion", LONG_STEEL)
                       for state in (runner.STRENGTH, runner.EXTREME)) + (
                           ("Crack control", runner.SERVICE, "D/C crack"),)
SUMMARY_PER_CHECK = ("D/C", "Limit", "Load case", "Results row")
# Results column with each check's per-row D/C limit (blank / other checks = 1.0)
SUMMARY_LIMIT_COLS = {"Flexure": "D/C limit flexure"}
SUMMARY_UTILIZATION = "Max utilization"
SUMMARY_GOVERNING = "Governing check"


def summarize(lines: list[list[str]]) -> list[dict]:
    """Per bent (the Bent label, or the Section ID when no label), in first-appearance order:
    {bent, section, frames, checks, errors, status, max (utilization), governing, (check, state): {dc, limit, case, row}}.
    lines: Results-sheet lines (XLSX_RESULT_COLUMNS order; header, units, data). The governing row of a
    check is the one with the largest D/C / limit (limit: the row's Frame Map flexure limit, else 1.0); the
    first such row wins a tie; 'row' is the Results sheet row of that check."""
    h = {c.header: i for i, c in enumerate(XLSX_RESULT_COLUMNS)}
    groups: dict[str, dict] = {}
    for r, line in enumerate(lines[2:], C.RESULTS_FIRST_DATA_ROW):
        if all(not v for v in line):
            continue
        sid, bent = line[h["Section ID"]], line[h["Bent"]]
        key = bent or sid
        g = groups.setdefault(key, {"bent": key, "section": [], "frames": [], "checks": 0, "errors": 0,
                                    "ng": 0, "max": None, "governing": None})
        g["checks"] += 1
        if sid and sid not in g["section"]:
            g["section"].append(sid)
        fr = line[h["Frame"]]
        if fr and fr not in g["frames"]:
            g["frames"].append(fr)
        status = line[h["Status"]]
        g["errors"] += status == "ERROR"
        g["ng"] += status == "NG"
        state = line[h["Limit state"]] or RI_LIMIT_STATE
        for name, limit_state, col in SUMMARY_CHECKS:
            if state != limit_state and not (state == RI_LIMIT_STATE and limit_state != runner.EXTREME):
                continue
            dc = _dc_value(line[h[col]])
            if dc is None:
                continue
            lim_h = SUMMARY_LIMIT_COLS.get(name)
            lim = _dc_value(str(line[h[lim_h]])) if lim_h else None
            lim = lim if lim and lim > 0 else 1.0
            best = g.get((name, limit_state))
            utilization = dc / lim
            if best is None or utilization > best["dc"] / best["limit"]:
                g[name, limit_state] = {"dc": dc, "limit": lim,
                                        "case": line[h["Load case"]] or line[h["Input row"]], "row": r}
            if name == LONG_STEEL and line[h["Check mode"]] == "Report only":
                continue
            if g["max"] is None or utilization > g["max"]:
                g["max"] = utilization
                g["governing"] = f"{name} - {limit_state}"
    out = []
    for g in groups.values():
        g["status"] = "ERROR" if g["errors"] else ("NG" if g["ng"] else "OK")
        g["section"] = ", ".join(g["section"])
        g["frames"] = ", ".join(g["frames"])
        out.append(g)
    return out


def _save_governing(wb, lines, job):
    """Store CSI offsets, not case names (duplicates) or worksheet rows (Rect & I can move)."""
    cache = wb.create_sheet(BASELINE)
    cache.sheet_state = "veryHidden"
    cache.append([job.fingerprint])
    start = len(lines) - sum(job.map_counts.values())
    offset = 0
    for count in job.map_counts.values():
        groups = summarize(lines[:2] + lines[start:start + count])
        keep = {offset + g[name, state]["row"] - C.RESULTS_FIRST_DATA_ROW
                for g in groups for name, state, _ in SUMMARY_CHECKS if (name, state) in g}
        for index in sorted(keep):
            cache.append([index])
        start += count
        offset += count


def _write_summary(wb, lines: list[list[str]]) -> None:
    """(Re)write the DC Summary sheet right after Results: one row per bent, worst D/C per check."""
    if SUMMARY_SHEET in wb.sheetnames:
        del wb[SUMMARY_SHEET]
    ws = wb.create_sheet(SUMMARY_SHEET, wb.sheetnames.index("Results") + 1)
    ws.sheet_properties.tabColor = TAB_COLORS["Results"]
    lead = ("Bent", "Section ID", "Frames", "Checks", "Errors", "Status", SUMMARY_UTILIZATION, SUMMARY_GOVERNING)
    heads = list(lead) + [x for _ in SUMMARY_CHECKS for x in SUMMARY_PER_CHECK]
    state_idx = XLSX_RESULT_SOURCES.index("meta.limit_state")
    mode_idx = XLSX_RESULT_SOURCES.index("meta.long_mode")
    report_only = {line[state_idx] for line in lines[2:] if line[mode_idx] == "Report only"}
    groups = ["Bent"] * len(lead) + [
        f"{n} - {state}" + (" (report only)" if n == LONG_STEEL and state in report_only else "")
        for n, state, _ in SUMMARY_CHECKS for _ in SUMMARY_PER_CHECK]
    hr = C.RESULTS_HEADER_ROW
    _group_band(ws, hr - 1, groups)
    ws.row_dimensions[hr].height = 32
    for n, head in enumerate(heads, 1):
        _header_cell(ws.cell(hr, n, head))
    units = ws.cell(hr + 1, 1, "Max utilization = largest D/C / applicable limit (1.00 = limit). Click a Results row "
                               "number to jump to that check.")
    units.font = Font(italic=True, color=NOTE_TEXT)
    widths = {"Bent": 18, "Section ID": 16, "Frames": 16, "Load case": 28, "Status": 9,
              "Checks": 8, "Errors": 8, "D/C": 8, SUMMARY_UTILIZATION: 16, SUMMARY_GOVERNING: 34, "Results row": 9}
    for n, head in enumerate(heads, 1):
        ws.column_dimensions[get_column_letter(n)].width = widths.get(head, 12)
    rows = summarize(lines)
    first = C.RESULTS_FIRST_DATA_ROW
    for r, g in enumerate(rows, first):
        vals = [g["bent"], g["section"], g["frames"], g["checks"], g["errors"], g["status"], g["max"], g["governing"]]
        for name, state, _ in SUMMARY_CHECKS:
            b = g.get((name, state))
            vals += [b["dc"], b["limit"], b["case"], b["row"]] if b else \
                [None] * len(SUMMARY_PER_CHECK)
        for c, v in enumerate(vals, 1):
            cell = ws.cell(r, c)
            cell.border = BOX
            if v in (None, ""):
                continue
            if isinstance(v, float) and math.isinf(v):
                v = "inf"
            cell.value = v
            head = heads[c - 1]
            if head in ("D/C", SUMMARY_UTILIZATION, "Limit") and isinstance(v, float):
                cell.number_format = "0.00000" if head == "Limit" else "0.000"
            if head == "Results row":
                cell.hyperlink = f"#Results!A{v}"
                cell.font = Font(color="0563C1", underline="single")
        st = ws.cell(r, lead.index("Status") + 1)
        st.alignment = Alignment(horizontal="center")
        if STATUS_FILL.get(g["status"]):
            st.fill = _fill(STATUS_FILL[g["status"]])
            st.font = Font(bold=True)
    if rows:
        last = first + len(rows) - 1
        red = dict(fill=PatternFill(bgColor=DC_BAD_FILL), font=Font(bold=True, color=DC_BAD_TEXT))
        for n, head in enumerate(heads, 1):
            L = get_column_letter(n)
            if head == SUMMARY_UTILIZATION:
                ws.conditional_formatting.add(f"{L}{first}:{L}{last}", CellIsRule(
                    operator="greaterThan", formula=["1"], **red))
            elif head == "D/C":  # above the check's limit (next column); 'inf' is text
                LL = get_column_letter(n + 1)
                ws.conditional_formatting.add(f"{L}{first}:{L}{last}", FormulaRule(
                    formula=[f'OR({L}{first}="inf",AND(ISNUMBER({L}{first}),{L}{first}>{LL}{first}))'], **red))
        _summary_charts(ws, rows, heads, first, last)
    ws.freeze_panes = ws.cell(first, 2)


def _summary_charts(ws, rows: list[dict], heads: list[str], first: int, last: int) -> None:
    """One bar chart per check below the DC Summary table: worst D/C per bent (red bars above the
    bent's limit) with the limit as a line."""
    from openpyxl.chart import BarChart, LineChart, Reference, Series
    from openpyxl.chart.data_source import AxDataSource, StrRef
    from openpyxl.chart.marker import DataPoint, Marker
    from openpyxl.chart.shapes import GraphicalProperties

    cats = f"'{ws.title}'!$A${first}:$A${last}"
    width = max(16.0, 6 + 1.2 * len(rows))
    anchor_row = last + 3
    charts = {}
    dc_cols = [i for i, h in enumerate(heads, 1) if h == "D/C"]
    for (name, state, _), n in zip(SUMMARY_CHECKS, dc_cols):
        if any((name, state) in g for g in rows):
            charts.setdefault(name, []).append((state, n))
    if any(g["max"] is not None for g in rows):
        charts["Overall"] = [(SUMMARY_UTILIZATION, heads.index(SUMMARY_UTILIZATION) + 1)]
    for name, series in charts.items():
        bar = BarChart()
        bar.type = "col"
        bar.grouping = "clustered"
        bar.overlap = 0
        overall = name == "Overall"
        bar.title = "Overall - governing utilization per bent" if overall else f"{name} - worst D/C per bent"
        bar.y_axis.title = "Utilization (1.00 = limit)" if overall else "D/C"
        bar.y_axis.scaling.min = 0
        bar.y_axis.majorGridlines = None
        bar.x_axis.delete = False
        bar.y_axis.delete = False
        if overall:
            bar.legend = None
        else:
            bar.legend.position = "b"
        line = LineChart()
        limits = []
        for state, n in series:
            s = Series(Reference(ws, min_col=n, min_row=first, max_row=last), title=state)
            s.cat = AxDataSource(strRef=StrRef(f=cats))
            color = "ED7D31" if state == runner.EXTREME else "5B9BD5"
            s.graphicalProperties = GraphicalProperties(solidFill=color)
            bar.series.append(s)
            for i, g in enumerate(rows):
                b = g.get((name, state))
                if (b and b["dc"] > b["limit"]) or (name == "Overall" and g["max"] is not None and g["max"] > 1):
                    s.dPt.append(DataPoint(idx=i, spPr=GraphicalProperties(solidFill="C00000")))
            if name != "Overall":
                values = [g.get((name, state), {}).get("limit") for g in rows]
                if not limits or values != limits[0][2]:
                    limits.append((state, n + 1, values))
        for state, n, _ in limits:
            title = "Limit" if len(limits) == 1 else f"{state} limit"
            ls = Series(Reference(ws, min_col=n, min_row=first, max_row=last), title=title)
            ls.cat = AxDataSource(strRef=StrRef(f=cats))
            ls.graphicalProperties.line.solidFill = "000000" if not line.series else "A0522D"
            ls.graphicalProperties.line.dashStyle = "dash"
            ls.marker = Marker(symbol="dash", size=9)
            ls.smooth = False
            line.series.append(ls)
        if line.series:
            bar += line
        bar.width, bar.height = width, 7.5
        ws.add_chart(bar, f"A{anchor_row}")
        anchor_row += 16


def _check_writable(path: str) -> None:
    try:
        with open(path, "r+b"):
            pass
    except PermissionError:
        raise WorkbookLocked(f"{os.path.basename(path)} is open in Excel - save and close it, then run again") from None


def run_workbook(path: str, progress=None, *, biaxial=False) -> dict:
    """Run every 'Rect & I' row and every circular check (Circular + Frame Map + the strength and service
    CSI Forces sheets), write the
    Results sheet into the workbook and the project file. Returns the runner summary (sections, rows,
    errors, project, project_error) plus 'notes' (also listed below the results).
    progress: optional callable(dict) - {phase} while reading / writing the workbook, else the
    runner's per-row {done, total, section, limit}."""
    path = os.path.abspath(path)
    _check_writable(path)
    if progress:
        progress({"phase": "Reading workbook"})
    job = _read(path)
    rows, settings, labels = job.rows, job.settings, job.labels
    folder = os.path.dirname(path)
    suffix = ".biaxial.json" if biaxial else ".aashto.json"
    for s in settings[1:]:
        if len(s) > 1 and s[0].strip().lower() == "project file" and s[1].strip():
            if biaxial and not s[1].strip().lower().endswith(suffix):
                name = s[1].strip()
                s[1] = (name[:-len(".aashto.json")] if name.lower().endswith(".aashto.json") else name) + suffix
            if not os.path.isabs(s[1].strip()):
                s[1] = os.path.join(folder, s[1].strip())
    lines, summary = run_rows(rows, settings, None, os.path.splitext(path)[0] + suffix,
                              {C.INPUT_FIRST_DATA_ROW + i: m["bent"] for i, m in enumerate(job.meta) if m.get("bent")},
                              {C.INPUT_FIRST_DATA_ROW + i: m["limit_state"] for i, m in enumerate(job.meta)
                               if m.get("limit_state") in (runner.STRENGTH, runner.EXTREME, runner.SERVICE)},
                              progress,
                              {C.INPUT_FIRST_DATA_ROW + i: m["dc_limit_flex"] for i, m in enumerate(job.meta)
                               if m.get("dc_limit_flex") is not None})
    if progress:
        progress({"phase": "Writing Results sheet"})
    _relabel(lines, labels)
    write_results(path, lines, job.meta, job.notes, job.map_counts, job=job)
    summary["notes"] = job.notes
    summary["error_summary"] = error_summary(lines)
    return summary


def error_summary(lines: list[list[str]], top: int = 5) -> list[list]:
    """[[message, rows], ...] for the ERROR rows of the Results lines (RESULT_COLUMNS order), most common
    first (at most `top`), so the app can say what went wrong instead of only how many rows failed."""
    st = next(i for i, c in enumerate(C.RESULT_COLUMNS) if c.source == "calc.status")
    msg = next(i for i, c in enumerate(C.RESULT_COLUMNS) if c.source == "calc.message")
    counts: dict[str, int] = {}
    for line in lines[2:]:
        if len(line) > st and line[st] == "ERROR":
            counts[line[msg]] = counts.get(line[msg], 0) + 1
    return [[m, n] for m, n in sorted(counts.items(), key=lambda kv: -kv[1])[:top]]
