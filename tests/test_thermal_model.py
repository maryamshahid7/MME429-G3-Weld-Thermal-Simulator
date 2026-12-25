"""Comprehensive automated verification suite for the Weld Thermal Simulator.

Covers:
  - All 3 mandatory MME-429(L) self-checks:
      TEST 1: Doubling current increases HAZ width (both 3D and 2D).
      TEST 2: Increasing preheat increases t8/5 (both 3D and 2D).
      TEST 3: Temperature isotherms are symmetric about y = 0 (both 3D and 2D).
  - Independent numerical checks of every governing equation & unit conversion.
  - Consistency between scipy.special.k0 and scaled scipy.special.k0e formulation.
  - Singularity safety at (xi=0, y=0) and far-tail overflow safety (xi << 0).
  - AUTO thick/thin transition continuity and Kou τ agreement.
  - Input validation & robustness against zero speed, negative/missing inputs.
"""

from __future__ import annotations

import math
import numpy as np
import pytest

from app.thermal_model import (
    DEFAULT_MILD_STEEL,
    MaterialProperties,
    WeldingParams,
    adams_haz_width_mm,
    adams_peak_temperature,
    calculate_heat_input,
    compute_cooling_metrics,
    compute_temperature_grid,
    compute_thermal_cycles,
    cooling_rate_thick_3d,
    cooling_rate_thin_2d,
    find_isotherm_half_width_mm,
    peak_temperature_2d,
    peak_temperature_3d,
    predict_weld_zones,
    relative_plate_thickness_tau,
    rosenthal_thick_3d,
    rosenthal_thin_2d,
    run_simulation,
    select_thermal_model,
    t85_thick_3d,
    t85_thin_2d,
    transition_thickness_mm,
)
from app.validation import validate_welding_inputs


# ===========================================================================
# MANDATORY SELF-CHECKS (MME-429(L) Manual Part 6)
# ===========================================================================
@pytest.mark.parametrize("model_choice", ["THICK", "THIN"])
def test_self_check_1_doubling_current_increases_haz_width(model_choice: str) -> None:
    """TEST 1: Doubling welding current must increase HAZ width (all else fixed)."""
    base = WeldingParams(
        process="GTAW",
        voltage_v=12.0,
        current_a=120.0,
        speed_mm_s=2.0,
        thickness_mm=6.0,
        preheat_c=25.0,
        model_choice=model_choice,
    )
    doubled = WeldingParams(
        process="GTAW",
        voltage_v=12.0,
        current_a=240.0,
        speed_mm_s=2.0,
        thickness_mm=6.0,
        preheat_c=25.0,
        model_choice=model_choice,
    )
    z1 = predict_weld_zones(base)
    z2 = predict_weld_zones(doubled)
    assert z2["haz_width_mm"] > z1["haz_width_mm"]
    assert z2["fz_width_mm"] > z1["fz_width_mm"]
    assert z2["adams_haz_width_mm"] == pytest.approx(2.0 * z1["adams_haz_width_mm"], rel=1e-9)


@pytest.mark.parametrize("model_choice", ["THICK", "THIN"])
def test_self_check_2_increasing_preheat_increases_t85(model_choice: str) -> None:
    """TEST 2: Increasing preheat temperature must increase t8/5."""
    p_low = WeldingParams(
        process="SMAW",
        voltage_v=24.0,
        current_a=140.0,
        speed_mm_s=3.0,
        thickness_mm=10.0,
        preheat_c=25.0,
        model_choice=model_choice,
    )
    p_high = WeldingParams(
        process="SMAW",
        voltage_v=24.0,
        current_a=140.0,
        speed_mm_s=3.0,
        thickness_mm=10.0,
        preheat_c=150.0,
        model_choice=model_choice,
    )
    c_low = compute_cooling_metrics(p_low)
    c_high = compute_cooling_metrics(p_high)
    assert c_high["t85_selected_s"] > c_low["t85_selected_s"]
    assert c_high["cooling_rate_selected_c_s"] < c_low["cooling_rate_selected_c_s"]


@pytest.mark.parametrize("model_choice", ["THICK", "THIN"])
def test_self_check_3_temperature_isotherms_symmetric_about_weld_line(model_choice: str) -> None:
    """TEST 3: Temperature field T(xi, y) must equal T(xi, -y) to machine precision."""
    params = WeldingParams(
        process="GTAW",
        voltage_v=12.0,
        current_a=120.0,
        speed_mm_s=2.0,
        thickness_mm=5.0,
        preheat_c=25.0,
        model_choice=model_choice,
    )
    grid = compute_temperature_grid(params, nx=120, ny=101)
    T = grid["T_raw_c"]
    max_asym = float(np.max(np.abs(T - T[::-1, :])))
    assert max_asym < 1e-10


# ===========================================================================
# EQUATION & DIMENSIONAL INDEPENDENT VERIFICATION
# ===========================================================================
def test_net_heat_input_conversion_and_efficiencies() -> None:
    # Manual snippet: eta=0.6, V=12, I=120, v=2 mm/s -> q=864 W, Hnet=432 J/mm = 0.432 kJ/mm
    hi = calculate_heat_input(12.0, 120.0, 2.0, 0.6)
    assert hi["q_gross_w"] == pytest.approx(1440.0)
    assert hi["q_net_w"] == pytest.approx(864.0)
    assert hi["h_net_j_mm"] == pytest.approx(432.0)
    assert hi["h_net_kj_mm"] == pytest.approx(0.432)
    assert hi["h_net_j_m"] == pytest.approx(432000.0)

    # Check automatic process efficiencies
    assert WeldingParams(process="GTAW").efficiency == pytest.approx(0.60)
    assert WeldingParams(process="SMAW").efficiency == pytest.approx(0.80)


def test_rosenthal_3d_matches_direct_formula() -> None:
    # Direct hand check: q=864 W, k=40, alpha=9e-6, v=2e-3, T0=25, at xi=-0.005 m, y=0.003 m
    xi, y = -0.005, 0.003
    r = math.sqrt(xi**2 + y**2 + 1e-8)
    expected = 25.0 + (864.0 / (2.0 * math.pi * 40.0 * r)) * math.exp(
        -2e-3 * (r + xi) / (2.0 * 9e-6)
    )
    actual = float(rosenthal_thick_3d(xi, y, 864.0, 2e-3, 40.0, 9e-6, 25.0, eps_m=1e-4))
    assert actual == pytest.approx(expected, rel=1e-12)


def test_rosenthal_2d_scaled_matches_unscaled_k0_and_avoids_nan() -> None:
    xi = np.linspace(-0.02, 0.005, 50)
    y = np.full_like(xi, 0.003)
    t_scaled = rosenthal_thin_2d(xi, y, 864.0, 2e-3, 0.004, 40.0, 9e-6, 25.0, use_unscaled_k0=False)
    t_unscaled = rosenthal_thin_2d(xi, y, 864.0, 2e-3, 0.004, 40.0, 9e-6, 25.0, use_unscaled_k0=True)
    assert np.allclose(t_scaled, t_unscaled, rtol=1e-12)

    # Singularity at (0, 0) and extreme weld tail xi = -5.0 m must stay finite
    t_origin = float(rosenthal_thin_2d(0.0, 0.0, 864.0, 2e-3, 0.004, 40.0, 9e-6, 25.0))
    t_far_tail = float(rosenthal_thin_2d(-5.0, 0.002, 864.0, 10e-3, 0.004, 40.0, 9e-6, 25.0))
    assert math.isfinite(t_origin) and t_origin > 25.0
    assert math.isfinite(t_far_tail) and t_far_tail >= 25.0


def test_adams_equation_exact_inversion() -> None:
    # At Y=0, Tp must equal Tm
    tp_at_fb = float(adams_peak_temperature(0.0, 500e3, 4.0, 4.5e6, 25.0, 1510.0))
    assert tp_at_fb == pytest.approx(1510.0, rel=1e-12)

    # Round-trip Y(727 °C) -> Tp(Y) == 727 °C
    y_haz = adams_haz_width_mm(727.0, 500e3, 4.0, 4.5e6, 25.0, 1510.0)
    assert y_haz > 0.0
    tp_check = float(adams_peak_temperature(y_haz, 500e3, 4.0, 4.5e6, 25.0, 1510.0))
    assert tp_check == pytest.approx(727.0, rel=1e-10)


def test_cooling_rate_hand_checks() -> None:
    # Thick plate: k=40, T=550, T0=25, Hnet=1e6 J/m -> 2*pi*40*(525)^2 / 1e6 = 69.2721...
    cr3 = cooling_rate_thick_3d(550.0, 25.0, 1.0e6, 40.0)
    assert cr3 == pytest.approx(2.0 * math.pi * 40.0 * 525.0**2 / 1.0e6, rel=1e-12)

    # Thin plate: k=40, rhoC=4.5e6, g=4mm, Hnet=0.5e6 J/m, T=550, T0=25
    expected_cr2 = 2.0 * math.pi * 40.0 * 4.5e6 * (0.004 / 0.5e6) ** 2 * (525.0**3)
    cr2 = cooling_rate_thin_2d(550.0, 25.0, 0.5e6, 4.0, 40.0, 4.5e6)
    assert cr2 == pytest.approx(expected_cr2, rel=1e-12)
    assert cr3 > 0.0 and cr2 > 0.0


def test_t85_en1011_2_and_auto_transition_continuity() -> None:
    # Hand check at Q=1.0 kJ/mm, T0=20 °C
    t3 = t85_thick_3d(1.0, 20.0)
    expected_t3 = (6700.0 - 100.0) * 1.0 * (1.0 / 480.0 - 1.0 / 780.0)
    assert t3 == pytest.approx(expected_t3, rel=1e-12)

    # At d = d_trans, 2D and 3D t8/5 must be identical!
    d_trans = transition_thickness_mm(1.0, 20.0)
    t2_at_trans = t85_thin_2d(1.0, d_trans, 20.0)
    assert t2_at_trans == pytest.approx(t3, rel=1e-12)

    # AUTO selects 2D below d_trans and 3D above d_trans
    sel_thin = select_thermal_model("AUTO", d_trans * 0.5, 1.0, 20.0)
    sel_thick = select_thermal_model("AUTO", d_trans * 1.5, 1.0, 20.0)
    assert sel_thin["resolved_model"] == "2D"
    assert sel_thick["resolved_model"] == "3D"
    assert sel_thin["tau"] < sel_thick["tau"]


def test_peak_temperature_3d_agrees_with_direct_numerical_max() -> None:
    y_m = 0.004
    q_w, v_m_s = 1500.0, 3e-3
    tp_exact, xi_peak = peak_temperature_3d(y_m, q_w, v_m_s, 40.0, 9e-6, 25.0)
    xi_grid = np.linspace(-0.04, 0.0, 4000)
    t_grid = rosenthal_thick_3d(xi_grid, y_m, q_w, v_m_s, 40.0, 9e-6, 25.0, eps_m=0.0)
    assert tp_exact == pytest.approx(float(np.max(t_grid)), rel=1e-4)
    assert xi_peak < 0.0


def test_haz_subzone_ordering_and_thermal_cycles() -> None:
    params = WeldingParams(
        process="SMAW",
        voltage_v=24.0,
        current_a=150.0,
        speed_mm_s=3.0,
        thickness_mm=12.0,
        preheat_c=25.0,
        model_choice="AUTO",
    )
    sim = run_simulation(params)
    assert sim["ok"] is True
    z = sim["zones"]
    # Sub-zone boundaries must expand outward monotonically
    assert 0.0 < z["fz_half_width_mm"] < z["y_cghaz_mm"] < z["y_fghaz_mm"] < z["y_ichaz_mm"]
    # Sum of CGHAZ + FGHAZ + ICHAZ must equal total single-sided HAZ width
    subzone_sum = z["cghaz_width_mm"] + z["fghaz_width_mm"] + z["ichaz_width_mm"]
    assert subzone_sum == pytest.approx(z["haz_width_mm"], rel=1e-9)

    # Thermal cycles: closer distance must reach higher peak temperature
    tc = compute_thermal_cycles([z["fz_half_width_mm"] + 0.5, z["y_ichaz_mm"] + 1.0], params)
    assert tc["cycles"][0]["peak_temp_c"] > tc["cycles"][1]["peak_temp_c"]


def test_input_validation_robustness() -> None:
    # Zero travel speed -> blocking error
    v_zero = validate_welding_inputs(20.0, 120.0, 0.0, 6.0, 25.0, 0.8)
    assert not v_zero.is_valid
    assert any("speed" in e.lower() for e in v_zero.errors)

    # Negative current & voltage -> blocking errors
    v_neg = validate_welding_inputs(-12.0, -100.0, 2.0, 6.0, 25.0, 0.6)
    assert not v_neg.is_valid
    assert len(v_neg.errors) >= 2

    # Missing / None / NaN inputs -> blocking error without crashing
    v_miss = validate_welding_inputs(None, float("nan"), "", 6.0, 25.0, 0.6)
    assert not v_miss.is_valid

    # Zero plate thickness -> blocking error
    v_thk = validate_welding_inputs(12.0, 120.0, 2.0, 0.0, 25.0, 0.6)
    assert not v_thk.is_valid

    # Valid run_simulation with zero speed returns ok=False instead of raising
    res = run_simulation(WeldingParams(speed_mm_s=0.0))
    assert res["ok"] is False
