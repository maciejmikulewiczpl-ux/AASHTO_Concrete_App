import json
from math import hypot, pi, sqrt
from types import SimpleNamespace

import pytest

from api import Api
from biaxial import FlexuralSection, section_geometry
from calc_engine import build_pm_curve, derive_constants
from tests.fixtures import make_inputs


RECT = dict(secType="RECTANGULAR", memberType="BEAM", sectionClass="NP", nStrands=0,
            b=24, h=36, cover=2, shN=4, shear_legs=2,
            nBars_top=1, barN_top=8, d_top=3, nBars_bot=3, barN_bot=8, d_bot=33)


def test_generated_coordinates_and_centroidal_properties():
    g = section_geometry(RECT)
    assert not g["issues"]
    assert [(bar["x"], bar["d"]) for bar in g["bars"]] == [(0, 3), (-9, 33), (0, 33), (9, 33)]
    assert g["steel"] == pytest.approx(3.16)
    assert (g["area"], g["cy"], g["ix"], g["iy"]) == (864, 18, 93312, 41472)


@pytest.mark.parametrize("shape,edge", [("RECTANGULAR", 9), ("T-SECTION", 3)])
def test_side_bars_exclude_corners_and_follow_web_and_signed_demand(shape, edge):
    inputs = make_inputs(**dict(RECT, secType=shape, bw_input=12, hf_top=8, hf_bot=8, nBars_top=3,
                                sideBars=dict(left=dict(n=3, size=8), right=dict(n=2, size=6))))
    g = section_geometry(inputs)
    assert not g["issues"]
    assert [(b["x"], b["d"]) for b in g["bars"][6:]] == [
        (-edge, 10.5), (-edge, 18), (-edge, 25.5), (edge+.125, 13), (edge+.125, 23)]
    assert g["steel"] == pytest.approx(9*.79+2*.44)
    explicit = section_geometry(inputs, g["bars"])
    assert explicit["bars"] == g["bars"]
    section = FlexuralSection(inputs, g["bars"])
    for mx, my in [(6000, 0), (0, -2250), (6000, -2250)]:
        result = section.interaction(-200, my, mx, diagrams=False)
        pt = result["point"]
        assert pt["p"] == pytest.approx(-200)
        assert pt["m3"] * result["dc"] == pytest.approx(mx, abs=1e-5)
        assert pt["m2"] * result["dc"] == pytest.approx(my, abs=1e-5)


@pytest.mark.parametrize("mx,my", [(6000, -2250), (0, -2250), (-6000, 0)])
def test_directional_characteristic_states_follow_one_signed_ray(mx, my):
    inputs = make_inputs(**dict(RECT, nBars_top=3,
                                sideBars=dict(left=dict(n=3, size=8), right=dict(n=2, size=6))))
    section = FlexuralSection(inputs, None)
    result = section.interaction(-200, my, mx)
    grid = section.interaction(-200, my, mx, diagrams=False)
    assert result["point"] == grid["point"]
    assert "key_points" not in grid
    cap, zero, balanced, tension, pure = result["key_points"]
    assert cap["p"] == pytest.approx(section.pmin)
    assert pure["p"] == pytest.approx(0, abs=1e-6)
    assert [max(q["strains"]) for q in (zero, balanced, tension)] == pytest.approx([0, section.ecl, section.etl])
    for q in result["key_points"]:
        assert q["m3"]*mx + q["m2"]*my > 0
        assert abs(q["m3"]*my - q["m2"]*mx)/hypot(mx, my) < 1e-5
        assert q["outside_cap"] == (q["p"] < section.pmin-1e-6)
        assert len(q["stresses"]) == len(section.bars)


def test_directional_plot_solves_high_tension_instead_of_interpolating_ring_chords():
    inputs = make_inputs(**dict(RECT, nBars_top=3,
                                sideBars=dict(left=dict(n=3, size=8), right=dict(n=2, size=6))))
    section = FlexuralSection(inputs, None)
    cut = section.interaction(-200, .5, sqrt(.75))["cut"]
    for fraction in (.8, .85):
        p, low, high = next(row for row in cut if abs(row[0]-fraction*section.pmax) < 1e-7)
        for sign, moment in ((1, high), (-1, low)):
            grid = section.interaction(p, sign*.5, sign*sqrt(.75), diagrams=False)
            assert moment == pytest.approx(sign/grid["dc"], abs=1e-4)
    assert cut[-1] == (section.pmax, None, None)


def test_hand_calculations_reconcile_bonded_net_section_for_each_point():
    section = FlexuralSection(bonded(biaxialBlock="net"), None)
    result = section.interaction(-200, -300, 800)
    assert "calculations" not in section.interaction(-200, -300, 800, diagrams=False)
    states = [result["point"], *result["key_points"]]
    assert len(result["calculations"]) == len(states)
    for i, (q, steps) in enumerate(zip(states, result["calculations"])):
        assert steps.startswith(q.get("name", "Resistance at Pu"))
        assert ("D/C =" in steps) == (i == 0)
        assert "Tendon group 2:" in steps and "Subtract steel overlap" in steps
        for label, field in (("Pn", "p"), ("Mnx", "m3"), ("Mny", "m2")):
            total = next(line for line in steps.splitlines() if line.startswith(label+" ="))
            assert float(total.split(" = ")[-1]) == pytest.approx(q[field]/q["phi"], abs=.0001)


def test_directional_plot_refines_sharp_bend_before_eccentric_tension_tip():
    inputs = make_inputs(**dict(RECT, secType="T-SECTION", bw_input=12, hf_top=8, hf_bot=8,
                               nBars_top=3, biaxialBlock="net",
                               sideBars=dict(left=dict(n=3, size=8), right=dict(n=2, size=6))))
    section = FlexuralSection(inputs, None)
    cut = section.interaction(-200, 1700, -5500)["cut"]
    grid = section.interaction(400, 1700, -5500, diagrams=False)
    left, right = next((a, b) for a, b in zip(cut, cut[1:]) if a[0] <= 400 <= b[0])
    plotted = left[2]+(right[2]-left[2])*(400-left[0])/(right[0]-left[0])
    assert plotted == pytest.approx(hypot(1700, -5500)/grid["dc"], rel=.003)


def test_side_rows_require_integer_count_and_room_between_layers():
    for n, d, error in [(1.5, 3, "whole left"), (2, 34, "No room")]:
        with pytest.raises(ValueError, match=error):
            section_geometry(dict(RECT, d_top=d, sideBars=dict(left=dict(n=n, size=6))))


def test_i_section_web_rows_and_inside_corner_cover():
    shape = dict(RECT, secType="T-SECTION", hf_top=8, hf_bot=6, bw_input=12,
                 mr_rows_top=[dict(d=4, n=2, size=8), dict(d=16, n=2, size=8)])
    g = section_geometry(shape)
    assert not g["issues"]
    assert [b["x"] for b in g["bars"][:4]] == [-9, 9, -3, 3]
    assert g["area"] == 864 - 12*22
    assert g["cy"] == pytest.approx((864*18 - 12*22*19)/g["area"])
    assert g["iy"] == pytest.approx(41472 - 22*(24**3-12**3)/12)
    corner = section_geometry(shape, [dict(x=5, d=7, size=8)])
    assert "cover" in corner["issues"][0]


def test_explicit_layout_rejects_overlaps_and_incomplete_coordinates():
    bars = [dict(x=0, d=6, size=8), dict(x=.5, d=6, size=8)]
    assert "overlap" in section_geometry(RECT, bars)["issues"][0]
    bars[0]["x"] = None
    with pytest.raises(ValueError, match="finite"):
        section_geometry(RECT, bars)


def test_preview_import_and_quick_save_protect_original(tmp_path):
    path = tmp_path / "original.aashto.json"
    original = json.dumps({"version": 1, "sections": {"S": {"inputs": RECT}}})
    path.write_text(original)
    api = Api()
    api.window = SimpleNamespace(create_file_dialog=lambda **kw: [str(path)])
    assert json.loads(api.load_project())["_filepath"] is None
    assert "error" in json.loads(api.save_project_to_path("{}", str(path)))
    copy = json.loads(api.save_project(original))["path"]
    assert copy.endswith(".biaxial.json")
    assert path.read_text() == original


def symmetric(**changes):
    return make_inputs(**{**RECT, "nBars_top": 3, **changes})


@pytest.mark.parametrize("face,angle", [("top", 0), ("bottom", pi)])
def test_strong_axis_matches_uniaxial_curve_before_axial_cutoff(face, angle):
    inputs = symmetric()
    section = FlexuralSection(inputs, None)
    curve = build_pm_curve(derive_constants(inputs.copy()), face)
    checked = 0
    for ref in curve:
        if ref["c"] > 0 and ref["Pr"] > section.pmin + 1e-6:
            point = section.state(angle, ref["c"])
            assert point["p"] == pytest.approx(ref["Pr"], abs=1e-7)
            assert point["m2"] == pytest.approx(0, abs=1e-7)
            assert point["m3"] == pytest.approx(ref["Mr"], abs=1e-7)
            checked += 1
    assert checked >= 30


def test_diagonal_triangular_stress_block_and_bar_forces():
    raw = symmetric(h=24, d_bot=21, nBars_top=2, nBars_bot=2)
    section = FlexuralSection(raw, None)
    # Compression triangle at the upper left, legs = 12 in, centroid (-8, -8).
    c = 12 / (sqrt(2)*.85)
    point = section.state(pi/4, c)
    concrete = -3.4*72
    near = .79*max(-60, 29000*.003*(6*.85/12-1))
    far = .79*60
    assert point["p"] == pytest.approx(.9*(concrete+near+3*far))
    for key in ("m2", "m3"):
        assert point[key] == pytest.approx(.9*(-8*concrete - 9*near + 9*far))


def test_i_section_weak_axis_two_flange_blocks_about_gross_centroid():
    raw = symmetric(secType="T-SECTION", hf_top=8, hf_bot=6, bw_input=12)
    section = FlexuralSection(raw, None)
    point = section.state(pi/2, 5/.85)
    # The 5-inch block intersects only the flanges, not the web.
    cy = (24*8*4 + 12*22*19 + 24*6*33)/600
    f = -3.4*5
    steel = [.79*max(-60, min(60, 87*(x*.85/5-1))) for x in (3, 12, 21)]
    assert point["p"] == pytest.approx(.9*(14*f + 2*sum(steel)))
    assert point["m2"] == pytest.approx(.9*(-9.5*14*f + 18*(steel[2]-steel[0])))
    assert point["m3"] == pytest.approx(.9*(f*(8*(4-cy)+6*(33-cy)) + sum(steel)*(36-2*cy)))


def test_signed_demand_solves_equilibrium_and_direction_not_assumed_angle():
    section = FlexuralSection(symmetric(), None)
    ref = section.state(.67, 15)
    result = section.interaction(ref["p"], -.7*ref["m2"], .7*ref["m3"])
    point = result["point"]
    assert point["p"] == pytest.approx(ref["p"], abs=1e-6)
    assert point["m2"] == pytest.approx(-ref["m2"])
    assert point["m3"] == pytest.approx(ref["m3"])
    assert point["c"] == pytest.approx(15)
    assert result["dc"] == pytest.approx(.7)
    assert result["surface"][0][0] == section.pmin
    assert result["surface"][-1][0] == section.pmax


def test_eccentric_cage_and_axial_limits_do_not_report_spurious_passes():
    section = FlexuralSection(symmetric(nBars_top=0), None)
    with pytest.raises(ValueError, match="Pu"):
        section.interaction(section.pmin-1, 100, 0)
    with pytest.raises(ValueError, match="Pu"):
        section.interaction(section.pmax, 100, 0)
    result = section.interaction(.95*section.pmax, 100, 100)
    assert result["dc"] is None and "outside" in result["message"]
    axial = section.interaction(-200, 0, 0)
    assert axial["dc"] is None and "Axial load only" in axial["message"]


def test_extreme_uses_expected_flexural_yield_and_unit_factors_in_signed_cut():
    inputs = symmetric(fy_flex=68, factor_overrides={"phi_c_f": 1, "phi_f_f": 1})
    payload = dict(mode="extreme", inputs=inputs, bars=section_geometry(inputs)["bars"],
                   pu=0, m2=0, m3=-50000)
    result = json.loads(Api().biaxial_interaction(json.dumps(payload)))
    point = result["point"]
    assert result["fy"] == 68 and point["phi"] == 1
    assert point["m3"] < 0 and result["dc"] > 1
    assert max(point["stresses"]) == pytest.approx(68)
    assert result["pmax"] == pytest.approx(6*.79*68)
    _, negative, positive = next(row for row in result["cut"] if row[0] == 0)
    assert positive == pytest.approx(-point["m3"])
    assert negative == pytest.approx(point["m3"])
    assert min(y for x, y in point["block"]) == pytest.approx(18-.85*point["c"])


def test_cracked_service_matches_transformed_rectangular_section():
    raw = symmetric(nBars_top=0, Ec=4000)
    section = FlexuralSection(raw, None)
    nas = 29000/4000*3*.79
    # b*c^2/2 = n*As*(d-c)
    c = (sqrt(nas**2 + 2*24*nas*33)-nas)/24
    inertia = 24*c**3/3 + nas*(33-c)**2
    res = section.service(0, 0, 1000)
    assert res["ieff"] == pytest.approx(inertia)
    assert res["k2"] == pytest.approx(0, abs=1e-12)
    assert res["k3"] == pytest.approx(1000/(4000*inertia))
    assert all(row["ei"] == pytest.approx(4000*inertia) for row in res["curve"][1:])


def test_service_coupled_response_before_cracking_and_elastic_limit():
    raw = symmetric(Ec=4000)
    section = FlexuralSection(raw, None)
    res = section.service(-500, -150, 200)
    ei2 = 4000*41472 + 25000*.79*4*9**2
    ei3 = 4000*93312 + 25000*.79*6*15**2
    assert res["k2"] == pytest.approx(-150/ei2)
    assert res["k3"] == pytest.approx(200/ei3)
    assert res["curve"][-1]["ei"] == pytest.approx(hypot(150, 200)**2/(150**2/ei2 + 200**2/ei3))
    with pytest.raises(ValueError, match="Elastic preview"):
        section.service(0, 0, 100000)


def test_nonlinear_principal_axis_matches_uniaxial_no_tension_model():
    from mphi_engine import moment_curvature_section

    raw = symmetric()
    reference = moment_curvature_section(raw, tension=False)
    result = FlexuralSection(raw, None).nonlinear(0, 0, 1)
    for row, key in [(result["first"], "first_yield"), (result["curve"][-1], "ultimate")]:
        assert row["moment"] == pytest.approx(reference[key]["M"], rel=.001)
    assert result["first"]["curvature"] == pytest.approx(reference["first_yield"]["phi"], rel=.001)
    # Legacy crushing uses the outer strip centre. At the actual face limit,
    # integrate the parabola and descending line, with top bars elastic in tension.
    eps0 = 8/raw["Ec"]
    integral = 4*(2*eps0/3 + .925*(.003-eps0))
    a = 3*.79*29000*3
    b = 3*.79*(60-29000*.003)
    k = (-b+sqrt(b*b+4*a*24*integral))/(2*a)
    assert result["curve"][-1]["curvature"] == pytest.approx(k, rel=1e-7)
    assert result["first"]["bar_strain"] == pytest.approx(60/29000)
    assert result["curve"][-1]["compression"] == pytest.approx(.003)
    assert result["curve"][-1]["ei"] < result["first"]["ei"]


def test_nonlinear_oblique_i_section_holds_load_and_direction_through_yield():
    raw = symmetric(secType="T-SECTION", hf_top=8, hf_bot=6, bw_input=12)
    section = FlexuralSection(raw, None)
    result = section.nonlinear(-200, -2, 3)
    mirror = section.nonlinear(-200, 20, 30)
    assert result["first"]["moment"] == pytest.approx(mirror["first"]["moment"])
    assert result["peak"]["moment"] == pytest.approx(mirror["peak"]["moment"])
    assert result["first"]["curvature"] < result["curve"][-1]["curvature"]
    for row in result["curve"][1:]:
        assert row["p"] == pytest.approx(-200, abs=1e-6)
        assert row["m2"] < 0 < row["m3"]
        assert 3*row["m2"] + 2*row["m3"] == pytest.approx(0, abs=1e-5)
        assert row["moment"] == pytest.approx(row["ei"]*row["curvature"])
    _, a, b = result["curve"][-1]["plane"]
    assert abs(3*a+2*b) > 1e-5


def test_nonlinear_invalid_direction_and_axial_overload_return_errors():
    raw = symmetric()
    payload = dict(mode="nonlinear", inputs=raw, bars=section_geometry(raw)["bars"],
                   pu=0, m2=0, m3=0)
    assert "nonzero" in json.loads(Api().biaxial_interaction(json.dumps(payload)))["error"]
    payload.update(pu=-100000, m3=1)
    assert "error" in json.loads(Api().biaxial_interaction(json.dumps(payload)))


def test_concurrent_cases_match_detailed_modes_and_isolate_unrated_rows():
    raw = symmetric()
    extreme = dict(raw, fy_flex=68, factor_overrides={"phi_c_f": 1, "phi_f_f": 1})
    row = dict(mode="strength", p=-200, m2=-300, m3=800)
    data = dict(strength=raw, extreme=extreme, bars=section_geometry(raw)["bars"],
                rows=[row, dict(row, p=-99999), dict(row, m2=None),
                      dict(row, m2=0, m3=0), dict(row, mode="extreme")])
    results = json.loads(Api().biaxial_rows(json.dumps(data)))["rows"]
    assert len(results) == 5
    assert all("error" in r and "dc" not in r for r in results[1:4])
    for result, inputs in [(results[0], raw), (results[-1], extreme)]:
        detail = FlexuralSection(inputs, data["bars"]).interaction(-200, -300, 800)
        assert result["dc"] == pytest.approx(detail["dc"])
        assert result["m2"] == pytest.approx(detail["point"]["m2"])
        assert result["m3"] == pytest.approx(detail["point"]["m3"])
    assert results[-1]["dc"] < results[0]["dc"]


def test_net_block_removes_semicircle_at_its_own_centroid():
    raw = symmetric()
    gross = FlexuralSection(raw, None)
    net = FlexuralSection(dict(raw, biaxialBlock="net"), None)
    c = 3/.85
    baseline = gross.state(0, c)
    cut = net.state(0, c)
    radius = sqrt(.79/pi)
    force = 3*.79/2*3.4*baseline["phi"]
    assert cut["displaced"] == pytest.approx(3*.79/2)
    assert cut["p"]-baseline["p"] == pytest.approx(force)
    assert cut["m3"]-baseline["m3"] == pytest.approx(-force*(15+4*radius/(3*pi)))
    assert cut["m2"] == pytest.approx(0, abs=1e-8)
    assert net.at_load(0, cut["p"])["c"] == pytest.approx(c)
    assert net.state(0, 2)["displaced"] == 0
    assert net.state(0, 5)["displaced"] == pytest.approx(3*.79)


def test_net_block_rebalances_signed_moments_and_preserves_axial_limit():
    raw = symmetric(secType="T-SECTION", hf_top=8, hf_bot=8, bw_input=12)
    gross = FlexuralSection(raw, None)
    net = FlexuralSection(dict(raw, biaxialBlock="net"), None)
    assert gross.pmin == net.pmin
    result = net.interaction(-200, -300, 800, diagrams=False)
    pt = result["point"]
    assert pt["p"] == pytest.approx(-200)
    assert pt["m2"]/pt["m3"] == pytest.approx(-3/8)
    assert result["dc"] > gross.interaction(-200, -300, 800, diagrams=False)["dc"]
    assert 0 < pt["displaced"] < 2*.79


def test_sgs_principal_axis_matches_fine_uniaxial_strip_model():
    from mphi_engine import moment_curvature_section

    raw = symmetric(s_shear=4, astm_spec="A706_60", closedTieConfirmed=True)
    ref = moment_curvature_section(raw, model="sgs", Ps=-200, n_strips=480)
    result = FlexuralSection(raw, None).seismic(-200, 0, 1)
    assert result["first"]["moment"] == pytest.approx(ref["first_yield"]["M"], rel=.0001)
    assert result["ideal"]["mp"] == pytest.approx(ref["idealised"]["Mp"], rel=.0001)
    assert result["ideal"]["ductility"] == pytest.approx(ref["idealised"]["mu_phi"], rel=.0001)
    assert max(result["strains"]) == pytest.approx(.09)


def test_sgs_oblique_concrete_limit_and_equal_area():
    raw = symmetric(s_shear=4, astm_spec="A615_60", closedTieConfirmed=True)
    result = FlexuralSection(raw, None).seismic(-200, 2, -3)
    first, ideal = result["first"], result["ideal"]
    curve = [r for r in result["curve"] if r["curvature"] >= first["curvature"]]
    assert curve[-1]["compression"] == pytest.approx(result["materials"]["eps_cu"])
    for row in curve:
        assert row["p"] == pytest.approx(-200)
        assert 3*row["m2"]+2*row["m3"] == pytest.approx(0, abs=1e-5)
    area = sum((b["curvature"]-a["curvature"])*(a["moment"]+b["moment"])/2
               for a, b in zip(curve, curve[1:]))
    ramp = (ideal["ky"]-first["curvature"])*(first["moment"]+ideal["mp"])/2
    assert ramp+(curve[-1]["curvature"]-ideal["ky"])*ideal["mp"] == pytest.approx(area)


@pytest.mark.parametrize("change", [
    {"closedTieConfirmed": False}, {"shear_legs": 4}, {"s_shear": 0}, {"astm_spec": "A706_80"},
    {"secType": "T-SECTION", "hf_top": 8, "hf_bot": 8, "bw_input": 12},
])
def test_sgs_rejects_unconfirmed_or_unsupported_confinement(change):
    raw = symmetric(astm_spec="A615_60", closedTieConfirmed=True)
    with pytest.raises(ValueError, match="SGS"):
        FlexuralSection(dict(raw, **change), None).seismic(-200, 1, 1)


def test_service_trigger_is_strict_and_uses_gross_signed_stress():
    section = FlexuralSection(symmetric(), None)
    # Modulus of rupture = 0.48 ksi, strong-axis section modulus = 5184 in^3.
    at_limit = section.service(0, 0, 1990.656)
    assert at_limit["gross_peak"] == pytest.approx(.384)
    assert not at_limit["crack_applies"]
    assert section.service(0, 0, 1990.657)["crack_applies"]
    assert not section.service(-200, 0, 2200)["crack_applies"]
    light = FlexuralSection(symmetric(factor_overrides={"lambda_f": .75}), None)
    assert light.service(0, 0, 1600)["crack_applies"]


def test_service_unequal_flange_peak_and_tension_bar_reverse_with_bending():
    raw = symmetric(secType="T-SECTION", hf_top=8, hf_bot=6, bw_input=12)
    section = FlexuralSection(raw, None)
    # Gross area = 600; remove two 6 x 22 recesses from the 24 x 36 rectangle.
    cy = (864*18-264*19)/600
    ix = 93312+864*(18-cy)**2-264*(22**2/12+(19-cy)**2)
    iy = 41472-22*(24**3-12**3)/12
    for m2, m3, bar, x, d in [(-400, 2400, 4, -12, 36), (400, -2400, 3, 12, 0)]:
        result = section.service(0, m2, m3)
        assert result["bar"] == bar
        assert (result["peak_x"], result["peak_depth"]) == pytest.approx((x, d))
        assert result["gross_peak"] == pytest.approx(m2*x/iy + m3*(d-cy)/ix)
        assert result["tensile"] == max(result["stresses"])


def test_mixed_service_rows_do_not_inherit_extreme_fy_or_report_flexural_dc():
    raw = symmetric(Ec=4000)
    cases = [dict(mode="service", p=-200, m2=0, m3=0),
             dict(mode="extreme", p=-200, m2=-400, m3=2400),
             dict(mode="service", p=0, m2=-400, m3=2400),
             dict(mode="service", p=0, m2=0, m3=100000)]
    data = dict(strength=raw, extreme=dict(raw, fy_flex=68), rows=cases, bars=section_geometry(raw)["bars"])
    axial, extreme, service, overload = json.loads(Api().biaxial_rows(json.dumps(data)))["rows"]
    assert axial["ieff"] is None and axial["bar"] is None and axial["tensile"] == 0
    assert axial["compression"] == pytest.approx(200/(864+(29000/4000-1)*6*.79))
    assert extreme["fy"] == 68 and extreme["dc"] > 0
    assert service["crack_applies"] and service["tensile"] > service["steel_limit"] == 36
    assert "dc" not in service and "dc" not in axial
    assert "error" in overload and "tensile" not in overload


def bonded(**changes):
    inputs = symmetric(Ec=4000, sectionClass="CIP_PT", nStrands=6, ductDia=2.5,
                       biaxialTendons=[dict(n=3, x=-2, d=20, fpe=155),
                                       dict(n=3, x=2, d=24, fpe=150)])
    return {**inputs, **changes}


def test_concentric_effective_prestress_reference_and_bonded_increment():
    raw = bonded(sectionClass="PP", nStrands=2, biaxialTendons=[dict(n=2, x=0, d=18, fpe=155)])
    section = FlexuralSection(raw, None)
    aps, ast = 2*.217, 6*.79
    ea = (864-aps-ast)*4000+ast*29000
    base = section.service(0, 0, 0)
    assert base["strain"] == pytest.approx(-155*aps/ea)
    assert base["fps"] == pytest.approx([155])
    assert base["initial"] == pytest.approx([155+28500*155*aps/ea])
    assert section.service(-200, 0, 0)["fps"] == pytest.approx([155-200*28500/(ea+28500*aps)])
    assert section.pmin == pytest.approx(-.8*.75*(3.4*(864-aps-ast)+60*ast-aps*(155-28500*.003)))
    assert section.pmax == pytest.approx(ast*60+aps*243)
    # Prestress does not turn a compression-controlled plane into a tension-controlled one.
    assert section.state(0, 20)["phi"] == .75


@pytest.mark.parametrize("shape", [{}, dict(secType="T-SECTION", bw_input=12, hf_top=8, hf_bot=8)])
def test_bonded_groups_equilibrium_and_concurrent_results(shape):
    raw = bonded(**shape)
    section = FlexuralSection(raw, None)
    state = section.service(0, 0, 0)
    assert state["fps"] == pytest.approx([155, 150])
    assert state["k2"] > 0 > state["k3"]
    case = dict(p=-200, m2=-300, m3=800)
    data = dict(strength=raw, extreme=dict(raw, fy_flex=68, factor_overrides={"phi_c_f": 1, "phi_f_f": 1}),
                bars=section_geometry(raw)["bars"], rows=[dict(case, mode=k) for k in ("strength", "extreme", "service")])
    strength, extreme, service = json.loads(Api().biaxial_rows(json.dumps(data)))["rows"]
    ref = section.interaction(-200, -300, 800)
    assert strength["dc"] == pytest.approx(ref["dc"])
    assert strength["fps"] == pytest.approx(ref["point"]["fps"])
    assert extreme["phi"] == 1 and extreme["dc"] < strength["dc"]
    assert len(extreme["fps"]) == 2 and max(extreme["fps"]) <= 243
    for i, (x, y) in enumerate([(-2, 2), (2, 6)]):
        delta = service["strain"]-state["strain"] + x*(service["k2"]-state["k2"]) + y*(service["k3"]-state["k3"])
        assert service["fps"][i] == pytest.approx([155, 150][i]+28500*delta)
    assert ref["point"]["p"] == pytest.approx(-200)
    assert ref["point"]["m2"]/ref["point"]["m3"] == pytest.approx(-3/8)


@pytest.mark.parametrize("change,reason", [
    (dict(nStrands=7), "Allocate"),
    (dict(sectionClass="NP"), "section class"),
    (dict(ductDia=0), "duct"),
    (dict(biaxialTendons=[dict(n=6, x=0, d=4, fpe=150)]), "overlap"),
    (dict(biaxialTendons=[dict(n=6, x=0, d=18, fpe=243)]), "below yield"),
    (dict(secType="T-SECTION", bw_input=12, hf_top=8, hf_bot=8,
          biaxialTendons=[dict(n=6, x=5, d=18, fpe=150)]), "cover"),
])
def test_bonded_layout_rejects_invalid_groups(change, reason):
    with pytest.raises(ValueError, match=reason):
        FlexuralSection(bonded(**change), None)


def test_bonded_sgs_rejected():
    raw = bonded()
    data = dict(inputs=raw, bars=section_geometry(raw)["bars"], mode="sgs", pu=0, m2=100, m3=500)
    assert "error" in json.loads(Api().biaxial_interaction(json.dumps(data)))


def test_bonded_curve_reference_and_first_strand_yield():
    raw = bonded(sectionClass="PP", biaxialTendons=[dict(n=6, x=2, d=29, fpe=205)])
    data = dict(inputs=raw, bars=section_geometry(raw)["bars"], mode="nonlinear", pu=0, m2=100, m3=500)
    result = json.loads(Api().biaxial_interaction(json.dumps(data)))
    start = result["curve"][0]
    assert start["fps"] == pytest.approx([205])
    assert result["end"] == "Strand yield"
    assert result["fps"] == pytest.approx([243])
    for row in result["curve"]:
        de, da, db = [v-w for v,w in zip(row["plane"],start["plane"])]
        assert row["fps"][0] == pytest.approx(205+28500*(de+2*da+11*db))
        assert abs(row["p"]) < 1e-6
        assert abs(row["m3"]-5*row["m2"]) < 2e-5


def test_bonded_curve_stops_at_first_loss_of_tension():
    raw = bonded(biaxialTendons=[dict(n=6, x=2, d=5, fpe=20)])
    section = FlexuralSection(raw, None)
    result = section.nonlinear(-500, 0, 1)
    assert result["end"] == "Loss of strand tension"
    assert result["fps"] == pytest.approx([0], abs=1e-6)
    assert all(row["fps"][0] > 0 for row in result["curve"][:-1])
    assert section.service(0, 0, 0)["fps"] == pytest.approx([20])


def station_request():
    raw = bonded(secType="T-SECTION", bw_input=12, hf_top=8, hf_bot=8,
                 pt_flags=dict(bonded=True, phi_w=1, srv3_tens_case="moderate"))
    bars = section_geometry(raw)["bars"]
    raw["biaxialTendons"] = [dict(n=3, x=x) for x in (-2, 2)]
    losses = dict(spans=[dict(x_left=10, x_mid=60, x_right=110, y_left=12, y_mid=24, y_right=12)],
                  jack_end="left", fpj=202.5, mu=.2, kappa=.0002, delta_set=0,
                  N_tendons=2, H=70, Msw=0, Eci=4000, fci=4)
    return dict(inputs=raw, bars=bars, losses=losses, station=35.25)


def test_station_import_interpolates_and_recovers_adsec_stresses():
    data = station_request()
    data["losses"].update(Ag=1, Ig=1, yb=0, Aps=0)  # stale uniaxial properties
    result = json.loads(Api().biaxial_station(json.dumps(data)))
    assert [(g["n"], g["x"]) for g in result["groups"]] == [(3, -2), (3, 2)]
    for group in result["groups"]:
        assert group["d"] == pytest.approx(21.0594)
        # Independent friction, closed-form shortening and uniform long-term loss.
        assert group["fpe"] == pytest.approx(181.20812546, abs=.0001)
    raw = dict(data["inputs"], biaxialTendons=result["groups"])
    rows = [dict(mode=m, p=-200, m2=-1200, m3=3400) for m in ("service_I_full", "service_III")]
    payload = dict(strength=raw, bars=data["bars"], rows=rows)
    checked = json.loads(Api().biaxial_rows(json.dumps(payload)))["rows"]
    assert [r["fibres"][0]["stress"] for r in checked] == pytest.approx([-1.93935751, .54213632])


def test_station_import_rejects_incompatible_load_reference_and_geometry():
    data = station_request()

    def error():
        return json.loads(Api().biaxial_station(json.dumps(data)))["error"]

    data["station"] = 9.99
    assert "outside" in error()
    data["station"] = 60
    data["losses"]["Msw"] = 100
    assert "self-weight" in error()
    data["losses"]["Msw"] = 0
    data["inputs"]["biaxialTendons"][0]["x"] = -1
    assert "centred" in error()
    data["inputs"]["biaxialTendons"][0]["x"] = -2
    data["losses"]["spans"][0]["y_mid"] = 34
    assert "cover" in error()
    data["inputs"]["sectionClass"] = "PP"
    assert "CIP" in error()


def test_station_rows_use_local_geometry_without_changing_layout_or_extreme_basis():
    request = station_request()
    raw = dict(request["inputs"], biaxialTendons=bonded()["biaxialTendons"])
    extreme = dict(raw, fy_flex=68, factor_overrides={"phi_c_f": 1, "phi_f_f": 1})
    case = dict(mode="strength", p=-200, m2=-300, m3=800)
    rows = [dict(case, station=10), dict(case, station=111), case,
            dict(case, station=60, mode="service"), dict(case, station=10, mode="extreme"),
            dict(case, station="bad"), dict(case, station=60)]
    payload = dict(strength=raw, extreme=extreme, bars=request["bars"], losses=request["losses"], rows=rows)
    start, outside, manual, service, event, invalid, mid = json.loads(Api().biaxial_rows(json.dumps(payload)))["rows"]
    assert "outside" in outside["error"] and "numeric" in invalid["error"]
    assert manual["profile"] is None
    assert start["dc"] != mid["dc"] and event["dc"] < start["dc"]
    base = FlexuralSection(raw, None)
    assert manual["dc"] == pytest.approx(base.interaction(-200, -300, 800, diagrams=False)["dc"])
    for result, source, x in [(start, raw, 10), (event, extreme, 10), (mid, raw, 60)]:
        local = json.loads(Api().biaxial_station(json.dumps(dict(request, station=x))))
        section = FlexuralSection(dict(source, biaxialTendons=local["groups"]), None)
        reference = section.interaction(-200, -300, 800, diagrams=False)
        assert result["dc"] == pytest.approx(reference["dc"])
        assert result["fps"] == pytest.approx(reference["point"]["fps"])
    midsection = FlexuralSection(dict(raw, biaxialTendons=mid["profile"]["groups"]), None)
    assert service["fps"] == pytest.approx(midsection.service(-200, -300, 800)["fps"])


@pytest.mark.parametrize("size,reference", [(8, .91082042), (9, .84784153)])
def test_station_sizing_candidates_match_adsec_target_decision(size, reference):
    data = station_request()
    data["strength"] = dict(data.pop("inputs"), biaxialTendons=bonded()["biaxialTendons"],
                            codeEdition="FED", cover=1.5, biaxialBlock="net")
    data["bars"] = [dict(bar, size=size) for bar in data["bars"]]
    data["rows"] = [dict(mode="strength", station=station, p=-200, m2=m2, m3=m3)
                    for station, m2, m3 in [(60, -2400, 6400), (10, -2250, 6000)]]
    results = json.loads(Api().biaxial_rows(json.dumps(data)))["rows"]
    governing = max(results, key=lambda r: r["dc"])
    assert governing["profile"]["station"] == 10
    assert governing["dc"] == pytest.approx(reference, rel=.004)
    assert (governing["dc"] <= .9) == (reference <= .9)


def test_station_gross_stresses_at_zero_and_interpolated_station():
    data = station_request()
    data["strength"] = dict(data.pop("inputs"), biaxialTendons=bonded()["biaxialTendons"])
    data["losses"]["spans"][0].update(x_left=0, x_mid=50, x_right=100)
    data["rows"] = [dict(mode=m, station=x, p=-250, m2=1100, m3=1720)
                    for x in (0, 25.25) for m in ("service_I_full", "service_III")]
    start, _, low, high = json.loads(Api().biaxial_rows(json.dumps(data)))["rows"]
    assert start["profile"]["groups"][0]["d"] == 12
    assert low["profile"]["groups"][0]["d"] == pytest.approx(21.0594)
    # Independent station loss equations and AdSec gross elastic planes.
    assert low["fibres"][0]["stress"] == pytest.approx(-1.608715765, abs=2e-7)
    assert high["fibres"][0]["stress"] == pytest.approx(.051238267, abs=2e-7)


def test_pt_gross_stages_against_adsec_i_section():
    raw = bonded(sectionClass="PP", secType="T-SECTION", bw_input=12, hf_top=8, hf_bot=8,
                 fci=3, pt_flags=dict(bonded=True, phi_w=.8, srv3_tens_case="severe"))
    for t, stress in zip(raw["biaxialTendons"], (190, 180)):
        t["fpi"] = stress
    modes = ("temporary", "service_I_sust", "service_I_full", "service_III")
    data = dict(strength=raw, bars=section_geometry(raw)["bars"],
                rows=[dict(mode=m, p=-400, m2=2200, m3=-3000) for m in modes])
    transfer, sustained, full, tension = json.loads(Api().biaxial_rows(json.dumps(data)))["rows"]
    # Independent AdSec gross elastic section, signed corner stresses in ksi.
    assert [f["stress"] for f in transfer["fibres"]] == pytest.approx([-3.10661361, 1.05254310])
    assert [(f["x"], f["depth"]) for f in transfer["fibres"]] == [(-12, 36), (12, 0)]
    assert transfer["ratio"] == pytest.approx(1.05254310/(.0948*sqrt(3)))
    assert transfer["fibres"][0]["limit"] == pytest.approx(.65*3)
    assert sustained["ratio"] == pytest.approx(3.00079691/(.45*4))
    assert full["ratio"] == pytest.approx(3.00079691/(.60*.8*4))
    assert tension["ratio"] == pytest.approx(1.08235139/(.0948*2))


def test_gross_checks_do_not_substitute_missing_stage_inputs():
    raw = bonded(sectionClass="PP", codeEdition="FED", fci=3,
                 pt_flags=dict(bonded=True, srv3_tens_case="moderate"))
    data = dict(strength=raw, bars=section_geometry(raw)["bars"],
                rows=[dict(mode=m, p=0, m2=0, m3=0) for m in ("temporary", "service_I_full", "service_III")])
    transfer, total, tension = json.loads(Api().biaxial_rows(json.dumps(data)))["rows"]
    assert "transfer stress" in transfer["error"]
    assert "Web reduction" in total["error"]
    assert tension["ratio"] == 0
    raw["sectionClass"] = "CIP_PT"
    assert "pretensioned" in json.loads(Api().biaxial_rows(json.dumps(data)))["rows"][0]["error"]


def test_bonded_nonlinear_i_section_adsec_recovery():
    raw = bonded(secType="T-SECTION", bw_input=12, hf_top=8, hf_bot=8)
    result = FlexuralSection(raw, None).nonlinear(-200, -3, 8)
    assert result["end"] == "Concrete compression"
    for row, recovered in [(result["first"], (-3088.7774, 8236.7284)),
                           (result["curve"][-1], (-3398.1233, 9061.6206))]:
        assert row["p"] == pytest.approx(-200, abs=1e-6)
        assert (row["m2"], row["m3"]) == pytest.approx(recovered, rel=.0001)
    assert result["curve"][-1]["compression"] == pytest.approx(.003)


def test_bonded_i_section_against_adsec_reference_planes():
    # AdSec API 2.0.4.234, custom elastic law. Equal moduli only for this
    # independent service solve; see the verification register for the mixed check.
    raw = bonded(secType="T-SECTION", bw_input=12, hf_top=8, hf_bot=8, biaxialBlock="net")
    service = FlexuralSection(dict(raw, Es=28500), None).service(0, 500, 3000)
    assert service["fps"] == pytest.approx([155.578735, 152.661950], abs=.001)
    assert (service["k2"], service["k3"]) == pytest.approx((8.421321e-6, 7.774082e-6), abs=3e-9)
    # Separate material resultants, rebalanced at P = -200 kip with Es = 29000 ksi.
    extreme = dict(raw, fy_flex=68, factor_overrides={"phi_c_f": 1, "phi_f_f": 1})
    for inputs, target in [(raw, (-2811.723, 7497.945)), (extreme, (-3388.983, 9037.305))]:
        pt = FlexuralSection(inputs, None).interaction(-200, -300, 800, diagrams=False)["point"]
        assert (pt["m2"], pt["m3"]) == pytest.approx(target, rel=.004)
