"""Input validation utilities for the Weld Thermal Simulator.

All numerical inputs are checked for missing values, non-finite values,
physical impossibilities (e.g., zero travel speed, negative current/voltage,
preheat >= 500 °C for t8/5), and unrealistic engineering ranges.
Warnings are returned as structured text messages so the UI never crashes
and never relies on colour alone.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, List, Optional


@dataclass
class ValidationResult:
    """Container for validation errors (blocking) and warnings (advisory)."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0


def _is_missing_or_nan(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str) and val.strip() == "":
        return True
    try:
        f = float(val)
    except (TypeError, ValueError):
        return True
    return not math.isfinite(f)


def validate_welding_inputs(
    voltage_v: Any,
    current_a: Any,
    speed_mm_s: Any,
    thickness_mm: Any,
    preheat_c: Any,
    efficiency: Any,
    model_choice: str = "AUTO",
    k_w_mk: Any = 40.0,
    rho_c_j_m3k: Any = 4.5e6,
    alpha_m2_s: Any = 9.0e-6,
    t_melt_c: Any = 1510.0,
    a1_c: Any = 727.0,
    a3_c: Any = 880.0,
    t_cghaz_c: Any = 1100.0,
) -> ValidationResult:
    """Validate all welding process and material inputs.

    Returns a ValidationResult with blocking `errors` and non-blocking `warnings`.
    """
    res = ValidationResult()

    required_fields = {
        "Voltage (V)": voltage_v,
        "Current (A)": current_a,
        "Travel speed (mm/s)": speed_mm_s,
        "Plate thickness (mm)": thickness_mm,
        "Preheat temperature (°C)": preheat_c,
        "Arc efficiency (η)": efficiency,
        "Thermal conductivity k (W/m·K)": k_w_mk,
        "Volumetric heat capacity ρC (J/m³·K)": rho_c_j_m3k,
        "Thermal diffusivity α (m²/s)": alpha_m2_s,
        "Melting temperature Tm (°C)": t_melt_c,
        "A1 temperature (°C)": a1_c,
        "A3 temperature (°C)": a3_c,
        "CGHAZ threshold (°C)": t_cghaz_c,
    }

    for label, val in required_fields.items():
        if _is_missing_or_nan(val):
            res.errors.append(f"Missing or non-numeric input: {label} must be a valid finite number.")

    if not res.is_valid:
        return res

    v_val = float(voltage_v)
    i_val = float(current_a)
    spd = float(speed_mm_s)
    thk = float(thickness_mm)
    t0 = float(preheat_c)
    eta = float(efficiency)
    k = float(k_w_mk)
    rc = float(rho_c_j_m3k)
    alp = float(alpha_m2_s)
    tm = float(t_melt_c)
    a1 = float(a1_c)
    a3 = float(a3_c)
    tcg = float(t_cghaz_c)

    # Hard physical / mathematical constraints
    if v_val <= 0:
        res.errors.append(f"Voltage must be strictly positive (entered {v_val} V).")
    if i_val <= 0:
        res.errors.append(f"Welding current must be strictly positive (entered {i_val} A).")
    if spd <= 0:
        res.errors.append(
            f"Travel speed must be strictly positive (entered {spd} mm/s). "
            "Zero travel speed causes division by zero in net heat input Hnet = ηVI/v."
        )
    if thk <= 0:
        res.errors.append(f"Plate thickness must be strictly positive (entered {thk} mm).")
    if not (0.0 < eta <= 1.0):
        res.errors.append(f"Arc efficiency η must be in the range (0, 1.0] (entered {eta}).")
    if k <= 0:
        res.errors.append(f"Thermal conductivity k must be positive (entered {k} W/m·K).")
    if rc <= 0:
        res.errors.append(f"Volumetric heat capacity ρC must be positive (entered {rc} J/m³·K).")
    if alp <= 0:
        res.errors.append(f"Thermal diffusivity α must be positive (entered {alp} m²/s).")

    if t0 < -50.0:
        res.errors.append(f"Preheat / initial temperature ({t0} °C) is unrealistically low (< -50 °C).")
    if t0 >= a1:
        res.errors.append(
            f"Preheat temperature ({t0} °C) must be strictly below A1 ({a1} °C) and Tm ({tm} °C)."
        )
    if not (a1 < a3 < tcg < tm):
        res.errors.append(
            f"Critical temperatures must satisfy A1 ({a1} °C) < A3 ({a3} °C) "
            f"< CGHAZ ({tcg} °C) < Tm ({tm} °C)."
        )

    valid_models = {"AUTO", "THICK", "THIN", "3D", "2D"}
    if str(model_choice).strip().upper() not in valid_models:
        res.errors.append(
            f"Invalid thermal model '{model_choice}'. Choose one of: AUTO, THICK (3D), THIN (2D)."
        )

    if not res.is_valid:
        return res

    # Engineering realism & model-validity warnings (non-blocking)
    if v_val < 5.0 or v_val > 60.0:
        res.warnings.append(
            f"Unusual arc voltage ({v_val:.1f} V): typical arc welding voltages are 8–45 V."
        )
    if i_val < 10.0 or i_val > 1500.0:
        res.warnings.append(
            f"Unusual welding current ({i_val:.1f} A): typical GTAW/SMAW currents are 30–500 A."
        )
    if spd < 0.3 or spd > 50.0:
        res.warnings.append(
            f"Unusual travel speed ({spd:.2f} mm/s): typical manual/mechanized arc speeds are 1–15 mm/s."
        )
    if thk < 0.5 or thk > 200.0:
        res.warnings.append(
            f"Unusual plate thickness ({thk:.2f} mm): verify units (mm) and model applicability."
        )
    if t0 >= 500.0:
        res.warnings.append(
            f"Preheat temperature ({t0:.1f} °C) is ≥ 500 °C: EN 1011-2 t8/5 equations are undefined "
            "because the plate cannot cool down to 500 °C."
        )
    elif t0 > 350.0:
        res.warnings.append(
            f"High preheat temperature ({t0:.1f} °C): structural steels are rarely preheated above 300 °C."
        )

    h_net_kj_mm = (eta * v_val * i_val) / (spd * 1000.0)
    if h_net_kj_mm > 6.0:
        res.warnings.append(
            f"Very high net heat input ({h_net_kj_mm:.2f} kJ/mm): typical arc welding is 0.2–4.5 kJ/mm."
        )
    elif h_net_kj_mm < 0.05:
        res.warnings.append(
            f"Very low net heat input ({h_net_kj_mm:.3f} kJ/mm): weld pool may be negligible or lack fusion."
        )

    # Check consistency between k, rho_c, and alpha
    alpha_implied = k / rc
    rel_alpha_diff = abs(alp - alpha_implied) / alpha_implied
    if rel_alpha_diff > 0.15:
        res.warnings.append(
            f"Material property consistency note: α = {alp:.2e} m²/s differs by "
            f"{rel_alpha_diff * 100:.1f}% from k/(ρC) = {alpha_implied:.2e} m²/s."
        )

    return res


def validate_optimizer_inputs(
    target_t85_s: Any,
    t85_tolerance_s: Any,
    max_haz_mm: Any,
    current_min_a: Any,
    current_max_a: Any,
    speed_min_mm_s: Any,
    speed_max_mm_s: Any,
) -> ValidationResult:
    """Validate inputs for the Welding Procedure Optimizer."""
    res = ValidationResult()
    fields = {
        "Target t8/5 (s)": target_t85_s,
        "t8/5 tolerance (s)": t85_tolerance_s,
        "Maximum allowable HAZ width (mm)": max_haz_mm,
        "Minimum current (A)": current_min_a,
        "Maximum current (A)": current_max_a,
        "Minimum travel speed (mm/s)": speed_min_mm_s,
        "Maximum travel speed (mm/s)": speed_max_mm_s,
    }
    for label, val in fields.items():
        if _is_missing_or_nan(val):
            res.errors.append(f"Missing or non-numeric optimizer input: {label}.")
    if not res.is_valid:
        return res

    t85_t = float(target_t85_s)
    t85_tol = float(t85_tolerance_s)
    haz_max = float(max_haz_mm)
    i_min, i_max = float(current_min_a), float(current_max_a)
    v_min, v_max = float(speed_min_mm_s), float(speed_max_mm_s)

    if t85_t <= 0:
        res.errors.append("Target t8/5 must be strictly positive (s).")
    if t85_tol <= 0:
        res.errors.append("t8/5 tolerance must be strictly positive (s).")
    if haz_max <= 0:
        res.errors.append("Maximum allowable HAZ width must be strictly positive (mm).")
    if i_min <= 0 or i_max <= i_min:
        res.errors.append("Current search range must satisfy 0 < I_min < I_max (A).")
    if v_min <= 0 or v_max <= v_min:
        res.errors.append("Travel speed search range must satisfy 0 < v_min < v_max (mm/s).")

    return res
