"""Optional licensed benchmark. Run from AdSec x64 with the repo on PYTHONPATH.

Usage: python -m tests.adsec_directional_ei output.csv
The reference solver receives loads or scalar curvature, never app strain planes.
"""
import csv
from math import hypot, pi, sqrt
import sys

from tests.adsec_bonded_curves import (
    AASHTO, IAdSec, IBarBundle, IBilinearStressStrainCurve, IConcrete, IDeformation,
    IFlange, IIBeamSymmetricalProfile, ILinearStressStrainCurve, IPoint,
    IRectangleProfile, IReinforcement, ISection, ISingleBars, ITensionCompressionCurve,
    IWebConstant, curvature, inch, model, point, strain,
)

from biaxial import FlexuralSection
from tests.test_biaxial import bonded, symmetric


def elastic_model(engine, profile, bars):
    law = ITensionCompressionCurve.Create(ILinearStressStrainCurve.Create(point(0, .1)),
                                         ILinearStressStrainCurve.Create(point(4, .001)))
    section = ISection.Create(profile, IConcrete.Create(law, law))
    branch = IBilinearStressStrainCurve.Create(point(60, 60/29000), strain(.1))
    steel = ITensionCompressionCurve.Create(branch, branch)
    material = IReinforcement.Create(steel, steel)
    for x, y, area, _ in bars:
        group = ISingleBars.Create(IBarBundle.Create(material, inch(sqrt(4*area/pi))))
        group.Positions.Add(IPoint.Create(inch(x), inch(-y)))
        section.ReinforcementGroups.Add(group)
    return engine.Analyse(section)


def solve(residual, seed):
    """Finite-difference Newton with pivoted elimination, independent of the app."""
    z = list(seed)
    for _ in range(40):
        r = residual(z)
        if max(map(abs, r)) < 1e-6:
            return z
        cols = []
        for j in range(3):
            trial = z.copy()
            trial[j] += 1e-8
            cols.append([(v-b)/1e-8 for v, b in zip(residual(trial), r)])
        matrix = [list(row)+[-b] for row, b in zip(zip(*cols), r)]
        for j in range(3):
            k = max(range(j, 3), key=lambda i: abs(matrix[i][j]))
            matrix[j], matrix[k] = matrix[k], matrix[j]
            pivot = matrix[j][j]
            if abs(pivot) < 1e-10:
                raise ArithmeticError("Singular reference tangent")
            matrix[j] = [a/pivot for a in matrix[j]]
            for i in range(3):
                if i != j:
                    matrix[i] = [a-matrix[i][j]*b for a, b in zip(matrix[i], matrix[j])]
        z = [a+row[-1] for a, row in zip(z, matrix)]
    raise ArithmeticError(f"AdSec reference did not converge: {r}")


def eps(z, x, y):
    return z[0]+(x*z[1]+y*z[2])/20


class Reference:
    def __init__(self, solution, bars, tendons, linear):
        self.api = solution.Serviceability
        self.bars, self.pt, self.linear = bars, tendons, linear
        self.initial = []
        self.zero = self.at_load(0, 0, 0, [-.0001, 0, 0]) if tendons else [0., 0., 0.]
        self.initial = [f-28500*eps(self.zero, x, y) for x, y, _, f in tendons]

    def forces(self, z):
        if not any(z) and not self.pt:
            return 0., 0., 0.
        d = IDeformation.Create(strain(z[0]), curvature(-z[2]/20), curvature(-z[1]/20))
        load = self.api.Check(d).Load
        p, mx, my = load.X.KilopoundsForce, -load.YY.KilopoundForceInches, -load.ZZ.KilopoundForceInches
        # Keep different steel laws out of the same AdSec model. Add each bonded
        # group at its own strain and remove concrete at that position.
        for i, (x, y, area, fpe) in enumerate(self.pt):
            e = eps(z, x, y)
            stress = self.initial[i]+28500*e if self.initial else fpe
            t = max(0., -e)
            if self.linear:
                concrete = 4000*t
            else:
                concrete = 4*(1-(1-t/.002)**2) if t <= .002 else 4-600*(t-.002)
            f = area*(stress+concrete)
            p, mx, my = p+f, mx+y*f, my+x*f
        return p, mx, my

    def at_load(self, p, mx, my, seed):
        def residual(z):
            f, a, b = self.forces(z)
            return f-p, (a-mx)/20, (b-my)/20
        return solve(residual, seed)

    def limits(self, z):
        steel = max(abs(eps(z, x, y)) for x, y, _, _ in self.bars)
        limits = {"Concrete compression": (-z[0]+.6*abs(z[1])+.9*abs(z[2]))/.003,
                  "Steel strain": steel/.05}
        for f, (x, y, _, _) in zip(self.initial, self.pt):
            stress = f+28500*eps(z, x, y)
            limits["Strand yield"] = max(limits.get("Strand yield", 0), stress/243)
            limits["Loss of strand tension"] = max(limits.get("Loss of strand tension", 0), 1-stress/243)
        return steel*29000/60, limits

    def path(self, p, ux, uy, app):
        base = self.at_load(p, 0, 0, self.zero if self.pt or not p else [-.0001, 0, 0])
        z = base

        def projected(v):
            return ((v[2]-base[2])*ux+(v[1]-base[1])*uy)/20

        for q in app["curve"][1:]:
            stage = "Service" if self.linear else "Yield" if q is app["first"] else (
                "End" if q is app["curve"][-1] else "Curve")

            def residual(v):
                f, a, b = self.forces(v)
                if stage in ("Yield", "End"):
                    ratio, limits = self.limits(v)
                    last = (ratio if stage == "Yield" else max(limits.values()))-1
                else:
                    last = (projected(v)-q["curvature"])*10000
                return f-p, (b*ux-a*uy)/20, 1000*last

            if self.linear:
                z = self.at_load(p, q["moment"]*ux, q["moment"]*uy, z)
            else:
                z = solve(residual, z)
            f, a, b = self.forces(z)
            k, m = projected(z), a*ux+b*uy
            if stage == "End":
                limits = self.limits(z)[1]
                stage = max(limits, key=limits.get)
                if stage != app["end"]:
                    raise AssertionError((stage, app["end"]))
            yield stage, q, m, k, f-p, b*ux-a*uy


def check(stream):
    engine = IAdSec.Create(AASHTO.Edition_2017.US)
    writer = csv.writer(stream)
    writer.writerow(["Shape", "Steel", "P kip", "Mx direction", "My direction", "Stage",
                     "App M", "Ref M", "App curvature", "Ref curvature", "App EI", "Ref EI",
                     "App Ieff", "Ref Ieff", "M diff %", "Curvature diff %", "EI diff %",
                     "Axial residual kip", "Cross residual kip-in", "Preload delta ksi"])
    for name, edge, profile in [
        ("Rectangle", 9, IRectangleProfile.Create(inch(36), inch(24))),
        ("I", 3, IIBeamSymmetricalProfile.Create(inch(36), IFlange.Create(inch(24), inch(8)),
                                                 IWebConstant.Create(inch(12))))]:
        bars = [(x, y, .79, 0) for y in (-15, 15) for x in (-9, 0, 9)]
        bars += [(-edge, y, .79, 0) for y in (-7.5, 0, 7.5)]+[(edge+.125, y, .44, 0) for y in (-5, 5)]
        for linear in (True, False):
            solution = elastic_model(engine, profile, bars) if linear else model(engine, profile, bars, 60, 29000)
            for pt in (False, True):
                tendons = [(-1.4, 2, .651, 155), (1.4, 6, .651, 150)] if pt else []
                ref = Reference(solution, bars, tendons, linear)
                inputs = (bonded if pt else symmetric)(
                    secType="RECTANGULAR" if edge == 9 else "T-SECTION", bw_input=12, hf_top=8, hf_bot=8,
                    sideBars=dict(left=dict(n=3, size=8), right=dict(n=2, size=6)), Ec=4000,
                    biaxialTendons=[dict(n=3, x=-1.4, d=20, fpe=155), dict(n=3, x=1.4, d=24, fpe=150)] if pt else [])
                s = FlexuralSection(inputs, None)
                for p, x, y in [(-200, 8, -3), (-100, -1, 1), (-200, 0, 1), (0, 1, 0), (-350, -1, -2)]:
                    ux, uy = x/hypot(x, y), y/hypot(x, y)
                    app = s.service(p, 1200*uy, 1200*ux) if linear else s.nonlinear(p, y, x)
                    if linear and abs(app["ieff"]-app["curve"][-1]["ei"]/4000) > 1e-6:
                        raise AssertionError("Service Ieff differs from EI / Ec")
                    delta = max((abs(a-b) for a, b in zip(app["initial"], ref.initial)), default=0.)
                    for stage, q, m, k, axial, cross in ref.path(p, ux, uy, app):
                        ei = m/k
                        if abs(axial) > 1e-5 or abs(cross) > .0001 or min(k, m) <= 0:
                            raise AssertionError((stage, axial, cross, k, m))
                        writer.writerow([name, "Bonded PT" if pt else "RC", p, x, y, stage, q["moment"], m,
                                         q["curvature"], k, q["ei"], ei, q["ei"]/4000, ei/4000,
                                         100*(q["moment"]/m-1), 100*(q["curvature"]/k-1),
                                         100*(q["ei"]/ei-1), axial, cross, delta])
                    stream.flush()
                print(name, "service" if linear else "nonlinear", "PT" if pt else "RC", flush=True)


if __name__ == "__main__":
    with open(sys.argv[1], "w", newline="", encoding="utf-8") as stream:
        check(stream)
