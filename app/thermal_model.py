"""Core engineering heat-transfer and welding metallurgy model.

Implements the exact governing equations specified in the MME-429(L)
Open-Ended Lab (Experiment 12, Group 3) Student Manual:
  - Net heat input: Hnet = eta * V * I / v
  - Rosenthal 3D thick-plate moving point-source temperature field
  - Rosenthal 2D thin-plate moving line-source temperature field (using scipy.special.k0 / k0e)
  - Adams thin-plate peak-temperature equation
  - Thick-plate (3D) and thin-plate (2D) centreline cooling rates
  - EN 1011-2 Annex D t8/5 cooling times (3D and 2D) with physical AUTO selection
  - Exact peak-temperature isotherm widths for Fusion Zone (FZ) and HAZ sub-zones
  - Thermal cycles T(t) at fixed transverse distances y using t = -xi / v

References:
  [1] D. Rosenthal, Trans. ASME, 68, 849-866, 1946.
  [2] S. Kou, Welding Metallurgy, 2nd ed., Wiley, 2003, Ch. 2.
  [3] K. E. Easterling, Introduction to the Physical Metallurgy of Welding, 2nd ed., 1992.
  [4] C. M. Adams, Welding Journal, 37(5), 210s-215s, 1958.
  [5] EN 1011-2, Arc welding of ferritic steels, Annex D.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import brentq
from scipy.special import k0, k0e, k1e

try:
    from .validation import ValidationResult, validate_welding_inputs
except ImportError:
    from validation import ValidationResult, validate_welding_inputs

# ---------------------------------------------------------------------------
# Process efficiencies (MME-429(L) Manual & Kou, Welding Metallurgy, Ch. 2)
# ---------------------------------------------------------------------------
PROCESS_EFFICIENCIES: Dict[str, float] = {
    "GTAW": 0.60,
    "SMAW": 0.80,
    "GMAW": 0.85,
    "SAW": 0.95,
}

PROCESS_DESCRIPTIONS: Dict[str, str] = {
    "GTAW": "Gas Tungsten Arc Welding (TIG) — Manual default η = 0.60",
    "SMAW": "Shielded Metal Arc Welding (Stick) — Manual default η = 0.80",
    "GMAW": "Gas Metal Arc Welding (MIG/MAG) — Typical η = 0.85 (Kou, 2003)",
    "SAW": "Submerged Arc Welding — Typical η = 0.95 (Kou, 2003)",
}


@dataclass(frozen=True)
class MaterialProperties:
    """Thermophysical and transformation properties of the base metal.

    Default values match MME-429(L) Group 3 manual (citing Kou, Welding Metallurgy,
    2nd ed., Wiley, 2003, Ch. 2):
      - k = 40 W/(m·K)
      - rho_c = 4.5e6 J/(m³·K)
      - alpha = 9e-6 m²/s
      - t_melt = 1510 °C
      - a1 = 727 °C
      - a3 = 880 °C (documented midpoint of manual's 850-910 °C range for mild steel)
      - t_cghaz = 1100 °C
    """

    name: str = "Mild Steel (Default — Kou, 2003)"
    k_w_mk: float = 40.0
    rho_c_j_m3k: float = 4.5e6
    alpha_m2_s: float = 9.0e-6
    t_melt_c: float = 1510.0
    a1_c: float = 727.0
    a3_c: float = 880.0
    t_cghaz_c: float = 1100.0
    source: str = "S. Kou, Welding Metallurgy, 2nd ed., Wiley, 2003, Ch. 2"


DEFAULT_MILD_STEEL = MaterialProperties()


@dataclass(frozen=True)
class WeldingParams:
    """Welding process parameters for a single-pass simulation."""

    process: str = "GTAW"
    voltage_v: float = 12.0
    current_a: float = 120.0
    speed_mm_s: float = 2.0
    thickness_mm: float = 10.0
    preheat_c: float = 25.0
    model_choice: str = "AUTO"  # "AUTO", "THICK" (or "3D"), "THIN" (or "2D")
    efficiency_override: Optional[float] = None

    @property
    def efficiency(self) -> float:
        if self.efficiency_override is not None:
            return float(self.efficiency_override)
        return float(PROCESS_EFFICIENCIES.get(self.process.upper(), 0.60))

    @property
    def speed_m_s(self) -> float:
        return self.speed_mm_s * 1e-3

    @property
    def thickness_m(self) -> float:
        return self.thickness_mm * 1e-3


# ---------------------------------------------------------------------------
# 2.1 Net Heat Input
# ---------------------------------------------------------------------------
def calculate_heat_input(
    voltage_v: float,
    current_a: float,
    speed_mm_s: float,
    efficiency: float,
) -> Dict[str, float]:
    """Calculate arc power and gross/net heat input in engineering and SI units.

    Formula:
        Hnet = eta * V * I / v   [J/mm when v is in mm/s]
        Q    = Hnet / 1000       [kJ/mm]
    """
    if speed_mm_s <= 0:
        raise ValueError("Travel speed must be strictly positive (mm/s).")
    if voltage_v <= 0 or current_a <= 0:
        raise ValueError("Voltage (V) and current (A) must be strictly positive.")
    if not (0.0 < efficiency <= 1.0):
        raise ValueError("Arc efficiency η must lie in (0, 1].")

    q_gross_w = voltage_v * current_a
    q_net_w = efficiency * q_gross_w
    h_gross_j_mm = q_gross_w / speed_mm_s
    h_net_j_mm = q_net_w / speed_mm_s
    return {
        "q_gross_w": q_gross_w,
        "q_net_w": q_net_w,
        "h_gross_j_mm": h_gross_j_mm,
        "h_gross_kj_mm": h_gross_j_mm / 1000.0,
        "h_net_j_mm": h_net_j_mm,
        "h_net_kj_mm": h_net_j_mm / 1000.0,
        "h_net_j_m": h_net_j_mm * 1000.0,
    }


# ---------------------------------------------------------------------------
# 2.6 t8/5 (EN 1011-2, Annex D) & Physical AUTO Selection Criterion
# ---------------------------------------------------------------------------
def t85_thick_3d(q_kj_mm: float, preheat_c: float) -> float:
    """EN 1011-2 Annex D 3D (thick-plate) t8/5 cooling time in seconds.

    t8/5 = (6700 - 5*T0) * Q * [1/(500 - T0) - 1/(800 - T0)]
    where Q is net heat input in kJ/mm and T0 is preheat temperature in °C.
    """
    if q_kj_mm <= 0:
        raise ValueError("Heat input Q must be positive (kJ/mm).")
    if preheat_c >= 500.0:
        return math.nan
    return (6700.0 - 5.0 * preheat_c) * q_kj_mm * (
        1.0 / (500.0 - preheat_c) - 1.0 / (800.0 - preheat_c)
    )


def t85_thin_2d(q_kj_mm: float, thickness_mm: float, preheat_c: float) -> float:
    """EN 1011-2 Annex D 2D (thin-plate) t8/5 cooling time in seconds.

    t8/5 = (4300 - 4.3*T0) * 1e5 * (Q^2 / d^2) * [(1/(500 - T0))^2 - (1/(800 - T0))^2]
    where Q is in kJ/mm, d is plate thickness in mm, and T0 is preheat in °C.
    """
    if q_kj_mm <= 0:
        raise ValueError("Heat input Q must be positive (kJ/mm).")
    if thickness_mm <= 0:
        raise ValueError("Plate thickness d must be positive (mm).")
    if preheat_c >= 500.0:
        return math.nan
    return (
        (4300.0 - 4.3 * preheat_c)
        * 1e5
        * ((q_kj_mm / thickness_mm) ** 2)
        * ((1.0 / (500.0 - preheat_c)) ** 2 - (1.0 / (800.0 - preheat_c)) ** 2)
    )


def transition_thickness_mm(q_kj_mm: float, preheat_c: float) -> float:
    """Compute the EN 1011-2 exact transition thickness d_trans (mm).

    Defined as the plate thickness at which t8/5 (3D) == t8/5 (2D):
      - d >= d_trans  -->  3D (thick-plate) heat flow dominates
      - d <  d_trans  -->  2D (thin-plate) heat flow dominates
    """
    if q_kj_mm <= 0:
        raise ValueError("Heat input Q must be positive (kJ/mm).")
    if preheat_c >= 500.0:
        return math.nan
    num = (
        (4300.0 - 4.3 * preheat_c)
        * 1e5
        * q_kj_mm
        * ((1.0 / (500.0 - preheat_c)) ** 2 - (1.0 / (800.0 - preheat_c)) ** 2)
    )
    den = (6700.0 - 5.0 * preheat_c) * (
        1.0 / (500.0 - preheat_c) - 1.0 / (800.0 - preheat_c)
    )
    return math.sqrt(num / den)


def relative_plate_thickness_tau(
    thickness_mm: float,
    h_net_j_m: float,
    preheat_c: float,
    rho_c_j_m3k: float = 4.5e6,
    eval_temp_c: float = 550.0,
) -> float:
    """Dimensionless relative plate thickness τ (Adams / Kou, Ch. 2).

    τ = g * sqrt(rho*C * (T - T0) / Hnet)
      - τ >= 0.9: Thick plate (3D heat flow)
      - τ <= 0.6: Thin plate (2D heat flow)
      - 0.6 < τ < 0.9: Intermediate transition regime
    """
    if thickness_mm <= 0 or h_net_j_m <= 0 or eval_temp_c <= preheat_c:
        return math.nan
    g_m = thickness_mm * 1e-3
    return g_m * math.sqrt(rho_c_j_m3k * (eval_temp_c - preheat_c) / h_net_j_m)


def select_thermal_model(
    model_choice: str,
    thickness_mm: float,
    q_kj_mm: float,
    preheat_c: float,
    rho_c_j_m3k: float = 4.5e6,
) -> Dict[str, object]:
    """Resolve AUTO / THICK / THIN into '3D' or '2D' with physical diagnostics."""
    choice = model_choice.strip().upper()
    h_net_j_m = q_kj_mm * 1e6
    d_trans = transition_thickness_mm(q_kj_mm, preheat_c)
    tau = relative_plate_thickness_tau(thickness_mm, h_net_j_m, preheat_c, rho_c_j_m3k)

    # Physical recommendation from EN 1011-2 transition thickness
    if math.isfinite(d_trans):
        recommended = "3D" if thickness_mm >= d_trans else "2D"
    else:
        # Fallback if preheat >= 500 °C: use Kou τ at 727 °C
        tau_a1 = relative_plate_thickness_tau(thickness_mm, h_net_j_m, preheat_c, rho_c_j_m3k, 727.0)
        recommended = "3D" if (math.isnan(tau_a1) or tau_a1 >= 0.75) else "2D"

    if choice in {"THICK", "3D"}:
        resolved = "3D"
        selection_mode = "Manual (Thick Plate 3D)"
    elif choice in {"THIN", "2D"}:
        resolved = "2D"
        selection_mode = "Manual (Thin Plate 2D)"
    else:
        resolved = recommended
        selection_mode = (
            f"Auto → {'Thick Plate (3D)' if resolved == '3D' else 'Thin Plate (2D)'}"
        )

    if math.isfinite(tau):
        if tau >= 0.90:
            regime = "Thick-plate (3D) heat-flow regime (τ ≥ 0.90)"
            is_intermediate = False
        elif tau <= 0.60:
            regime = "Thin-plate (2D) heat-flow regime (τ ≤ 0.60)"
            is_intermediate = False
        else:
            regime = (
                "Intermediate transition regime (0.60 < τ < 0.90): plate exhibits "
                "mixed 2D/3D heat conduction; compare both thick- and thin-plate predictions."
            )
            is_intermediate = True
    else:
        regime = "Preheat ≥ 550 °C: standard τ classification unavailable."
        is_intermediate = False

    mismatch_warning = ""
    if choice in {"THICK", "3D"} and recommended == "2D":
        mismatch_warning = (
            f"Manual override note: Plate thickness ({thickness_mm:.1f} mm) is below the "
            f"EN 1011-2 transition thickness ({d_trans:.1f} mm), so 2D thin-plate heat flow "
            "is physically more representative."
        )
    elif choice in {"THIN", "2D"} and recommended == "3D":
        mismatch_warning = (
            f"Manual override note: Plate thickness ({thickness_mm:.1f} mm) exceeds the "
            f"EN 1011-2 transition thickness ({d_trans:.1f} mm), so 3D thick-plate heat flow "
            "is physically more representative."
        )

    return {
        "resolved_model": resolved,
        "recommended_model": recommended,
        "label": "Thick Plate (3D)" if resolved == "3D" else "Thin Plate (2D)",
        "selection_mode": selection_mode,
        "d_trans_mm": d_trans,
        "tau": tau,
        "regime_description": regime,
        "is_intermediate": is_intermediate,
        "mismatch_warning": mismatch_warning,
    }


def classify_t85_metallurgy(t85_s: float) -> Dict[str, str]:
    """Textual metallurgical interpretation of t8/5 for mild / C-Mn steels.

    Never relies on colour alone: provides explicit text status and guidance.
    """
    if not math.isfinite(t85_s):
        return {
            "category": "Undefined (T0 ≥ 500 °C)",
            "risk_level": "N/A",
            "microstructure_note": "EN 1011-2 t8/5 is undefined when preheat T0 ≥ 500 °C.",
            "action": "Reduce preheat below 500 °C to evaluate 800–500 °C cooling.",
        }
    if t85_s < 5.0:
        return {
            "category": "Rapid Cooling (High Hardening Risk)",
            "risk_level": "HIGH",
            "microstructure_note": (
                "Fast cooling (t8/5 < 5 s) promotes martensite/lower bainite formation in "
                "the CGHAZ, raising hardness and hydrogen-induced cold-cracking susceptibility."
            ),
            "action": "Increase preheat temperature or increase net heat input (higher current / slower speed).",
        }
    if t85_s <= 25.0:
        return {
            "category": "Moderate / Target Cooling Window",
            "risk_level": "MODERATE / ACCEPTABLE",
            "microstructure_note": (
                "Balanced cooling (5–25 s) typically favours acicular/polygonal ferrite and "
                "fine bainite in structural C-Mn steels with good strength–toughness balance."
            ),
            "action": "Verify against steel carbon equivalent (CE) and procedure qualification.",
        }
    return {
        "category": "Slow Cooling (Coarse-Grain Risk)",
        "risk_level": "ELEVATED",
        "microstructure_note": (
            "Slow cooling (t8/5 > 25 s) extends residence time above A3, promoting austenite "
            "grain coarsening, wider HAZ, and potential reduction in HAZ impact toughness."
        ),
        "action": "Reduce net heat input (faster travel speed or lower current) or lower preheat.",
    }


# ---------------------------------------------------------------------------
# 2.2 Rosenthal Thick-Plate (3D) & 2.3 Rosenthal Thin-Plate (2D)
# ---------------------------------------------------------------------------
def rosenthal_thick_3d(
    xi_m: np.ndarray | float,
    y_m: np.ndarray | float,
    q_w: float,
    v_m_s: float,
    k_w_mk: float,
    alpha_m2_s: float,
    preheat_c: float,
    z_m: np.ndarray | float = 0.0,
    eps_m: float = 1e-4,
) -> np.ndarray:
    """Rosenthal 3D thick-plate moving point heat source (semi-infinite body).

    T - T0 = [q / (2 * pi * k * R)] * exp[-v * (R + xi) / (2 * alpha)]
    where R = sqrt(xi^2 + y^2 + z^2 + eps^2) avoids the r=0 singularity.
    """
    xi = np.asarray(xi_m, dtype=float)
    y = np.asarray(y_m, dtype=float)
    z = np.asarray(z_m, dtype=float)
    r = np.sqrt(xi**2 + y**2 + z**2 + eps_m**2)
    exponent = -v_m_s * (r + xi) / (2.0 * alpha_m2_s)
    exponent = np.clip(exponent, -700.0, 0.0)
    return preheat_c + (q_w / (2.0 * np.pi * k_w_mk * r)) * np.exp(exponent)


def rosenthal_thin_2d(
    xi_m: np.ndarray | float,
    y_m: np.ndarray | float,
    q_w: float,
    v_m_s: float,
    g_m: float,
    k_w_mk: float,
    alpha_m2_s: float,
    preheat_c: float,
    eps_m: float = 1e-4,
    use_unscaled_k0: bool = False,
) -> np.ndarray:
    """Rosenthal 2D thin-plate moving line heat source (plate thickness g).

    Exact formula:
        T - T0 = [q / (2 * pi * k * g)] * exp(-v * xi / (2 * alpha)) * K0(v * r / (2 * alpha))

    Numerical stability note:
        By definition, scipy.special.k0e(u) = exp(u) * K0(u). Therefore:
            exp(-v * xi / (2 * alpha)) * K0(v * r / (2 * alpha))
          = exp(-v * (r + xi) / (2 * alpha)) * k0e(v * r / (2 * alpha))
        Since r + xi >= 0 everywhere, the exponential never overflows for large
        negative xi and k0e never underflows, eliminating inf * 0 = NaN artifacts
        while remaining algebraically identical to scipy.special.k0.
    """
    xi = np.asarray(xi_m, dtype=float)
    y = np.asarray(y_m, dtype=float)
    r = np.sqrt(xi**2 + y**2 + eps_m**2)
    arg = np.maximum(v_m_s * r / (2.0 * alpha_m2_s), 1e-12)
    prefactor = q_w / (2.0 * np.pi * k_w_mk * g_m)

    if use_unscaled_k0:
        exp_term = np.exp(np.clip(-v_m_s * xi / (2.0 * alpha_m2_s), -700.0, 700.0))
        bessel_term = k0(arg)
        delta_t = prefactor * exp_term * bessel_term
    else:
        exp_term = np.exp(np.clip(-v_m_s * (r + xi) / (2.0 * alpha_m2_s), -700.0, 0.0))
        bessel_term = k0e(arg)
        delta_t = prefactor * exp_term * bessel_term

    return preheat_c + delta_t


# ---------------------------------------------------------------------------
# 2.4 Peak Temperature (Exact Rosenthal 3D/2D + Adams Thin-Plate Equation)
# ---------------------------------------------------------------------------
def _peak_temp_3d_from_R(
    r_m: float,
    q_w: float,
    v_m_s: float,
    k_w_mk: float,
    alpha_m2_s: float,
    preheat_c: float,
) -> Tuple[float, float, float]:
    """Exact parametric peak temperature on the surface z=0 for Rosenthal 3D.

    Setting dT/dxi = 0 at fixed y gives cos(theta) = xi/R = -u/(1+u), where
    u = v*R/(2*alpha). Hence:
        y(R)  = R * sqrt(1 + 2u) / (1 + u)
        xi(R) = -R * u / (1 + u)
        Tp(R) = T0 + [q / (2 * pi * k * R)] * exp(-u / (1 + u))
    """
    u = v_m_s * r_m / (2.0 * alpha_m2_s)
    y_m = r_m * math.sqrt(1.0 + 2.0 * u) / (1.0 + u)
    xi_m = -r_m * u / (1.0 + u)
    tp_c = preheat_c + (q_w / (2.0 * math.pi * k_w_mk * r_m)) * math.exp(-u / (1.0 + u))
    return y_m, xi_m, tp_c


def peak_temperature_3d(
    y_m: float,
    q_w: float,
    v_m_s: float,
    k_w_mk: float,
    alpha_m2_s: float,
    preheat_c: float,
) -> Tuple[float, float]:
    """Return exact (Tp_c, xi_peak_m) at transverse distance y_m > 0 for Rosenthal 3D."""
    y_abs = abs(float(y_m))
    if y_abs < 1e-7:
        y_abs = 1e-7
    # Solve y(R) = y_abs for R >= y_abs. Since y(R) is strictly increasing:
    r_low = y_abs
    r_high = max(y_abs * 2.0, v_m_s * y_abs**2 / (2.0 * alpha_m2_s) + y_abs * 2.0)
    while _peak_temp_3d_from_R(r_high, q_w, v_m_s, k_w_mk, alpha_m2_s, preheat_c)[0] < y_abs:
        r_high *= 2.0
    r_star = brentq(
        lambda r: _peak_temp_3d_from_R(r, q_w, v_m_s, k_w_mk, alpha_m2_s, preheat_c)[0] - y_abs,
        r_low,
        r_high,
        xtol=1e-12,
    )
    _, xi_peak, tp_c = _peak_temp_3d_from_R(r_star, q_w, v_m_s, k_w_mk, alpha_m2_s, preheat_c)
    return tp_c, xi_peak


def _peak_temp_2d_from_u(
    u: float,
    q_w: float,
    v_m_s: float,
    g_m: float,
    k_w_mk: float,
    alpha_m2_s: float,
    preheat_c: float,
) -> Tuple[float, float, float]:
    """Exact parametric peak temperature for Rosenthal 2D as a function of u = v*r/(2*alpha).

    Setting dT/dxi = 0 at fixed y gives:
        cos(theta) = xi / r = -K0(u) / K1(u) = -k0e(u) / k1e(u)
        y(u)       = (2 * alpha / v) * u * sqrt(1 - cos^2(theta))
        xi(u)      = (2 * alpha / v) * u * cos(theta)
        Tp(u)      = T0 + [q / (2 * pi * k * g)] * exp(-u * (1 + cos(theta))) * k0e(u)
    """
    k0e_val = float(k0e(u))
    k1e_val = float(k1e(u))
    cos_t = -min(k0e_val / k1e_val, 1.0 - 1e-15)
    sin_t = math.sqrt(max(1.0 - cos_t * cos_t, 0.0))
    r_m = (2.0 * alpha_m2_s / v_m_s) * u
    y_m = r_m * sin_t
    xi_m = r_m * cos_t
    tp_c = preheat_c + (q_w / (2.0 * math.pi * k_w_mk * g_m)) * math.exp(
        -u * (1.0 + cos_t)
    ) * k0e_val
    return y_m, xi_m, tp_c


def peak_temperature_2d(
    y_m: float,
    q_w: float,
    v_m_s: float,
    g_m: float,
    k_w_mk: float,
    alpha_m2_s: float,
    preheat_c: float,
) -> Tuple[float, float]:
    """Return exact (Tp_c, xi_peak_m) at transverse distance y_m > 0 for Rosenthal 2D."""
    y_abs = abs(float(y_m))
    if y_abs < 1e-7:
        y_abs = 1e-7

    u_low = 1e-10
    u_high = max(v_m_s * y_abs / (2.0 * alpha_m2_s), 1e-4)
    while (
        _peak_temp_2d_from_u(u_high, q_w, v_m_s, g_m, k_w_mk, alpha_m2_s, preheat_c)[0]
        < y_abs
    ):
        u_high *= 2.0
    u_star = brentq(
        lambda u: _peak_temp_2d_from_u(u, q_w, v_m_s, g_m, k_w_mk, alpha_m2_s, preheat_c)[0]
        - y_abs,
        u_low,
        u_high,
        xtol=1e-12,
    )
    _, xi_peak, tp_c = _peak_temp_2d_from_u(
        u_star, q_w, v_m_s, g_m, k_w_mk, alpha_m2_s, preheat_c
    )
    return tp_c, xi_peak


def adams_peak_temperature(
    y_from_fb_mm: np.ndarray | float,
    h_net_j_m: float,
    thickness_mm: float,
    rho_c_j_m3k: float,
    preheat_c: float,
    t_melt_c: float,
) -> np.ndarray:
    """Adams thin-plate peak temperature equation (MME-429(L) Manual Eq. 2.4).

    1 / (Tp - T0) = (4.13 * rho*C * g * Y) / Hnet + 1 / (Tm - T0)

    Parameters
    ----------
    y_from_fb_mm : distance Y from the fusion boundary (mm)
    h_net_j_m    : net heat input in SI units (J/m = 1000 * J/mm)
    thickness_mm : plate thickness g (mm)
    rho_c_j_m3k  : volumetric heat capacity rho*C (J/m³·K)
    preheat_c    : initial / preheat temperature T0 (°C)
    t_melt_c     : melting temperature Tm (°C)
    """
    y_m = np.maximum(np.asarray(y_from_fb_mm, dtype=float) * 1e-3, 0.0)
    g_m = thickness_mm * 1e-3
    inv_delta_t = (4.13 * rho_c_j_m3k * g_m * y_m) / h_net_j_m + 1.0 / (t_melt_c - preheat_c)
    return preheat_c + 1.0 / inv_delta_t


def adams_haz_width_mm(
    target_temp_c: float,
    h_net_j_m: float,
    thickness_mm: float,
    rho_c_j_m3k: float,
    preheat_c: float,
    t_melt_c: float,
) -> float:
    """Solve Adams equation for distance Y (mm) from fusion boundary to target_temp_c."""
    if target_temp_c <= preheat_c or target_temp_c >= t_melt_c:
        return 0.0
    g_m = thickness_mm * 1e-3
    y_m = (h_net_j_m / (4.13 * rho_c_j_m3k * g_m)) * (
        1.0 / (target_temp_c - preheat_c) - 1.0 / (t_melt_c - preheat_c)
    )
    return max(y_m * 1000.0, 0.0)


def find_isotherm_half_width_mm(
    target_temp_c: float,
    params: WeldingParams,
    material: MaterialProperties = DEFAULT_MILD_STEEL,
    model: Optional[str] = None,
) -> float:
    """Find exact half-width y (mm) where peak temperature Tp(y) == target_temp_c."""
    if target_temp_c <= params.preheat_c:
        return math.nan

    hi = calculate_heat_input(
        params.voltage_v, params.current_a, params.speed_mm_s, params.efficiency
    )
    q_w = hi["q_net_w"]
    v_m_s = params.speed_m_s
    g_m = params.thickness_m

    if model is None:
        sel = select_thermal_model(
            params.model_choice,
            params.thickness_mm,
            hi["h_net_kj_mm"],
            params.preheat_c,
            material.rho_c_j_m3k,
        )
        resolved = str(sel["resolved_model"])
    else:
        resolved = "3D" if model.upper() in {"3D", "THICK"} else "2D"

    if resolved == "3D":
        # Solve Tp(R) == target_temp_c directly in R (strictly decreasing in R), then map to y(R)
        def f_r(r_val: float) -> float:
            return _peak_temp_3d_from_R(
                r_val, q_w, v_m_s, material.k_w_mk, material.alpha_m2_s, params.preheat_c
            )[2] - target_temp_c

        r_low = 1e-7
        while f_r(r_low) < 0.0 and r_low > 1e-11:
            r_low *= 0.1
        if f_r(r_low) < 0.0:
            return 0.0

        r_high = 1e-3
        while f_r(r_high) > 0.0 and r_high < 10.0:
            r_high *= 2.0
        if f_r(r_high) > 0.0:
            return math.nan

        r_star = brentq(f_r, r_low, r_high, xtol=1e-11)
        y_m, _, _ = _peak_temp_3d_from_R(
            r_star, q_w, v_m_s, material.k_w_mk, material.alpha_m2_s, params.preheat_c
        )
        return y_m * 1000.0

    # 2D thin-plate exact parametric root finding in u = v*r/(2*alpha)
    def f_u(u_val: float) -> float:
        return (
            _peak_temp_2d_from_u(
                u_val, q_w, v_m_s, g_m, material.k_w_mk, material.alpha_m2_s, params.preheat_c
            )[2]
            - target_temp_c
        )

    u_low = 1e-12
    if f_u(u_low) < 0.0:
        return 0.0
    u_high = 1e-2
    while f_u(u_high) > 0.0 and u_high < 1e6:
        u_high *= 2.0
    if f_u(u_high) > 0.0:
        return math.nan

    u_star = brentq(f_u, u_low, u_high, xtol=1e-11)
    y_m, _, _ = _peak_temp_2d_from_u(
        u_star, q_w, v_m_s, g_m, material.k_w_mk, material.alpha_m2_s, params.preheat_c
    )
    return y_m * 1000.0


def predict_weld_zones(
    params: WeldingParams,
    material: MaterialProperties = DEFAULT_MILD_STEEL,
    model: Optional[str] = None,
) -> Dict[str, float]:
    """Predict Fusion Zone width, HAZ width, and all four HAZ sub-zone boundaries (mm).

    Conventions (consistent with Kou, Ch. 2 and Adams equation):
      - Fusion Zone (FZ) width = full bead width across weld centreline = 2 * y(Tm)
      - HAZ width (per side)   = distance from fusion boundary to A1 (727 °C) = y(A1) - y(Tm)
      - Total outer HAZ span   = full cross-weld span between outer A1 edges = 2 * y(A1)
      - CGHAZ width (per side) = y(1100 °C) - y(Tm)
      - FGHAZ width (per side) = y(A3) - y(1100 °C)
      - ICHAZ width (per side) = y(A1) - y(A3)
      - SCHAZ reference band   = y(500 °C) - y(A1)  (tempering region below A1)
    """
    hi = calculate_heat_input(
        params.voltage_v, params.current_a, params.speed_mm_s, params.efficiency
    )
    if model is None:
        sel = select_thermal_model(
            params.model_choice,
            params.thickness_mm,
            hi["h_net_kj_mm"],
            params.preheat_c,
            material.rho_c_j_m3k,
        )
        resolved = str(sel["resolved_model"])
    else:
        resolved = "3D" if model.upper() in {"3D", "THICK"} else "2D"

    y_tm = find_isotherm_half_width_mm(material.t_melt_c, params, material, resolved)
    y_cg = find_isotherm_half_width_mm(material.t_cghaz_c, params, material, resolved)
    y_a3 = find_isotherm_half_width_mm(material.a3_c, params, material, resolved)
    y_a1 = find_isotherm_half_width_mm(material.a1_c, params, material, resolved)
    y_sc_ref = (
        find_isotherm_half_width_mm(500.0, params, material, resolved)
        if params.preheat_c < 500.0
        else math.nan
    )

    adams_haz = adams_haz_width_mm(
        material.a1_c,
        hi["h_net_j_m"],
        params.thickness_mm,
        material.rho_c_j_m3k,
        params.preheat_c,
        material.t_melt_c,
    )
    adams_cghaz = adams_haz_width_mm(
        material.t_cghaz_c,
        hi["h_net_j_m"],
        params.thickness_mm,
        material.rho_c_j_m3k,
        params.preheat_c,
        material.t_melt_c,
    )
    adams_a3 = adams_haz_width_mm(
        material.a3_c,
        hi["h_net_j_m"],
        params.thickness_mm,
        material.rho_c_j_m3k,
        params.preheat_c,
        material.t_melt_c,
    )

    return {
        "model": resolved,
        "fz_half_width_mm": y_tm,
        "fz_width_mm": 2.0 * y_tm,
        "y_cghaz_mm": y_cg,
        "y_fghaz_mm": y_a3,
        "y_ichaz_mm": y_a1,
        "y_schaz_500c_mm": y_sc_ref,
        "haz_width_mm": max(y_a1 - y_tm, 0.0),
        "total_haz_span_mm": 2.0 * y_a1,
        "cghaz_width_mm": max(y_cg - y_tm, 0.0),
        "fghaz_width_mm": max(y_a3 - y_cg, 0.0),
        "ichaz_width_mm": max(y_a1 - y_a3, 0.0),
        "schaz_500c_width_mm": max(y_sc_ref - y_a1, 0.0) if math.isfinite(y_sc_ref) else math.nan,
        "adams_haz_width_mm": adams_haz,
        "adams_cghaz_width_mm": adams_cghaz,
        "adams_fghaz_width_mm": max(adams_a3 - adams_cghaz, 0.0),
        "adams_ichaz_width_mm": max(adams_haz - adams_a3, 0.0),
    }


# ---------------------------------------------------------------------------
# 2.5 Centreline Cooling Rate
# ---------------------------------------------------------------------------
def cooling_rate_thick_3d(
    temp_c: float,
    preheat_c: float,
    h_net_j_m: float,
    k_w_mk: float = 40.0,
) -> float:
    """Thick-plate (3D) centreline cooling rate magnitude |dT/dt| in °C/s.

    |dT/dt| = 2 * pi * k * (T - T0)^2 / Hnet
    (Positive magnitude; physically temperature decreases with time.)
    """
    if temp_c <= preheat_c:
        return 0.0
    return 2.0 * math.pi * k_w_mk * ((temp_c - preheat_c) ** 2) / h_net_j_m


def cooling_rate_thin_2d(
    temp_c: float,
    preheat_c: float,
    h_net_j_m: float,
    thickness_mm: float,
    k_w_mk: float = 40.0,
    rho_c_j_m3k: float = 4.5e6,
) -> float:
    """Thin-plate (2D) centreline cooling rate magnitude |dT/dt| in °C/s.

    |dT/dt| = 2 * pi * k * (rho*C) * (g / Hnet)^2 * (T - T0)^3
    (Positive magnitude; physically temperature decreases with time.)
    """
    if temp_c <= preheat_c:
        return 0.0
    g_m = thickness_mm * 1e-3
    return (
        2.0
        * math.pi
        * k_w_mk
        * rho_c_j_m3k
        * ((g_m / h_net_j_m) ** 2)
        * ((temp_c - preheat_c) ** 3)
    )


def compute_cooling_metrics(
    params: WeldingParams,
    material: MaterialProperties = DEFAULT_MILD_STEEL,
    model: Optional[str] = None,
    eval_temp_c: float = 550.0,
) -> Dict[str, object]:
    """Compute both 3D and 2D cooling rates (°C/s) and EN 1011-2 t8/5 (s)."""
    hi = calculate_heat_input(
        params.voltage_v, params.current_a, params.speed_mm_s, params.efficiency
    )
    sel = select_thermal_model(
        params.model_choice if model is None else model,
        params.thickness_mm,
        hi["h_net_kj_mm"],
        params.preheat_c,
        material.rho_c_j_m3k,
    )
    resolved = str(sel["resolved_model"])

    cr_3d = cooling_rate_thick_3d(
        eval_temp_c, params.preheat_c, hi["h_net_j_m"], material.k_w_mk
    )
    cr_2d = cooling_rate_thin_2d(
        eval_temp_c,
        params.preheat_c,
        hi["h_net_j_m"],
        params.thickness_mm,
        material.k_w_mk,
        material.rho_c_j_m3k,
    )
    cr_selected = cr_3d if resolved == "3D" else cr_2d

    t85_3d = t85_thick_3d(hi["h_net_kj_mm"], params.preheat_c)
    t85_2d = t85_thin_2d(hi["h_net_kj_mm"], params.thickness_mm, params.preheat_c)
    t85_selected = t85_3d if resolved == "3D" else t85_2d

    return {
        "resolved_model": resolved,
        "model_label": sel["label"],
        "eval_temp_c": eval_temp_c,
        "cooling_rate_3d_c_s": cr_3d,
        "cooling_rate_2d_c_s": cr_2d,
        "cooling_rate_selected_c_s": cr_selected,
        "t85_3d_s": t85_3d,
        "t85_2d_s": t85_2d,
        "t85_selected_s": t85_selected,
        "d_trans_mm": sel["d_trans_mm"],
        "tau": sel["tau"],
        "regime_description": sel["regime_description"],
        "metallurgy": classify_t85_metallurgy(t85_selected),
    }


# ---------------------------------------------------------------------------
# 2D Temperature Field Grid & Thermal Cycles
# ---------------------------------------------------------------------------
def compute_temperature_grid(
    params: WeldingParams,
    material: MaterialProperties = DEFAULT_MILD_STEEL,
    model: Optional[str] = None,
    x_min_mm: Optional[float] = None,
    x_max_mm: Optional[float] = None,
    y_max_mm: Optional[float] = None,
    nx: int = 320,
    ny: int = 200,
    cap_temp_c: float = 2500.0,
) -> Dict[str, object]:
    """Compute a 2D (xi, y) surface temperature grid in mm and °C.

    If domain bounds are omitted, automatically sizes the window around the
    predicted HAZ outer boundary so contours are always well-framed.
    """
    hi = calculate_heat_input(
        params.voltage_v, params.current_a, params.speed_mm_s, params.efficiency
    )
    sel = select_thermal_model(
        params.model_choice if model is None else model,
        params.thickness_mm,
        hi["h_net_kj_mm"],
        params.preheat_c,
        material.rho_c_j_m3k,
    )
    resolved = str(sel["resolved_model"])
    zones = predict_weld_zones(params, material, resolved)

    y_ref = max(zones["y_ichaz_mm"], 2.0)
    if not math.isfinite(y_ref):
        y_ref = 10.0

    y_lim = float(y_max_mm) if y_max_mm is not None else max(round(y_ref * 2.2, 1), 6.0)
    # Find tail extent where centreline drops near 400 °C for clean framing
    x_back = float(x_min_mm) if x_min_mm is not None else -max(round(y_lim * 3.5, 1), 25.0)
    x_front = float(x_max_mm) if x_max_mm is not None else max(round(y_lim * 0.9, 1), 6.0)

    x_mm = np.linspace(x_back, x_front, nx)
    # Bit-for-bit antisymmetric y-grid about y = 0 guarantees exact IEEE-754 symmetry
    n_half = max(ny // 2, 2)
    y_pos = np.linspace(0.0, y_lim, n_half + 1)
    y_mm = np.concatenate((-y_pos[:0:-1], y_pos))
    X_mm, Y_mm = np.meshgrid(x_mm, y_mm)

    X_m = X_mm * 1e-3
    Y_m = Y_mm * 1e-3

    if resolved == "3D":
        T_raw = rosenthal_thick_3d(
            X_m,
            Y_m,
            hi["q_net_w"],
            params.speed_m_s,
            material.k_w_mk,
            material.alpha_m2_s,
            params.preheat_c,
        )
    else:
        T_raw = rosenthal_thin_2d(
            X_m,
            Y_m,
            hi["q_net_w"],
            params.speed_m_s,
            params.thickness_m,
            material.k_w_mk,
            material.alpha_m2_s,
            params.preheat_c,
        )

    T_display = np.clip(T_raw, params.preheat_c, cap_temp_c)

    return {
        "x_mm": x_mm,
        "y_mm": y_mm,
        "X_mm": X_mm,
        "Y_mm": Y_mm,
        "T_raw_c": T_raw,
        "T_c": T_display,
        "resolved_model": resolved,
        "model_label": sel["label"],
        "zones": zones,
    }


def compute_thermal_cycles(
    distances_mm: Sequence[float],
    params: WeldingParams,
    material: MaterialProperties = DEFAULT_MILD_STEEL,
    model: Optional[str] = None,
    t_min_s: float = -5.0,
    t_max_s: Optional[float] = None,
    n_points: int = 500,
) -> Dict[str, object]:
    """Generate T(t) thermal cycles at fixed transverse distances y from centreline.

    Uses the moving-frame transformation specified in the manual:
        t = -xi / v   ==>   xi = -v * t
    so t < 0 corresponds to the arc approaching (heating) and t > 0 to cooling.
    """
    hi = calculate_heat_input(
        params.voltage_v, params.current_a, params.speed_mm_s, params.efficiency
    )
    sel = select_thermal_model(
        params.model_choice if model is None else model,
        params.thickness_mm,
        hi["h_net_kj_mm"],
        params.preheat_c,
        material.rho_c_j_m3k,
    )
    resolved = str(sel["resolved_model"])

    if t_max_s is None:
        t85_est = (
            t85_thick_3d(hi["h_net_kj_mm"], params.preheat_c)
            if resolved == "3D"
            else t85_thin_2d(hi["h_net_kj_mm"], params.thickness_mm, params.preheat_c)
        )
        t_end = max(30.0, (t85_est * 4.0) if math.isfinite(t85_est) else 40.0)
        t_end = min(t_end, 180.0)
    else:
        t_end = float(t_max_s)

    t_s = np.linspace(float(t_min_s), t_end, n_points)
    xi_m = -params.speed_m_s * t_s

    cycles: List[Dict[str, object]] = []
    for y_mm in distances_mm:
        y_m = abs(float(y_mm)) * 1e-3
        if resolved == "3D":
            temp_c = rosenthal_thick_3d(
                xi_m,
                y_m,
                hi["q_net_w"],
                params.speed_m_s,
                material.k_w_mk,
                material.alpha_m2_s,
                params.preheat_c,
                eps_m=1e-4,
            )
            tp_exact, xi_peak = peak_temperature_3d(
                max(y_m, 1e-4),
                hi["q_net_w"],
                params.speed_m_s,
                material.k_w_mk,
                material.alpha_m2_s,
                params.preheat_c,
            )
        else:
            temp_c = rosenthal_thin_2d(
                xi_m,
                y_m,
                hi["q_net_w"],
                params.speed_m_s,
                params.thickness_m,
                material.k_w_mk,
                material.alpha_m2_s,
                params.preheat_c,
                eps_m=1e-4,
            )
            tp_exact, xi_peak = peak_temperature_2d(
                max(y_m, 1e-4),
                hi["q_net_w"],
                params.speed_m_s,
                params.thickness_m,
                material.k_w_mk,
                material.alpha_m2_s,
                params.preheat_c,
            )

        idx_peak = int(np.argmax(temp_c))
        t_peak_s = float(-xi_peak / params.speed_m_s)

        # Classify zone by peak temperature
        if tp_exact >= material.t_melt_c:
            zone_name = "Fusion Zone (FZ)"
        elif tp_exact >= material.t_cghaz_c:
            zone_name = "Coarse-Grained HAZ (CGHAZ)"
        elif tp_exact >= material.a3_c:
            zone_name = "Fine-Grained HAZ (FGHAZ)"
        elif tp_exact >= material.a1_c:
            zone_name = "Intercritical HAZ (ICHAZ)"
        else:
            zone_name = "Subcritical HAZ / Base Metal"

        # Numerical t8/5 from the cooling branch (after peak) if Tp >= 800 °C
        t85_local = math.nan
        if temp_c[idx_peak] >= 800.0 and temp_c[-1] <= 500.0:
            cool_t = t_s[idx_peak:]
            cool_T = temp_c[idx_peak:]
            # cool_T decreases monotonically after peak -> reverse for np.interp
            t_800 = float(np.interp(800.0, cool_T[::-1], cool_t[::-1]))
            t_500 = float(np.interp(500.0, cool_T[::-1], cool_t[::-1]))
            t85_local = max(t_500 - t_800, 0.0)

        cycles.append(
            {
                "y_mm": float(y_mm),
                "t_s": t_s,
                "temp_c": temp_c,
                "peak_temp_c": tp_exact,
                "t_peak_s": t_peak_s,
                "idx_peak": idx_peak,
                "zone": zone_name,
                "t85_cycle_s": t85_local,
            }
        )

    return {
        "resolved_model": resolved,
        "model_label": sel["label"],
        "t_s": t_s,
        "cycles": cycles,
    }


# ---------------------------------------------------------------------------
# Master Simulation Runner
# ---------------------------------------------------------------------------
def run_simulation(
    params: WeldingParams,
    material: MaterialProperties = DEFAULT_MILD_STEEL,
    eval_temp_c: float = 550.0,
) -> Dict[str, object]:
    """Validate inputs and execute the complete weld thermal simulation."""
    validation = validate_welding_inputs(
        voltage_v=params.voltage_v,
        current_a=params.current_a,
        speed_mm_s=params.speed_mm_s,
        thickness_mm=params.thickness_mm,
        preheat_c=params.preheat_c,
        efficiency=params.efficiency,
        model_choice=params.model_choice,
        k_w_mk=material.k_w_mk,
        rho_c_j_m3k=material.rho_c_j_m3k,
        alpha_m2_s=material.alpha_m2_s,
        t_melt_c=material.t_melt_c,
        a1_c=material.a1_c,
        a3_c=material.a3_c,
        t_cghaz_c=material.t_cghaz_c,
    )
    if not validation.is_valid:
        return {"ok": False, "validation": validation}

    hi = calculate_heat_input(
        params.voltage_v, params.current_a, params.speed_mm_s, params.efficiency
    )
    sel = select_thermal_model(
        params.model_choice,
        params.thickness_mm,
        hi["h_net_kj_mm"],
        params.preheat_c,
        material.rho_c_j_m3k,
    )
    resolved = str(sel["resolved_model"])
    zones = predict_weld_zones(params, material, resolved)
    cooling = compute_cooling_metrics(params, material, resolved, eval_temp_c=eval_temp_c)

    # Also compute the opposite model for transparent 2D vs 3D comparison
    other = "2D" if resolved == "3D" else "3D"
    zones_alt = predict_weld_zones(params, material, other)

    return {
        "ok": True,
        "validation": validation,
        "params": params,
        "material": material,
        "heat_input": hi,
        "model_selection": sel,
        "zones": zones,
        "zones_alt": zones_alt,
        "cooling": cooling,
    }
