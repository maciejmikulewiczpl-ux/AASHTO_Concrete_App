"""RC geometry in inches. x is right of the section centreline; depth is down from the top."""
from math import acos, cos, degrees, hypot, isfinite, pi, sin, sqrt, tau

import pt_engine
from calc_engine import (BARS, _PT_LIMITS_DEFAULTS, _PT_TENS_CAPS, derive_constants,
                         fy_flex, get_phi_flex, phi_flex_overrides)
from mphi_engine import NominalConcrete, NominalSteel, _idealise_beyond_fy, _materials


def _number(value, label):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f"{label} must be a finite number.")
    return value


def _bar(size):
    if type(size) is not int or size not in BARS:
        raise ValueError(f"Unsupported reinforcing bar size: {size}")
    return BARS[size]


def section_geometry(inputs, bars=None):
    """Generate bars from existing rows or validate an explicit coordinate layout."""
    shape = inputs["secType"]
    if shape not in ("RECTANGULAR", "T-SECTION") or inputs["memberType"] != "BEAM":
        raise ValueError("Select a rectangular or I-section beam.")
    prestressed = inputs["sectionClass"] in ("PP", "CIP_PT")
    count = inputs["nStrands"]
    if type(count) is not int or count < 0 or inputs["sectionClass"] not in ("NP", "RC", "PP", "CIP_PT") or prestressed != bool(count):
        raise ValueError("Match the section class and strand count before editing the layout.")
    b = _number(inputs["b"], "Width")
    h = _number(inputs["h"], "Depth")
    cover = _number(inputs["cover"], "Cover")
    if min(b, h) <= 0 or cover < 0:
        raise ValueError("Width and depth must be positive and cover cannot be negative.")
    bw, top, bottom = b, 0, 0
    if shape == "T-SECTION":
        bw, top, bottom = (_number(inputs[k], k) for k in ("bw_input", "hf_top", "hf_bot"))
        if not 0 < bw <= b or min(top, bottom) < 0 or top + bottom >= h:
            raise ValueError("Check web width and flange depths. The web must have positive depth.")
    inset = cover + (_bar(inputs["shN"])["d"] if inputs["shear_legs"] else 0)
    strips = [(width, y, depth) for width, y, depth in
              [(b, 0, top), (bw, top, h-top-bottom), (b, h-bottom, bottom)] if depth > 0]
    area = sum(w*t for w, y, t in strips)
    cy = sum(w*t*(y+t/2) for w, y, t in strips) / area
    ix = sum(w*t**3/12 + w*t*(y+t/2-cy)**2 for w, y, t in strips)
    iy = sum(t*w**3/12 for w, y, t in strips)
    right = [(w/2, d) for w, y, t in strips for d in (y, y+t)]
    outline = right + [(-x, y) for x, y in reversed(right)]

    if bars is None:
        bars = []
        depths = {"top": [], "bot": []}
        for side in ("top", "bot"):
            rows = inputs.get("mr_rows_" + side) or [
                {"d": inputs["d_" + side], "n": inputs["nBars_" + side], "size": inputs["barN_" + side]}]
            for row in rows:
                if not row["size"] and side == "top" and not inputs.get("mr_rows_top"):
                    continue
                n = row["n"]
                if type(n) is not int or not 0 <= n <= 500:
                    raise ValueError("Each row needs an integer bar count between 0 and 500.")
                if not n:
                    continue
                d = _number(row["d"], "Row depth")
                depths[side].append(d)
                size = row["size"]
                radius = _bar(size)["d"] / 2
                width = b if d < top or d > h-bottom else bw
                edge = width/2 - inset - radius
                if edge < -1e-8:
                    raise ValueError(f"{side} row does not fit inside the cover and stirrup.")
                for i in range(n):
                    x = edge * (2*i/(n-1)-1) if n > 1 else 0
                    bars.append({"size": size, "x": x, "d": d})
        for face, sign in (("left", -1), ("right", 1)):
            spec = inputs.get("sideBars", {}).get(face, {})
            n = spec.get("n", 0)
            if type(n) is not int or not 0 <= n <= 500:
                raise ValueError(f"Enter a whole {face} bar count between 0 and 500.")
            if not n:
                continue
            if not depths["top"] or not depths["bot"]:
                raise ValueError("Side bars require both top and bottom rows. Otherwise enter coordinates.")
            start, end = max(depths["top"]), min(depths["bot"])
            edge = bw/2 - inset - _bar(spec["size"])["d"]/2
            if edge <= 0 or start >= end:
                raise ValueError(f"No room for {face} bars between the rows inside the web.")
            for i in range(1, n+1):
                bars.append({"size": spec["size"], "x": sign*edge, "d": start+(end-start)*i/(n+1)})

    issues = []
    steel = 0
    placed = []

    def place(label, x, d, radius):
        inside = any(y <= d <= y+t and abs(x) <= w/2 for w, y, t in strips)
        # Distance to the actual outline includes the re-entrant flange corners.
        clearance = min(hypot(max(min(x1, x2)-x, 0, x-max(x1, x2)),
                              max(min(y1, y2)-d, 0, d-max(y1, y2)))
                        for (x1, y1), (x2, y2) in zip(outline, outline[1:]+outline[:1]))
        if not inside or clearance + 1e-8 < inset + radius:
            issues.append(f"{label}: outside section or insufficient cover including stirrup.")
        for other, px, pd, pr in placed:
            if hypot(px-x, pd-d) + 1e-8 < pr+radius:
                issues.append(f"{other} and {label} overlap.")
                break
        placed.append((label, x, d, radius))

    for i, bar in enumerate(bars, 1):
        x, d = _number(bar["x"], "Bar x"), _number(bar["d"], "Bar depth")
        spec = _bar(bar["size"])
        steel += spec["a"]
        place(f"Bar {i}", x, d, spec["d"]/2)
    tendons = inputs.get("biaxialTendons", [])
    if not isinstance(tendons, list) or (tendons and not prestressed):
        raise ValueError("Bonded tendon groups require a prestressed section.")
    groups = []
    if prestressed:
        area_pt = _number(inputs["strand_area"], "Strand area")
        fpy = _number(inputs["fpy"], "Strand yield")
        if not (area_pt > 0 and 0 < fpy <= _number(inputs["fpu"], "Strand strength")
                and _number(inputs["Ept"], "Strand modulus") > 0):
            raise ValueError("Check strand area, modulus and yield/ultimate strengths.")
        for i, group in enumerate(tendons, 1):
            n = group["n"]
            if type(n) is not int or not 0 < n <= count:
                raise ValueError(f"Tendon {i}: enter a positive integer strand count within the total.")
            x, d = _number(group["x"], "Tendon x"), _number(group["d"], "Tendon depth")
            fpe = _number(group["fpe"], "Effective stress")
            if not 0 < fpe < fpy:
                raise ValueError(f"Tendon {i}: effective stress must be positive and below yield.")
            radius = sqrt(n*area_pt/pi)
            if inputs["sectionClass"] == "CIP_PT":
                duct = _number(inputs["ductDia"], "Duct diameter")
                if duct <= 2*radius:
                    raise ValueError(f"Tendon {i}: duct must exceed equivalent steel diameter.")
                radius = duct/2
            place(f"Tendon {i}", x, d, radius)
            groups.append(dict(n=n, x=x, d=d, fpe=fpe, area=n*area_pt, radius=radius))
        if sum(g["n"] for g in groups) != count:
            issues.append(f"Allocate exactly {count} strands across the bonded groups.")
    if not bars:
        issues.append("Add at least one reinforcing bar.")
    return dict(b=b, h=h, outline=outline, area=area, cy=cy, ix=ix, iy=iy,
                bars=bars, steel=steel, issues=issues, tendons=groups)


def _clip(outline, nx, ny, offset):
    """Intersect the section with nx*x + ny*y <= offset (gross centroid origin)."""
    points = []
    x0, y0 = outline[-1]
    s0 = nx*x0 + ny*y0 - offset
    for x, y in outline:
        s = nx*x + ny*y - offset
        if (s0 < 0 < s) or (s < 0 < s0):
            t = s0 / (s0-s)
            points.append((x0 + t*(x-x0), y0 + t*(y-y0)))
        if s <= 0:
            points.append((x, y))
        x0, y0, s0 = x, y, s
    return points


def _integrals(points):
    """Signed edge sums preserve both flanges even for a disconnected clipped block."""
    area = qx = qy = 0.
    if points:
        x0, y0 = points[-1]
        for x, y in points:
            cross = x0*y - x*y0
            area += cross
            qx += (x0+x)*cross
            qy += (y0+y)*cross
            x0, y0 = x, y
    return area/2, qx/6, qy/6


def _solve_plane(matrix, loads):
    """Solve the three equilibrium equations with pivoting."""
    rows = [row + [value] for row, value in zip(matrix, loads)]
    for i in range(3):
        pivot = max(range(i, 3), key=lambda j: abs(rows[j][i]))
        rows[i], rows[pivot] = rows[pivot], rows[i]
        scale = rows[i][i]
        if abs(scale) < 1e-10:
            raise ValueError("Singular cracked section. Check the bar layout and service loads.")
        rows[i] = [v/scale for v in rows[i]]
        for j in range(3):
            if j != i:
                rows[j] = [a-rows[j][i]*b for a, b in zip(rows[j], rows[i])]
    return [row[-1] for row in rows]


def _bar_segment(radius, offset):
    """Area and signed first moment along the strain normal for a cut circular bar."""
    half_chord = sqrt(max(0., radius*radius-offset*offset))
    return (radius*radius*acos(-offset/radius) + offset*half_chord,
            -2*half_chord**3/3)


def prepare_profile(inputs, bars, losses):
    """Compute the common CIP loss profile once per request, then resolve local layouts."""
    if inputs["sectionClass"] != "CIP_PT" or inputs["pt_flags"].get("bonded") is not True:
        raise ValueError("Profile import requires bonded CIP post-tensioning.")
    if not losses:
        raise ValueError("Complete the PT profile and loss inputs for station rows.")
    for key in ("fpj", "mu", "kappa", "delta_set", "Msw", "Eci", "H", "fci"):
        _number(losses[key], key)
    if losses["Msw"] != 0:
        raise ValueError("Cannot import a self-weight loss reference. Enter zero-load group stresses manually.")
    if (losses["jack_end"] not in ("left", "right", "both") or
            not 0 < losses["fpj"] < inputs["fpy"] or not 0 < losses["fci"] <= inputs["fc"] or
            losses["Eci"] <= 0 or not 0 <= losses["H"] <= 100 or
            min(losses["mu"], losses["kappa"], losses["delta_set"]) < 0):
        raise ValueError("Check jacking, friction, seating, humidity and concrete inputs on the PT tab.")
    groups = inputs["biaxialTendons"]
    if not groups or type(losses["N_tendons"]) is not int or losses["N_tendons"] != len(groups):
        raise ValueError("Provide one group per duct matching N tendons on the PT tab.")
    if any(type(t["n"]) is not int or t["n"]*len(groups) != inputs["nStrands"] for t in groups):
        raise ValueError("Split the section strands equally between the identical ducts.")
    if abs(sum(_number(t["x"], "Duct x") for t in groups)) > 1e-7:
        raise ValueError("The 1D loss model requires a laterally centred tendon resultant.")
    spans = losses["spans"]
    if not spans:
        raise ValueError("Add a profile parabola on the PT tab.")
    previous = None
    for span in spans:
        left, mid, right = [(_number(span["x_"+k], "Profile station"),
                             _number(span["y_"+k], "Profile depth")) for k in ("left", "mid", "right")]
        if not left[0] < mid[0] < right[0] or (previous and previous != left):
            raise ValueError("Use continuous parabolas with increasing left, middle and right stations.")
        if any(not 0 < point[1] < inputs["h"] for point in (left, mid, right)):
            raise ValueError("Profile depths must lie inside the section.")
        previous = right
    # Depth and stress can be blank in the editor before import.
    g = section_geometry(dict(inputs, biaxialTendons=[]), bars)
    args = dict(losses, Ag=g["area"], Ig=g["ix"], yb=g["cy"], h_section=g["h"],
                Ep=inputs["Ept"], Aps=inputs["strand_area"]*inputs["nStrands"])
    result = pt_engine.compute_full_profile(args)
    summary = result["loss_summary"]

    def at_station(station):
        _number(station, "Station in ft")
        if not spans[0]["x_left"] <= station <= spans[-1]["x_right"]:
            raise ValueError("Station lies outside the PT profile.")
        local = pt_engine.section_props_at(result["profile"], station, g["cy"])
        updated = [dict(n=t["n"], x=t["x"], d=local["dp"], fpe=local["fpe"]) for t in groups]
        checked = section_geometry(dict(inputs, biaxialTendons=updated), bars)
        if checked["issues"]:
            raise ValueError("At this station: " + checked["issues"][0])
        return dict(groups=updated, station=station, angle=local["theta_deg"], fpi=local["fpi"],
                    fpj=args["fpj"], shortening=summary["elastic_shortening"], long_term=summary["time_dependent"])

    return at_station


PT_STAGES = ("temporary", "service_I_sust", "service_I_full", "service_III")


def _gross_stresses(outline, area, ix, iy, p, m2, m3):
    return [p/area + m2*x/iy + m3*y/ix for x, y in outline]


def pt_fibre_check(inputs, geometry, stage, p, m2, m3):
    """Gross, uncracked nonsegmental section; external loads exclude prestress."""
    if geometry["issues"]:
        raise ValueError("Resolve the bar layout first: " + geometry["issues"][0])
    if inputs.get("codeEdition") not in ("FED", "AASHTO"):
        raise ValueError("Select Federal AASHTO for biaxial 5.9.2.3 concrete stress checks.")
    flags = inputs.get("pt_flags") or {}
    if not geometry["tendons"] or flags.get("bonded") is not True:
        raise ValueError("Select bonded prestress and apply tendon groups.")
    for value in (p, m2, m3):
        _number(value, "External demand")
    fc = _number(inputs["fc"], "Concrete strength")
    lam = _number(inputs["lam"], "Lightweight factor")
    if not 0 < fc <= 15 or not 0 < lam <= 1:
        raise ValueError("Check concrete strength (up to 15 ksi) and lightweight factor.")
    lim = _PT_LIMITS_DEFAULTS
    compression = tension = None
    if stage == "temporary":
        if inputs["sectionClass"] != "PP":
            raise ValueError("Transfer is limited to precast pretensioned sections.")
        fci = _number(inputs.get("fci"), "Transfer concrete strength")
        if not 0 < fci <= fc:
            raise ValueError("Transfer concrete strength must be positive and at most f'c.")
        compression = lim["kc_xfr_gen"]*fci
        tension = min(lim["kt_xfr_plain"]*lam*sqrt(fci), _PT_TENS_CAPS["kt_xfr_plain"])
        basis = f"5.9.2.3.1 general / other areas; f'ci {fci:g} ksi"
    elif stage == "service_I_sust":
        compression = lim["kc_srv1_sust"]*fc
        basis = "5.9.2.3.2a permanent"
    elif stage == "service_I_full":
        phi_w = _number(flags.get("phi_w"), "Web reduction factor")
        if not 0 < phi_w <= 1:
            raise ValueError("Web reduction factor must be above zero and at most 1.")
        compression = lim["kc_srv1_full"]*phi_w*fc
        basis = f"5.9.2.3.2a total; phi_w {phi_w:g}"
    elif stage == "service_III":
        exposure = flags.get("srv3_tens_case")
        if exposure not in ("moderate", "severe"):
            raise ValueError("Select moderate or severe exposure for bonded Service III.")
        key = "kt_srv3_sev" if exposure == "severe" else "kt_srv3_mod"
        tension = min(lim[key]*lam*sqrt(fc), _PT_TENS_CAPS[key])
        basis = f"5.9.2.3.2b {exposure}"
    else:
        raise ValueError("Unknown prestress stage.")

    cy = geometry["cy"]
    stresses = []
    for i, group in enumerate(geometry["tendons"]):
        stress = group["fpe"]
        if stage == "temporary":
            stress = _number(inputs["biaxialTendons"][i].get("fpi"), f"Group {i+1} transfer stress")
            if not 0 < stress < inputs["fpy"]:
                raise ValueError(f"Group {i+1}: transfer stress must be positive and below yield.")
        stresses.append(stress)
        force = group["area"]*stress
        p -= force
        m2 -= force*group["x"]
        m3 -= force*(group["d"]-cy)
    outline = [(x, d-cy) for x,d in geometry["outline"]]
    gross = _gross_stresses(outline, geometry["area"], geometry["ix"], geometry["iy"], p, m2, m3)
    checks = []
    for side, value, limit in (("Compression", min(gross), compression), ("Tension", max(gross), tension)):
        if limit is not None:
            x, depth = geometry["outline"][gross.index(value)]
            demand = max(0., -value if side == "Compression" else value)
            checks.append(dict(side=side, stress=value, x=x, depth=depth, limit=limit, ratio=demand/limit))
    return dict(fibres=checks, basis=basis, applied=stresses, ratio=max(c["ratio"] for c in checks))


class FlexuralSection:
    """Tension positive; positive M2 tensions the right side, M3 the bottom."""

    def __init__(self, inputs, bars):
        g = section_geometry(inputs, bars)
        if g["issues"]:
            raise ValueError("Resolve the bar layout first: " + g["issues"][0])
        material = derive_constants(dict(inputs))
        self.material = material
        self.area, self.ix, self.iy, self.cy = g["area"], g["ix"], g["iy"], g["cy"]
        self.sizes = [bar["size"] for bar in g["bars"]]
        self.outline = [(x, d-g["cy"]) for x, d in g["outline"]]
        self.bars = [(bar["x"], bar["d"]-g["cy"], BARS[bar["size"]]["a"]) for bar in g["bars"]]
        self.block_basis = inputs.get("biaxialBlock", "gross")
        if self.block_basis not in ("gross", "net"):
            raise ValueError("Choose gross or net concrete block.")
        self.radii = [sqrt(a/pi) for _, _, a in self.bars]
        self.tendons = [(t["x"], t["d"]-self.cy, t["area"], t["fpe"]) for t in g["tendons"]]
        self.ep, self.fpy = material["Ept"], material["fpy"]
        self.fy = fy_flex(material)
        self.es = material["Es"]
        self.ec = material["Ec"]
        self.fc = material["fc"]
        self.specified_fy = material["fy_long"]
        self.beta = material["beta1"]
        self.stress = material["alpha1"] * material["fc"]
        self.ecl, self.etl = material["ecl"], material["etl"]
        self.code, self.kind = material["codeEdition"], material["sectionClass"]
        self.overrides = phi_flex_overrides(material)
        for value in (self.fy, self.specified_fy, self.es, self.ec, self.fc,
                      self.stress, self.beta, self.ecl, self.etl):
            if _number(value, "Material property") <= 0:
                raise ValueError("Strength, modulus, strain limits and stress block factors must be positive.")
        if self.ecl >= self.etl or not 0 < self.phi(0) <= self.phi(self.etl) <= 1:
            raise ValueError("Check strain limits and compression/tension resistance factors.")
        self.preload = [0., 0., 0.]
        self.initial = []
        if self.tendons:
            # At zero external load, impose the specified effective forces on the
            # remaining section. Bonded increments start from that equilibrated plane.
            self.preload = self._prestress([t[3] for t in self.tendons])
            e, a, b = self._service_plane([0., 0., 0.], reference=True)
            self.initial = [fpe-self.ep*(e+a*x+b*y) for x, y, _, fpe in self.tendons]
            if any(not 0 < f < self.fpy for f in self.initial):
                raise ValueError("Implied strand preload is outside the elastic range.")
            if max(abs(e+a*x+b*y)*self.es for x,y,_ in self.bars) >= self.specified_fy or \
                    -self.ec*min(e+a*x+b*y for x,y in self.outline) >= self.fc:
                raise ValueError("Prestress alone exceeds the elastic section range.")
            self.preload = self._prestress(self.initial)
        self.reinforcement = [(x, y, a, r, self.es, self.fy, 0.)
                              for (x,y,a), r in zip(self.bars, self.radii)]
        self.reinforcement.extend((x,y,a,sqrt(a/pi),self.ep,self.fpy,f)
                                  for (x,y,a,_),f in zip(self.tendons,self.initial))
        aps = sum(t[2] for t in self.tendons)
        reduction = sum(area*(fpe-.003*self.ep) for x, y, area, fpe in self.tendons)
        self.pmin = -.8*self.phi(0)*(self.stress*(g["area"]-g["steel"]-aps)+self.fy*g["steel"]-reduction)
        self.pmax = self.phi(self.etl)*(self.fy*g["steel"]+self.fpy*aps)
        if self.pmin >= 0:
            raise ValueError("No axial compression capacity for this prestress layout.")

    def _prestress(self, stresses):
        p = m2 = m3 = 0.
        for (x, y, area, _), stress in zip(self.tendons, stresses):
            force = area*stress
            p += force
            m2 += force*x
            m3 += force*y
        return [p, m2, m3]

    def phi(self, strain):
        return get_phi_flex(self.code, self.kind, max(0., strain), self.ecl, self.etl, *self.overrides)

    def _stiffness(self, plane, reference=False):
        """Integrate Ec*[1,x,y] outer product over the compressed concrete polygon."""
        e, k2, k3 = plane
        points = _clip(self.outline, k2, k3, -e)
        area, qx, qy = _integrals(points)
        xx = yy = xy = 0.
        if points:
            u, v = points[-1]
            for x, y in points:
                cross = u*y - x*v
                xx += cross*(u*u + u*x + x*x)/12
                yy += cross*(v*v + v*y + y*y)/12
                xy += cross*(2*u*v + u*y + x*v + 2*x*y)/24
                u, v = x, y
        matrix = [[area, qx, qy], [qx, xx, xy], [qy, xy, yy]]
        matrix = [[self.ec*a for a in row] for row in matrix]
        reinforcement = [(x,y,a,self.es) for x,y,a in self.bars]
        reinforcement.extend((x,y,a,0. if reference else self.ep) for x,y,a,_ in self.tendons)
        for x, y, a, modulus in reinforcement:
            weight = a*(modulus - (self.ec if e+k2*x+k3*y <= 0 else 0))
            for i, r in enumerate((1, x, y)):
                for j, s in enumerate((1, x, y)):
                    matrix[i][j] += weight*r*s
        return matrix

    def _service_plane(self, loads, reference=False):
        loads = [value-bias for value,bias in zip(loads,self.preload)]
        plane = [0., 0., 0.]
        for _ in range(50):
            matrix = self._stiffness(plane, reference)
            residual = [sum(a*b for a, b in zip(row, plane))-load for row, load in zip(matrix, loads)]
            if all(abs(err) < 1e-8*max(1, abs(load)) for err, load in zip(residual, loads)):
                return plane
            plane = _solve_plane(matrix, loads)
        raise ValueError("Cracked service equilibrium did not converge.")

    def service(self, ps, m2, m3):
        """Constant axial force and proportional signed moments, no tensile concrete."""
        for value in (ps, m2, m3):
            _number(value, "Service demand")
        lam = _number(self.material["lam"], "Lightweight concrete factor")
        if lam <= 0:
            raise ValueError("Lightweight concrete factor must be positive.")
        threshold = .8*.24*lam*sqrt(self.fc)
        p0, a0, b0 = self._prestress([t[3] for t in self.tendons])
        gross = _gross_stresses(self.outline, self.area, self.ix, self.iy, ps-p0, m2-a0, m3-b0)
        peak = max(gross)
        x_peak, y_peak = self.outline[gross.index(peak)]
        length = hypot(m2, m3)
        base = self._service_plane([ps, 0., 0.])
        curve = []
        for i in range(21 if length else 1):
            t = i/20
            e, k2, k3 = self._service_plane([ps, t*m2, t*m3]) if i else base
            strains = [e+k2*x+k3*y for x, y, _ in self.bars]
            stresses = [self.es*s for s in strains]
            fps = [f+self.ep*(e+k2*x+k3*y) for (x,y,_,_),f in zip(self.tendons,self.initial)]
            if any(not 0 < f < self.fpy for f in fps):
                raise ValueError("A service tendon loses tension or reaches yield.")
            compression = max(0., -self.ec*min(e+k2*x+k3*y for x, y in self.outline))
            if max(map(abs, stresses)) >= self.specified_fy or compression >= self.fc:
                raise ValueError(f"Elastic preview exceeds steel yield or concrete strength at "
                                 f"{t*100:.0f}% of the entered moment. Reduce the service demand.")
            # Axial load alone can curve an asymmetric cage. Subtract that initial curvature.
            dk = ((k2-base[1])*m2 + (k3-base[2])*m3)/length if i else 0.
            if i and dk <= 0:
                raise ValueError("Nonpositive directional curvature increment.")
            curve.append(dict(moment=t*length, curvature=dk, ei=t*length/dk if i else None))
        tensile = max(0., max(stresses))
        governing = stresses.index(tensile)+1 if tensile else None
        limit = .6*self.specified_fy
        return dict(curve=curve, ec=self.ec, k2=k2, k3=k3, strain=e, strains=strains, stresses=stresses,
                    gross_peak=peak, peak_x=x_peak, peak_depth=y_peak+self.cy,
                    threshold=threshold, crack_applies=peak > threshold,
                    tensile=tensile, bar=governing, steel_limit=limit, fps=fps, initial=self.initial,
                    steel_compression=max(0., -min(stresses)),
                    compressed=_clip(self.outline, k2, k3, -e),
                    compression=compression, ieff=curve[-1]["ei"]/self.ec if length else None)

    def state(self, angle, c):
        """Whitney block with optional removal of concrete occupied by reinforcement."""
        if c <= 0:
            raise ValueError("Neutral axis depth must be positive.")
        nx, ny = sin(angle), cos(angle)
        edge = min(nx*x + ny*y for x, y in self.outline)
        block = _clip(self.outline, nx, ny, edge + self.beta*c)
        area, qx, qy = _integrals(block)
        p, m2, m3 = -self.stress*area, -self.stress*qx, -self.stress*qy
        et = 0.
        displaced = 0.
        for x, y, a, radius, modulus, strength, preload in self.reinforcement:
            depth = nx*x + ny*y - edge
            strain = .003*(depth/c - 1)
            et = max(et, strain)
            force = a*max(-strength, min(strength, preload+modulus*strain))
            if self.block_basis == "net":
                offset = self.beta*c-depth
                if offset > -radius:
                    # Continuous overlap avoids jumps in axial equilibrium at bar crossings.
                    removed, q = (a, 0.) if offset >= radius else _bar_segment(radius, offset)
                    displaced += removed
                    force += self.stress*removed
                    m2 += self.stress*q*nx
                    m3 += self.stress*q*ny
            p += force
            m2 += x*force
            m3 += y*force
        phi = self.phi(et)
        return dict(p=phi*p, m2=phi*m2, m3=phi*m3, phi=phi, et=et,
                    c=c, angle=angle, edge=edge, displaced=displaced)

    def nonlinear(self, p, m2, m3):
        return _CurvaturePath(self, p, m2, m3).trace()

    def seismic(self, p, m2, m3):
        if self.tendons:
            raise ValueError("SGS curves do not support prestressing.")
        return _SeismicPath(self, p, m2, m3).trace()

    def at_load(self, angle, pu, *, plot=False):
        projections = [sin(angle)*x + cos(angle)*y for x, y in self.outline]
        lo, hi = 0., (max(projections)-min(projections))/self.beta
        for _ in range(8):
            upper = self.state(angle, hi)["p"]
            if upper <= pu:
                break
            hi *= 2
        else:
            raise ValueError("No axial equilibrium for this compression demand.")
        lower = self.pmax
        for i in range(48):
            c = (lo+hi)/2
            if plot and i < 12 and i % 4:
                c = lo+(hi-lo)*(lower-pu)/(lower-upper)
            point = self.state(angle, c)
            if abs(point["p"]-pu) < 1e-7:
                return point
            if point["p"] > pu:
                lo, lower = c, point["p"]
            else:
                hi, upper = c, point["p"]
        raise ValueError("Axial equilibrium did not converge.")

    def _plane_hits(self, ring, evaluate, m2, m3, *, plot=False):
        """Use the ring only to bracket angles; every hit must satisfy equilibrium."""
        length = hypot(m2, m3)
        if not length:
            return
        ux, uy = m2/length, m3/length

        def cross(pt):
            return ux*pt["m3"] - uy*pt["m2"]

        for left, right in zip(ring, ring[1:]+ring[:1]):
            low, high = cross(left), cross(right)
            if (low > 0) == (high > 0):
                continue
            lo, hi = left["angle"], right["angle"] or tau
            for i in range(36):
                # Accelerate display-only solves, retaining bisection for hard corners.
                mid = lo+(hi-lo)*low/(low-high) if plot and i < 8 else (lo+hi)/2
                pt = evaluate(mid)
                residual = cross(pt)
                if abs(residual) < 1e-6:
                    break
                if (low > 0) == (residual > 0):
                    lo, low = mid, residual
                else:
                    hi, high = mid, residual
            if abs(cross(pt)) > 1e-4:
                raise ValueError("Moment direction did not converge.")
            yield ux*pt["m2"] + uy*pt["m3"], pt

    def _intersection(self, ring, evaluate, m2, m3):
        """Solve for the neutral axis giving the demand moment direction, not its normal."""
        hits = [pt for moment, pt in self._plane_hits(ring, evaluate, m2, m3) if moment > 0]
        if len(hits) != 1:
            raise ValueError("No unique radial resistance on this axial slice.")
        return hits[0]

    def _diagram_state(self, pt):
        nx, ny = sin(pt["angle"]), cos(pt["angle"])
        edge, c = pt["edge"], pt["c"]
        strains = [.003*((nx*x+ny*y-edge)/c-1) for x, y, *_ in self.reinforcement]
        stresses = [max(-fy, min(fy, preload+modulus*e))
                    for e, (_, _, _, _, modulus, fy, preload) in zip(strains, self.reinforcement)]
        n = len(self.bars)
        return dict(pt, degrees=degrees(pt["angle"]) % 360, strains=strains[:n],
                    stresses=stresses[:n], fps=stresses[n:], initial=self.initial,
                    compressed=_clip(self.outline, nx, ny, edge+c),
                    block=_clip(self.outline, nx, ny, edge+self.beta*c))

    def _hand_calculation(self, pt, pu, m2, m3):
        """Expand a converged diagram state without rerunning the equilibrium search."""
        name = pt.get("name", "Resistance at Pu")
        nx, ny = sin(pt["angle"]), cos(pt["angle"])
        c, edge, phi = pt["c"], pt["edge"], pt["phi"]
        depths = [nx*x+ny*y-edge for x, y, *_ in self.reinforcement]
        dt = max(depths)
        lines = [name + " | in, kip, kip-in, ksi | tension positive | rounded for display"]
        if pt.get("outside_cap"):
            lines.append("REFERENCE ONLY: outside the axial compression cap. Not a design resistance.")
        lines.extend([
            f"Demand direction: Mx = {m3:.3f}, My = {m2:.3f}. Solve for zero transverse moment.",
            f"NA = {(-pt['degrees']) % 180:.3f}° clockwise from +x. Strain normal n = ({nx:.6f}, {ny:.6f}).",
            f"1. Project from the compression edge. x = bar x, y = depth from top − {self.cy:.4f}.",
            f"d = {nx:.6f} × x + ({ny:.6f}) × y − ({edge:.5f}); dt = max(d) = {dt:.5f}."
        ])
        if name == "Compression cap":
            steel = sum(a for _, _, a in self.bars)
            aps = sum(t[2] for t in self.tendons)
            reduction = sum(a*(fpe-.003*self.ep) for _, _, a, fpe in self.tendons)
            lines.append(f"Target Pr = −0.8 × {self.phi(0):.4f} × [{self.stress:.4f} × "
                         f"({self.area:.4f} − {steel:.4f} − {aps:.4f}) + {self.fy:.3f} × {steel:.4f}"
                         f" − ({reduction:.4f})] = {self.pmin:.4f}.")
        elif name in ("Zero tension", "Balanced", "Tension controlled"):
            lines.append(f"c = 0.003 × {dt:.5f} / (0.003 + {pt['et']:.7f}) = {c:.5f}.")
        else:
            lines.append(f"Target Pr = {0 if name == 'Pure flexure' else pu:.4f}.")
        lines.extend([f"Solved c = {c:.5f}; a = β1 × c = {self.beta:.4f} × {c:.5f} = {self.beta*c:.5f}.",
                      f"\n2. Whitney block ({self.block_basis}). Clip outline at d ≤ a."])
        area, qx, qy = _integrals(pt["block"])
        lines.append(f"Polygon area = {area:.5f} in²; ∫x dA = {qx:.5f}, ∫y dA = {qy:.5f} in³.")
        if self.block_basis == "net":
            for depth, (x, y, a, radius, *_) in zip(depths, self.reinforcement):
                offset = self.beta*c-depth
                if offset > -radius:
                    removed, q = (a, 0.) if offset >= radius else _bar_segment(radius, offset)
                    qx -= x*removed+nx*q
                    qy -= y*removed+ny*q
            area -= pt["displaced"]
            lines.append(f"Subtract steel overlap {pt['displaced']:.5f} in² including partial segments."
                         f" Net area = {area:.5f}, ∫x dA = {qx:.5f}, ∫y dA = {qy:.5f}.")
        pc, mx, my = -self.stress*area, -self.stress*qy, -self.stress*qx
        lines.extend([f"C = −{self.stress:.4f} × {area:.5f} = {pc:.4f} kip.",
                      f"Concrete Mx = −{self.stress:.4f} × ({qy:.5f}) = {mx:.4f}; "
                      f"My = −{self.stress:.4f} × ({qx:.5f}) = {my:.4f}.",
                      "\n3. Steel. ε = 0.003 × (d/c − 1); f = preload + E × ε, limited to ±yield.",
                      "Force F = A × f; Mx = F × y; My = F × x."])
        ps = sx = sy = 0.
        for i, (depth, bar, stress) in enumerate(zip(depths, self.reinforcement, pt["stresses"]+pt["fps"])):
            x, y, area, _, modulus, strength, preload = bar
            label = f"Bar {i+1} (#{self.sizes[i]})" if i < len(self.bars) else f"Tendon group {i+1-len(self.bars)}"
            strain = .003*(depth/c-1)
            force = stress*area
            ps += force
            sx += force*y
            sy += force*x
            lines.extend([f"{label}: x = {x:.4f}, y = {y:.4f}; ε = 0.003 × ({depth:.5f}/{c:.5f} − 1) = {strain:.7f}",
                          f"  f = {preload:.4f} + {modulus:.1f} × ({strain:.7f}), limited to ±{strength:.2f} → {stress:.4f}",
                          f"  F = {area:.5f} × ({stress:.4f}) = {force:.4f}; Mx = {force*y:.4f}; My = {force*x:.4f}"])
        lo, hi = self.phi(0), self.phi(self.etl)
        lines.extend(["\n4. Nominal totals about the gross centroid (concrete + steel).",
                      f"Pn = {pc:.4f} + ({ps:.4f}) = {pc+ps:.4f}",
                      f"Mnx = {mx:.4f} + ({sx:.4f}) = {mx+sx:.4f}",
                      f"Mny = {my:.4f} + ({sy:.4f}) = {my+sy:.4f}",
                      f"Mn = √(Mnx² + Mny²) = {hypot(mx+sx, my+sy):.4f}",
                      "\n5. Resistance factor and factored result.",
                      f"εt = max(0, 0.003 × ({dt:.5f}/{c:.5f} − 1)) = {pt['et']:.7f}",
                      f"t = ({pt['et']:.7f} − {self.ecl:.6f}) / ({self.etl:.6f} − {self.ecl:.6f}), limited to [0, 1].",
                      f"φ = {lo:.4f} + ({hi:.4f} − {lo:.4f}) × t = {phi:.6f}",
                      f"Pr = φ × Pn = {pt['p']:.4f}; Mrx = φ × Mnx = {pt['m3']:.4f}; Mry = φ × Mny = {pt['m2']:.4f}."])
        mr, demand = hypot(pt["m3"], pt["m2"]), hypot(m3, m2)
        lines.append(f"Mr = √(Mrx² + Mry²) = {mr:.4f} kip-in.")
        lines.append(f"Transverse moment = (My × Mrx − Mx × Mry) / |M| = {(m2*pt['m3']-m3*pt['m2'])/demand:.3e} kip-in.")
        if "name" not in pt:
            lines.append(f"D/C = √(Mx² + My²) / Mr = {demand:.4f} / {mr:.4f} = {demand/mr:.6f}")
        return "\n".join(lines)

    def _key_points(self, angles, m2, m3):
        points = []
        for name, target in (("Compression cap", self.pmin), ("Zero tension", 0.),
                             ("Balanced", self.ecl), ("Tension controlled", self.etl),
                             ("Pure flexure", None)):
            def evaluate(angle):
                if target is None or target < 0:
                    return self.at_load(angle, target or 0.)
                nx, ny = sin(angle), cos(angle)
                edge = min(nx*x+ny*y for x, y in self.outline)
                dt = max(nx*x+ny*y for x, y, *_ in self.reinforcement)-edge
                return self.state(angle, dt*.003/(.003+target))

            try:
                pt = self._intersection([evaluate(a) for a in angles], evaluate, m2, m3)
                points.append(dict(name=name, outside_cap=pt["p"] < self.pmin-1e-6,
                                   **self._diagram_state(pt)))
            except ValueError as exc:
                points.append(dict(name=name, error=str(exc)))
        return points

    def interaction(self, pu, m2, m3, *, diagrams=True):
        for value in (pu, m2, m3):
            _number(value, "Demand")
        if not self.pmin <= pu < self.pmax:
            raise ValueError(f"Pu must be at least {self.pmin:.3f} kip and below {self.pmax:.3f} kip. "
                             "The pure tension endpoint has no interaction contour.")
        angles = [tau*i/72 for i in range(72)]
        ring = [self.at_load(angle, pu) for angle in angles]
        contour = [(pt["m2"], pt["m3"]) for pt in ring]
        # An eccentric cage can exclude the origin at high axial tension. A radial D/C
        # then has no reliable interpretation, even when the demand is inside the slice.
        crossings = sum((y > 0) != (v > 0) and x + (u-x)*y/(y-v) > 0
                        for (x, y), (u, v) in zip(contour, contour[1:]+contour[:1]))
        result = dict(contour=contour, pmin=self.pmin, pmax=self.pmax, point=None,
                      dc=None, message="", fy=self.fy, beta=self.beta, stress=self.stress,
                      block_basis=self.block_basis)
        if not crossings % 2:
            result["message"] = "Zero moment lies outside the slice. No radial D/C for this eccentric cage."
        elif not hypot(m2, m3):
            result["message"] = "Axial load only. Enter a nonzero moment to define the bending direction."
        else:
            pt = self._intersection(ring, lambda a: self.at_load(a, pu), m2, m3)
            result["dc"] = hypot(m2, m3)/hypot(pt["m2"], pt["m3"])
            result["point"] = self._diagram_state(pt)
        if not diagrams:
            return result
        surface, cut = [], []

        def solve_level(level, draw_ring=False):
            def evaluate(angle):
                return self.at_load(angle, level, plot=True)

            samples = [evaluate(angle) for angle in angles[::2]]
            if draw_ring:
                surface.append([level, [(s["m2"], s["m3"]) for s in samples]])
            if result["point"]:
                hits = sorted(m for m, _ in self._plane_hits(samples, evaluate, m2, m3, plot=True))
                # Do not draw a radial capacity through eccentric or ambiguous slices.
                if len(hits) == 2 and hits[0] < 0 < hits[1]:
                    return level, *hits
            return level, None, None

        def refine_tension(left, right, depth=0):
            # Near the tension tip a straight chord can miss a sharp change in slope.
            if depth == 5 or left[2] is None:
                return
            mid = solve_level((left[0]+right[0])/2)
            if mid[2] is None or right[2] is None or abs(mid[2]-(left[2]+right[2])/2) > .002*mid[2]:
                refine_tension(left, mid, depth+1)
                cut.append(mid)
                refine_tension(mid, right, depth+1)

        for i in range(-32, 20, 1 if result["point"] else 4):
            level = self.pmin*(-i/32) if i < 0 else self.pmax*(i/20)
            row = solve_level(level, draw_ring=i % 4 == 0)
            if result["point"]:
                if i >= 16:
                    refine_tension(cut[-1], row)
                cut.append(row)
        tip = [self.phi(self.etl)*sum(bar[j]*bar[2]*bar[5] for bar in self.reinforcement) for j in (0, 1)]
        surface.append([self.pmax, [tip]*len(angles[::2])])
        result["surface"] = surface
        if cut:
            centred = hypot(*tip) < 1e-8
            end = (self.pmax, 0., 0.) if centred else (self.pmax, None, None)
            refine_tension(cut[-1], end)
            cut.append(end)
        result["cut"] = cut
        if result["point"]:
            result["key_points"] = self._key_points(angles, m2, m3)
            result["calculations"] = [self._hand_calculation(q, pu, m2, m3) if "error" not in q else None
                                      for q in [result["point"], *result["key_points"]]]
        return result


class _CurvaturePath:
    """Control projected curvature, enforcing axial load and zero transverse moment."""

    def __init__(self, section, p, m2, m3):
        for value in (p, m2, m3):
            _number(value, "Curve input")
        length = hypot(m2, m3)
        if not length:
            raise ValueError("Enter a nonzero moment to set the curve direction.")
        self.s, self.p = section, p
        self.u, self.v = m2/length, m3/length
        self.concrete = NominalConcrete(section.fc, section.ec, 0, tension=False)
        self.steel = NominalSteel(section.specified_fy, section.es)
        self.steels = [self.steel]*len(section.bars)
        self.yield_strain = self.steel.eps_y
        self.steel_limits = [self.steel.eps_limit]*len(section.bars)
        self.concrete_limit = self.concrete.eps_cu
        self.limit_outline = section.outline
        self.ec = section.ec
        self.depth = max(hypot(x, y) for x, y in section.outline)
        self.offsets = []
        if section.tendons:
            # Hold fpe fixed while equilibrating the nonlinear zero-load reference.
            self.p = 0.
            e, a, b = self.solve(section._service_plane([0., 0., 0.]))
            self.p = p
            if (min(e+a*x+b*y for x,y in section.outline) <= -self.concrete_limit or
                    max(abs(e+a*x+b*y) for x,y,_ in section.bars) >= self.yield_strain):
                raise ValueError("Prestress alone reaches a nonlinear material limit.")
            self.offsets = [fpe-section.ep*(e+a*x+b*y) for x,y,_,fpe in section.tendons]
            if any(not 0 < f < section.fpy for f in self.offsets):
                raise ValueError("Nonlinear strand preload is outside the elastic range.")

    def strand_stresses(self, plane):
        if not self.offsets:
            return [t[3] for t in self.s.tendons]
        e, a, b = plane
        return [f+self.s.ep*(e+a*x+b*y) for f,(x,y,_,_) in zip(self.offsets,self.s.tendons)]

    def forces(self, plane):
        e, k2, k3 = plane
        conc = self.concrete
        compressed = _clip(self.s.outline, k2, k3, -e)
        regions = [compressed]
        if compressed and min(e+k2*x+k3*y for x, y in compressed) < -conc.eps0:
            regions = [_clip(compressed, k2, k3, -e-conc.eps0),
                       _clip(compressed, -k2, -k3, e+conc.eps0)]
        p = m2 = m3 = 0.
        for polygon in regions:
            if len(polygon) < 3:
                continue
            # Signed triangle fan and cubic-exact quadrature. Use the first vertex
            # so all evaluation strains stay on the same material branch.
            ax, ay = polygon[0]
            for (bx, by), (cx, cy) in zip(polygon[1:], polygon[2:]):
                area = ((bx-ax)*(cy-ay)-(by-ay)*(cx-ax))/2
                mx, my = (ax+bx+cx)/3, (ay+by+cy)/3
                for x, y, w in ((mx, my, -27/48),
                                (.6*mx+.4*ax, .6*my+.4*ay, 25/48),
                                (.6*mx+.4*bx, .6*my+.4*by, 25/48),
                                (.6*mx+.4*cx, .6*my+.4*cy, 25/48)):
                    f = -area*w*conc.stress(-e-k2*x-k3*y)
                    p += f
                    m2 += f*x
                    m3 += f*y
        for x, y, a in self.s.bars:
            strain = e+k2*x+k3*y
            f = a*(self.steel.stress(strain)+conc.stress(-strain))
            p += f
            m2 += f*x
            m3 += f*y
        for (x,y,area,_), stress in zip(self.s.tendons, self.strand_stresses(plane)):
            f = area*(stress+conc.stress(-e-k2*x-k3*y))
            p += f
            m2 += f*x
            m3 += f*y
        return p, m2, m3

    def solve(self, seed, target=None):
        # Scale curvature by section radius to condition the three Newton equations.
        d, u, v = self.depth, self.u, self.v
        def residual(z):
            p, a, b = self.forces((z[0], z[1]/d, z[2]/d))
            if target is None:
                return [p-self.p, a/d, b/d]
            return [p-self.p, (u*b-v*a)/d, u*z[1]+v*z[2]-target*d]

        z = [seed[0], seed[1]*d, seed[2]*d]
        for _ in range(24):
            r = residual(z)
            if max(map(abs, r)) < 1e-7 and (target is None or abs(r[2]) < 1e-13):
                return [z[0], z[1]/d, z[2]/d]
            h = 1e-9
            cols = [residual([a+h if i == j else a for i, a in enumerate(z)]) for j in range(3)]
            jac = [[(col[i]-r[i])/h for col in cols] for i in range(3)]
            delta = _solve_plane(jac, [-a for a in r])
            z = [a+b for a, b in zip(z, delta)]
        raise ValueError("Nonlinear equilibrium did not converge.")

    def point(self, k, seed):
        plane = self.solve(seed, self.initial+k)
        e, a, b = plane
        p, m2, m3 = self.forces(plane)
        moment = self.u*m2+self.v*m3
        strains = [e+a*x+b*y for x, y, _ in self.s.bars]
        compression = max(0., -min(e+a*x+b*y for x, y in self.limit_outline))
        return dict(curvature=k, moment=moment, ei=moment/k if k else None,
                    plane=plane, p=p, m2=m2, m3=m3, compression=compression,
                    fps=self.strand_stresses(plane),
                    bar_strain=max(map(abs, strains)),
                    steel_ratio=max(abs(s)/limit for s, limit in zip(strains, self.steel_limits)))

    def limit(self, pt):
        ratios = {"Concrete compression": pt["compression"]/self.concrete_limit,
                  "Steel strain": pt["steel_ratio"]}
        if pt["fps"]:
            ratios["Strand yield"] = max(pt["fps"])/self.s.fpy
            ratios["Loss of strand tension"] = 1-min(pt["fps"])/self.s.fpy
        return ratios

    def crossing(self, left, right, reached):
        for _ in range(24):
            mid = self.point((left["curvature"]+right["curvature"])/2, left["plane"])
            if reached(mid):
                right = mid
            else:
                left = mid
        return right

    def trace(self):
        base = self.solve(self.s._service_plane([self.p, 0., 0.]))
        self.initial = self.u*base[1]+self.v*base[2]
        curve = [self.point(0., base)]
        def yielded(pt):
            return pt["bar_strain"] >= self.yield_strain

        def at_limit(row):
            return max(self.limit(row).values()) >= 1

        if yielded(curve[0]) or at_limit(curve[0]):
            raise ValueError("Axial load alone reaches a material limit.")
        first = None
        step = self.yield_strain/self.depth/60
        for _ in range(400):
            prev = curve[-1]
            try:
                pt = self.point(prev["curvature"]+step, prev["plane"])
            except ValueError as exc:
                step /= 2
                if step < 1e-10/self.depth:
                    raise ValueError("Cannot trace equilibrium to a material limit.") from exc
                continue
            if pt["moment"] <= 0:
                raise ValueError("No positive moment resistance along the requested direction.")
            end = at_limit(pt)
            if end:
                pt = self.crossing(prev, pt, at_limit)
            if first is None and yielded(pt):
                first = self.crossing(prev, pt, yielded)
                curve.append(first)
            curve.append(pt)
            if end:
                break
            step *= 1.035
        else:
            raise ValueError("No material limit found within the curvature trace.")
        e, a, b = pt["plane"]
        strains = [e+a*x+b*y for x, y, _ in self.s.bars]
        limits = self.limit(pt)
        return dict(curve=curve, first=first, peak=max(curve, key=lambda row: row["moment"]),
                    end=max(limits, key=limits.__getitem__), fps=pt["fps"], initial=self.offsets,
                    strains=strains, stresses=[st.stress(x) for st, x in zip(self.steels, strains)],
                    compressed=_clip(self.s.outline, a, b, -e), ec=self.ec)


_GAUSS = ((0., .568888888888889), (-.538469310105683, .478628670499366),
          (.538469310105683, .478628670499366), (-.906179845938664, .236926885056189),
          (.906179845938664, .236926885056189))


def _rectangle_forces(plane, w, h, material, breaks):
    """Integrate constant-strain chords of a rectangle of half-dimensions w, h."""
    e, a, b = plane
    if not a and not b:
        return -4*w*h*material.stress(-e), 0., 0.
    swap = abs(b) > abs(a)
    if swap:
        a, b, w, h = b, a, h, w
    # t = x + slope*y. Split at corners and material transitions; integrate
    # each chord's uniform stress at its exact midpoint for both first moments.
    slope = b/a
    reach = abs(slope)*h
    edge, corner = w+reach, abs(w-reach)
    cuts = [-edge, -corner, corner, edge]
    for strain in breaks:
        t = (-strain-e)/a
        if -edge < t < edge:
            cuts.append(t)
    cuts.sort()
    p = mx = my = 0.
    for left, right in zip(cuts, cuts[1:]):
        mid, half = (left+right)/2, (right-left)/2
        if not half or e+a*mid >= 0:
            continue
        for node, weight in _GAUSS:
            t = mid+half*node
            if abs(slope) < 1e-14:
                low, high = -h, h
            else:
                low = max(-h, t/slope-w/abs(slope))
                high = min(h, t/slope+w/abs(slope))
            y = (low+high)/2
            f = -material.stress(-e-a*t)*(high-low)*weight*half
            p += f
            mx += f*(t-slope*y)
            my += f*y
    return (p, my, mx) if swap else (p, mx, my)


class _SeismicPath(_CurvaturePath):
    """SGS expected materials for a confirmed closed rectangular tie cage."""

    def __init__(self, section, p, m2, m3):
        super().__init__(section, p, m2, m3)
        mat = section.material
        if not mat["isRect"] or mat.get("closedTieConfirmed") is not True:
            raise ValueError("Confirm a closed rectangular tie cage before running SGS.")
        if mat.get("astm_spec") not in ("A615_60", "A706_60") or mat["fy_long"] != 60 or mat["fy_trans"] != 60:
            raise ValueError("SGS preview requires matching A615 or A706 Grade 60 bars and ties.")
        if mat["shear_legs"] != 2 or _number(mat["s_shear"], "Tie spacing") <= 0:
            raise ValueError("SGS preview requires a two-leg closed tie with positive spacing.")
        self.outer = (mat["b"]/2, mat["h"]/2)
        inset = mat["cover"]+mat["shBar_d"]/2
        self.core = tuple(r-inset for r in self.outer)
        w, h = self.core
        self.limit_outline = [(-w,-h), (w,-h), (w,h), (-w,h)]
        bars = [(y, area, size) for (_, y, area), size in zip(section.bars, section.sizes)]
        self.cover, self.confined, steel, self.ec, self.info = _materials(
            mat, "confined", True, True, False, False, code="sgs", longitudinal=bars)
        self.steels = [steel(n) for n in section.sizes]
        self.steel_limits = [st.eps_su_r for st in self.steels]
        self.yield_strain = self.steels[0].eps_ye
        self.concrete_limit = self.confined.eps_cu
        self.cover_breaks = (0., .002, .004, .005)
        peak = self.confined.m.eps_cc
        self.core_breaks = (0., peak/2, peak, 2*peak, 4*peak, 8*peak)

    def forces(self, plane):
        gross = _rectangle_forces(plane, *self.outer, self.cover, self.cover_breaks)
        inner = _rectangle_forces(plane, *self.core, self.cover, self.cover_breaks)
        core = _rectangle_forces(plane, *self.core, self.confined, self.core_breaks)
        p, m2, m3 = (a-b+c for a, b, c in zip(gross, inner, core))
        e, k2, k3 = plane
        for (x, y, area), st in zip(self.s.bars, self.steels):
            strain = e+k2*x+k3*y
            f = area*(st.stress(strain)+self.confined.stress(-strain))
            p += f
            m2 += f*x
            m3 += f*y
        return p, m2, m3

    def trace(self):
        result = super().trace()
        curve, first = result["curve"], result["first"]
        result.update(materials=self.info, core=self.limit_outline, ideal=None)
        if first and first["curvature"] < curve[-1]["curvature"]:
            k = [row["curvature"] for row in curve]
            m = [row["moment"] for row in curve]
            mp, ky = _idealise_beyond_fy(k, m, first["curvature"], first["moment"], k[-1])
            if not 0 < ky <= k[-1]:
                raise ValueError("SGS equal-area idealization is outside the traced range.")
            result["ideal"] = dict(mp=mp, ky=ky, ductility=k[-1]/ky)
        return result
