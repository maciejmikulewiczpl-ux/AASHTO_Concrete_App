# Open Verification Items — REMIND THE USER AT THE START OF EVERY TASK

Last updated: 2026-12-31. Single source of truth for everything that is implemented but
**not yet verified against the printed AASHTO LRFD 10th Ed.** or **awaiting a user decision**.

## Transverse bundles and Excel (2026-12-31)

**Transverse bundle** defaults to 1 in the section editor and Excel. Choose 2
for two touching discrete hoops or stirrups stacked along the member.
Enter legs per stirrup and actual centre-to-centre station pitch, not half
pitch. Both bars count toward shear, shared perimeter torsion steel and
applicable confinement including confined moment-curvature. Cross-ties and
additional torsion loops remain single. Cover and longitudinal bar centres
use one diameter. Continuous spirals cannot be paired.

Engineering assumption, not code approval: clear gap is pitch minus two
diameters, screened against max(1 in, 1.33 times aggregate size). Verify
applicable detailing, closure, anchorage and seismic provisions separately.
This setting belongs to section inputs, not the separate Column on Shaft
bent designer. It does not introduce biaxial shear or torsion.

Excel template and Run Excel batch use the existing uniaxial row workflow.
The desktop writes `.biaxial.json` companions, not legacy `.aashto.json`.
Run Full on a copy of an older workbook to append the optional column on
both input sheets. Rerun Full after changing hoop bundling. Older apps do
not understand this field; do not use them to evaluate paired designs.

## Biaxial branch: experimental RC and bonded section analysis

For rectangular and I-section beams, use **Section Definition > Flexural
Reinforcement**. Choose **Face bars** for top and bottom rows plus independent
left and right sizes and counts. Side counts exclude corners. Bars are evenly
spaced between the innermost top and bottom rows, along the web faces for
I-sections. Alternatively, use **Edit bars by coordinates** and apply the
layout. **Coordinates** replaces all generated bars rather than adding to them.
Save a separate `.biaxial.json` project. Axes pass through the gross centroid:
x right, y down. Positive Mx tensions the bottom, positive My the right edge;
P is positive in tension. Existing stored M3 maps to Mx, M2 to My.
Confirm local signs and axis transformations before importing loads.

In **Demands & Results** use the shared Strength, Extreme and Service grid
in the selected display units. Paste P, Mx, My, V, T from P (Service: P, Mx, My).
Strength and Extreme show one **Mr**, **M D/C** and **Flexure Status**.
All rectangular and I-section beam bending rows use the same directional
solver, even Mx alone with only top and bottom reinforcement. Missing
bonded tendon data leaves prestressed bending unrated. The solver finds
the neutral axis at the specified P so resistance follows the signed demand
direction (horizontal axis for Mx alone, vertical for My alone). M D/C divides
the resultant moment demand by Mr. Without a moment direction, the 2D check
is unrated. Populated Service rows use the 2D elastic screen.

Select **Details** on a numbered row, then open **Flexure**. The active
subtab sets the limit state. The selected row and station supply the loads;
edit them in the grid, not in the diagram. Strength and Extreme show the
resistance state at Pu, not elastic stresses at the applied moments. The
P-M curve follows one signed moment direction. The blue vertical plane passes
through the P axis and the applied moment vector. Its angle is measured from
+Mx toward +My, not from the neutral axis. The green curve on the loaded side
is the same curve as in the 2D diagram. **Rotate view** changes only the
camera; **Face the P-M plane** aligns the loaded side to the right. The blue
ring shows the fixed-Pu slice. Select a key point to inspect
its own solved neutral axis (clockwise from +x, modulo 180 degrees), Whitney
block, projected strains, stresses and force contributions. The row D/C
does not change. Points outside the compression cap are reference only.
The all-steel tension endpoint can be eccentric and off the selected plane.
The 3D wireframe is sampled. The green curve in both views uses equilibrium
solutions at individual axial loads, with additional points near the tension
limit. The connecting segments are visual approximations. Eccentric slices
without a unique radial capacity are left blank. Use the selected row's
equilibrium result, not graphical interpolation, for rating.

Select a label on the P-M curve or a key-point table button to inspect that
state. **Hand calculation** beside a solved point expands its substituted
equations below the table, including projected depths, concrete and steel
forces, moments, resistance factor and equilibrium check. Only Resistance
at Pu shows demand utilization. The working follows the selected point.
The red arrow shows the demand's tension-side direction (My, Mx) and
the purple arrow points toward increasing strain. Both angles start downward
and turn toward the right. The NA line angle starts at +x and turns clockwise.
Select a bar number, steel stress line or table row to link the three views.
Steel stress lines default to bar-centre depth normal to the NA. Choose
**Vertical from section top** for physical bar elevations; only the steel
diagram changes scale. Bars at the same elevation can overlap in this view.

Previously saved independent cases appear as flexure-only
rows on the corresponding subtab. These do not generate uniaxial loads.
**Service Flexure Stress** lists checked service cases independently of the
selected strength row. It shows the applied layout, compression region, normal
depth profiles, bar stresses, directional EI and the 5.6.7 stress screen, not
a spacing verification. Gross PT cases show the applicable fibre checks.
**Use for M–κ** sets the selected bending case for the other detail views.
The Moment–Curvature tab includes point-by-point secant EI and Ieff. Choose
Service for the elastic response to an entered service moment, or nonlinear
for the constant-P path to a material limit. SGS requires cage confirmation.

The standard **Report** includes directional case tables, the selected service
case and selected M–κ model. Select a Strength or Extreme row for the P–M
diagram; enable detailed equations for characteristic-point hand calculations.
Regenerate after changing a load, layout, selected case or report option.
**Preview biaxial report** and **Print biaxial report** remain available for
the compact case tables. The separately labelled uniaxial references, shear,
torsion and uniaxial optimizer use the original reinforcement and ignore My.
Excel batch does not evaluate side bars, coordinate layouts or My.

Eight signed four-face checks at P = -200 kip (rectangle and I-section)
agreed within 0.28% in Mr against independently balanced AdSec forces with
matched material laws and the optional net concrete block. This comparison
does not establish a tolerance for the default gross block or other sections.
For the new diagrams, 36 net-block strain planes (two shapes, three directions,
six states) gave a maximum nominal moment-vector difference of 0.225% and
absolute axial difference of 1.125 kip against AdSec. These are force
recoveries at prescribed deformations, not independent neutral-axis solves.

**Project Summary** recalculates the applied 2D layouts even if no uniaxial
loads exist. Separate columns show governing Strength, Extreme and PT concrete
stress ratios, with links to their rows. NG counts use unrounded ratios.
Spacing reviews and unrated cases are listed separately; the first of each
can be opened from the count. An unrated case is not a pass. The section
sketch, reinforcement description and Optimize action remain uniaxial.

**Size biaxial bars** (Project Summary or concurrent cases) compares the
applied 2D bars with uniform sizes from the Project Summary flexure range.
Specify the required total passive As in square inches and the Strength and
Extreme target (maximum 1.0). The default uniform search fixes all centres
and counts. Ducts, tendons, ties and uniaxial inputs stay fixed in both modes.
Uses a conservative all-pairs clear gap
screen based on 5.10.3.1.1 and the selected minimum clear spacing, including
for precast. Larger bars may not fit at existing cover. Edit centres manually
if needed. The search checks the base layout and each requested station.
It stops at the first eligible trial in increasing area order, retaining
an eligible current cage if no trial saves steel. Unrated cases,
PT concrete D/C above 1, or bar stress above 0.60fy when the service screen
triggers prevent selection. Spacing reviews remain open. No automatic minimum
steel, multilayer detailing, development, duct clearance beyond overlap,
seismic detailing or member checks. Only Apply changes the 2D layout.

**Independent top and bottom rows** uses the minimum and maximum exact
bar depths. Each needs two or more bars. Review that these are the intended
faces before use. Each row gets its own count range (inclusive) and uniform
size from the shared range, evenly spaced between existing end centres.
Interior bars count toward total As and spacing but are not resized.
Review the proposed coordinates, especially for irregular cages. This is
not a search over row depths, side layouts, or minimum steel per face.

For six bars on the 24 by 36 in rectangle and bonded I-section benchmarks,
net block, 12 fixed-P checks compared #8 and #9 using AdSec custom force
recovery and external equilibrium. The same tendon preloads were used.
Maximum relative D/C difference was 0.354%; both methods selected #9 over
#8 for a 0.90 target. This is a numerical benchmark, not code certification.

- Bonded precast and CIP: choose PP or CIP_PT, set strand count, steel area per
  strand, Ep, fpy and (for CIP) duct diameter. Enter group counts, centroid x,
  depth and effective stresses in the 2D editor. Groups represent lumped steel
  at a single station. CIP assumes one grouted duct per group; precast clearance
  uses equal-area circles, not actual strand spacing. No unbonded tendons.
- Enter **external loads only**. Effective stress is the target after losses at
  zero external loads. Do not use values referenced to a different dead-load
  state without conversion. The elastic reference plane equilibrates the
  effective forces with the remaining cracked transformed section. Zero-strain
  stress = effective stress minus Ep times reference strain at the tendon. At
  subsequent strains add Ep times local section strain and cap at strand yield
  for resistance. Net tensile strain excludes the initial offset. This differs
  from the legacy uniaxial simplified fpe/Ep offset. No staging, strand
  development or tendon allowable stress checks.
  SGS curves remain nonprestressed only.
- **CIP station snapshot**: enter the common tendon profile and loss parameters
  on the PT tab. In the 2D editor set one group per duct (equal counts, centred
  resultant), enter a station in ft and recalculate. Review the angle and
  reconfirm bond and reference before Apply. Depth and effective stress are
  interpolated on the PT engine grid. Station calculations use actual polygon
  properties and strand area, not cached uniaxial results. The legacy uniform
  shortening and approximate time-dependent losses are estimates. Use only
  when Msw = 0 represents the actual reference and the longitudinal strand
  approximation is appropriate; no slope correction, shear or torsion.
  Blank-station rows use this snapshot. Changes to the source require a refresh or
  explicit conversion to manual inputs. Editing tendon groups makes them manual.
  This post-tensioning loss model is not used for pretensioned PP.
  Independent friction and shortening equations matched 12 zero-set stations
  within 0.00005 ksi. AdSec gross elastic stress recovery matched 24 station
  cases within 1e-12 ksi using the imported effective forces. AdSec did not
  validate anchor seating, the loss method or the slope approximation.
- **Multiple CIP stations:** shared rows use x in display length units for
  the common profile, not uniaxial overrides. For flexure-only rows paste
  station (ft), P, Mx, My into Station, or
  paste three loads into P to retain existing station values. Zero is a real
  station; blank uses the applied 2D layout. Explicit stations use the current
  PT tab, not the snapshot, subject to the same modelling limits above. They
  override only depth and effective stress. Use one section per constant
  geometry, material, bar and transverse duct layout. Check station slopes
  before relying on the longitudinal approximation. Local cover and overlap
  are checked at requested stations only. A failed row is unrated, never
  substituted with the applied section. Run the cases before opening station
  plots. These plots cannot overwrite the applied layout. The report includes
  local values and loss parameters. Two mixed rectangular and I-section runs
  (32 gross stress checks, including blank, zero, repeated and interpolated
  stations) agreed with independent zero-set forces and AdSec elastic planes
  within 0.0000002 ksi. This is not an independent flexural capacity rating.
- **AASHTO 5.9.2.3 gross concrete checks** are separate concurrent case modes,
  not the cracked Service plot. Select Federal AASHTO, not California Amendments.
  Use nonsegmental sections and external loads
  excluding prestress. Check the applicable load combinations, exposure,
  concrete class and web reduction separately. PT I permanent and PT I total
  check compression only; PT III checks longitudinal tension only. The latter
  two require explicit biaxial phi_w and exposure, respectively. These settings
  and transfer strength are saved per section, independent of uniaxial limits.
  PP transfer requires pretensioning and each group's actual local stress after
  immediate shortening, not jacking or final effective stress. Checks general
  compression and other-area tension only; no credit for peak compression or
  supplementary reinforcement. No CIP transfer, joint or web principal stress
  checks. Expand the stress D/C for signed governing fibres and limit magnitudes.
  AdSec 2.0.4.234 independently solved 40 uncracked elastic gross-section load
  cases on a rectangle and symmetric I, applying eccentric group resultants
  externally. All 50 checked extrema matched within 2e-14 ksi. This verifies
  stress recovery, not load selection or code limits.
- Strength and Extreme default to the legacy gross Whitney block plus full steel
  forces. Optional **Net of bars** removes the actual overlap and first moments
  of equal-area circular bars with the block, including partial intersections.
  The section choice applies to both detailed and concurrent results. Both bases
  use the same net-area tied axial limit. No mandatory deduction was established
  from Articles 5.6.2.2 and 5.6.4.5. The surface and directional cut are illustrative;
  radial D/C solves axial equilibrium and moment direction separately. No radial
  rating is given for an off-origin slice excluding zero or for pure axial load.
- Service uses linear compression-only concrete and elastic steel with displaced
  concrete removed. Projected secant stiffness excludes curvature from P alone.
  Axial-only loads report stresses but no directional stiffness. For 5.6.7,
  the maximum signed gross stress at section vertices is compared with 0.8fr.
  Peak actual bar tension is shown against 0.60fy, without capping. This is a
  screening result only: it does not establish bar spacing or cover compliance.
  This is not a cracking transition, confined response or post-yield model.
- **Directional stiffness verification** (2026-12-31): run
  `python -m tests.adsec_directional_ei output.csv` from the licensed AdSec
  x64 runtime with the repository on PYTHONPATH. At fixed axial load, subtract
  the zero-moment curvature vector and project onto the signed moment direction.
  This secant EI is path-specific, not a general biaxial stiffness matrix.
  AdSec Theory pp. 8, 11 and 17 describes moment-angle loading and residual
  curvature. CSiBridge 27 Section Designer help, Show Moment Curvature Curve,
  defines Angle by neutral-axis orientation; equal input angles need not
  describe the same path.
  For rectangular and I-section beams, select Details in Demands & Results
  and open Moment–Curvature & Stiffness for the selected row's nonlinear
  curve. Service rows also allow elastic stiffness at the applied demand.
  The original uniaxial tool is a collapsed reference only; it remains the
  primary tool for circular sections. In Show All Tabs, use the Flexure
  analysis selector for directional curves.
  The independent solver uses AdSec concrete and passive steel resultants
  with separate bonded tendon contributions. Across 20 asymmetric rectangle
  and I-section RC/PT paths, maximum service EI difference was 0.00117%
  (400 samples). At 1,136 prescribed projected curvature increments the
  maximum moment difference was 0.118%. First yield and terminal curvature
  were independently solved (maximum differences 0.00237% and 0.00302%).
  These are matched-material benchmarks, not native chart or confined
  seismic verification.
- **Nonlinear M-kappa** holds P and the signed M2:M3 direction, not moment
  magnitude. It controls projected curvature relative to P alone and solves the
  axial and transverse equilibrium equations. Nominal unconfined Hognestad concrete
  has no tensile stress. Elastic-perfectly plastic steel replaces concrete at bar
  locations. The red marker is first bar yield in either sign, not the earlier
  concrete strain criterion used in some uniaxial plots. The curve ends at 0.003
  concrete compression at the actual face (not the outer strip centre used by
  the uniaxial discretization) or 0.05 absolute steel strain. The sampled maximum is not
  a design resistance. For bonded PP and CIP_PT the nonlinear solver recalibrates
  the zero-strain preload with Hognestad concrete at zero external load so that
  each group starts at its specified effective stress. This preload generally
  differs from the elastic calibration used for service and Whitney resistance.
  Projected curvature excludes the initial curvature under prestress and P.
  Strand area replaces compressed concrete at each group centroid. Bonded
  increments use Ep; the trace also stops at the first strand reaching fpy
  or zero tension. It does not extrapolate strand hardening or rupture.
  Optional `tests/adsec_bonded_curves.py` takes a CSV output path. Use the
  licensed AdSec 2.0.4.234 x64 runtime directory as working directory, include
  it on PATH and put the preview root on PYTHONPATH. The check uses the preview
  strain planes and nonlinear offsets, not an independent curvature solve.
  AdSec integrates separate passive and prestressed sections minus plain
  concrete with a 64-segment ascending parabola. Across 12 rectangle/I paths,
  maximum moment vector differences were 0.00772% at first passive yield and
  0.00490% at the end. Maximum absolute axial difference including initial
  states was 0.149 kip. These are material checks, not code capacity ratings.
- **SGS confined M-kappa** requires confirmation of one rectangular two-leg
  closed tie, same ASTM Grade 60 (A615 or A706) as the cage. This uses the
  existing SGS expected materials, Mander rectangular core (effectiveness 0.75,
  mean lateral pressure), spalling cover, and the individual bars for the
  energy balance. Integration follows constant-strain chords; stop at core
  boundary strain or a bar's reduced strain limit. The idealization balances
  area after first bar yield along projected curvature. No detailing, bar
  buckling, cyclic degradation or I-section confinement verification. The
  directional extension is experimental, not a seismic design approval.
- **SGS matched-law verification**: run `python -m tests.adsec_sgs output.csv`
  in the licensed environment described above. For 16 rectangular paths
  (A615/A706 Grade 60, six or nine #8 bars, #4 ties at 4 or 6 in), the
  independent calculation used analytical steel work and Simpson integration
  for the core limit. AdSec integrated a reinforced core plus gross cover
  material minus the inner cover material. A separate equilibrium solver
  matched all endpoints (10 core compression, six steel strain). Maximum
  curvature differences were 0.00177% at first yield and 0.00197% at the
  endpoint. At 1,758 prescribed projected increments, maximum moment and
  secant EI differences were 0.057%. Independent equal-area results differed
  by at most 0.00061% in plastic moment and 0.00367% in ductility. This checks
  implementation under shared assumptions, **not** the suitability of the
  assumed confinement effectiveness, mean pressure or material limits.
- AdSec API 2.0.4.234 (AASHTO 2017 US, custom materials): for a 24 x 36 in
  rectangle and I-section with six #8 bars, preview radial strengths exceeded
  interpolated AdSec contours by 0.14 to 2.10 percent across 30 cases. These
  are not code-equivalence tests. Accounting for displaced concrete reduced the
  maximum same-plane Whitney moment discrepancy from 1.96 to 0.38 percent in a
  separate diagnostic. Re-solving the same 30 fixed-P rays with exact circular
  overlap reduced mean absolute difference from 0.91 to 0.62 percent, with a
  remaining maximum of 1.73 percent. The gross default remains unchanged.
- Bonded benchmark (same API): six #8 bars, two 3-strand groups at (x,depth)
  (-2,20) and (2,24) in, 0.217 in²/strand, effective 155 and 150 ksi. For the
  mixed custom definitions, reordering groups changed the response to match
  the first reinforcement law. Those trial results were excluded. Instead, at
  each plane combine AdSec passive RC + bonded PT - plain concrete resultants.
  The custom Whitney material was integrated through the deformation API;
  factor calculation and fixed-P iteration were external. Across 24 Strength
  and Extreme cases, maximum capacity differences were 1.23% gross and 0.39%
  net. Twelve separate service load solves used matching 28500 ksi elastic
  moduli, with passive stresses below yield. Peak corner strain difference
  was 0.056 microstrain. These checks are not native AdSec code ratings.
- Independent review is still needed for stress-block assumptions, highly
  eccentric cages, near-limit slices and external reference comparisons.
  No biaxial shear, torsion, stability, detailing or full member rating is implied.

- Every new task on this project starts by reminding the user of this list (count + critical items).
- When an item is resolved, move it to "Resolved" with the date and the evidence
  (AASHTO page / article / equation number, or the user's decision). Never delete it silently.
- **Source text:** `AASHTO 10 Ch 5 MD/Chapter 5 from AASHTO LRFD BDS-10 bookmarked.md` — full
  Chapter 5 (10th Ed., 2024) converted to Markdown. Article text, notation and commentary are
  legible; **most displayed equations were images and are NOT in the text** (only the
  surrounding words, variable lists and equation numbers). Items still open below are exactly
  those that depend on an illegible equation image, have no AASHTO rule, or need a decision.
- Citation rule still applies (CODE_PROTECTION.md): do not "upgrade" any item to a firm
  citation without seeing the printed text.

Status legend: **VERIFY** = check against AASHTO text · **DECIDE** = user decision needed · **FIX** = known defect, fix after verification/approval.

---

## A. Independent review by Fable 5 (REVIEW_FINDINGS_2026-06-11.md)

| ID | Status | Item |
|---|---|---|
| D-F2 | DECIDE (minor) | Table 5.6.3.3 gives γ3 for nonprestressed bars and "γ3 = 1.0 for prestressing steel", but no rule for a section with both. Engine now uses γ3 = 1.0 whenever tension-side prestress exists (conservative: higher Mcr); a force-weighted γ3 is the alternative. Override `gamma3_f` still wins. |
| M7b | DECIDE (deferred, added 2026-12-04) | Fully signed V<sub>p</sub> (AASHTO 5.7.3.3 "positive if resisting"): automatic sign from the tendon slope vs the row's V<sub>u</sub> direction would need one shear sign convention for all demand sources (user: hard to control across software). Until then V<sub>p</sub> from the PT profile is a magnitude used as resisting; a detrimental V<sub>p</sub> must be entered as negative by hand (engine handles it), or V<sub>p</sub> ignored (still unconservative where detrimental). |
| M10 | DECIDE (minor) | I-section P-M deep-compression region ignores far-flange overhangs until a ≥ h (conservative, small Pn discontinuity). |
| M11 | DECIDE (minor) | Nonprestressed I-sections: M<sub>cr</sub> for the I<sub>eff</sub> table uses y<sub>t</sub> = max(y<sub>b</sub>, h − y<sub>b</sub>) (min S) regardless of the tension face; Eq. 5.6.3.5.2a-1 defines y<sub>t</sub> to the extreme fiber in tension (conservative for deflection; rect/circular unaffected). The prestress part is closed by IE2 (2026-12-04). |

## B. Circular section (added 2026-09-28) — still open after the Chapter 5 check

Circular RC benchmark: `python -m tests.adsec_circular output.csv` from
the licensed AdSec x64 runtime with the repository on PYTHONPATH. Five
sections, including paired hoops, two rings and bundled bars with a spiral.
AdSec integrates concrete; independent external steel and equilibrium;
polar integration for shallow Whitney blocks. The sampled P-M branches now
bracket axial equilibrium for circular demand rows and characteristic points.
Force integration retains strip centres; concrete strain limits use the gross
face or confined core boundary at the transverse steel centreline.
Recheck against saved references: maximum differences 0.01141% in Mr (190
levels across both faces), 0.13535% in nominal ultimate curvature and 0.06862%
in SGS ultimate curvature. Pure bending and demand residuals below 1e-7 kip.
Elastic EI was unchanged (0.0052% maximum difference). Refresh the full CSI
run before reusing stored governing rows from the interpolated calculation.
Not a check of code assumptions, PT, detailing or transverse resistance.

Engine list: `circ_engine.CIRC_UNVERIFIED` (also printed in the report, §1.4).

| ID | Status | Item |
|---|---|---|
| C4 | DECIDE (interpretation) | A<sub>v</sub> = 2·A<sub>hoop</sub> + n<sub>ties</sub>·A<sub>tie</sub>. §5.7.3.3 defines A<sub>v</sub> only as "area of transverse reinforcement within a distance s"; no circular-specific rule found in Chapter 5. |
| C9 | DECIDE (interpretation) | Crack-control s = arc spacing of the outer ring. §5.6.7: "spacing, s, of nonprestressed reinforcement in the layer closest to the tension face"; no circular rule. |

Design choices awaiting a **DECIDE**:

| ID | Item |
|---|---|
| D-C3 | Circular cracked section transforms ALL bars (n·As below NA, (n−1)·As above); rect/I uses tension steel only — for c_cr / Icr / Ieff. (2026-12-09: crack-control fss for non-prestressed sections now uses all bars in both, via the strain-compatibility fibre model.) |
| D-C4 | Compression bars do not deduct displaced concrete in the stress block (mirrors rect/I). |
| D-C5 | Bars start at the top of the ring; odd bar counts give slightly different sag/hog capacity. |
| D-C6 | Circular crack-control s_max_ck = min(1.5·D, 18 in) copied from the §5.10.3.2 walls/slabs rule. |

## C. Other / housekeeping

| ID | Status | Item |
|---|---|---|
| U1 | FIX (minor, added 2026-12-04) | `applyUnits()` rounds every unit-switched input to 4 decimals when the display units change, so small values lose precision: strand area 0.217 in² → 0.0015 ft² → 0.216 in² (−0.5 %) after in → ft; the same for any value below ~0.1 in the new unit. Found during BT3; not changed (not part of BT3). Fix: keep significant figures (e.g. `toPrecision(6)`) instead of `toFixed(4)`. Needs approval. |
| H3 | DECIDE | `tests/golden/rect_i_baseline.json` must be regenerated (reviewed) whenever fixes intentionally change rect/I results. Last regenerated 2026-12-28 for R6 (only table Ieff changed in 15 of 180 cases); previously 2026-12-11 CC1, 2026-12-04 IE1, 2026-12-03 PM1, 2026-09-29 F1/F2/M4. |
| MP1 | VERIFY + DECIDE (added 2026-10-25) | Moment–curvature secant stiffness (`mphi_engine.py`, Moment–Curvature & Stiffness tab panel, report §13.4) — "expected" materials: (a) rectangular/I confined core uses Mander with k<sub>e</sub> = 0.75 and the MEAN of the two lateral pressures (ρ<sub>y</sub> = legs·A<sub>b</sub>/(s·b<sub>c</sub>), ρ<sub>x</sub> = 2A<sub>b</sub>/(s·h<sub>c</sub>)) instead of the Mander unequal-confinement chart; I-section core = web core only. (b) Expected steel f<sub>ye</sub> = 68/60·f<sub>y</sub>, f<sub>ue</sub> = 95/60·f<sub>y</sub> (exact SDC values only for Grade 60). (c) Nominal concrete: Hognestad parabola (ε<sub>0</sub> = 2f′c/E<sub>c</sub> ≤ 0.0025, ε<sub>cu</sub> = 0.003), tension to f<sub>r</sub> then zero (no tension stiffening, per user decision 2026-10-25). Circular "expected" reproduces `seismic_port` (pinned in tests/test_mphi_engine.py). Benchmark 2026-10-25 vs CSiBridge v27.1 Section Designer (D = 8 ft, 40×2 #14, #8 hoops @ 5 ft as entered, f′ce 5.2 ksi, P = 0 / −1000 / −4000 kip): with f<sub>ye</sub> = 60 ksi (CSiBridge used A615 Gr60 at 60 ksi) M<sub>y</sub>, φ<sub>y</sub>, M<sub>p</sub>, φ<sub>y,ideal</sub>, M<sub>max</sub> agree within 3 % (pinned); with the app's A706 expected 68 ksi they are +10–16 %. Ultimate curvature is ~19 % lower than CSiBridge (app ε<sub>cu</sub> = 0.0048 from 0.004 + 1.4ρ<sub>s</sub>f<sub>yh</sub>ε<sub>su</sub>/f′<sub>cc</sub>; CSiBridge plot shows ε<sub>cu</sub> = 0.0061, formula not shown). 2026-11-25 check: forcing the app's ε<sub>cu</sub> to 0.0061 raises φ<sub>u</sub> by +22 % at P = 0 / −1000 / −4000 (CSiBridge is ≈ +23 %), so the gap is entirely the ε<sub>cu</sub> rule. With the hoops at 5 ft as entered the section is almost unconfined (ρ<sub>s</sub> ≈ 0.00058, f′<sub>cc</sub> = 5.26 vs f′<sub>ce</sub> = 5.2 ksi); reproducing 0.0061 with the app's formula would need ε<sub>su,h</sub> ≈ 0.23, so CSiBridge uses a different rule. Next: read CSiBridge's f′<sub>cc</sub>/ε<sub>cu</sub> for this section and re-run it at 2–3 hoop spacings to back out its rule. **Benchmark 2 (2026-11-25, CSiBridge Caltrans round section, user screenshots):** D = 78 in, 2 in cover, 28 #14, #8 hoops @ 6 in, f′<sub>co</sub> = 4 ksi, GR60 EXP (f<sub>yh</sub> 68, ε<sub>su</sub> 0.09), P = −500 kip, "Confined Concrete Only". CSiBridge's printed Mander calc matches the app exactly for ρ<sub>s</sub> 7.215E-3, k<sub>e</sub> 0.9469, f′<sub>l</sub> 0.2323, f′<sub>cc</sub> 5.4175. Differences found: (1) CSiBridge ε<sub>co</sub> = 2f′c/E<sub>c</sub> = 0.002219, app 0.002 (with 0.002219 the app reproduces ε′<sub>cc</sub> 6.151E-3, r 1.3233; effect on M–φ < 0.5 %). (2) ε<sub>cu</sub>: CSiBridge 0.0144, app (Caltrans) 0.0154 — and 0.0061 vs 0.0048 in benchmark 1, so CSiBridge uses neither the Caltrans formula nor the Mander energy balance (that gives 0.022 / 0.0044); rule still unknown. (3) "Confined Concrete Only" drops the cover shell; the app keeps it as unconfined concrete → app M<sub>y,first</sub> +5.5 %, φ<sub>y,ideal</sub> −8 %; without cover the app gives −0.0 % / −0.4 %. (4) CSiBridge checks ε<sub>cu</sub> at the outside of the hoop (r = 37.0 in, back-calculated from its strain diagram), the app at the hoop centreline (36.5 in) → app φ<sub>u</sub> ≈ +4 % with equal ε<sub>cu</sub>. (5) Remaining: M<sub>p</sub> / M<sub>max</sub> −4 % — explained by the steel curve: CSiBridge GR60 EXP (#14, "Use Caltrans strain values") is ε<sub>y</sub> 2.345E-3, ε<sub>sh</sub> 0.0075, f<sub>su</sub> 95 reached at **ε<sub>su</sub> = 0.06**; the app's parabola peaks at ε<sub>su</sub> = 0.09 and uses 0.06 only as the fracture limit. **Result with all five CSiBridge conventions applied (no cover, ε<sub>co</sub> = 2f′c/E<sub>c</sub>, ε<sub>cu</sub> = 0.0144, steel peak at 0.06, core to outside of hoop):** φ<sub>y,first</sub> +3.0 %, M<sub>y,first</sub> +0.8 %, φ<sub>y,ideal</sub> +1.4 %, M<sub>p</sub> −0.8 %, M<sub>max</sub> +1.1 %, φ<sub>u</sub> +0.7 % (was +12.2 %). Leave-one-out effect on φ<sub>u</sub>: ε<sub>cu</sub> rule 7 %, steel peak 2.6 %, cover 1.1 %, core radius 0.6 %; on M<sub>p</sub>: steel peak 2.9 %. Only the ε<sub>cu</sub> rule is still unexplained. Decisions pending: adopt ε<sub>co</sub> = 2f′c/E<sub>c</sub>; add a "confined core only" option; ε<sub>cu</sub> reference fibre. CSiBridge "ICrack" = EI/E<sub>c</sub> with an implied E<sub>c</sub> ≈ 4555 ksi vs app 4110 ksi (57√(1000f′ce)); EI itself agrees within 2 %. Steel/concrete strengths: user decision 2026-10-25 — nominal by default; "expected concrete (1.3 f′c)" and "expected steel (A706 68/60·f<sub>y</sub>)" are independent opt-in boxes (the CSiBridge benchmark = confined model + expected concrete + nominal steel, pinned). Not an AASHTO equation; presented as a "more comprehensive analysis" (Art. 5.6.3.5.2a wording). |
| MP4 | VERIFY / DECIDE (added 2026-12-04, from MP2) | Seismic M–φ presets — points not covered by the code text: (a) E<sub>c</sub> in the SGS preset = 57000√f′<sub>ce</sub> psi (SGS §8.4.4 gives no E<sub>c</sub>; the SDC preset uses Eq. 3.3.6-1); (b) SDC 5.3.6.2 ends φ<sub>u</sub> when "the confinement reinforcing steel reaches ε<sub>su</sub><sup>R</sup>" while SGS 8.5 says the longitudinal reinforcement — both presets use the extreme longitudinal tension bar (hoop strain is not tracked; Mander ε<sub>cu</sub> already marks first hoop fracture); (c) hoop steel takes the longitudinal ASTM grade (one ASTM input); (d) SGS preset with grades other than Gr 60 uses A706 Gr 60 strains with 68/60·f<sub>y</sub>, 95/60·f<sub>y</sub> (note shown); (e) rect/I confinement approximation and the ε<sub>cu</sub> ≥ 0.005 judgement still per MP1. |
| BT4 | DECIDE / VERIFY (added 2026-12-09, updated 2026-12-10) | Expected steel yield for flexure (`calc_engine.fy_flex`): user decision 2026-12-09 — used in Mn, Mr, the P–M curve and Pn,max only; ε<sub>cl</sub>/ε<sub>tl</sub> (φ), crack control (0.6·f<sub>y</sub>) and Eq. 5.7.3.6.3-1 keep the specified f<sub>y</sub>. **2026-12-10 (user decisions): applies to the Extreme Event rows only** (app: Inputs tab "Extreme Event Limit State" card + Demands &amp; Results → Extreme subtab; batch: 'CSI Forces Extreme' sheet + Settings "Extreme Event" group), ticked by default; Strength rows always use f<sub>y</sub> (the Strength-side checkbox `flex_exp_s` / batch Settings "Flexure: expected steel yield" were removed). Default f<sub>ye</sub> from f<sub>y</sub>: 60 → 68 ksi, **80 → 86 ksi (user decision 2026-12-10)**, other grades 68/60·f<sub>y</sub>; user override available. Not an AASHTO BDS strength provision (no expected-yield rule found in the BDS-10 Ch. 5 text). Open: (a) the rectangular-block Mn "compression steel yields only if f<sub>y</sub> ≤ 60 ksi" test is kept on the specified f<sub>y</sub>; (b) confirm 68 / 86 ksi (and 68/60·f<sub>y</sub> for other grades / ASTM specs) against the project's steel / criteria — source of the 86 ksi Gr 80 value not checked in the project files. Extreme φ default 1.0 (φ<sub>f</sub>, φ<sub>c</sub>, φ<sub>v</sub>): Art. 5.12.5.3.4b text in the BDS-10 Ch. 5 file reads "In accordance with Article 1.3.2.1, the resistance factor for concrete design shall be 1.0" (Art. 1.3.2.1 itself not in the project files; applying it is the user's call, PH1 Resolved 2026-12-04); columns in Seismic Zones 2–4 → user override per Art. 5.5.5.2 → 5.11.3 / 5.11.4.1.2. |
| BT4 | DECIDE (added 2026-12-02) | Excel batch circular route (`batch/xlsx_io.frame_end_demands`: 'Circular' definitions + 'Frame Map' + raw CSiBridge 'CSI Forces' paste). User decisions 2026-12-02: frame ends only (lowest / highest station), every load case in the paste, circular only, old circular one-row-per-load-case layout dropped. Judgement (not code text), to confirm: Pu = P, Mu = hypot(M2, M3), Vu = hypot(V2, V3), Tu = \|T\|; a Max/Min envelope case is checked twice (P min and P max) with the largest \|M2\|, \|M3\|, \|V2\|, \|V3\|, \|T\| of the envelope (conservative: the maxima need not be concurrent; same reduction as `colshaft_demands` but both P bounds); no service demands (Ps = Ms = 0) → crack control and Ieff at Ms are not checked on this route. Correspondence rows ("Max P", …) are treated as concurrent. Update 2026-12-10 (user requests): the paste is split into 'CSI Forces Strength' (flexure / shear / torsion), 'CSI Forces Extreme' (same checks, Extreme Event φ and expected yield, see BT4) and 'CSI Forces Service' (Ps = P, Ms = hypot(M2, M3) → crack control and Ieff at Ms, same frame-end / envelope rules) — the "no service demands" limitation above no longer applies. |
| BT5 | DECIDE / TODO (added 2026-12-03) | User request 2026-12-03: 'Rect & I' should take its demands from 'CSI Forces' like the circular route (no hand-typed demands). Needs biaxial flexure for rectangular / I sections (M2 and M3 separately); the engine has none, and the resultant hypot(M2, M3) used for circular (BT4) is **not** valid for non-axisymmetric sections. Provision, method and equation numbers to be taken from the printed Ch. 5 text (biaxial flexure article) before any code; do not cite from memory. Until then 'Rect & I' keeps its demand columns (kip, kip-in). Related user decision 2026-12-03 (implemented): every batch input is kip / in / ksi; the Settings units ('Results force / length unit') change only the Results display; the project file is kip / in. |

---

## Independent calculation review — 2026-12-24 (source 1162620)

**Do not interpret an Excel OK as an all-check pass.** Circular Strength and Extreme longitudinal steel checks now count by default; check Settings for report-only overrides. Resolved cases are below in Resolved. Units: kip, in, ksi. Unless stated otherwise, circular control = 36 in diameter, 2 in cover, 12 single #9 bars, #5 lap hoops at 6 in, concrete 4, steel 60, zero unspecified loads. Excel probes used fresh templates, General Procedure, nominal service model, Ec = 3986.55. The separate Python circular test fixture uses Ec = 3950.21. No project workbooks were overwritten.

| ID | Status | Reproduction and consequence |
|---|---|---|
| DV1 | VERIFY | 2026-12-28: BDS-10 Art. 5.7.2.8 and C5.7.2.8 pp. 5-67–69 establish the flexural force spacing, permitted minimum, and circular alternatives. Confirm the displayed equations against the printed edition (missing in the text extract), particularly application to eccentric PT, mid-depth groups and multiple rings. The opt-in direct calculation uses zero-load strain compatibility, all signed forces and, for rect/I, the tensile resultant depth for the 0.9de minimum. This is an engineering interpretation, not a third named commentary equation. |
| R1b | RESOLVED | 2026-12-29: Selected shear method now drives row status, torsional resistance including shared hoop allocation, and combined longitudinal demand (5.7.3.4, 5.7.3.6.2 and 5.7.3.6.3). Refresh older Excel governing cases with Full. |
| R2b | VERIFY | Confirm shear-only eligibility for high-strength transverse reinforcement and project stress at strain 0.0035. The torsion correction uses elastic-perfectly-plastic steel; no measured transverse stress-strain curve is supplied. |
| R5b | FIX / VERIFY | Rect/I crack-control stresses retain the legacy fully yielded limit beyond equilibrium (wide-shallow golden cases); do not interpret its limiting curvature as a physical solution. Circular failures are now explicit. Investigate ultimate equilibrium loss at high compression separately from service stiffness. |
| R6b | VERIFY / DECIDE | **Secant and yield definitions, separate from table inertia.** Confirm zero-moment curvature reference for asymmetric sections (MP3) and tension vs first-any-bar yield for SDC: fixture Ps = −2000, tension at 0.00016765/in vs compression at 0.00014497/in. |
| R10b | VERIFY | Confirm the printed duct-factor equations in Arts. 5.7.3.3 and 5.7.3.6.2 (displayed formulas missing from text). R10 inverts the engine's existing reduced shear and torsion strengths consistently; it does not independently verify the duct model or extend it to ungrouted ducts. |
| R10c | VERIFY — deferred 2026-12-28 | **Minimum transverse steel and concurrent torsion.** Check Arts. 5.7.2.5 and 5.7.3.6.1 together: for two-leg circular hoops, does the minimum apply to the combined demand `max(Av_min, Av_req + 2At)` or must it be reserved for shear first `max(Av_min, Av_req) + 2At` (all areas at the same spacing)? The app currently checks the minimum separately and deducts only shear-strength demand before allocating hoop steel to torsion. Compare low-shear, high-torque OMF rows before changing this. User deferred the decision; neither expression is a verified code quotation. |

### Independent controls and remaining decisions

- Integrated 100,000 horizontal strips, summed individual bar forces, and solved factored axial equilibrium directly instead of interpolating the P–M curve. Tested both signs for the control at Pu = 0, −600, +250; Bent_A1 (72 in, 29 #11, #7 at 6) at −1802, −1727, −1800; Bent_A9 (96 in, 38 pairs #14, #7 at 6) at +100, −4000, 0. **18 comparisons:** maximum absolute Mr difference 0.049%; transformed Icr within 0.00001% using D-C3. At Bent_A1, −1802, positive Mu: 106286.71 vs 106318.94 kip-in. D-C4 sensitivity: at Bent_A9, −4000, deducting displaced concrete by bar centroid changed 409124.90 to 402280.19. Agreement under common assumptions does not settle those choices.
- Independent circular fibre integration, fixture at P = 0: first yield 7048.16 vs app 7046.00, ultimate moment 9863.31 vs 9873.59. Separate zero-load circular shear arithmetic with 80 ksi transverse steel reproduced Vr1/2/3 = 299.00/602.67/681.18 kip before eligibility checks. Rectangular RC control Mn matched 6109.95 kip-in.
- All three local `batch_test` xlsx files lack Frame Map; they cannot be run directly by this version. Reused bent geometry and demands, not historical pass flags. A current production CSI export and project steel criteria are still needed for project-specific sign-off. D-C5 / CSI BT4: resultants discard orientation; 9-bar control at Pu = −600 gives Mr magnitudes 12515 vs 12736. Confirm end-only scope and concurrent vs envelope policy. BT5: §5.6.4.5 addresses noncircular biaxial compression; do not substitute a resultant. D-C6: §5.10.3.2 is expressly for walls/slabs, not a circular-column limit. C4 and C9 remain interpretations.
- This is a targeted numerical audit, not certification of every load combination or code coefficient. Missing equation images, MP1/MP4 material conventions and the parked E-items remain outside independent sign-off.

## E. Column-on-shaft (seismic provisions ported 2026-10)

**PARKED (user, 2026-12-04):** column-on-shaft work is on hold; the E-items stay open but are not worked on or prioritised until the user un-parks it.

Ported verbatim from `Seismic Column` @ 9265d67 into `seismic_port/provisions.py` / `shear.py`. Not independently verified here; P convention in the shear functions is compression-positive.

| ID | Status | Item |
|---|---|---|
| E1 | VERIFY | Flexural overstrength factor (Mo = 1.2·Mp, A706). Upstream refs — SDC 2.1: "Caltrans SDC 2.1 §4.4.2 (Mo = 1.2·Mp, A706)"; AASHTO SGS: "AASHTO SGS 3rd Ed. §8.5 (Mpo = λmo·Mp, λmo = 1.2 A706)". source: Seismic Column/AASHTO Seismic 3rd Edn.pdf (Caltrans SDC 2.1 for the SDC_2_0 set). |
| E2 | VERIFY | Concrete shear model and transverse shear (vc, α', Vs; φs = 0.90; 0.032 per Sept-2024 errata for SGS). Upstream refs — SDC 2.1: "Caltrans SDC 2.1 §5.3.7.2 (concrete) & §5.3.7.3 (transverse)"; AASHTO SGS: "AASHTO SGS 3rd Ed. §8.6.2 (concrete) & §8.6.3 (transverse), φs = 0.90 per §8.6.1". source: Seismic Column/AASHTO Seismic 3rd Edn.pdf (Caltrans SDC 2.1 for the SDC_2_0 set). |
| E3 | VERIFY | Minimum transverse ratio ρs,min (Table 5.3.8.2-1 / 0.005 floor). Upstream refs — SDC 2.1: "Caltrans SDC 2.1 §5.3.8.2 Table 5.3.8.2-1 (min ρs); §5.3.8.4 (Type II shafts)"; AASHTO SGS: "AASHTO SGS 3rd Ed. §8.6.5 (ρs ≥ 0.005); confinement §8.8.2 separate". source: Seismic Column/AASHTO Seismic 3rd Edn.pdf (Caltrans SDC 2.1 for the SDC_2_0 set). |
| E4 | VERIFY | Shaft demand factor (SDC_2_0 = 1.0, SGS = 1.25) for oversized (Type II) shafts. Upstream refs — SDC 2.1: "Caltrans SDC 2.1 §6.2.5.3 (Type II shaft: MD ≤ φMne, or ≤ 0.8φMne slurry)"; AASHTO SGS: "AASHTO SGS 3rd Ed. §8.9 (oversized shafts: Mne ≥ 1.25·Mpo)". source: Seismic Column/AASHTO Seismic 3rd Edn.pdf (Caltrans SDC 2.1 for the SDC_2_0 set). |
| E5 | VERIFY | Shaft confinement fraction (SGS 0.5; SDC none) — upstream cites SGS §8.8.12. Upstream refs — SDC 2.1: "(none; see provisions.py comment, SDC 2.1 §5.3.8.4 / §5.3.8.5)"; AASHTO SGS: "AASHTO SGS 3rd Ed. §8.8.12 (ρs,shaft ≥ 0.5·ρs,column)". source: Seismic Column/AASHTO Seismic 3rd Edn.pdf (Caltrans SDC 2.1 for the SDC_2_0 set). |
| E6 | VERIFY | Minimum shaft oversize (SDC 24 in; SGS 0 / Owner's discretion). Upstream refs — SDC 2.1: "Caltrans SDC 2.1 §6.2.5.3 (Type II shaft: MD ≤ φMne, or ≤ 0.8φMne slurry)"; AASHTO SGS: "AASHTO SGS 3rd Ed. §8.9 (oversized shafts: Mne ≥ 1.25·Mpo)". source: Seismic Column/AASHTO Seismic 3rd Edn.pdf (Caltrans SDC 2.1 for the SDC_2_0 set). |
| E7 | VERIFY | Detailing spacing / bar size (max tie spacing, longitudinal lateral spacing, max bar diameter, anchorage). Upstream refs — SDC 2.1: "Caltrans SDC 2.1 §8.4.1.1 (max tie spacing min(6·dbl, 8 in)) & §8.4.2 (longitudinal lateral spacing)"; AASHTO SGS: "AASHTO SGS 3rd Ed. §8.8.6 (max bar diameter) & §8.8.9 (max tie spacing, min tie size)". source: Seismic Column/AASHTO Seismic 3rd Edn.pdf (Caltrans SDC 2.1 for the SDC_2_0 set). |
| E8 | VERIFY | Max shear reinforcement Vs ≤ 0.25√f'c·Ae. Upstream refs — SDC 2.1: "Caltrans SDC 2.1 §5.3.7.4 (max shear reinf.: Vs ≤ 0.25√f'c·Ae)"; AASHTO SGS: "AASHTO SGS 3rd Ed. §8.6.4 (Vs ≤ 0.25√f'c·Ae)". source: Seismic Column/AASHTO Seismic 3rd Edn.pdf (Caltrans SDC 2.1 for the SDC_2_0 set). |
| E9 | VERIFY | Maximum axial load (SDC ρdl ≤ 0.15; SGS Pu ≤ 0.2·f'c·Ag). Upstream refs — SDC 2.1: "Caltrans SDC 2.1 §5.3.3 (ρdl = Pdl/f'c·Ag ≤ 0.15)"; AASHTO SGS: "AASHTO SGS 3rd Ed. §8.7.2 (Pu ≤ 0.2·f'c·Ag)". source: Seismic Column/AASHTO Seismic 3rd Edn.pdf (Caltrans SDC 2.1 for the SDC_2_0 set). |
| E10 | VERIFY | Longitudinal steel limits, confined concrete / M-φ, plastic hinge, ductility, P-Δ, min strength. Upstream refs — SDC 2.1: "Caltrans SDC 2.1 §5.3.9 (0.01 ≤ ρl ≤ 0.04); Caltrans SDC 2.1 §3.3.6 (concrete) / §5.3.5; Mander et al. (1988); Caltrans SDC 2.1 §5.3.6.2 (moment-curvature); Caltrans SDC 2.1 §5.3.4 (equivalent plastic-hinge length); Caltrans SDC 2.1 §4.4.1 (μd ≤ 5, single-column bent); Caltrans SDC 2.1 §4.4.4 (P-Δ: Pdl·Δr ≤ 0.25·Mp); Caltrans SDC 2.1 §4.4 (minimum lateral strength)"; AASHTO SGS: "AASHTO SGS 3rd Ed. §8.8.1 (0.01 ≤ ρl ≤ 0.04); AASHTO SGS 3rd Ed. §8.4.4; Mander et al. (1988); AASHTO SGS 3rd Ed. §8.4 / §4.11.5 (moment-curvature); AASHTO SGS 3rd Ed. §4.11.6 (analytical plastic-hinge length); AASHTO SGS 3rd Ed. §4.9 (μD limits); AASHTO SGS 3rd Ed. §4.11.5 (P-Δ: Pdl·Δr ≤ 0.25·Mp); AASHTO SGS 3rd Ed. §8.7.1 (minimum lateral strength)". source: Seismic Column/AASHTO Seismic 3rd Edn.pdf (Caltrans SDC 2.1 for the SDC_2_0 set). |
| E11 | VERIFY | p-y soil springs and pile solver (`seismic_port/soil.py`, `pile_solver.py`, ported 2026-10-18). Upstream refs (literature, not code provisions): "Matlock (1970) soft clay — cyclic"; "API / O'Neill–Murchison sand — cyclic (A = 0.9)"; "Welch & Reese stiff clay (no free water) — static envelope"; Reese, Cox & Koop (1974) sand p_u; Davisson & Robinson (1965). Soil-stiffness bounds (2.0, 0.5) on p are upstream's default. Fixed-fixed head: V = 2·Mo/H with M_head = **+Mo** (upstream caller convention; its solve_lateral docstring says −Mp, which puts 3·Mo at the interface). Validated: Hetényi long-beam closed form (< 1 %). source: seismic_column/soil.py, pile_solver.py, sdc_capacity.py @ 9265d67. |
| E13 | DECIDE | `colshaft_seismic` soil stability (Task 7, 2026-10-18; controller ruling 7-1). Mirrors upstream exactly: (a) the overstrength in-ground demand envelope (upstream `inground_demand`, at Vo with +Mo head moment for fixed-fixed) DROPS any bound that is unstable at Vo; check "Shaft p-y solve" is NG only when every bound is unstable (no demand established); (b) the separate check "Soil-pile stability (p-y)" (port of upstream `evaluate_column` check 13, sdc_capacity.py:1077-1093) is NG if ANY bound is unstable at the yield-level force F_y = Mp/H (2·F_y with a fixed head for fixed-fixed), enveloped over both directions. In the golden soft-clay case the ×0.5 bound is unstable, so the design is NG on (b) while the shaft demand comes from the ×2.0 bound. Decide whether to keep upstream's split or also fail (a) on any unstable bound. |
| E14 | DECIDE | `colshaft_seismic` Df_eq for ℓu (Task 7): taken from a fixed-free solve at V = Mo/H (overstrength), on the softest bound stable in that solve. Upstream derives its fixity bounds at the yield force Mp/H; the larger force gives a deeper (more conservative) Df. Df_eq_gov may come from a bound that is excluded (unstable) from the fixed-fixed overstrength envelope; that is conservative (deeper Df). The shaft confinement (SGS §8.8.12) and oversize (SDC §6.2.5.1) checks have no dedicated upstream `ref_*` field: they carry ref="" and the detail says "unverified; see OPEN_VERIFICATION_ITEMS E-row" (see E5/E6). |
| E17 | DECIDE | The upstream p-y `stable` flag (head deflection in the direction of V) can accept POST-BUCKLED states at high axial load (probe: EI 9e8, Ds 84 in, soft clay ×0.5, M 5000 kip-in / V 400 kip: runaway at P = 0, flagged stable at P = 7000–13000 kip with a wavy deflected shape). The column-on-shaft strength rows use an axial-ramp guard (ruling 8-16, `colshaft_shaft.ramp_stable`: stable at P·k/4 for k = 0..4, non-decreasing \|y_top\|, top-of-shaft moment keeps the sign of M_base and ≥ 0.995·M_base). The seismic stability / demand path (upstream-faithful, P_dead level) does NOT — apply the ramp guard there too? |
| E18 | DECIDE | Column-on-shaft final review (S3, reviewer's framing, 2026-10-19): shaft flexural capacity = M-φ expected Mp at P_dead (seismic-app convention); the SDC ref string reads 'MD ≤ φMne' and P_dead is not the least-compression seismic axial — confirm the capacity definition and the axial. (`colshaft_seismic.seismic_design`, check "Shaft flexure (capacity protection)"; spec default S3.) |
| E20 | DECIDE | Column-on-shaft moment magnification (ruling M6, 2026-10-19): CSiBridge combinations do not separate the gravity moment M<sub>2b</sub> from the sway moment M<sub>2s</sub>, so Eq. 4.5.3.2.2b-1 (M<sub>c</sub> = δ<sub>b</sub>M<sub>2b</sub> + δ<sub>s</sub>M<sub>2s</sub>) is replaced by the conservative bound M<sub>c</sub> = max(δ<sub>b</sub>, δ<sub>s</sub>)·M<sub>2</sub> per axis (valid because δ<sub>b</sub>, δ<sub>s</sub> ≥ 1 and both moments are positive); M2 and M3 are magnified separately and Mu = hypot. Accept, or supply separate gravity/sway cases? (`colshaft_slender.make_magnifier`.) |
| E21 | DECIDE | Column-on-shaft Cm (ruling M5, 2026-10-19): Eq. 4.5.3.2.2b-6 (C<sub>m</sub> = 0.6 + 0.4·M<sub>1b</sub>/M<sub>2b</sub>) is used only on axes braced against sidesway (no transverse loads between supports assumed for columns); the δ<sub>b</sub> of an UNBRACED axis uses C<sub>m</sub> = 1.0 (conservative reading of "For all other cases, Cm shall be taken as 1.0"). Envelope rows / no end moments → M1b/M2b = +1 → C<sub>m</sub> = 1.0. |
| E22 | DECIDE | Column-on-shaft sway groups (ruling M9, 2026-10-19): δ<sub>s</sub> for a group of bents (`sway_group`) uses ΣPu / ΣPe by a two-pass approximation — pass 1 designs each bent alone; pass 2 re-runs each member with ΣPe = own candidate Pe,s + the other members' pass-1 final-cage Pe,s, and ΣPu = own row Pu + the other members' most compressive Pu of the same load case and step (envelope rows: same case); an unmatched case falls back to Pu × n<sub>members</sub> with a warning; member-mode rows use the others' maximum compression over all cases (MF-3). Consistency (MF-2): pass 2 is repeated (max 3) until every member's Pe,s ≥ the value the others counted, else a warning and a check-only run with the minimum values. (`colshaft_engine.sway_pass2`.) |
| E23 | DECIDE | Column-on-shaft column ↔ fixity iteration (rulings MF-5 / MF-5b / MF-5c, 2026-10-19): the column design pass uses ℓu = H + Df0 (Df unknown up front for the soil basis); when the final check at ℓu = H + Df fails only on magnified / unstable column rows, the column is redesigned with the final ℓu while ℓu moves > 1 % (max 4 iterations; a heavier column deepens Df); if it then still fails, one final redesign for max(ℓu seen) × 1.02 is kept when it passes at its own final ℓu. Accept the 1 % tolerance, 4 iterations and the 2 % margin? (`colshaft_engine.run_bent`, `lu_not_settled`, `LU_MARGIN`.) |

---

## What would close the rest

| Need | Closes |
|---|---|
| User decision | D-F2, M7b, M10, M11, C4, C9, D-C3–D-C6, H3, BT5, U1; parked: E13, E14, E17, E18, E20, E21, E22, E23 |

Not implemented (optional): the C5.7.2.8-1 alternative for circular members (d<sub>v</sub> = M<sub>n</sub>/(A<sub>s</sub>f<sub>y</sub> + A<sub>ps</sub>f<sub>ps</sub>) with M<sub>n</sub> ignoring axial load and half-section steel); the engine uses the permitted 0.9d<sub>e</sub> alternative.

---

## Resolved

| Date | ID | Evidence / decision |
|---|---|---|
| 2026-12-28 | R10 | Art. 5.7.3.6.1 requires concurrent transverse steel; Arts. 5.7.3.3 and 5.7.3.6.2 identify the duct factor. `tests/test_shear_methods.py` checks demand against available Vs: 18 × 40, 4 in duct, Mu/Vu/Tu = 1500/245/700, Tr 739.63 → 496.81 kip-in, NG. Dedicated loops count for torsion only. `tests/test_batch_xlsx.py`: 36 in spiral at 100 kip-in exempt, at 800 kip-in NG with infinite D/C; neither credits spiral resistance. Printed formula follow-up R10b. |
| 2026-12-28 | R8 | User confirmed uncracked stress limits, no new cracked PT solver. Tables 5.9.2.3.1b-1 and 5.9.2.3.2b-1; Art. 5.6.7 scope separately checks both fibres. `tests/test_pt_service_stress.py`: 36 in square, Aps 5.208 at 28, straight 400 ft tendon, jack 200 ksi, K .001/ft. Local top tension 0.536 > 0.480 ksi (NG), not 0.442 from average fpi. Service III at 179 ksi gives 0.480 > 0.380 (NG); opposite-face spacing requires separate review. |
| 2026-12-28 | R7 | User approved the flanged PT equilibrium correction. Independent top-fibre moment balance in `tests/test_pt_full.py`: h/b/bw/hft/hfb = 60/36/12/4/6, fc = 4, As = 3.16 at 57, Aps = 2.604 at 54, fpe = 160. At Pu = 0, Mn 74923 → 41994 kip-in, dv 89.32 → 50.06 in. Two #6 legs at 6, Mu = 10000, Vu = 600: Vr2 803.8 → 450.5 kip, NG. At Pu = −600, Vr2 = 540.7 kip, NG. Detailed and row checks agree. |
| 2026-12-28 | R6 | User approved using the applied service moment magnitude alone for nonprestressed table inertia. BDS-10 Art. 5.6.3.5.2a and Table 5.6.3.5.2a-1 concern instantaneous deflections unless obtained by a more comprehensive analysis. Circular control Ms = 0, Ps = −600: Ieff now equals Ig (82448 rather than 21822 in⁴). Axial load still enters the separate M–φ analysis and service stresses. See R6b. |
| 2026-12-29 | R1 | Supersedes the 2026-12-24 report-only decision. Circular CSI Strength and Extreme rows now enforce longitudinal steel D/C at 1.00 by default, including torsion when required. Independent Settings switches retain reporting but exclude disabled checks from acceptance and overall utilization. Run Full to refresh older governing-case caches. |
| 2026-12-24 | R2 | BDS-10 §5.7.2.7: for nonzero torsion and transverse fy > 60 use min(fy, 0.0035 Es, 75) in shear and torsion. Circular control fy,trans = 80, Tu = 4400: Tr 4614.22 → 4325.83, Excel NG. Zero-torque shear unchanged. See R2b. |
| 2026-12-24 | R3 | Physical overlap checks in circular layout. D = 36, second ring diameter 40 now produces Excel ERROR, not Mr 18082.87. Tests cover coincident rings, radial bundles and a crowded inner ring. Detailing minimum spacing remains separate from physical fit. |
| 2026-12-24 | R4 | BDS-10 §5.6.7 service face: dc now follows Ms. Nine #9, Ms = +2300, Ps = 0 gives NG for either Mu sign; Ms = −2300 gives OK for either sign. |
| 2026-12-24 | R5 | Circular reproductions fixed: tracking strip cracking events gives Ieff 88482.27 in⁴ at Ms = 2460, Ps = 0, Ec = 3986.54846 for 140/160/320/640 samples. Service results available at Ps = +50 and −3000, Ms = 2000. Ms = 13000, Ps = 0 now reports no circular equilibrium and NG, not κ = 1.048576/in. Missing requested Ms stiffness gets a batch message. See R5b and R6. |
| 2026-12-24 | R9 | Full-length draw-in conserves integrated stress loss: frictionless 100 ft, ¼ in seating, Ep = 28500 gives 200 − 28500 × 0.25/1200 = 194.0625 ksi. Shifted profile starts at jack stress; 24 in drape gives cumulative angle 2 atan(0.08) = 0.15966 rad. Both jacking directions tested. |
| 2026-12-24 | MP3 | Definition verified, **not universal equivalence**. [Oasys AdSec SLS analysis, Stiffness](https://docs.oasys-software.com/structural/adsec/theory/sls-analysis/#stiffness) uses secant M/K for symmetric loading with zero residual curvature, not tangent stiffness. With residual curvature it uses M/(K − K0), with directional adjustment. The app's origin secant agrees only for K0 = 0. See R6. |
| 2026-12-24 | BT1 | Verified plain xlsx column mapping, not solver validity. Reopened fresh Results: Strength Mu = 3500 / 4500 at Pu = 0, Extreme Mu = 3500, Service Ms = 3000 at Ps = −200 gave 20379.15085 / 20136.21102 / 20379.15085 / 88450.34368 in⁴. M/(κ Ec) with matching form inputs reproduced all within 2e−10 relative. MP1, MP4, R5–R6 remain. |
| 2026-12-24 | D-C7 | Already decided by user 2026-12-09. Tangential default; radial pairs stacked, radial triples one outside/two inside (centroid offsets db/2 and db/√3, widths db and 2db). Strength, φ and service stress lump bundles at centroid. Use nearest individual bar for dc (§5.6.7), equivalent area diameter for size-based spacing (§5.10.3.1.5). See `tests/test_circular.py` radial and outermost-bar cases. Does not resolve service-face selection (R4). |
| 2026-12-21 | CC1 | BDS-10 Art. 5.6.7 defines calculated service tensile stress as not to exceed 0.60 fy. In opt-in **strict** mode, where crack control applies, report max(fss/(0.6 fy), s/s,max) using actual fss. Keep the warning-only treatment for excess stress in actual (default), capped and simplified modes. |
| 2026-12-04 | **F5b, D-C1** (+ two related defects) | Art. 5.6.7 read in the Ch. 5 MD: "the spacing, s, of nonprestressed reinforcement in the layer closest to the tension face shall satisfy" Eq. 5.6.7-1, f<sub>ss</sub> "not to exceed 0.60f<sub>y</sub>"; scope: "tension in the cross-section exceeds 80 percent of the modulus of rupture" at the service limit state. Finding: no check anywhere compared the actual spacing with the Eq. 5.6.7-1 limit (rect/I single section and rows, circular rows: information only) — e.g. Rect_BotOnly s = 10.0 in > 6.91 in shown OK; rows skipped the check with ≤ 1 tension bar (F5b); rows took the bar count/diameter for d<sub>c</sub> from the M<sub>u</sub> side while f<sub>ss</sub> used the M<sub>s</sub> side (single section: d<sub>c</sub> too; multi-row d<sub>c</sub> used the main-bar input); rows always used the capped f<sub>ss</sub>. User decisions: compare the spacing (all sections), apply the 0.8f<sub>r</sub> scope, single bar → s = width of the tension face (judgement, the ACI 318 convention; not AASHTO text). Implemented: `calc_engine.crack_layer` (layer nearest the M<sub>s</sub> tension face; entered spacing in spacing mode, multi-row rows carry n / d<sub>b</sub> / s), `crack_applies` (gross-section f<sub>t</sub> with P<sub>s</sub> and f<sub>pe</sub>A<sub>ps</sub>), status NG if s &gt; s<sub>crack</sub> (selected f<sub>ss</sub> mode, rows too), f<sub>ss</sub> &gt; 0.6f<sub>y</sub> or s<sub>crack</sub> ≤ 0; circular: outer-ring arc spacing (interpretation still C9), single bar s = D. New flexure keys crack_s_bar / crack_applies / crack_ok / crack_f_t / crack_f_lim; row keys crackS / crackSlim / crackApplies; panels and report §5 show scope, s and status. Golden (reviewed vs HEAD, crack keys only): 60 of 2160 row crack statuses OK → NG (most golden rows are below 0.8f<sub>r</sub>), 35 single-section d<sub>c</sub> corrected (multi-row layer bar, M<sub>s</sub>-side bar). Pinned `tests/test_crack_mode.py` (7 new tests). |
| 2026-12-04 | **M7** | Investigated against the Ch. 5 text: 5.7.3.3 "V<sub>p</sub> = component of prestressing force in the direction of the shear force; positive if resisting the applied shear"; CB5.2 (absolute values: "M<sub>u</sub> and V<sub>u</sub> as positive values", parabolic tendons whose V<sub>p</sub> "may not change signs at the same location as shear demand"); 5.7.2.2 detrimental inclined forces "shall be considered"; 5.11 alternative provisions add V<sub>p</sub> to the load effect. Findings: `pt_engine` returns V<sub>p</sub> = \|P·sinθ\| (always resisting); the engine treats V<sub>p</sub> sign-consistently (negative entry = detrimental). Effect (PT rect, V<sub>u</sub> 100): V<sub>p</sub> +30 / 0 / −30 → V<sub>r2</sub> 271 / 226 / 175 kip. User decision: project option "V<sub>p</sub> considered — resisting (beneficial)" (default, results unchanged) or "Ignored (V<sub>p</sub> = 0)" — `vp_mode`, `calc_engine.vp_effective` (rect/I + circular, active section and rows), Inputs → Checks card, batch Settings column, report/panel labels; a negative V<sub>p</sub> typed in a row is still used as detrimental. Also fixed: v<sub>u</sub> = \|V<sub>u</sub> − φV<sub>p</sub>\| used the signed V<sub>u</sub> (s<sub>max</sub> threshold, B5 v<sub>u</sub>/f′c) → now \|\|V<sub>u</sub>\| − φV<sub>p</sub>\| per CB5.2. Golden: only the new `inputs.vp_mode` key (no value changed). Pinned `tests/test_shear_methods.py::test_m7_*`. Signed V<sub>p</sub> deferred → M7b. |
| 2026-12-04 | **MP2** | Checked against AASHTO SGS 3rd Ed. (2023, user PDF, §8.4.1–8.4.4, Table 8.4.2-1, §8.5) and Caltrans SDC 2.1 (January 2025, latest on dot.ca.gov; §3.3.3 Table 3.3.3-1, §3.3.5, §3.3.6 Table 3.3.6-1, §5.3.6.2–5.3.6.3). A706 Gr 60 values matched both (f<sub>ye</sub> 68, f<sub>ue</sub> 95, ε<sub>sh</sub> by bar, ε<sub>su</sub>/ε<sub>su</sub><sup>R</sup> 0.120/0.090 ≤ #10, 0.090/0.060 ≥ #11), ε<sub>co</sub> 0.002, ε<sub>sp</sub> 0.005, Mander ε<sub>cu</sub>. User decision: "make the switch so user can choose the model per each code" → two presets, `sgs` (AASHTO SGS 3rd Ed.) and `sdc` (Caltrans SDC 2.1), in `mphi_engine` (M–φ tab, report §13.4, Excel batch). Changes vs the old single preset: first yield = first reinforcing bar yield only and equal areas beyond first yield (SGS 8.5 / SDC 5.3.6.3, both presets); ε<sub>su</sub><sup>R</sup> from the extreme tension bar; SGS: A615 Gr 60 strains (ε<sub>su</sub><sup>R</sup> 0.060 / 0.040, ε<sub>su</sub> 0.090 / 0.060) when A615 is selected; SDC: f′<sub>ce</sub> = 1.3f′c ≥ 5 ksi (Eq. 3.3.6-4), E<sub>c</sub> = 33w<sup>1.5</sup>√f′<sub>ce</sub> (Eq. 3.3.6-1), A706 Gr 80 row (85 / 112 ksi, ε<sub>su</sub> 0.095, ε<sub>su</sub><sup>R</sup> 0.07 / 0.060, ε<sub>sh</sub> 0.0074), A615 → A706 values with a note (§3.3.3 requires A706). Service model unchanged (nominal LRFD, user 2026-12-04); generic "confined" model unchanged (CSiBridge benchmarks still pinned). Effect (36 in circular, P = −500 kip): A706 M<sub>p</sub> −0.8 % (area balance); A615 under SGS φ<sub>u</sub> −20 %. Pinned `tests/test_mphi_engine.py::test_seismic_presets_use_code_materials`, `test_seismic_preset_first_yield_is_first_bar_yield`, `test_ultimate_ductility_and_equal_area[sgs/sdc]`. Remaining points → MP4. |
| 2026-12-04 | PH1 | User decision: the current φ-override setup is correct and stays; when to apply φ = 1.0 (Extreme Event, Art. 5.12.5.3.4b → 1.3.2.1) or 0.9 (5.11.4.1.2) is the user's call, so the unread Art. 1.3.2.1 / §5.11.3 wording no longer blocks anything. Behaviour (`get_phi_flex(…, phi_c, phi_t)`): φ<sub>f</sub> override = tension-controlled bound, φ<sub>c</sub> override = compression-controlled bound (also the P<sub>r</sub> cap at P<sub>n,max</sub>), linear between; used for single-section flexure, P-M rows and the longitudinal check (rect/I and circular). For a constant φ on columns / transition sections tick both. |
| 2026-12-04 | **B5-LB** | User decision after review of industry practice: values below the printed table range use the first row/column — Tables B5.2-1/-2 label them "≤ 0.075", "≤ −0.20", "≤ 5" and CB5.2 applies a cell over a range of values. Reverses the lower-bound part of D19; upper bounds (v<sub>u</sub>/f′c > 0.250, ε<sub>x</sub>·1000 > 1.00 / 2.00, s<sub>xe</sub> > 80 in) stay "not applicable". `calc_engine.lookup_b5` returns a `note`; shear key `b5_table_note`; Method 3 applicability panel/report updated. Golden: only Method 3 values changed (37 active sections, 580 row results invalid → valid, all v<sub>u</sub>/f′c ≤ 0.075); no flexure/shear status changed; Methods 1/2 unchanged; baseline regenerated. Pinned `tests/test_shear_methods.py::test_b5lb_*` and the updated `test_b5_applicability_values_reproduce_engine`. |
| 2026-12-04 | **C10** | User go-ahead ("we should be just doing strain compatibility"). §5.6.3.2.4 (other cross-sections: "an analysis based on the assumptions specified in Article 5.6.2") / C5.6.3.1.1. `circ_engine._flex_state` now uses the P-M curve's tendon model: ε<sub>p</sub> = f<sub>pe</sub>/E<sub>p</sub> + 0.003(d<sub>p</sub> − c)/c, f<sub>ps</sub> = min(\|ε<sub>p</sub>\|·E<sub>p</sub>, f<sub>py</sub>)·sign; a tendon above the NA stays in the equilibrium (was excluded) but is not used for d<sub>t</sub> / d<sub>e</sub>. Single-section M<sub>r</sub> now equals the P-M curve at P = 0 (≤ 0.2 %). Effect, D = 36 in, 12 #9, 6 strands: d<sub>p</sub> = 6 in M<sub>r</sub> 9818 → 9591 kip-in (old −2.4 % unconservative), d<sub>p</sub> = 30 in 16312 → 16240, d<sub>p</sub> = 18 in 12657 → 12804. Note: with f<sub>pe</sub> = 0 (not entered) strain compatibility gives a much lower f<sub>ps</sub> than the formula (d<sub>p</sub> = 30: 15021 vs 16312) — enter f<sub>pe</sub>. Removed from `CIRC_UNVERIFIED`. Rect/I unchanged. Pinned `tests/test_circular.py::test_c10_*` (fail on the old engine). |
| 2026-12-04 | **IE2** | User decision: "the prestressed sections by definition should be uncracked" → for prestressed sections (A<sub>ps</sub> > 0) I<sub>eff</sub> = I<sub>g</sub> when the Service III tension check (Table 5.9.2.3.2b-1 limits, gross section, active row M<sub>s</sub> / P<sub>s</sub> / f<sub>pe</sub> / d<sub>p</sub>, same `_pt_row_service_check` as the rows) is OK — Art. 5.6.3.5.2a (MD p. 5-47): "For prestressed members meeting the tensile stress limits of Article 5.9.2.3.2b, instantaneous deflections may be calculated based on I<sub>g</sub>." Otherwise I<sub>eff</sub> = None ("n/a, cracked-section analysis needed"; the table is stated for nonprestressed members and its M<sub>cr</sub> ignores prestress). `calc_engine.ieff_with_prestress` (rect/I and circular), new flexure keys `Ieff_basis` (table / pt_uncracked / pt_cracked) and `Ieff_srv3`. Judgement: the check uses the active row's service moment M<sub>s</sub> with the Service III limit, whatever the row's load case. Golden: no value changed (all 60 PT cases pass Service III and already had I<sub>e</sub> = I<sub>g</sub>); baseline regenerated for the two new keys. Pinned `tests/test_aashto_ch5_verified.py::test_ie2_*`. |
| 2026-12-04 | **IE1** | User supplied the image of Table 5.6.3.5.2a-1 and chose "switch to the table". Table: M<sub>a</sub> ≤ (2/3)M<sub>cr</sub> → I<sub>e</sub> = I<sub>g</sub>; M<sub>a</sub> > (2/3)M<sub>cr</sub> → I<sub>e</sub> = I<sub>cr</sub> / [1 − ((2/3)M<sub>cr</sub>/M<sub>a</sub>)²(1 − I<sub>cr</sub>/I<sub>g</sub>)]; M<sub>cr</sub> = f<sub>r</sub>I<sub>g</sub>/y<sub>t</sub> (Eq. 5.6.3.5.2a-1, legible in the MD). Implemented as `calc_engine.ieff_table` (rect/I and circular); labels and report §13.3 now cite Table 5.6.3.5.2a-1; the report's former "Eq. 5.6.3.5.2-1" for Branson was not a BDS-10 equation and is gone. Golden rect/I baseline regenerated after a reviewed old-vs-new leaf diff: only 20 `flexure.Ieff` values changed, all lower (new/old 0.38–0.95; Rect_Slim_Deep 62 208 = I<sub>g</sub> → 28 349 in⁴ with (2/3)M<sub>cr</sub> < M<sub>a</sub> < M<sub>cr</sub>). Pinned `tests/test_aashto_ch5_verified.py::test_ie1_*`. Prestressed scope closed by IE2. |
| 2026-12-04 | **BT3** | Re-diagnosed and fixed (user go-ahead 2026-12-04, scope "all"). The logged defect was not one: `fpe_input`, `pt_fci`, `pt_fci_chk` are fixed-ksi fields (not in `INPUT_FIELD_KINDS`, never converted or relabelled), so raw reads are consistent; the batch inputs are always kip/in/ksi since 2026-12-03. Real defects (display units ≠ kip/in only) fixed in `index.html`: `pt_H` (humidity %) was mapped as a length (70 → 5.83 "ft" sent as H); `runPtCalc` / `syncApsToTab` / PT defaults read h, b, E<sub>p</sub>, f′c, w<sub>c</sub>, f<sub>pj</sub>, strand area raw; `pushPtToRow` wrote d<sub>p</sub>/f<sub>pe</sub>/V<sub>p</sub> into display cells unconverted; saved-state demand rows went to the engine raw (Project Summary, `computeDCsForState`, `computeDCsCirc`; new `_stateDemandRowsToEngine`); Service-subtab headers were hard-coded; report A<sub>s</sub>-needed / torsion spacing used display f<sub>y</sub> / s. User decision: demand-row x is in the display length and converted to ft for the PT profile. Pinned `tests/test_section_units_contract.py` (5 tests, fail on the old file); browser check lbf/ft vs kip/in: identical `calculate_pt` payload except U1 rounding. See FIXES_SUMMARY.md. |
| 2026-12-04 | H1 | Obsolete: the circular / review / Chapter-5 work was committed (history up to `9fcbbf2`). No pre-commit hook is installed in `.git/hooks`. User agreed to close. |
| 2026-12-03 | **BT2** | User decision: keep the single-section clamp `if As <= 0 and Aps <= 0: Mn = 0` (calc_engine.do_flexure; conservative) - the row Mr used for every D/C follows the P-M curve. Investigation: the hogging 239 kip-in (16x30, 4 #9 bottom only, Pu = 0) is a real plane-section equilibrium (fine-grid re-solve; user's AdSec 24x12 / 4 #8 bottom: engine 3.6 vs AdSec ~3 kip-ft at P = 0); sagging 5434.8 vs 5437.0 = chord interpolation of the 40-step sweep (0.04 %). The sign defect found on the way was PM1. Strict xfail replaced by `tests/test_batch_runner.py::test_row_mr_follows_curve_and_single_section_clamps_without_tension_steel`. |
| 2026-12-03 | **PM1** | Fixed (user go-ahead 2026-12-03). `calc_engine.get_mr_at_pu(curve, Pu, direction)` / `get_pm_equilibrium_at_pu` / new `pm_signed_at_pu`: capacity signed in the demand direction (+1 sagging curve, -1 hogging), 0 where the branch has crossed to the opposite sign; new `pm_opposite_side_ng` flags rows whose (Pu, Mu) lies beyond the OPPOSITE branch (`row_results[i].pmOutside`, flexStatus NG) - e.g. centroidal tension on unequal top/bottom steel. Used by rect/I and circular rows and single-section flexure; `direction=None` legacy abs() kept only for the symmetric column-on-shaft envelope (`colshaft_lrfd._Curve`). Evidence: user's AdSec model (24x12, 4 #8 bottom) - engine curve matches AdSec on both branches (P = 0 hogging 3.6 vs ~3 kip-ft; P = -100: 87 vs ~88; P = +25: boundary -17.4 vs ~-18 kip-ft, i.e. no hogging capacity); hand check of centroidal tension at M = 0: max phiPn = 0.9*2*As,top*fy (3 #5 top -> 100 kip). Golden rect/I baseline regenerated after a reviewed old-vs-new leaf diff: only 87 values changed - 24 row Mr 461.1 / 436.6 -> 0 (Tens_Hog, bottom bars only, already NG) and 63 flexStatus OK -> NG (Pure_Tens 200 kip, M = 0, asymmetric sections: Rect_TopBot_Asym, Rect_Slim_Deep, I_Asym_Flanges, Rect_BotOnly_PT, I_Asym_PT, Rect_Wide_Shallow multirow); symmetric sections unchanged. App: D/C flexure shows inf with a tooltip for such rows; Excel batch D/C 'inf' + message. Pinned `tests/test_pm_sign.py`. |
| 2026-12-02 | CX1 | CSiBridge extractor "Multiple values, if possible" checked live on "Structure A_v3.2 Strength_v1 FBM" (CSiBridge 27.1.0), `test combo` = 1.0 WindS - STR V (LinearStaticMultiStep, 20 steps) + 1.0 LRV+BR+IMR Vert (MovingLoad), group ALL COLUMNS (202 stations): Combo = 2 gives `Max Step n` / `Min Step n` rows with StepNum (20 x 2 per station); every row reproduced within the 0.001 table rounding as wind step n + moving-load envelope max / min. Combo = 3 (correspondence) rows reproduced as wind step k* (the step with the extreme of that DOF, all six forces from that step) + the moving-load corresponding set; alternatives (wind envelope, moving-load envelope, last step) fail on all 2424 rows. MultistepStatic does not change combo output. Bug found and fixed: null StepNum / StepLabel were written as text "None". Not an AASHTO item. |
| 2026-10-19 | **S6** | User supplied page images of AASHTO LRFD 10th Art. 4.5.3.2.2b (pp. 4-15/4-16: Eqs. 4.5.3.2.2b-1 … -6, φK = 0.75 concrete, Pe per K for braced (δb) / unbraced (δs) frames, ΣPu/ΣPe for a bent group, Cm only for braced members without transverse loads) and the §5.6.4.3 EI equations (Eqs. 5.6.4.3-1 / -2, larger governs); transcribed verbatim in `AASHTO 10 Ch 5 MD/Art_4.5.3.2.2b_user_supplied.md` (the only citation source for these). Implemented in `colshaft_slender.make_magnifier` (rulings M1–M12); hand-calculation tests `tests/test_colshaft_slender.py::test_hand_calc_braced` / `test_hand_calc_unbraced`. Interpretations still open: E20, E21, E22. |
| 2026-10-19 | E19 | User supplied Table C4.6.2.5-1 (same file): unbraced default K now the DESIGN values — fixed-free = case (e) K = 2.1, fixed-fixed (top rotation fixed, translation free) = case (d) K = 1.2; braced = 1.0 (C5.6.4.3; case (c)), with a separate braced K (`K_braced`) for δb (ruling M2). Buckling-analysis K override unchanged. `colshaft_slender.TABLE_K`, `resolve_K_unbraced` / `resolve_K_braced`. Superseded text: Column-on-shaft slenderness screen (user decision 2026-10-19): unbraced default K uses Euler ideal values (2.0 / 1.0), not the AASHTO Table C4.6.2.5-1 design values (Chapter 4 not available); replace when the user supplies the table. Verified basis used: C5.6.4.3 "For members braced against sidesway, the effective length factor, K, is taken as 1.0, unless it is shown by analysis that a lower value may be used." / "For members not braced against sidesway, K is determined with due consideration for the effects of cracking and reinforcement on relative stiffness and is taken as not less than 1.0." A buckling-analysis K (`K_source` "analysis") overrides; unbraced K < 1.0 from analysis is accepted with a warning. (`colshaft_slender.resolve_K`, `EULER_K`; per-axis `end_condition` fixed-free (default) / fixed-fixed.) |
| 2026-10-19 | E15 | Controller ruling 8-12 (column-on-shaft fix round 1): the interface-based replacement guard accepted non-physical solves (reviewer probes: P-Δ reversing the head, post-buckled states with interface M = −39534 / −94009 vs M_base 5000). Strength rows are now applied directly at the top of the shaft (shaft-alone p-y solve, Hcol = 0, V_head = V_base, M_head = −M_base so the interface moment equals M_base in the same sense as V; shaft P-Δ only, axial = −_Pmin, EI_shaft from M-φ at P_dead) and the solver's own stability guard is used as reported; a governing row unstable on every bound makes the final check "Shaft p-y strength solve" NG (ruling 8-13). Pinned `tests/test_colshaft_engine.py::test_head_moment_same_sense_as_shear`, `test_strength_rows_through_pile`, `test_inground_moment_grows_with_axial`, `test_unstable_strength_row_rejected_by_solver_guard`, `test_py_strength_check_ng_when_row_skipped`. |
| 2026-10-19 | E16 | Controller ruling 8-14: P_dead = SUM over the Dead-category cases of each case's most compressive base axial (spec §4.4 "sum of Dead rows"); a single Dead case named DC/DW/SW/SELF adds a warning. Pinned `tests/test_colshaft_engine.py::test_p_dead_is_sum_of_dead_cases`. |
| 2026-10-18 | E12 | Controller ruling (user-authorised column-on-shaft work): the column-on-shaft LRFD design must not pass a cage that fails the engine's longitudinal check for V(+T) (`long_ok_2`, Eq. 5.7.3.5-1 / 5.7.3.6.3-1, Method 2). `colshaft_lrfd` includes it in the transverse pass; `design_member` steps the longitudinal cage up (increasing As) whenever the transverse search fails for a shear-side reason (shear NG, Tr < Tu, long_ok_2; ruling 6-3). Pinned `tests/test_colshaft_lrfd.py::test_long_vt_check_drives_longitudinal_steel` and `test_shear_side_failure_steps_longitudinal`. **Superseded in part 2026-10-19 by the user:** the check is ENFORCED only when the member's longitudinal bars are terminated/discontinuous (new per-member flag `bars_terminated`, default False; §5.7.3.5: "Eq. 5.7.3.5-1 shall be evaluated where simply-supported girders are made continuous for live loads and where longitudinal reinforcement is discontinuous.") or the row requires torsion consideration (§5.7.3.6.3: "The longitudinal reinforcement in solid sections shall be proportioned to satisfy Eq. 5.7.3.6.3-1"); otherwise it is reported "n/a: bars continuous (§5.7.3.5)" and drives nothing. Single helper `colshaft_lrfd.long_check_enforced`. Pinned `test_long_vt_check_not_enforced_by_default`, `test_long_vt_check_enforced_where_torsion_is_considered`, `tests/test_colshaft_engine.py::test_engine_status_ignores_failing_non_enforced_long_check`. |
| 2026-09-29 | C2b | User confirmed the C5.7.2.8 circular equation d<sub>e</sub> = D/2 + D<sub>r</sub>/π (the image didn't come through in the Markdown). Engine already implemented it; labels updated, removed from `CIRC_UNVERIFIED`. |
| 2026-09-29 | C8b | User supplied the image of Eq. 5.6.4.6-1: ρ<sub>s</sub> = 4A<sub>sp</sub>/(d<sub>c</sub>s) ≥ 0.45(A<sub>g</sub>/A<sub>c</sub> − 1)f'<sub>c</sub>/f<sub>yh</sub> — one combined equation; there is **no Eq. 5.6.4.6-2** (the "-2" was only in this file, never in code). Engine matches (d<sub>c</sub> = D − 2·cover, cover = clear to the hoop → core to the outside of the transverse bar). Labels now cite Eq. 5.6.4.6-1; removed from `CIRC_UNVERIFIED`. |
| 2026-09-29 | **F1** | §5.7.3.4.2 (p. 5-74/5-75): one strain equation, Eq. 5.7.3.4.2-4, for sections with and without min A<sub>v</sub>; the εs<0 bullet reads "recalculated with the denominator of Eq. 5.7.3.4.2-4 replaced by (E<sub>s</sub>A<sub>s</sub> + E<sub>p</sub>A<sub>ps</sub> + E<sub>c</sub>A<sub>ct</sub>)" → base denominator is (E<sub>s</sub>A<sub>s</sub> + E<sub>p</sub>A<sub>ps</sub>). CB5.2 confirms the factor 2 belongs to Appendix B5 (ε<sub>x</sub> = ε<sub>t</sub>/2, Eq. B5.2-3). Factor 2 removed from `do_shear` and `compute_row_capacities`. Impact (180 golden cases): Vr2 lower in 85 active / 1023 row results where min A<sub>v</sub> is present (e.g. 162.3 → 127.4 kip), θ larger, Tr lower accordingly; long-steel demand slightly lower. Pinned `tests/test_aashto_ch5_verified.py`. Circular inherits via `do_shear`. |
| 2026-09-29 | M5 | Same §5.7.3.4.2 bullet: εs<0 denominator E<sub>s</sub>A<sub>s</sub> + E<sub>p</sub>A<sub>ps</sub> + E<sub>c</sub>A<sub>ct</sub> (no factor 2), εs ≥ −0.40×10<sup>−3</sup>. Pinned. |
| 2026-09-29 | R1 | Panel/report already showed the single denominator; now matches the engine. Report note for εs<0 lists the full denominator. |
| 2026-09-29 | F2 | Table 5.6.3.3 (p. 5-45): γ3 values for nonprestressed bars (0.67 A615 Gr 60 … 0.80 A706 Gr 80) and "For prestressing steel, γ3 shall be taken as 1.0." Engine: γ3 = 1.0 when tension-side prestress is present (rect/I, rows, circular); mixed-steel interpretation kept open as D-F2. Mcr changed in 60 PT golden cases, no status light changed. Pinned. γ1 = 1.2 segmental / 1.6 other, γ2 = 1.1 bonded / 1.0 unbonded also confirmed. |
| 2026-09-29 | M3 | §5.7.3.4.1 (p. 5-73): simplified procedure for footings, or nonprestressed sections not subjected to axial tension with ≥ min A<sub>v</sub> (5.7.2.5) or overall depth < 16.0 in. Engine returns `m1_applicable` / `m1_na_reason`; panel and report warn. Information only — does not change Method 1 numbers. Pinned. |
| 2026-09-29 | M4 | §5.7.3.4.2: "If the axial tension is large enough to crack the flexural compression face … the value calculated from Eq. 5.7.3.4.2-4 should be doubled"; §B5.2: "the resulting increase in ε<sub>x</sub> shall be taken into account … the value calculated from Eq. B5.2-4 should be doubled." Method 2 active already doubled; now also B5 ε<sub>x</sub> (both tables, conservative) and demand rows (`epsS`, `dblEps` row keys). Criterion unchanged: gross-section compression-face stress under N<sub>u</sub>, M<sub>u</sub> > f<sub>r</sub>. 3 golden rows changed (B5 becomes invalid). Pinned. |
| 2026-09-29 | M9 | §5.7.3.6.1 only requires transverse reinforcement ≥ sum for shear and concurrent torsion; no V+T stress-interaction equation exists in Chapter 5 (web crushing: Eq. 5.7.3.3-2). The `comb_stress` check (ACI-318 form) is kept, relabelled "supplementary — not an AASHTO LRFD equation", information only (it never drove status). |
| 2026-09-29 | R6b | V<sub>s</sub> cited as Eq. 5.7.3.3-4 (α = 90°) — C5.7.3.3: "Where α = 90 degrees, Eq. 5.7.3.3-4 reduces to"; v<sub>u</sub> cited §5.7.2.8 (B5.2-1 is V<sub>eff</sub> per CB5.2); B5 ε<sub>x</sub> cited Eq. B5.2-3 / B5.2-4. |
| 2026-09-29 | C1 | §5.7.2.8 notation: b<sub>v</sub> "for circular sections, the diameter of the section, modified for the presence of ducts"; C5.7.2.8: "the effective web width can be taken as the diameter of the section". |
| 2026-09-29 | C2 (part) | C5.7.2.8: "Alternatively, d<sub>v</sub> can be taken as 0.9d<sub>e</sub>"; §5.7.2.8: d<sub>v</sub> need not be less than max(0.9d<sub>e</sub>, 0.72h). d<sub>e</sub> equation → C2b (resolved). |
| 2026-09-29 | C3 | §5.7.3.4.2: "The flexural tension side of the member shall be taken as the half-depth containing the flexural tension zone"; A<sub>s</sub> = nonprestressed steel on the flexural tension side. C5.7.2.8 (circular d<sub>v</sub>): reinforcement "in one half of the section". |
| 2026-09-29 | C5 | §5.7.2.1 (A<sub>cp</sub>, p<sub>c</sub>, b<sub>e</sub> ≤ A<sub>cp</sub>/p<sub>c</sub>); §5.7.3.6.2: "For solid sections, A<sub>o</sub> may be taken as the area enclosed by the centerline of the effective width b<sub>e</sub> determined as A<sub>cp</sub>/p<sub>c</sub>" → π(D − b<sub>e</sub>)²/4; §5.7.3.6.3: p<sub>h</sub> = perimeter of the centerline of the closed transverse torsion reinforcement → πD<sub>h</sub>. |
| 2026-09-29 | C6 | §5.7.2.3: torsion transverse reinforcement "may consist of closed stirrups …, a closed cage of welded wire reinforcement …, or ties or hoops" — spirals not listed. Spiral T<sub>n</sub> = 0 retained. |
| 2026-09-29 | C7 | §5.6.4.4 + C5.6.4.4 ("values of 0.85 and 0.80 in Eqs. 5.6.4.4-2 and 5.6.4.4-3"): 0.85 for spirals or hoops closed by full-welded splice / full-mechanical coupler / hooks around longitudinal bars; 0.80 for ties or lap-spliced hoops. §5.2 defines a hoop by those closures. **New input** "Hoop closure" (default lap splice → 0.80, unchanged results; welded/mech./hooks → 0.85 and ρ<sub>s</sub> check). Pinned. |
| 2026-09-29 | C8 (part) | §5.6.4.6: ρ<sub>s</sub> applies to spirals and hoops with welded/mechanical/hooked closure (now checked for such hoops too); f<sub>yh</sub> ≤ 75.0 ksi (100 ksi only for Art. 5.4.3.3 elements) → capped. §5.10.4.2 / 5.10.4.4: clear spacing ≥ max(1.0 in, 1.33a<sub>g</sub>), c/c ≤ min(6d<sub>b</sub>, 6.0 in), spiral d ≥ 0.375 in; §5.10.4.3 ties: size (#3 / #4 for #11+ or bundles), spacing ≤ min(D, 12 in) or min(D/2, 6 in) for bundles of bars larger than #10 → new information-only "Compression-member detailing" block (panel + report §10.5). Coefficients → C8b (resolved). Pinned. |
| 2026-09-29 | C11 | §5.10.3.1.5: "a unit of bundled bars shall be treated as a single bar of a diameter derived from the equivalent total area" (d<sub>b</sub>√n ✓); ≤ 4 bars per bundle (UI max 3 ✓); bars larger than #11 ≤ 2 per bundle in flexural members → detailing check. |
| 2026-09-29 | C12 | §5.6.4.2: "minimum number of longitudinal reinforcing bars in the body of a column shall be six in a circular arrangement … minimum size of bar shall be #5" → detailing check; optimizer minimum of 6 bars confirmed. |
| 2026-09-29 | (confirms) | §5.6.7 d<sub>c</sub> "to center of the flexural reinforcement located closest thereto" (M1); §5.6.3.3 S<sub>c</sub> / f<sub>cpe</sub> "at extreme fiber … where tensile stress is caused by externally applied loads" (F3, F4). |
| 2026-09-28 | F3 | Mechanics: tendon below centroid decompresses the top fibre → hogging fcpe = P/A − P·e·y<sub>t</sub>/I (clamped ≥ 0). Fixed in `do_flexure`, row Mcr and `circ_engine`. Pinned `tests/test_review_fixes.py`. |
| 2026-09-28 | F4 | Mechanics: cracking is governed by the tension fibre → Sc = I/y<sub>tension fibre</sub> by Mu sign. Rect/circular unchanged (symmetric). Pinned. |
| 2026-09-28 | F5 | Rows now use the active-row Mcr assembly (γ1/γ2/γ3 incl. overrides, fcpe, sign-aware Sc), sign-dependent φ for the Nu term (audit D1), I-section T-shaped cracked section, and the correct compression-steel moment (+A's·fy·(ds − d's)) in the T-branch row Mn. No row status lights changed in the 180 golden cases; long-steel D/C slightly lower for axial-tension rows. |
| 2026-09-28 | F6 | Pure-tension key point uses bar positions from the top face without m_sign — now equals the plotted curve point for both faces. Pinned. |
| 2026-09-28 | R2 | B5 invalid message now shows the engine's `b5_invalid_reason` (panel + report). |
| 2026-09-28 | R3 | Federal header now "AASHTO LRFD 10th Edition (2024)" (engine and excerpt PDF are 10th Ed.). |
| 2026-09-28 | R4 | Report reads engine-unit inputs via `VE()`; checked with length units switched to ft. |
| 2026-09-28 | R5 | I-section report branches test the engine's compression-flange depth `fl.hf`. |
| 2026-09-28 | R6a | Labels: Nu term shown as 0.5Nu/φ<sub>N</sub> (φc compression / φf tension); γ3 annotated by the selected reinforcement spec. |
| 2026-09-28 | M1, D-C2 | dc = cover + stirrup diameter + db/2, consistent with the app's own bar depth (cover is clear to the stirrup). dc +0.5 in for #4 stirrups → s_crack ≈ 1.3 in tighter (conservative). Circular already used the bar-centre distance. Pinned. |
| 2026-09-28 | M2 | Cracked-section axial term uses b·hf + bw·(c_cr − hf) when the NA is in the web. Pinned. |
| 2026-09-28 | M12 | Dead `return profile` removed from `pt_engine.py`. |
| 2026-09-28 | M13 | Row εt uses dt = max(ds, dp) when PT is on the tension side. |
| 2026-09-28 | H2 | Unit labels written with `innerHTML` — "in&amp;sup2;" no longer shown literally. |
| 2026-09-28 | (cross-check) | Excerpt PDF pp. 5-127–5-132 checked against `_PT_LIMITS_DEFAULTS`: 0.65/0.70 f'ci; 0.24λ√f'ci, 0.0948λ√f'ci ≤ 0.2; 0.45 f'c, 0.60φw f'c; 0.19λ√f'c ≤ 0.6, 0.0948λ√f'c ≤ 0.3, unbonded no tension — all match. |
