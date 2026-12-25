"""Exact regression test verifying post-redesign outputs match pre-redesign baseline.

Guarantees the absolute rule: UI/UX redesign introduced ZERO changes to
mathematical calculations, validation rules, optimizer outputs, or image metrology.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from app.image_tool import calibrate_scale, compare_measured_vs_predicted, measure_distance_mm
from app.optimizer import run_procedure_optimizer
from app.thermal_model import (
    DEFAULT_MILD_STEEL,
    WeldingParams,
    compute_temperature_grid,
    compute_thermal_cycles,
    run_simulation,
)
from app.validation import validate_welding_inputs

BASELINE_VALUES = {
    "default_gtaw": {
        "h_net_kj_mm": 0.432,
        "resolved_model": "3D",
        "fz_width_mm": 3.8165050204,
        "haz_width_mm": 1.601106746,
        "t85_selected_s": 2.3147572156,
        "cooling_rate_selected_c_s": 160.352125027,
    },
    "smaw_thick": {
        "h_net_kj_mm": 0.96,
        "resolved_model": "3D",
        "fz_width_mm": 9.1000440449,
        "haz_width_mm": 3.1511790141,
        "t85_selected_s": 6.3771428571,
        "cooling_rate_selected_c_s": 53.0143760293,
    },
    "gtaw_thin": {
        "h_net_kj_mm": 0.308,
        "resolved_model": "2D",
        "fz_width_mm": 5.0466536613,
        "haz_width_mm": 4.5544634376,
        "t85_selected_s": 12.2284845253,
        "cooling_rate_selected_c_s": 15.5264210788,
    },
}

CASES = {
    "default_gtaw": WeldingParams("GTAW", 12.0, 120.0, 2.0, 10.0, 25.0, "AUTO"),
    "smaw_thick": WeldingParams("SMAW", 24.0, 150.0, 3.0, 16.0, 100.0, "AUTO"),
    "gtaw_thin": WeldingParams("GTAW", 14.0, 110.0, 3.0, 3.0, 25.0, "AUTO"),
    "pc01": WeldingParams("SMAW", 20.3, 160.0, 4.26, 10.0, 20.0, "AUTO"),
    "pc02": WeldingParams("SMAW", 19.4, 160.0, 4.36, 10.0, 20.0, "AUTO"),
    "pc03": WeldingParams("GTAW", 12.0, 110.0, 1.67, 4.0, 25.0, "AUTO"),
    "pc04": WeldingParams("GTAW", 20.0, 180.0, 4.00, 4.0, 25.0, "AUTO"),
}


@pytest.mark.parametrize("case_name", list(BASELINE_VALUES.keys()))
def test_exact_numerical_equivalence_with_pre_redesign_baseline(case_name: str) -> None:
    sim = run_simulation(CASES[case_name], DEFAULT_MILD_STEEL)
    exp = BASELINE_VALUES[case_name]
    assert sim["ok"] is True
    assert sim["model_selection"]["resolved_model"] == exp["resolved_model"]
    assert sim["heat_input"]["h_net_kj_mm"] == pytest.approx(exp["h_net_kj_mm"], abs=1e-9)
    assert sim["zones"]["fz_width_mm"] == pytest.approx(exp["fz_width_mm"], abs=1e-7)
    assert sim["zones"]["haz_width_mm"] == pytest.approx(exp["haz_width_mm"], abs=1e-7)
    assert sim["cooling"]["t85_selected_s"] == pytest.approx(exp["t85_selected_s"], abs=1e-7)
    assert sim["cooling"]["cooling_rate_selected_c_s"] == pytest.approx(
        exp["cooling_rate_selected_c_s"], abs=1e-6
    )


def test_full_snapshot_json_regression_if_present() -> None:
    snap_path = Path(
        r"C:\Users\mayas\.gemini\antigravity\brain\b56adaef-43f9-441c-bfbf-c3e7310f1b11\scratch\baseline_snapshot.json"
    )
    if not snap_path.exists():
        pytest.skip("Local scratch baseline snapshot not present in external CI.")
    snap = json.loads(snap_path.read_text(encoding="utf-8"))

    # Verify all 7 cases match exact pre-redesign baseline
    for name, p in CASES.items():
        sim = run_simulation(p, DEFAULT_MILD_STEEL)
        ref = snap["simulations"][name]
        assert sim["model_selection"]["resolved_model"] == ref["model_selection"]["resolved_model"]
        assert sim["zones"]["fz_width_mm"] == pytest.approx(ref["zones"]["fz_width_mm"], abs=1e-9)
        assert sim["zones"]["haz_width_mm"] == pytest.approx(ref["zones"]["haz_width_mm"], abs=1e-9)
        assert sim["cooling"]["t85_selected_s"] == pytest.approx(ref["cooling"]["t85_selected_s"], abs=1e-9)
        assert sim["cooling"]["metallurgy"]["risk_level"] == ref["cooling"]["risk_level"]

    # Verify grid statistics match exactly
    for gname in ("default_gtaw", "gtaw_thin"):
        g = compute_temperature_grid(CASES[gname], DEFAULT_MILD_STEEL)
        gref = snap["grids"][gname]
        assert list(g["T_c"].shape) == gref["shape"]
        assert float(np.mean(g["T_c"])) == pytest.approx(gref["t_mean"], abs=1e-9)
        assert float(np.max(np.abs(g["T_raw_c"] - g["T_raw_c"][::-1, :]))) == pytest.approx(
            gref["max_asym"], abs=1e-12
        )

    # Verify thermal cycles match exactly
    tc = compute_thermal_cycles([1.5, 3.0, 5.0], CASES["default_gtaw"], DEFAULT_MILD_STEEL, t_min_s=-5.0, t_max_s=45.0)
    for c_now, c_ref in zip(tc["cycles"], snap["cycles"]["default_gtaw"]):
        assert c_now["peak_temp_c"] == pytest.approx(c_ref["peak_temp_c"], abs=1e-9)
        assert c_now["zone"] == c_ref["zone"]

    # Verify optimizer matches exactly
    opt = run_procedure_optimizer(CASES["smaw_thick"], 10.0, 3.0, 4.0, 80.0, 240.0, 1.5, 6.0, n_current=20, n_speed=20)
    assert opt["n_feasible"] == snap["optimizer"]["smaw_thick"]["n_feasible"]
    assert opt["best"] == snap["optimizer"]["smaw_thick"]["best"]

    # Verify image metrology matches exactly
    cal, _ = calibrate_scale((275.0, 225.0), (331.0, 225.0), 4.0)
    fz_m, _ = measure_distance_mm((92.0, 56.0), (259.0, 56.0), cal)
    haz_m, _ = measure_distance_mm((245.0, 72.0), (277.0, 72.0), cal)
    comp = compare_measured_vs_predicted(
        fz_m,
        snap["simulations"]["pc01"]["zones"]["fz_width_mm"],
        haz_m,
        snap["simulations"]["pc01"]["zones"]["haz_width_mm"],
    )
    assert cal.px_per_mm == pytest.approx(snap["image_tool"]["pc01"]["px_per_mm"], abs=1e-9)
    assert comp["haz_diff_percent"] == pytest.approx(
        snap["image_tool"]["pc01"]["comparison"]["haz_diff_percent"], abs=1e-9
    )

    # Verify edge-case validations match exactly
    vref = snap["validation"]
    assert validate_welding_inputs(12.0, 120.0, 0.0, 10.0, 25.0, 0.6).is_valid == vref["zero_speed_valid"]
    assert validate_welding_inputs(12.0, -50.0, 2.0, 10.0, 25.0, 0.6).is_valid == vref["neg_current_valid"]
    assert validate_welding_inputs(None, 120.0, 2.0, 10.0, 25.0, 0.6).is_valid == vref["missing_voltage_valid"]
    assert len(validate_welding_inputs(12.0, 120.0, 2.0, 10.0, 500.0, 0.6).warnings) == vref["preheat_500_warnings"]
