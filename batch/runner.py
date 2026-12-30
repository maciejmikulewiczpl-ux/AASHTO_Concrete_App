"""Batch run loop: Inputs/Settings TSV -> engine per (section, load row) -> Results TSV + project.

Each demand row is run as the app's ACTIVE row (calculate_all(inputs, all_rows, i)), because the
detailed flexure / shear / torsion blocks exist only for the active row — this is what the app
shows when the user clicks that row. Every value written comes from the engine result dicts; the
batch layer only selects (shear method) and forms the D/C ratios the app's table shows.
"""
from __future__ import annotations

import math
import os
import traceback

import calc_engine
import mphi_engine
from batch.columns import INPUT_COLUMNS, INPUT_FIRST_DATA_ROW, RESULT_COLUMNS, unit_label
from batch.form import from_engine
from batch.inputs import extreme_inputs, inputs_from_form
from batch.project import build_project, state_from_form, write_project
from batch.sheet_io import INPUT_UNITS, default_base_form, group_rows, parse_settings, read_tsv


def _get(ctx: dict, path: str):
    cur = ctx
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _dc(demand: float, capacity) -> float | str | None:
    """setDC (index.html ~3000): 0/0 -> blank, capacity 0 -> 'inf'."""
    if capacity is None:
        return None
    if capacity == 0 and demand == 0:
        return None
    if capacity == 0:
        return "inf"
    return abs(demand) / abs(capacity)


def _fmt(v, kind: str, units: dict) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        if not math.isfinite(v):
            return "inf" if v > 0 else ("-inf" if v < 0 else "")
        if kind not in ("text", "dimensionless") and not kind.startswith("fixed:"):
            v = from_engine(v, kind, units)
        return format(v, ".10g")
    return str(v).replace("\t", " ").replace("\r", " ").replace("\n", " ")


def _crack_dc(rr):
    if rr.get("serviceError"):
        return None
    if "crackDC" in rr:
        return _num(rr["crackDC"])
    s, lim = _num(rr.get("crackS")), _num(rr.get("crackSlim"))
    if not rr.get("crackApplies") or s is None or lim is None:
        return None
    return math.inf if lim <= 0 else s / lim


# Limit state of a row (CSI route): strength / extreme rows run flexure / shear / torsion only (extreme rows
# with the Extreme Event overlay, batch.inputs.extreme_inputs), service rows crack control only. None (the
# 'Rect & I' sheet, the TSV route) = strength + service, as before.
STRENGTH, EXTREME, SERVICE = "Strength", "Extreme", "Service"
_MPHI_AT_MS = ("mphi.service.Ieff", "calc.mphi_Ieff_Ig_service", "mphi.service.EI")
_MPHI_AT_MU = ("mphi_u.service.Ieff", "calc.mphi_Ieff_Ig_Mu")
_HIDDEN = {
    STRENGTH: {c.source for c in RESULT_COLUMNS if c.group == "Crack control / service"} | set(_MPHI_AT_MS),
    SERVICE: {c.source for c in RESULT_COLUMNS if c.group in ("Flexure", "Shear", "Torsion")} | set(_MPHI_AT_MU),
}
_HIDDEN[EXTREME] = _HIDDEN[STRENGTH]
_STRENGTH_LIKE = (STRENGTH, EXTREME)


def _calc_fields(res, rr, mp, demand, method, status_parts, limit=None):
    k = calc_engine.SHEAR_METHODS[method]
    sh = res.get("shear", {})
    flex = res.get("flexure", {})
    vr = rr.get(f"Vr{k}")
    calc = {"shear_method": method, "Vr": vr,
            "dv_method": flex.get("dv_method", "moment"),
            "dv_moment": flex.get("dv_moment", sh.get("dv")),
            "beta": sh.get(f"bt{k}"), "theta": sh.get(f"th{k}"),
            "Vc": sh.get(f"Vc{k}"), "Vs": sh.get(f"Vs{k}"),
            "long_dc": rr.get(f"long_dc_{k}"), "long_ok": rr.get(f"long_ok_{k}"),
            "dc_M": "inf" if rr.get("pmOutside") else
                    _dc(demand["Mu"], abs(rr["Mr"]) if rr.get("Mr") is not None else None),
            "dc_V": _dc(demand["Vu"], vr),
            "dc_T": _dc(demand["Tu"], rr.get("Tr")) if rr["torsionConsider"] else None,
            "dc_crack": _crack_dc(rr),
            "Pu": demand["Pu"], "Mu": demand["Mu"], "Vu": demand["Vu"], "Tu": demand["Tu"], "Tr": rr.get("Tr"),
            "Ps": demand["Ps"], "Ms": demand["Ms"]}
    # φ at Pu from the P-M state at Pu; Mn at Pu = Mr/φ so that Mr = φ·Mn holds exactly on the sheet
    # (φ and Mn interpolated separately differ from the interpolated Mr by up to ~0.02% in the transition zone).
    eq = (res.get("flexure") or {}).get("pm_eq") or {}
    phi = eq.get("phi")
    if isinstance(phi, (int, float)) and phi > 0 and rr.get("Mr") is not None:
        calc["phi_Pu"] = phi
        calc["Mn_Pu"] = abs(rr["Mr"]) / phi
    notes = []
    if not mp.get("available", False):
        notes.append(mp.get("reason", "M-phi not available"))
    if mp.get("service_error"):
        notes.append(mp["service_error"])
    notes += mp.get("notes", [])
    calc["mphi_note"] = "; ".join(notes)
    svc = mp.get("service") or {}
    if svc.get("Ieff") is not None and mp.get("Ig"):
        calc["mphi_Ieff_Ig_service"] = svc["Ieff"] / mp["Ig"]
    if limit == SERVICE:
        calc.update(dc_M=None, dc_V=None, dc_T=None, long_dc=None, long_ok=None)
    elif limit in _STRENGTH_LIKE:
        calc["dc_crack"] = None
    for key in ("dc_M", "dc_V", "dc_T"):
        v = calc[key]
        if v == "inf" or (isinstance(v, float) and v > 1.0):
            status_parts.append(key)
    if limit != SERVICE:
        if rr.get("pmOutside"):
            status_parts.append("flexure NG: (Pu, Mu) beyond the opposite side of the P-M diagram")
        elif rr.get("flexStatus") in ("NG", "MIN"):
            status_parts.append("flexure " + rr["flexStatus"])
    if limit not in _STRENGTH_LIKE and rr.get("crackStatus") == "NG":
        status_parts.append(rr.get("serviceError") or "crack control")
    if limit not in _STRENGTH_LIKE and rr.get("crackFssOver") and "crackDC" not in rr:
        calc["warning"] = "Warning: fss > 0.6·fy (5.6.7 limit; not counted as NG)"
    if limit != SERVICE and rr.get("shearStatus") == "NG":
        if k == 1 and not sh["m1_applicable"]:
            status_parts.append("Simplified shear not applicable: " + sh["m1_na_reason"])
        else:
            status_parts.append("shear (engine)")
    return calc


def _run_section(sec, units, run, limits=None, on_row=None):
    """-> list of per-row contexts {res, row, mphi, calc}. Raises on engine failure.

    Each row is run alone (calculate_all(inputs, [row], 0)): the engine's row results depend only on
    that row, so this equals the app's active-row result and avoids an all-rows loop per row
    (O(n^2) for sections with hundreds of load cases). M-phi results are cached per section on their
    exact (moment, axial) inputs. limits: per demand row, STRENGTH / SERVICE / None (both).
    on_row(limit): optional, called before each row is run (progress reporting)."""
    inputs = inputs_from_form(sec.form, units)
    inputs["shear_method"] = run["shearCapacityMethod"]
    rows = [dict(d, Vp=0, x=None, dp=None, fpe=None, load_case="service_I_full") for d in sec.demands]
    limits = limits or [None] * len(rows)
    m = run["mphi"]
    cache: dict = {}

    def mphi(Ms, Ps):
        key = (Ms, Ps)
        if key not in cache:
            try:
                cache[key] = mphi_engine.moment_curvature_section(
                    inputs, Ms=Ms, Ps=Ps, model=m["model"],
                    expected_concrete=m["expected_concrete"], expected_steel=m["expected_steel"])
            except Exception as e:
                cache[key] = e
        if isinstance(cache[key], Exception):
            raise cache[key]
        return cache[key]

    out = []
    inputs_x = extreme_inputs(inputs) if EXTREME in limits else None
    for demand, limit in zip(rows, limits):
        if on_row:
            on_row(limit)
        res = calc_engine.calculate_all(inputs_x if limit == EXTREME else inputs, [demand], 0)
        rr = res["row_results"][0]
        skip_ms = not run.get("ieff_at_ms", True) and bool(demand["Ms"] or demand["Ps"])
        try:
            mp = mphi(0.0, 0.0) if skip_ms else mphi(demand["Ms"], demand["Ps"])
        except Exception as e:  # M-phi problems are notes, never a section failure
            mp = {"available": False, "reason": f"M-phi failed: {e}"}
        if not mp.get("available", False):
            mp = {"available": False, "reason": mp.get("reason", "")}
        ref = mp  # section M-phi (availability, Ig) for Ieff at Mu
        if skip_ms:  # Settings 'Ieff at Ms' = FALSE: no curve at this row's Ms / Ps (crack control unaffected)
            mp = {"available": False, "reason": "Ieff at Ms switched off (Settings)"}
        mp_u = (_mphi_at_mu(demand, mphi) if ref.get("available") and run.get("ieff_at_mu", True)
                and limit != SERVICE else {})
        parts = []
        calc = _calc_fields(res, rr, mp, demand, run["shearCapacityMethod"], parts, limit)
        calc["limit_state"] = limit
        if limit in _STRENGTH_LIKE:
            if calc["long_dc"] is not None:
                # Net compression requires no tensile steel.
                calc["long_dc"] = max(0.0, calc["long_dc"])
            if run[f"long_{limit.lower()}"]:
                if calc["long_dc"] is None or calc["long_ok"] is None:
                    parts.append("longitudinal steel unavailable for selected shear method")
                elif not calc["long_ok"]:
                    equation = "5.7.3.6.3-1" if rr["torsionConsider"] else "5.7.3.5-1"
                    parts.append(f"longitudinal steel ({equation})")
        ieff_u = (mp_u.get("service") or {}).get("Ieff")
        if ieff_u is not None and ref.get("Ig"):
            calc["mphi_Ieff_Ig_Mu"] = ieff_u / ref["Ig"]
        if mp_u.get("error"):
            calc["mphi_note"] = "; ".join(x for x in (calc["mphi_note"], mp_u["error"]) if x)
        calc["status"] = "NG" if parts else "OK"
        calc["message"] = ("Not satisfied: " + ", ".join(parts)) if parts else ""
        if calc.get("warning"):
            calc["message"] = "; ".join(x for x in (calc["message"], calc["warning"]) if x)
        if not skip_ms and demand["Ms"] and not mp.get("service"):
            reason = mp.get("service_error") or mp.get("reason") or "No service equilibrium"
            calc["message"] = "; ".join(x for x in (calc["message"], "Ieff at Ms: " + reason) if x)
        if mp_u.get("error"):
            calc["message"] = "; ".join(x for x in (calc["message"], "Ieff at Mu: " + mp_u["error"]) if x)
        row_ctx = dict(rr)
        if "crackDC" in rr and not rr.get("serviceError"):
            row_ctx["crackStatus"] = rr["crackGoverning"]
        if row_ctx.get("Mr") is not None:
            row_ctx["Mr"] = abs(row_ctx["Mr"])
        if not row_ctx.get("crackApplies") or rr.get("serviceError"):
            row_ctx["crackSlim"] = None
        out.append({"res": res, "row": row_ctx, "mphi": mp, "mphi_u": mp_u, "calc": calc})
    return out


def _mphi_at_mu(demand, mphi) -> dict:
    """Secant stiffness at the factored demand (Mu with Pu); {} when Mu = 0. mphi(M, P) -> M-phi result."""
    if not demand["Mu"]:
        return {}
    try:
        r = mphi(demand["Mu"], demand["Pu"])
    except Exception as e:
        return {"error": f"M-phi at Mu failed: {e}"}
    if not r.get("available", False):
        return {"error": f"M-phi at Mu: {r.get('reason', 'not available')}"}
    if r.get("service_error"):
        return {"error": r["service_error"].replace("Ms", "Mu")}
    return {"service": r.get("service")}


def _num(v) -> float | None:
    if v == "inf":
        return math.inf
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _crack_ratio(ctx):
    return _num(ctx["calc"].get("dc_crack"))


# Measures that pick the governing rows kept in the project ("Project rows = governing").
GOVERNING_MEASURES = (
    ("flexure", lambda c: _num(c["calc"].get("dc_M"))),
    ("shear", lambda c: _num(c["calc"].get("dc_V"))),
    ("torsion", lambda c: _num(c["calc"].get("dc_T"))),
    ("crack control", _crack_ratio),
    ("longitudinal steel", lambda c: _num(c["calc"].get("long_dc"))),
)


def governing_rows(entries) -> set:
    """entries: (row_no, group, ctx) in input order -> row numbers to keep in the project: per group the
    first row with the largest value of each GOVERNING_MEASURES measure, plus every NG row."""
    keep, best = set(), {}
    for row_no, group, ctx in entries:
        if ctx["calc"].get("status") == "NG":
            keep.add(row_no)
        for name, measure in GOVERNING_MEASURES:
            v = measure(ctx)
            if v is not None and ((group, name) not in best or v > best[(group, name)][0]):
                best[(group, name)] = (v, row_no)
    return keep | {r for _, r in best.values()}


def _worst_row(pairs) -> int:
    """Row with the largest value of any governing measure (the first row when none has one)."""
    def score(ctx):
        vals = [v for v in (m(ctx) for _, m in GOVERNING_MEASURES) if v is not None]
        return max(vals) if vals else -math.inf
    return max(pairs, key=lambda p: score(p[1]))[0]


def _apply_flex_limit(calc: dict, lim: float) -> None:
    """User D/C limit for flexure (Excel Frame Map, e.g. 0.86 when moment magnification is checked outside
    the batch): the D/C stays the calculated value; a Strength / Extreme row above the limit is NG."""
    calc["dc_M_limit"] = lim
    v = _num(calc.get("dc_M"))
    if v is None or v <= lim or v > 1.0:  # above 1.0 the row is already NG for flexure
        return
    note = f"flexure D/C {v:.3f} > limit {lim:.3f} (Frame Map)"
    msg = calc.get("message") or ""
    if calc.get("status") == "NG" and msg.startswith("Not satisfied: "):
        calc["message"] = "Not satisfied: " + note + ", " + msg[len("Not satisfied: "):]
    else:
        calc["message"] = "; ".join(x for x in ("Not satisfied: " + note, msg) if x)
    calc["status"] = "NG"


def _write_progress(path, text):
    if not path:
        return
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    except OSError:
        pass


def run_batch(inputs_tsv: str, settings_tsv: str, results_tsv: str, progress_path: str | None = None,
              default_project_path: str | None = None) -> dict:
    lines, summary = run_rows(read_tsv(inputs_tsv), read_tsv(settings_tsv), progress_path, default_project_path)
    with open(results_tsv, "w", encoding="utf-8", newline="") as fh:
        fh.write("\r\n".join("\t".join(x) for x in lines) + "\r\n")
    return summary


def run_rows(rows: list[list[str]], settings_rows: list[list[str]], progress_path: str | None = None,
             default_project_path: str | None = None,
             groups: dict[int, str] | None = None,
             limit_states: dict[int, str] | None = None,
             progress=None,
             flex_limits: dict[int, float] | None = None) -> tuple[list[list[str]], dict]:
    """Inputs rows (header + data, as strings) and Settings rows -> (Results lines, summary).
    Results lines: header, units, then one line per input data row (blank rows stay blank).
    groups: {input row number: bent label} for 'Project rows = governing' (default: the Section ID).
    limit_states: {input row number: STRENGTH / SERVICE}; such a row runs and shows only that limit
    state's checks (other rows: both).
    progress: optional callable(dict) called before each demand row is run with
    {done, total, section, limit} (limit: Strength / Extreme / Service / 'Strength + Service'),
    and once at the end with done == total.
    flex_limits: {input row number: D/C limit for flexure (< 1.0)} on Strength / Extreme rows; a row whose
    D/C flexure exceeds it is NG (the D/C itself is unchanged)."""
    limit_states = limit_states or {}
    flex_limits = flex_limits or {}
    settings_form, units, run = parse_settings(settings_rows)  # units: Results display only
    sections, errors = group_rows(rows, default_base_form(settings_form, INPUT_UNITS), INPUT_UNITS)

    by_row: dict[int, dict] = {}
    row_errors: dict[int, list[str]] = {}
    bad_ids: dict[str, list[str]] = {}
    for e in errors:
        row_errors.setdefault(e.row, []).append(e.message)
        if e.section_id:
            bad_ids.setdefault(e.section_id, []).append(e.message)

    ran = {}
    total = sum(len(sec.demands) for sec in sections)
    done = 0
    for n, sec in enumerate(sections, 1):
        _write_progress(progress_path, f"{n}/{len(sections)} {sec.id}")
        start = done

        def on_row(limit, sec=sec):
            nonlocal done
            if progress:
                progress({"done": done, "total": total, "section": sec.id,
                          "limit": limit or "Strength + Service"})
            done += 1
        try:
            ctxs = _run_section(sec, INPUT_UNITS, run, [limit_states.get(rn) for rn in sec.row_numbers], on_row)
        except Exception as e:
            done = start + len(sec.demands)
            msg = f"engine error: {e}"
            bad_ids.setdefault(sec.id, []).append(msg)
            traceback.print_exc()
            continue
        for row_no, ctx in zip(sec.row_numbers, ctxs):
            if row_no in flex_limits and ctx["calc"].get("limit_state") in _STRENGTH_LIKE:
                _apply_flex_limit(ctx["calc"], flex_limits[row_no])
            by_row[row_no] = ctx
        ran[sec.id] = (sec, list(zip(sec.row_numbers, ctxs)))

    keep = None
    if run.get("project_rows") == "governing":
        groups = groups or {}
        keep = governing_rows((rn, groups.get(rn) or sid, ctx) for sid, (_, pairs) in ran.items()
                              for rn, ctx in pairs)
    states = {}
    n_project_rows = 0
    for sid, (sec, pairs) in ran.items():
        # Extreme rows go to the project as the page's Extreme demands (PuE..TuE), Strength cells 0
        demands = [dict(d, Pu=0, Mu=0, Vu=0, Tu=0, PuE=d["Pu"], MuE=d["Mu"], VuE=d["Vu"], TuE=d["Tu"])
                   if limit_states.get(rn) == EXTREME else d for d, rn in zip(sec.demands, sec.row_numbers)]
        if keep is not None:
            kept = {rn for rn, _ in pairs if rn in keep} or {_worst_row(pairs)}
            demands = [d for d, (rn, _) in zip(demands, pairs) if rn in kept]
        n_project_rows += len(demands)
        states[sid] = state_from_form(sec.form, demands, INPUT_UNITS)

    # Output: one line per input data row, same order; blank lines stay blank.
    id_idx = next((i for i, h in enumerate(rows[0]) if h.strip().lower() ==
                   INPUT_COLUMNS[0].header.lower()), 0) if rows else 0
    header = [c.header for c in RESULT_COLUMNS]
    lines = [header, [unit_label(c.kind, units) if c.kind != "text" else "" for c in RESULT_COLUMNS]]
    n_rows = n_err = 0
    for i, r in enumerate(rows[1:]):
        row_no = INPUT_FIRST_DATA_ROW + i
        if all(not c.strip() for c in r):
            lines.append([""] * len(header))
            continue
        n_rows += 1
        sid = r[id_idx].strip() if id_idx < len(r) else ""
        ctx = by_row.get(row_no)
        if ctx is None or sid in bad_ids:
            n_err += 1
            msgs = row_errors.get(row_no) or bad_ids.get(sid) or ["not run"]
            ctx = {"calc": {"status": "ERROR", "message": "; ".join(msgs)}}
        ctx["calc"]["section_id"] = sid
        ctx["calc"]["input_row"] = str(row_no)
        hide = _HIDDEN.get(ctx["calc"].get("limit_state"), ())
        lines.append(["" if c.source in hide else _fmt(_get(ctx, c.source), c.kind, units)
                      for c in RESULT_COLUMNS])

    summary = {"sections": len(sections) + len({e.section_id for e in errors if e.section_id} - {s.id for s in sections}),
               "rows": n_rows, "errors": n_err, "project": None, "project_error": "",
               "project_rows": n_project_rows}
    project_path = run.get("project_path") or default_project_path
    if states and project_path:
        run_opts = {"shearCapacityMethod": run["shearCapacityMethod"], "mphi": run["mphi"]}
        try:
            summary["project"] = write_project(project_path, build_project(states, INPUT_UNITS, run_opts),
                                               run["overwrite_project"])
        except (OSError, FileExistsError) as e:
            summary["project_error"] = f"Project file not written: {e}" if not isinstance(
                e, FileExistsError) else f"Project file not written: file exists ({project_path})"
    _write_progress(progress_path, f"{len(sections)}/{len(sections)} done")
    if progress:
        progress({"done": total, "total": total, "section": "", "limit": ""})
    return lines, summary
