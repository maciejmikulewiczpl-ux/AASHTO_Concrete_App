"""Optional licensed check. Run from the AdSec x64 directory with repo on PYTHONPATH."""
import csv
from math import hypot, pi, sqrt
from pathlib import Path
import sys

import clr

clr.AddReference(str(Path("AdSec_API.dll").resolve()))
from Oasys.AdSec import IAdSec, IDeformation, ISection
from Oasys.AdSec.DesignCode import AASHTO
from Oasys.AdSec.Materials import IConcrete, IReinforcement
from Oasys.AdSec.Materials.StressStrainCurves import (
    IBilinearStressStrainCurve, IExplicitStressStrainCurve, ILinearStressStrainCurve,
    IStressStrainPoint, ITensionCompressionCurve)
from Oasys.AdSec.Reinforcement import IBarBundle
from Oasys.AdSec.Reinforcement.Groups import ISingleBars
from Oasys.AdSec.Reinforcement.Preloads import IPreStrain
from Oasys.Profiles import IFlange, IIBeamSymmetricalProfile, IPoint, IRectangleProfile, IWebConstant
from OasysUnits import Curvature, Length, Pressure, Strain

from biaxial import FlexuralSection
from tests.test_biaxial import bonded


inch = Length.FromInches
strain = Strain.FromRatio
curvature = Curvature.FromPerInches


def point(stress, eps):
    return IStressStrainPoint.Create(Pressure.FromKilopoundsForcePerSquareInch(stress), strain(eps))


def model(engine, profile, bars, fy, modulus):
    comp = IExplicitStressStrainCurve.Create()
    for i in range(65):
        x = i/64
        comp.Points.Add(point(4*(2*x-x*x), .002*x))
    comp.Points.Add(point(3.4, .003))
    comp.Points.Add(point(3.34, .0031))
    law = ITensionCompressionCurve.Create(ILinearStressStrainCurve.Create(point(0, .1)), comp)
    section = ISection.Create(profile, IConcrete.Create(law, law))
    branch = IBilinearStressStrainCurve.Create(point(fy, fy/modulus), strain(.1))
    steel = ITensionCompressionCurve.Create(branch, branch)
    material = IReinforcement.Create(steel, steel)
    for x, y, area, preload in bars:
        group = ISingleBars.Create(IBarBundle.Create(material, inch(sqrt(4*area/pi))))
        group.Positions.Add(IPoint.Create(inch(x), inch(-y)))
        if preload:
            group.Preload = IPreStrain.Create(strain(preload/modulus))
        section.ReinforcementGroups.Add(group)
    return engine.Analyse(section)


def recover(models, plane):
    e, a, b = plane
    deformation = IDeformation.Create(strain(e), curvature(-b), curvature(-a))
    forces = []
    for model_result in models:
        load = model_result.Serviceability.Check(deformation).Load
        forces.append((load.X.KilopoundsForce, -load.ZZ.KilopoundForceInches,
                       -load.YY.KilopoundForceInches))
    # Separate custom steel laws; remove the duplicate gross concrete.
    return [rc+pt-plain for rc, pt, plain in zip(*forces)]


def check(output):
    engine = IAdSec.Create(AASHTO.Edition_2017.US)
    writer = csv.writer(output)
    writer.writerow(["Shape", "P kip", "Direction 2", "Direction 3", "Stage", "End",
                     "Centroid strain", "K2 /in", "K3 /in", "Preview M2 kip-in", "Preview M3 kip-in",
                     "AdSec P kip", "AdSec M2 kip-in", "AdSec M3 kip-in", "P error kip",
                     "Moment vector error kip-in", "Moment vector error %", "Group 1 ksi", "Group 2 ksi"])
    for name, shape, profile in [
        ("Rectangle", {}, IRectangleProfile.Create(inch(36), inch(24))),
        ("I", dict(secType="T-SECTION", bw_input=12, hf_top=8, hf_bot=8),
         IIBeamSymmetricalProfile.Create(inch(36), IFlange.Create(inch(24), inch(8)), IWebConstant.Create(inch(12))))]:
        section = FlexuralSection(bonded(**shape), None)
        offsets = section.nonlinear(0, 0, 1)["initial"]
        passive = [(x, y, .79, 0) for y in (-15, 15) for x in (-9, 0, 9)]
        strands = [(-2, 2, .651, offsets[0]), (2, 6, .651, offsets[1])]
        models = [model(engine, profile, passive, 60, 29000),
                  model(engine, profile, strands, 243, 28500),
                  model(engine, profile, [], 60, 29000)]
        print(name, "models ready", flush=True)
        for p, a, b in [(0, 0, 1), (-200, -3, 8), (-400, 1, -1), (0, -1, 0), (0, 0, -1), (0, 3, 5)]:
            result = section.nonlinear(p, a, b)
            for stage, row in [("Start", result["curve"][0]), ("Bar yield", result["first"]),
                               ("End", result["curve"][-1])]:
                if row is None:
                    continue
                load, m2, m3 = recover(models, row["plane"])
                delta = hypot(m2-row["m2"], m3-row["m3"])
                pct = 100*delta/row["moment"] if stage != "Start" else None
                writer.writerow([name, p, a, b, stage, result["end"], *row["plane"], row["m2"], row["m3"],
                                 load, m2, m3, load-p, delta, pct, *row["fps"]])
            output.flush()


if __name__ == "__main__":
    with open(sys.argv[1], "w", newline="", encoding="utf-8") as stream:
        check(stream)
