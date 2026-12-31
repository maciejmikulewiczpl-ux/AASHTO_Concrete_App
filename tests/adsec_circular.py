"""Optional circular RC benchmark: python -m tests.adsec_circular output.csv from AdSec x64.

AdSec integrates plain concrete circles. Add independently located steel forces
externally to retain the gross Whitney block and the app's bundle convention.
"""
import csv
from math import acos, cos, isfinite, pi, sin, sqrt
import sys

from tests.adsec_bonded_curves import (
    AASHTO, IAdSec, IConcrete, IDeformation, ILinearStressStrainCurve, ISection,
    ITensionCompressionCurve, curvature, inch, point, strain,
)
from Oasys.Profiles import ICircleProfile
from tests.adsec_sgs import explicit, mander, root
from tests.test_circular import circ_inputs
import circ_engine as circ
from mphi_engine import moment_curvature_section, service_strain_state


CASES = [
    ("84 single", 84, 45, 11, 7, 6, -2001.631, 13035.44577, "A615_60", {}),
    ("90 single", 90, 34, 14, 7, 5, -2043.903, 63101.33502, "A615_60", {}),
    ("48 paired", 48, 16, 9, 5, 6, -200, 8000, "A706_60",
     dict(ring2=True, bar2=8, n2=12, Dr2=30, trans_bundle=2)),
    ("48 spiral", 48, 16, 9, 5, 4, -350, -11000, "A706_60", dict(bundle1=2, trans="spiral")),
    ("36 hoops", 36, 12, 9, 5, 4, 0, 2500, "A706_60", {}),
]
BAR = {5: (.625, .31), 7: (.875, .60), 8: (1., .79), 9: (1.128, 1.),
       11: (1.41, 1.56), 14: (1.693, 2.25)}


def zero(fn, a, b):
    fa, fb = fn(a), fn(b)
    if fa*fb > 0:
        raise ArithmeticError((a, b, fa, fb))
    for _ in range(65):
        if min(abs(fa), abs(fb)) < 1e-8:
            return a if abs(fa) < abs(fb) else b
        x = a-fa*(b-a)/(fb-fa)
        if not a < x < b or _ % 5 == 4:
            x = (a+b)/2
        f = fn(x)
        if fa*f <= 0:
            b, fb = x, f
        else:
            a, fa = x, f
    if abs(fn(x)) > 1e-4:
        raise ArithmeticError(("reference residual", fn(x)))
    return x


def circle(engine, diameter, compression, tension=None):
    if tension is None:
        tension = ILinearStressStrainCurve.Create(point(0, 1))
    law = ITensionCompressionCurve.Create(tension, compression)
    model = engine.Analyse(ISection.Create(ICircleProfile.Create(inch(diameter)), IConcrete.Create(law, law)))

    def integrate(e, k):
        d = IDeformation.Create(strain(-e), curvature(-k), curvature(0))
        load = model.Serviceability.Check(d).Load
        return -load.X.KilopoundsForce, -load.YY.KilopoundForceInches
    return integrate


def steel(e, ultimate, hardening):
    if abs(e) <= hardening:
        return max(-68, min(68, 29000*e))
    stress = 95-27*((ultimate-abs(e))/(ultimate-hardening))**2
    return stress if e > 0 else -stress


def confinement(ds, rho, spiral, clear, bars, spec):
    area = pi*ds**2/4
    ke = (1-clear/(2*ds))**(1 if spiral else 2)/(1-sum(a for _, a, _ in bars)/area)
    t = ke*rho*34/5.2
    fcc = 5.2*(2.254*sqrt(1+7.94*t)-1.254-2*t)
    peak = .002*(5*fcc/5.2-4)
    su = .12 if spec == "A706_60" else .09

    def work(e, size):
        onset = {8: .015, 9: .0125, 11: .0115, 14: .0075}[size]
        h = max(0, e-onset)
        span = su-(.03 if size > 10 else 0)-onset
        return 68*(e-34/29000)+27*h*h/span*(1-h/(3*span))

    target = rho*work(su, 8)+.017*sqrt(5.2/6.894757293)

    def balance(e):
        concrete = sum(mander(fcc, peak, e*(i+.5)/2048) for i in range(2048))*e/2048
        return concrete+sum(a*work(e, n) for _, a, n in bars)/area-target
    return fcc, peak, max(.005, root(balance, .0025, .05))


def check(stream):
    engine = IAdSec.Create(AASHTO.Edition_2017.US)
    writer = csv.writer(stream)
    writer.writerow(["Section", "Analysis", "Check", "P kip", "App", "Reference", "Difference", "Diff %"])
    for name, d, count, size, tie, s, p, ms, spec, options in CASES:
        print(name, flush=True)
        raw = circ_inputs(D=d, n1=count, bar1=size, shN=tie, s=s, fc=4, Es=29000,
                          circ_hoop_closure="hooked", astm_spec=spec, **options)
        inp = raw.copy()
        circ.derive_circular(inp)
        ec = inp["Ec"]
        radius = d/2
        db, ab = BAR[size]
        dt, tie_area = BAR[tie]
        ring = radius-2-dt-db/2
        bars = [(ring*cos(2*pi*j/count), ab*options.get("bundle1", 1), size) for j in range(count)]
        if options.get("ring2"):
            bars.extend((15*cos(2*pi*j/12), .79, 8) for j in range(12))
        for b, (y, a, n) in zip(inp["circ_bars"], bars, strict=True):
            if abs(radius-b["d_top"]-y) > 1e-8 or a != b["As"] or n != b["barN"]:
                raise AssertionError(b)

        def log(model, stage, app, ref, axial=p):
            if not isfinite(app+ref):
                raise ArithmeticError((name, model, stage))
            writer.writerow([name, model, stage, axial, app, ref, app-ref,
                             100*(app/ref-1) if abs(ref) > 1e-6 else None])

        block = circle(engine, d, explicit([(0, 0), (.000449999, 0), (.00045, 3.4), (.1, 3.4)]))
        ast = sum(a for _, a, _ in bars)
        cap = -.85*(3.4*(pi*radius**2-ast)+60*ast)
        for face, sign in [("top", 1), ("bottom", -1)]:
            pm = circ.build_pm_curve_circ(inp, face)
            depth = radius-min(sign*y for y, _, _ in bars)

            def strength(c):
                if not c:
                    return .9*60*ast, 0.
                k = .003/c
                e = .003-radius*k
                if .85*c < .04*d:
                    # Plain AdSec circles can reject very shallow compression.
                    # Integrate independently in polar angle near the tension tip.
                    step = acos(1-.85*c/radius)/512
                    force = moment = 0.
                    for i in range(512):
                        angle = (i+.5)*step
                        df = 6.8*(radius*sin(angle))**2*step
                        force += df
                        moment += df*radius*cos(angle)
                else:
                    force, moment = block(e, k)
                for y, area, _ in bars:
                    f = area*max(-60, min(60, 29000*(e+k*sign*y)))
                    force += f
                    moment += f*y*sign
                phi = .75+.15*max(0, min(1, (depth*k-.005)/.003))
                return max(-force, cap)*phi, moment*phi

            def at(axial):
                c = zero(lambda c: strength(c)[0]-axial, 0, 4*d)
                return strength(c)[1]

            for q in pm:
                pr, mr = strength(q["c"])
                log(face, "Node Pr", q["Pr"], pr, q["Pr"])
                log(face, "Node Mr", sign*q["Mr"], mr, q["Pr"])
            for j in range(-9, 10):
                axial = j*(.75*-cap if j < 0 else .9*60*ast)/10
                eq = circ.pm_equilibrium_circ(inp, pm, face, axial)
                log(face, "Grid Mr", max(0., sign*eq["Mr"]), at(axial), axial)
            for q in circ.compute_pm_key_points_circ(inp, pm, face, Pu=p):
                label = q["name"].split(" (")[0]
                c = {"Zero Tension": depth, "Balanced": .6*depth,
                     "Tension Controlled": .375*depth}.get(label)
                if label in ("Pure Flexure", "At Demand"):
                    pr = 0 if label == "Pure Flexure" else p
                    mr = at(pr)
                elif label == "Pure Compression":
                    pr, mr = .75*cap, 0
                elif label == "Pure Tension":
                    pr, mr = .9*60*ast, 0
                else:
                    pr, mr = strength(c)
                log(face, label+" Pr", q["Pr"], pr, pr)
                log(face, label+" Mr", sign*q["Mr"], mr, pr)

        direction = 1 if ms > 0 else -1
        bars = [(direction*y, a, n) for y, a, n in bars]
        yt = -min(y for y, _, _ in bars)
        for mode in ("Elastic", "Nominal", "SGS"):
            print(mode, flush=True)
            core_radius, ecu, esu = radius, .003, .05
            fy = 60
            if mode == "Elastic":
                model = circle(engine, d, ILinearStressStrainCurve.Create(point(ec*.01, .01)))
            elif mode == "Nominal":
                peak = min(8/ec, .0025)
                cr = .48/ec
                comp = explicit([(peak*j/128, 4*(1-(1-j/128)**2)) for j in range(129)]
                                + [(.003, 3.4), (.004, 3.4-.6*.001/(.003-peak))])
                model = circle(engine, d, comp, explicit([(0, 0), (cr, .48), (cr+1e-9, 0), (.2, 0)]))
            else:
                fy = 68
                ds = d-4-dt
                core_radius = ds/2
                bundle = options.get("trans_bundle", 1)
                fcc, peak, ecu = confinement(ds, 4*tie_area*bundle/(ds*s), options.get("trans") == "spiral",
                                             s-dt*bundle, bars, spec)
                su = .12 if spec == "A706_60" else .09
                esu = (.06 if size > 10 else .09) if spec == "A706_60" else (.04 if size > 10 else .06)
                comp = explicit((j*.00005, mander(fcc, peak, j*.00005)) for j in range(601))
                shell = explicit([(j*.000025, mander(5.2, .002, j*.000025)) for j in range(161)]
                                 + [(.005, 0), (.2, 0)])
                model = circle(engine, ds, comp)
                gross, inside = circle(engine, d, shell), circle(engine, ds, shell)

            def forces(e, k):
                if e+k*core_radius <= 0:
                    force = moment = 0.
                    if mode == "Nominal" and e+k*radius > -cr:
                        # Only a tensile band remains before the first compressed fibre.
                        low = max(-radius, (-cr-e)/k) if k else -radius
                        dy = (radius-low)/512
                        for j in range(512):
                            y = low+(j+.5)*dy
                            df = ec*(e+k*y)*2*sqrt(radius**2-y*y)*dy
                            force += df
                            moment += df*y
                else:
                    force, moment = model(e, k)
                if mode == "SGS":
                    a, b = gross(e, k) if e+k*radius > 0 and e-k*radius < .005 else (0., 0.)
                    c, h = inside(e, k) if e+k*core_radius > 0 and e-k*core_radius < .005 else (0., 0.)
                    force += a-c
                    moment += b-h
                for y, area, n in bars:
                    t = e+k*y
                    fs = max(-60, min(60, 29000*t))
                    if mode == "SGS":
                        fs = steel(t, su-(.03 if n > 10 else 0), {8:.015,9:.0125,11:.0115,14:.0075}[n])
                        fc = mander(fcc, peak, max(0, t))
                    elif mode == "Elastic":
                        fc = ec*max(t, 0)
                    elif t < 0:
                        fc = ec*t if t >= -cr else 0
                    else:
                        fc = 4*(1-(1-t/peak)**2) if t <= peak else 4-.6*(t-peak)/(.003-peak)
                    force += area*(fs-fc)
                    moment += area*(fs-fc)*y
                return force, moment

            def state(k, axial=p):
                upper = ecu+.0001-core_radius*k if mode == "SGS" else .003-radius*k
                # Start outside the gross circle to avoid a nearly empty cover segment.
                lower = -radius*k-.0001
                e = zero(lambda e: forces(e, k)[0]+axial, lower, upper)
                return e, forces(e, k)[1]

            if mode == "Elastic":
                rows = circ._rows_cf(inp["circ_bars"], "top" if direction == 1 else "bottom", d)
                cracked = circ.cracked_section_circ(inp, rows, 0)
                e, m = state(1e-6, 0)
                log(mode, "Icr in4", cracked["Icr"], m*1e6/ec, 0)
                log(mode, "NA in", cracked["c_cr"], radius+e*1e6, 0)
                app = service_strain_state(inp, ms, p)
                k = zero(lambda k: state(k)[1]-abs(ms), 1e-6, .002/d)
                e, m = state(k)
                log(mode, "EI", abs(ms)/app["kappa"], m/k)
                log(mode, "Steel ksi", app["eps"](radius+yt)*29000, (yt*k-e)*29000)
                log(mode, "Concrete ksi", -app["eps"](0)*ec, (e+radius*k)*ec)
                continue

            result = moment_curvature_section(raw, Ps=p, Ms=ms, model="sgs" if mode=="SGS" else "service")
            if mode == "SGS":
                log(mode, "fcc ksi", result["info"]["fcc"], fcc)
                log(mode, "ecu", result["info"]["eps_cu"], ecu)
            for label, top, bottom in [("Yield", .002 if mode == "Nominal" else ecu, fy/29000),
                                       ("End", ecu, esu)]:
                corner = (top+bottom)/(core_radius+yt)
                concrete = forces(top-corner*core_radius, corner)[0]+p < 0
                if concrete:
                    k = zero(lambda k: forces(top-k*core_radius, k)[0]+p, 0, corner)
                    e = top-k*core_radius
                else:
                    k = zero(lambda k: forces(k*yt-bottom, k)[0]+p, 0, corner)
                    e = k*yt-bottom
                m = forces(e, k)[1]
                q = result["first_yield" if label=="Yield" else "ultimate"]
                log(mode, label+" M", q["M"], m)
                log(mode, label+" k", q["phi"], k)
                log(mode, label+" EI", q["M"]/q["phi"], m/k)
                if label == "Yield":
                    ky, my = k, m
                else:
                    log(mode, "Concrete governs", int(q["failure"]=="concrete crushing"), int(concrete))
                    ku = k
            if mode=="SGS":
                curve = [(ky, my)]
                for j in range(1, 81):
                    k = ky+(ku-ky)*j/80
                    curve.append((k, state(k)[1]))
                area = ky*my/2+sum((b-a)*(u+v)/2 for (a,u),(b,v) in zip(curve, curve[1:]))
                ki = root(lambda t: my/ky*t*(ku-t/2)-area, 0, ku)
                log(mode, "Mp", result["idealised"]["Mp"], ki*my/ky)
                log(mode, "Ideal k", result["idealised"]["phi_y"], ki)
                log(mode, "Ductility", result["idealised"]["mu_phi"], ku/ki)
            for k, m in list(zip(result["curve"]["phi"], result["curve"]["M"]))[1:-1:5]:
                if k < ku:
                    log(mode, f"M at {k:.10g}", m, state(k)[1])
            stream.flush()


if __name__ == "__main__":
    with open(sys.argv[1], "w", newline="", encoding="utf-8") as output:
        check(output)
