"""Welding Procedure Optimizer (Output 7, MME-429(L) Group 3).

Searches over a grid of welding current (I, A) and travel speed (v, mm/s)
at fixed voltage, process efficiency, plate thickness, and preheat to identify
feasible combinations satisfying BOTH:
  1. |t8/5 - target_t85| <= t85_tolerance  (seconds)
  2. HAZ width <= max_haz_mm               (mm, per side)

Note: Recommendations are analytical model-based estimates and MUST be verified
through experimental welding procedure qualification (WPQR / macro-etching).
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

try:
    from .thermal_model import (
        DEFAULT_MILD_STEEL,
        MaterialProperties,
        WeldingParams,
        calculate_heat_input,
        predict_weld_zones,
        select_thermal_model,
        t85_thick_3d,
        t85_thin_2d,
    )
    from .validation import ValidationResult, validate_optimizer_inputs, validate_welding_inputs
except ImportError:
    from thermal_model import (
        DEFAULT_MILD_STEEL,
        MaterialProperties,
        WeldingParams,
        calculate_heat_input,
        predict_weld_zones,
        select_thermal_model,
        t85_thick_3d,
        t85_thin_2d,
    )
    from validation import ValidationResult, validate_optimizer_inputs, validate_welding_inputs


def run_procedure_optimizer(
    base_params: WeldingParams,
    target_t85_s: float,
    t85_tolerance_s: float,
    max_haz_mm: float,
    current_min_a: float,
    current_max_a: float,
    speed_min_mm_s: float,
    speed_max_mm_s: float,
    material: MaterialProperties = DEFAULT_MILD_STEEL,
    n_current: int = 25,
    n_speed: int = 25,
    top_n: int = 10,
) -> Dict[str, object]:
    """Evaluate a (current, speed) grid and find feasible welding procedures."""
    opt_val = validate_optimizer_inputs(
        target_t85_s,
        t85_tolerance_s,
        max_haz_mm,
        current_min_a,
        current_max_a,
        speed_min_mm_s,
        speed_max_mm_s,
    )
    base_val = validate_welding_inputs(
        voltage_v=base_params.voltage_v,
        current_a=base_params.current_a,
        speed_mm_s=base_params.speed_mm_s,
        thickness_mm=base_params.thickness_mm,
        preheat_c=base_params.preheat_c,
        efficiency=base_params.efficiency,
        model_choice=base_params.model_choice,
        k_w_mk=material.k_w_mk,
        rho_c_j_m3k=material.rho_c_j_m3k,
        alpha_m2_s=material.alpha_m2_s,
        t_melt_c=material.t_melt_c,
        a1_c=material.a1_c,
        a3_c=material.a3_c,
        t_cghaz_c=material.t_cghaz_c,
    )
    combined = ValidationResult(
        errors=base_val.errors + opt_val.errors,
        warnings=base_val.warnings + opt_val.warnings,
    )
    if base_params.preheat_c >= 500.0:
        combined.errors.append(
            "Optimizer requires preheat T0 < 500 °C because EN 1011-2 t8/5 is undefined for T0 ≥ 500 °C."
        )
    if not combined.is_valid:
        return {"ok": False, "validation": combined}

    currents = np.linspace(float(current_min_a), float(current_max_a), int(n_current))
    speeds = np.linspace(float(speed_min_mm_s), float(speed_max_mm_s), int(n_speed))

    t85_grid = np.full((len(speeds), len(currents)), np.nan)
    haz_grid = np.full((len(speeds), len(currents)), np.nan)
    fz_grid = np.full((len(speeds), len(currents)), np.nan)
    q_grid = np.full((len(speeds), len(currents)), np.nan)
    feasible_grid = np.zeros((len(speeds), len(currents)), dtype=bool)

    rows: List[Dict[str, object]] = []
    for iv, spd in enumerate(speeds):
        for ic, curr in enumerate(currents):
            p = WeldingParams(
                process=base_params.process,
                voltage_v=base_params.voltage_v,
                current_a=float(curr),
                speed_mm_s=float(spd),
                thickness_mm=base_params.thickness_mm,
                preheat_c=base_params.preheat_c,
                model_choice=base_params.model_choice,
                efficiency_override=base_params.efficiency_override,
            )
            hi = calculate_heat_input(p.voltage_v, p.current_a, p.speed_mm_s, p.efficiency)
            q_kj = hi["h_net_kj_mm"]
            sel = select_thermal_model(
                p.model_choice, p.thickness_mm, q_kj, p.preheat_c, material.rho_c_j_m3k
            )
            resolved = str(sel["resolved_model"])
            t85_val = (
                t85_thick_3d(q_kj, p.preheat_c)
                if resolved == "3D"
                else t85_thin_2d(q_kj, p.thickness_mm, p.preheat_c)
            )
            zones = predict_weld_zones(p, material, resolved)
            haz_w = zones["haz_width_mm"]
            fz_w = zones["fz_width_mm"]

            t85_grid[iv, ic] = t85_val
            haz_grid[iv, ic] = haz_w
            fz_grid[iv, ic] = fz_w
            q_grid[iv, ic] = q_kj

            t85_ok = math.isfinite(t85_val) and abs(t85_val - target_t85_s) <= t85_tolerance_s
            haz_ok = math.isfinite(haz_w) and (haz_w <= max_haz_mm) and (fz_w > 0.1)
            is_feas = bool(t85_ok and haz_ok)
            feasible_grid[iv, ic] = is_feas

            if is_feas:
                t85_err = abs(t85_val - target_t85_s)
                # Objective score: primarily hit target t8/5, secondarily keep HAZ narrow
                score = (t85_err / max(t85_tolerance_s, 1e-6)) + 0.35 * (haz_w / max_haz_mm)
                rows.append(
                    {
                        "process": p.process,
                        "efficiency_eta": round(p.efficiency, 3),
                        "voltage_v": round(p.voltage_v, 2),
                        "current_a": round(float(curr), 1),
                        "speed_mm_s": round(float(spd), 2),
                        "thickness_mm": round(p.thickness_mm, 2),
                        "preheat_c": round(p.preheat_c, 1),
                        "model": resolved,
                        "net_heat_input_kj_mm": round(q_kj, 3),
                        "fz_width_mm": round(fz_w, 2),
                        "haz_width_mm": round(haz_w, 2),
                        "t85_s": round(t85_val, 2),
                        "t85_error_s": round(t85_val - target_t85_s, 2),
                        "score": round(score, 4),
                    }
                )

    df_feasible = pd.DataFrame(rows)
    if not df_feasible.empty:
        df_feasible = df_feasible.sort_values(by=["score", "haz_width_mm"]).reset_index(drop=True)
        df_top = df_feasible.head(top_n).copy()
        best = df_top.iloc[0].to_dict()
    else:
        df_top = pd.DataFrame(
            columns=[
                "process",
                "efficiency_eta",
                "voltage_v",
                "current_a",
                "speed_mm_s",
                "thickness_mm",
                "preheat_c",
                "model",
                "net_heat_input_kj_mm",
                "fz_width_mm",
                "haz_width_mm",
                "t85_s",
                "t85_error_s",
                "score",
            ]
        )
        best = None

    return {
        "ok": True,
        "validation": combined,
        "currents_a": currents,
        "speeds_mm_s": speeds,
        "t85_grid_s": t85_grid,
        "haz_grid_mm": haz_grid,
        "fz_grid_mm": fz_grid,
        "q_grid_kj_mm": q_grid,
        "feasible_grid": feasible_grid,
        "n_total": int(len(currents) * len(speeds)),
        "n_feasible": int(len(df_feasible)),
        "feasible_df": df_feasible,
        "recommended_df": df_top,
        "best": best,
    }
