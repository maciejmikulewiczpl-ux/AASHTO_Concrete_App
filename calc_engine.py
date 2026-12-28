"""
AASHTO LRFD Reinforced Concrete Section Design — Calculation Engine
Pure math, no UI dependencies. All units: kip, in, ksi.
"""
import math
import pt_engine

# ─── Equation Instrumentation ───────────────────────────────────────

class EqBreakdown:
    """Capture detailed equation steps for reporting."""
    def __init__(self, title=""):
        self.title = title
        self.steps = []  # list of {equation, desc, result, units}
    
    def add(self, equation, desc, result, units=""):
        """Add a calculation step. equation can be template with {var} placeholders."""
        self.steps.append({
            "equation": equation,
            "desc": desc,
            "result": round(result, 6) if isinstance(result, float) else result,
            "units": units
        })
        return result
    
    def to_dict(self):
        return {"title": self.title, "steps": self.steps}

def fmt_num(val, decimals=2):
    """Format a number for equation display."""
    if isinstance(val, bool):
        return str(val)
    try:
        return f"{float(val):.{decimals}f}"
    except:
        return str(val)

# ─── Bar Database ───────────────────────────────────────────────────
BARS = {
    2:  {"d": 0.250, "a": 0.05},
    3:  {"d": 0.375, "a": 0.11},
    4:  {"d": 0.500, "a": 0.20},
    5:  {"d": 0.625, "a": 0.31},
    6:  {"d": 0.750, "a": 0.44},
    7:  {"d": 0.875, "a": 0.60},
    8:  {"d": 1.000, "a": 0.79},
    9:  {"d": 1.128, "a": 1.00},
    10: {"d": 1.270, "a": 1.27},
    11: {"d": 1.410, "a": 1.56},
    14: {"d": 1.693, "a": 2.25},
    18: {"d": 2.257, "a": 4.00},
}

# ─── AASHTO LRFD 10th Ed Appendix B5 Tables ───────────────────────
# Tables B5.2-1 (with min transverse reinforcement) and B5.2-2 (without).
# Full transcription verified cell-by-cell against AASHTO LRFD 10th Ed
# PDF on 2026-05-14 (audit decision D20). All 320 values match.
# Used by Method 3 ("Table Method") in do_shear via lookup_b5.
B5_T1_EX_COLS = [-0.20, -0.10, -0.05, 0, 0.125, 0.25, 0.50, 0.75, 1.00]
B5_T1_VU_ROWS = [0.075, 0.100, 0.125, 0.150, 0.175, 0.200, 0.225, 0.250]
B5_T1_THETA = [
    [22.3, 20.4, 21.0, 21.8, 24.3, 26.6, 30.5, 33.7, 36.4],
    [18.1, 20.4, 21.4, 22.5, 24.9, 27.1, 30.8, 34.0, 36.7],
    [19.9, 21.9, 22.8, 23.7, 25.9, 27.9, 31.4, 34.4, 37.0],
    [21.6, 23.3, 24.2, 25.0, 26.9, 28.8, 32.1, 34.9, 37.3],
    [23.2, 24.7, 25.5, 26.2, 28.0, 29.7, 32.7, 35.2, 36.8],
    [24.7, 26.1, 26.7, 27.4, 29.0, 30.6, 32.8, 34.5, 36.1],
    [26.1, 27.3, 27.9, 28.5, 30.0, 30.8, 32.3, 34.0, 35.7],
    [27.5, 28.6, 29.1, 29.7, 30.6, 31.3, 32.8, 34.3, 35.8],
]
B5_T1_BETA = [
    [6.32, 4.75, 4.10, 3.75, 3.24, 2.94, 2.59, 2.38, 2.23],
    [3.79, 3.38, 3.24, 3.14, 2.91, 2.75, 2.50, 2.32, 2.18],
    [3.18, 2.99, 2.94, 2.87, 2.74, 2.62, 2.42, 2.26, 2.13],
    [2.88, 2.79, 2.78, 2.72, 2.60, 2.52, 2.36, 2.21, 2.08],
    [2.73, 2.66, 2.65, 2.60, 2.52, 2.44, 2.28, 2.14, 1.96],
    [2.63, 2.59, 2.52, 2.51, 2.43, 2.37, 2.14, 1.94, 1.79],
    [2.53, 2.45, 2.42, 2.40, 2.34, 2.14, 1.86, 1.73, 1.64],
    [2.39, 2.39, 2.33, 2.33, 2.12, 1.93, 1.70, 1.58, 1.50],
]

B5_T2_EX_COLS = [-0.20, -0.10, -0.05, 0, 0.125, 0.25, 0.50, 0.75, 1.00, 1.50, 2.00]
B5_T2_SXE_ROWS = [5, 10, 15, 20, 30, 40, 60, 80]
B5_T2_THETA = [
    [25.4, 25.5, 25.9, 26.4, 27.7, 28.9, 30.9, 32.4, 33.7, 35.6, 37.2],
    [27.6, 27.6, 28.3, 29.3, 31.6, 33.5, 36.3, 38.4, 40.1, 42.7, 44.7],
    [29.5, 29.5, 29.7, 31.1, 34.1, 36.5, 39.9, 42.4, 44.4, 47.4, 49.7],
    [31.2, 31.2, 31.2, 32.3, 36.0, 38.8, 42.7, 45.5, 47.6, 50.9, 53.4],
    [34.1, 34.1, 34.1, 34.2, 38.9, 42.3, 46.9, 50.1, 52.6, 56.3, 59.0],
    [36.6, 36.6, 36.6, 36.6, 41.2, 45.0, 50.2, 53.7, 56.3, 60.2, 63.0],
    [40.8, 40.8, 40.8, 40.8, 44.5, 49.2, 55.1, 58.9, 61.8, 65.8, 68.6],
    [44.3, 44.3, 44.3, 44.3, 47.1, 52.3, 58.7, 62.8, 65.7, 69.7, 72.4],
]
B5_T2_BETA = [
    [6.36, 6.06, 5.56, 5.15, 4.41, 3.91, 3.26, 2.86, 2.58, 2.21, 1.96],
    [5.78, 5.78, 5.38, 4.89, 4.05, 3.52, 2.88, 2.50, 2.23, 1.88, 1.65],
    [5.34, 5.34, 5.27, 4.73, 3.82, 3.28, 2.64, 2.26, 2.01, 1.68, 1.46],
    [4.99, 4.99, 4.99, 4.61, 3.65, 3.09, 2.46, 2.09, 1.85, 1.52, 1.31],
    [4.46, 4.46, 4.46, 4.43, 3.39, 2.82, 2.19, 1.84, 1.60, 1.30, 1.10],
    [4.06, 4.06, 4.06, 4.06, 3.20, 2.62, 2.00, 1.66, 1.43, 1.14, 0.95],
    [3.50, 3.50, 3.50, 3.50, 2.92, 2.32, 1.72, 1.40, 1.18, 0.92, 0.75],
    [3.10, 3.10, 3.10, 3.10, 2.71, 2.11, 1.52, 1.21, 1.01, 0.76, 0.62],
]


# ─── Helper Functions ───────────────────────────────────────────────

def interp_b5(row_vals, col_vals, theta_grid, beta_grid, row_val, col_val):
    """Bilinear interpolation in AASHTO B5 tables."""
    r = max(row_vals[0], min(row_val, row_vals[-1]))
    c = max(col_vals[0], min(col_val, col_vals[-1]))
    ri = 0
    for i in range(len(row_vals) - 1):
        if r >= row_vals[i] and r <= row_vals[i + 1]:
            ri = i
            break
        if i == len(row_vals) - 2:
            ri = i
    ci = 0
    for i in range(len(col_vals) - 1):
        if c >= col_vals[i] and c <= col_vals[i + 1]:
            ci = i
            break
        if i == len(col_vals) - 2:
            ci = i
    rr = (r - row_vals[ri]) / (row_vals[ri + 1] - row_vals[ri]) if row_vals[ri + 1] != row_vals[ri] else 0
    cr = (c - col_vals[ci]) / (col_vals[ci + 1] - col_vals[ci]) if col_vals[ci + 1] != col_vals[ci] else 0
    def interp_grid(g):
        v00, v01 = g[ri][ci], g[ri][ci + 1]
        v10, v11 = g[ri + 1][ci], g[ri + 1][ci + 1]
        return v00 * (1 - rr) * (1 - cr) + v01 * (1 - rr) * cr + v10 * rr * (1 - cr) + v11 * rr * cr
    return {"theta": interp_grid(theta_grid), "beta": interp_grid(beta_grid)}


def lookup_b5(has_min_av, ex, vufc, sxe):
    """Look up θ and β from AASHTO LRFD 10th Ed Appendix B5 tables.

    Returns dict with either:
      {'valid': True, 'theta': float, 'beta': float, 'note': str}  — inside or below the table range
      {'valid': False, 'reason': str}                              — above the table range

    D19 (2026-05-14) made ANY out-of-bounds input invalid. B5-LB (2026-12-04, user decision) reverses the
    lower bounds: the printed Tables B5.2-1/-2 label the first row/column "≤ 0.075", "≤ −0.20", "≤ 5" and
    CB5.2 applies a cell over a range of values, so values below them use the first row/column (interp_b5
    clamps). Upper bounds (vu/f'c > 0.250, εx above the last column, sxe > 80 in) stay invalid.
    """
    ex1000 = ex * 1000
    notes = []
    if ex1000 < -0.20:
        notes.append(f'εx·1000 = {ex1000:.3f} ≤ −0.20 → first column')
    if has_min_av:
        if ex1000 > 1.00:
            return {'valid': False,
                    'reason': f'εx·1000 = {ex1000:.3f} above Table B5.2-1 max (+1.00)'}
        if vufc < 0.075:
            notes.append(f'vu/fc = {vufc:.3f} ≤ 0.075 → first row of Table B5.2-1')
        if vufc > 0.250:
            return {'valid': False,
                    'reason': f'vu/fc = {vufc:.3f} above Table B5.2-1 max (0.250) — section likely overstressed'}
        result = interp_b5(B5_T1_VU_ROWS, B5_T1_EX_COLS, B5_T1_THETA, B5_T1_BETA, vufc, ex1000)
    else:
        if ex1000 > 2.00:
            return {'valid': False,
                    'reason': f'εx·1000 = {ex1000:.3f} above Table B5.2-2 max (+2.00)'}
        if sxe < 5:
            notes.append(f'sxe = {sxe:.2f} in ≤ 5 in → first row of Table B5.2-2')
        if sxe > 80:
            return {'valid': False,
                    'reason': f'sxe = {sxe:.2f} in above Table B5.2-2 max (80 in)'}
        result = interp_b5(B5_T2_SXE_ROWS, B5_T2_EX_COLS, B5_T2_THETA, B5_T2_BETA, sxe, ex1000)
    result['valid'] = True
    result['note'] = '; '.join(notes)
    return result


def get_phi_flex(code_edition, section_class, eps_t, ecl, etl, phi_c=None, phi_t=None):
    """Flexural resistance factor per AASHTO LRFD 10th Ed §C5.5.4.2.

    Bond assumption (audit decision D9, 2026-05-14): all PT (PP and CIP_PT)
    is treated as BONDED. AASHTO 10th Ed §5.5.4.2 distinguishes bonded PT
    (φ ceiling 1.00) from unbonded PT (φ ceiling 0.90); this engine does not
    expose a bond-type input. Users with unbonded PT must override φ_f via
    factor_overrides. The bonded case is the typical bridge condition
    (grouted-duct PT). Caltrans amendments add a CIP-PT curve with slope
    0.20 / ceiling 0.95 — implemented in the CA branch below.

    phi_c / phi_t: user overrides (factor_overrides "phi_c_f" / "phi_f_f") of
    the compression- / tension-controlled values, e.g. Extreme Event φ = 1.0
    (Art. 5.12.5.3.4b → 1.3.2.1) or 0.9 for seismic columns (Art. 5.11.4.1.2).
    The transition between εcl and εtl stays linear. None = code value.
    """
    if phi_c is not None or phi_t is not None:
        lo = 0.75 if phi_c is None else phi_c
        hi = get_phi_flex(code_edition, section_class, 1.0, ecl, etl) if phi_t is None else phi_t
        et = abs(eps_t)
        if et <= ecl:
            return lo
        if et >= etl:
            return hi
        return lo + (hi - lo) * (et - ecl) / (etl - ecl)
    et = abs(eps_t)
    if et <= ecl:
        return 0.75
    if code_edition == "CA":
        if section_class == "PP":
            if et >= etl:
                return 1.0
            return min(max(0.75 + 0.25 * (et - ecl) / (etl - ecl), 0.75), 1.0)
        elif section_class == "CIP_PT":
            if et >= etl:
                return 0.95
            return min(max(0.75 + 0.20 * (et - ecl) / (etl - ecl), 0.75), 0.95)
        else:
            if et >= etl:
                return 0.9
            return min(max(0.75 + 0.15 * (et - ecl) / (etl - ecl), 0.75), 0.9)
    else:
        is_prestressed = section_class in ("PP", "CIP_PT")
        if is_prestressed:
            if et >= etl:
                return 1.0
            return min(max(0.75 + 0.25 * (et - ecl) / (etl - ecl), 0.75), 1.0)
        else:
            if et >= etl:
                return 0.9
            return min(max(0.75 + 0.15 * (et - ecl) / (etl - ecl), 0.75), 0.9)


def phi_flex_overrides(I):
    """(phi_c, phi_t) user overrides for get_phi_flex; None where not overridden."""
    fo = I.get("factor_overrides") or {}
    return fo.get("phi_c_f"), fo.get("phi_f_f")


def fy_flex(I):
    """Longitudinal yield for flexural strength only (Mn, P-M curve, Pn_max): the optional input 'fy_flex'
    (batch "Flexure: expected steel yield", 68/60*fy, 2026-12-09) or fy_long. Strain limits (ecl/etl),
    crack control and the Eq. 5.7.3.6.3-1 longitudinal check always use the specified fy_long."""
    return I.get("fy_flex") or I["fy_long"]


def vp_effective(I, Vp):
    """M7 (2026-12-04, user decision): vp_mode "beneficial" (default) uses the row Vp as entered (positive =
    resisting, Art. 5.7.3.3; a negative entry stays detrimental); "ignore" takes Vp = 0."""
    return 0.0 if (I.get("vp_mode") or "beneficial") == "ignore" else (Vp or 0.0)


def crack_layer(I, side):
    """Art. 5.6.7: "the spacing, s, of nonprestressed reinforcement in the layer closest to the tension face".
    side 'bot' | 'top' (service tension face) -> (n, db, s, note). Multi-row: the row nearest that face.
    s = entered spacing (spacing mode) or c/c over the clear width b - 2·cover - 2·d_stirrup - db.
    One bar: s = width of the tension face (F5b, user decision 2026-12-04; judgement - the ACI 318
    convention, no AASHTO rule)."""
    rows = [r for r in (I.get(f"mr_rows_{side}") or []) if r.get("n")]
    s_in = None
    if rows:
        r = max(rows, key=lambda r: r["d"]) if side == "bot" else min(rows, key=lambda r: r["d"])
        n, db, s_in = int(r["n"]), r.get("db") or I[f"bar_d_{side}"], r.get("s")
    else:
        n, db, s_in = int(round(I.get(f"nBars_{side}") or 0)), I[f"bar_d_{side}"], I.get(f"s_bar_{side}")
    if s_in and s_in > 0:
        return n, db, s_in, "entered spacing"
    if n > 1:
        dst = I["shBar_d"] if I.get("Av", 0) > 0 else 0
        return n, db, (I["b"] - 2 * I["cover"] - 2 * dst - db) / (n - 1), ""
    return n, db, I["b"], "single bar: s = width of the tension face (judgement, not AASHTO text)"


def crack_applies(I, Ms, Ps, fr):
    """Art. 5.6.7 scope: "tension in the cross-section exceeds 80 percent of the modulus of rupture ... at the
    applicable service limit state" -> (maximum tension, applies, opposite face needs PT review)."""
    h, yb_c = I["h"], I["yb_centroid"]
    P = (I.get("fpe", 0) or 0) * I.get("Aps", 0) if I.get("hasPT") else 0.0
    dp = I.get("dp", 0) or 0
    e = (dp - yb_c) if (P > 0 and dp > 0) else 0.0
    f_top, f_bot = _pt_fiber_stress(P, Ms, I["Ag"], I["Ig"], e, yb_c, h - yb_c, Ps_kip=Ps)
    f_t = f_bot if Ms >= 0 else f_top
    opposite = f_top if Ms >= 0 else f_bot
    review = P > 0 and opposite > 0.8 * fr
    return max(f_t, opposite), max(f_t, opposite) > 0.8 * fr, review


# Crack-control fss source (5.6.7, user decisions 2026-12-11): 'actual' = calculated fss (default);
# 'capped' = calculated fss, not more than 0.6·fy (5.6.7 "not to exceed 0.60 fy"); 'simplified' = 0.6·fy
# always. 'strict' uses actual stress and enforces the limit in addition to spacing.
CRACK_MODES = ("actual", "capped", "simplified", "strict")


def strict_crack_dc(mode, stress, limit, spacing, allowable):
    """Report the governing strict check independently of the stress exceedance flag."""
    if mode != "strict":
        return {}
    if stress is None:
        return {"crackDC": None, "crackGoverning": None}
    stress_dc = stress / limit if limit > 0 else math.inf
    spacing_dc = spacing / allowable if allowable > 0 else math.inf
    dc = max(stress_dc, spacing_dc)
    return {"crackDC": dc if math.isfinite(dc) else "inf",
            "crackGoverning": "Stress" if stress_dc >= spacing_dc else "Spacing"}


def add_crack_stress_failure(breakdown, stress, limit):
    breakdown.add(f"fss = {fmt_num(stress, 2)} ksi > 0.6·fy = {fmt_num(limit, 2)} ksi",
                  "5.6.7: stress D/C = fss / (0.6·fy)", stress / limit if limit > 0 else "inf", "")


def crack_mode_of(I):
    m = I.get("crack_mode") or "actual"
    return m if m in CRACK_MODES else "actual"


def crack_fss_used(mode, fss_calc, fy):
    """fss behind s_max (Eq. 5.6.7-1) for the selected mode; fss_calc >= 0 (net compression -> 0)."""
    if mode == "simplified":
        return 0.6 * fy
    if mode == "capped":
        return min(fss_calc, 0.6 * fy)
    return fss_calc


def phi_cc_of(I):
    """Compression-controlled φ: 0.75 (5.5.4.2) unless overridden (phi_c_f)."""
    pc = phi_flex_overrides(I)[0]
    return 0.75 if pc is None else pc


def service_state(I, Ms, Ps):
    """Service strain plane for crack-control fss under Ms + Ps by strain compatibility, via the M-phi
    fibre engine (mphi_engine.service_strain_state: linear concrete in compression, no tension, nominal
    materials; user decision 2026-12-09). None for prestressed sections (they keep the superposition fss)."""
    import mphi_engine  # local import: mphi_engine imports calc_engine
    return mphi_engine.service_strain_state(I, Ms, Ps)


# ─── Derived Constants ──────────────────────────────────────────────

def _ec_aashto(fc, K1=1.0, wc=0.145):
    """AASHTO LRFD 5.4.2.4-1: Ec = 120000 * K1 * wc^2 * f'c^0.33  (ksi; wc in kcf)."""
    return 120000.0 * K1 * (wc ** 2) * (fc ** 0.33)


def ieff_table(Ma, Mcr, Ig, Icr):
    """BDS-10 Table 5.6.3.5.2a-1 (Bischoff & Scanlon 2008; user-supplied table image 2026-12-04):
    Ma <= (2/3)Mcr -> Ie = Ig;  else Ie = Icr / [1 - ((2/3)Mcr/Ma)^2 * (1 - Icr/Ig)], capped at Ig."""
    Ma = abs(Ma)
    if Ig <= 0 or Ma <= (2.0 / 3.0) * Mcr:
        return Ig
    den = 1.0 - ((2.0 / 3.0) * Mcr / Ma) ** 2 * (1.0 - Icr / Ig)
    return min(Icr / den, Ig) if den > 0 else Ig


def ieff_with_prestress(I, Ms, Ps, Ig, Ieff_tab):
    """I_eff basis (IE2, user decision 2026-12-04). Table 5.6.3.5.2a-1 is stated "For nonprestressed
    members"; Art. 5.6.3.5.2a: "For prestressed members meeting the tensile stress limits of Article
    5.9.2.3.2b, instantaneous deflections may be calculated based on Ig."  Prestressed: Service III
    tension check (gross section, row Ms / Ps / fpe / dp) OK -> Ig; else None (cracked-section analysis
    needed; the table's Mcr = fr*Ig/yt ignores prestress).  Returns (Ieff, basis, srv3_status)."""
    Aps = I.get("Aps", 0) or 0
    if not (Aps > 0 and I.get("hasPT")):
        return Ieff_tab, "table", None
    fpe = I.get("fpe", 0) or 0
    chk = _pt_row_service_check(I, "service_III", 0.0, fpe * Aps, Ms, I.get("dp", 0) or 0,
                                Ps_kip=Ps, fpe_used=fpe, Aps_used=Aps)
    if chk["status"] == "OK":
        return Ig, "pt_uncracked", chk["status"]
    return None, "pt_cracked", chk["status"]


def derive_constants(I):
    """Compute derived constants from raw inputs and attach to I dict."""
    # Backward compatibility: if caller passes fy (old format), split into fy_long / fy_trans
    if "fy_long" not in I:
        I["fy_long"] = I.get("fy", 60)
    if "fy_trans" not in I:
        I["fy_trans"] = I.get("fy_long", 60)

    fc = I["fc"]
    fy_long = I["fy_long"]
    fy_trans = I["fy_trans"]
    Es = I["Es"]
    # Concrete unit weight wc (kcf) and AASHTO 5.4.2.4 K1 — defaults match
    # normal-weight concrete at the AASHTO simplification (≈ 2523·f'c^0.33).
    I["K1"] = I.get("K1", 1.0)
    I["wc"] = I.get("wc", 0.145)
    Ec = I["Ec"]
    fpu = I["fpu"]
    fpy = I["fpy"]

    # Apply factor overrides if provided
    fo = I.get("factor_overrides", {})
    if "alpha1_f" in fo:
        I["alpha1"] = fo["alpha1_f"]
    else:
        I["alpha1"] = max(0.75, 0.85 - 0.02 * max(fc - 10, 0))
    if "beta1_f" in fo:
        I["beta1"] = fo["beta1_f"]
    else:
        I["beta1"] = max(min(0.85, 0.85 - 0.05 * (fc - 4)), 0.65)
    if "phi_v_f" in fo:
        I["phi_v"] = fo["phi_v_f"]
    if "lambda_f" in fo:
        I["lam"] = fo["lambda_f"]
    if "gamma_e_f" in fo:
        I["gamma_e"] = fo["gamma_e_f"]

    I["k_pt"] = 2 * (1.04 - fpy / fpu) if fpu > 0 else 0
    I["n_mod"] = Es / Ec if Ec > 0 else 0
    I["ey"] = fy_long / Es if Es > 0 else 0
    # ecl / etl: auto-compute from fy_long per 5.6.2.1 unless user overrides
    # Compression-controlled strain limit:
    #   fy_long <= 60:  fy_long/Es but <= 0.002
    #   fy_long = 100:  0.004
    #   60 < fy_long < 100: linear interpolation
    #   Prestressed: 0.002
    if I.get("ecl_override"):
        pass  # keep user value
    else:
        if fy_long <= 60:
            I["ecl"] = min(fy_long / Es, 0.002) if Es > 0 else 0.002
        elif fy_long >= 100:
            I["ecl"] = 0.004
        else:
            I["ecl"] = 0.002 + (0.004 - 0.002) * (fy_long - 60) / (100 - 60)
    # Tension-controlled strain limit:
    #   fy_long <= 75 and prestressed: 0.005
    #   fy_long = 100: 0.008
    #   75 < fy_long < 100: linear interpolation
    if I.get("etl_override"):
        pass  # keep user value
    else:
        if fy_long <= 75:
            I["etl"] = 0.005
        elif fy_long >= 100:
            I["etl"] = 0.008
        else:
            I["etl"] = 0.005 + (0.008 - 0.005) * (fy_long - 75) / (100 - 75)

    bar = BARS.get(I["barN_bot"], BARS[7])
    I["bar_d_bot"] = bar["d"]
    I["bar_a_bot"] = bar["a"]
    I["As_bot"] = I["nBars_bot"] * bar["a"]
    # Multi-row override: use actual total As if provided
    if I.get("As_bot_ovr") is not None:
        I["As_bot"] = I["As_bot_ovr"]

    bar_top = BARS.get(I["barN_top"], None)
    if bar_top and I["nBars_top"] > 0:
        I["bar_d_top"] = bar_top["d"]
        I["bar_a_top"] = bar_top["a"]
        I["As_top"] = I["nBars_top"] * bar_top["a"]
        # Multi-row override
        if I.get("As_top_ovr") is not None:
            I["As_top"] = I["As_top_ovr"]
    else:
        I["bar_d_top"] = 0
        I["bar_a_top"] = 0
        I["As_top"] = 0
        if I.get("As_top_ovr") is not None:
            I["As_top"] = I["As_top_ovr"]

    sh_bar = BARS.get(I["shN"], BARS[4])
    I["shBar_d"] = sh_bar["d"]
    I["shBar_a"] = sh_bar["a"]
    I["Av"] = sh_bar["a"] * I["shear_legs"]

    t_bar = BARS.get(I["tN"], BARS[4])
    I["tBar_d"] = t_bar["d"]
    I["tBar_a"] = t_bar["a"]

    # Torsion uses same stirrup as shear (same bar, same spacing) per C5.7.3.6.2
    I["s_torsion"] = I["s_shear"]

    # Additional dedicated torsion bars (optional, closed loops on outer perimeter)
    at_add_n = I.get("at_add_bar_N", 0)
    if at_add_n and at_add_n > 0:
        at_add_bar = BARS.get(at_add_n, BARS[4])
        I["at_add_bar_a"] = at_add_bar["a"]
        I["at_add_bar_d"] = at_add_bar["d"]
    else:
        I["at_add_bar_a"] = 0
        I["at_add_bar_d"] = 0

    I["isRect"] = I["secType"] == "RECTANGULAR"
    I["bw"] = I["b"] if I["isRect"] else I["bw_input"]

    # Gross section properties (for PT elastic shortening, etc.)
    if I["isRect"]:
        I["Ag"] = I["b"] * I["h"]
        I["Ig"] = I["b"] * I["h"] ** 3 / 12.0
        I["yb_centroid"] = I["h"] / 2.0  # centroid from top
    else:
        b_fl = I["b"]       # top flange width
        bw = I["bw"]
        h = I["h"]
        hf_t = I["hf_top"]
        hf_b = I.get("hf_bot", 0)
        h_web = h - hf_t - hf_b
        A_top = b_fl * hf_t
        A_web = bw * h_web
        A_bot = b_fl * hf_b
        I["Ag"] = A_top + A_web + A_bot
        # Centroid from top
        y_top = hf_t / 2.0
        y_web = hf_t + h_web / 2.0
        y_bot = hf_t + h_web + hf_b / 2.0
        Ag = I["Ag"]
        yb = (A_top * y_top + A_web * y_web + A_bot * y_bot) / Ag if Ag > 0 else h / 2.0
        I["yb_centroid"] = yb
        # Parallel axis theorem
        I["Ig"] = (b_fl * hf_t ** 3 / 12.0 + A_top * (yb - y_top) ** 2
                    + bw * h_web ** 3 / 12.0 + A_web * (yb - y_web) ** 2
                    + b_fl * hf_b ** 3 / 12.0 + A_bot * (yb - y_bot) ** 2)

    I["Aps"] = I["nStrands"] * I["strand_area"]
    I["hasPT"] = I["Aps"] > 0
    # Effective prestress after losses (0 = conservative, strain compat only)
    if "fpe" not in I:
        I["fpe"] = 0

    # Multi-row reinforcement data (for PM curves):
    # Each is a list of {"d": depth_from_top, "As": area} or None for single-layer
    if "mr_rows_bot" not in I:
        I["mr_rows_bot"] = None
    if "mr_rows_top" not in I:
        I["mr_rows_top"] = None
    return I


# ─── P-M Interaction ───────────────────────────────────────────────

def _get_steel_rows(I, side, comp_face, h):
    """Build [{d_cf, As}] for one reinforcement side.
    d_cf = depth measured from the compression face."""
    mr_rows = I.get(f"mr_rows_{side}")
    if mr_rows and len(mr_rows) > 0:
        rows = []
        for row in mr_rows:
            d_top_val = row["d"]   # depth from top of section
            d_cf = (h - d_top_val) if comp_face == "bottom" else d_top_val
            As_r = row.get("As", 0)
            if As_r > 0:
                rows.append({"d_cf": d_cf, "As": As_r})
        return rows
    # Fallback: single layer from centroid values
    if side == "bot":
        d_top_val, As_val = I["d_bot"], I["As_bot"]
    else:
        d_top_val, As_val = I["d_top"], I["As_top"]
    if As_val <= 0:
        return []
    d_cf = (h - d_top_val) if comp_face == "bottom" else d_top_val
    return [{"d_cf": d_cf, "As": As_val}]


def force_centroids(forces):
    """Signed (force, depth) pairs at pure bending; tension is positive."""
    tension = sum(f for f, _ in forces if f > 0)
    compression = sum(-f for f, _ in forces if f < 0)
    if min(tension, compression) <= 0 or abs(tension - compression) > 1e-7 * max(tension, compression):
        return None
    return (sum(f * d for f, d in forces if f > 0) / tension,
            sum(-f * d for f, d in forces if f < 0) / compression)


def _resultant_depth(I, face):
    """Rect/I: solve nominal axial equilibrium at P=0 using the P-M material laws."""
    h, b, bw = I["h"], I["b"], I["bw"]
    hf, far = I["hf_top"], I["hf_bot"]
    dp = I["dp"]
    if face == "bottom":
        hf, far = far, hf
        if dp > 0:
            dp = h - dp
    if I["Aps"] and (not 0 < dp < h or not (I.get("pt_flags") or {}).get("bonded", True)):
        raise ValueError("Resultant shear depth requires bonded tendons inside the section.")
    layers = (_get_steel_rows(I, "bot", face, h) + _get_steel_rows(I, "top", face, h))
    fy = fy_flex(I)
    lo, hi = 0.0, h / I["beta1"]
    for _ in range(55):
        c = (lo + hi) / 2
        a = I["beta1"] * c
        stress = I["alpha1"] * I["fc"]
        if I["isRect"]:
            forces = [(-stress * b * a, a / 2)]
        else:
            near_depth = min(a, hf)
            far_depth = max(0, a - (h - far))
            forces = [(-stress * bw * a, a / 2),
                      (-stress * (b - bw) * near_depth, near_depth / 2),
                      (-stress * (b - bw) * far_depth, a - far_depth / 2)]
        for layer in layers:
            d = layer["d_cf"]
            fs = max(-fy, min(fy, I["Es"] * 0.003 * (d - c) / c))
            forces.append((layer["As"] * fs, d))
        if I["Aps"]:
            fps = I["fpe"] + I["Ept"] * 0.003 * (dp - c) / c
            forces.append((I["Aps"] * max(-I["fpy"], min(I["fpy"], fps)), dp))
        if sum(f for f, _ in forces) > 0:
            lo = c
        else:
            hi = c
    centers = force_centroids(forces)
    if not centers or not 0 <= centers[1] < centers[0] <= h:
        raise ValueError("No valid pure-bending force resultants for shear depth. Check the reinforcement.")
    yt, yc = centers
    return {"dv_method": "resultants", "dv_yt": yt, "dv_yc": yc,
            "dv_resultants": max(yt - yc, 0.9 * yt, 0.72 * h)}


def build_pm_curve(I, comp_face="top"):
    """Build factored P-M interaction diagram data (40-point sweep).
    Supports multiple reinforcement rows per face.
    comp_face: 'top' for sagging, 'bottom' for hogging."""
    fc, fy_long, Es, Ept = I["fc"], fy_flex(I), I["Es"], I["Ept"]
    fpu, fpy, ecl = I["fpu"], I["fpy"], I["ecl"]
    alpha1, beta1, k_pt, etl = I["alpha1"], I["beta1"], I["k_pt"], I["etl"]
    fpe = I.get("fpe", 0)
    eps_pe = fpe / Ept if Ept > 0 else 0
    is_rect, b, h, bw = I["isRect"], I["b"], I["h"], I["bw"]
    hf_top = I["hf_top"]
    hf_bot = I.get("hf_bot", 0)
    Aps, dp = I["Aps"], I["dp"]
    code_edition, section_class = I["codeEdition"], I["sectionClass"]

    hf = h if is_rect else (hf_bot if comp_face == "bottom" else hf_top)
    dp_cf = (h - dp) if (comp_face == "bottom" and dp > 0) else dp

    # Build per-row arrays: [{d_cf, As}] measured from compression face
    if comp_face == "bottom":
        tens_rows = _get_steel_rows(I, "top", comp_face, h)
        comp_rows = _get_steel_rows(I, "bot", comp_face, h)
    else:
        tens_rows = _get_steel_rows(I, "bot", comp_face, h)
        comp_rows = _get_steel_rows(I, "top", comp_face, h)

    As_tens_total = sum(r["As"] for r in tens_rows)
    As_comp_total = sum(r["As"] for r in comp_rows)

    pc_y = h / 2
    Ag = b * h if is_rect else b * hf_top + bw * (h - hf_top - hf_bot) + b * hf_bot
    # AASHTO LRFD 10th Ed Eq. 5.6.4.4-3: Pn_max = 0.80[kc·f'c·(Ag-Ast-Aps) + fy_long·Ast - Aps·(fpe - Ep·εcu)]
    Ast = As_tens_total + As_comp_total
    # kc per AASHTO LRFD 10th Ed §5.6.4.4: 0.85 for f'c ≤ 10 ksi, reduced by
    # 0.02 per ksi above 10 ksi, floor 0.75 — IDENTICAL to the α₁ formula in
    # §5.6.2.2 (verified against PDF, audit D6+D7 2026-05-14). The simplification
    # kc = α₁ is therefore an exact restatement, not an approximation.
    kc = alpha1
    pt_reduction = Aps * (fpe - Ept * 0.003) if Aps > 0 else 0
    Pn_max = -0.8 * (kc * fc * (Ag - Ast - Aps) + fy_long * Ast - pt_reduction)
    N = 40
    d_tens_max = max((r["d_cf"] for r in tens_rows), default=0)
    # Fallback sweep depth: use centroid depth when no tension rows exist
    if d_tens_max <= 0:
        d_fallback = (h - I["d_top"]) if comp_face == "bottom" else I["d_bot"]
        d_tens_max = max(d_fallback, 0.1)
    dt_bc = max(d_tens_max, dp_cf) if Aps > 0 else d_tens_max

    # Moment direction: when comp_face="bottom", d_cf is from bottom but
    # moment about h/2 must reference positions from top. Since all moment
    # terms use (d_cf - h/2) which has wrong sign when d_cf is from bottom,
    # we multiply the total Mn by m_sign to correct.
    m_sign = 1 if comp_face == "top" else -1

    def _row_zero(rows):
        return [{"d_cf": r["d_cf"], "As": r["As"], "es": 0, "fs": 0, "F": 0} for r in rows]

    # Centroid of gross concrete area (from top of section)
    if is_rect:
        yc_conc = h / 2
    else:
        A_tf = b * hf_top
        A_web = bw * (h - hf_top - hf_bot)
        A_bf = b * hf_bot
        yc_conc = (A_tf * (hf_top / 2) + A_web * (hf_top + (h - hf_top - hf_bot) / 2) + A_bf * (h - hf_bot / 2)) / Ag

    pts = []

    # Upper sweep: transition from pure compression to main sweep (c > dt_bc)
    # Only sweep from dt_bc up to c_sat where all steel reaches -fy_long (beyond that, Mn is constant)
    # c_sat: strain at deepest tension row = fy_long/Es → 0.003*(d_max-c)/c = -fy_long/Es → c = d_max/(1 - fy_long/(0.003*Es))
    # For fy_long=60, Es=29000: fy_long/(0.003*Es) = 0.69, so c_sat ≈ 3.2*d_max
    fy_ratio = fy_long / (0.003 * Es)
    c_sat = dt_bc / (1 - fy_ratio) if fy_ratio < 1 else 3 * h
    c_upper_max = min(c_sat * 1.05, 5 * h)  # slight overshoot then stop
    # Build upper sweep with denser spacing near dt_bc where Mn changes rapidly
    c_full_block = h / beta1  # c at which a exactly equals h
    upper_c_values = set()
    # 5 points from c_full_block to c_upper_max (flat Mn region — sparse)
    N_above = 5
    for i in range(N_above, 0, -1):
        upper_c_values.add(round(c_full_block + (c_upper_max - c_full_block) * i / N_above, 6))
    upper_c_values.add(round(c_full_block, 6))
    # 8 points from dt_bc to c_full_block (rapid Mn change — dense)
    N_below = 8
    if c_full_block > dt_bc:
        for i in range(N_below, 0, -1):
            upper_c_values.add(round(dt_bc + (c_full_block - dt_bc) * i / N_below, 6))
    upper_c_values = sorted(upper_c_values, reverse=True)

    for ci in upper_c_values:
        ai = min(ci * beta1, h)  # cap stress block at section depth
        if is_rect or ai <= hf:
            if ai >= h and is_rect:
                Cc = -alpha1 * fc * b * h
                ycc = h / 2
            else:
                Cc = -alpha1 * fc * b * ai
                ycc = ai / 2
        else:
            if ai >= h:
                Cc = -alpha1 * fc * Ag
                ycc = None
            else:
                Cf = alpha1 * fc * (b - bw) * hf
                Cw = alpha1 * fc * bw * ai
                Cc = -(Cf + Cw)
                ycc = None

        F_tens_sum = 0
        Mn_tens_sum = 0
        rows_tens_data = []
        for row in tens_rows:
            d_r = row["d_cf"]
            es_r = 0.003 * (d_r - ci) / ci
            fs_r = min(abs(es_r) * Es, fy_long) * (1 if es_r >= 0 else -1)
            F_r = row["As"] * fs_r
            F_tens_sum += F_r
            Mn_tens_sum += F_r * (d_r - pc_y)
            rows_tens_data.append({"d_cf": d_r, "As": row["As"], "es": es_r, "fs": fs_r, "F": F_r})

        ext_es_tens = 0
        ext_fs_tens = 0
        if tens_rows:
            deepest = max(tens_rows, key=lambda r: r["d_cf"])
            ext_es_tens = 0.003 * (deepest["d_cf"] - ci) / ci
            ext_fs_tens = min(abs(ext_es_tens) * Es, fy_long) * (1 if ext_es_tens >= 0 else -1)

        F_comp_sum = 0
        Mn_comp_sum = 0
        rows_comp_data = []
        for row in comp_rows:
            d_r = row["d_cf"]
            es_r = 0.003 * (d_r - ci) / ci if ci > 0 else 0
            fs_r = min(abs(es_r) * Es, fy_long) * (1 if es_r >= 0 else -1)
            F_r = row["As"] * fs_r
            F_comp_sum += F_r
            Mn_comp_sum += F_r * (d_r - pc_y)
            rows_comp_data.append({"d_cf": d_r, "As": row["As"], "es": es_r, "fs": fs_r, "F": F_r})

        ext_es_comp = 0
        ext_fs_comp = 0
        if comp_rows:
            shallowest = min(comp_rows, key=lambda r: r["d_cf"])
            ext_es_comp = 0.003 * (shallowest["d_cf"] - ci) / ci if ci > 0 else 0
            ext_fs_comp = min(abs(ext_es_comp) * Es, fy_long) * (1 if ext_es_comp >= 0 else -1)

        Tpt = 0
        eps_p_i = 0
        fps_u_i = 0
        delta_eps_i = 0
        if Aps > 0 and dp_cf > 0:
            delta_eps_i = 0.003 * (dp_cf - ci) / ci
            eps_p_i = eps_pe + delta_eps_i
            fps_u_i = min(abs(eps_p_i) * Ept, fpy) * (1 if eps_p_i >= 0 else -1)
            Tpt = Aps * fps_u_i

        Pn = max(Cc + F_tens_sum + F_comp_sum + Tpt, Pn_max)
        arm_pt = dp_cf - pc_y if Aps > 0 else 0
        if ai >= h:
            # Full section compressed: concrete centroid at h/2 from comp face
            Mn_cc = -Cc * (pc_y - h / 2)  # = 0 for rectangular
            if not is_rect:
                # Use actual centroid of gross section from comp face
                yc_cf = yc_conc if comp_face == "top" else (h - yc_conc)
                Mn_cc = -Cc * (pc_y - yc_cf)
        elif is_rect or ai <= hf:
            Mn_cc = -Cc * (pc_y - ycc)
        else:
            Mn_cc = Cf * (pc_y - hf / 2) + Cw * (pc_y - ai / 2)

        Mn_i = (Mn_cc + Mn_tens_sum + Mn_comp_sum + (Tpt * arm_pt if Aps > 0 else 0)) * m_sign

        # c > dt_bc: tension face is in net compression → always compression-controlled
        et_i = 0.003 * (dt_bc - ci) / ci  # negative when c > dt_bc
        phi_i = phi_cc_of(I)  # compression-controlled
        st = "CC"

        pts.append({
            "c": ci, "a": ai, "eps_t": abs(et_i), "stat": st, "phi": phi_i,
            "Pn": Pn, "Mn": Mn_i, "Pr": Pn * phi_i, "Mr": Mn_i * phi_i,
            "es_tens": ext_es_tens, "fs_tens": ext_fs_tens, "F_tens": F_tens_sum,
            "es_comp": ext_es_comp, "fs_comp": ext_fs_comp, "F_comp": F_comp_sum,
            "rows_tens": rows_tens_data, "rows_comp": rows_comp_data,
            "eps_pe": eps_pe, "delta_eps": delta_eps_i, "eps_pt": eps_p_i, "fps_pt": fps_u_i, "F_pt": Tpt,
        })

    for i in range(N, 0, -1):
        ci = dt_bc * i / N
        ai = ci * beta1
        if is_rect or ai <= hf:
            Cc = -alpha1 * fc * b * ai
            ycc = ai / 2
        else:
            Cf = alpha1 * fc * (b - bw) * hf
            Cw = alpha1 * fc * bw * ai
            Cc = -(Cf + Cw)
            ycc = None

        # Tension rows
        F_tens_sum = 0
        Mn_tens_sum = 0
        rows_tens_data = []
        ext_es_tens = 0  # extreme tension strain (for table backward compat)
        ext_fs_tens = 0
        for row in tens_rows:
            d_r = row["d_cf"]
            es_r = 0.003 * (d_r - ci) / ci
            fs_r = min(abs(es_r) * Es, fy_long) * (1 if es_r >= 0 else -1)
            F_r = row["As"] * fs_r
            F_tens_sum += F_r
            Mn_tens_sum += F_r * (d_r - pc_y)
            rows_tens_data.append({"d_cf": d_r, "As": row["As"], "es": es_r, "fs": fs_r, "F": F_r})
            if d_r >= (ext_es_tens and d_r or 0) or ext_es_tens == 0:
                ext_es_tens = es_r
                ext_fs_tens = fs_r

        # Pick extreme tension strain from the deepest tension row
        if tens_rows:
            deepest = max(tens_rows, key=lambda r: r["d_cf"])
            ext_es_tens = 0.003 * (deepest["d_cf"] - ci) / ci
            ext_fs_tens = min(abs(ext_es_tens) * Es, fy_long) * (1 if ext_es_tens >= 0 else -1)

        # Compression rows
        F_comp_sum = 0
        Mn_comp_sum = 0
        rows_comp_data = []
        ext_es_comp = 0
        ext_fs_comp = 0
        for row in comp_rows:
            d_r = row["d_cf"]
            es_r = 0.003 * (d_r - ci) / ci if ci > 0 else 0
            fs_r = min(abs(es_r) * Es, fy_long) * (1 if es_r >= 0 else -1)
            F_r = row["As"] * fs_r
            F_comp_sum += F_r
            Mn_comp_sum += F_r * (d_r - pc_y)
            rows_comp_data.append({"d_cf": d_r, "As": row["As"], "es": es_r, "fs": fs_r, "F": F_r})
        if comp_rows:
            shallowest = min(comp_rows, key=lambda r: r["d_cf"])
            ext_es_comp = 0.003 * (shallowest["d_cf"] - ci) / ci if ci > 0 else 0
            ext_fs_comp = min(abs(ext_es_comp) * Es, fy_long) * (1 if ext_es_comp >= 0 else -1)

        # PT tendon
        Tpt = 0
        eps_p_i = 0
        fps_u_i = 0
        delta_eps_i = 0
        if Aps > 0 and dp_cf > 0:
            delta_eps_i = 0.003 * (dp_cf - ci) / ci
            eps_p_i = eps_pe + delta_eps_i
            fps_u_i = min(abs(eps_p_i) * Ept, fpy) * (1 if eps_p_i >= 0 else -1)
            Tpt = Aps * fps_u_i

        Pn = max(Cc + F_tens_sum + F_comp_sum + Tpt, Pn_max)

        # Moment about section mid-height
        arm_pt = dp_cf - pc_y if Aps > 0 else 0
        if is_rect or ai <= hf:
            Mn_cc = -Cc * (pc_y - ycc)
        else:
            Mn_cc = Cf * (pc_y - hf / 2) + Cw * (pc_y - ai / 2)

        Mn_i = (Mn_cc + Mn_tens_sum + Mn_comp_sum + (Tpt * arm_pt if Aps > 0 else 0)) * m_sign

        et_i = 0.003 * (dt_bc - ci) / ci
        phi_i = get_phi_flex(code_edition, section_class, et_i, ecl, etl, *phi_flex_overrides(I))
        st = "TC" if abs(et_i) >= etl else ("CC" if abs(et_i) <= ecl else "TR")

        pts.append({
            "c": ci, "a": ai, "eps_t": abs(et_i), "stat": st, "phi": phi_i,
            "Pn": Pn, "Mn": Mn_i, "Pr": Pn * phi_i, "Mr": Mn_i * phi_i,
            "es_tens": ext_es_tens, "fs_tens": ext_fs_tens, "F_tens": F_tens_sum,
            "es_comp": ext_es_comp, "fs_comp": ext_fs_comp, "F_comp": F_comp_sum,
            "rows_tens": rows_tens_data, "rows_comp": rows_comp_data,
            "eps_pe": eps_pe, "delta_eps": delta_eps_i, "eps_pt": eps_p_i, "fps_pt": fps_u_i, "F_pt": Tpt,
        })

    # Extended sweep for smooth tension transition (c from dt_bc/40 down to dt_bc/400)
    for i in range(9, 0, -1):
        ci = dt_bc * i / 400
        ai = ci * beta1
        if is_rect or ai <= hf:
            Cc = -alpha1 * fc * b * ai
            ycc = ai / 2
        else:
            Cf = alpha1 * fc * (b - bw) * hf
            Cw = alpha1 * fc * bw * ai
            Cc = -(Cf + Cw)
            ycc = None

        F_tens_sum = 0
        Mn_tens_sum = 0
        rows_tens_data = []
        for row in tens_rows:
            d_r = row["d_cf"]
            es_r = 0.003 * (d_r - ci) / ci
            fs_r = min(abs(es_r) * Es, fy_long) * (1 if es_r >= 0 else -1)
            F_r = row["As"] * fs_r
            F_tens_sum += F_r
            Mn_tens_sum += F_r * (d_r - pc_y)
            rows_tens_data.append({"d_cf": d_r, "As": row["As"], "es": es_r, "fs": fs_r, "F": F_r})

        ext_es_tens = 0.003 * (d_tens_max - ci) / ci if tens_rows else 0
        ext_fs_tens = min(abs(ext_es_tens) * Es, fy_long) * (1 if ext_es_tens >= 0 else -1) if tens_rows else 0

        F_comp_sum = 0
        Mn_comp_sum = 0
        rows_comp_data = []
        for row in comp_rows:
            d_r = row["d_cf"]
            es_r = 0.003 * (d_r - ci) / ci if ci > 0 else 0
            fs_r = min(abs(es_r) * Es, fy_long) * (1 if es_r >= 0 else -1)
            F_r = row["As"] * fs_r
            F_comp_sum += F_r
            Mn_comp_sum += F_r * (d_r - pc_y)
            rows_comp_data.append({"d_cf": d_r, "As": row["As"], "es": es_r, "fs": fs_r, "F": F_r})

        ext_es_comp = 0
        ext_fs_comp = 0
        if comp_rows:
            shallowest = min(comp_rows, key=lambda r: r["d_cf"])
            ext_es_comp = 0.003 * (shallowest["d_cf"] - ci) / ci if ci > 0 else 0
            ext_fs_comp = min(abs(ext_es_comp) * Es, fy_long) * (1 if ext_es_comp >= 0 else -1)

        Tpt = 0
        eps_p_i = 0
        fps_u_i = 0
        delta_eps_i = 0
        if Aps > 0 and dp_cf > 0:
            delta_eps_i = 0.003 * (dp_cf - ci) / ci
            eps_p_i = eps_pe + delta_eps_i
            fps_u_i = min(abs(eps_p_i) * Ept, fpy) * (1 if eps_p_i >= 0 else -1)
            Tpt = Aps * fps_u_i

        Pn = max(Cc + F_tens_sum + F_comp_sum + Tpt, Pn_max)
        arm_pt = dp_cf - pc_y if Aps > 0 else 0
        if is_rect or ai <= hf:
            Mn_cc = -Cc * (pc_y - ycc)
        else:
            Mn_cc = Cf * (pc_y - hf / 2) + Cw * (pc_y - ai / 2)
        Mn_i = (Mn_cc + Mn_tens_sum + Mn_comp_sum + (Tpt * arm_pt if Aps > 0 else 0)) * m_sign

        et_i = 0.003 * (dt_bc - ci) / ci
        phi_i = get_phi_flex(code_edition, section_class, et_i, ecl, etl, *phi_flex_overrides(I))
        st = "TC" if abs(et_i) >= etl else ("CC" if abs(et_i) <= ecl else "TR")

        pts.append({
            "c": ci, "a": ai, "eps_t": abs(et_i), "stat": st, "phi": phi_i,
            "Pn": Pn, "Mn": Mn_i, "Pr": Pn * phi_i, "Mr": Mn_i * phi_i,
            "es_tens": ext_es_tens, "fs_tens": ext_fs_tens, "F_tens": F_tens_sum,
            "es_comp": ext_es_comp, "fs_comp": ext_fs_comp, "F_comp": F_comp_sum,
            "rows_tens": rows_tens_data, "rows_comp": rows_comp_data,
            "eps_pe": eps_pe, "delta_eps": delta_eps_i, "eps_pt": eps_p_i, "fps_pt": fps_u_i, "F_pt": Tpt,
        })

    # Pure tension - moment from bar positions about h/2 (no concrete contribution)
    As_all = As_tens_total + As_comp_total
    Pn_tens = As_all * fy_long + (Aps * fpy if Aps > 0 else 0)
    phi_tens = get_phi_flex(code_edition, section_class, 0.01, ecl, etl, *phi_flex_overrides(I))

    # All bars yield in tension at their actual depths from top
    Mn_tens_pure = 0
    for row in tens_rows:
        d_from_top = row["d_cf"] if comp_face == "top" else (h - row["d_cf"])
        Mn_tens_pure += (row["As"] * fy_long) * (d_from_top - pc_y)
    for row in comp_rows:
        d_from_top = row["d_cf"] if comp_face == "top" else (h - row["d_cf"])
        Mn_tens_pure += (row["As"] * fy_long) * (d_from_top - pc_y)
    if Aps > 0 and dp > 0:
        Mn_tens_pure += (Aps * fpy) * (dp - pc_y)

    rows_tens_pt = [{"d_cf": r["d_cf"], "As": r["As"], "es": 99, "fs": fy_long, "F": r["As"] * fy_long} for r in tens_rows]
    rows_comp_pt = [{"d_cf": r["d_cf"], "As": r["As"], "es": 99, "fs": fy_long, "F": r["As"] * fy_long} for r in comp_rows]
    pts.append({
        "c": 0, "a": 0, "eps_t": 99, "stat": "TC", "phi": phi_tens,
        "Pn": Pn_tens, "Mn": Mn_tens_pure, "Pr": Pn_tens * phi_tens, "Mr": Mn_tens_pure * phi_tens,
        "es_tens": 99, "fs_tens": fy_long, "F_tens": As_tens_total * fy_long,
        "es_comp": 99, "fs_comp": fy_long, "F_comp": As_comp_total * fy_long,
        "rows_tens": rows_tens_pt, "rows_comp": rows_comp_pt,
        "eps_pe": eps_pe, "delta_eps": 99, "eps_pt": 99, "fps_pt": fpy if Aps > 0 else 0, "F_pt": Aps * fpy if Aps > 0 else 0,
    })
    return pts


def compute_pm_key_points(I, pm_curve, comp_face="top", Pu=0):
    """Compute key named points on the PM curve with detailed calculation steps."""
    fc, fy_long, Es = I["fc"], fy_flex(I), I["Es"]
    alpha1, beta1 = I["alpha1"], I["beta1"]
    ecl, etl = I["ecl"], I["etl"]
    b, h, bw = I["b"], I["h"], I["bw"]
    is_rect = I["isRect"]
    hf_top, hf_bot = I["hf_top"], I.get("hf_bot", 0)
    Aps, dp, fpy, Ept = I["Aps"], I["dp"], I["fpy"], I["Ept"]
    fpe = I.get("fpe", 0)
    code_edition, section_class = I["codeEdition"], I["sectionClass"]

    hf = h if is_rect else (hf_bot if comp_face == "bottom" else hf_top)
    dp_cf = (h - dp) if (comp_face == "bottom" and dp > 0) else dp

    if comp_face == "bottom":
        tens_rows = _get_steel_rows(I, "top", comp_face, h)
        comp_rows = _get_steel_rows(I, "bot", comp_face, h)
    else:
        tens_rows = _get_steel_rows(I, "bot", comp_face, h)
        comp_rows = _get_steel_rows(I, "top", comp_face, h)

    As_tens = sum(r["As"] for r in tens_rows)
    As_comp = sum(r["As"] for r in comp_rows)
    Ast = As_tens + As_comp
    Ag = b * h if is_rect else b * hf_top + bw * (h - hf_top - hf_bot) + b * hf_bot
    pc_y = h / 2
    d_tens_max = max((r["d_cf"] for r in tens_rows), default=h / 2)
    dt_bc = max(d_tens_max, dp_cf) if Aps > 0 else d_tens_max
    m_sign = 1 if comp_face == "top" else -1

    def _calc_point_at_c(ci):
        """Compute Pn, Mn, and step-by-step calc at a given c.
        For ci = inf (pure compression), uniform ε = 0.003 is assumed."""
        # Detect pure compression (c → ∞): uniform strain 0.003 everywhere
        pure_comp = (ci == float('inf') or ci > 1e6)
        if pure_comp:
            ci = float('inf')
            ai = h  # full section in compression
        else:
            ai = min(ci * beta1, h)
        steps = []
        if pure_comp:
            steps.append(f"c → ∞ (pure uniform compression)")
            steps.append(f"a = h = {h} in (entire section in compression)")
            steps.append(f"")
            steps.append(f"NOTE: For pure compression, c → ∞ means uniform strain")
            steps.append(f"  ε = 0.003 (compression) at ALL fibers, bars, and strands.")
            steps.append(f"")
        else:
            steps.append(f"c = {ci:.4f} in")
            steps.append(f"a = min(c·β₁, h) = min({ci:.4f}×{beta1:.4f}, {h}) = {ai:.4f} in")
            if ci > h:
                steps.append(f"")
                steps.append(f"NOTE: c = {ci:.2f} in > h = {h} in. This is physically valid.")
                steps.append(f"  The neutral axis lies outside the section depth, meaning the")
                steps.append(f"  entire section is in compression. The strain diagram still has")
                steps.append(f"  εcu = 0.003 at the compression face, but since c > h, the")
                steps.append(f"  'tension' face actually has a compressive strain too:")
                eps_far = 0.003 * (ci - h) / ci if ci > 0 else 0
                steps.append(f"  ε at far face = 0.003×(c-h)/c = 0.003×({ci:.2f}-{h})/{ci:.2f} = {eps_far:.6f} (compression)")
                steps.append(f"  All steel bars are in compression because they are all above the NA.")
                steps.append(f"")

        # Concrete compression (net of steel area)
        if is_rect or ai <= hf:
            if ai >= h:
                Cc = -alpha1 * fc * (b * h - Ast - (Aps if Aps > 0 else 0))
                ycc = h / 2
                steps.append(f"a ≥ h → full section in compression (net of steel):")
                steps.append(f"  Ac_net = b·h - Ast - Aps = {b}×{h} - {Ast:.3f} - {Aps:.3f} = {b*h - Ast - (Aps if Aps > 0 else 0):.3f} in²")
                steps.append(f"  Cc = -α₁·f'c·Ac_net = -{alpha1:.3f}×{fc}×{b*h - Ast - (Aps if Aps > 0 else 0):.3f} = {Cc:.1f} kip")
            else:
                Cc = -alpha1 * fc * b * ai
                ycc = ai / 2
                steps.append(f"Cc = -α₁·f'c·b·a = -{alpha1:.3f}×{fc}×{b}×{ai:.4f} = {Cc:.1f} kip")
        else:
            Cf = alpha1 * fc * (b - bw) * hf
            Cw = alpha1 * fc * bw * ai
            Cc = -(Cf + Cw)
            ycc = None
            steps.append(f"I-section: Cf = {Cf:.1f}, Cw = {Cw:.1f}, Cc = {Cc:.1f} kip")

        # Steel
        F_tens = 0
        M_tens = 0
        steps.append("")
        steps.append("--- Tension-side steel (bars on tension face) ---")
        for row in tens_rows:
            d_r = row["d_cf"]
            if pure_comp:
                es_r = -0.003
            else:
                es_r = 0.003 * (d_r - ci) / ci if ci > 0 else 99
            fs_r = min(abs(es_r) * Es, fy_long) * (1 if es_r >= 0 else -1)
            F_r = row["As"] * fs_r
            F_tens += F_r
            arm_r = d_r - pc_y
            M_tens += F_r * arm_r
            if pure_comp:
                steps.append(f"  d={d_r:.3f}: εs = -0.003 (uniform compression)")
            else:
                steps.append(f"  d={d_r:.3f}: εs=0.003×({d_r:.3f}-{ci:.3f})/{ci:.3f} = {es_r:.6f}")
            steps.append(f"          fs=min(|εs|·Es, fy_long)·sign = min({abs(es_r):.6f}×{Es}, {fy_long})×{'(+1)' if es_r>=0 else '(-1)'} = {fs_r:.1f} ksi")
            steps.append(f"          F = As·fs = {row['As']:.3f}×{fs_r:.1f} = {F_r:.1f} kip")
            steps.append(f"          arm = d - h/2 = {d_r:.3f} - {pc_y:.3f} = {arm_r:.3f} in")
            steps.append(f"          M = F×arm = {F_r:.1f}×{arm_r:.3f} = {F_r*arm_r:.1f} kip-in")

        F_comp = 0
        M_comp = 0
        steps.append("")
        steps.append("--- Compression-side steel (bars on compression face) ---")
        for row in comp_rows:
            d_r = row["d_cf"]
            if pure_comp:
                es_r = -0.003
            else:
                es_r = 0.003 * (d_r - ci) / ci if ci > 0 else 0
            fs_r = min(abs(es_r) * Es, fy_long) * (1 if es_r >= 0 else -1)
            F_r = row["As"] * fs_r
            F_comp += F_r
            arm_r = d_r - pc_y
            M_comp += F_r * arm_r
            if pure_comp:
                steps.append(f"  d={d_r:.3f}: εs = -0.003 (uniform compression)")
            else:
                steps.append(f"  d={d_r:.3f}: εs=0.003×({d_r:.3f}-{ci:.3f})/{ci:.3f} = {es_r:.6f}")
            steps.append(f"          fs=min(|εs|·Es, fy_long)·sign = min({abs(es_r):.6f}×{Es}, {fy_long})×{'(+1)' if es_r>=0 else '(-1)'} = {fs_r:.1f} ksi")
            steps.append(f"          F = As·fs = {row['As']:.3f}×{fs_r:.1f} = {F_r:.1f} kip")
            steps.append(f"          arm = d - h/2 = {d_r:.3f} - {pc_y:.3f} = {arm_r:.3f} in")
            steps.append(f"          M = F×arm = {F_r:.1f}×{arm_r:.3f} = {F_r*arm_r:.1f} kip-in")

        # PT
        Tpt = 0
        M_pt = 0
        if Aps > 0 and dp_cf > 0:
            eps_pe = fpe / Ept if Ept > 0 else 0
            if pure_comp:
                delta_eps = -0.003
            else:
                delta_eps = 0.003 * (dp_cf - ci) / ci if ci > 0 else 99
            eps_p = eps_pe + delta_eps
            fps = min(abs(eps_p) * Ept, fpy) * (1 if eps_p >= 0 else -1)
            Tpt = Aps * fps
            arm_pt = dp_cf - pc_y
            M_pt = Tpt * arm_pt
            steps.append(f"")
            steps.append(f"--- Prestressing steel ---")
            steps.append(f"  εpe = fpe/Ept = {fpe:.1f}/{Ept} = {eps_pe:.6f}")
            if pure_comp:
                steps.append(f"  Δε = -0.003 (uniform compression)")
            else:
                steps.append(f"  Δε = 0.003×(dp-c)/c = 0.003×({dp_cf:.3f}-{ci:.3f})/{ci:.3f} = {delta_eps:.6f}")
            steps.append(f"  εps = εpe + Δε = {eps_pe:.6f} + {delta_eps:.6f} = {eps_p:.6f}")
            steps.append(f"  fps = min(|εps|·Ept, fpy)·sign = {fps:.1f} ksi")
            steps.append(f"  Fpt = Aps·fps = {Aps:.3f}×{fps:.1f} = {Tpt:.1f} kip")
            steps.append(f"  arm = dp - h/2 = {dp_cf:.3f} - {pc_y:.3f} = {arm_pt:.3f} in")
            steps.append(f"  Mpt = {Tpt:.1f}×{arm_pt:.3f} = {M_pt:.1f} kip-in")

        # Pn_max per AASHTO 10th Ed Eq. 5.6.4.4-3
        # kc per §5.6.4.4 = α₁ per §5.6.2.2 (identical formula, verified D7 audit)
        kc = alpha1
        pt_reduction = Aps * (fpe - Ept * 0.003) if Aps > 0 else 0
        Pn_max = -0.8 * (kc * fc * (Ag - Ast - Aps) + fy_long * Ast - pt_reduction)
        Pn_raw = Cc + F_tens + F_comp + Tpt
        Pn = max(Pn_raw, Pn_max)

        # Moment about h/2 — detailed
        steps.append(f"")
        steps.append(f"--- Moment about geometric centroid (h/2 = {pc_y:.3f} in) ---")
        if ai >= h:
            Mn_cc = 0
            steps.append(f"  Mn_cc = 0 (full rect compression block centroid at h/2 → zero arm)")
        elif is_rect or ai <= hf:
            Mn_cc = -Cc * (pc_y - ycc)
            arm_cc = pc_y - ycc
            steps.append(f"  Concrete block centroid at a/2 = {ycc:.4f} in from comp. face")
            steps.append(f"  arm_cc = h/2 - a/2 = {pc_y:.3f} - {ycc:.4f} = {arm_cc:.4f} in")
            steps.append(f"  Mn_cc = -Cc × arm_cc = -({Cc:.1f})×{arm_cc:.4f} = {Mn_cc:.1f} kip-in")
        else:
            Cf = alpha1 * fc * (b - bw) * hf
            Cw = alpha1 * fc * bw * ai
            Mn_cc = Cf * (pc_y - hf / 2) + Cw * (pc_y - ai / 2)
            steps.append(f"  I-section: Mn_cc = Cf×(h/2-hf/2) + Cw×(h/2-a/2)")
            steps.append(f"           = {Cf:.1f}×{pc_y-hf/2:.3f} + {Cw:.1f}×{pc_y-ai/2:.3f} = {Mn_cc:.1f} kip-in")

        steps.append(f"  Mn_steel(tens) = ΣF·arm = {M_tens:.1f} kip-in")
        steps.append(f"  Mn_steel(comp) = ΣF·arm = {M_comp:.1f} kip-in")
        if Aps > 0 and dp_cf > 0:
            steps.append(f"  Mn_pt = {M_pt:.1f} kip-in")
        steps.append(f"  Mn = (Mn_cc + Mn_s_tens + Mn_s_comp + Mn_pt) × m_sign")
        steps.append(f"     = ({Mn_cc:.1f} + {M_tens:.1f} + {M_comp:.1f} + {M_pt:.1f}) × {m_sign}")

        Mn = (Mn_cc + M_tens + M_comp + M_pt) * m_sign
        steps.append(f"     = {Mn:.1f} kip-in")

        # Equilibrium & Pn_max
        steps.append(f"")
        steps.append(f"--- Axial force equilibrium ---")
        steps.append(f"  Pn_raw = Cc + Fs_tens + Fs_comp + Fpt")
        steps.append(f"         = {Cc:.1f} + {F_tens:.1f} + {F_comp:.1f} + {Tpt:.1f} = {Pn_raw:.1f} kip")
        steps.append(f"")
        steps.append(f"  Pn_max per AASHTO LRFD 10th Ed Eq. 5.6.4.4-3:")
        steps.append(f"    Pn_max = -0.80·[kc·f'c·(Ag - Ast - Aps) + fy_long·Ast - Aps·(fpe - Ep·εcu)]")
        steps.append(f"    kc = {kc:.3f} (= α₁ per 5.6.4.4)")
        steps.append(f"    Ag = {Ag:.2f} in²")
        steps.append(f"    Ast = {Ast:.3f} in² (total mild steel)")
        if Aps > 0:
            steps.append(f"    Aps = {Aps:.3f} in², fpe = {fpe:.1f} ksi, Ep = {Ept:.0f} ksi")
        steps.append(f"    Concrete (net): kc·f'c·(Ag-Ast-Aps) = {kc:.3f}×{fc}×({Ag:.2f}-{Ast:.3f}-{Aps:.3f}) = {kc*fc*(Ag-Ast-Aps):.1f} kip")
        steps.append(f"    Steel: fy_long·Ast = {fy_long}×{Ast:.3f} = {fy_long*Ast:.1f} kip")
        if Aps > 0:
            steps.append(f"    PT reduction: Aps·(fpe - Ep·εcu) = {Aps:.3f}×({fpe:.1f} - {Ept:.0f}×0.003) = {pt_reduction:.1f} kip")
        bracket = kc * fc * (Ag - Ast - Aps) + fy_long * Ast - pt_reduction
        steps.append(f"    [bracket] = {bracket:.1f} kip")
        steps.append(f"    Pn_max = -0.80 × {bracket:.1f} = {Pn_max:.1f} kip")
        steps.append(f"")
        if Pn > Pn_raw:
            steps.append(f"  Pn_raw ({Pn_raw:.1f}) < Pn_max ({Pn_max:.1f}) → Pn governed by Pn_max")
        else:
            steps.append(f"  Pn_raw ({Pn_raw:.1f}) ≥ Pn_max ({Pn_max:.1f}) → Pn = Pn_raw (not capped)")
        steps.append(f"  Pn = {Pn:.1f} kip")

        # Phi and factored
        steps.append(f"")
        if pure_comp:
            et = -0.003  # all fibers at 0.003 compression
            phi = phi_cc_of(I)
            steps.append(f"--- Resistance factor ---")
            steps.append(f"  εt = -0.003 (uniform compression, c → ∞)")
            steps.append(f"  Compression-controlled → φ = {phi:.2f}")
        else:
            et = 0.003 * (dt_bc - ci) / ci if ci > 0 else 99
            phi = get_phi_flex(code_edition, section_class, et, ecl, etl, *phi_flex_overrides(I)) if ci <= dt_bc else phi_cc_of(I)
            steps.append(f"--- Resistance factor ---")
            steps.append(f"  εt = 0.003×(dt-c)/c = 0.003×({dt_bc:.3f}-{ci:.3f})/{ci:.3f} = {et:.6f}")
            if ci > dt_bc:
                steps.append(f"  c > dt → compression-controlled → φ = {phi:.2f}")
            else:
                steps.append(f"  φ = {phi:.4f} (per AASHTO 5.5.4.2)")
        steps.append(f"")
        steps.append(f"  Pr = φ·Pn = {phi:.4f} × {Pn:.1f} = {Pn*phi:.1f} kip")
        steps.append(f"  Mr = φ·Mn = {phi:.4f} × {Mn:.1f} = {Mn*phi:.1f} kip-in")

        return {"c": (None if pure_comp else ci), "a": ai, "Pn": Pn, "Mn": Mn, "Pr": Pn * phi, "Mr": Mn * phi,
                "eps_t": abs(et), "phi": phi, "steps": steps}

    key_points = []

    # 1. Pure Compression (c → ∞, uniform ε = 0.003 at all fibers)
    pt = _calc_point_at_c(float('inf'))
    pt["name"] = "Pure Compression"
    pt["description"] = ("Uniform compression: c → ∞, ε = 0.003 at all fibers. "
                         "All mild steel yields at fy_long. PT strand: εps = εpe − 0.003. "
                         "Pn capped by Pn_max per AASHTO LRFD 10th Ed Eq. 5.6.4.4-3.")
    key_points.append(pt)

    # 2. Zero Tension (εt = 0, c = dt)
    c_zt = dt_bc
    pt = _calc_point_at_c(c_zt)
    pt["name"] = "Zero Tension"
    pt["description"] = "Extreme tension fiber at zero strain (εt = 0, c = dt)"
    key_points.append(pt)

    # 3. Balanced / Compression-Controlled Limit (εt = εcl)
    c_bal = 0.003 * dt_bc / (0.003 + ecl)
    pt = _calc_point_at_c(c_bal)
    pt["name"] = "Balanced (εt = εcl)"
    pt["description"] = f"Compression-controlled limit: εt = εcl = {ecl:.4f}"
    key_points.append(pt)

    # 4. Tension-Controlled Limit (εt = εtl)
    c_tc = 0.003 * dt_bc / (0.003 + etl)
    pt = _calc_point_at_c(c_tc)
    pt["name"] = "Tension Controlled (εt = εtl)"
    pt["description"] = f"Tension-controlled limit: εt = εtl = {etl:.4f}, φ reaches maximum"
    key_points.append(pt)

    # 5. Pure Flexure (Pn = 0) — interpolate from curve
    c_pf = None
    for i in range(len(pm_curve) - 1):
        p1, p2 = pm_curve[i], pm_curve[i + 1]
        if (p1["Pn"] <= 0 and p2["Pn"] >= 0) or (p1["Pn"] >= 0 and p2["Pn"] <= 0):
            if abs(p2["Pn"] - p1["Pn"]) > 1e-10:
                t = (0 - p1["Pn"]) / (p2["Pn"] - p1["Pn"])
                c_pf = p1["c"] + t * (p2["c"] - p1["c"])
                break
    if c_pf is not None and c_pf > 0:
        pt = _calc_point_at_c(c_pf)
        pt["name"] = "Pure Flexure (Pn = 0)"
        pt["description"] = "Zero axial force — pure bending capacity"
        key_points.append(pt)

    # 6. Demand Level (Pr = Pu) — interpolate c from curve at applied axial force
    c_dem = None
    best_mr_dem = 0
    for i in range(len(pm_curve) - 1):
        p1, p2 = pm_curve[i], pm_curve[i + 1]
        pr1, pr2 = p1.get("Pr", 0), p2.get("Pr", 0)
        lo, hi = min(pr1, pr2), max(pr1, pr2)
        if Pu >= lo and Pu <= hi:
            dPr = pr2 - pr1
            if abs(dPr) < 1e-10:
                t = 0.5
            else:
                t = (Pu - pr1) / dPr
            t = max(0, min(1, t))
            mr_interp = abs(p1["Mr"] + t * (p2["Mr"] - p1["Mr"]))
            c_interp = p1["c"] + t * (p2["c"] - p1["c"])
            if mr_interp >= best_mr_dem and c_interp > 0:
                best_mr_dem = mr_interp
                c_dem = c_interp
    if c_dem is not None and c_dem > 0:
        pt = _calc_point_at_c(c_dem)
        pt["name"] = f"At Demand (Pu = {Pu:.1f} kip)"
        pt["description"] = f"Capacity at the applied axial force Pu = {Pu:.1f} kip — Mr at this level is the moment capacity"
        key_points.append(pt)

    # 7. Pure Tension (c = 0)
    phi_t = get_phi_flex(code_edition, section_class, 0.01, ecl, etl, *phi_flex_overrides(I))
    steps_pt = []
    steps_pt.append(f"c = 0 in (no compression zone)")
    steps_pt.append(f"a = 0 in")
    steps_pt.append(f"")
    steps_pt.append(f"NOTE: With c = 0 (neutral axis at the compression face), there is no")
    steps_pt.append(f"  concrete compression block. All steel strains → ∞ (well beyond yield).")
    steps_pt.append(f"  Every bar yields at fy_long = {fy_long} ksi in tension.")
    if Aps > 0:
        steps_pt.append(f"  Prestressing steel yields at fpy = {fpy} ksi.")
    steps_pt.append(f"")
    steps_pt.append(f"--- Concrete ---")
    steps_pt.append(f"  Cc = 0 (no compression block)")
    steps_pt.append(f"")
    steps_pt.append(f"--- Tension-side steel (bars on tension face) ---")
    F_tens_total = 0
    M_tens_total = 0
    for row in tens_rows:
        d_top_pos = row["d_cf"] if comp_face == "top" else (h - row["d_cf"])
        arm = d_top_pos - pc_y
        F_r = row["As"] * fy_long
        M_r = F_r * arm
        F_tens_total += F_r
        M_tens_total += M_r
        steps_pt.append(f"  As = {row['As']:.3f} in² at d_top = {d_top_pos:.3f} in")
        steps_pt.append(f"          εs → ∞ (c = 0), fs = fy_long = {fy_long} ksi (tension)")
        steps_pt.append(f"          F = As·fy_long = {row['As']:.3f}×{fy_long} = {F_r:.1f} kip")
        steps_pt.append(f"          arm = d_top - h/2 = {d_top_pos:.3f} - {pc_y:.3f} = {arm:.3f} in")
        steps_pt.append(f"          M = F×arm = {F_r:.1f}×{arm:.3f} = {M_r:.1f} kip-in")
    steps_pt.append(f"")
    steps_pt.append(f"--- Compression-side steel (bars on compression face) ---")
    F_comp_total = 0
    M_comp_total = 0
    for row in comp_rows:
        d_top_pos = row["d_cf"] if comp_face == "top" else (h - row["d_cf"])
        arm = d_top_pos - pc_y
        F_r = row["As"] * fy_long
        M_r = F_r * arm
        F_comp_total += F_r
        M_comp_total += M_r
        steps_pt.append(f"  As = {row['As']:.3f} in² at d_top = {d_top_pos:.3f} in")
        steps_pt.append(f"          εs → ∞ (c = 0), fs = fy_long = {fy_long} ksi (tension)")
        steps_pt.append(f"          F = As·fy_long = {row['As']:.3f}×{fy_long} = {F_r:.1f} kip")
        steps_pt.append(f"          arm = d_top - h/2 = {d_top_pos:.3f} - {pc_y:.3f} = {arm:.3f} in")
        steps_pt.append(f"          M = F×arm = {F_r:.1f}×{arm:.3f} = {M_r:.1f} kip-in")
    if not comp_rows:
        steps_pt.append(f"  (no compression-side bars)")

    # PT
    F_pt_total = 0
    M_pt_total = 0
    if Aps > 0:
        arm_ps = dp - pc_y
        F_ps = Aps * fpy
        M_ps = F_ps * arm_ps
        F_pt_total = F_ps
        M_pt_total = M_ps
        steps_pt.append(f"")
        steps_pt.append(f"--- Prestressing steel ---")
        steps_pt.append(f"  Aps = {Aps:.3f} in², fpy = {fpy:.1f} ksi")
        steps_pt.append(f"  F = Aps·fpy = {Aps:.3f}×{fpy:.1f} = {F_ps:.1f} kip")
        steps_pt.append(f"  arm = dp - h/2 = {dp:.3f} - {pc_y:.3f} = {arm_ps:.3f} in")
        steps_pt.append(f"  M = F×arm = {F_ps:.1f}×{arm_ps:.3f} = {M_ps:.1f} kip-in")

    Pn_t = F_tens_total + F_comp_total + F_pt_total
    # d_top_pos is already from the top face: no m_sign here, matching the plotted curve (F6)
    Mn_pt = (M_tens_total + M_comp_total + M_pt_total)

    steps_pt.append(f"")
    steps_pt.append(f"--- Moment about geometric centroid (h/2 = {pc_y:.3f} in) ---")
    steps_pt.append(f"  Mn_cc = 0 (no concrete compression)")
    steps_pt.append(f"  Mn_steel(tens) = ΣF·arm = {M_tens_total:.1f} kip-in")
    steps_pt.append(f"  Mn_steel(comp) = ΣF·arm = {M_comp_total:.1f} kip-in")
    if Aps > 0:
        steps_pt.append(f"  Mn_pt = {M_pt_total:.1f} kip-in")
    steps_pt.append(f"  Mn = 0 + {M_tens_total:.1f} + {M_comp_total:.1f} + {M_pt_total:.1f}  (bar positions measured from the top face)")
    steps_pt.append(f"     = {Mn_pt:.1f} kip-in")

    steps_pt.append(f"")
    steps_pt.append(f"--- Axial force ---")
    steps_pt.append(f"  Pn = ΣFs = {F_tens_total:.1f} + {F_comp_total:.1f} + {F_pt_total:.1f} = {Pn_t:.1f} kip (tension positive)")

    steps_pt.append(f"")
    steps_pt.append(f"--- Resistance factor ---")
    steps_pt.append(f"  εt → ∞ (c = 0) → deeply tension-controlled")
    steps_pt.append(f"  φ = {phi_t:.4f} (maximum per AASHTO 5.5.4.2)")
    steps_pt.append(f"")
    steps_pt.append(f"  Pr = φ·Pn = {phi_t:.4f} × {Pn_t:.1f} = {Pn_t*phi_t:.1f} kip")
    steps_pt.append(f"  Mr = φ·Mn = {phi_t:.4f} × {Mn_pt:.1f} = {Mn_pt*phi_t:.1f} kip-in")

    pt_tens = {
        "c": 0, "a": 0, "Pn": Pn_t, "Mn": Mn_pt,
        "Pr": Pn_t * phi_t, "Mr": Mn_pt * phi_t,
        "eps_t": 99, "phi": phi_t,
        "name": "Pure Tension",
        "description": "All steel yields in tension, no concrete contribution (c = 0)",
        "steps": steps_pt
    }
    key_points.append(pt_tens)

    return key_points


def build_pm_curve_display(I, comp_face="top"):
    """Build the 20-point P-M curve used for the display table (with Pn_max row)."""
    fc, fy_long, Es, Ept = I["fc"], fy_flex(I), I["Es"], I["Ept"]
    fpu, fpy, ecl = I["fpu"], I["fpy"], I["ecl"]
    alpha1, beta1, k_pt, etl = I["alpha1"], I["beta1"], I["k_pt"], I["etl"]
    has_pt = I["hasPT"]
    fpe = I.get("fpe", 0)
    eps_pe = fpe / Ept if Ept > 0 else 0
    is_rect, b, h, bw = I["isRect"], I["b"], I["h"], I["bw"]
    hf_top = I["hf_top"]
    hf_bot = I.get("hf_bot", 0)
    As_bot, As_top = I["As_bot"], I["As_top"]
    d_bot, d_top = I["d_bot"], I["d_top"]
    Aps, dp = I["Aps"], I["dp"]
    code_edition, section_class = I["codeEdition"], I["sectionClass"]

    if comp_face == "bottom":
        hf = h if is_rect else hf_bot
        d_tens = h - d_top
        d_comp_s = h - d_bot
        dp_cf = (h - dp) if dp > 0 else 0
        As_tens = As_top
        As_comp_s = As_bot
    else:
        hf = h if is_rect else hf_top
        d_tens = d_bot
        d_comp_s = d_top
        dp_cf = dp
        As_tens = As_bot
        As_comp_s = As_top

    pc_y = h / 2
    Ag = b * h if is_rect else b * hf_top + bw * (h - hf_top - hf_bot) + b * hf_bot
    Ast_total = As_tens + As_comp_s
    kc = alpha1
    pt_reduction = Aps * (fpe - Ept * 0.003) if Aps > 0 else 0
    Pn_max = -0.8 * (kc * fc * (Ag - Ast_total - Aps) + fy_long * Ast_total - pt_reduction)
    N = 20
    dt = max(d_tens, dp_cf) if Aps > 0 else d_tens

    pts = []
    pts.append({
        "c": 9999, "a": 9999, "eps_t": 0, "stat": "CC", "phi": phi_cc_of(I),
        "Pn": Pn_max, "Mn": 0, "Pr": Pn_max * phi_cc_of(I), "Mr": 0,
        "es_tens": 0, "fs_tens": 0, "F_tens": 0,
        "es_comp": 0, "fs_comp": 0, "F_comp": 0,
        "eps_pe": eps_pe, "delta_eps": 0, "eps_pt": eps_pe, "fps_pt": 0, "F_pt": 0,
    })

    for i in range(N, 0, -1):
        ci = dt * i / N
        ai = ci * beta1
        if is_rect or ai <= hf:
            Cc = -alpha1 * fc * b * ai
            ycc = ai / 2
        else:
            Cf = alpha1 * fc * (b - bw) * hf
            Cw = alpha1 * fc * bw * ai
            Cc = -(Cf + Cw)
            ycc = None

        es_tens = 0.003 * (d_tens - ci) / ci
        fs_tens = min(abs(es_tens) * Es, fy_long) * (1 if es_tens >= 0 else -1)
        F_tens = As_tens * fs_tens

        es_comp_s = 0.003 * (d_comp_s - ci) / ci if ci > 0 else 0
        fs_comp_s = min(abs(es_comp_s) * Es, fy_long) * (1 if es_comp_s >= 0 else -1)
        F_comp_s = As_comp_s * fs_comp_s

        Tpt = 0
        eps_p_i = 0
        fps_u_i = 0
        delta_eps_i = 0
        if Aps > 0 and dp_cf > 0:
            delta_eps_i = 0.003 * (dp_cf - ci) / ci
            eps_p_i = eps_pe + delta_eps_i
            fps_u_i = min(abs(eps_p_i) * Ept, fpy) * (1 if eps_p_i >= 0 else -1)
            Tpt = Aps * fps_u_i

        Pn = max(Cc + F_tens + F_comp_s + Tpt, Pn_max)

        # Moment about section mid-height (same formula for both comp faces)
        arm_tens = d_tens - pc_y
        arm_comp_s = d_comp_s - pc_y
        arm_pt = dp_cf - pc_y if Aps > 0 else 0
        if is_rect or ai <= hf:
            Mn_cc = -Cc * (pc_y - ycc)
        else:
            Mn_cc = Cf * (pc_y - hf / 2) + Cw * (pc_y - ai / 2)

        Mn_i = (Mn_cc + F_tens * arm_tens + F_comp_s * arm_comp_s
                + (Tpt * arm_pt if Aps > 0 else 0))

        et_i = 0.003 * (dt - ci) / ci
        phi_i = get_phi_flex(code_edition, section_class, et_i, ecl, etl, *phi_flex_overrides(I))
        st = "TC" if abs(et_i) >= etl else ("CC" if abs(et_i) <= ecl else "TR")

        pts.append({
            "c": ci, "a": ai, "eps_t": abs(et_i), "stat": st, "phi": phi_i,
            "Pn": Pn, "Mn": Mn_i, "Pr": Pn * phi_i, "Mr": Mn_i * phi_i,
            "es_tens": es_tens, "fs_tens": fs_tens, "F_tens": F_tens,
            "es_comp": es_comp_s, "fs_comp": fs_comp_s, "F_comp": F_comp_s,
            "eps_pe": eps_pe, "delta_eps": delta_eps_i, "eps_pt": eps_p_i, "fps_pt": fps_u_i, "F_pt": Tpt,
        })

    Pn_tens = As_tens * fy_long + As_comp_s * fy_long + (Aps * fpy if Aps > 0 else 0)
    phi_tens = get_phi_flex(code_edition, section_class, 0.01, ecl, etl, *phi_flex_overrides(I))
    pts.append({
        "c": 0, "a": 0, "eps_t": 99, "stat": "TC", "phi": phi_tens,
        "Pn": Pn_tens, "Mn": 0, "Pr": Pn_tens * phi_tens, "Mr": 0,
        "es_tens": 99, "fs_tens": fy_long, "F_tens": As_tens * fy_long,
        "es_comp": 99, "fs_comp": fy_long, "F_comp": As_comp_s * fy_long,
        "eps_pe": eps_pe, "delta_eps": 99, "eps_pt": 99, "fps_pt": fpy if Aps > 0 else 0, "F_pt": Aps * fpy if Aps > 0 else 0,
    })
    return pts


def pm_signed_at_pu(pm_curve, Pu, direction):
    """Signed capacity of one P-M branch at Pu, measured in `direction` (+1 sagging curve, -1 hogging
    curve): max over the segments crossing Pu of direction·Mr_interp. Negative = the branch has crossed
    to the opposite moment sign (e.g. lightly reinforced face under axial tension: no capacity in that
    direction). None when no segment crosses Pu."""
    best = None
    for i in range(len(pm_curve) - 1):
        p1, p2 = pm_curve[i], pm_curve[i + 1]
        lo = min(p1["Pr"], p2["Pr"])
        hi = max(p1["Pr"], p2["Pr"])
        if Pu >= lo and Pu <= hi:
            if abs(p2["Pr"] - p1["Pr"]) < 1e-10:
                v = max(direction * p1["Mr"], direction * p2["Mr"])
            else:
                t = (Pu - p1["Pr"]) / (p2["Pr"] - p1["Pr"])
                v = direction * (p1["Mr"] + t * (p2["Mr"] - p1["Mr"]))
            best = v if best is None else max(best, v)
    return best


def pm_opposite_side_ng(pm_sag, pm_hog, Pu, Mu):
    """True when (Pu, Mu) lies beyond the OPPOSITE branch of the P-M diagram (PM1). Under axial tension
    an asymmetric section's two boundaries can both lie on one moment side (e.g. bottom bars only,
    P = +100 kip: admissible M from about -200 to -80 kip-ft, AdSec), so a small - even zero - moment in
    the other sense is outside the diagram although the capacity in its own direction is large."""
    if Mu >= 0:
        curve, other = pm_hog, pm_signed_at_pu(pm_hog, Pu, -1)
    else:
        curve, other = pm_sag, pm_signed_at_pu(pm_sag, Pu, 1)
    if other is None or not curve:
        return False
    tol = 1e-6 * max(1.0, max(abs(p["Mr"]) for p in curve))
    return other < -tol and abs(Mu) < -other


def get_mr_at_pu(pm_curve, Pu, direction=None):
    """Interpolate Mr from factored P-M curve at given Pu (always >= 0).
    direction (+1 sagging curve / -1 hogging curve): capacity in the demand direction, 0 where the curve
    has crossed to the opposite sign (OPEN_VERIFICATION_ITEMS PM1). direction=None: legacy max |Mr|
    (sign ignored) — only for symmetric sections (column-on-shaft envelope)."""
    if direction is not None:
        v = pm_signed_at_pu(pm_curve, Pu, direction)
        return v if v is not None and v > 0 else 0.0
    max_mr = 0
    for i in range(len(pm_curve) - 1):
        p1, p2 = pm_curve[i], pm_curve[i + 1]
        lo = min(p1["Pr"], p2["Pr"])
        hi = max(p1["Pr"], p2["Pr"])
        if Pu >= lo and Pu <= hi:
            if abs(p2["Pr"] - p1["Pr"]) < 1e-10:
                max_mr = max(max_mr, abs(p1["Mr"]), abs(p2["Mr"]))
            else:
                t = (Pu - p1["Pr"]) / (p2["Pr"] - p1["Pr"])
                mr_interp = p1["Mr"] + t * (p2["Mr"] - p1["Mr"])
                max_mr = max(max_mr, abs(mr_interp))
    return max_mr


def get_pm_equilibrium_at_pu(pm_data, Pu, direction=None):
    """Find the P-M display point closest to Pr = Pu and interpolate c, strains, stresses.
    direction (+1 / -1): pick the crossing with the largest capacity in that direction (signed),
    as get_mr_at_pu; None: largest |Mr| (legacy)."""
    # Find the segment where Pr crosses Pu with maximum |Mr| (capacity side)
    best = None
    best_mr = 0 if direction is None else -math.inf
    for i in range(len(pm_data) - 1):
        p1, p2 = pm_data[i], pm_data[i + 1]
        lo = min(p1.get("Pr", 0), p2.get("Pr", 0))
        hi = max(p1.get("Pr", 0), p2.get("Pr", 0))
        if Pu >= lo and Pu <= hi:
            dPr = p2["Pr"] - p1["Pr"]
            if abs(dPr) < 1e-10:
                t = 0.5
            else:
                t = (Pu - p1["Pr"]) / dPr
            t = max(0, min(1, t))
            mr_interp = p1["Mr"] + t * (p2["Mr"] - p1["Mr"])
            score = abs(mr_interp) if direction is None else direction * mr_interp
            if score >= best_mr:
                best_mr = score
                result = {}
                for key in ["c", "a", "eps_t", "phi", "Pn", "Mn", "Pr", "Mr",
                            "es_tens", "fs_tens", "F_tens", "es_comp", "fs_comp", "F_comp",
                            "eps_pe", "delta_eps", "eps_pt", "fps_pt", "F_pt"]:
                    v1 = p1.get(key)
                    v2 = p2.get(key)
                    if v1 is not None and v2 is not None and isinstance(v1, (int, float)) and isinstance(v2, (int, float)):
                        result[key] = v1 + t * (v2 - v1)
                    else:
                        result[key] = v1
                # Interpolate per-row arrays (rows_tens, rows_comp)
                for arr_key in ("rows_tens", "rows_comp"):
                    arr1 = p1.get(arr_key, [])
                    arr2 = p2.get(arr_key, [])
                    if arr1 and arr2 and len(arr1) == len(arr2):
                        interp_arr = []
                        for j in range(len(arr1)):
                            rd = {"d_cf": arr1[j]["d_cf"], "As": arr1[j]["As"]}
                            for k in ("es", "fs", "F"):
                                v1r = arr1[j].get(k, 0)
                                v2r = arr2[j].get(k, 0)
                                if isinstance(v1r, (int, float)) and isinstance(v2r, (int, float)):
                                    rd[k] = v1r + t * (v2r - v1r)
                                else:
                                    rd[k] = v1r
                            interp_arr.append(rd)
                        result[arr_key] = interp_arr
                    else:
                        result[arr_key] = arr1 if arr1 else arr2
                best = result
    return best


# ─── Flexure ────────────────────────────────────────────────────────

def do_flexure(I, Pu, Mu, Ms, Ps):
    """
    Compute flexural capacity, P-M interaction, cracked section analysis.
    Sign convention:
      Positive Mu -> top in compression, bottom in tension (sagging)
      Negative Mu -> bottom in compression, top in tension (hogging)
    """
    fc, fy_long, Es, Ept = I["fc"], fy_flex(I), I["Es"], I["Ept"]
    fpu, fpy, ecl = I["fpu"], I["fpy"], I["ecl"]
    alpha1, beta1, k_pt, etl = I["alpha1"], I["beta1"], I["k_pt"], I["etl"]
    is_rect, b, h, bw = I["isRect"], I["b"], I["h"], I["bw"]
    hf_top, hf_bot = I["hf_top"], I["hf_bot"]
    As_top, As_bot = I["As_top"], I["As_bot"]
    d_top, d_bot = I["d_top"], I["d_bot"]
    bar_d_top, bar_d_bot = I["bar_d_top"], I["bar_d_bot"]
    Aps, dp, cover = I["Aps"], I["dp"], I["cover"]
    n_mod, Ec = I["n_mod"], I["Ec"]
    gamma_e = I["gamma_e"]
    lam = I["lam"]  # 5.4.2.8: lightweight concrete factor (used in fr per D3/D4)
    code_edition, section_class = I["codeEdition"], I["sectionClass"]

    # Assign tension/compression based on moment sign
    # All depths measured from the compression face
    if Mu >= 0:
        # Positive moment: top in compression
        As = As_bot          # tension steel (bottom bars)
        ds = d_bot           # depth of tension steel from top (comp face)
        As_comp = As_top     # compression steel (top bars)
        d_s_comp = d_top     # depth of comp steel from top (comp face)
        hf = hf_top if not is_rect else ds  # compression flange depth
        bar_d_tens = bar_d_bot
        bar_d_comp = bar_d_top
        nBars_tens = I["nBars_bot"]
        nBars_comp = I["nBars_top"]
        barN_tens = I["barN_bot"]
        barN_comp = I["barN_top"]
        comp_face = "top"
    else:
        # Negative moment: bottom in compression
        As = As_top          # tension steel (top bars)
        ds = h - d_top       # depth of top bars from bottom (comp face)
        As_comp = As_bot     # compression steel (bottom bars)
        d_s_comp = h - d_bot # depth of bottom bars from bottom (comp face)
        hf = hf_bot if not is_rect else ds  # compression flange depth (bottom flange)
        bar_d_tens = bar_d_top
        bar_d_comp = bar_d_bot
        nBars_tens = I["nBars_top"]
        nBars_comp = I["nBars_bot"]
        barN_tens = I["barN_top"]
        barN_comp = I["barN_bot"]
        # PT depth from bottom face
        dp = h - dp if dp > 0 else 0
        comp_face = "bottom"

    bv = b if is_rect else bw

    # ── Neutral axis (Whitney, pure bending Pu=0) ──
    na_breakdown = EqBreakdown("Neutral Axis (Pure Bending, c from strain compatibility)")

    denom_R_input = alpha1 * fc * beta1 * b + (k_pt * Aps * fpu / dp if Aps > 0 and dp > 0 else 0)
    denom_R = denom_R_input

    # AASHTO simplified approach:
    # 1) Trial c assuming f's = fy_long (include A's)
    # 2) Check c_trial >= 3·d's AND fy_long <= 60 ksi
    # 3) If fails → redo c without A's, exclude A's from Mn
    # P-M strain compatibility check always handles compression steel correctly.
    comp_steel_yields = False
    c_trial = 0
    if As_comp > 0 and d_s_comp > 0:
        numer_with = As * fy_long + (Aps * fpu if Aps > 0 else 0) - As_comp * fy_long
        c_trial = numer_with / denom_R if denom_R > 0 else 0.01
        if c_trial <= 0:
            c_trial = 0.01
        comp_steel_yields = (c_trial >= 3 * d_s_comp) and (I["fy_long"] <= 60)

        if comp_steel_yields:
            c = c_trial
            na_breakdown.add(f"Trial c with A's·fy_long: c = {fmt_num(c_trial, 4)} in",
                            f"c ≥ 3·d's = {fmt_num(3*d_s_comp, 3)}? YES, fy_long ≤ 60? YES → compression steel yields, include A's",
                            c_trial, "in")
        else:
            numer_without = As * fy_long + (Aps * fpu if Aps > 0 else 0)
            c = numer_without / denom_R if denom_R > 0 else 0.01
            if c <= 0:
                c = 0.01
            na_breakdown.add(f"Trial c with A's·fy_long: c = {fmt_num(c_trial, 4)} in",
                            f"c ≥ 3·d's = {fmt_num(3*d_s_comp, 3)}? {'YES' if c_trial >= 3*d_s_comp else 'NO'}, fy_long ≤ 60? {'YES' if I['fy_long'] <= 60 else 'NO'} → A's excluded",
                            c_trial, "in")
            na_breakdown.add(f"Re-solve c without A's",
                            f"c = ({fmt_num(As, 2)}·{fmt_num(fy_long, 0)} + {fmt_num(Aps, 2)}·{fmt_num(fpu, 0)}) / {fmt_num(denom_R, 2)}",
                            c, "in")
    else:
        c = (As * fy_long + (Aps * fpu if Aps > 0 else 0)) / denom_R if denom_R > 0 else 0.01
        if c <= 0:
            c = 0.01
        comp_steel_yields = True  # no compression steel to worry about

    # Denominator breakdown
    if Aps > 0 and dp > 0:
        na_breakdown.add(f"denom = α₁·fc·β₁·b + k·Aps·fpu/dp",
                        f"= {fmt_num(alpha1, 3)}·{fmt_num(fc, 1)}·{fmt_num(beta1, 3)}·{fmt_num(b, 1)} + {fmt_num(k_pt, 4)}·{fmt_num(Aps, 2)}·{fmt_num(fpu, 0)}/{fmt_num(dp, 1)}",
                        denom_R_input, "")
    else:
        na_breakdown.add(f"denom = α₁·fc·β₁·b",
                        f"= {fmt_num(alpha1, 3)}·{fmt_num(fc, 1)}·{fmt_num(beta1, 3)}·{fmt_num(b, 1)}",
                        denom_R_input, "")
    if comp_steel_yields and As_comp > 0:
        na_breakdown.add(f"c = (As·fy_long + Aps·fpu − A's·fy_long) / denom",
                        f"= ({fmt_num(As, 2)}·{fmt_num(fy_long, 0)} + {fmt_num(Aps, 2)}·{fmt_num(fpu, 0)} − {fmt_num(As_comp, 2)}·{fmt_num(fy_long, 0)}) / {fmt_num(denom_R, 2)}",
                        c, "in")
    else:
        na_breakdown.add(f"c = (As·fy_long + Aps·fpu) / denom",
                        f"= ({fmt_num(As, 2)}·{fmt_num(fy_long, 0)} + {fmt_num(Aps, 2)}·{fmt_num(fpu, 0)}) / {fmt_num(denom_R, 2)}",
                        c, "in")

    a = c * beta1
    na_breakdown.add(f"a = β₁·c",
                    f"= {fmt_num(beta1, 3)}·{fmt_num(c, 3)}", a, "in")

    # T-section check: if a > hf, re-solve with T-section formula
    if not is_rect and a > hf and hf > 0:
        denom_T_input = alpha1 * fc * beta1 * bw + (k_pt * Aps * fpu / dp if Aps > 0 and dp > 0 else 0)
        flange_comp = alpha1 * fc * (b - bw) * hf
        if comp_steel_yields and As_comp > 0:
            numer_T = As * fy_long + (Aps * fpu if Aps > 0 else 0) - As_comp * fy_long
        else:
            numer_T = As * fy_long + (Aps * fpu if Aps > 0 else 0)
        c_T = (numer_T - flange_comp) / denom_T_input if denom_T_input > 0 else c
        if c_T > 0:
            na_breakdown.add(f"T-section re-solve: c = (numer − α₁·fc·(b−bw)·hf) / denom_T",
                            f"NA extends into web: c_T = {fmt_num(c_T, 3)} in",
                            c_T, "in")
            c = c_T
    if c <= 0:
        c = 0.01
    a = c * beta1

    # ── PT in compression zone check ──
    # AASHTO defines Aps as area on the flexural TENSION side.
    # If dp (from comp face) < c, the tendon is inside the compression zone
    # and should not be included in the simplified equilibrium.
    pt_in_compression = (Aps > 0 and dp > 0 and dp < c)
    if pt_in_compression:
        na_breakdown.add(f"dp = {fmt_num(dp, 2)} < c = {fmt_num(c, 3)} → PT in compression zone, re-solve without Aps",
                        f"Tendon excluded from simplified equilibrium (Aps on tension side = 0)",
                        0, "")
        # Re-solve c without any Aps contribution
        denom_R_noAps = alpha1 * fc * beta1 * b
        if comp_steel_yields and As_comp > 0:
            c = (As * fy_long - As_comp * fy_long) / denom_R_noAps if denom_R_noAps > 0 else 0.01
        else:
            c = (As * fy_long) / denom_R_noAps if denom_R_noAps > 0 else 0.01
        if c <= 0:
            c = 0.01
        a = c * beta1
        # T-section re-check without Aps
        if not is_rect and a > hf and hf > 0:
            denom_T_noAps = alpha1 * fc * beta1 * bw
            if comp_steel_yields and As_comp > 0:
                numer_T = As * fy_long - As_comp * fy_long
            else:
                numer_T = As * fy_long
            flange_comp = alpha1 * fc * (b - bw) * hf
            c_T = (numer_T - flange_comp) / denom_T_noAps if denom_T_noAps > 0 else c
            if c_T > 0:
                c = c_T
        if c <= 0:
            c = 0.01
        a = c * beta1
        na_breakdown.add(f"Re-solved c (no Aps): c = {fmt_num(c, 4)} in, a = {fmt_num(a, 4)} in",
                        f"", c, "in")

    # Aps_tens: area of prestressing steel on the tension side (for de, dv, shear)
    Aps_tens = 0 if pt_in_compression else Aps
    fps_calc = fpu * (1 - k_pt * c / dp) if Aps_tens > 0 and dp > 0 else 0

    # ── c/ds check (5.6.2.1-1): verify fs = fy_long assumption ──
    c_ds_ratio = c / ds if ds > 0 else 0
    c_ds_limit = 0.003 / (0.003 + ecl) if ecl > 0 else 1.0
    c_ds_ok = c_ds_ratio <= c_ds_limit
    use_strain_compat = not c_ds_ok

    # Compression steel strain/stress at final c (for reporting)
    if As_comp > 0 and d_s_comp > 0:
        eps_comp = 0.003 * (c - d_s_comp) / c if c > 0 else 0
        fs_comp = fy_long if comp_steel_yields else min(abs(eps_comp) * Es, fy_long) if c > d_s_comp else 0
    else:
        eps_comp = 0
        fs_comp = 0

    # ── Mn (pure bending) ──
    mn_breakdown = EqBreakdown("Moment Capacity (Mn at Pu = 0)")
    if fy_long != I["fy_long"]:
        mn_breakdown.add(f"fy (flexure) = expected yield = {fmt_num(fy_long, 1)} ksi",
                         f"specified fy = {fmt_num(I['fy_long'], 1)} ksi kept for φ strain limits, crack control "
                         "and the longitudinal (shear/torsion) check", fy_long, "ksi")

    # Compression steel contribution to Mn (AASHTO Eq. 5.6.3.2.2-1):
    # Mn = As·fy_long·(ds−a/2) + Aps·fps·(dp−a/2) + A's·f's·(a/2 − d's)
    # The last term adds capacity when d's < a/2, reduces when d's > a/2.
    comp_Mn = As_comp * fs_comp * (a / 2 - d_s_comp) if comp_steel_yields and As_comp > 0 else 0

    if is_rect or a <= hf:
        # Rectangular behavior: entire compression block within flange
        Ts = As * fy_long
        mom_arm_s = ds - a / 2
        Mn_s = Ts * mom_arm_s if Ts > 0 else 0
        
        Aps_contrib = 0
        if Aps_tens > 0:
            Aps_contrib = Aps_tens * fps_calc * (dp - a / 2)
            mn_breakdown.add(f"Ts = As·fy_long = {fmt_num(As, 2)}·{fmt_num(fy_long, 0)}",
                            f"", Ts, "kip")
            mn_breakdown.add(f"Tps = Aps·fps = {fmt_num(Aps_tens, 2)}·{fmt_num(fps_calc, 1)}",
                            f"", Aps_tens * fps_calc, "kip")
            mn_breakdown.add(f"Mn = As·fy_long·(ds − a/2) + Aps·fps·(dp − a/2)" + (f" + A's·f's·(a/2 − d's)" if comp_steel_yields and As_comp > 0 else ""),
                            f"= {fmt_num(As, 2)}·{fmt_num(fy_long, 0)}·({fmt_num(ds, 2)} − {fmt_num(a/2, 2)}) + {fmt_num(Aps_tens, 2)}·{fmt_num(fps_calc, 1)}·({fmt_num(dp, 2)} − {fmt_num(a/2, 2)})"
                            + (f" + {fmt_num(As_comp, 2)}·{fmt_num(fs_comp, 1)}·({fmt_num(a/2, 2)} − {fmt_num(d_s_comp, 2)})" if comp_steel_yields and As_comp > 0 else ""),
                            Mn_s + Aps_contrib + comp_Mn, "kip-in")
        else:
            mn_breakdown.add(f"Ts = As·fy_long = {fmt_num(As, 2)}·{fmt_num(fy_long, 0)}",
                            f"", Ts, "kip")
            if pt_in_compression:
                mn_breakdown.add(f"PT tendon in compression zone (dp < c) → Aps excluded",
                                f"", 0, "")
            mn_breakdown.add(f"Mn = As·fy_long·(ds − a/2)" + (f" + A's·f's·(a/2 − d's)" if comp_steel_yields and As_comp > 0 else ""),
                            f"= {fmt_num(As, 2)}·{fmt_num(fy_long, 0)}·({fmt_num(ds, 2)} − {fmt_num(a/2, 2)})"
                            + (f" + {fmt_num(As_comp, 2)}·{fmt_num(fs_comp, 1)}·({fmt_num(a/2, 2)} − {fmt_num(d_s_comp, 2)})" if comp_steel_yields and As_comp > 0 else ""),
                            Mn_s + comp_Mn, "kip-in")
        
        Mn = Mn_s + Aps_contrib + comp_Mn
    else:
        # T-section: compression block extends into web
        Cf = alpha1 * fc * (b - bw) * hf   # force from overhanging flanges
        Cw = alpha1 * fc * bw * a           # force from web rectangle
        mn_breakdown.add(f"T-section: Cf = α₁·fc·(b−bw)·hf",
                        f"= {fmt_num(alpha1, 3)}·{fmt_num(fc, 1)}·({fmt_num(b, 1)}−{fmt_num(bw, 1)})·{fmt_num(hf, 2)}", Cf, "kip")
        mn_breakdown.add(f"Cw = α₁·fc·bw·a",
                        f"= {fmt_num(alpha1, 3)}·{fmt_num(fc, 1)}·{fmt_num(bw, 1)}·{fmt_num(a, 3)}", Cw, "kip")
        
        # Take moments about the web block centroid: Cw has zero arm.
        Mn = (As * fy_long * (ds - a / 2) + Cf * (a - hf) / 2
              + (Aps_tens * fps_calc * (dp - a / 2) if Aps_tens > 0 else 0)
              + (As_comp * fs_comp * (a / 2 - d_s_comp) if comp_steel_yields and As_comp > 0 else 0))
        mn_breakdown.add("Mn = As·fy_long·(ds−a/2) + Cf·(a−hf)/2" + (" + Aps·fps·(dp−a/2)" if Aps_tens > 0 else "") + (" + A's·f's·(a/2−d's)" if comp_steel_yields and As_comp > 0 else ""),
                        f"= {fmt_num(As*fy_long, 1)}·({fmt_num(ds, 2)}−{fmt_num(a/2, 2)}) + {fmt_num(Cf, 1)}·({fmt_num(a, 2)}−{fmt_num(hf, 2)})/2"
                        + (f" + {fmt_num(Aps_tens*fps_calc, 1)}·({fmt_num(dp, 2)}−{fmt_num(a/2, 2)})" if Aps_tens > 0 else "")
                        + (f" + {fmt_num(As_comp*fs_comp, 1)}·({fmt_num(a/2, 2)}−{fmt_num(d_s_comp, 2)})" if comp_steel_yields and As_comp > 0 else ""),
                        Mn, "kip-in")

    # Clamp Mn to 0 when no tension reinforcement exists
    if As <= 0 and Aps <= 0:
        Mn = 0

    # ── Strain & phi ──
    phi_breakdown = EqBreakdown("Reduction Factor (φ) Calculation")
    
    dt = max(ds, dp) if Aps_tens > 0 else ds
    if Aps_tens > 0:
        phi_breakdown.add(f"dt = max(ds, dp) = max({fmt_num(ds, 3)}, {fmt_num(dp, 3)})",
                         f"", dt, "in")
    elif pt_in_compression:
        phi_breakdown.add(f"dt = ds (PT in compression zone, dp excluded)",
                         f"= {fmt_num(ds, 3)}", dt, "in")
    else:
        phi_breakdown.add(f"dt = ds = {fmt_num(ds, 3)}",
                         f"", dt, "in")
    
    eps_t = 0.003 * (dt - c) / c if c > 0 else 99
    phi_breakdown.add(f"εt = 0.003·(dt − c)/c = 0.003·({fmt_num(dt, 3)} − {fmt_num(c, 3)})/{fmt_num(c, 3)}",
                     f"", eps_t, "")
    
    phi_breakdown.add(f"εcl = {fmt_num(ecl, 4)}, εtl = {fmt_num(etl, 4)}",
                     f"", 0, "")
    
    phi_f = get_phi_flex(code_edition, section_class, eps_t, ecl, etl, *phi_flex_overrides(I))
    fo = I.get("factor_overrides", {})
    # φf / φc overrides now set the tension- / compression-controlled φ inside
    # get_phi_flex (same φ as the P–M curve), instead of a fixed φ here.
    if abs(eps_t) >= etl:
        sec_status = "TENSION CONTROLLED"
        phi_breakdown.add(f"εt = {fmt_num(eps_t, 4)} ≥ εtl = {fmt_num(etl, 4)} → TENSION CONTROLLED → φ = {fmt_num(phi_f, 2)}",
                         f"", phi_f, "")
    elif abs(eps_t) <= ecl:
        sec_status = "COMPRESSION CONTROLLED"
        phi_breakdown.add(f"εt = {fmt_num(eps_t, 4)} ≤ εcl = {fmt_num(ecl, 4)} → COMPRESSION CONTROLLED → φ = {fmt_num(phi_f, 2)}",
                         f"", phi_f, "")
    else:
        sec_status = "TRANSITION"
        phi_breakdown.add(f"φ = {fmt_num(phi_cc_of(I), 2)} + k·(εt − εcl)/(εtl − εcl) [TRANSITION]",
                         f"= {fmt_num(phi_cc_of(I), 2)} + {fmt_num(phi_f - phi_cc_of(I), 3)}", phi_f, "")
    
    Mr = phi_f * Mn
    phi_breakdown.add(f"Mr = φ·Mn = {fmt_num(phi_f, 2)}·{fmt_num(Mn, 1)}",
                     f"reduced moment capacity (design strength)", Mr, "kip-in")

    # ── dv (5.7.2.8) ──
    tot_tens = As * fy_long + (Aps_tens * fps_calc if Aps_tens > 0 else 0)
    dv1 = Mn / tot_tens if tot_tens > 0 else 0
    dv2 = 0.72 * h
    if Aps_tens > 0 and As > 0:
        de = (Aps_tens * fps_calc * dp + As * fy_long * ds) / tot_tens
    elif Aps_tens > 0:
        de = dp
    else:
        de = ds
    dv3 = 0.9 * de
    dv = max(dv1, dv2, dv3)
    depth_info = {}
    if I.get("ri_dv_method", "moment") not in ("moment", "resultants"):
        raise ValueError("Unknown rectangular/I-section shear depth method.")
    if I.get("ri_dv_method") == "resultants":
        depth_info = _resultant_depth(I, comp_face)
        depth_info["dv_moment"] = dv
        dv = depth_info["dv_resultants"]

    # ── P-M Interaction Diagram ──
    pm_curve = build_pm_curve(I, comp_face)
    pm_data = pm_curve  # table shows all points directly — same as graph
    pm_curve_sag = build_pm_curve(I, "top")
    pm_curve_hog = build_pm_curve(I, "bottom")
    pm_key_points = compute_pm_key_points(I, pm_curve, comp_face, Pu)
    pm_dir = 1 if comp_face == "top" else -1  # sagging curve Mr > 0, hogging Mr < 0 (PM1)
    Mr_atPu = get_mr_at_pu(pm_curve, Pu, pm_dir)
    pm_eq = get_pm_equilibrium_at_pu(pm_curve, Pu, pm_dir)

    # ── Minimum flexure reinforcement (5.6.3.3) ──
    fo = I.get("factor_overrides", {})
    # γ1 per AASHTO LRFD 10th Ed Table 5.6.3.3-1 (audit D13, verified 2026-05-14):
    #   1.2  → precast segmental construction
    #   1.6  → all other concrete structures (engine default)
    # γ2 per same table (audit D14, consistent with bonded assumption D9):
    #   1.1  → bonded tendons (engine default)
    #   1.0  → unbonded tendons (override via factor_overrides if applicable)
    gamma1 = fo.get("gamma1_f", 1.6)
    gamma2 = fo.get("gamma2_f", 1.1)
    # γ3 per Table 5.6.3.3: depends on ASTM spec of the nonprestressed reinforcement;
    # "For prestressing steel, γ3 shall be taken as 1.0" → 1.0 when tension-side PT (F2)
    astm_spec = I.get("astm_spec", "A615_60")
    astm_gamma3_map = {
        "A615_60": 0.67, "A615_75": 0.75, "A615_80": 0.76,
        "A706_60": 0.75, "A706_80": 0.8,
        "A1035_100": 0.67,
        "A615": 0.67, "A706": 0.75  # Legacy values
    }
    gamma3_default = 1.0 if Aps_tens > 0 else astm_gamma3_map.get(astm_spec, 0.67)
    gamma3 = fo.get("gamma3_f", gamma3_default)
    # AASHTO 5.4.2.6: fr = 0.24·λ·√fc' (λ from 5.4.2.8 for lightweight concrete)
    fr = 0.24 * lam * math.sqrt(fc) if fc > 0 else 0
    if is_rect:
        Sc = b * h * h / 6
    else:
        A1, y1 = b * hf_top, hf_top / 2
        hw = h - hf_top - hf_bot
        A2, y2 = bw * hw, hf_top + hw / 2
        A3, y3 = b * hf_bot, hf_top + hw + hf_bot / 2
        At = A1 + A2 + A3
        yb = (A1 * y1 + A2 * y2 + A3 * y3) / At if At > 0 else h / 2
        It = (b * hf_top ** 3 / 12 + A1 * (yb - y1) ** 2
              + bw * hw ** 3 / 12 + A2 * (yb - y2) ** 2
              + b * hf_bot ** 3 / 12 + A3 * (yb - y3) ** 2)
        Sc = It / ((h - yb) if Mu >= 0 else yb) if min(yb, h - yb) > 0 else 0  # tension-fibre S (F4)
    # fcpe: compressive stress at extreme tension fiber due to effective prestress (5.6.3.3)
    # fcpe = P/A + P*e*yt/I  where P = Aps*fpe, e = eccentricity from centroid to PT
    Aps_mcr = I.get("Aps", 0)
    fpe_mcr = I.get("fpe", 0)
    Ag_mcr = I.get("Ag", b * h)
    Ig_mcr = I.get("Ig", b * h ** 3 / 12.0)
    yb_c = I.get("yb_centroid", h / 2.0)  # centroid from top
    dp_mcr = I.get("dp", h / 2.0)
    P_eff = Aps_mcr * fpe_mcr  # effective prestress force (kip)
    # Eccentricity: distance from section centroid to PT centroid (positive if PT below centroid)
    e_pt = dp_mcr - yb_c
    # Distance from centroid to extreme tension fiber
    # For positive moment (top compression): tension fiber is at bottom, yt = h - yb_c
    # For negative moment (bottom compression): tension fiber is at top, yt = yb_c
    if Mu >= 0:
        yt_mcr = h - yb_c
    else:
        yt_mcr = yb_c
    if Ag_mcr > 0 and Ig_mcr > 0 and P_eff > 0:
        # Tendon below centroid (e > 0) compresses the bottom fibre and decompresses the top (F3)
        fcpe = P_eff / Ag_mcr + (1 if Mu >= 0 else -1) * P_eff * e_pt * yt_mcr / Ig_mcr
        fcpe = max(fcpe, 0)  # fcpe is compressive stress, must be >= 0
    else:
        fcpe = 0
    # Full AASHTO 5.6.3.3-1: Mcr = γ₃·(γ₁·fr + γ₂·fcpe)·Sc - Mdnc·(Sc/Snc - 1)
    # Non-composite assumption: Sc = Snc, so Mdnc term = 0
    Mcr = gamma3 * (gamma1 * fr + gamma2 * fcpe) * Sc
    Mcond = min(1.33 * abs(Mu), Mcr)
    min_flex_ok = Mr >= Mcond

    # ── Crack control (5.6.7) ──
    # Service tension face (Ms side) layer closest to it (F5b/D-C1 2026-12-04; was the Mu-side bar).
    # dc to the bar centre: cover is clear to the stirrup, as in the UI's auto d (M1)
    ck_n, ck_db, ck_s, ck_note = crack_layer(I, "bot" if Ms >= 0 else "top")
    dc = cover + (I["shBar_d"] if I["Av"] > 0 else 0) + ck_db / 2
    beta_s = 1 + dc / (0.7 * (h - dc)) if (h - dc) > 0 else 1
    fss_simp = 0.6 * I["fy_long"]
    s_crack = (700 * gamma_e) / (beta_s * fss_simp) - 2 * dc if (beta_s * fss_simp) > 0 else 0
    # Crack-mode toggle (AASHTO 5.6.7-1): fss behind s_max = calculated / capped at 0.6*fy / 0.6*fy
    # (crack_fss_used); s_crack_capped keeps its historical key name and is s_max at fss = 0.6*fy.
    crack_mode = crack_mode_of(I)
    s_crack_capped = s_crack  # using fss_simp = 0.6*fy
    # s_crack_actual and fss_used are finalized after fss is computed below.

    # ── Spacing (5.10.3) ──
    s_min_ck = max(1.5 * bar_d_tens, 1.5 * I["ag"], 1.5)
    s_max_ck = min(1.5 * h, 18)

    # ── Cracked section (service) — uses Ms sign independently of Mu ──
    # Determine service tension/compression assignment based on Ms sign
    if Ms >= 0:
        # Positive service moment: top in compression
        s_As = As_bot;  s_ds = d_bot
        s_As_comp = As_top;  s_d_s_comp = d_top
        s_hf = hf_top if not is_rect else s_ds
        s_dp = I["dp"]
        s_comp_face = "top"
    else:
        # Negative service moment: bottom in compression
        s_As = As_top;  s_ds = h - d_top
        s_As_comp = As_bot;  s_d_s_comp = h - d_bot
        s_hf = hf_bot if not is_rect else s_ds
        s_dp = (h - I["dp"]) if I["dp"] > 0 else 0
        s_comp_face = "bottom"

    nAs = s_As * n_mod
    n_pt = Ept / Ec if Aps > 0 and Ec > 0 else 0
    nAps = Aps * n_pt
    if is_rect or s_hf >= h:
        # Rectangular section
        qa = b / 2
        qb_val = nAs + nAps
        qc_val = -(nAs * s_ds + nAps * s_dp)
        disc = qb_val * qb_val - 4 * qa * qc_val
        c_cr = (-qb_val + math.sqrt(disc)) / (2 * qa) if disc > 0 and qa > 0 else 0
        Icr = b * c_cr ** 3 / 3 + nAs * (s_ds - c_cr) ** 2 + (nAps * (s_dp - c_cr) ** 2 if Aps > 0 else 0)
    else:
        # T-section: try cracked NA within flange first
        qa = b / 2
        qb_val = nAs + nAps
        qc_val = -(nAs * s_ds + nAps * s_dp)
        disc = qb_val * qb_val - 4 * qa * qc_val
        c_cr = (-qb_val + math.sqrt(disc)) / (2 * qa) if disc > 0 and qa > 0 else 0
        if c_cr > s_hf:
            # NA extends into web — re-solve with T-section quadratic
            qa_t = bw / 2
            qb_t = nAs + nAps + (b - bw) * s_hf
            qc_t = -(nAs * s_ds + nAps * s_dp + (b - bw) * s_hf * s_hf / 2)
            disc_t = qb_t * qb_t - 4 * qa_t * qc_t
            c_cr = (-qb_t + math.sqrt(disc_t)) / (2 * qa_t) if disc_t > 0 and qa_t > 0 else 0
        if c_cr <= s_hf:
            Icr = b * c_cr ** 3 / 3 + nAs * (s_ds - c_cr) ** 2 + (nAps * (s_dp - c_cr) ** 2 if Aps > 0 else 0)
        else:
            # Icr for T with NA in web
            Icr = (b * s_hf ** 3 / 12 + b * s_hf * (c_cr - s_hf / 2) ** 2
                   + bw * (c_cr - s_hf) ** 3 / 3
                   + nAs * (s_ds - c_cr) ** 2
                   + (nAps * (s_dp - c_cr) ** 2 if Aps > 0 else 0))

    # Service stress breakdown
    serv_breakdown = EqBreakdown("Service Flexure Stress (Cracked Section Analysis)")
    
    M_serv = abs(Ms)
    addlBM = Ps * (h / 2 - c_cr)
    M_total_serv = M_serv + addlBM
    
    serv_breakdown.add(f"Ms (service moment demand)", f"", M_serv, "kip-in")
    if Ps != 0:
        serv_breakdown.add(f"Additional BM = Ps·(h/2 - c_cr) = {fmt_num(Ps, 1)}·({fmt_num(h/2, 2)} - {fmt_num(c_cr, 2)})",
                          f"secondary moment from axial offset", addlBM, "kip-in")
        serv_breakdown.add(f"Ms_total = Ms + addl_BM", f"", M_total_serv, "kip-in")
    
    A_conc_cr = c_cr * b if (is_rect or c_cr <= s_hf) else b * s_hf + bw * (c_cr - s_hf)  # M2
    fss = (M_total_serv * (s_ds - c_cr) / Icr * n_mod + Ps / (nAs + nAps + A_conc_cr) * n_mod) if Icr > 0 else 0
    serv_breakdown.add(f"fss = M·(ds-c_cr)/Icr·n + Ps·n/(transformed area)",
                      f"service rebar stress = {fmt_num(M_total_serv, 1)}·{fmt_num(s_ds - c_cr, 2)}/{fmt_num(Icr, 1)}·{fmt_num(n_mod, 2)}",
                      fss, "ksi")
    
    fps_serv = (M_total_serv * (s_dp - c_cr) / Icr * n_pt) if Aps > 0 and Icr > 0 else 0
    if Aps > 0 and fps_serv > 0:
        serv_breakdown.add(f"fps_serv = M·(dp-c_cr)/Icr·npt",
                          f"service strand stress", fps_serv, "ksi")
    
    eps_rb = fss / Es if Es > 0 else 0
    curv = abs(eps_rb / (s_ds - c_cr)) if (s_ds - c_cr) != 0 else 0
    c_serv = c_cr

    # Non-prestressed sections (user decision 2026-12-09): fss by strain compatibility under Ms + Ps via the
    # moment-curvature fibre engine (service_state: linear concrete in compression, no tension, compression
    # steel included) replaces the superposition above. c_cr / Icr stay the pure-bending cracked section
    # (Ieff). Prestressed sections keep the superposition (crack control there is normally governed by the
    # 5.9.2.3 stress limits).
    svc = service_state(I, Ms, Ps) if s_As > 0 else None
    if svc is not None:
        fy_l = I["fy_long"]
        fss = max(min(svc["eps"](s_ds) * Es, fy_l), -fy_l)
        c_serv, curv = svc["c"], abs(svc["kappa"])
        fps_serv = 0
        eps_rb = fss / Es if Es > 0 else 0
        serv_breakdown = EqBreakdown("Service Flexure Stress (Cracked Section, Strain Compatibility)")
        serv_breakdown.add(f"Ms (service moment demand)", f"", M_serv, "kip-in")
        if Ps != 0:
            serv_breakdown.add(f"Ps (service axial, tension +) about the gross centroid",
                              f"N = Ps and M = Ms solved together (strain compatibility)", Ps, "kip")
        serv_breakdown.add(f"c (neutral axis under Ms + Ps): plane sections, concrete linear in compression, no tension",
                          f"fibre model shared with the moment-curvature engine; compression steel included",
                          c_serv if c_serv is not None else 0.0, "in")
        serv_breakdown.add(f"fss = Es·κ·(ds − c)",
                          f"service rebar stress, κ = {fmt_num(curv, 8)} 1/in", fss, "ksi")

    # ── Finalize crack-mode selection (AASHTO 5.6.7-1) ──
    fss_actual = max(fss, 0.0)  # negative fss = net compression in rebar
    if fss_actual * beta_s > 0:
        s_crack_actual = (700 * gamma_e) / (beta_s * fss_actual) - 2 * dc
    else:
        s_crack_actual = 0
    fss_used = crack_fss_used(crack_mode, fss_actual, I["fy_long"])
    s_crack = (700 * gamma_e) / (beta_s * fss_used) - 2 * dc if fss_used * beta_s > 0 else 0
    crack_f_t, crack_applies_v, pt_review = crack_applies(I, Ms, Ps, fr)
    # The original three modes report excess stress as a warning only.
    fss_over_limit = bool(crack_applies_v and s_As > 0 and fss_actual > 0.6 * I["fy_long"])
    crack_ok = (not crack_applies_v) or (s_As <= 0) or (
        s_crack > 0 and ck_s <= s_crack)

    if crack_mode == "strict" and fss_over_limit:
        crack_ok = False
    if pt_review:
        crack_ok = False

    # Full equation breakdown for the crack-control report
    breakdown_crack = EqBreakdown("Crack Control per AASHTO 5.6.7")
    breakdown_crack.add(
        f"dc = cover + d_bar/2 = {fmt_num(cover, 2)} + {fmt_num(ck_db, 3)}/2",
        "distance from extreme tension fiber to centroid of outermost bar",
        dc, "in")
    breakdown_crack.add(
        f"βs = 1 + dc/(0.7·(h - dc)) = 1 + {fmt_num(dc, 2)}/(0.7·({fmt_num(h, 2)} - {fmt_num(dc, 2)}))",
        "crack distribution factor (Eq. 5.6.7-2)",
        beta_s, "")
    breakdown_crack.add(
        f"fss,0.6fy = 0.6·fy = 0.6·{fmt_num(I['fy_long'], 1)}",
        "5.6.7 limit (fss not to exceed 0.60·fy)",
        fss_simp, "ksi")
    breakdown_crack.add(
        f"fss,actual = M·(ds - c_cr)/Icr·n + Ps·n/(transformed area)" if svc is None else
        f"fss,actual = Es·κ·(ds − c), strain compatibility under Ms + Ps",
        f"cracked-section service stress = {fmt_num(M_total_serv, 1)}·{fmt_num(s_ds - c_cr, 2)}/{fmt_num(Icr, 1)}·{fmt_num(n_mod, 2)}"
        if svc is None else f"c = {fmt_num(c_serv if c_serv is not None else 0.0, 2)} in, κ = {fmt_num(curv, 8)} 1/in",
        fss_actual, "ksi")
    if fss_simp * beta_s > 0:
        breakdown_crack.add(
            f"s(0.6fy) = 700·γe/(βs·0.6fy) - 2·dc = 700·{fmt_num(gamma_e, 2)}/({fmt_num(beta_s, 3)}·{fmt_num(fss_simp, 1)}) - 2·{fmt_num(dc, 2)}",
            "max bar spacing at fss = 0.6·fy (Eq. 5.6.7-1)",
            s_crack_capped, "in")
    if fss_actual * beta_s > 0:
        breakdown_crack.add(
            f"s_actual = 700·γe/(βs·fss,actual) - 2·dc = 700·{fmt_num(gamma_e, 2)}/({fmt_num(beta_s, 3)}·{fmt_num(fss_actual, 2)}) - 2·{fmt_num(dc, 2)}",
            "max bar spacing using actual fss (Eq. 5.6.7-1)",
            s_crack_actual, "in")
    breakdown_crack.add(
        f"crack_mode = '{crack_mode}': fss used = " + {
            "strict": "calculated fss (limit enforced)",
            "actual": "calculated fss", "capped": "min(calculated fss, 0.6·fy)",
            "simplified": "0.6·fy"}[crack_mode] + f" = {fmt_num(fss_used, 2)} ksi",
        f"governing s_crack = {fmt_num(s_crack, 2)} in",
        s_crack, "in")
    if fss_over_limit and crack_mode == "strict":
        add_crack_stress_failure(breakdown_crack, fss_actual, fss_simp)
    elif fss_over_limit:
        breakdown_crack.add(
            f"WARNING: fss = {fmt_num(fss_actual, 2)} ksi > 0.6·fy = {fmt_num(fss_simp, 2)} ksi",
            "5.6.7: fss not to exceed 0.60·fy - reported as a warning, status from the spacing check",
            fss_actual, "ksi")
    breakdown_crack.add(
        "f_t (gross section, service tension face, incl. Ps and prestress) vs 0.8·fr",
        f"0.8·fr = {fmt_num(0.8 * fr, 3)} ksi → {'5.6.7 applies' if crack_applies_v else '5.6.7 does not apply'}",
        crack_f_t, "ksi")
    breakdown_crack.add(
        f"s (layer closest to the tension face, {ck_n} bar{'s' if ck_n != 1 else ''}"
        + (f"; {ck_note}" if ck_note else "") + ")",
        f"s {'≤' if ck_s <= s_crack else '>'} s_crack = {fmt_num(s_crack, 2)} in",
        ck_s, "in")

    # Ig — gross moment of inertia (compute before Ieff)
    if is_rect:
        Ig = b * h ** 3 / 12
        yt_serv = h / 2
    else:
        A1, y1 = b * hf_top, hf_top / 2
        hw = h - hf_top - hf_bot
        A2, y2 = bw * hw, hf_top + hw / 2
        A3, y3 = b * hf_bot, hf_top + hw + hf_bot / 2
        At_g = A1 + A2 + A3
        yb_g = (A1 * y1 + A2 * y2 + A3 * y3) / At_g if At_g > 0 else h / 2
        Ig = (b * hf_top ** 3 / 12 + A1 * (yb_g - y1) ** 2
              + bw * hw ** 3 / 12 + A2 * (yb_g - y2) ** 2
              + b * hf_bot ** 3 / 12 + A3 * (yb_g - y3) ** 2)
        yt_serv = max(yb_g, h - yb_g)

    # Ieff — BDS-10 Table 5.6.3.5.2a-1 (Bischoff & Scanlon); Mcr = fr*Ig/yt, Eq. 5.6.3.5.2a-1
    Mcr_serv = fr * Ig / yt_serv if yt_serv > 0 else 0
    Ma = M_serv  # Applied moment, not the moment transferred to the cracked neutral axis.
    Ieff = ieff_table(Ma, Mcr_serv, Ig, Icr)
    Ieff, Ieff_basis, Ieff_srv3 = ieff_with_prestress(I, Ms, Ps, Ig, Ieff)

    # ── Phi factor details ──
    if code_edition == "CA":
        phi_cc = 0.75
        if section_class == "PP":
            phi_tc, phi_k = 1.0, 0.25
        elif section_class == "CIP_PT":
            phi_tc, phi_k = 0.95, 0.20
        else:
            phi_tc, phi_k = 0.9, 0.15
    else:
        phi_cc = 0.75
        if section_class in ("PP", "CIP_PT"):
            phi_tc, phi_k = 1.0, 0.25
        else:
            phi_tc, phi_k = 0.9, 0.15
    _pc_ovr, _pt_ovr = phi_flex_overrides(I)
    if _pc_ovr is not None or _pt_ovr is not None:
        phi_cc = phi_cc_of(I)
        phi_tc = phi_tc if _pt_ovr is None else _pt_ovr
        phi_k = phi_tc - phi_cc

    return {
        # Core results
        **depth_info,
        "c": c, "a": a, "beta1": beta1, "alpha1": alpha1, "dt": dt, "eps_t": eps_t,
        "sec_status": sec_status, "phi_f": phi_f, "fps_calc": fps_calc,
        "Mn": Mn, "Mr": Mr, "Mr_atPu": Mr_atPu,
        # Detailed breakdowns for reporting
        "breakdown_na": na_breakdown.to_dict(),
        "breakdown_mn": mn_breakdown.to_dict(),
        "breakdown_phi": phi_breakdown.to_dict(),
        "breakdown_serv": serv_breakdown.to_dict(),
        "dv": dv, "dv1": dv1, "dv2": dv2, "dv3": dv3, "de": de,
        "bv": bv, "tot_tens": tot_tens,
        # c/ds check (5.6.2.1-1)
        "c_ds_ratio": c_ds_ratio, "c_ds_limit": c_ds_limit, "c_ds_ok": c_ds_ok,
        "use_strain_compat": use_strain_compat,
        # Compression steel
        "comp_steel_yields": comp_steel_yields, "c_trial": c_trial, "d_s_comp": d_s_comp,
        "eps_comp": eps_comp, "fs_comp": fs_comp,
        # Strain limits
        "ecl": ecl, "etl": etl,
        # Sign convention
        "comp_face": comp_face, "ds": ds, "dp_cf": dp, "As": As, "As_comp": As_comp,
        "As_top": As_top, "As_bot": As_bot, "d_top": d_top, "d_bot": d_bot,
        "nBars_tens": nBars_tens, "nBars_comp": nBars_comp,
        "barN_tens": barN_tens, "barN_comp": barN_comp,
        "bar_d_tens": bar_d_tens, "bar_d_comp": bar_d_comp, "hf": hf,
        # P-M data
        "pm_data": pm_data, "pm_curve": pm_curve, "pm_eq": pm_eq,
        "pm_curve_sag": pm_curve_sag, "pm_curve_hog": pm_curve_hog,
        "pm_key_points": pm_key_points,
        # Min flexure
        "gamma1": gamma1, "gamma2": gamma2, "gamma3": gamma3, "fcpe": fcpe,
        "fr": fr, "Sc": Sc, "Mcr": Mcr, "Mcond": Mcond, "min_flex_ok": min_flex_ok,
        # Crack control
        "dc": dc, "beta_s": beta_s, "fss_simp": fss_simp, "s_crack": s_crack,
        "crack_mode": crack_mode, "fss_used": fss_used,
        "s_crack_capped": s_crack_capped, "s_crack_actual": s_crack_actual,
        "breakdown_crack": breakdown_crack.to_dict(),
        **({"pt_crack_review": True} if pt_review else {}),
        # Spacing
        "s_min_ck": s_min_ck, "s_max_ck": s_max_ck,
        "crack_s_bar": ck_s, "crack_n_bars": ck_n, "crack_s_note": ck_note,
        "crack_f_t": crack_f_t, "crack_f_lim": 0.8 * fr, "crack_applies": crack_applies_v, "crack_ok": crack_ok,
        "fss_over_limit": fss_over_limit,
        **strict_crack_dc(crack_mode, fss_actual if crack_applies_v and s_As > 0 else None,
                          fss_simp, ck_s, s_crack),
        # Cracked section
        "n_mod": n_mod, "nAs": nAs, "n_pt": n_pt, "nAps": nAps,
        "c_cr": c_cr, "Icr": Icr, "c_serv": c_serv,
        "M_serv": M_serv, "addlBM": addlBM, "fss": fss, "fps_serv": fps_serv,
        "eps_rb": eps_rb, "curv": curv, "Ieff": Ieff, "Ieff_basis": Ieff_basis, "Ieff_srv3": Ieff_srv3, "Ig": Ig,
        # Service sign (based on Ms, independent of Mu)
        "serv_comp_face": s_comp_face, "serv_ds": s_ds,
        "serv_d_s_comp": s_d_s_comp, "serv_As_comp": s_As_comp,
        "serv_dp": s_dp, "serv_As": s_As,
        # Phi details
        "phi_cc": phi_cc, "phi_tc": phi_tc, "phi_k": phi_k,
        # Section props
        "Aps": Aps, "Aps_tens": Aps_tens, "pt_in_compression": pt_in_compression,
    }


# ─── PT Service-Stage Concrete Fiber Stress Check (AASHTO LRFD 10th Ed.) ──
# Coefficients verified from AASHTO LRFD Bridge Design Specifications, 10th Ed.
# (2024), Section 5.9.2.3 (Tables 5.9.2.3.1b-1, 5.9.2.3.2a-1, 5.9.2.3.2b-1).

_PT_LIMITS_DEFAULTS = {
    # Temporary (transfer, before time-dependent losses) — §5.9.2.3.1
    "kc_xfr_gen":     0.65,    # compression × f'ci, general (5.9.2.3.1a)
    "kc_xfr_peak":    0.70,    # compression × f'ci, peak (lateral bending/handling)
    "kt_xfr_bonded":  0.24,    # tension × λ√f'ci with bonded reinforcement (Table 5.9.2.3.1b-1 row 1)
    "kt_xfr_plain":   0.0948,  # tension × λ√f'ci all other areas (Table 5.9.2.3.1b-1 row 2)
    # Service Limit State — §5.9.2.3.2
    "kc_srv1_sust":   0.45,    # compression × f'c, DL + PT (Table 5.9.2.3.2a-1 row 1)
    "kc_srv1_full":   0.60,    # compression × φw·f'c, DL + LL + PT (Table 5.9.2.3.2a-1 row 2)
    "kt_srv3_mod":    0.19,    # tension × λ√f'c, moderate corrosion bonded (Table 5.9.2.3.2b-1 row 1)
    "kt_srv3_sev":    0.0948,  # tension × λ√f'c, severe corrosion bonded (Table 5.9.2.3.2b-1 row 2)
}

# Tensile stress caps per AASHTO tables (part of the formula, not a separate gate)
_PT_TENS_CAPS = {
    "kt_xfr_plain":  0.2,  # Table 5.9.2.3.1b-1 row 2
    "kt_srv3_mod":   0.6,  # Table 5.9.2.3.2b-1 row 1
    "kt_srv3_sev":   0.3,  # Table 5.9.2.3.2b-1 row 2
}

_PT_FLAGS_DEFAULTS = {
    # Tendon bonding is structural metadata; the Service III dropdown
    # carries the actual tension-limit selection (set to "none" for unbonded).
    "bonded":          True,
    # Case selectors map directly to AASHTO LRFD 10th Ed. table rows.
    "temp_comp_case":  "general",   # "general" → 0.65·f'ci; "peak" → 0.70·f'ci
    "temp_tens_case":  "bonded",    # "bonded" → 0.24·λ·√f'ci; "plain" → 0.0948·λ·√f'ci ≤ 0.2
    "srv3_tens_case":  "moderate",  # "moderate" → 0.19·λ·√f'c ≤ 0.6; "severe" → 0.0948·λ·√f'c ≤ 0.3; "none" → 0
    "phi_w":           1.0,         # web/flange slenderness reduction per §5.6.4.7
}

# Map of legacy v1 pt_limits keys -> v2 keys (silent migration).
_PT_LIMITS_LEGACY_MAP = {
    "kc_xfr":  "kc_xfr_gen",
    "kt_xfr":  "kt_xfr_plain",
    "kc_srv1": "kc_srv1_full",
    "kc_sust": "kc_srv1_sust",
    "kt_srv3": "kt_srv3_mod",
}


def _resolve_pt_lims_and_flags(I):
    """Merge defaults with user-supplied pt_limits + pt_flags, migrating legacy keys.

    Coefficient overrides (`pt_limits`) are still accepted programmatically
    (e.g. for tests), but the UI no longer exposes individual coefficient inputs;
    the UI sends case-selector flags instead and the engine picks coefficients
    from the (verified-AASHTO) defaults.
    """
    lim = dict(_PT_LIMITS_DEFAULTS)
    flg = dict(_PT_FLAGS_DEFAULTS)
    # Legacy pt_limits keys (v1) → v2 keys
    pt_lim_in = I.get("pt_limits") or {}
    for old_key, new_key in _PT_LIMITS_LEGACY_MAP.items():
        if old_key in pt_lim_in and pt_lim_in[old_key] is not None:
            lim[new_key] = pt_lim_in[old_key]
    for k, v in pt_lim_in.items():
        if k in lim and v is not None:
            lim[k] = v
    # Flags: first migrate legacy flag names, then apply v2 case selectors
    pt_flg_in = I.get("pt_flags") or {}
    # Legacy flag migration (v2-pre-case-selector): allow_peak_xfr / temp_bonded_reinf / corrosion
    if "allow_peak_xfr" in pt_flg_in and pt_flg_in["allow_peak_xfr"] is not None:
        flg["temp_comp_case"] = "peak" if pt_flg_in["allow_peak_xfr"] else "general"
    if "temp_bonded_reinf" in pt_flg_in and pt_flg_in["temp_bonded_reinf"] is not None:
        flg["temp_tens_case"] = "bonded" if pt_flg_in["temp_bonded_reinf"] else "plain"
    if "corrosion" in pt_flg_in and pt_flg_in["corrosion"] is not None:
        if not pt_flg_in.get("bonded", flg["bonded"]):
            flg["srv3_tens_case"] = "none"
        elif pt_flg_in["corrosion"] == "severe":
            flg["srv3_tens_case"] = "severe"
        else:
            flg["srv3_tens_case"] = "moderate"
    # v2 (case-selector) flags
    for k, v in pt_flg_in.items():
        if k in flg and v is not None:
            flg[k] = v
    return lim, flg


def _pt_fiber_stress(P, M_kipin, Ag, Ig, e_cgs, yt, yb, Ps_kip=0.0):
    """Compute top/bottom concrete fiber stress on a GROSS section.

    Sign convention:
      P > 0 (magnitude of prestress force, always compressive on section).
      Ps_kip: external axial demand, positive = tension, negative = compression.
      e_cgs > 0 when CGS is BELOW the section centroid.
      M > 0 = sagging (top fiber in compression from M alone).
      yt, yb: distances from section centroid to top / bottom fiber (both > 0).
      Returned f_top, f_bot: compression NEGATIVE, tension POSITIVE.
    """
    if Ag <= 0 or Ig <= 0:
        return 0.0, 0.0
    axial = -P / Ag + Ps_kip / Ag   # prestress is compressive; Ps signed (tension+)
    f_top = axial + (P * e_cgs * yt / Ig) - (M_kipin * yt / Ig)
    f_bot = axial - (P * e_cgs * yb / Ig) + (M_kipin * yb / Ig)
    return f_top, f_bot


# Load-case → (display label, AASHTO reference for table heading) map.
_PT_LOAD_CASE_META = {
    "temporary":       ("Temporary (transfer, before losses)",          "AASHTO 5.9.2.3.1"),
    "service_I_sust":  ("Service I Compression - Permanent (DL + PT)",  "Table 5.9.2.3.2a-1, row 1"),
    "service_I_full":  ("Service I Compression - Full (DL + LL + PT)",  "Table 5.9.2.3.2a-1, row 2"),
    "service_III":     ("Service III (DL + 0.8·LL + PT)",               "Table 5.9.2.3.2b-1"),
}


def _pt_row_service_check(I, load_case, P_xfr_kip, P_serv_kip, M_kipin, dp_row,
                          Ps_kip=0.0, fpi_used=0.0, fpe_used=0.0, Aps_used=0.0):
    """AASHTO 5.9.2.3 per-row PT service-stress check for a single load case.

    Uses GROSS section properties. Returns a dict with f_top, f_bot, applicable
    limits (None when the case doesn't check that side), ratios, status, and a
    full EqBreakdown for the report. Ps_kip is the row's external axial demand
    (positive = tension); fpi/fpe/Aps are echoed back through the breakdown so
    the report can show the P = fp · Aps derivation explicitly.
    """
    lim, flg = _resolve_pt_lims_and_flags(I)
    Ag = I.get("Ag", 0.0)
    Ig = I.get("Ig", 0.0)
    h = I.get("h", 0.0)
    yb_c = I.get("yb_centroid", h / 2.0)
    yt = yb_c
    yb = h - yb_c
    e_cgs = (dp_row - yb_c) if dp_row else 0.0
    fc = I.get("fc", 0.0)
    fci = I.get("fci", fc)
    lam = I.get("lam", 1.0)

    label, ref = _PT_LOAD_CASE_META.get(load_case, _PT_LOAD_CASE_META["service_I_full"])

    # Resolve which P and which limits apply for this load case
    sigma_c_lim = None
    sigma_t_lim = None
    not_allowed = False
    c_eq_str = ""
    t_eq_str = ""
    c_cite = ""
    t_cite = ""

    if load_case == "temporary":
        P = P_xfr_kip
        # Compression: 0.65 (general) or 0.70 (peak) × f'ci  [§5.9.2.3.1a]
        if flg["temp_comp_case"] == "peak":
            kc = lim["kc_xfr_peak"]
            c_cite = "AASHTO 5.9.2.3.1a (peak)"
        else:
            kc = lim["kc_xfr_gen"]
            c_cite = "AASHTO 5.9.2.3.1a (general)"
        sigma_c_lim = -kc * fci
        c_eq_str = f"-{fmt_num(kc, 3)}·f'ci = -{fmt_num(kc, 3)}·{fmt_num(fci, 2)}"
        # Tension: 0.24·λ·√f'ci (bonded reinf) OR 0.0948·λ·√f'ci ≤ 0.2 ksi (other areas)
        if flg["temp_tens_case"] == "plain":
            kt = lim["kt_xfr_plain"]
            cap = _PT_TENS_CAPS["kt_xfr_plain"]
            raw = kt * lam * math.sqrt(max(fci, 0.0))
            sigma_t_lim = min(raw, cap)
            t_eq_str = f"min({fmt_num(kt, 4)}·λ·√f'ci, {cap}) = min({fmt_num(raw, 4)}, {cap})"
            t_cite = "Table 5.9.2.3.1b-1, other areas (cap 0.2 ksi)"
        else:
            kt = lim["kt_xfr_bonded"]
            raw = kt * lam * math.sqrt(max(fci, 0.0))
            sigma_t_lim = raw
            t_eq_str = f"{fmt_num(kt, 4)}·λ·√f'ci = {fmt_num(kt, 4)}·{fmt_num(lam, 2)}·√{fmt_num(fci, 2)}"
            t_cite = "Table 5.9.2.3.1b-1, bonded reinforcement"
    elif load_case == "service_I_sust":
        P = P_serv_kip
        kc = lim["kc_srv1_sust"]
        sigma_c_lim = -kc * fc
        c_eq_str = f"-{fmt_num(kc, 3)}·f'c = -{fmt_num(kc, 3)}·{fmt_num(fc, 2)}"
        c_cite = "Table 5.9.2.3.2a-1, row 1"
    elif load_case == "service_I_full":
        P = P_serv_kip
        kc = lim["kc_srv1_full"]
        phi_w = flg["phi_w"]
        sigma_c_lim = -kc * phi_w * fc
        c_eq_str = f"-{fmt_num(kc, 3)}·φw·f'c = -{fmt_num(kc, 3)}·{fmt_num(phi_w, 2)}·{fmt_num(fc, 2)}"
        c_cite = "Table 5.9.2.3.2a-1, row 2"
    elif load_case == "service_III":
        P = P_serv_kip
        case3 = flg["srv3_tens_case"]
        if case3 == "none":
            sigma_t_lim = 0.0
            not_allowed = True
            t_eq_str = "No tension allowed"
            t_cite = "Table 5.9.2.3.2b-1, unbonded tendons (no tension)"
        elif case3 == "severe":
            kt = lim["kt_srv3_sev"]
            cap = _PT_TENS_CAPS["kt_srv3_sev"]
            raw = kt * lam * math.sqrt(max(fc, 0.0))
            sigma_t_lim = min(raw, cap)
            t_eq_str = f"min({fmt_num(kt, 4)}·λ·√f'c, {cap}) = min({fmt_num(raw, 4)}, {cap})"
            t_cite = "Table 5.9.2.3.2b-1, severe corrosion"
        else:
            kt = lim["kt_srv3_mod"]
            cap = _PT_TENS_CAPS["kt_srv3_mod"]
            raw = kt * lam * math.sqrt(max(fc, 0.0))
            sigma_t_lim = min(raw, cap)
            t_eq_str = f"min({fmt_num(kt, 4)}·λ·√f'c, {cap}) = min({fmt_num(raw, 4)}, {cap})"
            t_cite = "Table 5.9.2.3.2b-1, moderate corrosion"
    else:
        # Unknown load case — treat as Service I full (graceful fallback)
        return _pt_row_service_check(I, "service_I_full", P_xfr_kip, P_serv_kip,
                                     M_kipin, dp_row, Ps_kip=Ps_kip,
                                     fpi_used=fpi_used, fpe_used=fpe_used,
                                     Aps_used=Aps_used)

    f_top, f_bot = _pt_fiber_stress(P, M_kipin, Ag, Ig, e_cgs, yt, yb, Ps_kip=Ps_kip)

    # Ratios — only populate the side that this load case checks
    def _ratio_c(f):
        if sigma_c_lim is None or sigma_c_lim == 0 or f >= 0:
            return None
        return f / sigma_c_lim  # both negative → positive ratio
    def _ratio_t(f):
        if sigma_t_lim is None or f <= 0:
            return None
        if sigma_t_lim == 0:
            return float("inf") if f > 0 else 0.0
        return f / sigma_t_lim

    rtc = _ratio_c(f_top)
    rtt = _ratio_t(f_top)
    rbc = _ratio_c(f_bot)
    rbt = _ratio_t(f_bot)

    def _ok(rc, rt):
        return ((rc is None) or rc <= 1.0) and ((rt is None) or rt <= 1.0)
    pass_top = _ok(rtc, rtt)
    pass_bot = _ok(rbc, rbt)
    if not_allowed and (f_top > 0 or f_bot > 0):
        status = "NOT_ALLOWED"
    else:
        status = "OK" if (pass_top and pass_bot) else "NG"

    # ─── Full equation breakdown for the report ───
    # Pick which prestress stress (fpi at transfer vs fpe at service) drove P
    fp_used = fpi_used if load_case == "temporary" else fpe_used
    fp_label = "f_pi (initial, post-ES, before time-dep. losses)" if load_case == "temporary" else "f_pe (effective, after all losses)"

    bd = EqBreakdown(f"{label} — {ref}")
    # 1) Section properties (gross) — with symbol definitions
    bd.add("A_g — gross section area", "input", Ag, "in²")
    bd.add("I_g — gross moment of inertia about the section centroidal axis",
           "input", Ig, "in⁴")
    bd.add("y_b,centroid — distance from top of section down to centroid",
           "input", yb_c, "in")
    bd.add("y_t — distance from centroid up to TOP fiber",
           f"= y_b,centroid = {fmt_num(yb_c, 2)}", yt, "in")
    bd.add("y_b — distance from centroid down to BOT fiber",
           f"= h − y_b,centroid = {fmt_num(I.get('h', 0.0), 2)} − {fmt_num(yb_c, 2)}",
           yb, "in")
    # 2) Tendon geometry / prestress force build-up
    bd.add("A_ps — total area of prestressing strand", "input", Aps_used, "in²")
    bd.add("d_p — PT centroid measured DOWN from the top of section "
           "(per-row, interpolated from PT profile at the row's x, or manual override)",
           "input", dp_row, "in")
    bd.add("e_cgs — eccentricity of PT centroid from section centroid (positive when CGS BELOW centroid)",
           f"= d_p − y_b,centroid = {fmt_num(dp_row, 2)} − {fmt_num(yb_c, 2)}",
           e_cgs, "in")
    bd.add(fp_label, "input", fp_used, "ksi")
    bd.add("P — prestress force on the section (magnitude, always compressive)",
           f"= {('f_pi' if load_case == 'temporary' else 'f_pe')} · A_ps = {fmt_num(fp_used, 2)} · {fmt_num(Aps_used, 4)}",
           P, "kip")
    # 3) Demands at this load case
    bd.add("P_s — external axial demand at this row (positive = tension, negative = compression)",
           "input from demand row", Ps_kip, "kip")
    bd.add(f"M — applied moment for this load case ({label})",
           "input from demand row", M_kipin, "kip·in")
    # 4) Fiber-stress equation with full numerical substitution (incl. Ps)
    bd.add(
        "f_top = −P/A_g + P_s/A_g + P·e_cgs·y_t/I_g − M·y_t/I_g",
        f"= −{fmt_num(P, 1)}/{fmt_num(Ag, 1)} + {fmt_num(Ps_kip, 1)}/{fmt_num(Ag, 1)} + {fmt_num(P, 1)}·{fmt_num(e_cgs, 3)}·{fmt_num(yt, 2)}/{fmt_num(Ig, 1)} − {fmt_num(M_kipin, 1)}·{fmt_num(yt, 2)}/{fmt_num(Ig, 1)}",
        f_top, "ksi",
    )
    bd.add(
        "f_bot = −P/A_g + P_s/A_g − P·e_cgs·y_b/I_g + M·y_b/I_g",
        f"= −{fmt_num(P, 1)}/{fmt_num(Ag, 1)} + {fmt_num(Ps_kip, 1)}/{fmt_num(Ag, 1)} − {fmt_num(P, 1)}·{fmt_num(e_cgs, 3)}·{fmt_num(yb, 2)}/{fmt_num(Ig, 1)} + {fmt_num(M_kipin, 1)}·{fmt_num(yb, 2)}/{fmt_num(Ig, 1)}",
        f_bot, "ksi",
    )
    # 5) AASHTO stress limits applicable to this load case
    if sigma_c_lim is not None:
        bd.add(f"σ_c,lim = {c_eq_str}", f"compression limit ({c_cite})", sigma_c_lim, "ksi")
    if sigma_t_lim is not None:
        bd.add(f"σ_t,lim = {t_eq_str}", f"tension limit ({t_cite})", sigma_t_lim, "ksi")

    return {
        "load_case": load_case,
        "label": label,
        "ref": ref,
        "P_used": P,
        "M_used": M_kipin,
        "Ps_used": Ps_kip,
        "fp_used": fp_used,        # fpi at transfer, fpe at service stages
        "fpi_used": fpi_used,
        "fpe_used": fpe_used,
        "Aps_used": Aps_used,
        "dp_row": dp_row,
        "e_cgs": e_cgs,
        "Ag": Ag, "Ig": Ig, "yt": yt, "yb": yb, "yb_centroid": yb_c,
        "f_top": f_top, "f_bot": f_bot,
        "sigma_c_lim": sigma_c_lim, "sigma_t_lim": sigma_t_lim,
        "ratio_c_top": rtc, "ratio_t_top": rtt,
        "ratio_c_bot": rbc, "ratio_t_bot": rbt,
        "pass_top": pass_top, "pass_bot": pass_bot,
        "status": status,
        "limit_citations": [c for c in (c_cite, t_cite) if c],
        "breakdown": bd.to_dict(),
    }


# ─── Torsion Threshold (evaluated before shear) ────────────────────

def compute_torsion_threshold(I, Tu):
    """Check if torsion must be considered per AASHTO 5.7.2.1-3.
    Also computes torsion geometry (Ao, ph, be) needed for Veff in shear."""
    fc, fy_trans, lam, phi_v = I["fc"], I["fy_trans"], I["lam"], I["phi_v"]
    is_rect, b, h, bw, cover = I["isRect"], I["b"], I["h"], I["bw"], I["cover"]
    hf_top, hf_bot = I["hf_top"], I["hf_bot"]
    shBar_d = I["shBar_d"]

    if is_rect:
        pc = 2 * b + 2 * h
        Acp = b * h
    else:
        hw = h - hf_top - hf_bot
        Acp = b * hf_top + bw * hw + b * hf_bot
        pc = (b + hf_top + (b - bw) / 2 + hw + (b - bw) / 2 + hf_bot
              + b + hf_bot + (b - bw) / 2 + hw + (b - bw) / 2 + hf_top)

    # Tcr (cracking torque) uses FULL cross-section Acp/pc (engineering judgment
    # for I-sections — see audit 2026-05-14, decision D17). Ao for the
    # post-cracking Tn calculation uses a WEB-ONLY sub-section for I-shapes.
    if is_rect:
        be = Acp / pc if pc > 0 else 0
        Ao = (b - be) * (h - be)
        ph = (b - 2 * cover - shBar_d) * 2 + (h - 2 * cover - shBar_d) * 2
    else:
        # I-section: treat the web (bw × h) as its own rectangular sub-section for Ao
        Acp_web = bw * h
        pc_web = 2 * (bw + h)
        be = Acp_web / pc_web if pc_web > 0 else 0  # be from web sub-section, used in Ao
        Ao = (bw - be) * (h - be)
        ph = (bw - 2 * cover - shBar_d) * 2 + (h - 2 * cover - shBar_d) * 2
    if I.get("isCirc"):
        g = I["circ_tors"]  # set by circ_engine.derive_circular
        Acp, pc, be, Ao, ph = g["Acp"], g["pc"], g["be"], g["Ao"], g["ph"]

    K = 1
    Tcr = 0.126 * K * lam * math.sqrt(fc) * Acp * Acp / pc if pc > 0 and fc > 0 else 0
    thresh = 0.25 * phi_v * Tcr
    consider = abs(Tu) > thresh

    return {"Tcr": Tcr, "thresh": thresh, "consider": consider,
            "Acp": Acp, "pc": pc, "Ao": Ao, "ph": ph, "be": be}


# ─── Shear ──────────────────────────────────────────────────────────

def _torsion_yield(fy, Es):
    # BDS-10 5.7.2.7: the higher shear-only allowance excludes concurrent torsion.
    return min(fy, 75.0, 0.0035 * Es) if fy > 60 else fy


def do_shear(I, flex, Pu, Mu, Vu, Tu, Vp, tors_info=None):
    """Compute shear capacity (3 methods). Returns dict of all results.
    tors_info: dict from compute_torsion_threshold with consider, Ao, ph."""
    fc, fy_long, Es, Ept = I["fc"], I["fy_long"], I["Es"], I["Ept"]
    fy_trans = I["fy_trans"]
    if Tu:
        fy_trans = _torsion_yield(fy_trans, Es)
    fpu, ecl, ag, lam = I["fpu"], I["ecl"], I["ag"], I["lam"]
    phi_v = I["phi_v"]
    is_rect, b, h, bw = I["isRect"], I["b"], I["h"], I["bw"]
    hf_top, hf_bot = I["hf_top"], I["hf_bot"]
    # Get tension/compression steel from flexure result (sign-adjusted)
    As = flex["As"]
    ds = flex["ds"]
    Aps = I["Aps"]
    Aps_tens = flex.get("Aps_tens", Aps)  # tension-side PT only
    dp = I["dp"]
    # For negative moment, dp is from comp face — already adjusted in do_flexure
    # But do_shear is called after do_flexure, and dp in I is still the original
    # We need dp as used in flexure (from the compression face)
    if Mu < 0 and dp > 0:
        dp = h - dp
    duct_dia = I["ductDia"]
    Av, s_shear = I["Av"], I["s_shear"]
    beta1, alpha1, k_pt = I["beta1"], I["alpha1"], I["k_pt"]
    fps_calc, phi_f = flex["fps_calc"], flex["phi_f"]
    dv, bv = flex["dv"], flex["bv"]
    Ec = I["Ec"]

    fpo = 0.7 * fpu
    fo = I.get("factor_overrides", {})
    if "lambda_duct_f" in fo:
        lambda_duct = fo["lambda_duct_f"]
    else:
        lambda_duct = 1.0
        if duct_dia > 0 and bv > 0:
            lambda_duct = max(1 - 2 * (duct_dia / bv) ** 2, 0.5)

    # Torsion info for Veff (5.7.3.4.2-5)
    torsion_consider = tors_info["consider"] if tors_info else False
    tors_Ao = tors_info["Ao"] if tors_info else 0
    tors_ph = tors_info["ph"] if tors_info else 0

    # Veff per 5.7.3.4.2-5 (solid sections)
    # When torsion must be considered, replace Vu with Veff in strain calcs
    if torsion_consider and tors_Ao > 0:
        tors_shear_comp = 0.9 * tors_ph * abs(Tu) / (2 * tors_Ao)
        Veff = math.sqrt(Vu ** 2 + tors_shear_comp ** 2)
    else:
        tors_shear_comp = 0
        Veff = abs(Vu)

    # V_strain: the shear used in strain equations (Veff when torsion considered, else Vu)
    V_strain = Veff

    Mu_c = max(abs(Mu), abs(V_strain - Vp) * dv)

    # Gross stress check
    hw = h - hf_top - hf_bot if not is_rect else 0
    Ag = b * h if is_rect else b * hf_top + bw * hw + b * hf_bot
    if is_rect:
        Ig = b * h ** 3 / 12
        ybar = h / 2
    else:
        A1, y1 = b * hf_top, hf_top / 2
        A2, y2 = bw * hw, hf_top + hw / 2
        A3, y3 = b * hf_bot, hf_top + hw + hf_bot / 2
        ybar = (A1 * y1 + A2 * y2 + A3 * y3) / Ag if Ag > 0 else h / 2
        Ig = (b * hf_top ** 3 / 12 + A1 * (ybar - y1) ** 2
              + bw * hw ** 3 / 12 + A2 * (ybar - y2) ** 2
              + b * hf_bot ** 3 / 12 + A3 * (ybar - y3) ** 2)
    if I.get("isCirc"):
        Ag, Ig, ybar = I["Ag"], I["Ig"], I["yb_centroid"]
    # Positive Mu: top in compression, bottom in tension
    # stress = P/A ± M*y/I  (sign convention: +Mu causes compression at top)
    yt = ybar         # distance from centroid to top fiber
    yb = h - ybar     # distance from centroid to bottom fiber
    stress_top = Pu / Ag - Mu * yt / Ig if Ag > 0 and Ig > 0 else 0
    stress_bot = Pu / Ag + Mu * yb / Ig if Ag > 0 and Ig > 0 else 0
    flex_compr = min(stress_top, stress_bot)
    # AASHTO 5.4.2.6: fr = 0.24·λ·√fc' (λ from 5.4.2.8)
    fr = 0.24 * lam * math.sqrt(fc) if fc > 0 else 0
    dbl_eps = flex_compr > fr

    # Strain eps_s (5.7.3.4.2-4) — uses Veff when torsion considered
    denom = Es * As + Ept * Aps_tens
    # Act = area of concrete on tension side (half-depth from flexural tension face)
    if is_rect:
        Act_gp = b * h / 2
    elif Mu >= 0:
        Act_gp = b * hf_bot + bw * max(h / 2 - hf_bot, 0)
    else:
        Act_gp = b * hf_top + bw * max(h / 2 - hf_top, 0)
    if I.get("isCirc"):
        Act_gp = I["Ag"] / 2
    Ec_gp = Ec if Ec > 0 else _ec_aashto(fc, I.get("K1", 1.0), I.get("wc", 0.145))

    # Min Av (needed before eps_s for denominator factor)
    # When no stirrups are provided (Av=0 or s_shear=0), has_min_av is always False
    if Av <= 0 or s_shear <= 0:
        Av_min = 0
        has_min_av = False
    else:
        # AASHTO 5.7.2.5-1: Av_min = 0.0316·λ·√fc'·bv·s/fy
        Av_min = 0.0316 * lam * math.sqrt(fc) * bv * s_shear / fy_trans if fy_trans > 0 and fc > 0 else 0
        has_min_av = Av >= Av_min

    # Strain eps_s — AASHTO LRFD 10th Ed Eq. 5.7.3.4.2-4, one equation for sections
    # with and without min Av; denominator (EsAs + EpAps). The factor 2 belongs to
    # Appendix B5 Eq. B5.2-3 only (F1, verified 2026-09-29 against §5.7.3.4.2 text).
    eps_denom = denom
    eps_s = ((Mu_c / dv + 0.5 * Pu + abs(V_strain - Vp) - Aps_tens * fpo) / eps_denom) if eps_denom > 0 else 0.006
    if dbl_eps:
        eps_s *= 2
    eps_s_neg_recalc = False
    if eps_s < 0:
        # §5.7.3.4.2: εs < 0 → recalculate with denominator (EsAs + EpAps + EcAct), ≥ −0.40e-3
        denom_neg = Es * As + Ept * Aps_tens + Ec_gp * Act_gp
        eps_s = ((Mu_c / dv + 0.5 * Pu + abs(V_strain - Vp) - Aps_tens * fpo) / denom_neg) if denom_neg > 0 else 0
        eps_s = max(eps_s, -0.0004)
        eps_s_neg_recalc = True
    eps_s = min(eps_s, 0.006)

    sx = dv
    sxe = min(max(sx * 1.38 / (ag + 0.63), 12), 80) if (ag + 0.63) > 0 else 12

    # METHOD 1: Simplified
    th1, bt1 = 45, 2
    Vc1 = 0.0316 * bt1 * lam * math.sqrt(fc) * bv * dv if fc > 0 else 0
    Vs1 = Av * fy_trans * dv * lambda_duct / math.tan(math.radians(th1)) / s_shear if s_shear > 0 else 0
    Vnmax = 0.25 * fc * bv * dv + Vp
    Vn1_uncapped = Vc1 + Vs1 + Vp
    Vn1_capped = Vn1_uncapped > Vnmax
    Vn1 = min(Vn1_uncapped, Vnmax)
    Vr1 = phi_v * Vn1

    # METHOD 2: General Procedure
    bt2a = 4.8 / (1 + 750 * eps_s) if (1 + 750 * eps_s) != 0 else 4.8
    bt2b = bt2a * 51 / (39 + sxe) if (39 + sxe) != 0 else bt2a
    bt2 = bt2a if has_min_av else bt2b
    th2 = 29 + 3500 * eps_s
    Vc2 = 0.0316 * bt2 * lam * math.sqrt(fc) * bv * dv if fc > 0 else 0
    Vs2 = Av * fy_trans * dv * lambda_duct / math.tan(math.radians(th2)) / s_shear if s_shear > 0 and th2 > 0 else 0
    Vn2_uncapped = Vc2 + Vs2 + Vp
    Vn2_capped = Vn2_uncapped > Vnmax
    Vn2 = min(Vn2_uncapped, Vnmax)
    Vr2 = phi_v * Vn2

    # METHOD 3: Appendix B5 Iterative
    vu_b5 = abs(abs(Vu) - phi_v * Vp) / (phi_v * bv * dv) if (phi_v * bv * dv) != 0 else 0
    vufc = vu_b5 / fc if fc > 0 else 0
    # Act for B5: area on tension side (same logic as Act_gp)
    if is_rect:
        Act = b * h / 2
    elif Mu >= 0:
        Act = b * hf_bot + bw * max(h / 2 - hf_bot, 0)
    else:
        Act = b * hf_top + bw * max(h / 2 - hf_top, 0)
    if I.get("isCirc"):
        Act = I["Ag"] / 2
    b5_max_ex = 0.001 if has_min_av else 0.002
    th3, bt3, ex_b5, n_iter, b5_valid = 30, 2, 0, 0, True
    b5_invalid_reason = ""  # populated when b5_valid becomes False
    b5_table_note = ""  # B5-LB: values below the printed range use the first row/column
    # B5 intermediate values (saved from final iteration for reporting)
    b5_ex_num = 0
    b5_denom_used = 0
    b5_ex_neg_recalc = False
    b5_Vterm = 0
    b5_cot_th = 1

    for it in range(100):
        n_iter = it + 1
        thr = math.radians(th3)
        tan_val = math.tan(thr) if thr > 0 else 1
        cot_val = 1 / tan_val if tan_val != 0 else 1
        ex_num = Mu_c / dv + 0.5 * Pu + 0.5 * abs(V_strain - Vp) * cot_val - Aps_tens * fpo
        b5denom = 2 * denom if has_min_av else denom
        ex = ex_num / b5denom if b5denom > 0 else 0
        b5_ex_neg_recalc_iter = False
        denom_used = b5denom
        if ex < 0:
            Ec_val = Ec if Ec > 0 else _ec_aashto(fc, I.get("K1", 1.0), I.get("wc", 0.145))
            b5denom_neg = 2 * (Ec_val * Act + denom)
            ex = ex_num / b5denom_neg if b5denom_neg > 0 else 0
            b5_ex_neg_recalc_iter = True
            denom_used = b5denom_neg
        elif dbl_eps:
            # §B5.2: axial tension cracks the compression face → increase εx (doubled, M4)
            ex *= 2
        ex_b5 = ex
        b5_ex_num = ex_num
        b5_denom_used = denom_used
        b5_ex_neg_recalc = b5_ex_neg_recalc_iter
        b5_Vterm = 0.5 * abs(V_strain - Vp) * cot_val
        b5_cot_th = cot_val
        if ex > b5_max_ex:
            b5_valid = False
            b5_invalid_reason = f'εx = {ex:.5f} exceeds Method 3 strain limit ({b5_max_ex:.4f})'
            break
        tbl = lookup_b5(has_min_av, ex, vufc, sxe)
        if not tbl['valid']:
            b5_valid = False
            b5_invalid_reason = tbl['reason']
            break
        b5_table_note = tbl.get('note', '')
        th_new, bt_new = tbl["theta"], tbl["beta"]
        if abs(th_new - th3) < 0.01 and abs(bt_new - bt3) < 0.001:
            th3, bt3 = th_new, bt_new
            break
        th3, bt3 = th_new, bt_new

    Vc3, Vs3, Vn3, Vr3 = 0, 0, 0, 0
    Vn3_uncapped = 0
    Vn3_capped = False
    if b5_valid:
        Vc3 = 0.0316 * bt3 * lam * math.sqrt(fc) * bv * dv if fc > 0 else 0
        Vs3 = Av * fy_trans * dv * lambda_duct / math.tan(math.radians(th3)) / s_shear if s_shear > 0 and th3 > 0 else 0
        Vn3_uncapped = Vc3 + Vs3 + Vp
        Vn3_capped = Vn3_uncapped > Vnmax
        Vn3 = min(Vn3_uncapped, Vnmax)
        Vr3 = phi_v * Vn3

    # ─── Shear Breakdown Instrumentation ────

    # Method 1 Breakdown
    shear_breakdown_m1 = EqBreakdown("Shear Method 1 — AASHTO Simplified (θ=45°, β=2)")
    shear_breakdown_m1.add(
        f"Vc₁ = 0.0316·β₁·λ·√(fc')·bᵥ·dᵥ",
        f"Vc₁ = 0.0316·{fmt_num(bt1, 1)}·{fmt_num(lam, 2)}·√{fmt_num(fc, 0)}·{fmt_num(bv, 1)}·{fmt_num(dv, 1)}",
        Vc1, "kip"
    )
    shear_breakdown_m1.add(
        f"Vs₁ = Av·fy_trans·dᵥ·λ_duct·cot(45°) / s_shear",
        f"Vs₁ = {fmt_num(Av, 2)}·{fmt_num(fy_trans, 0)}·{fmt_num(dv, 1)}·{fmt_num(lambda_duct, 2)}·cot(45°) / {fmt_num(s_shear, 2)}",
        Vs1, "kip"
    )
    shear_breakdown_m1.add(
        f"Vn₁ = min(Vc₁ + Vs₁ + Vp, Vn_max)",
        f"Vn₁ = min({fmt_num(Vc1, 1)}+{fmt_num(Vs1, 1)}+{fmt_num(Vp, 1)}, {fmt_num(Vnmax, 1)})",
        Vn1, "kip"
    )
    shear_breakdown_m1.add(
        f"Vr₁ = φᵥ·Vn₁",
        f"Vr₁ = {fmt_num(phi_v, 2)}·{fmt_num(Vn1, 1)}",
        Vr1, "kip"
    )

    # Method 2 Breakdown
    shear_breakdown_m2 = EqBreakdown("Shear Method 2 — General Procedure with Variable θ & β")
    shear_breakdown_m2.add(
        f"β₂ = 4.8 / (1 + 750·εs)" + (f" (min Av applied)" if has_min_av else f" / [51/(39+sxe)]"),
        f"β₂ = 4.8 / (1 + 750·{fmt_num(eps_s, 5)}) = {fmt_num(bt2a, 3)}" + (f" → {fmt_num(bt2, 3)} (min Av)" if not has_min_av else ""),
        bt2, ""
    )
    shear_breakdown_m2.add(
        f"θ₂ = 29° + 3500·εs",
        f"θ₂ = 29 + 3500·{fmt_num(eps_s, 5)}",
        th2, "°"
    )
    shear_breakdown_m2.add(
        f"Vc₂ = 0.0316·β₂·λ·√(fc')·bᵥ·dᵥ",
        f"Vc₂ = 0.0316·{fmt_num(bt2, 2)}·{fmt_num(lam, 2)}·√{fmt_num(fc, 0)}·{fmt_num(bv, 1)}·{fmt_num(dv, 1)}",
        Vc2, "kip"
    )
    shear_breakdown_m2.add(
        f"Vs₂ = Av·fy_trans·dᵥ·λ_duct·cot(θ₂) / s_shear",
        f"Vs₂ = {fmt_num(Av, 2)}·{fmt_num(fy_trans, 0)}·{fmt_num(dv, 1)}·{fmt_num(lambda_duct, 2)}·cot({fmt_num(th2, 1)}°) / {fmt_num(s_shear, 2)}",
        Vs2, "kip"
    )
    shear_breakdown_m2.add(
        f"Vn₂ = min(Vc₂ + Vs₂ + Vp, Vn_max)",
        f"Vn₂ = min({fmt_num(Vc2, 1)}+{fmt_num(Vs2, 1)}+{fmt_num(Vp, 1)}, {fmt_num(Vnmax, 1)})",
        Vn2, "kip"
    )
    shear_breakdown_m2.add(
        f"Vr₂ = φᵥ·Vn₂",
        f"Vr₂ = {fmt_num(phi_v, 2)}·{fmt_num(Vn2, 1)}",
        Vr2, "kip"
    )

    # Method 3 (B5) Breakdown
    shear_breakdown_m3 = EqBreakdown("Shear Method 3 — Appendix B5 (Iterative Strain Limit)")
    if b5_valid:
        shear_breakdown_m3.add(
            f"εx (strain limit check): ex = (Mu·cot(θ) + 0.5·Pu + ...) / (2·denom)",
            f"εx_max = {fmt_num(b5_max_ex, 4)} vs εx_computed = {fmt_num(ex_b5, 4)}",
            ex_b5, ""
        )
        shear_breakdown_m3.add(
            f"B5 Table Convergence: θ, β from bilinear interpolation (νu/fc', εx)",
            f"Converged after n_iter={n_iter}: θ₃={fmt_num(th3, 1)}°, β₃={fmt_num(bt3, 2)}",
            n_iter, "iterations"
        )
        shear_breakdown_m3.add(
            f"Vc₃ = 0.0316·β₃·λ·√(fc')·bᵥ·dᵥ",
            f"Vc₃ = 0.0316·{fmt_num(bt3, 2)}·{fmt_num(lam, 2)}·√{fmt_num(fc, 0)}·{fmt_num(bv, 1)}·{fmt_num(dv, 1)}",
            Vc3, "kip"
        )
        shear_breakdown_m3.add(
            f"Vs₃ = Av·fy_trans·dᵥ·λ_duct·cot(θ₃) / s_shear",
            f"Vs₃ = {fmt_num(Av, 2)}·{fmt_num(fy_trans, 0)}·{fmt_num(dv, 1)}·{fmt_num(lambda_duct, 2)}·cot({fmt_num(th3, 1)}°) / {fmt_num(s_shear, 2)}",
            Vs3, "kip"
        )
        shear_breakdown_m3.add(
            f"Vn₃ = min(Vc₃ + Vs₃ + Vp, Vn_max)",
            f"Vn₃ = min({fmt_num(Vc3, 1)}+{fmt_num(Vs3, 1)}+{fmt_num(Vp, 1)}, {fmt_num(Vnmax, 1)})",
            Vn3, "kip"
        )
        shear_breakdown_m3.add(
            f"Vr₃ = φᵥ·Vn₃",
            f"Vr₃ = {fmt_num(phi_v, 2)}·{fmt_num(Vn3, 1)}",
            Vr3, "kip"
        )
    else:
        shear_breakdown_m3.add(
            f"Method 3 not applicable",
            f"{b5_invalid_reason or 'B5 convergence failed (table lookup or strain limit)'}",
            0, "kip"
        )

    # Shear reinf required? (5.7.2.3)
    sh_reqd = abs(Vu) > 0.5 * phi_v * (Vc2 + Vp)

    # Max spacing (5.7.2.6)
    vu = abs(abs(Vu) - phi_v * Vp) / (phi_v * bv * dv) if (phi_v * bv * dv) > 0 else 0
    s_max_sh = min(0.8 * dv, 24) if vu < 0.125 * fc else min(0.4 * dv, 12)

    # Longitudinal reinforcement (5.7.3.5-1 without torsion, 5.7.3.6.3-1 with torsion)
    fo = I.get("factor_overrides", {})
    phi_c = fo.get("phi_c_f", 0.75)
    ld_M = abs(Mu) / (dv * phi_f) if (dv * phi_f) > 0 else 0
    # phi for the Nu term is sign-dependent (D1, audit 2026-05-14):
    # compression Pu uses phi_c; tension Pu uses phi_f (strain-region flexure phi)
    phi_for_N = phi_c if Pu < 0 else phi_f
    ld_N = 0.5 * Pu / phi_for_N if phi_for_N > 0 else 0
    long_cap = As * fy_long + (Aps_tens * fps_calc if Aps_tens > 0 else 0)

    # --- Method 2 (General Procedure) - existing logic, kept as primary ---
    Vs_des = min(Vs2, abs(Vu) / phi_v) if phi_v > 0 else Vs2
    cott = 1 / math.tan(math.radians(th2)) if th2 > 0 else 0
    ld_V_shear = max(abs(Vu) / phi_v - Vp, 0) - 0.5 * Vs_des if phi_v > 0 else 0
    if torsion_consider and tors_Ao > 0:
        ld_T_tors = 0.45 * tors_ph * abs(Tu) / (2 * tors_Ao * phi_v) if phi_v > 0 else 0
        ld_VT = math.sqrt(max(ld_V_shear, 0) ** 2 + ld_T_tors ** 2)
    else:
        ld_T_tors = 0
        ld_VT = max(ld_V_shear, 0)
    ld_V = ld_V_shear  # keep for display
    long_dem = ld_M + ld_N + ld_VT * cott
    long_ok = long_cap >= long_dem

    # ─── Eq. 5.7.3.6.3-1 Breakdown (combined longitudinal demand & capacity) ───
    # Symbolic form + numeric substitution, rendered in the torsion report
    # via renderDetailedBreakdown(). Method 2 (general procedure) used for θ.
    long_breakdown = EqBreakdown("Combined Longitudinal Reinforcement (AASHTO 5.7.3.6.3-1)")
    long_breakdown.add(
        f"ld_M = |Mu| / (dv · φf)   [φf = {fmt_num(phi_f, 3)}, strain-region flexure]",
        f"ld_M = |{fmt_num(Mu, 1)}| / ({fmt_num(dv, 3)} · {fmt_num(phi_f, 3)})",
        ld_M, "kip"
    )
    # D2: show the actual phi used for Nu term — sign-dependent per D1
    phi_N_label = "φc (compression)" if Pu < 0 else "φf (tension)"
    long_breakdown.add(
        f"ld_N = 0.5 · Pu / φ_N   [φ_N = {fmt_num(phi_for_N, 3)}, {phi_N_label}]",
        f"ld_N = 0.5 · {fmt_num(Pu, 1)} / {fmt_num(phi_for_N, 3)}",
        ld_N, "kip"
    )
    long_breakdown.add(
        f"ld_V = max(|Vu|/φv − Vp − 0.5·Vs, 0)   [φv = {fmt_num(phi_v, 3)}]",
        f"ld_V = max(|{fmt_num(Vu, 1)}|/{fmt_num(phi_v, 2)} − {fmt_num(Vp, 1)} − 0.5·{fmt_num(Vs_des, 2)}, 0)",
        max(ld_V, 0), "kip"
    )
    if torsion_consider:
        long_breakdown.add(
            f"ld_T = 0.45 · ph · |Tu| / (2 · Ao · φv)   [φv = {fmt_num(phi_v, 3)}]",
            f"ld_T = 0.45 · {fmt_num(tors_ph, 2)} · |{fmt_num(Tu, 1)}| / (2 · {fmt_num(tors_Ao, 1)} · {fmt_num(phi_v, 2)})",
            ld_T_tors, "kip"
        )
        long_breakdown.add(
            "ld_VT = √(ld_V² + ld_T²)",
            f"ld_VT = √({fmt_num(max(ld_V, 0), 2)}² + {fmt_num(ld_T_tors, 2)}²)",
            ld_VT, "kip"
        )
    else:
        long_breakdown.add(
            "ld_VT = ld_V   (no torsion contribution)",
            f"ld_VT = {fmt_num(max(ld_V, 0), 2)}",
            ld_VT, "kip"
        )
    long_breakdown.add(
        "Demand = ld_M + ld_N + cot(θ) · ld_VT",
        f"Demand = {fmt_num(ld_M, 1)} + {fmt_num(ld_N, 1)} + cot({fmt_num(th2, 1)}°) · {fmt_num(ld_VT, 1)}",
        long_dem, "kip"
    )
    long_breakdown.add(
        "Capacity = As · fy + Aps · fps",
        f"Capacity = {fmt_num(As, 2)} · {fmt_num(fy_long, 1)} + {fmt_num(Aps_tens, 2)} · {fmt_num(fps_calc, 1)}",
        long_cap, "kip"
    )
    long_breakdown.add(
        "Check:  Capacity ≥ Demand",
        f"{fmt_num(long_cap, 1)} ≥ {fmt_num(long_dem, 1)}  →  {'PASS' if long_ok else 'FAIL'}",
        long_cap - long_dem, "kip"
    )

    # --- Method 1 (Simplified, θ=45°) ---
    Vs_des_1 = min(Vs1, abs(Vu) / phi_v) if phi_v > 0 else Vs1
    cott_1 = 1.0  # cot(45°) = 1.0
    ld_V_shear_1 = max(abs(Vu) / phi_v - Vp, 0) - 0.5 * Vs_des_1 if phi_v > 0 else 0
    if torsion_consider and tors_Ao > 0:
        ld_VT_1 = math.sqrt(max(ld_V_shear_1, 0) ** 2 + ld_T_tors ** 2)
    else:
        ld_VT_1 = max(ld_V_shear_1, 0)
    long_dem_1 = ld_M + ld_N + ld_VT_1 * cott_1
    long_ok_1 = long_cap >= long_dem_1

    # --- Method 3 (Appendix B5) ---
    if b5_valid and th3 > 0:
        Vs_des_3 = min(Vs3, abs(Vu) / phi_v) if phi_v > 0 else Vs3
        cott_3 = 1 / math.tan(math.radians(th3))
        ld_V_shear_3 = max(abs(Vu) / phi_v - Vp, 0) - 0.5 * Vs_des_3 if phi_v > 0 else 0
        if torsion_consider and tors_Ao > 0:
            ld_VT_3 = math.sqrt(max(ld_V_shear_3, 0) ** 2 + ld_T_tors ** 2)
        else:
            ld_VT_3 = max(ld_V_shear_3, 0)
        long_dem_3 = ld_M + ld_N + ld_VT_3 * cott_3
        long_ok_3 = long_cap >= long_dem_3
    else:
        Vs_des_3 = None
        cott_3 = None
        ld_VT_3 = None
        long_dem_3 = None
        long_ok_3 = None

    # Per AASHTO 5.7.2.3: transverse reinf required if Vu > 0.5φ(Vc+Vp)
    # OR where torsion must be considered (Tu > 0.25φTcr per 5.7.2.1-3)
    sh_reqd_shear = abs(Vu) > 0.5 * phi_v * (Vc2 + Vp)
    sh_reqd = sh_reqd_shear or torsion_consider

    # AASHTO 5.7.3.4.1 scope (M3): nonprestressed, no axial tension, and either at least
    # min Av (5.7.2.5) or overall depth < 16.0 in. (Footing case not modelled.) Info only.
    m1_na = []
    if Aps > 0:
        m1_na.append("prestressed section")
    if Pu > 0:
        m1_na.append("axial tension")
    if not has_min_av and h >= 16.0:
        m1_na.append("less than min Av and h ≥ 16 in.")
    m1_applicable = not m1_na

    return {
        # Common
        "m1_applicable": m1_applicable, "m1_na_reason": "; ".join(m1_na),
        "Mu_c": Mu_c, "dv": dv, "bv": bv, "Vnmax": Vnmax,
        "lambda_duct": lambda_duct, "fpo": fpo,
        "Veff": Veff, "tors_shear_comp": tors_shear_comp,
        # Strain
        "eps_s": eps_s, "eps_s_neg_recalc": eps_s_neg_recalc,
        "flex_compr": flex_compr, "fr": fr, "dbl_eps": dbl_eps,
        "sx": sx, "sxe": sxe, "denom": denom, "Aps_tens": Aps_tens,
        "Act_gp": Act_gp, "Ec_gp": Ec_gp,
        # Min Av
        "Av_min": Av_min, "has_min_av": has_min_av,
        # Method 1
        "th1": th1, "bt1": bt1, "Vc1": Vc1, "Vs1": Vs1, "Vn1": Vn1, "Vr1": Vr1,
        "Vn1_uncapped": Vn1_uncapped, "Vn1_capped": Vn1_capped,
        # Method 2
        "bt2a": bt2a, "bt2b": bt2b, "bt2": bt2, "th2": th2,
        "Vc2": Vc2, "Vs2": Vs2, "Vn2": Vn2, "Vr2": Vr2,
        "Vn2_uncapped": Vn2_uncapped, "Vn2_capped": Vn2_capped,
        # Method 3
        "th3": th3, "bt3": bt3, "ex_b5": ex_b5, "n_iter": n_iter, "b5_valid": b5_valid,
        "b5_invalid_reason": b5_invalid_reason,
        "b5_table_note": b5_table_note,
        "vu_b5": vu_b5, "vufc": vufc, "Act": Act, "b5_max_ex": b5_max_ex,
        "b5_ex_num": b5_ex_num, "b5_denom_used": b5_denom_used,
        "b5_ex_neg_recalc": b5_ex_neg_recalc, "b5_Vterm": b5_Vterm, "b5_cot_th": b5_cot_th,
        "Vc3": Vc3, "Vs3": Vs3, "Vn3": Vn3, "Vr3": Vr3,
        "Vn3_uncapped": Vn3_uncapped, "Vn3_capped": Vn3_capped,
        # Shear reinf checks
        "sh_reqd": sh_reqd,
        "sh_reqd1": abs(Vu) > 0.5 * phi_v * (Vc1 + Vp) or torsion_consider,
        "sh_reqd2": abs(Vu) > 0.5 * phi_v * (Vc2 + Vp) or torsion_consider,
        "sh_reqd3": (abs(Vu) > 0.5 * phi_v * (Vc3 + Vp) or torsion_consider) if b5_valid else False,
        "torsion_consider": torsion_consider,
        "vu": vu, "s_max_sh": s_max_sh,
        # Longitudinal (5.7.3.5-1 / 5.7.3.6.3-1)
        "phi_c": phi_c, "Vs_des": Vs_des, "th_des": th2, "cott": cott,
        "ld_M": ld_M, "ld_N": ld_N, "ld_V": ld_V, "ld_T_tors": ld_T_tors, "ld_VT": ld_VT,
        "long_dem": long_dem, "long_cap": long_cap, "long_ok": long_ok,
        # Longitudinal - Method 1 (Simplified, θ=45°)
        "cott_1": cott_1, "Vs_des_1": Vs_des_1, "ld_VT_1": ld_VT_1,
        "long_dem_1": long_dem_1, "long_ok_1": long_ok_1,
        # Longitudinal - Method 3 (Appendix B5)
        "cott_3": cott_3, "Vs_des_3": Vs_des_3, "ld_VT_3": ld_VT_3,
        "long_dem_3": long_dem_3, "long_ok_3": long_ok_3,
        # Shear Method Breakdowns
        "breakdown_shear_m1": shear_breakdown_m1.to_dict(),
        "breakdown_shear_m2": shear_breakdown_m2.to_dict(),
        "breakdown_shear_m3": shear_breakdown_m3.to_dict(),
        # Combined longitudinal (AASHTO 5.7.3.6.3-1) breakdown
        "breakdown_long_comb": long_breakdown.to_dict(),
    }


# ─── Torsion ────────────────────────────────────────────────────────

def do_torsion(I, flex, shear, Pu, Mu, Vu, Tu, Vp):
    """Compute torsion capacity and combined checks. Returns dict.

    ╔════════════════════════════════════════════════════════════════════╗
    ║  ANTI-REGRESSION NOTICE — READ BEFORE EDITING THIS FUNCTION        ║
    ║                                                                    ║
    ║  Do NOT add `Al_tors`, `Al_min`, `Al_gov`, or any implementation   ║
    ║  of AASHTO Eq. 5.7.3.6.3-2 (longitudinal A_l for torsion) here.    ║
    ║                                                                    ║
    ║  Eq. 5.7.3.6.3-2 applies to BOX SECTIONS ONLY. This app models     ║
    ║  RECTANGULAR and T-SECTION (I-section) — neither is a box.         ║
    ║                                                                    ║
    ║  There is also NO Eq. 5.7.3.6.3-3 in AASHTO LRFD. A previous       ║
    ║  AI-assisted session invented a "minimum Al" formula citing this   ║
    ║  non-existent equation; it was an ACI 318 holdover, not AASHTO.    ║
    ║                                                                    ║
    ║  These keys have been removed TWICE — once in commit 7939745 and   ║
    ║  again on 2026-05-13. The HTML report shows an I-section warning   ║
    ║  instead, directing the user to perform supplementary checks       ║
    ║  manually if their detail forms a partial closed (box) perimeter.  ║
    ║                                                                    ║
    ║  The legitimate combined longitudinal check (AASHTO Eq.            ║
    ║  5.7.3.6.3-1) IS computed — see `long_dem_comb`, `long_cap_val`,   ║
    ║  `long_comb_ok` below, plus `breakdown_long_comb` in do_shear.     ║
    ║                                                                    ║
    ║  Pinning test: tests/test_invariants.py::                          ║
    ║                test_al_keys_removed_from_torsion                   ║
    ║                                                                    ║
    ║  See CODE_PROTECTION.md § "Removed checks — DO NOT re-add" and     ║
    ║  FIXES_SUMMARY.md § "CRITICAL REGRESSION GUARD" for full context.  ║
    ╚════════════════════════════════════════════════════════════════════╝
    """
    fc, fy_long, lam, phi_v = I["fc"], I["fy_long"], I["lam"], I["phi_v"]
    fy_trans = I["fy_trans"]
    if Tu:
        fy_trans = _torsion_yield(fy_trans, I["Es"])
    is_rect, b, h, bw, cover = I["isRect"], I["b"], I["h"], I["bw"], I["cover"]
    hf_top, hf_bot = I["hf_top"], I["hf_bot"]
    ds = flex["ds"]
    As = flex["As"]
    Aps, Av, s_shear = I["Aps"], I["Av"], I["s_shear"]
    s_torsion = I["s_torsion"]
    tBar_a = I["tBar_a"]
    At = tBar_a  # Area of single stirrup bar leg (same as shear bar)
    shBar_d = I["shBar_d"]
    dv, bv = flex["dv"], flex["bv"]
    theta_gp = shear["th2"]
    Vc_gp = shear["Vc2"]
    long_demand = shear["long_dem"]
    long_capacity = shear["long_cap"]
    fps_calc, phi_f = flex["fps_calc"], flex["phi_f"]

    if is_rect:
        pc = 2 * b + 2 * h
        Acp = b * h
    else:
        # T-section: actual perimeter and area of the cross-section
        hw = h - hf_top - hf_bot
        Acp = b * hf_top + bw * hw + b * hf_bot
        # Outer perimeter: top flange top -> right -> step in -> web right -> step out -> bot flange -> left -> etc.
        pc = (b + hf_top + (b - bw) / 2 + hw + (b - bw) / 2 + hf_bot
              + b + hf_bot + (b - bw) / 2 + hw + (b - bw) / 2 + hf_top)
    # Tcr uses FULL cross-section Acp/pc; Ao uses WEB-ONLY sub-section for
    # I-sections (audit 2026-05-14, decision D17). ph (stirrup centerline)
    # is web-based for I-section regardless.
    if is_rect:
        be = Acp / pc if pc > 0 else 0
        Ao = (b - be) * (h - be)
        ph = (b - 2 * cover - shBar_d) * 2 + (h - 2 * cover - shBar_d) * 2
    else:
        # I-section: treat the web (bw × h) as its own rectangular sub-section
        Acp_web = bw * h
        pc_web = 2 * (bw + h)
        be = Acp_web / pc_web if pc_web > 0 else 0
        Ao = (bw - be) * (h - be)
        ph = (bw - 2 * cover - shBar_d) * 2 + (h - 2 * cover - shBar_d) * 2
    if I.get("isCirc"):
        g = I["circ_tors"]  # set by circ_engine.derive_circular
        Acp, pc, be, Ao, ph = g["Acp"], g["pc"], g["be"], g["Ao"], g["ph"]

    # Tcr (5.7.2.1-4) — consistent with compute_torsion_threshold
    K = 1
    Tcr = 0.126 * K * lam * math.sqrt(fc) * Acp * Acp / pc if pc > 0 and fc > 0 else 0
    thresh = 0.25 * phi_v * Tcr
    consider = abs(Tu) > thresh

    theta = theta_gp if theta_gp else 35
    thr = math.radians(theta)
    cott = 1 / math.tan(thr) if thr > 0 else 0

    lambda_duct = shear["lambda_duct"]
    if lambda_duct <= 0:
        raise ValueError("The duct reduction factor must be positive.")

    # Available stirrup capacity for torsion (C5.7.3.6.2)
    # Only 2 external legs of stirrups form closed loop for torsion; interior legs resist shear only
    V_steel = max(abs(Vu) / phi_v - Vc_gp - Vp, 0) if phi_v > 0 else 0
    Av_s_shear = V_steel / (fy_trans * dv * cott * lambda_duct) if (fy_trans * dv * cott) > 0 else 0

    # Only 2 external legs available for torsion (St. Venant shear flows on outer perimeter)
    shBar_a = I["shBar_a"]
    shear_legs_val = max(I.get("shear_legs", 1), 1)
    Av_ext_s = 2 * shBar_a / s_shear if s_shear > 0 else 0  # 2 external legs capacity
    if I.get("shear_legs", 0) < 2:
        Av_ext_s = 0
    Av_s_shear_ext = Av_s_shear * (2 / shear_legs_val)  # shear demand from external legs
    At_s_avail = max(Av_ext_s - Av_s_shear_ext, 0) / 2  # available per leg after shear demand
    if I.get("isCirc") and I.get("circ_spiral"):
        At_s_avail = 0  # spiral not counted as closed torsion reinforcement (see circ_engine)

    # Additional torsional stirrups (closed loops, 2 external legs, outer perimeter only)
    At_s_additional = I.get("at_add_bar_a", 0) / I.get("s_at_add", 1) if I.get("s_at_add", 0) > 0 else 0

    # Tn based on torsion stirrup capacity (5.7.3.6.2-1): total of external stirrups + additional torsional stirrups
    At_s_design = At_s_avail + At_s_additional
    Tn = 2 * Ao * At_s_design * fy_trans * cott * lambda_duct if At_s_design > 0 else 0
    Tr = phi_v * Tn

    # ─── Torsion Breakdown Instrumentation ────

    torsion_breakdown_tcr = EqBreakdown("Torsion Threshold Check (AASHTO 5.7.2.1-4)")
    torsion_breakdown_tcr.add(
        f"Tcr = 0.126·K·λ·√(fc')·Acp² / pc",
        f"Tcr = 0.126·{fmt_num(K, 1)}·{fmt_num(lam, 2)}·√{fmt_num(fc, 0)}·({fmt_num(Acp, 1)})² / {fmt_num(pc, 1)}",
        Tcr, "kip·in"
    )
    torsion_breakdown_tcr.add(
        f"Threshold = 0.25·φᵥ·Tcr",
        f"Threshold = 0.25·{fmt_num(phi_v, 2)}·{fmt_num(Tcr, 1)}",
        thresh, "kip·in"
    )
    torsion_breakdown_tcr.add(
        f"Consider Torsion? |Tu| > Threshold",
        f"|{fmt_num(abs(Tu), 1)}| > {fmt_num(thresh, 1)} → {'YES' if consider else 'NO'}",
        abs(Tu), "kip·in"
    )

    torsion_breakdown_tn = EqBreakdown("Torsion Capacity (AASHTO 5.7.3.6.2-1)")
    torsion_breakdown_tn.add(
        f"Available stirrup area after shear: At_s_avail = max(Av_ext_s - Av_s_shear_ext, 0) / 2",
        f"At_s_avail = max({fmt_num(Av_ext_s, 3)}-{fmt_num(Av_s_shear_ext, 3)}, 0) / 2 = {fmt_num(At_s_avail, 4)}",
        At_s_avail, "in²/in"
    )
    torsion_breakdown_tn.add(
        f"Design stirrup area: At_s_design = At_s_avail + At_s_additional",
        f"At_s_design = {fmt_num(At_s_avail, 4)} + {fmt_num(At_s_additional, 4)} = {fmt_num(At_s_design, 4)}",
        At_s_design, "in²/in"
    )
    torsion_breakdown_tn.add(
        f"Tn = 2·Ao·At_s_design·fy_trans·cot(θ)·λ_duct",
        f"Tn = 2·{fmt_num(Ao, 1)}·{fmt_num(At_s_design, 4)}·{fmt_num(fy_trans, 0)}·cot({fmt_num(theta, 1)}°)·{fmt_num(lambda_duct, 2)}",
        Tn, "kip·in"
    )
    torsion_breakdown_tn.add(
        f"Tr = φᵥ·Tn",
        f"Tr = {fmt_num(phi_v, 2)}·{fmt_num(Tn, 1)}",
        Tr, "kip·in"
    )

    tors_shear = 0.9 * ph * abs(Tu) / (2 * Ao) if Ao > 0 else 0
    Veff = math.sqrt(Vu ** 2 + tors_shear ** 2)

    Aoh = Ao
    comb_stress = abs(Vu) / (bv * dv) + (abs(Tu) * ph / (1.7 * Aoh ** 2) if Aoh > 0 else 0) if (bv * dv) > 0 else 0
    comb_lim = 0.25 * fc
    comb_ok = comb_stress <= comb_lim

    V_steel_dup = V_steel  # already computed above
    At_s_tors = abs(Tu) / (phi_v * 2 * Ao * fy_trans * cott * lambda_duct) if consider and (phi_v * 2 * Ao * fy_trans * cott) > 0 else 0
    Av_s_comb = Av_s_shear + 2 * At_s_tors
    # Dedicated loops cannot cover a shear deficit; interior legs cannot carry torsion.
    shear_provided = Av / s_shear if s_shear > 0 else 0
    comb_reinf_ok = shear_provided >= Av_s_shear and (not consider or Tr >= abs(Tu))
    if I.get("isCirc") and I.get("circ_spiral") and consider:
        comb_reinf_ok = False

    # AASHTO 5.7.2.5-1: min transverse = 0.0316·λ·√fc'·bv·s/fy (combined shear+torsion stirrups)
    min_trans = 0.0316 * lam * math.sqrt(fc) * bv * s_shear / fy_trans if fy_trans > 0 and fc > 0 else 0

    s_max_tors = min(ph / 8, 12) if ph > 0 else 12

    # Combined longitudinal demand / capacity per AASHTO Eq. 5.7.3.6.3-1.
    # do_shear already computes these (factoring torsion into ld_VT when
    # torsion_consider is True). Re-expose under the keys the HTML report
    # reads. Eq. 5.7.3.6.3-2 (longitudinal Al for torsion) applies to box
    # sections only and is NOT evaluated by this app — see the I-section
    # warning rendered in the report when torsion is considered.
    long_dem_comb = shear.get("long_dem", 0)
    long_cap_val = shear.get("long_cap", 0)
    long_comb_ok = (long_cap_val >= long_dem_comb) if consider else True

    return {
        "pc": pc, "Acp": Acp, "be": be, "Ao": Ao, "ph": ph,
        "Tcr": Tcr, "thresh": thresh, "consider": consider,
        "theta": theta, "At": At, "Tn": Tn, "Tr": Tr,
        "At_s_avail": At_s_avail, "At_s_additional": At_s_additional, "At_s_design": At_s_design,
        "tors_shear": tors_shear, "Veff": Veff,
        "comb_stress": comb_stress, "comb_lim": comb_lim, "comb_ok": comb_ok,
        "Av_s_shear": Av_s_shear, "At_s_tors": At_s_tors,
        "Av_s_comb": Av_s_comb, "Av_ext_s": Av_ext_s,
        "Av_s_prov": Av_ext_s,  # alias used by HTML report
        **({"Av_s_total": shear_provided + 2 * At_s_additional,
            "Av_s_external_demand": Av_s_shear_ext, "Av_s_all_legs": shear_provided}
           if At_s_additional or shear_provided != Av_ext_s else {}),
        "comb_reinf_ok": comb_reinf_ok,
        "min_trans": min_trans,
        "s_max_tors": s_max_tors,
        # AASHTO Eq. 5.7.3.6.3-1 combined longitudinal check (applicable to
        # solid and I sections). Eq. 5.7.3.6.3-2 is intentionally not
        # computed (box sections only — see report warning).
        "long_dem_comb": long_dem_comb, "long_cap_val": long_cap_val,
        "long_comb_ok": long_comb_ok,
        # Torsion Breakdowns
        "breakdown_torsion_tcr": torsion_breakdown_tcr.to_dict(),
        "breakdown_torsion_tn": torsion_breakdown_tn.to_dict(),
    }


# ─── Compute Row Capacities ────────────────────────────────────────

def compute_row_capacities(I, pm_curve_sag, pm_curve_hog, Pu, Mu, Vu, Tu, Vp, Ms, Ps, dr_row=None):
    """Compute capacities and status for a single demand row.

    `dr_row` (optional): the full demand-row dict. Currently used to read the
    row's `load_case` for the per-row PT service-stress check (AASHTO 5.9.2.3).
    """
    fc, fy_long, Es, Ept = I["fc"], fy_flex(I), I["Es"], I["Ept"]
    fy_trans = I["fy_trans"]
    if Tu:
        fy_trans = _torsion_yield(fy_trans, Es)
    fpu, fpy, ecl = I["fpu"], I["fpy"], I["ecl"]
    alpha1, beta1, k_pt, etl = I["alpha1"], I["beta1"], I["k_pt"], I["etl"]
    is_rect, b, h, bw = I["isRect"], I["b"], I["h"], I["bw"]
    hf_top, hf_bot = I["hf_top"], I["hf_bot"]
    As_top, As_bot = I["As_top"], I["As_bot"]
    d_top, d_bot = I["d_top"], I["d_bot"]
    Aps, dp_orig, cover = I["Aps"], I["dp"], I["cover"]
    duct_dia = I["ductDia"]
    Av, s_shear = I["Av"], I["s_shear"]
    ag, lam, phi_v = I["ag"], I["lam"], I["phi_v"]
    gamma_e, Ec = I["gamma_e"], I["Ec"]
    bar_d_bot, bar_d_top = I["bar_d_bot"], I["bar_d_top"]
    nBars_bot, nBars_top = I["nBars_bot"], I["nBars_top"]
    n_mod = I["n_mod"]
    tBar_a = I["tBar_a"]
    shBar_d = I["shBar_d"]
    s_torsion = I["s_torsion"]
    code_edition, section_class = I["codeEdition"], I["sectionClass"]

    # Sign convention: assign tension/compression based on Mu sign
    if Mu >= 0:
        As = As_bot; ds = d_bot; As_comp = As_top; d_s_comp = d_top
        hf = hf_top if not is_rect else ds
        bar_d_tens = bar_d_bot; nBars = nBars_bot
        dp = dp_orig
    else:
        As = As_top; ds = h - d_top; As_comp = As_bot; d_s_comp = h - d_bot
        hf = hf_bot if not is_rect else ds
        bar_d_tens = bar_d_top; nBars = nBars_top
        dp = h - dp_orig if dp_orig > 0 else 0

    bv = b if is_rect else bw

    # Mr from P-M (use correct curve based on Mu sign); signed in the demand direction (PM1)
    pm_curve = pm_curve_sag if Mu >= 0 else pm_curve_hog
    Mr = get_mr_at_pu(pm_curve, Pu, 1 if Mu >= 0 else -1)
    pm_outside = pm_opposite_side_ng(pm_curve_sag, pm_curve_hog, Pu, Mu)

    # c, Mn, dv for shear calcs
    # Step 1: Solve as rectangular
    c_denom = alpha1 * fc * beta1 * b + (k_pt * Aps * fpu / dp if Aps > 0 and dp > 0 else 0)
    c = (As * fy_long + Aps * fpu - As_comp * fy_long - Pu) / c_denom if c_denom > 0 else 0.01
    if c <= 0:
        c = 0.01
    a = c * beta1
    # Step 2: If T-section and a > hf, re-solve with T-formula
    if not is_rect and a > hf and hf > 0:
        c_T_denom = alpha1 * fc * beta1 * bw + (k_pt * Aps * fpu / dp if Aps > 0 and dp > 0 else 0)
        c_T = (As * fy_long + Aps * fpu - As_comp * fy_long - alpha1 * fc * (b - bw) * hf - Pu) / c_T_denom if c_T_denom > 0 else c
        if c_T > 0:
            c = c_T
    if c <= 0:
        c = 0.01
    a = c * beta1

    # For flanged PT, the lever arm comes from pure bending, not the extra
    # compression required to equilibrate Pu. Keep Pu for the demand checks.
    if not is_rect and Aps > 0 and dp > 0 and hf > 0 and c_denom > 0:
        tension = As * fy_long + Aps * fpu
        trial = (tension - As_comp * fy_long) / c_denom
        include_comp = trial >= 3 * d_s_comp and I["fy_long"] <= 60
        if include_comp:
            tension -= As_comp * fy_long
        pure_c = tension / c_denom
        if a > hf or pure_c * beta1 > hf:
            if pure_c * beta1 > hf:
                pure_c = (tension - alpha1 * fc * (b - bw) * hf) / (
                    alpha1 * fc * beta1 * bw + k_pt * Aps * fpu / dp)
            if 0 < pure_c <= dp:
                c, a = pure_c, pure_c * beta1
                if not include_comp:
                    As_comp = 0

    # PT-in-compression-zone check (AASHTO: Aps = tension-side PT only)
    pt_in_compression = (Aps > 0 and dp > 0 and dp < c)
    if pt_in_compression:
        # Re-solve c without Aps
        c_denom2 = alpha1 * fc * beta1 * b
        c = (As * fy_long - As_comp * fy_long - Pu) / c_denom2 if c_denom2 > 0 else 0.01
        if c <= 0:
            c = 0.01
        a = c * beta1
        if not is_rect and a > hf and hf > 0:
            c_T_d2 = alpha1 * fc * beta1 * bw
            c_T2 = (As * fy_long - As_comp * fy_long - alpha1 * fc * (b - bw) * hf - Pu) / c_T_d2 if c_T_d2 > 0 else c
            if c_T2 > 0:
                c = c_T2
        if c <= 0:
            c = 0.01
        a = c * beta1

    Aps_tens = 0 if pt_in_compression else Aps
    fps_calc = fpu * (1 - k_pt * c / dp) if Aps_tens > 0 and dp > 0 else 0

    if is_rect or a <= hf:
        Mn = As * fy_long * (ds - a / 2) + (Aps_tens * fps_calc * (dp - a / 2) if Aps_tens > 0 else 0)
    else:
        Cf = alpha1 * fc * (b - bw) * hf
        Cw = alpha1 * fc * bw * a
        # Here moments are about ds, so the tendon arm is dp - ds.
        Mn = (Cf * (ds - hf / 2) + Cw * (ds - a / 2)
              + (Aps_tens * fps_calc * (dp - ds) if Aps_tens > 0 else 0)
              + (As_comp * fy_long * (ds - d_s_comp) if As_comp > 0 else 0))

    tot_tens = As * fy_long + (Aps_tens * fps_calc if Aps_tens > 0 else 0)
    if Aps_tens > 0 and As > 0:
        de_row = (Aps_tens * fps_calc * dp + As * fy_long * ds) / tot_tens if tot_tens > 0 else ds
    elif Aps_tens > 0:
        de_row = dp
    else:
        de_row = ds
    dv = max(Mn / tot_tens if tot_tens > 0 else 0, 0.72 * h, 0.9 * de_row)
    if I.get("ri_dv_method") == "resultants":
        dv = _resultant_depth(I, "top" if Mu >= 0 else "bottom")["dv_resultants"]

    # Shear common
    fpo = 0.7 * fpu
    lambda_duct = max(1 - 2 * (duct_dia / bv) ** 2, 0.5) if duct_dia > 0 and bv > 0 else 1
    lambda_duct = I.get("factor_overrides", {}).get("lambda_duct_f", lambda_duct)
    if lambda_duct <= 0:
        raise ValueError("The duct reduction factor must be positive.")

    # Torsion threshold for this row (5.7.2.1-3 and 5.7.2.3)
    tors_row = compute_torsion_threshold(I, Tu)
    torsion_consider_row = tors_row["consider"]
    tors_Ao = tors_row.get("Ao", 0)
    tors_ph = tors_row.get("ph", 0)

    # Veff per 5.7.3.4.2-5 (solid sections)
    if torsion_consider_row and tors_Ao > 0:
        tors_shear_comp = 0.9 * tors_ph * abs(Tu) / (2 * tors_Ao)
        Veff = math.sqrt(Vu ** 2 + tors_shear_comp ** 2)
    else:
        tors_shear_comp = 0
        Veff = abs(Vu)
    V_strain = Veff

    Mu_c = max(abs(Mu), abs(V_strain - Vp) * dv)
    denom = Es * As + Ept * Aps_tens

    # Min Av (needed for eps_s denominator factor)
    # When no stirrups are provided (Av=0 or s_shear=0), has_min_av is always False
    if Av <= 0 or s_shear <= 0:
        Av_min = 0
        has_min_av = False
    else:
        # AASHTO 5.7.2.5-1: Av_min = 0.0316·λ·√fc'·bv·s/fy
        Av_min = 0.0316 * lam * math.sqrt(fc) * bv * s_shear / fy_trans if fy_trans > 0 and fc > 0 else 0
        has_min_av = Av >= Av_min

    # Axial tension cracking the compression face (same gross-section test as do_shear)
    Ag_r, Ig_r, yt_r = I["Ag"], I["Ig"], I["yb_centroid"]
    if Ag_r > 0 and Ig_r > 0:
        flex_compr_row = min(Pu / Ag_r - Mu * yt_r / Ig_r, Pu / Ag_r + Mu * (h - yt_r) / Ig_r)
    else:
        flex_compr_row = 0
    dbl_eps_row = flex_compr_row > 0.24 * lam * math.sqrt(fc) if fc > 0 else False

    # Strain eps_s — Eq. 5.7.3.4.2-4, single denominator (EsAs + EpAps) (F1)
    eps_denom = denom
    eps_s = (Mu_c / dv + 0.5 * Pu + abs(V_strain - Vp) - Aps_tens * fpo) / eps_denom if eps_denom > 0 else 0.006
    if dbl_eps_row:
        eps_s *= 2
    if eps_s < 0:
        if is_rect:
            Act_row = b * h / 2
        elif Mu >= 0:
            Act_row = b * hf_bot + bw * max(h / 2 - hf_bot, 0)
        else:
            Act_row = b * hf_top + bw * max(h / 2 - hf_top, 0)
        Ec_row = Ec if Ec > 0 else _ec_aashto(fc, I.get("K1", 1.0), I.get("wc", 0.145))
        denom_neg = Es * As + Ept * Aps_tens + Ec_row * Act_row
        eps_s = (Mu_c / dv + 0.5 * Pu + abs(V_strain - Vp) - Aps_tens * fpo) / denom_neg if denom_neg > 0 else 0
        eps_s = max(eps_s, -0.0004)
    eps_s = min(eps_s, 0.006)

    sx = dv
    sxe = min(max(sx * 1.38 / (ag + 0.63), 12), 80) if (ag + 0.63) > 0 else 12
    Vnmax = 0.25 * fc * bv * dv + Vp

    # Method 1
    Vc1 = 0.0316 * 2 * lam * math.sqrt(fc) * bv * dv if fc > 0 else 0
    Vs1 = Av * fy_trans * dv * lambda_duct / math.tan(math.radians(45)) / s_shear if s_shear > 0 else 0
    Vn1_uncapped = Vc1 + Vs1 + Vp
    Vn1_capped = Vn1_uncapped > Vnmax
    Vr1 = phi_v * min(Vn1_uncapped, Vnmax)

    # Method 2
    bt2 = 4.8 / (1 + 750 * eps_s) if has_min_av else 4.8 / (1 + 750 * eps_s) * 51 / (39 + sxe)
    th2 = 29 + 3500 * eps_s
    Vc2 = 0.0316 * bt2 * lam * math.sqrt(fc) * bv * dv if fc > 0 else 0
    Vs2 = Av * fy_trans * dv * lambda_duct / math.tan(math.radians(th2)) / s_shear if s_shear > 0 and th2 > 0 else 0
    Vn2_uncapped = Vc2 + Vs2 + Vp
    Vn2_capped = Vn2_uncapped > Vnmax
    Vr2 = phi_v * min(Vn2_uncapped, Vnmax)

    # Method 3
    vu_b5 = abs(abs(Vu) - phi_v * Vp) / (phi_v * bv * dv) if (phi_v * bv * dv) > 0 else 0
    vufc = vu_b5 / fc if fc > 0 else 0
    if is_rect:
        Act = b * h / 2
    elif Mu >= 0:
        Act = b * hf_bot + bw * max(h / 2 - hf_bot, 0)
    else:
        Act = b * hf_top + bw * max(h / 2 - hf_top, 0)
    b5_max_ex = 0.001 if has_min_av else 0.002
    th3, bt3, b5_valid = 30, 2, True
    for it in range(100):
        thr = math.radians(th3)
        tan_val = math.tan(thr) if thr > 0 else 1
        ex_num = Mu_c / dv + 0.5 * Pu + 0.5 * abs(V_strain - Vp) / tan_val - Aps_tens * fpo
        b5denom = 2 * denom if has_min_av else denom
        ex = ex_num / b5denom if b5denom > 0 else 0
        if ex < 0:
            Ec_val = Ec if Ec > 0 else _ec_aashto(fc, I.get("K1", 1.0), I.get("wc", 0.145))
            b5denom_neg = 2 * (Ec_val * Act + denom)
            ex = ex_num / b5denom_neg if b5denom_neg > 0 else 0
        elif dbl_eps_row:
            ex *= 2
        if ex > b5_max_ex:
            b5_valid = False
            break
        tbl = lookup_b5(has_min_av, ex, vufc, sxe)
        if not tbl['valid']:
            b5_valid = False
            break
        th_new, bt_new = tbl["theta"], tbl["beta"]
        if abs(th_new - th3) < 0.01 and abs(bt_new - bt3) < 0.001:
            th3, bt3 = th_new, bt_new
            break
        th3, bt3 = th_new, bt_new
    Vr3 = 0
    Vn3_uncapped = 0
    Vn3_capped = False
    if b5_valid:
        Vc3 = 0.0316 * bt3 * lam * math.sqrt(fc) * bv * dv if fc > 0 else 0
        Vs3 = Av * fy_trans * dv * lambda_duct / math.tan(math.radians(th3)) / s_shear if s_shear > 0 and th3 > 0 else 0
        Vn3_uncapped = Vc3 + Vs3 + Vp
        Vn3_capped = Vn3_uncapped > Vnmax
        Vr3 = phi_v * min(Vn3_uncapped, Vnmax)

    # Torsion geometry (matches compute_torsion_threshold / do_torsion).
    # Tcr uses full Acp/pc; Ao for I-section uses WEB-ONLY sub-section
    # (audit 2026-05-14, decision D17).
    if is_rect:
        pc = 2 * b + 2 * h
        Acp = b * h
        be_t = Acp / pc if pc > 0 else 0
        Ao = (b - be_t) * (h - be_t)
        ph = (b - 2 * cover - shBar_d) * 2 + (h - 2 * cover - shBar_d) * 2
    else:
        hw = h - hf_top - hf_bot
        Acp = b * hf_top + bw * hw + b * hf_bot
        pc = (b + hf_top + (b - bw) / 2 + hw + (b - bw) / 2 + hf_bot
              + b + hf_bot + (b - bw) / 2 + hw + (b - bw) / 2 + hf_top)
        # I-section: treat the web (bw × h) as its own rectangular sub-section for Ao
        Acp_web = bw * h
        pc_web = 2 * (bw + h)
        be_t = Acp_web / pc_web if pc_web > 0 else 0
        Ao = (bw - be_t) * (h - be_t)
        ph = (bw - 2 * cover - shBar_d) * 2 + (h - 2 * cover - shBar_d) * 2
    theta = th2 if th2 else 35
    cott = 1 / math.tan(math.radians(theta)) if theta > 0 else 0

    # Available stirrup capacity for torsion (C5.7.3.6.2)
    # Only 2 external legs of stirrups form closed loop for torsion
    V_steel_row = max(abs(Vu) / phi_v - Vc2 - Vp, 0) if phi_v > 0 else 0
    Av_s_shear_row = V_steel_row / (fy_trans * dv * cott * lambda_duct) if (fy_trans * dv * cott) > 0 else 0

    # Only 2 external legs available for torsion
    shBar_a = I["shBar_a"]
    shear_legs_val = max(I.get("shear_legs", 1), 1)
    Av_ext_s_row = 2 * shBar_a / s_shear if s_shear > 0 else 0
    if I.get("shear_legs", 0) < 2:
        Av_ext_s_row = 0
    Av_s_shear_ext_row = Av_s_shear_row * (2 / shear_legs_val)
    At_s_avail_row = max(Av_ext_s_row - Av_s_shear_ext_row, 0) / 2

    # Additional torsional stirrups (2 external legs, outer perimeter only)
    At_s_additional = I.get("at_add_bar_a", 0) / I.get("s_at_add", 1) if I.get("s_at_add", 0) > 0 else 0

    Tn = 2 * Ao * (At_s_avail_row + At_s_additional) * fy_trans * cott * lambda_duct if (At_s_avail_row + At_s_additional) > 0 else 0
    Tr = phi_v * Tn

    # Crack status — Ms side throughout (F5b/D-C1, 2026-12-04): layer closest to the service tension face,
    # 5.6.7 applicability (gross tension > 0.8 fr), spacing s vs Eq. 5.6.7-1 with the selected fss mode.
    if Ms >= 0:
        s_As_r = As_bot; s_ds_r = d_bot
        s_dp_r = dp_orig
    else:
        s_As_r = As_top; s_ds_r = h - d_top
        s_dp_r = h - dp_orig if dp_orig > 0 else 0
    ck_n_r, ck_db_r, ck_s_r, _ck_note_r = crack_layer(I, "bot" if Ms >= 0 else "top")
    dc = cover + (I["shBar_d"] if I["Av"] > 0 else 0) + ck_db_r / 2
    beta_s_val = 1 + dc / (0.7 * (h - dc)) if (h - dc) > 0 else 1
    fss_simp = 0.6 * I["fy_long"]
    s_crack_val = (700 * gamma_e) / (beta_s_val * fss_simp) - 2 * dc if (beta_s_val * fss_simp) > 0 else 0
    fr_ck = 0.24 * I.get("lam", 1.0) * math.sqrt(fc) if fc > 0 else 0
    crack_f_t_r, crack_applies_r, pt_review = crack_applies(I, Ms, Ps, fr_ck)
    crack_status = "OK"
    crack_fss_r = crack_fss_used_r = None  # row fss (strain compatibility) / fss behind s_max, when 5.6.7 applies
    crack_fss_over_r = False
    if s_As_r > 0 and crack_applies_r:
        nAs_c = s_As_r * n_mod
        n_pt_c = Ept / Ec if Aps > 0 and Ec > 0 else 0
        nAps_c = Aps * n_pt_c
        qa_c = b / 2
        qb_c = nAs_c + nAps_c
        qc_c = -(nAs_c * s_ds_r + nAps_c * s_dp_r)
        disc_c = qb_c ** 2 - 4 * qa_c * qc_c
        c_cr_c = (-qb_c + math.sqrt(disc_c)) / (2 * qa_c) if disc_c > 0 and qa_c > 0 else 0
        Icr_c = b * c_cr_c ** 3 / 3 + nAs_c * (s_ds_r - c_cr_c) ** 2 + (nAps_c * (s_dp_r - c_cr_c) ** 2 if Aps > 0 else 0)
        A_conc_c = c_cr_c * b
        s_hf_r = hf_top if Ms >= 0 else hf_bot
        if not is_rect and c_cr_c > s_hf_r:
            # I-section, NA in the web: same T-section solution as do_flexure (F5)
            qa_t = bw / 2
            qb_t = nAs_c + nAps_c + (b - bw) * s_hf_r
            qc_t = -(nAs_c * s_ds_r + nAps_c * s_dp_r + (b - bw) * s_hf_r ** 2 / 2)
            disc_t = qb_t ** 2 - 4 * qa_t * qc_t
            c_cr_c = (-qb_t + math.sqrt(disc_t)) / (2 * qa_t) if disc_t > 0 and qa_t > 0 else 0
            if c_cr_c > s_hf_r:
                Icr_c = (b * s_hf_r ** 3 / 12 + b * s_hf_r * (c_cr_c - s_hf_r / 2) ** 2
                         + bw * (c_cr_c - s_hf_r) ** 3 / 3
                         + nAs_c * (s_ds_r - c_cr_c) ** 2
                         + (nAps_c * (s_dp_r - c_cr_c) ** 2 if Aps > 0 else 0))
                A_conc_c = b * s_hf_r + bw * (c_cr_c - s_hf_r)
            else:
                Icr_c = b * c_cr_c ** 3 / 3 + nAs_c * (s_ds_r - c_cr_c) ** 2 + (nAps_c * (s_dp_r - c_cr_c) ** 2 if Aps > 0 else 0)
                A_conc_c = c_cr_c * b
        M_serv_c = abs(Ms)
        addlBM_c = Ps * (h / 2 - c_cr_c)
        fss_act = 0
        if Icr_c > 0:
            fss_act = ((M_serv_c + addlBM_c) * (s_ds_r - c_cr_c) / Icr_c * n_mod
                       + Ps / (nAs_c + nAps_c + A_conc_c) * n_mod)
        # Non-prestressed: strain compatibility under Ms + Ps replaces the superposition (as do_flexure)
        svc_r = service_state(I, Ms, Ps)
        if svc_r is not None:
            fss_act = max(min(svc_r["eps"](s_ds_r) * I["Es"], I["fy_long"]), -I["fy_long"])
        crack_fss_over_r = fss_act > 0.6 * I["fy_long"]
        if crack_fss_over_r and crack_mode_of(I) == "strict":
            crack_status = "NG"
        crack_fss_r = fss_act
        crack_fss_used_r = crack_fss_used(crack_mode_of(I), max(fss_act, 0.0), I["fy_long"])
        if crack_fss_used_r > 0:
            s_crack_val = (700 * gamma_e) / (beta_s_val * crack_fss_used_r) - 2 * dc
        if s_crack_val <= 0 or ck_s_r > s_crack_val:
            crack_status = "NG"

    if pt_review:
        crack_status = "REVIEW"
        crack_fss_r = crack_fss_used_r = s_crack_val = None
        crack_fss_over_r = False

    # Per-row PT service-stress check (AASHTO LRFD 10th Ed. §5.9.2.3).
    # Each row's load_case ∈ {"temporary", "service_I_sust", "service_I_full",
    # "service_III"} selects which limits apply; engine reads P from fpi or
    # fpe accordingly. Status: "OK" / "NG" / "NOT_ALLOWED" / "NA".
    pt_stress_status = "NA"
    pt_stress_result = None
    pt_stress_ftop = 0.0
    pt_stress_fbot = 0.0
    if Aps > 0 and I.get("hasPT"):
        load_case_row = (dr_row or {}).get("load_case", "service_I_full") or "service_I_full"
        fpi_section = float((I.get("pt_loss_summary") or {}).get("fpi", 0.0))
        if load_case_row == "temporary":
            fpi_section = pt_engine.transfer_stress(I, dr_row)
        fpe_row = I.get("fpe", 0) or 0
        dp_row_val = I.get("dp", 0) or 0
        pt_stress_result = _pt_row_service_check(
            I, load_case_row,
            P_xfr_kip=fpi_section * Aps,
            P_serv_kip=fpe_row * Aps,
            M_kipin=Ms,
            dp_row=dp_row_val,
            Ps_kip=Ps,
            fpi_used=fpi_section,
            fpe_used=fpe_row,
            Aps_used=Aps,
        )
        pt_stress_status = pt_stress_result["status"]
        pt_stress_ftop = pt_stress_result["f_top"]
        pt_stress_fbot = pt_stress_result["f_bot"]

    # Flex status — same γ factors / overrides and Mcr assembly as do_flexure (F5)
    fo_r = I.get("factor_overrides", {})
    gamma1 = fo_r.get("gamma1_f", 1.6)
    gamma2_r = fo_r.get("gamma2_f", 1.1)
    astm_spec = I.get("astm_spec", "A615_60")
    astm_gamma3_map = {
        "A615_60": 0.67, "A615_75": 0.75, "A615_80": 0.76,
        "A706_60": 0.75, "A706_80": 0.8,
        "A1035_100": 0.67,
        "A615": 0.67, "A706": 0.75  # Legacy values
    }
    gamma3 = fo_r.get("gamma3_f", 1.0 if Aps_tens > 0 else astm_gamma3_map.get(astm_spec, 0.67))
    # AASHTO 5.4.2.6: fr = 0.24·λ·√fc' (λ from 5.4.2.8)
    fr_c = 0.24 * lam * math.sqrt(fc) if fc > 0 else 0
    if is_rect:
        Sc_c = b * h ** 2 / 6
    else:
        A1, y1 = b * hf_top, hf_top / 2
        hw = h - hf_top - hf_bot
        A2, y2 = bw * hw, hf_top + hw / 2
        A3, y3 = b * hf_bot, hf_top + hw + hf_bot / 2
        At_c = A1 + A2 + A3
        yb = (A1 * y1 + A2 * y2 + A3 * y3) / At_c if At_c > 0 else h / 2
        It_c = (b * hf_top ** 3 / 12 + A1 * (yb - y1) ** 2
                + bw * hw ** 3 / 12 + A2 * (yb - y2) ** 2
                + b * hf_bot ** 3 / 12 + A3 * (yb - y3) ** 2)
        Sc_c = It_c / ((h - yb) if Mu >= 0 else yb) if min(yb, h - yb) > 0 else 0
    P_eff_r = I.get("Aps", 0) * I.get("fpe", 0)
    fcpe_r = 0
    if P_eff_r > 0 and I.get("Ag", 0) > 0 and I.get("Ig", 0) > 0:
        yb_cr = I.get("yb_centroid", h / 2.0)
        yt_r = (h - yb_cr) if Mu >= 0 else yb_cr
        e_r = I.get("dp", h / 2.0) - yb_cr
        fcpe_r = max(P_eff_r / I["Ag"] + (1 if Mu >= 0 else -1) * P_eff_r * e_r * yt_r / I["Ig"], 0)
    Mcr_c = gamma3 * (gamma1 * fr_c + gamma2_r * fcpe_r) * Sc_c
    Mcond_c = min(1.33 * abs(Mu), Mcr_c)
    min_flex_ok_c = Mr >= Mcond_c
    flex_cap_ok = Mr >= abs(Mu)
    pu_in_range = (pm_curve and Pu >= pm_curve[0]["Pr"] and Pu <= pm_curve[-1]["Pr"]) if pm_curve else True
    if not pu_in_range or not flex_cap_ok or pm_outside:
        flex_status = "NG"
    elif not min_flex_ok_c:
        flex_status = "MIN"
    else:
        flex_status = "OK"

    # Shear status
    sh_reqd = abs(Vu) > 0.5 * phi_v * (Vc2 + Vp) or torsion_consider_row
    vu_stress = abs(Vu) / (phi_v * bv * dv) if (phi_v * bv * dv) > 0 else 0
    s_max_sh = min(0.8 * dv, 24) if vu_stress < 0.125 * fc else min(0.4 * dv, 12)
    if Vr2 < abs(Vu):
        shear_status = "NG"
    elif sh_reqd and not has_min_av:
        shear_status = "NG"
    elif sh_reqd and s_shear > s_max_sh:
        shear_status = "NG"
    elif not sh_reqd:
        shear_status = "NR"
    else:
        shear_status = "OK"

    # Sign convention: Mr follows Mu sign (positive sagging, negative hogging)
    Mr_signed = -Mr if Mu < 0 else Mr

    # Longitudinal reinforcement check (5.7.3.5-1 / 5.7.3.6.3-1) per row
    fo = I.get("factor_overrides", {})
    phi_c_row = fo.get("phi_c_f", 0.75)
    dt_row = max(ds, dp) if (Aps_tens > 0 and dp > 0) else ds  # M13
    eps_t_row = 0.003 * (dt_row - c) / c if c > 0 else 0.005
    phi_f_row = get_phi_flex(code_edition, section_class, eps_t_row, ecl, etl, *phi_flex_overrides(I))
    # (φf / φc overrides are applied inside get_phi_flex)
    ld_M_row = abs(Mu) / (dv * phi_f_row) if (dv * phi_f_row) > 0 else 0
    # φ for the Nu term is sign-dependent, as in do_shear (audit D1)
    ld_N_row = 0.5 * Pu / (phi_c_row if Pu < 0 else phi_f_row)
    long_cap_row = As * I["fy_long"] + (Aps_tens * fps_calc if Aps_tens > 0 else 0)

    # Torsion longitudinal component (SRSS per 5.7.3.6.3)
    if torsion_consider_row and tors_Ao > 0:
        ld_T_tors_row = 0.45 * tors_ph * abs(Tu) / (2 * tors_Ao * phi_v) if phi_v > 0 else 0
    else:
        ld_T_tors_row = 0

    # Method 1 (theta=45)
    Vs_des_1_r = min(Vs1, abs(Vu) / phi_v) if phi_v > 0 else Vs1
    ld_V_1_r = max(abs(Vu) / phi_v - Vp, 0) - 0.5 * Vs_des_1_r if phi_v > 0 else 0
    ld_VT_1_r = math.sqrt(max(ld_V_1_r, 0) ** 2 + ld_T_tors_row ** 2) if ld_T_tors_row > 0 else max(ld_V_1_r, 0)
    long_dem_1_r = ld_M_row + ld_N_row + ld_VT_1_r * 1.0
    long_ok_1_r = long_cap_row >= long_dem_1_r

    # Method 2 (General Procedure)
    Vs_des_2_r = min(Vs2, abs(Vu) / phi_v) if phi_v > 0 else Vs2
    cott_2_r = 1 / math.tan(math.radians(th2)) if th2 > 0 else 0
    ld_V_2_r = max(abs(Vu) / phi_v - Vp, 0) - 0.5 * Vs_des_2_r if phi_v > 0 else 0
    ld_VT_2_r = math.sqrt(max(ld_V_2_r, 0) ** 2 + ld_T_tors_row ** 2) if ld_T_tors_row > 0 else max(ld_V_2_r, 0)
    long_dem_2_r = ld_M_row + ld_N_row + ld_VT_2_r * cott_2_r
    long_ok_2_r = long_cap_row >= long_dem_2_r

    # Method 3 (Appendix B5)
    if b5_valid and th3 > 0:
        Vs_des_3_r = min(Vs3, abs(Vu) / phi_v) if phi_v > 0 else Vs3
        cott_3_r = 1 / math.tan(math.radians(th3))
        ld_V_3_r = max(abs(Vu) / phi_v - Vp, 0) - 0.5 * Vs_des_3_r if phi_v > 0 else 0
        ld_VT_3_r = math.sqrt(max(ld_V_3_r, 0) ** 2 + ld_T_tors_row ** 2) if ld_T_tors_row > 0 else max(ld_V_3_r, 0)
        long_dem_3_r = ld_M_row + ld_N_row + ld_VT_3_r * cott_3_r
        long_ok_3_r = long_cap_row >= long_dem_3_r
    else:
        long_ok_3_r = None

    long_dc_1_r = long_dem_1_r / long_cap_row if long_cap_row > 0 else None
    long_dc_2_r = long_dem_2_r / long_cap_row if long_cap_row > 0 else None
    long_dc_3_r = (long_dem_3_r / long_cap_row if long_cap_row > 0 else None) if long_ok_3_r is not None else None

    return {
        "Mr": Mr_signed, "Vr1": Vr1, "Vr2": Vr2, "Vr3": Vr3, "Tr": Tr,
        "Vnmax": Vnmax,
        "Vn1_uncapped": Vn1_uncapped, "Vn1_capped": Vn1_capped,
        "Vn2_uncapped": Vn2_uncapped, "Vn2_capped": Vn2_capped,
        "Vn3_uncapped": Vn3_uncapped, "Vn3_capped": Vn3_capped,
        "crackStatus": crack_status, "crackS": ck_s_r, "crackSlim": s_crack_val, "crackApplies": crack_applies_r,
        "crackFss": crack_fss_r, "crackFssUsed": crack_fss_used_r, "crackFssOver": crack_fss_over_r,
        **strict_crack_dc(crack_mode_of(I), crack_fss_r, fss_simp, ck_s_r, s_crack_val),
        "flexStatus": flex_status, "pmOutside": pm_outside, "shearStatus": shear_status,
        "ptStressStatus": pt_stress_status,
        "ptStressFtop": pt_stress_ftop, "ptStressFbot": pt_stress_fbot,
        "pt_stress": pt_stress_result,
        "torsionConsider": torsion_consider_row,
        "shReqd": sh_reqd, "hasMinAv": has_min_av,
        "epsS": eps_s, "dblEps": dbl_eps_row,
        "long_ok_1": long_ok_1_r, "long_ok_2": long_ok_2_r, "long_ok_3": long_ok_3_r,
        "long_dc_1": long_dc_1_r, "long_dc_2": long_dc_2_r, "long_dc_3": long_dc_3_r,
    }


# ─── Main Entry Point ──────────────────────────────────────────────

def calculate_all(raw_inputs, demand_rows, active_row_idx):
    """
    Main calculation entry. Takes raw inputs dict, list of demand dicts,
    and active row index. Returns complete results for rendering.
    """
    if raw_inputs.get("secType") == "CIRCULAR":
        import circ_engine  # lazy: circ_engine imports calc_engine
        return circ_engine.calculate_all_circ(raw_inputs, demand_rows, active_row_idx)

    I = dict(raw_inputs)
    derive_constants(I)

    # Auto-calculated values to return to UI
    Ec = I["Ec"]
    fpy = I["fpy"]

    # Get active demand row
    dr = demand_rows[active_row_idx] if active_row_idx < len(demand_rows) else demand_rows[0]
    Pu = dr.get("Pu", 0)
    Mu = dr.get("Mu", 0)
    Vu = dr.get("Vu", 0)
    Tu = dr.get("Tu", 0)
    Vp = vp_effective(raw_inputs, dr.get("Vp", 0))
    Ms = dr.get("Ms", 0)
    Ps = dr.get("Ps", 0)

    # Save original dp and fpe (from global inputs) for restoration
    dp_global = I["dp"]
    fpe_global = I.get("fpe", 0)

    # Per-row dp/fpe override for active row (from PT profile auto-populate)
    if "dp" in dr and dr["dp"] is not None:
        I["dp"] = dr["dp"]
    if "fpe" in dr and dr["fpe"] is not None:
        I["fpe"] = dr["fpe"]

    # Flexure
    flex = do_flexure(I, Pu, Mu, Ms, Ps)

    # Torsion threshold check (before shear, per 5.7.2.1-3 and 5.7.2.3)
    tors_thresh = compute_torsion_threshold(I, Tu)
    torsion_consider = tors_thresh["consider"]

    # Shear (torsion_consider affects sh_reqd per 5.7.2.3)
    shear = do_shear(I, flex, Pu, Mu, Vu, Tu, Vp, tors_thresh)

    # Torsion (full analysis)
    torsion = do_torsion(I, flex, shear, Pu, Mu, Vu, Tu, Vp)

    # P-M curves for demand rows (40-point): sagging and hogging
    pm_curve_sag = build_pm_curve(I, "top")
    pm_curve_hog = build_pm_curve(I, "bottom")
    # Track the actual dp/fpe used to build baseline curves
    pm_dp = I["dp"]
    pm_fpe = I.get("fpe", 0)

    # Restore global dp/fpe before row loop
    I["dp"] = dp_global
    I["fpe"] = fpe_global

    # Compute capacities for all demand rows
    row_results = []
    for dr_row in demand_rows:
        # Per-row dp/fpe override
        row_dp = dr_row.get("dp")
        row_fpe = dr_row.get("fpe")
        if row_dp is not None:
            I["dp"] = row_dp
        else:
            I["dp"] = dp_global
        if row_fpe is not None:
            I["fpe"] = row_fpe
        else:
            I["fpe"] = fpe_global

        # Rebuild P-M curves when dp or fpe changed from what was used for the baseline curves
        dp_changed = (I["dp"] != pm_dp)
        fpe_changed = (I.get("fpe", 0) != pm_fpe)
        if dp_changed or fpe_changed:
            row_pm_sag = build_pm_curve(I, "top")
            row_pm_hog = build_pm_curve(I, "bottom")
        else:
            row_pm_sag = pm_curve_sag
            row_pm_hog = pm_curve_hog

        cap = compute_row_capacities(
            I, row_pm_sag, row_pm_hog,
            dr_row.get("Pu", 0), dr_row.get("Mu", 0), dr_row.get("Vu", 0),
            dr_row.get("Tu", 0), vp_effective(raw_inputs, dr_row.get("Vp", 0)),
            dr_row.get("Ms", 0), dr_row.get("Ps", 0),
            dr_row=dr_row,
        )
        row_results.append(cap)

    # Restore global dp/fpe
    I["dp"] = dp_global
    I["fpe"] = fpe_global

    return {
        "inputs": {
            "Ec": Ec, "Es": I["Es"], "fpy": fpy,
            "wc": I.get("wc", 0.145), "K1": I.get("K1", 1.0),
            "h": I["h"], "b": I["b"], "cover": I["cover"],
            "dp": I["dp"],
            "hf_top": I.get("hf_top", 0), "hf_bot": I.get("hf_bot", 0),
            "As_top": I["As_top"], "As_bot": I["As_bot"],
            "d_top": I["d_top"], "d_bot": I["d_bot"],
            "bar_d_top": I["bar_d_top"], "bar_d_bot": I["bar_d_bot"],
            "Aps": I["Aps"],
            "isRect": I["isRect"], "bw": I["bw"],
            "hasPT": I["hasPT"], "vp_mode": I.get("vp_mode") or "beneficial",
            "ecl": I["ecl"], "etl": I["etl"], "alpha1": I["alpha1"], "beta1": I["beta1"],
            "kc": I["alpha1"],  # kc per Eq. 5.6.4.4-3 (same formula as α₁)
            "phi_v": I["phi_v"], "gamma_e": I["gamma_e"], "lam": I["lam"],
            "Ag": I["Ag"], "Ig": I["Ig"], "yb_centroid": I["yb_centroid"],
        },
        "demands": {"Pu": Pu, "Mu": Mu, "Vu": Vu, "Tu": Tu, "Vp": Vp, "Ms": Ms, "Ps": Ps},
        "flexure": flex,
        "shear": shear,
        "torsion": torsion,
        "row_results": row_results,
    }
