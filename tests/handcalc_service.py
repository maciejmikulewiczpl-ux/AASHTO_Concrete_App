"""Independent hand calculation of the service steel stress by strain compatibility (no fibre model):
elastic cracked section under axial Ps (tension +) and moment Ms about the gross centroid, plane sections,
concrete linear in compression and zero in tension, bars elastic and displacing concrete in the compression
zone. Exact integration over horizontal strips. Used by full_verification.py / deep_audit.py and the tests to
check calc_engine's crack-control fss (2026-12-09)."""


def section_strips(raw, comp_face="top"):
    """[(y0, y1, width)] from the compression face for a rectangular / I section input dict."""
    h, b = raw["h"], raw["b"]
    if raw.get("secType", "RECTANGULAR") == "RECTANGULAR":
        return [(0.0, h, b)]
    ht, hb = raw.get("hf_top", 0) or 0, raw.get("hf_bot", 0) or 0
    if comp_face == "bottom":
        ht, hb = hb, ht
    return [(0.0, ht, b), (ht, h - hb, raw.get("bw_input", b)), (h - hb, h, b)]


def strain_compat_service(strips, bars, Ms, Ps, Ec, Es):
    """strips [(y0, y1, w)], bars [(d, As)] from the compression face -> (c, kappa); steel stress at depth d
    is Es·kappa·(d − c) (tension +). None when the section is fully compressed with no solution."""
    A = sum(w * (y1 - y0) for y0, y1, w in strips)
    y_ref = sum(w * (y1 ** 2 - y0 ** 2) / 2 for y0, y1, w in strips) / A
    M_abs = abs(Ms)

    def nm(c):  # (N compression +, M about y_ref) at unit curvature
        N = Mo = 0.0
        for y0, y1, w in strips:
            yb = min(y1, c)
            if yb <= y0:
                continue
            # integral of w·Ec·(c − y) and w·Ec·(c − y)·(y_ref − y) over y0..yb
            i0, i1, i2 = yb - y0, (yb ** 2 - y0 ** 2) / 2, (yb ** 3 - y0 ** 3) / 3
            N += w * Ec * (c * i0 - i1)
            Mo += w * Ec * (c * y_ref * i0 - (c + y_ref) * i1 + i2)
        for d, As in bars:
            f = ((Es - Ec) if d < c else Es) * (c - d) * As
            N += f
            Mo += f * (y_ref - d)
        return N, Mo

    def resid(c):
        N, Mo = nm(c)
        return M_abs * N + Ps * Mo

    h = max(y1 for _, y1, _ in strips)
    grid = [h * (-3 + 0.001 * i) for i in range(1, 60000)]
    prev = (grid[0], resid(grid[0]))
    for c in grid[1:]:
        r = resid(c)
        if prev[1] * r <= 0:
            lo, hi, rlo = prev[0], c, prev[1]
            for _ in range(200):
                mid = 0.5 * (lo + hi)
                rm = resid(mid)
                if rlo * rm <= 0:
                    hi = mid
                else:
                    lo, rlo = mid, rm
            c0 = 0.5 * (lo + hi)
            Mo = nm(c0)[1]
            if Mo > 0:
                return c0, M_abs / Mo
        prev = (c, r)
    return None
