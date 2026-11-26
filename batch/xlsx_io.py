"""Plain .xlsx batch workbook (no macros, no Excel automation): template, read, run, write Results.

Layout and column meaning come from batch/columns.py, the same spec the TSV route (sheet_io) uses, so
the engine sees identical rows either way. The app calls run_workbook() from its "Run Excel batch"
button; the workbook must be closed in Excel because the Results sheet is written into it.
"""
from __future__ import annotations

import os
import re

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from batch import columns as C
from batch.runner import run_rows

COMBOS = ("kip|in", "kip|ft", "lbf|in", "lbf|ft")
SHEET_RI, SHEET_CIRC = "Rect & I", "Circular"
# Results-sheet columns (sources into C.RESULT_COLUMNS, in display order); the TSV route keeps them all.
XLSX_RESULT_SOURCES = (
    "calc.section_id", "calc.input_row", "calc.status", "calc.message",
    "row.Mr", "res.flexure.Mn", "res.flexure.phi_f", "calc.dc_M",
    "calc.Vc", "calc.Vs", "calc.Vr", "calc.dc_V",
    "calc.dc_T",
    "mphi.service.Ieff", "calc.mphi_Ieff_Ig_service", "mphi_u.service.Ieff", "calc.mphi_Ieff_Ig_Mu",
)
_RC_INDEX = {c.source: i for i, c in enumerate(C.RESULT_COLUMNS)}
XLSX_RESULT_IDX = [_RC_INDEX[s] for s in XLSX_RESULT_SOURCES]
XLSX_RESULT_COLUMNS = [C.RESULT_COLUMNS[i]._replace(group="Effective stiffness")
                       if "mphi" in C.RESULT_COLUMNS[i].source else C.RESULT_COLUMNS[i]
                       for i in XLSX_RESULT_IDX]
N_DATA_ROWS = 1000
UNIT_KINDS = tuple(C.UNIT_LABELS)
GREY, GREY_TEXT, HEADER_FILL, GROUP_TEXT = "D9D9D9", "808080", "1F4E78", "1F3F7F"
STATUS_FILL = {"OK": "C6EFCE", "NG": "FFC7CE", "ERROR": "FFEB9C"}
# Look: dark header row, pastel group bands, grey units row, light grid, pale-yellow editable cells.
HEADER_TEXT, UNITS_FILL, UNITS_TEXT, NOTE_TEXT = "FFFFFF", "F2F2F2", "595959", "595959"
INPUT_FILL, GRID, DC_BAD_FILL, DC_BAD_TEXT = "FFF9E5", "D0D7E5", "FFC7CE", "9C0006"
GROUP_FILLS = ("DDEBF7", "E2EFDA", "FFF2CC", "FCE4D6", "EDE7F6", "DEEAF1", "EDEDED")
TAB_COLORS = {"Instructions": "1F4E78", SHEET_RI: "2E75B6", SHEET_CIRC: "2E75B6",
              "Settings": "BF8F00", "Results": "548235"}
_SIDE = Side(style="thin", color=GRID)
BOX = Border(left=_SIDE, right=_SIDE, top=_SIDE, bottom=_SIDE)
MPHI_NOTE = ("Moment-curvature values (SGS preset, AdSec-style secant EI) are pending verification - "
             "see OPEN_VERIFICATION_ITEMS.md MP1-MP3.")
INSTRUCTIONS = [
    "AASHTO concrete section batch",
    "",
    "1. Settings sheet: pick the force and length units first - every input and result uses them.",
    "   Other AASHTO factors keep the app defaults unless you change them there.",
    "2. Input sheets: 'Rect & I' for rectangular / I sections (pick the type in the Section type dropdown;",
    "   greyed cells do not apply to that type) and 'Circular' for circular sections - it shows only circular inputs.",
    "   One row per load case. Rows with the same Section ID are load cases of one section; geometry and bars",
    "   are read from that section's first row, later rows need only the Section ID and the demands.",
    "3. Save and CLOSE the workbook, then in the app press 'Run Excel batch' and pick this file.",
    "4. The app writes the Results sheet into this workbook (one row per input row; 'Input row' names the sheet",
    "   and row; ERROR rows carry the reason in Message), saves <workbook name>.aashto.json next to it and",
    "   opens those sections in the app.",
    "",
    "Notes",
    "- Flexure Mr and its D/C are the app's demand-table (row) values, as shown in the app.",
    "- " + MPHI_NOTE,
]


class WorkbookLocked(RuntimeError):
    pass


def sheet_columns(sheet: str) -> list:
    """Input columns shown on one input sheet (Circular: section type is implied, so not shown)."""
    if sheet == SHEET_CIRC:
        return [c for c in C.INPUT_COLUMNS if "CIRCULAR" in c.applies and c.key != "sectionType"]
    return [c._replace(choices=("RECTANGULAR", "T-SECTION")) if c.key == "sectionType" else c
            for c in C.INPUT_COLUMNS if c.applies & C.RI]


def _unit_formula(kind: str) -> str:
    if kind.startswith("fixed:"):
        return kind[6:]
    if kind not in UNIT_KINDS:
        return ""
    combo = 'IF(UnitForce="","kip",UnitForce)&"|"&IF(UnitLength="","in",UnitLength)'
    return f'=IFERROR(INDEX(UnitTable,MATCH("{kind}",UnitKinds,0),MATCH({combo},UnitCombos,0)),"")'


def _default_text(col) -> str:
    d = col.default
    if isinstance(d, bool):
        return "TRUE" if d else "FALSE"
    return "" if d is None else str(d)


def _name(wb, name: str, ref: str) -> None:
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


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


def build_template(path: str) -> str:
    wb = Workbook()
    ws_i = wb.active
    ws_i.title = "Instructions"
    inputs_ri, inputs_ci, settings, results, lists = (
        wb.create_sheet(n) for n in (SHEET_RI, SHEET_CIRC, "Settings", "Results", "_Lists"))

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
    list_refs: dict[tuple, str] = {}

    def list_ref(choices) -> str:
        key = tuple(str(c) for c in choices)
        if key not in list_refs:
            col = 7 + len(list_refs)
            for i, v in enumerate(key, 1):
                lists.cell(i, col, v).number_format = "@"
            L = get_column_letter(col)
            list_refs[key] = f"'_Lists'!${L}$1:${L}${len(key)}"
        return list_refs[key]

    def validate(ws, rng: str, col) -> None:
        if col.choices:
            dv = DataValidation(type="list", formula1=list_ref(col.choices), allow_blank=True)
        elif col.kind == "bool":
            dv = DataValidation(type="list", formula1='"TRUE,FALSE"', allow_blank=True)
        else:
            return
        ws.add_data_validation(dv)
        dv.add(rng)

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
            # Left blank on purpose: a pre-filled number would change meaning when the units change.
            if _default_text(s):
                note = f"Blank = {s.default} in kip / in units (converted to the chosen units). {note}".strip()
        elif _default_text(s):
            cell.number_format = "@"
            cell.value = _default_text(s)
        validate(settings, cell.coordinate, s)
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
            validate(inputs, rng, col)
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

    _results_header(results, None)
    lists.sheet_state = "hidden"
    for name, color in TAB_COLORS.items():
        wb[name].sheet_properties.tabColor = color
    wb.save(path)
    return path


def _results_header(ws, unit_line) -> None:
    """unit_line: units in XLSX_RESULT_COLUMNS order, or None."""
    rh = C.RESULTS_HEADER_ROW
    _group_band(ws, rh - 1, [c.group for c in XLSX_RESULT_COLUMNS])
    ws.row_dimensions[rh].height = 32
    for n, col in enumerate(XLSX_RESULT_COLUMNS, 1):
        _header_cell(ws.cell(rh, n, col.header))
        _units_cell(ws.cell(rh + 1, n, (unit_line[n - 1] or None) if unit_line else None))
        ws.column_dimensions[get_column_letter(n)].width = _col_width(col.header, 11, 16)
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["D"].width = 50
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


def read_workbook(path: str) -> tuple[list[list[str]], list[list[str]], dict[int, str]]:
    """-> (combined input rows: full header + non-blank rows of 'Rect & I' then 'Circular',
    Settings rows, {combined row number: 'Sheet row N'}). Combined row n is INPUT_FIRST_DATA_ROW + index."""
    wb = load_workbook(path, data_only=True)
    full = [c.header for c in C.INPUT_COLUMNS]
    rows, labels = [full], {}
    try:
        for name in (SHEET_RI, SHEET_CIRC, "Settings"):
            if name not in wb.sheetnames:
                raise ValueError(f"Workbook has no '{name}' sheet - create it with 'Excel template'")
        for sheet in (SHEET_RI, SHEET_CIRC):
            ws = wb[sheet]
            n_cols = ws.max_column
            header = [_text(ws.cell(C.INPUT_HEADER_ROW, c).value).strip().lower() for c in range(1, n_cols + 1)]
            pos = {h: i for i, h in enumerate(header) if h}
            for r, vals in enumerate(ws.iter_rows(min_row=C.INPUT_FIRST_DATA_ROW, max_col=n_cols,
                                                  values_only=True), C.INPUT_FIRST_DATA_ROW):
                vals = [_text(v) for v in vals]
                if all(not v.strip() for v in vals):
                    continue
                out = [vals[pos[h.lower()]] if h.lower() in pos else "" for h in full]
                if sheet == SHEET_CIRC:
                    out[full.index("Section type")] = "CIRCULAR"
                labels[C.INPUT_FIRST_DATA_ROW + len(rows) - 1] = f"{sheet} row {r}"
                rows.append(out)
        ws = wb["Settings"]
        settings = [[_text(v) for v in row] for row in ws.iter_rows(
            min_row=C.SETTINGS_FIRST_ROW - 1, max_col=2, values_only=True)]
    finally:
        wb.close()
    return rows, settings, labels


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


def write_results(path: str, lines: list[list[str]]) -> None:
    """Replace the Results sheet with the run output (header, units, data lines from run_rows),
    keeping only the XLSX_RESULT_COLUMNS."""
    lines = [[line[i] for i in XLSX_RESULT_IDX] for line in lines]
    wb = load_workbook(path)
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
            if kind != "text":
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
        for n, col in enumerate(XLSX_RESULT_COLUMNS, 1):
            if col.source.startswith("calc.dc_"):
                L = get_column_letter(n)
                ws.conditional_formatting.add(f"{L}{C.RESULTS_FIRST_DATA_ROW}:{L}{last_r}", CellIsRule(
                    operator="greaterThan", formula=["1"], fill=PatternFill(bgColor=DC_BAD_FILL),
                    font=Font(bold=True, color=DC_BAD_TEXT)))
    try:
        wb.save(path)
    except PermissionError:
        raise WorkbookLocked(f"Cannot write {os.path.basename(path)} - close it in Excel and run again") from None


def _check_writable(path: str) -> None:
    try:
        with open(path, "r+b"):
            pass
    except PermissionError:
        raise WorkbookLocked(f"{os.path.basename(path)} is open in Excel - save and close it, then run again") from None


def run_workbook(path: str) -> dict:
    """Run every input row (both input sheets), write the Results sheet into the workbook and the
    project file. Returns the runner summary (sections, rows, errors, project, project_error)."""
    path = os.path.abspath(path)
    _check_writable(path)
    rows, settings, labels = read_workbook(path)
    folder = os.path.dirname(path)
    for s in settings[1:]:
        if len(s) > 1 and s[0].strip().lower() == "project file" and s[1].strip():
            if not os.path.isabs(s[1].strip()):
                s[1] = os.path.join(folder, s[1].strip())
    lines, summary = run_rows(rows, settings, None, os.path.splitext(path)[0] + ".aashto.json")
    _relabel(lines, labels)
    write_results(path, lines)
    return summary
