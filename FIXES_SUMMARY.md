# AASHTO Concrete App - Recent Fixes & Testing Guide

---

## Crack-control fss by strain compatibility under Ms + Ps — 2026-12-09

User request + decisions 2026-12-09. "Actual" crack-control fss for non-prestressed sections now comes from the moment-curvature fibre engine (`mphi_engine.service_strain_state`, via `calc_engine.service_state`): plane sections, linear concrete in compression, no concrete tension, all bars (incl. compression steel and every multi-row layer), N = Ps and M = Ms about the gross centroid solved together. Before, Ps was superposed on the pure-bending cracked section with the neutral axis fixed, which under-predicted fss under compression (24×36 in, 6 #9, Ms = 3000 kip-in: −6 % at Ps = −100 kip; Ps = −300 kip gave no tension where the exact value is 1.74 ksi) and ignored compression steel and extra multi-row layers. Reused the existing engine rather than adding a solver (user's call); results match an independent closed form to 2e-4 (fibre discretisation, 160 strips). Unchanged: c_cr / Icr / Ieff (pure-bending cracked section, Ma = Ms + Ps·(h/2 − c_cr)), the capped 0.6·fy mode, and prestressed sections (superposition kept; crack control there is normally governed by the 5.9.2.3 stress limits). New result key `c_serv` (neutral axis under Ms + Ps) drives the service-stress diagram and per-layer strains. Rect/I golden baseline regenerated after a value-by-value review (only fss, curvature, strain, s_crack_actual / crackSlim and breakdown text changed; Ieff unchanged). Tests: `tests/test_service_fss.py`.

## Circular sections: bundle orientation, batch ρ and clear-spacing columns, Circular band label — 2026-12-09 (D-C7)

- Bundle orientation per ring (`circ_orient1` / `circ_orient2`, "tangential" default = previous model, "radial" = stacked toward the centre; user decisions 2026-12-09, D-C7): `circ_engine._bundle_centroid_offset` / `_bundle_width`, mirrored by `circBundleGeom` / `circLayoutJS` in index.html (Section Definition selects, drawing, info line, report text) and by the batch columns "Ring 1 / Ring 2 bundle orientation". Without the key results are unchanged.
- Batch Circular sheet: calculated columns at the right end — ρ ring 1 / ring 2 / total (As/Ag) and s clear ring 1 / ring 2 (chord clear distance, shaded red below max(1.5·d<sub>eq</sub>, 1.5·ag, 1.5 in)); ignored by the reader; added to older workbooks on the next run. Formula values cross-checked against circ_engine with an Excel formula engine (28 values, tangential / radial, ring 2 on / off, no hoop).
- Batch Circular sheet: Cover now sits in the "Circular" group band (cell E1 showed "Rect / I geometry"); older sheets have the stray label cleared on the next run.
- Crack-control dc (circular) now runs to the centre of the closest individual bar — for bundles the outermost bar — per the §5.6.7 definition (user decision 2026-12-09); before, it ran to the bundle centroid (3-bar tangential bundles: dc was larger by db·√3/6). Single bars unchanged. Strength, φ and service stress stay on the lumped centroid model.
- Tests: `tests/test_circular.py::test_radial_bundle_orientation`, `::test_crack_dc_to_outermost_bar_of_bundle`, `::test_app_bundle_orientation_wired`, `tests/test_batch_xlsx.py::test_circular_sheet_band_and_calculated_columns`, parity case `circ_radial_bundles` (node).

## Excel batch: expected steel yield for flexure + φ Extreme Event note — 2026-12-09 (BT4)

User request + decisions 2026-12-09: Settings row "Flexure: expected steel yield" (`flex_exp_s`, default FALSE). TRUE sends `fy_flex = 68/60·fy` (`mphi_engine.FYE_RATIO`) to the engine; `calc_engine.fy_flex(I)` feeds it to Mn, Mr, the P–M curve and Pn,max (rect/I and circular). ε<sub>cl</sub>/ε<sub>tl</sub>, crack control (0.6·fy) and the Eq. 5.7.3.6.3-1 longitudinal check keep the specified fy. When TRUE the Mn breakdown and the Results notes say so. Without `fy_flex` results are unchanged (`test_rect_i_unchanged` passes untouched). The "Override φf" / "Override φc" Settings rows now carry a note: Extreme Event φ = 1.0 per Art. 1.3.2.1 as quoted in Art. 5.12.5.3.4b (verified in the BDS-10 Ch. 5 text), except columns in Seismic Zones 2–4 (Art. 5.5.5.2 → 5.11.3 / 5.11.4.1.2). Older workbooks: the run appends missing Settings rows and fills empty notes. Same option in the app (user request 2026-12-09): Materials tab checkbox "Flexure: expected yield" (`flex_exp_s`) → `gatherInputs` / `buildInputsFromState` send `fy_flex`; saved and restored with the section state; `batch/project.py` writes it so a batch project opens with the same results. Tests: `tests/test_fy_flex.py`, `tests/test_batch_xlsx.py::test_flexure_expected_yield_setting`, parity case `flexure_expected_yield` (node).

## Excel batch: workbook with links to another workbook would not open after the run — 2026-12-09

A batch workbook whose CSI Forces formulas reference another workbook (e.g. the extractor results file) ran without errors but Excel could not open it afterwards. openpyxl 3.1.5 keeps only the first relationship of each external-link part, but Excel can write several (seen with OneDrive paths) and point `<externalBook r:id>` at a later one, so the re-saved file had a dangling `r:id`. `batch/xlsx_io._relink_external_books` (called in `write_results`) re-attaches each link to the relationship its `externalBook` references, or aligns the id with the kept relationship when the file was already saved with the mismatch. Pinned by `tests/test_batch_xlsx.py::test_external_link_relationship_survives_run`.

## Crack control: actual bar spacing vs Eq. 5.6.7-1, 0.8 fr scope, single bar — 2026-12-04 (F5b, D-C1)

The crack-control status never compared the actual spacing of the layer closest to the tension face with the
Eq. 5.6.7-1 limit (rect/I single section and rows; circular showed it as information only). Now, for all sections:
5.6.7 applies where the gross-section service tension exceeds 0.8 fr (with Ps and prestress); then NG if
s > s_crack (selected fss mode, rows included), fss > 0.6 fy or s_crack ≤ 0. Layer and dc are taken on the Ms side
(rows mixed the Mu-side bar with the Ms-side stress); multi-row uses the row nearest the tension face; one bar →
s = width of the tension face (judgement). `calc_engine.crack_layer`, `crack_applies`. Golden: 60 row statuses
OK → NG, 35 dc corrections. Pinned `tests/test_crack_mode.py`.

---

## Vp option and vu sign fix — 2026-12-04 (M7)

New project option `vp_mode` (Inputs → Checks; Excel batch Settings): "Considered — resisting (beneficial)" (default, as
before) or "Ignored (Vp = 0)" in every shear check (`calc_engine.vp_effective`, rect/I and circular, active section and
rows). AASHTO 5.7.3.3: Vp is positive if resisting; a detrimental Vp must be entered as a negative value in that row
("Ignored" is not enough there). Fixed vu = |Vu − φVp|/(φ bv dv) to use |Vu| (CB5.2), was signed Vu (s_max threshold,
Method 3 vu/f'c). Golden values unchanged. Pinned `tests/test_shear_methods.py::test_m7_*`.

---

## Seismic M–φ presets per code: AASHTO SGS 3rd Ed. and Caltrans SDC 2.1 — 2026-12-04 (MP2)

`mphi_engine` now has two seismic presets selectable in the M–φ tab / Excel batch (`sgs`, `sdc`), each with the
expected materials of its code (SGS Table 8.4.2-1 incl. A615 Gr 60; SDC Table 3.3.3-1 incl. A706 Gr 80, Table 3.3.6-1
f′ce ≥ 5 ksi and Ec Eq. 3.3.6-1). Both idealise through FIRST REINFORCING BAR YIELD with equal areas BEYOND it
(SGS 8.5 / SDC 5.3.6.3) and take εsuR from the extreme tension bar. Service and generic confined models unchanged.
Open points in OPEN_VERIFICATION_ITEMS MP4.

---

## Appendix B5: below-range values use the first row/column — 2026-12-04 (B5-LB)

Reverses the lower-bound part of D19 (user decision). Tables B5.2-1/-2 label the first row/column "≤ 0.075",
"≤ −0.20", "≤ 5" and CB5.2 applies a cell over a range of values, so `lookup_b5` now uses the first
row/column below the printed range (with a `note`, shear key `b5_table_note`). Values above the tables
still make Method 3 "not applicable". Golden: 37 active sections and 580 rows gain a Method 3 result;
no status changed. Pinned `tests/test_shear_methods.py::test_b5lb_*`. Do not restore the D19 lower bounds.

---

## Circular PT flexure by strain compatibility — 2026-12-04 (C10)

`circ_engine._flex_state` replaced fps = fpu(1 − k·c/dp) (§5.6.3.1.1, rectangular/flanged only) with strain
compatibility (§5.6.3.2.4), the same tendon model as the circular P-M curve: εp = fpe/Ep + 0.003(dp − c)/c,
fps = min(|εp|·Ep, fpy). A tendon above the NA now stays in the equilibrium (it was dropped, which was
unconservative: D = 36 in, dp = 6 in: Mr 9818 → 9591 kip-in). Single-section Mr = P-M curve at P = 0 (≤ 0.2 %).
fpe must be entered: with fpe = 0 the tendon stress comes from the flexural strain only. Removed from
`CIRC_UNVERIFIED`. Pinned `tests/test_circular.py::test_c10_*`.

---

## Effective moment of inertia: BDS-10 Table 5.6.3.5.2a-1 — 2026-12-04 (IE1, IE2)

- **IE1:** Service I<sub>eff</sub> now follows BDS-10 Table 5.6.3.5.2a-1 (Bischoff & Scanlon; table image supplied by
  the user) instead of Branson's cubic: I<sub>e</sub> = I<sub>g</sub> for M<sub>a</sub> ≤ (2/3)M<sub>cr</sub>, else
  I<sub>e</sub> = I<sub>cr</sub> / [1 − ((2/3)M<sub>cr</sub>/M<sub>a</sub>)²(1 − I<sub>cr</sub>/I<sub>g</sub>)], M<sub>cr</sub> = f<sub>r</sub>I<sub>g</sub>/y<sub>t</sub>
  (Eq. 5.6.3.5.2a-1). `calc_engine.ieff_table`, used by rect/I and `circ_engine`. Panels and report §13.3 relabelled;
  the report no longer cites the non-existent "Eq. 5.6.3.5.2-1". Golden: only 20 `flexure.Ieff` values changed, all
  lower (0.38–0.95×); baseline regenerated after review.
- **IE2:** prestressed sections — I<sub>eff</sub> = I<sub>g</sub> when the Service III tension check passes
  (Art. 5.6.3.5.2a: "may be calculated based on I<sub>g</sub>"), else `None` shown as "n/a — cracked-section analysis
  needed". `calc_engine.ieff_with_prestress`, new flexure keys `Ieff_basis` / `Ieff_srv3`. Golden values unchanged
  (all 60 PT cases pass Service III); baseline regenerated for the new keys.
- Pinned `tests/test_aashto_ch5_verified.py::test_ie1_*`, `test_ie2_*`.

---

## Display units ≠ kip/in: PT path and saved-state demand rows — 2026-12-04 (BT3)

Only affected the app when the display units were not kip/in. BT3 as first logged (f<sub>pe</sub> /
f′<sub>ci</sub> sent raw) was not a defect: `fpe_input`, `pt_fci`, `pt_fci_chk` are fixed-ksi fields
(never unit-switched). The defects found and fixed in `index.html`:

- `pt_H` (humidity, %) was listed in `INPUT_FIELD_KINDS` as a length → 70 % became 5.83 "ft" and was
  sent to `pt_engine` as H. Removed from the map (and from the batch mirror `batch/form.py`).
- `runPtCalc` sent h, b, E<sub>p</sub>, f′c, w<sub>c</sub>, f<sub>pj</sub> in display units (now `VE()`);
  `syncApsToTab` built A<sub>ps</sub> (fixed in²) from the display strand area; PT parabola defaults and the
  tendon chart used the display depth (`_secDepthUI` now returns in).
- `pushPtToRow` wrote the profile's d<sub>p</sub> (in), f<sub>pe</sub> (ksi), V<sub>p</sub> (kip) into display-unit
  demand cells / `dp_input` unconverted, and looked up the profile at the raw x. User decision: x stays
  in the display length unit and is converted to ft for the profile lookup (also in the PT results table).
- Saved section states keep demand rows in display units; `computeDCsForState`, `computeDCsCirc` and the
  Project Summary sent them to the engine raw. New `_stateDemandRowsToEngine(state)`.
- Service-subtab headers (x, y<sub>p</sub>, f<sub>pe</sub>, V<sub>p</sub>, P<sub>s</sub>, M<sub>s</sub>) were hard-coded
  ft / in / ksi / kip / k-in; they now follow the display units like the Strength subtab.
- Report "Additional A<sub>s</sub> needed" and the torsion stirrup spacing used f<sub>y</sub> / s in display units.

Behaviour note: before the fix the Service subtab labelled x in ft while the Strength subtab labelled it in
the display length (in by default) and the PT lookup used the raw number as ft. Projects that entered x in
ft with in display units now need x in in (x × 12).

Pinned: `tests/test_section_units_contract.py` (5 new tests; all fail on the old file). Browser check
(lbf/ft vs kip/in): the `calculate_pt` payload is identical apart from the existing 4-decimal rounding
of unit-switched fields (see U1 in OPEN_VERIFICATION_ITEMS.md).

---

## Column on Shaft tab — 2026-10-19 (feature, branch `feature/column-on-shaft`)

New tab: paste CSiBridge "Element Forces - Frames" output, design the column and shaft cages with the
existing circular AASHTO LRFD engine, then run seismic capacity design (M-φ → Mp → Mo = λmo·Mp → Vo,
column seismic shear, shaft capacity protection with an equivalent-cantilever or p-y soil model), with
per-bent overrides and a printable report. Spec: `docs/superpowers/specs/2026-10-18-column-on-shaft-design.md`.
Existing engines and tabs are unchanged (additive only; `calc_engine.py`/`circ_engine.py`/`pt_engine.py`
not edited; index.html additions only).

| Module | Role |
|---|---|
| `seismic_port/` (materials, section, moment_curvature, shear, provisions, soil, pile_solver) | Pure-Python port of seismic-column @ 9265d67, pinned by a golden generated from upstream |
| `csi_import.py` | Paste parser (units row, envelope Max/Min detection, de-duplication; strict: bad lines raise) |
| `colshaft_demands.py` | Biaxial resultants, envelope bounding (P_max shear side, P* flexure), stack/base-end logic |
| `colshaft_lrfd.py` | Longitudinal / transverse cage search on the circular engine (V+T longitudinal check drives design) |
| `colshaft_slender.py` | Kℓu/r screen (magnification blocked by S6) |
| `colshaft_seismic.py` | Mp sampling, Mo/Vo, column shear, shaft demand (soil / cantilever / interface), checks; M-φ curves and per-bound p-y profiles in the result |
| `colshaft_shaft.py` | Cage helpers, shaft sizing, strength rows through the pile (axial-ramp guard) |
| `colshaft_engine.py` | `run_colshaft` orchestrator (final cage = envelope of LRFD, seismic, override) |
| `api.py` (`parse_csi`, `run_colshaft`), `app.py` (inlines `colshaft.js`), `colshaft.js`, `index.html` | UI tab, persistence (`columnShaft` key), printable report |

Tests: `run_test_suite.py` stages "Pytest: seismic port" (`tests/test_seismic_port.py`) and
"Pytest: column on shaft" (`tests/test_csi_import.py`, `test_colshaft_demands.py`, `test_colshaft_lrfd.py`,
`test_colshaft_slender.py`, `test_colshaft_seismic.py`, `test_colshaft_engine.py`, `test_colshaft_api.py`,
`test_colshaft_ui_static.py`, which also runs the Node tests `tests/js/test_colshaft_js.js`).
Rulings that changed the spec are listed in the spec appendix; protections in `CODE_PROTECTION.md`
§ "Column-on-Shaft / seismic_port"; open items in `OPEN_VERIFICATION_ITEMS.md` section E (E1–E11 VERIFY; E13, E14, E17, E18 DECIDE) and S6.

Final-review fix wave (2026-10-19): expected steel fye/fue/fyh inputs (A706 Gr60 68/95/68 only for fy = 60; any other grade must enter them, F-1); panel keydown/keyup stop (F-2); status "OK – MAGNIFICATION PENDING (S6)" (F-3); shaft LRFD rows from the column base for the cantilever / interface basis without shaft frames (F-4); auto-H clear-height warning (F-5); merged column cage re-walked when it fails the seismic transverse criteria (F-6); upstream max-axial checks ported; soil layer validation; shaft re-sized after a column walk; stale-results banner; print hardening.

---

## Chapter 5 text verification — 2026-09-29

Open items checked against the full AASHTO LRFD 10th Ed. Chapter 5 text
(`AASHTO 10 Ch 5 MD/`). Evidence per item in `OPEN_VERIFICATION_ITEMS.md` → Resolved.

| # | Change | Impact |
|---|---|---|
| F1/M5 | Method 2 εs: single denominator (EsAs + EpAps) per Eq. 5.7.3.4.2-4 for sections with AND without min Av; εs<0 → + EcAct once. **The factor 2 belongs to Appendix B5 (Eq. B5.2-3) only — do not re-add it to Method 2.** | Vr2 lower (≈ −20 %) where min Av is present; θ larger, Tr lower. Unconservative bug removed. |
| M4 | Axial tension cracking the compression face now doubles B5 εx and row εs too (active Method 2 already did). | Some B5 results become invalid under axial tension. |
| F2 | γ3 = 1.0 when tension-side prestress is present (Table 5.6.3.3). | Higher Mcr for PT sections (conservative). |
| M3 | Method 1 scope flag (`m1_applicable`) + warnings. | Information only. |
| C7/C8/C11/C12 | Circular: hoop-closure input (0.85 for welded/mech./hooked hoops), ρs for such hoops, fyh ≤ 75 ksi, compression-member detailing checks. | Default (lap-spliced hoops) unchanged. |
| M9/R6b | Labels: combined V+T stress check marked supplementary (not AASHTO); Vs → Eq. 5.7.3.3-4; vu → 5.7.2.8; B5 εx → B5.2-3/-4. | Display only. |

Pinned: `tests/test_aashto_ch5_verified.py`, `tests/test_circular.py`. Golden baseline regenerated after an old-vs-new diff review.

---

## AASHTO Citation Audit — completed 2026-05-14 (D1–D20)

A 20-decision audit started on 2026-05-13 and finalized on 2026-05-14, covering
every AASHTO citation in `calc_engine.py`, `pt_engine.py`, and `index.html`.
All decisions implemented; full test suite (17 stages, 233 pytest cases + 6
verification scripts) PASSES.

**Calculation changes (numerical impact):**

| # | Change | Impact |
|---|---|---|
| D1 | Eq. 5.7.3.6.3-1 Nu term: `ld_N = 0.5·Pu/φ_for_N` where φ = φ_c when Pu<0 (compression), φ_f when Pu>0 (tension). | Tension cases shift slightly (favorable, since φ_f ≥ φ_c); compression unchanged. |
| D3/D4 | `fr = 0.24·λ·√fc'` (per AASHTO 5.4.2.6). λ multiplier was missing. | Lightweight concrete: lower Mcr, lower service stress threshold, slightly different εs. NW unchanged. |
| D15 | `Av_min` and `min_trans = 0.0316·λ·√fc'·bv·s/fy` (per 5.7.2.5-1). λ missing. 3 sites. | Lightweight: easier to satisfy min transverse. NW unchanged. |
| D17 | I-section torsion: `Tcr` uses full Acp/pc; `Ao` uses web-only sub-section (Acp_web=bw·h, pc_web=2(bw+h), be_web=Acp_web/pc_web, Ao=(bw−be_web)·(h−be_web)). 3 sites. Drops the previous `max(...)` heuristic. | I-section with torsion considered: lower Ao → lower Tn → higher torsion utilization (more conservative). Rectangular unchanged. |
| D19 | `lookup_b5` invalidates Method 3 for ANY out-of-bounds input (vu/fc, sxe, εx<−0.20) instead of silently clamping; reason string surfaces in the report. **Lower bounds reversed 2026-12-04 (B5-LB):** below-range values use the first row/column; upper bounds still invalidate. | Method 3 may now be flagged "not applicable" in cases that previously got an extrapolated edge-value answer. Methods 1 and 2 unchanged. |

**Display/UI changes:**

- D2 — Eq. 5.7.3.6.3-1 breakdown now shows the actual φ value used per term (φ_f, φ_v, sign-dependent φ for N).
- D8 — Expanded I-section warning in the torsion report (covers Veff, Ao, Eq. 5.7.3.6.3-2 box-only, plus the I-section-as-solid assumption).
- D16 — HTML "min transverse" check (inline + PDF report) now compares against `Av + 2·At` (additional torsion stirrups normalized to s_shear), not just Av. Label was already "Av+2At required" but the prior check ignored At.
- D18 — Torsion report explicitly states the Tcr-full / Tn-web split for I-sections.

**Doc-only:**

- D5/D6/D7 — kc per AASHTO 10th Ed §5.6.4.4 confirmed identical to α₁ per §5.6.2.2; comment strengthened.
- D9 — `get_phi_flex` docstring documents the bonded-PT assumption (engine has no bond-type input; users with unbonded PT must override φ_f).
- D10/D11/D12 — AASHTO + Caltrans `get_phi_flex` curves verified correct under the bonded assumption. No formula change.
- D13/D14 — γ1 (1.6 default) and γ2 (1.1 default) comments strengthened with override notes (segmental → 1.2; unbonded → 1.0).
- D20 — B5 tables block tagged as AASHTO LRFD 10th Ed Tables B5.2-1 / B5.2-2; full transcription verified cell-by-cell against PDF (all 320 values match).

**New pinning tests (in `tests/test_invariants.py`):**

- `test_fr_scales_with_lambda` — verifies D3/D4
- `test_av_min_scales_with_lambda` — verifies D15
- `test_long_comb_Nu_phi_sign_dependent` — verifies D1

**Modified test (boundary-case adjustment):**

- `test_lightweight_concrete_reduces_Vc` — now uses #5 stirrups so both NW and LW cases stay on the same side of the has_min_av boundary. With D15 making Av_min itself λ-dependent, the prior fixture (default #4 stirrups) inadvertently straddled the boundary, causing β to invert via the General Procedure. Behavior change is real and correct.

**Files NOT touched in this audit:** `pt_engine.py`, `api.py`, `app.py`, the verification scripts at project root.

---

## CRITICAL REGRESSION GUARD — Al box-section checks (2026-05-13)

> **DO NOT re-add `Al_tors`, `Al_min`, `Al_gov` or any AASHTO Eq. 5.7.3.6.3-2 implementation to `do_torsion` in `calc_engine.py`.** This has now been removed **TWICE**. See full details in `CODE_PROTECTION.md` § "Removed checks — DO NOT re-add".

**Why they keep getting added back**

AASHTO LRFD 5.7.3.6 talks about both transverse (At) and longitudinal (Al) torsion reinforcement. When an AI assistant or engineer reads §5.7.3.6 with a checklist mindset, the Al equations look "missing" and there's a temptation to add them. They are NOT missing — they are intentionally absent because this app does not model box sections.

**The cycle so far**

1. **Initial commit `0bd99ec`**: app shipped with `Al_tors`/`Al_min`/`Al_gov` implementing Eq. 5.7.3.6.3-2.
2. **Commit `7939745`** ("Add longitudinal reinforcement ASTM grade options with gamma3 factors"): the Al block was REMOVED — Eq. 5.7.3.6.3-2 is box-only.
3. **A prior AI-assisted session**: re-added `Al_tors`/`Al_min`/`Al_gov` while "fixing missing HTML report keys", citing a non-existent "Eq. 5.7.3.6.3-3" for the minimum.
4. **2026-05-13 (this session)**: removed AGAIN, replaced with an I-section warning + full Eq. 5.7.3.6.3-1 breakdown.

**What is allowed**

- `long_dem_comb`, `long_cap_val`, `long_comb_ok` — the AASHTO **Eq. 5.7.3.6.3-1** combined longitudinal check. **This stays.** It is the AASHTO requirement applicable to solid and I sections.
- `breakdown_long_comb` — the symbolic+numeric equation breakdown for Eq. 5.7.3.6.3-1.
- An I-section warning rendered in the torsion report when `secType !== 'RECTANGULAR'` AND `tor.consider === true`.

**What is NOT allowed without explicit user approval**

- Re-introducing `Al_tors`, `Al_min`, `Al_gov` in any form.
- Implementing AASHTO Eq. 5.7.3.6.3-2 (box-section longitudinal A_l).
- Inventing a "5.7.3.6.3-3" minimum-Al formula — **no such equation exists** in current AASHTO LRFD.
- Removing or weakening `tests/test_invariants.py::test_al_keys_removed_from_torsion`.

**Regression test pinning this**

`tests/test_invariants.py::test_al_keys_removed_from_torsion` will FAIL if any of these keys come back. Do not skip or modify this test without owner approval.

---

## 1. Problem: "None" Shear Reinforcement Breaking Calculations

**Root Cause**: When user selects "None" for shear bar size, the JavaScript sends `shN=0` to Python. However, `calc_engine.py` expects `shN` to be a valid BARS key {2,3,4,5,6,7,8,9,10,11,14,18}. The `.get()` method with default fallback wasn't being reached because the value 0 was invalid.

**Impact**: All calculations (flexure, shear, torsion, service) failed silently with no results displayed.

---

## 2. Solution Implemented

### Fix #1: Frontend Remapping (index.html, line 1493)
```javascript
const tN=(shN===0)?4:shN; // Default to #4 if None selected, for Python processing
```
When torsion bar number is 0 (None), remap to #4 (valid BARS key).

### Fix #2: Frontend Return Value Remapping (index.html, line 1515)
```javascript
return {
  ...,
  shN:(shN===0)?4:shN,  // Remap shN before sending to Python
  shear_legs,s_shear,tN,s_torsion,
  ...
};
```
Ensures the input object sent to Python contains valid bar designations.

**Implementation Details**:
- When user selects "None" (UI displays empty/null), dropdown value is 0
- JavaScript converts shN=0 → 4 before sending JSON to Python
- Python receives shN=4, looks up BARS[4] successfully
- UI still shows "None" to user—only internal communication is remapped
- When no shear reinforcement: `shear_legs=0` or `s_shear=0` makes `Av=0` in calc_engine

---

## 3. Auto-Calculate Feature Implementation

### Feature: Calculations Run Automatically on Input Change

**Implementation** (index.html, lines 526-537):

```javascript
let _calcDebounceTimer=null;
const _debounceDelay=400; // milliseconds

function debouncedCalculate(){
  if(_calcDebounceTimer) clearTimeout(_calcDebounceTimer);
  _calcDebounceTimer=setTimeout(()=>{ 
    runAllCalculations(); 
    _calcDebounceTimer=null; 
  }, _debounceDelay);
}

function setupAutoCalculate(){
  // Event delegation: attach listeners to document for input/select changes
  document.addEventListener('change', (e)=>{
    if(e.target.matches('input[type="number"], input[type="text"], select, input[type="checkbox"]')){
      debouncedCalculate();
    }
  });
  document.addEventListener('input', (e)=>{
    if(e.target.matches('input[type="number"], input[type="text"]')){
      debouncedCalculate();
    }
  });
}
```

**Benefits**:
- Changes trigger calculation after 400ms delay (prevents excessive calculations while typing)
- Works with any input: numbers, text, select dropdowns, checkboxes
- Event delegation means dynamically added elements are automatically handled
- Debouncing prevents performance issues

**Activation** (index.html, line 3089):
```javascript
window.addEventListener('load',()=>{
  updateSectionFields();
  updatePTFields();
  addDemandRow(0,6953,108,0,0,2500,-100);
  setupAutoCalculate();  // ← Activated here
  runAllCalculations();
});
```

---

## 4. Testing Checklist

### Test 1: "None" Shear Reinforcement Selection
- [x] Code fixes applied to index.html
- [ ] App restarted with new code
- [ ] Select "None" from shear bar dropdown
- [ ] Verify:
  - ✓ d_top/d_bot display correctly (should be cover + bar_diameter/2)
  - ✓ No stirrups appear in cross-section diagram
  - ✓ All calculations display (flexure, shear M1/M2/M3, torsion, service)
  - ✓ Capacity checks work correctly

### Test 2: Auto-Calculate Feature
- [ ] App running with new code
- [ ] Change a concrete strength input (fc) → verify calculation runs ~400ms later
- [ ] Change bar selection → verify calculation runs immediately after selection
- [ ] Type slowly in a number field → verify calculation doesn't run with each keystroke (only after 400ms pause)
- [ ] Change multiple inputs rapidly → verify debounce prevents excessive calculations

### Test 3: Equation Breakdowns
- [ ] Enable "Show Detailed Equation Breakdowns" checkbox
- [ ] Verify flexure breakdown displays step-by-step calculations
- [ ] Verify shear breakdowns display (M1, M2, M3 methods)
- [ ] Verify torsion breakdown displays
- [ ] Verify service stress breakdowns display

### Test 4: Edge Cases
- [ ] Select "None" + zero flexure bars → verify no crashes
- [ ] Select "None" + no PT strands → verify works correctly
- [ ] Auto-calculate with various section types (Rectangular, T-section, Box)
- [ ] Demand row operations (add/remove rows) → verify calculations respond

---

## 5. Code Locations

| Feature | File | Lines | Details |
|---------|------|-------|---------|
| shN remapping | index.html | 1493, 1515 | Remap shN=0→4 in gatherInputs() |
| Auto-calc debounce | index.html | 526-530 | debouncedCalculate() function |
| Auto-calc setup | index.html | 533-544 | setupAutoCalculate() function with event delegation |
| Auto-calc activation | index.html | 3089 | Called during window load |
| Backend handling | calc_engine.py | 242 | `BARS.get(I["shN"], BARS[4])` has fallback |
| d_top/d_bot when None | index.html | 1455, 1460 | Auto-calc ignores db_stir when shBar null |
| Cross-section rendering | index.html | 568-570 | Conditional: `if(db_stir>0){ /*draw stirrup*/ }` |

---

## 6. Key Design Decisions

1. **Frontend Remapping vs Backend Fallback**: 
   - Decision: Remap in frontend for clarity and control
   - Reason: Backend already has fallback; frontend is more transparent to developers

2. **Event Delegation vs Direct Listeners**:
   - Decision: Use event delegation
   - Reason: Works with dynamically added elements; doesn't require re-attachment

3. **400ms Debounce Delay**:
   - Decision: 400ms chosen
   - Rationale: Allows natural typing speed without lag; prevents excessive calc_engine calls

4. **"None" Option Strategy**:
   - When shear_legs=0 or s_shear=0 in Python, Av automatically becomes 0
   - No special "no shear reinforcement" logic needed in Python
   - shN=4 (default bar) is placeholder when user selects "None"

---

## 7. Verification Script (test_none_shear.py)

A test script has been created to verify the backend handles the remapped values correctly:
```bash
cd 'c:\Users\maciej.mikulewicz\Test\Concrete app'
python test_none_shear.py
```

*Note: Script requires complete input dictionary matching gatherInputs() output structure*

---

## 8. Next Steps

1. ✓ Code changes completed
2. ✓ App restarted (terminal running)
3. [ ] Manual testing via app UI (required)
4. [ ] Verify all calculations display with None selected
5. [ ] Test auto-calculate responsiveness
6. [ ] Edge case testing

**Status**: Ready for user testing. App (app.py) is running in background terminal.

---

## GSA Force Extractor — bug-fixes and performance overhaul (2026-05-17)

Standalone tool files: `gsa_force_extractor.py`, `gsa_extractor_gui.py`, `tests/test_gsa_force_extractor.py`.  
These are NOT app-code (`calc_engine.py` etc.) — different safety rules apply.

### Bugs fixed

| # | Bug | Root Cause | Fix |
|---|-----|-----------|-----|
| 1 | `elements_in_group()` / `elements_with_property()` returned empty | pythonnet 3 `.NET Dictionary` does not support `.items()` | Changed to `.Keys` + index iteration pattern |
| 2 | Group extraction returned per-element envelope instead of global envelope | `run_job` was enveloping within each element separately | Changed to pool ALL candidates across ALL group elements, then envelope globally (tag each candidate with `c["_element"] = e`) |
| 3 | Default sign convention flipped moments incorrectly | `SignsCfg.moment_hogging_positive_in_gsa` defaulted to `True` | Changed default to `False` (no flip by default) |
| 4 | `Element1dForce` batch query returned empty position data for most elements | GsaAPI `Results1D` has shared internal state — batch call only populates positions for the lowest element ID | Changed `prefetch()` to query elements **individually** instead of batch |
| 5 | Crash when changing to certain combos (`UnboundLocalError: sum_across`) | `sum_across` was computed after the prefetch call that already needed it | Moved `position`, `use_max_position`, `sum_across` computation before prefetch |

### Performance optimizations

| # | Optimization | Impact |
|---|-------------|--------|
| 1 | Single `CombinationCaseResults()` call | Was calling it per-element (1515×); now once for all elements |
| 2 | Precomputed conversion factors (`_conversion_factors()`) | Was calling `force_factor()` + `moment_factor()` 128,775 times (1515 elements × 5 positions × 17 perms); now computed once and passed via `_factors` kwarg |
| 3 | Eliminated per-permutation GUI progress callbacks during candidate building | Was doing ~6000+ `self.update()` calls; now sparse updates every 200 elements (~7 calls) |
| 4 | Threading abandoned | GsaAPI `Results1D` is NOT thread-safe — concurrent calls cause `System.AccessViolationException`. Individual sequential queries are the only safe approach. |

### GUI improvements (`gsa_extractor_gui.py`)

- **Progress bar**: Fills 0→100% during element prefetch phase (was stuck or jumped erratically)
- **Cancel button**: Now raises `_ExtractionCancelled` exception checked during both prefetch and candidate building phases — stops extraction within ~200 elements
- **Status messages**: Shows "Fetching element X/N" during prefetch, then "Processing element X/N…" during candidate building (eliminates the "stuck at 100%" appearance)
- **`_ExtractionCancelled`** (new exception class): Clean cancellation without confusing error dialogs

### Key architecture details for future sessions

- `prefetch()` (~line 865): Queries elements **individually** with single `CombinationCaseResults()`. Accepts optional `progress_cb(elem_idx, n_elements)`.
- `_conversion_factors()` (~line 484): Returns `{"f": f_factor, "m": m_factor}` dict.
- `gsa_perm_to_app_row()` (~line 497): Accepts optional `_factors` kwarg to skip redundant unit lookups.
- `_candidates_for_target()` (~line 1147): Precomputes factors and passes them through.
- `run_job()` non-sum branch (~line 1249): Iterates elements, builds candidates, sparse progress callback every 200 elements.
- `BatchProgressDialog.set_perm_progress()`: Checks `self._prog["value"] >= 99` to distinguish prefetch vs processing phase.

### Test status

63 tests in `tests/test_gsa_force_extractor.py` — ALL PASSING.  
End-to-end timing: ~3.2s for 1515-element group, combo C1 (17 permutations).

### Diagnostic scripts (untracked, can be deleted)

`diag_group.py`, `diag_verify.py`, `diag_batch.py`, `diag_perf.py`, `diag_fullscale.py`, `diag_thread.py`, `diag_timing.py`, `diag_isolate.py`, `debug_gsaapi.py` — temporary investigation scripts created during this session. Not committed.
