"""Interactive Plotly figure builders for the Weld Thermal Simulator.

All plotted arrays, contours, axes, and calculations remain 100% identical to
the verified engineering baseline. Visual presentation adapts cleanly to both
Dark Lab (aerospace) and Light Lab (daylight) themes.
"""

from __future__ import annotations

import math
from typing import Dict

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

try:
    from .thermal_model import (
        MaterialProperties,
        WeldingParams,
        adams_peak_temperature,
        cooling_rate_thick_3d,
        cooling_rate_thin_2d,
        peak_temperature_2d,
        peak_temperature_3d,
        t85_thick_3d,
        t85_thin_2d,
    )
except ImportError:
    from thermal_model import (
        MaterialProperties,
        WeldingParams,
        adams_peak_temperature,
        cooling_rate_thick_3d,
        cooling_rate_thin_2d,
        peak_temperature_2d,
        peak_temperature_3d,
        t85_thick_3d,
        t85_thin_2d,
    )


def _apply_lab_style(fig: go.Figure, dark_mode: bool = True) -> go.Figure:
    """Apply cohesive futuristic scientific laboratory styling without altering data or scales."""
    if dark_mode:
        font_col = "#E2E8F0"
        grid_col = "rgba(148, 163, 184, 0.16)"
        zero_col = "rgba(148, 163, 184, 0.30)"
        plot_bg = "rgba(15, 23, 42, 0.62)"
        hover_bg = "#0F172A"
        hover_border = "#38BDF8"
    else:
        font_col = "#0F172A"
        grid_col = "rgba(15, 23, 42, 0.10)"
        zero_col = "rgba(15, 23, 42, 0.25)"
        plot_bg = "#FFFFFF"
        hover_bg = "#FFFFFF"
        hover_border = "#0284C7"

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=plot_bg,
        font=dict(family="Inter, -apple-system, sans-serif", color=font_col, size=12),
        hoverlabel=dict(
            bgcolor=hover_bg,
            bordercolor=hover_border,
            font=dict(family="JetBrains Mono, monospace", size=11.5, color=font_col),
        ),
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            font=dict(color=font_col, size=11),
        ),
    )
    fig.update_xaxes(gridcolor=grid_col, zerolinecolor=zero_col, linecolor=grid_col)
    fig.update_yaxes(gridcolor=grid_col, zerolinecolor=zero_col, linecolor=grid_col)
    return fig


def plot_temperature_contour(
    grid: Dict[str, object],
    material: MaterialProperties,
    params: WeldingParams,
    dark_mode: bool = True,
) -> go.Figure:
    """OUTPUT 1: 2D temperature contour map around the moving heat source."""
    x_mm = grid["x_mm"]
    y_mm = grid["y_mm"]
    T_c = grid["T_c"]
    model_label = grid["model_label"]
    font_col = "#E2E8F0" if dark_mode else "#0F172A"

    fig = go.Figure()

    # Filled thermal contour map
    fig.add_trace(
        go.Contour(
            x=x_mm,
            y=y_mm,
            z=T_c,
            colorscale="Inferno",
            ncontours=24,
            contours=dict(
                coloring="heatmap",
                showlabels=False,
                start=float(params.preheat_c),
                end=float(max(material.t_melt_c + 200.0, 1800.0)),
            ),
            colorbar=dict(
                title=dict(text="Temperature (°C)", side="right", font=dict(color=font_col)),
                tickfont=dict(color=font_col),
            ),
            hovertemplate="ξ = %{x:.2f} mm<br>y = %{y:.2f} mm<br>T = %{z:.1f} °C<extra></extra>",
            name="Temperature Field",
        )
    )

    # Explicit A1 (727 °C) HAZ outer boundary contour
    fig.add_trace(
        go.Contour(
            x=x_mm,
            y=y_mm,
            z=T_c,
            contours=dict(
                coloring="none",
                start=float(material.a1_c),
                end=float(material.a1_c),
                size=1.0,
                showlabels=True,
                labelfont=dict(size=11, color="#38BDF8"),
            ),
            line=dict(color="#38BDF8", width=2.8, dash="dash"),
            showscale=False,
            showlegend=True,
            name=f"HAZ Boundary (A1 = {material.a1_c:.0f} °C)",
            hoverinfo="skip",
        )
    )

    # Explicit 1100 °C CGHAZ contour
    fig.add_trace(
        go.Contour(
            x=x_mm,
            y=y_mm,
            z=T_c,
            contours=dict(
                coloring="none",
                start=float(material.t_cghaz_c),
                end=float(material.t_cghaz_c),
                size=1.0,
                showlabels=False,
            ),
            line=dict(color="#FACC15", width=1.9, dash="dot"),
            showscale=False,
            showlegend=True,
            name=f"CGHAZ Limit ({material.t_cghaz_c:.0f} °C)",
            hoverinfo="skip",
        )
    )

    # Explicit Tm Fusion Zone boundary contour
    tm_col = "#FFFFFF" if dark_mode else "#0F172A"
    fig.add_trace(
        go.Contour(
            x=x_mm,
            y=y_mm,
            z=T_c,
            contours=dict(
                coloring="none",
                start=float(material.t_melt_c),
                end=float(material.t_melt_c),
                size=1.0,
                showlabels=True,
                labelfont=dict(size=11, color=tm_col),
            ),
            line=dict(color=tm_col, width=3.0),
            showscale=False,
            showlegend=True,
            name=f"Fusion Boundary (Tm = {material.t_melt_c:.0f} °C)",
            hoverinfo="skip",
        )
    )

    # Weld centreline and heat source origin
    fig.add_hline(
        y=0.0,
        line=dict(color="rgba(255,255,255,0.45)", width=1, dash="dashdot"),
    )
    fig.add_trace(
        go.Scatter(
            x=[0.0],
            y=[0.0],
            mode="markers",
            marker=dict(symbol="star", size=13, color="#22C55E", line=dict(color="#FFFFFF", width=1.2)),
            name="Moving Heat Source (ξ = 0, y = 0)",
            hovertemplate="Welding Arc Origin (0 mm, 0 mm)<extra></extra>",
        )
    )

    fig.update_layout(
        title=dict(
            text=(
                f"2D Surface Temperature Field — {model_label} | "
                f"{params.process}: {params.current_a:.0f} A, {params.voltage_v:.1f} V, {params.speed_mm_s:.2f} mm/s"
            ),
            font=dict(size=13.5, family="Space Grotesk, Inter, sans-serif"),
        ),
        xaxis_title="Longitudinal Distance Relative to Arc, ξ (mm)  [Arc moves → +ξ]",
        yaxis_title="Transverse Distance from Weld Centreline, y (mm)",
        yaxis=dict(scaleanchor="x", scaleratio=1.0),
        legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="left", x=0.0),
        height=540,
        margin=dict(l=60, r=40, t=55, b=105),
    )
    return _apply_lab_style(fig, dark_mode)


def plot_thermal_cycles(
    tc_data: Dict[str, object],
    material: MaterialProperties,
    params: WeldingParams,
    dark_mode: bool = True,
) -> go.Figure:
    """OUTPUT 3: Temperature vs. time thermal cycles at fixed transverse distances."""
    fig = go.Figure()
    palette = ["#FB7185", "#FB923C", "#FACC15", "#34D399", "#38BDF8", "#A78BFA", "#F472B6"]

    cycles = tc_data["cycles"]
    t_max_plot = float(tc_data["t_s"][-1])

    # Shade 800-500 °C transformation cooling band
    fig.add_hrect(
        y0=500.0,
        y1=800.0,
        fillcolor="rgba(56, 189, 248, 0.12)",
        line_width=0,
        annotation_text="t8/5 Cooling Band (800 → 500 °C)",
        annotation_position="top right",
        annotation_font=dict(size=10.5, color="#38BDF8" if dark_mode else "#0284C7"),
    )

    # Reference metallurgical temperatures
    for temp, label, color in [
        (material.t_melt_c, f"Tm ({material.t_melt_c:.0f} °C)", "#F87171" if dark_mode else "#DC2626"),
        (material.t_cghaz_c, f"CGHAZ ({material.t_cghaz_c:.0f} °C)", "#FBBF24" if dark_mode else "#D97706"),
        (material.a3_c, f"A3 ({material.a3_c:.0f} °C)", "#C084FC" if dark_mode else "#7C3AED"),
        (material.a1_c, f"A1 ({material.a1_c:.0f} °C)", "#38BDF8" if dark_mode else "#0284C7"),
    ]:
        fig.add_hline(
            y=temp,
            line=dict(color=color, width=1.1, dash="dot"),
            annotation_text=label,
            annotation_position="bottom right",
            annotation_font=dict(size=10, color=color),
        )

    # Vertical arc-passage line at t = 0
    fig.add_vline(
        x=0.0,
        line=dict(color="rgba(148,163,184,0.55)", width=1.2, dash="dash"),
        annotation_text="Arc passes (t = 0 s) | ← Heating | Cooling →",
        annotation_position="top right",
        annotation_font=dict(size=10.5, color="#CBD5E1" if dark_mode else "#475569"),
    )

    for idx, cyc in enumerate(cycles):
        col = palette[idx % len(palette)]
        y_mm = cyc["y_mm"]
        tp = cyc["peak_temp_c"]
        t_pk = cyc["t_peak_s"]
        fig.add_trace(
            go.Scatter(
                x=cyc["t_s"],
                y=cyc["temp_c"],
                mode="lines",
                line=dict(color=col, width=2.6),
                name=f"y = {y_mm:.2f} mm (Tp = {tp:.0f} °C — {cyc['zone']})",
                hovertemplate="t = %{x:.2f} s<br>T = %{y:.1f} °C<extra>y = "
                + f"{y_mm:.2f} mm</extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[t_pk],
                y=[min(tp, float(np.max(cyc["temp_c"])) * 1.05)],
                mode="markers",
                marker=dict(color=col, size=9, symbol="diamond", line=dict(color="#FFFFFF", width=1.2)),
                showlegend=False,
                hovertemplate=f"Peak at y={y_mm:.2f} mm: Tp={tp:.1f} °C at t={t_pk:.2f} s<extra></extra>",
            )
        )

    fig.update_layout(
        title=dict(
            text=f"Weld Thermal Cycles T(t) — {tc_data['model_label']} (t = −ξ/v)",
            font=dict(size=13.5, family="Space Grotesk, Inter, sans-serif"),
        ),
        xaxis_title="Time Relative to Arc Passage, t (s)",
        yaxis_title="Temperature, T (°C)",
        xaxis=dict(range=[float(tc_data["t_s"][0]), t_max_plot]),
        yaxis=dict(range=[max(0.0, params.preheat_c - 20.0), material.t_melt_c * 1.18]),
        legend=dict(orientation="h", yanchor="top", y=-0.26, xanchor="left", x=0.0),
        height=550,
        margin=dict(l=60, r=30, t=65, b=145),
    )
    return _apply_lab_style(fig, dark_mode)


def plot_haz_subzone_map(
    zones: Dict[str, float],
    params: WeldingParams,
    material: MaterialProperties,
    heat_input: Dict[str, float],
    dark_mode: bool = True,
) -> go.Figure:
    """OUTPUT 4: HAZ sub-zone map with distinguishable colours, text labels, and Tp(y) curve."""
    resolved = str(zones["model"])
    y_fz = zones["fz_half_width_mm"]
    y_cg = zones["y_cghaz_mm"]
    y_fg = zones["y_fghaz_mm"]
    y_ic = zones["y_ichaz_mm"]
    y_end = max(y_ic * 1.45, y_ic + 2.5)

    y_vals = np.linspace(max(y_fz * 0.4, 0.05), y_end, 140)
    tp_vals = []
    for y_mm in y_vals:
        if resolved == "3D":
            tp, _ = peak_temperature_3d(
                y_mm * 1e-3,
                heat_input["q_net_w"],
                params.speed_m_s,
                material.k_w_mk,
                material.alpha_m2_s,
                params.preheat_c,
            )
        else:
            tp, _ = peak_temperature_2d(
                y_mm * 1e-3,
                heat_input["q_net_w"],
                params.speed_m_s,
                params.thickness_m,
                material.k_w_mk,
                material.alpha_m2_s,
                params.preheat_c,
            )
        tp_vals.append(min(tp, material.t_melt_c * 1.25))

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.68, 0.32],
        vertical_spacing=0.07,
        subplot_titles=(
            "Transverse Peak Temperature Profile Tp(y) Across Weld & HAZ",
            "Cross-Sectional HAZ Sub-Zone Band Map (Half-Width from Weld Centreline)",
        ),
    )

    bands = [
        (0.0, y_fz, "rgba(239, 68, 68, 0.24)", "#DC2626", "FZ", f"T ≥ {material.t_melt_c:.0f}°C"),
        (y_fz, y_cg, "rgba(249, 115, 22, 0.26)", "#EA580C", "CGHAZ", f"{material.t_cghaz_c:.0f}–{material.t_melt_c:.0f}°C"),
        (y_cg, y_fg, "rgba(234, 179, 8, 0.24)", "#CA8A04", "FGHAZ", f"{material.a3_c:.0f}–{material.t_cghaz_c:.0f}°C"),
        (y_fg, y_ic, "rgba(56, 189, 248, 0.22)", "#2563EB", "ICHAZ", f"{material.a1_c:.0f}–{material.a3_c:.0f}°C"),
        (y_ic, y_end, "rgba(100, 116, 139, 0.18)", "#475569", "SCHAZ / BM", f"< {material.a1_c:.0f}°C"),
    ]

    for x0, x1, fill_rgba, solid_hex, short_name, trange in bands:
        fig.add_vrect(x0=x0, x1=x1, fillcolor=fill_rgba, line_width=0, row=1, col=1)
        fig.add_trace(
            go.Bar(
                x=[x1 - x0],
                y=["Zones"],
                base=[x0],
                orientation="h",
                marker=dict(color=solid_hex, line=dict(color="#FFFFFF", width=1.2)),
                name=f"{short_name} ({trange}): {x1 - x0:.2f} mm",
                text=f"<b>{short_name}</b><br>{x1 - x0:.2f} mm",
                textposition="inside",
                insidetextanchor="middle",
                textfont=dict(color="#FFFFFF", size=11),
                hovertemplate=f"<b>{short_name}</b> ({trange})<br>Span: {x0:.2f} to {x1:.2f} mm<br>Width: {x1 - x0:.2f} mm<extra></extra>",
            ),
            row=2,
            col=1,
        )

    curve_col = "#F8FAFC" if dark_mode else "#0F172A"
    adams_col = "#2DD4BF" if dark_mode else "#0D9488"

    fig.add_trace(
        go.Scatter(
            x=y_vals,
            y=tp_vals,
            mode="lines",
            line=dict(color=curve_col, width=3.0),
            name=f"Rosenthal {resolved} Peak Temp Tp(y)",
            hovertemplate="y = %{x:.2f} mm<br>Tp = %{y:.1f} °C<extra></extra>",
        ),
        row=1,
        col=1,
    )

    y_adams_from_fb = np.linspace(0.0, max(y_end - y_fz, 0.5), 100)
    tp_adams = adams_peak_temperature(
        y_adams_from_fb,
        heat_input["h_net_j_m"],
        params.thickness_mm,
        material.rho_c_j_m3k,
        params.preheat_c,
        material.t_melt_c,
    )
    fig.add_trace(
        go.Scatter(
            x=y_fz + y_adams_from_fb,
            y=tp_adams,
            mode="lines",
            line=dict(color=adams_col, width=2.3, dash="dash"),
            name="Adams Thin-Plate Tp(Y) (from Fusion Boundary)",
            hovertemplate="y = %{x:.2f} mm<br>Adams Tp = %{y:.1f} °C<extra></extra>",
        ),
        row=1,
        col=1,
    )

    ref_col = "#94A3B8" if dark_mode else "#64748B"
    for temp, lbl in [
        (material.t_melt_c, f"Tm={material.t_melt_c:.0f}°C"),
        (material.t_cghaz_c, f"CGHAZ={material.t_cghaz_c:.0f}°C"),
        (material.a3_c, f"A3={material.a3_c:.0f}°C"),
        (material.a1_c, f"A1={material.a1_c:.0f}°C"),
    ]:
        fig.add_hline(
            y=temp,
            line=dict(color=ref_col, width=1, dash="dot"),
            annotation_text=lbl,
            annotation_position="top right",
            annotation_font=dict(size=10, color=ref_col),
            row=1,
            col=1,
        )

    fig.update_yaxes(title_text="Peak Temperature, Tp (°C)", range=[params.preheat_c, material.t_melt_c * 1.15], row=1, col=1)
    fig.update_yaxes(showticklabels=False, row=2, col=1)
    fig.update_xaxes(title_text="Transverse Distance from Weld Centreline, y (mm)", range=[0.0, y_end], row=2, col=1)
    fig.update_layout(
        barmode="overlay",
        height=570,
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="left", x=0.0),
        margin=dict(l=60, r=30, t=55, b=115),
    )
    return _apply_lab_style(fig, dark_mode)


def plot_preheat_sensitivity(
    params: WeldingParams,
    material: MaterialProperties,
    heat_input: Dict[str, float],
    resolved_model: str,
    eval_temp_c: float = 550.0,
    dark_mode: bool = True,
) -> go.Figure:
    """OUTPUT 6: Interactive preheat effect on EN 1011-2 t8/5 and cooling rate."""
    t0_vals = np.linspace(0.0, 350.0, 71)
    q_kj = heat_input["h_net_kj_mm"]
    h_j_m = heat_input["h_net_j_m"]

    t85_3d_arr = [t85_thick_3d(q_kj, t0) for t0 in t0_vals]
    t85_2d_arr = [t85_thin_2d(q_kj, params.thickness_mm, t0) for t0 in t0_vals]
    cr_3d_arr = [cooling_rate_thick_3d(eval_temp_c, t0, h_j_m, material.k_w_mk) for t0 in t0_vals]
    cr_2d_arr = [
        cooling_rate_thin_2d(eval_temp_c, t0, h_j_m, params.thickness_mm, material.k_w_mk, material.rho_c_j_m3k)
        for t0 in t0_vals
    ]

    cur_t85 = (
        t85_thick_3d(q_kj, params.preheat_c)
        if resolved_model == "3D"
        else t85_thin_2d(q_kj, params.thickness_mm, params.preheat_c)
    )
    cur_cr = (
        cooling_rate_thick_3d(eval_temp_c, params.preheat_c, h_j_m, material.k_w_mk)
        if resolved_model == "3D"
        else cooling_rate_thin_2d(eval_temp_c, params.preheat_c, h_j_m, params.thickness_mm, material.k_w_mk, material.rho_c_j_m3k)
    )

    c_3d = "#38BDF8" if dark_mode else "#2563EB"
    c_2d = "#FB923C" if dark_mode else "#EA580C"
    marker_col = "#F8FAFC" if dark_mode else "#0F172A"
    marker_line = "#38BDF8" if dark_mode else "#FFFFFF"

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=(
            "Cooling Time t8/5 (EN 1011-2) vs. Preheat T0",
            f"Centreline Cooling Rate |dT/dt| at {eval_temp_c:.0f} °C vs. Preheat T0",
        ),
    )

    fig.add_hrect(
        y0=0, y1=5, fillcolor="rgba(239, 68, 68, 0.14)", line_width=0, row=1, col=1,
        annotation_text="Fast (<5 s: Martensite risk)", annotation_position="bottom right",
        annotation_font=dict(size=10, color="#FCA5A5" if dark_mode else "#B91C1C"),
    )
    fig.add_hrect(
        y0=5, y1=25, fillcolor="rgba(34, 197, 94, 0.13)", line_width=0, row=1, col=1,
        annotation_text="Typical target (5–25 s)", annotation_position="top right",
        annotation_font=dict(size=10, color="#86EFAC" if dark_mode else "#15803D"),
    )

    fig.add_trace(
        go.Scatter(
            x=t0_vals, y=t85_3d_arr, mode="lines", name="t8/5 — 3D Thick Plate",
            line=dict(color=c_3d, width=3.0 if resolved_model == "3D" else 1.7,
                      dash="solid" if resolved_model == "3D" else "dash"),
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=t0_vals, y=t85_2d_arr, mode="lines", name="t8/5 — 2D Thin Plate",
            line=dict(color=c_2d, width=3.0 if resolved_model == "2D" else 1.7,
                      dash="solid" if resolved_model == "2D" else "dash"),
        ),
        row=1, col=1,
    )
    if math.isfinite(cur_t85):
        t85_pos = "top right" if params.preheat_c < 100.0 else "top left"
        fig.add_trace(
            go.Scatter(
                x=[params.preheat_c], y=[cur_t85], mode="markers+text",
                marker=dict(size=12, color=marker_col, symbol="diamond", line=dict(color=marker_line, width=1.5)),
                text=[f" {cur_t85:.1f} s"], textposition=t85_pos,
                textfont=dict(color=marker_col, size=11.5),
                name=f"Active ({resolved_model})",
            ),
            row=1, col=1,
        )

    fig.add_trace(
        go.Scatter(
            x=t0_vals, y=cr_3d_arr, mode="lines", name="|dT/dt| — 3D Thick Plate",
            line=dict(color=c_3d, width=3.0 if resolved_model == "3D" else 1.7,
                      dash="solid" if resolved_model == "3D" else "dash"),
            showlegend=False,
        ),
        row=1, col=2,
    )
    fig.add_trace(
        go.Scatter(
            x=t0_vals, y=cr_2d_arr, mode="lines", name="|dT/dt| — 2D Thin Plate",
            line=dict(color=c_2d, width=3.0 if resolved_model == "2D" else 1.7,
                      dash="solid" if resolved_model == "2D" else "dash"),
            showlegend=False,
        ),
        row=1, col=2,
    )
    if math.isfinite(cur_cr):
        fig.add_trace(
            go.Scatter(
                x=[params.preheat_c], y=[cur_cr], mode="markers+text",
                marker=dict(size=12, color=marker_col, symbol="diamond", line=dict(color=marker_line, width=1.5)),
                text=[f" {cur_cr:.1f} °C/s"], textposition="top right",
                textfont=dict(color=marker_col, size=11.5),
                showlegend=False,
            ),
            row=1, col=2,
        )

    fig.update_xaxes(title_text="Preheat Temperature, T0 (°C)", row=1, col=1)
    fig.update_xaxes(title_text="Preheat Temperature, T0 (°C)", row=1, col=2)
    fig.update_yaxes(title_text="t8/5 Cooling Time (s)", row=1, col=1)
    fig.update_yaxes(title_text="Cooling Rate |dT/dt| (°C/s)", row=1, col=2)
    fig.update_layout(
        height=440,
        legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="left", x=0.0),
        margin=dict(l=55, r=30, t=55, b=95),
    )
    return _apply_lab_style(fig, dark_mode)


def plot_optimizer_window(
    opt_res: Dict[str, object],
    target_t85_s: float,
    t85_tolerance_s: float,
    max_haz_mm: float,
    dark_mode: bool = True,
) -> go.Figure:
    """OUTPUT 7: Current vs. Travel Speed feasible procedure operating window."""
    currents = opt_res["currents_a"]
    speeds = opt_res["speeds_mm_s"]
    t85_grid = opt_res["t85_grid_s"]
    haz_grid = opt_res["haz_grid_mm"]
    feas = opt_res["feasible_grid"].astype(int)
    rec_df: pd.DataFrame = opt_res["recommended_df"]

    infeas_col = "#0F172A" if dark_mode else "#F1F5F9"
    feas_col = "#14532D" if dark_mode else "#BBF7D0"
    t85_line_col = "#38BDF8" if dark_mode else "#2563EB"
    target_col = "#4ADE80" if dark_mode else "#059669"
    haz_col = "#FB7185" if dark_mode else "#DC2626"
    best_txt_col = "#FEF08A" if dark_mode else "#0F172A"

    fig = go.Figure()

    fig.add_trace(
        go.Heatmap(
            x=currents,
            y=speeds,
            z=feas,
            colorscale=[[0.0, infeas_col], [1.0, feas_col]],
            showscale=False,
            hoverinfo="skip",
            name="Feasible Region",
        )
    )

    fig.add_trace(
        go.Contour(
            x=currents,
            y=speeds,
            z=t85_grid,
            contours=dict(coloring="none", showlabels=True, labelfont=dict(size=10, color=t85_line_col)),
            line=dict(color=t85_line_col, width=1.6),
            showscale=False,
            name="t8/5 Contours (s)",
            hovertemplate="I = %{x:.1f} A<br>v = %{y:.2f} mm/s<br>t8/5 = %{z:.2f} s<extra></extra>",
        )
    )

    fig.add_trace(
        go.Contour(
            x=currents,
            y=speeds,
            z=haz_grid,
            contours=dict(
                coloring="none",
                start=float(max_haz_mm),
                end=float(max_haz_mm),
                size=1.0,
                showlabels=True,
                labelfont=dict(size=11, color=haz_col),
            ),
            line=dict(color=haz_col, width=3.0, dash="dash"),
            showscale=False,
            name=f"Max HAZ Limit ({max_haz_mm:.2f} mm)",
            hoverinfo="skip",
        )
    )

    fig.add_trace(
        go.Contour(
            x=currents,
            y=speeds,
            z=t85_grid,
            contours=dict(
                coloring="none",
                start=float(target_t85_s),
                end=float(target_t85_s),
                size=1.0,
                showlabels=True,
                labelfont=dict(size=11, color=target_col),
            ),
            line=dict(color=target_col, width=3.0),
            showscale=False,
            name=f"Target t8/5 ({target_t85_s:.1f} s ± {t85_tolerance_s:.1f} s)",
            hoverinfo="skip",
        )
    )

    if not rec_df.empty:
        fig.add_trace(
            go.Scatter(
                x=rec_df["current_a"],
                y=rec_df["speed_mm_s"],
                mode="markers",
                marker=dict(color="#22C55E", size=9.5, line=dict(color="#FFFFFF", width=1.1)),
                name="Top Recommended Procedures",
                customdata=np.stack(
                    [rec_df["t85_s"], rec_df["haz_width_mm"], rec_df["net_heat_input_kj_mm"]],
                    axis=-1,
                ),
                hovertemplate=(
                    "I = %{x:.1f} A, v = %{y:.2f} mm/s<br>"
                    "t8/5 = %{customdata[0]:.2f} s | HAZ = %{customdata[1]:.2f} mm<br>"
                    "Q = %{customdata[2]:.3f} kJ/mm<extra>Feasible</extra>"
                ),
            )
        )
        best = rec_df.iloc[0]
        fig.add_trace(
            go.Scatter(
                x=[best["current_a"]],
                y=[best["speed_mm_s"]],
                mode="markers+text",
                marker=dict(color="#FACC15", size=17, symbol="star", line=dict(color="#0F172A", width=1.5)),
                text=[f"Best: {best['current_a']:.0f} A, {best['speed_mm_s']:.2f} mm/s"],
                textposition="top center",
                textfont=dict(color=best_txt_col, size=12),
                name="Best Match",
            )
        )

    fig.update_layout(
        title=dict(
            text=(
                f"Feasible Current–Speed Window "
                f"(t8/5 = {target_t85_s:.1f}±{t85_tolerance_s:.1f} s, HAZ ≤ {max_haz_mm:.2f} mm)"
            ),
            font=dict(size=13.5, family="Space Grotesk, Inter, sans-serif"),
        ),
        xaxis_title="Welding Current, I (A)",
        yaxis_title="Welding Travel Speed, v (mm/s)",
        legend=dict(orientation="h", yanchor="top", y=-0.24, xanchor="left", x=0.0),
        height=550,
        margin=dict(l=60, r=30, t=60, b=145),
    )
    return _apply_lab_style(fig, dark_mode)


def plot_practice_case_comparison(
    df_results: pd.DataFrame,
    dark_mode: bool = True,
) -> go.Figure:
    """Grouped comparison of Measured vs. Predicted FZ and HAZ widths across practice cases."""
    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Fusion Zone (FZ) Width (mm)", "Heat-Affected Zone (HAZ) Width per Side (mm)"),
    )
    cases = df_results["case_id"].tolist()
    c_meas = "#2DD4BF" if dark_mode else "#0F766E"
    c_pred = "#FB923C" if dark_mode else "#F97316"

    fig.add_trace(
        go.Bar(name="Measured (Macrograph)", x=cases, y=df_results["fz_measured_mm"], marker_color=c_meas),
        row=1, col=1,
    )
    fig.add_trace(
        go.Bar(name="Predicted (Rosenthal)", x=cases, y=df_results["fz_predicted_mm"], marker_color=c_pred),
        row=1, col=1,
    )

    fig.add_trace(
        go.Bar(name="Measured (Macrograph)", x=cases, y=df_results["haz_measured_mm"], marker_color=c_meas, showlegend=False),
        row=1, col=2,
    )
    fig.add_trace(
        go.Bar(name="Predicted (Rosenthal)", x=cases, y=df_results["haz_predicted_mm"], marker_color=c_pred, showlegend=False),
        row=1, col=2,
    )

    fig.update_yaxes(title_text="Width (mm)", row=1, col=1)
    fig.update_yaxes(title_text="Width (mm)", row=1, col=2)
    fig.update_layout(
        barmode="group",
        height=430,
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="left", x=0.0),
        margin=dict(l=55, r=30, t=55, b=85),
    )
    return _apply_lab_style(fig, dark_mode)
