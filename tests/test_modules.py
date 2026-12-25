"""Automated tests for the image measurement tool, optimizer, and exact 2D peak solver."""

from __future__ import annotations

import io
import math
import numpy as np
import pytest
from PIL import Image

from app.image_tool import (
    calculate_percentage_difference,
    calibrate_scale,
    compare_measured_vs_predicted,
    display_to_original_coords,
    load_weld_image,
    measure_distance_mm,
    render_annotated_image,
)
from app.optimizer import run_procedure_optimizer
from app.thermal_model import (
    WeldingParams,
    peak_temperature_2d,
    rosenthal_thin_2d,
)


def _make_sample_png_bytes(width: int = 800, height: int = 400) -> bytes:
    img = Image.new("RGB", (width, height), color=(180, 185, 195))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_peak_temperature_2d_exact_bessel_matches_direct_grid() -> None:
    y_m = 0.004
    q_w, v_m_s, g_m = 1200.0, 3e-3, 0.004
    tp_exact, xi_peak = peak_temperature_2d(y_m, q_w, v_m_s, g_m, 40.0, 9e-6, 25.0)
    xi_grid = np.linspace(-0.06, 0.0, 5000)
    t_grid = rosenthal_thin_2d(xi_grid, y_m, q_w, v_m_s, g_m, 40.0, 9e-6, 25.0, eps_m=0.0)
    assert tp_exact == pytest.approx(float(np.max(t_grid)), rel=1e-4)
    assert xi_peak < 0.0


def test_image_loading_validation_and_resizing_invariance() -> None:
    # Invalid bytes must return clean error, never crash
    img_bad, err_bad = load_weld_image(b"not-a-valid-image")
    assert img_bad is None and err_bad is not None

    # Valid PNG loads properly
    raw = _make_sample_png_bytes(1000, 500)
    img, err = load_weld_image(raw)
    assert img is not None and err is None
    assert img.size == (1000, 500)

    # Clicking on a 500px-wide display maps to 2x original coords (invariant under resize)
    p1_orig = display_to_original_coords((50, 200), (500, 250), (1000, 500))
    p2_orig = display_to_original_coords((150, 200), (500, 250), (1000, 500))
    assert p1_orig == pytest.approx((100.0, 400.0))
    assert p2_orig == pytest.approx((300.0, 400.0))

    # Calibrate: 200 original pixels == 10 mm -> 20 px/mm
    cal, cal_err = calibrate_scale(p1_orig, p2_orig, 10.0)
    assert cal is not None and cal_err is None
    assert cal.px_per_mm == pytest.approx(20.0)

    # Measure across 120 original pixels -> must be 6.0 mm regardless of display size
    fz_mm, m_err = measure_distance_mm((400.0, 250.0), (520.0, 250.0), cal)
    assert m_err is None and fz_mm == pytest.approx(6.0)

    # Render annotated image at different widths without error
    annotated, size = render_annotated_image(
        img,
        display_width=600,
        cal_points=[p1_orig, p2_orig],
        fz_points=[(400.0, 250.0), (520.0, 250.0)],
        calibration=cal,
        fz_mm=fz_mm,
    )
    assert annotated.size == size == (600, 300)


def test_image_tool_error_handling_and_percentage_diff() -> None:
    # Uncalibrated measurement returns clear warning
    val, err = measure_distance_mm((0, 0), (100, 0), None)
    assert val is None and err is not None

    # Duplicate clicks rejected
    cal_bad, err_bad = calibrate_scale((10, 10), (10, 10), 5.0)
    assert cal_bad is None and err_bad is not None

    # Percentage difference: measured=5.5, predicted=5.0 -> +10.0%
    pct = calculate_percentage_difference(5.5, 5.0)
    assert pct == pytest.approx(10.0)
    assert calculate_percentage_difference(5.5, 0.0) is None

    comp = compare_measured_vs_predicted(5.5, 5.0, 2.2, 2.0)
    assert comp["fz_diff_percent"] == pytest.approx(10.0)
    assert comp["haz_diff_percent"] == pytest.approx(10.0)


def test_procedure_optimizer_finds_feasible_window_and_exports_csv() -> None:
    base = WeldingParams(
        process="SMAW",
        voltage_v=24.0,
        current_a=150.0,
        speed_mm_s=3.0,
        thickness_mm=12.0,
        preheat_c=100.0,
        model_choice="AUTO",
    )
    res = run_procedure_optimizer(
        base_params=base,
        target_t85_s=10.0,
        t85_tolerance_s=3.0,
        max_haz_mm=4.0,
        current_min_a=80.0,
        current_max_a=240.0,
        speed_min_mm_s=1.5,
        speed_max_mm_s=6.0,
        n_current=18,
        n_speed=18,
    )
    assert res["ok"] is True
    assert res["n_feasible"] > 0
    best = res["best"]
    assert best is not None
    assert abs(best["t85_s"] - 10.0) <= 3.0
    assert best["haz_width_mm"] <= 4.0

    csv_str = res["recommended_df"].to_csv(index=False)
    assert "current_a" in csv_str and "t85_s" in csv_str
