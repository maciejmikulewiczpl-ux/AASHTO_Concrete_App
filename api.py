"""
pywebview JS↔Python bridge.
Exposes `calculate` and `calculate_pt` methods that the JS frontend calls.
"""
import json
import os
import time
import webview
import calc_engine
import biaxial
import mphi_engine
import pt_engine
import csi_import
import colshaft_demands
import colshaft_engine


class Api:
    def __init__(self):
        self._window = None  # set by app.py after create_window (private to avoid pywebview introspection issues)

    @property
    def window(self):
        return self._window

    @window.setter
    def window(self, value):
        self._window = value

    def calculate(self, inputs_json):
        """
        Called from JS: pywebview.api.calculate(JSON.stringify({inputs, demandRows, activeRow}))
        Returns JSON string with all results.
        """
        try:
            data = json.loads(inputs_json)
            raw_inputs = data["inputs"]
            demand_rows = data["demandRows"]
            active_row = data.get("activeRow", 0)
            results = calc_engine.calculate_all(raw_inputs, demand_rows, active_row)
            return json.dumps(results)
        except Exception as e:
            return json.dumps({"error": str(e)})

    def moment_curvature(self, payload_json):
        """JS: pywebview.api.moment_curvature(JSON.stringify({inputs, demandRows, activeRow, options}))
        options: model 'service' | 'confined' | 'sgs' | 'sdc', expected_concrete, expected_steel (default nominal),
        P_override (kip, + tension; blank/None = active row Ps).
        Uses Ms / Ps of the active demand row."""
        try:
            data = json.loads(payload_json)
            rows = data.get("demandRows") or [{}]
            idx = int(data.get("activeRow", 0) or 0)
            row = rows[idx] if 0 <= idx < len(rows) else rows[0]
            opts = data.get("options") or {}
            P_over = opts.get("P_override")
            use_over = P_over is not None and P_over != ""
            Ps = float(P_over) if use_over else float(row.get("Ps") or 0)
            res = mphi_engine.moment_curvature_section(
                data["inputs"], Ms=float(row.get("Ms") or 0), Ps=Ps,
                model=opts.get("model", "service"),
                expected_concrete=bool(opts.get("expected_concrete", False)),
                expected_steel=bool(opts.get("expected_steel", False)),
                materials=opts.get("materials"))
            res["Ps_source"] = "override" if use_over else "active row"
            return json.dumps(res)
        except Exception as e:
            return json.dumps({"error": str(e)})

    def calculate_pt(self, pt_inputs_json):
        """
        Called from JS: pywebview.api.calculate_pt(JSON.stringify({spans, ...loss params...}))
        Returns JSON string with tendon profile and loss summary.
        """
        try:
            inputs = json.loads(pt_inputs_json)
            result = pt_engine.compute_full_profile(inputs)
            return json.dumps(result)
        except Exception as e:
            return json.dumps({"error": str(e)})

    def biaxial_station(self, payload):
        try:
            data = json.loads(payload)
            at_station = biaxial.prepare_profile(data["inputs"], data["bars"], data["losses"])
            result = at_station(data["station"])
            return json.dumps(result, allow_nan=False)
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            return json.dumps({"error": str(exc)})

    def preview_geometry(self, payload):
        try:
            data = json.loads(payload)
            return json.dumps(biaxial.section_geometry(data["inputs"], data.get("bars")), allow_nan=False)
        except (KeyError, TypeError, ValueError) as exc:
            return json.dumps({"error": str(exc)})

    def biaxial_interaction(self, payload):
        try:
            data = json.loads(payload)
            section = biaxial.FlexuralSection(data["inputs"], data["bars"])
            mode = data["mode"]
            solvers = {"strength": section.interaction, "extreme": section.interaction,
                       "service": section.service, "nonlinear": section.nonlinear, "sgs": section.seismic}
            if mode not in solvers:
                raise ValueError("Select Strength, Extreme, Service, nonlinear or SGS curvature.")
            solve = solvers[mode]
            result = solve(data["pu"], data["m2"], data["m3"])
            return json.dumps(result, allow_nan=False)
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            return json.dumps({"error": str(exc)})

    def biaxial_rows(self, payload):
        """Evaluate concurrent loads without building a display surface per row."""
        try:
            data = json.loads(payload)
            sections = {}
            gross = {}
            layouts = {}
            at_station = None
            rows = []
            for row in data["rows"]:
                try:
                    mode = row["mode"]
                    station = row.get("station")
                    local = None
                    if station is not None:
                        if type(station) not in (int, float):
                            raise ValueError("Enter a numeric PT station in ft or leave it blank.")
                        if at_station is None:
                            at_station = biaxial.prepare_profile(data["strength"], data["bars"], data.get("losses"))
                        if station not in layouts:
                            layouts[station] = at_station(station)
                        local = layouts[station]
                    key = "extreme" if mode == "extreme" else "strength"
                    inputs = data[key]
                    if local:
                        inputs = dict(inputs, biaxialTendons=local["groups"])
                    if mode in biaxial.PT_STAGES:
                        if station not in gross:
                            gross[station] = biaxial.section_geometry(inputs, data["bars"])
                        check = biaxial.pt_fibre_check(inputs, gross[station], mode, row["p"], row["m2"], row["m3"])
                        rows.append(dict(check, profile=local))
                        continue
                    if mode not in ("strength", "extreme", "service"):
                        raise ValueError("Select a supported biaxial limit state.")
                    if (key, station) not in sections:
                        sections[key, station] = biaxial.FlexuralSection(inputs, data["bars"])
                    section = sections[key, station]
                    if mode == "service":
                        response = section.service(row["p"], row["m2"], row["m3"])
                        response["profile"] = local
                        rows.append({k: v for k, v in response.items() if k not in ("curve", "compressed", "strains")})
                        continue
                    result = section.interaction(row["p"], row["m2"], row["m3"], diagrams=False)
                    point = result["point"]
                    if point is None:
                        rows.append({"error": result["message"]})
                    else:
                        rows.append(dict(dc=result["dc"], m2=point["m2"], m3=point["m3"], phi=point["phi"],
                                         et=point["et"], c=point["c"], fy=result["fy"], beta=result["beta"],
                                         stress=result["stress"], displaced=point["displaced"],
                                         fps=point["fps"], initial=point["initial"], profile=local))
                except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
                    rows.append({"error": str(exc)})
            return json.dumps({"rows": rows}, allow_nan=False)
        except (KeyError, TypeError, ValueError) as exc:
            return json.dumps({"error": str(exc)})

    def save_project(self, project_json):
        """Preview projects cannot overwrite production project files."""
        try:
            result = self._window.create_file_dialog(
                dialog_type=webview.SAVE_DIALOG,
                save_filename='project.biaxial.json',
                file_types=('Biaxial Preview (*.biaxial.json)',)
            )
            if not result:
                return json.dumps({"cancelled": True})
            filepath = result if isinstance(result, str) else result[0]
            if not filepath.lower().endswith('.biaxial.json'):
                filepath += '.biaxial.json'
            json.loads(project_json)
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(project_json)
            return json.dumps({"path": filepath})
        except Exception as e:
            return json.dumps({"error": str(e)})

    def save_project_to_path(self, project_json, filepath):
        """Overwrite an existing project file without showing a dialog."""
        try:
            if not filepath or not os.path.isfile(filepath):
                return json.dumps({"error": "File not found: " + str(filepath)})
            if not filepath.lower().endswith('.biaxial.json'):
                return json.dumps({"error": "Save a separate .biaxial.json preview project first."})
            json.loads(project_json)
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(project_json)
            return json.dumps({"path": filepath})
        except Exception as e:
            return json.dumps({"error": str(e)})

    def load_project(self):
        """Open a file dialog and return the project JSON contents plus the filepath."""
        try:
            result = self._window.create_file_dialog(
                dialog_type=webview.OPEN_DIALOG,
                file_types=('Biaxial Preview (*.biaxial.json)', 'Import AASHTO Project (*.aashto.json)')
            )
            if not result:
                return json.dumps({"cancelled": True})
            filepath = result if isinstance(result, str) else result[0]
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
            data = json.loads(content)
            if 'version' not in data or 'sections' not in data:
                return json.dumps({"error": "Invalid project file: missing 'version' or 'sections'"})
            data['_filepath'] = filepath if filepath.lower().endswith('.biaxial.json') else None
            return json.dumps(data)
        except json.JSONDecodeError:
            return json.dumps({"error": "File is not valid JSON"})
        except Exception as e:
            return json.dumps({"error": str(e)})

    # ---- Excel batch (plain .xlsx) ----------------------------------------
    def excel_batch_template(self):
        """Save a blank batch workbook (Inputs / Settings / Results) via a Save As dialog."""
        try:
            from batch import xlsx_io
            result = self._window.create_file_dialog(
                dialog_type=webview.SAVE_DIALOG,
                save_filename='AASHTO_Batch.xlsx',
                file_types=('Excel Workbook (*.xlsx)',)
            )
            if not result:
                return json.dumps({"cancelled": True})
            filepath = result if isinstance(result, str) else result[0]
            if not filepath.lower().endswith('.xlsx'):
                filepath += '.xlsx'
            return json.dumps({"path": xlsx_io.build_template(filepath)})
        except Exception as e:
            return json.dumps({"error": str(e)})

    def _batch_progress_reporter(self, min_interval=0.1):
        """-> callable(dict) that pushes batch progress to the page (JS batchProgress(p)). Row updates are
        throttled to one per min_interval s; phase changes and the final row are always sent. Never raises."""
        last = [0.0]

        def report(p):
            now = time.monotonic()
            final = "phase" in p or p.get("done") == p.get("total")
            if not final and now - last[0] < min_interval:
                return
            last[0] = now
            try:
                if self._window is not None:
                    self._window.evaluate_js("window.batchProgress && batchProgress(%s)" % json.dumps(p))
            except Exception:
                pass
        return report

    def run_excel_batch(self):
        """Pick a batch workbook, run every row, write its Results sheet and project file.
        Returns {summary, workbook, project} where project is the written project data (or null)."""
        try:
            from batch import xlsx_io
            result = self._window.create_file_dialog(
                dialog_type=webview.OPEN_DIALOG,
                file_types=('Excel Workbook (*.xlsx)',)
            )
            if not result:
                return json.dumps({"cancelled": True})
            filepath = result if isinstance(result, str) else result[0]
            summary = xlsx_io.run_workbook(filepath, self._batch_progress_reporter(), biaxial=True)
            project = None
            if summary.get("project"):
                with open(summary["project"], 'r', encoding='utf-8') as f:
                    project = json.load(f)
                project['_filepath'] = summary["project"]
            return json.dumps({"summary": summary, "workbook": filepath, "project": project})
        except Exception as e:
            return json.dumps({"error": str(e)})

    # ---- Column on Shaft ------------------------------------------------
    def parse_csi(self, payload_json):
        """
        Called from JS: pywebview.api.parse_csi(JSON.stringify({paste, units}))
        Returns a JSON summary of the parsed CSi frame-forces table:
        {cases, frames, units, warnings, n_envelope, n_rows}.
        """
        try:
            data = json.loads(payload_json)
            pr = csi_import.parse_csi_frame_forces(data.get("paste") or "", data.get("units"))
            cats = {}
            counts = {}
            case_frames = {}    # 2026-10-20: frames per case (UI: P_dead required?)
            for r in pr.rows:
                counts[r.case] = counts.get(r.case, 0) + 1
                case_frames.setdefault(r.case, set()).add(r.frame)
            for c in pr.cases:
                cats[c] = colshaft_demands.default_case_category(c)
            frames = []
            for f in pr.frames:
                frames.append({
                    "name": f,
                    "height_in": colshaft_demands.column_height_in(pr.rows, [f]),
                    "n_rows": sum(1 for r in pr.rows if r.frame == f),
                    "base_end_guess": colshaft_demands.detect_base_end(pr.rows, [f], None, cats),
                })
            return json.dumps({
                "cases": [{"name": c, "count": counts.get(c, 0), "default_category": cats[c],
                           "frames": sorted(case_frames.get(c, ()))}
                          for c in pr.cases],
                "frames": frames,
                "units": pr.units,
                "warnings": list(pr.warnings),
                "n_envelope": pr.n_envelope,
                "n_rows": len(pr.rows),
            }, allow_nan=False)
        except Exception as e:
            return json.dumps({"error": str(e)})

    def run_colshaft(self, payload_json):
        """
        Called from JS: pywebview.api.run_colshaft(JSON.stringify(payload))
        Runs the whole Column-on-Shaft design; payload/result schema in
        colshaft_engine.run_colshaft.  Synchronous (pywebview runs it off the UI thread).
        """
        try:
            payload = json.loads(payload_json)
            return json.dumps(colshaft_engine.run_colshaft(payload), allow_nan=False)
        except Exception as e:
            return json.dumps({"error": str(e)})
