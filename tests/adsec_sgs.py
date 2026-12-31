"""Optional matched-law SGS benchmark. Run as tests.adsec_sgs output.csv from AdSec x64."""
import csv
from math import hypot, isfinite, pi, sqrt
import sys

from tests.adsec_bonded_curves import (
    AASHTO, IAdSec, IBarBundle, IConcrete, IExplicitStressStrainCurve,
    ILinearStressStrainCurve, IPoint, IRectangleProfile, IReinforcement, ISection,
    ISingleBars, ITensionCompressionCurve, inch, point, recover,
)
from tests.adsec_directional_ei import Reference, eps
from tests.test_biaxial import FlexuralSection, symmetric


def root(fn, low, high):
    if not fn(low) <= 0 <= fn(high):
        raise ArithmeticError("Reference root not bracketed")
    for _ in range(55):
        mid = (low+high)/2
        if fn(mid) < 0:
            low = mid
        else:
            high = mid
    return (low+high)/2


def explicit(samples):
    curve = IExplicitStressStrainCurve.Create()
    for e, f in samples:
        curve.Points.Add(point(f, e))
    return curve


def mander(fc, peak, e):
    r = 1/(1-fc/(peak*57*sqrt(5200)))
    return fc*r*(e/peak)/(r-1+(e/peak)**r)


class Confined(Reference):
    linear = False
    pt = ()
    zero = (0., 0., 0.)

    def __init__(self, engine, spec, spacing, sides):
        self.bars = [(x, y) for x in (-9, 0, 9) for y in (-15, 15)]
        if sides:
            self.bars.extend([(-9, -5), (-9, 5), (9, 0)])
        self.limit, ultimate = (.09, .12) if spec == "A706_60" else (.06, .09)
        rho = .4*(1/19.5+1/31.5)/spacing
        ratio = .75*68*rho/(2*5.2)
        self.fcc = 5.2*(2.254*sqrt(1+7.94*ratio)-1.254-2*ratio)
        peak = .002*(5*self.fcc/5.2-4)
        ey = 68/29000

        def steel_work(e):
            if e <= ey:
                return 14500*e*e
            h = max(0, e-.015)
            return 68*(e-ey/2)+27*h*h/(ultimate-.015)*(1-h/(3*(ultimate-.015)))

        target = rho*steel_work(ultimate)+.017*sqrt(5.2/6.894757293)

        def balance(e):
            step = e/512
            concrete = sum(mander(self.fcc, peak, i*step)*(4 if i%2 else 2)
                           for i in range(1, 512))
            return (concrete+mander(self.fcc, peak, e))*step/3 + (
                len(self.bars)*.79/(19.5*31.5))*steel_work(e)-target

        self.ecu = max(.005, root(balance, 0, .05))
        core = explicit((e, mander(self.fcc, peak, e)) for e in
                        [i*.00005 for i in range(601)])
        shell = explicit([(i*.000025, mander(5.2, .002, i*.000025)) for i in range(161)]
                         + [(.005, 0), (.15, 0)])
        no_tension = ILinearStressStrainCurve.Create(point(0, .15))

        def rectangle(w, h, branch):
            law = ITensionCompressionCurve.Create(no_tension, branch)
            return ISection.Create(IRectangleProfile.Create(inch(h), inch(w)), IConcrete.Create(law, law))

        rc = rectangle(19.5, 31.5, core)
        hard = explicit([(0, 0), (ey, 68), (.015, 68)] +
                        [(.015+(ultimate-.015)*i/128, 95-27*(1-i/128)**2) for i in range(1, 129)])
        law = ITensionCompressionCurve.Create(hard, hard)
        steel = IReinforcement.Create(law, law)
        for x, y in self.bars:
            group = ISingleBars.Create(IBarBundle.Create(steel, inch(sqrt(4*.79/pi))))
            group.Positions.Add(IPoint.Create(inch(x), inch(-y)))
            rc.ReinforcementGroups.Add(group)
        self.models = [engine.Analyse(s) for s in
                       (rc, rectangle(24, 36, shell), rectangle(19.5, 31.5, shell))]

    def forces(self, z):
        if not any(z):
            return 0., 0., 0.
        p, my, mx = recover(self.models, (z[0], z[1]/20, z[2]/20))
        return p, mx, my

    def limits(self, z):
        steel = max(abs(eps(z, x, y)) for x, y in self.bars)
        compression = max(-eps(z, x, y) for x in (-9.75, 9.75) for y in (-15.75, 15.75))
        return steel*29000/68, {"Concrete compression": compression/self.ecu,
                                "Steel strain": steel/self.limit}


def check(stream):
    engine = IAdSec.Create(AASHTO.Edition_2017.US)
    writer = csv.writer(stream)
    writer.writerow(["ASTM", "Spacing in", "Bars", "P kip", "Mx ratio", "My ratio", "Stage",
                     "App M kip-in", "Ref M kip-in", "App k /in", "Ref k /in", "M diff %",
                     "k diff %", "EI diff %", "P residual kip", "Cross residual kip-in",
                     "App ecu", "Ref ecu", "App fcc ksi", "Ref fcc ksi"])
    for spec in ("A706_60", "A615_60"):
        for spacing, sides in [(4, False), (6, True)]:
            ref = Confined(engine, spec, spacing, sides)
            raw = symmetric(fc=4, Es=29000, s_shear=spacing, astm_spec=spec, closedTieConfirmed=True)
            if sides:
                raw["sideBars"] = dict(left=dict(n=2, size=8), right=dict(n=1, size=8))
            section = FlexuralSection(raw, None)
            if sorted(ref.bars) != sorted((x, y) for x, y, _ in section.bars):
                raise AssertionError(section.bars)
            for p, x, y in [(-200, 1, 0), (-200, 0, 1), (-200, -3, 2), (-450, 1, -2)]:
                print(spec, spacing, p, x, y, flush=True)
                app = section.seismic(p, y, x)
                mat = app["materials"]
                if abs(mat["fcc"]-ref.fcc) > 1e-8 or abs(mat["eps_cu"]/ref.ecu-1) > .0001:
                    raise AssertionError((mat, ref.fcc, ref.ecu))

                def record(stage, ma, m, ka, k, axial, cross):
                    values = [ma, m, ka, k, 100*(ma/m-1), 100*(ka/k-1),
                              100*(ma*k/(m*ka)-1), axial, cross, mat["eps_cu"], ref.ecu,
                              mat["fcc"], ref.fcc]
                    if not all(isfinite(v) for v in values if v is not None):
                        raise AssertionError(values)
                    if stage != "Ideal" and (abs(axial) > 1e-5 or abs(cross) > .0001):
                        raise AssertionError(values)
                    writer.writerow([spec, spacing, len(ref.bars), p, x, y, stage, *values])

                post = []
                for stage, q, m, k, axial, cross in ref.path(p, x/hypot(x,y), y/hypot(x,y), app):
                    record(stage, q["moment"], m, q["curvature"], k, axial, cross)
                    if stage == "Yield" or post:
                        post.append((k, m))
                stiffness = post[0][1]/post[0][0]
                area = sum((b-a)*(u+v)/2 for (a,u),(b,v) in zip(post, post[1:]))
                area += post[0][0]*post[0][1]/2
                end = post[-1][0]
                ky = root(lambda t: stiffness*t*(end-t/2)-area, 0, end)
                record("Ideal", app["ideal"]["mp"], stiffness*ky, app["ideal"]["ky"], ky, None, None)


if __name__ == "__main__":
    with open(sys.argv[1], "w", newline="") as output:
        check(output)
