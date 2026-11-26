"""batch.xlsx_io: plain .xlsx template -> run -> Results sheet + project file (the app's Run Excel batch)."""
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from batch import columns as C
from batch import xlsx_io
from batch.inputs import inputs_from_form
from batch.runner import run_batch
from batch.sheet_io import read_tsv
from tests.test_batch_runner import write_job
from tests.test_batch_sheet_io import CIRC, KIP_IN, RECT, row
import mphi_engine

ROWS = [RECT, CIRC, dict(section_id="B1", Mu=-2000, Vu=40, Ps=-20, Ms=-900),
        dict(section_id="C1", Pu=-900, Mu=5000, Vu=30, Ms=2500, Ps=-400)]
CIRC_IDS = {"C1"}
# Results order: all Rect & I rows, then all Circular rows.
RUN_ORDER = [ROWS[0], ROWS[2], ROWS[1], ROWS[3]]
RH = [c.header for c in xlsx_io.XLSX_RESULT_COLUMNS]
ALL_RH = [c.header for c in C.RESULT_COLUMNS]


def _fill(path, rows, settings=None, blank_gap=False):
    wb = load_workbook(path)
    by_key = {c.key: c.header for c in C.INPUT_COLUMNS}
    nxt = {}
    for i, cells in enumerate(rows):
        sheet = xlsx_io.SHEET_CIRC if cells["section_id"] in CIRC_IDS else xlsx_io.SHEET_RI
        ws = wb[sheet]
        col = {ws.cell(C.INPUT_HEADER_ROW, c).value: c for c in range(1, ws.max_column + 1)}
        r = nxt.get(sheet, C.INPUT_FIRST_DATA_ROW)
        if blank_gap and sheet == xlsx_io.SHEET_RI and r == C.INPUT_FIRST_DATA_ROW + 1:
            r += 1
        for k, v in cells.items():
            if k == "sectionType" and sheet == xlsx_io.SHEET_CIRC:
                continue
            ws.cell(r, col[by_key[k]], v)
        nxt[sheet] = r + 1
    ws_s = wb["Settings"]
    lab = {c.key: c.header for c in C.SETTINGS_ROWS}
    for k, v in (settings or {}).items():
        rr = next(x for x in range(1, ws_s.max_row + 1) if ws_s.cell(x, 1).value == lab[k])
        ws_s.cell(rr, 2, v)
    wb.save(path)


def _results(path):
    ws = load_workbook(path)["Results"]
    hdr = [ws.cell(C.RESULTS_HEADER_ROW, c).value for c in range(1, len(RH) + 1)]
    assert hdr == RH
    out = {}
    for r in range(C.RESULTS_FIRST_DATA_ROW, ws.max_row + 1):
        vals = [ws.cell(r, c).value for c in range(1, len(RH) + 1)]
        if any(v is not None for v in vals):
            out[r] = dict(zip(RH, vals))
    return out


@pytest.fixture(scope="module")
def ran(tmp_path_factory):
    d = tmp_path_factory.mktemp("xl")
    wb = str(d / "Bridge job.xlsx")
    xlsx_io.build_template(wb)
    _fill(wb, ROWS)
    return d, wb, xlsx_io.run_workbook(wb)


def test_template_sheets_and_headers(tmp_path):
    p = str(tmp_path / "t.xlsx")
    xlsx_io.build_template(p)
    wb = load_workbook(p)
    assert wb.sheetnames == ["Instructions", "Rect & I", "Circular", "Settings", "Results", "_Lists"]
    assert wb["_Lists"].sheet_state == "hidden"
    for sheet in (xlsx_io.SHEET_RI, xlsx_io.SHEET_CIRC):
        ws = wb[sheet]
        cols = xlsx_io.sheet_columns(sheet)
        assert [ws.cell(C.INPUT_HEADER_ROW, c).value for c in range(1, ws.max_column + 1)] == [c.header for c in cols]
    circ = {c.key for c in xlsx_io.sheet_columns(xlsx_io.SHEET_CIRC)}
    ri = {c.key for c in xlsx_io.sheet_columns(xlsx_io.SHEET_RI)}
    assert "circ_D" in circ and "b_flange" not in circ and "sectionType" not in circ
    assert "b_flange" in ri and "circ_D" not in ri and "sectionType" in ri
    type_dv = [dv for dv in wb[xlsx_io.SHEET_RI].data_validations.dataValidation if "B4" in str(dv.sqref)]
    assert type_dv, "section-type dropdown missing"
    labels = [wb["Settings"].cell(r, 1).value for r in range(C.SETTINGS_FIRST_ROW, wb["Settings"].max_row + 1)]
    assert "Engine exe" not in labels and "Force unit" in labels and "Shear capacity for D/C" in labels


def test_blank_template_reads_as_no_rows(tmp_path):
    p = str(tmp_path / "t.xlsx")
    xlsx_io.build_template(p)
    rows, settings, labels = xlsx_io.read_workbook(p)
    assert rows == [[c.header for c in C.INPUT_COLUMNS]] and labels == {}
    assert settings[0][:2] == ["Setting", "Value"]


def test_summary_and_project(ran):
    d, wb, s = ran
    assert (s["sections"], s["rows"], s["errors"]) == (2, 4, 0)
    assert s["project"] == str(d / "Bridge job.aashto.json")
    proj = json.loads((d / "Bridge job.aashto.json").read_text(encoding="utf-8"))
    assert set(proj["sections"]) == {"B1", "C1"} and len(proj["sections"]["B1"]["demandRows"]) == 2


def test_results_match_tsv_route(ran, tmp_path):
    _, wb, _ = ran
    inp, st, res = write_job(tmp_path, [row(**r) for r in RUN_ORDER])
    run_batch(inp, st, res)
    tsv = read_tsv(res)[2:]
    xl = _results(wb)
    assert len(xl) == len(tsv)
    for (_, got), want_all in zip(sorted(xl.items()), tsv):
        want = dict(zip(ALL_RH, want_all))
        for h in RH:
            g, w = got[h], want[h]
            if h == "Input row":
                continue
            if w == "":
                assert g is None, h
            elif isinstance(g, float):
                assert g == pytest.approx(float(w), rel=1e-9), h
            else:
                assert str(g) == w, h


def test_rerun_replaces_results(ran):
    _, wb, _ = ran
    first = _results(wb)
    xlsx_io.run_workbook(wb)
    assert _results(wb) == first


def test_results_sheet_has_reduced_columns(ran):
    _, wb, _ = ran
    assert RH == ["Section ID", "Input row", "Status", "Message",
                  "Mr", "Mn", "φf", "D/C flexure",
                  "Vc", "Vs", "Vr (selected)", "D/C shear",
                  "D/C torsion", "Ieff (M-φ, at Ms)", "Ieff/Ig (M-φ, at Ms)",
                  "Ieff (M-φ, at Mu)", "Ieff/Ig (M-φ, at Mu)"]
    ws = load_workbook(wb)["Results"]
    assert ws.cell(C.RESULTS_HEADER_ROW, len(RH) + 1).value is None
    assert ws.cell(C.RESULTS_HEADER_ROW + 1, RH.index("Ieff (M-φ, at Ms)") + 1).value == "in⁴"
    vals = [r["Ieff (M-φ, at Ms)"] for r in _results(wb).values()]
    # RUN_ORDER rows 2 and 4 carry a service moment Ms; the secant Ieff is taken at Ms
    assert isinstance(vals[1], float) and vals[1] > 0 and isinstance(vals[3], float) and vals[3] > 0


def test_ieff_at_mu_matches_direct_mphi_call(ran):
    _, wb, _ = ran
    res = list(_results(wb).values())
    got = [r["Ieff (M-φ, at Mu)"] for r in res]
    assert all(isinstance(got[i], float) and got[i] > 0 for i in (0, 2, 3))
    # B1 row 2: Mu = -2000 is beyond the hogging capacity (no top bars) -> blank, reason in Message
    assert got[1] is None and "Ieff at Mu" in res[1]["Message"] and "exceeds" in res[1]["Message"]
    form_c1 = sheet_io_section("C1")
    want = mphi_engine.moment_curvature_section(
        inputs_from_form(form_c1.form, KIP_IN), Ms=5000.0, Ps=-900.0, model="service")["service"]["Ieff"]
    assert got[3] == pytest.approx(want, rel=1e-9)  # C1 second row: Mu = 5000, Pu = -900
    ms = [r["Ieff (M-φ, at Ms)"] for r in _results(wb).values()]
    assert got[3] != pytest.approx(ms[3], rel=1e-3)  # differs from the service-level value
    ig = mphi_engine.moment_curvature_section(
        inputs_from_form(form_c1.form, KIP_IN), Ms=5000.0, Ps=-900.0, model="service")["Ig"]
    ratios = [r["Ieff/Ig (M-φ, at Mu)"] for r in res]
    assert ratios[3] == pytest.approx(got[3] / ig, rel=1e-9)
    assert ratios[1] is None  # no Ieff at Mu -> no ratio


def sheet_io_section(sid):
    from batch.sheet_io import default_base_form, group_rows
    rows = [[c.header for c in C.INPUT_COLUMNS]] + [row(**r) for r in RUN_ORDER]
    secs, _ = group_rows(rows, default_base_form({}, KIP_IN), KIP_IN)
    return next(s for s in secs if s.id == sid)


def test_input_row_labels_name_sheet_and_row(ran):
    _, wb, _ = ran
    got = [r["Input row"] for r in _results(wb).values()]
    assert got == ["Rect & I row 4", "Rect & I row 5", "Circular row 4", "Circular row 5"]


def test_blank_row_skipped_and_settings_units(tmp_path):
    p = str(tmp_path / "u.xlsx")
    xlsx_io.build_template(p)
    _fill(p, ROWS, {"unit_length": "ft"}, blank_gap=True)
    s = xlsx_io.run_workbook(p)
    assert s["errors"] == 0
    xl = _results(p)
    assert sorted(xl) == [4, 5, 6, 7]
    assert xl[5]["Input row"] == "Rect & I row 6"  # row 5 left blank in the input sheet
    ws = load_workbook(p)["Results"]
    mr = RH.index("Mr") + 1
    assert ws.cell(C.RESULTS_HEADER_ROW + 1, mr).value == "kip-ft"


def test_validation_error_row(tmp_path):
    p = str(tmp_path / "e.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [dict(RECT, fc="abc")])
    s = xlsx_io.run_workbook(p)
    assert s["errors"] == 1
    r = _results(p)[C.RESULTS_FIRST_DATA_ROW]
    assert r["Status"] == "ERROR" and "not a number" in r["Message"]
    assert "Rect & I row 4" in r["Message"]


def test_circular_sheet_error_names_circular_row(tmp_path):
    p = str(tmp_path / "c.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [RECT, dict(CIRC, circ_D=None)])
    s = xlsx_io.run_workbook(p)
    assert s["errors"] == 1
    r = _results(p)[C.RESULTS_FIRST_DATA_ROW + 1]
    assert r["Input row"] == "Circular row 4" and "Circular row 4" in r["Message"] and "D" in r["Message"]


def test_relative_project_path_is_next_to_workbook(tmp_path, monkeypatch):
    p = str(tmp_path / "r.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [RECT], {"project_path": "named.aashto.json"})
    monkeypatch.chdir(tmp_path.parent)
    s = xlsx_io.run_workbook(p)
    assert s["project"] == str(tmp_path / "named.aashto.json")


def test_locked_workbook_reported(tmp_path, monkeypatch):
    p = str(tmp_path / "l.xlsx")
    xlsx_io.build_template(p)
    real_open = open

    def fake_open(path, mode="r", *a, **k):
        if path == p and "+" in mode:
            raise PermissionError(13, "locked")
        return real_open(path, mode, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    with pytest.raises(xlsx_io.WorkbookLocked, match="close it"):
        xlsx_io.run_workbook(p)


def test_ui_buttons_wired():
    html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    assert 'onclick="runExcelBatch()"' in html and 'onclick="excelBatchTemplate()"' in html
    assert "pywebview.api.run_excel_batch()" in html and "applyProjectData(r.project)" in html
