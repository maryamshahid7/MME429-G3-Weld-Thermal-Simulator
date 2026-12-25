"""MME-429(L) Group 3 — Weld Thermal Simulator (Rosenthal Model & HAZ Prediction).

Futuristic Scientific Laboratory Interface preserving 100% of the verified
governing equations, input contracts, validation rules, and numerical outputs.

Launch locally with:
    streamlit run app/app.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import streamlit as st
from streamlit_image_coordinates import streamlit_image_coordinates

# Ensure both app/ directory and repo root are importable under `streamlit run app/app.py`
APP_DIR = Path(__file__).resolve().parent
REPO_ROOT = APP_DIR.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from charts import (
    plot_haz_subzone_map,
    plot_optimizer_window,
    plot_practice_case_comparison,
    plot_preheat_sensitivity,
    plot_temperature_contour,
    plot_thermal_cycles,
)
from image_tool import (
    ScaleCalibration,
    calibrate_scale,
    compare_measured_vs_predicted,
    display_to_original_coords,
    load_weld_image,
    measure_distance_mm,
    render_annotated_image,
)
from optimizer import run_procedure_optimizer
from thermal_model import (
    DEFAULT_MILD_STEEL,
    PROCESS_DESCRIPTIONS,
    PROCESS_EFFICIENCIES,
    MaterialProperties,
    WeldingParams,
    compute_cooling_metrics,
    compute_temperature_grid,
    compute_thermal_cycles,
    predict_weld_zones,
    run_simulation,
)
from ui_theme import (
    inject_lab_theme,
    render_conceptual_weld_svg,
    render_hero_banner,
    render_limitations_banner,
    render_macrograph_stepper,
    render_result_explainer,
    render_workflow_stepper,
)

# ---------------------------------------------------------------------------
# Page configuration
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Weld Thermal Simulator — MME-429(L) Group 3",
    page_icon="🔥",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# Data loaders (relative to repo root — works identically on Streamlit Cloud)
# ---------------------------------------------------------------------------
@st.cache_data
def load_materials_table() -> pd.DataFrame:
    clean_path = REPO_ROOT / "data" / "clean" / "materials.csv"
    if clean_path.exists():
        return pd.read_csv(clean_path)
    return pd.DataFrame(
        [
            {
                "material": DEFAULT_MILD_STEEL.name,
                "k_w_mk": DEFAULT_MILD_STEEL.k_w_mk,
                "rho_c_j_m3k": DEFAULT_MILD_STEEL.rho_c_j_m3k,
                "alpha_m2_s": DEFAULT_MILD_STEEL.alpha_m2_s,
                "t_melt_c": DEFAULT_MILD_STEEL.t_melt_c,
                "a1_c": DEFAULT_MILD_STEEL.a1_c,
                "a3_c": DEFAULT_MILD_STEEL.a3_c,
                "source": DEFAULT_MILD_STEEL.source,
            }
        ]
    )


@st.cache_data
def load_practice_cases() -> pd.DataFrame:
    raw_path = REPO_ROOT / "data" / "raw" / "test_cases.csv"
    if raw_path.exists():
        return pd.read_csv(raw_path)
    return pd.DataFrame()


@st.cache_data
def load_clean_results() -> pd.DataFrame:
    res_path = REPO_ROOT / "data" / "clean" / "results.csv"
    if res_path.exists():
        return pd.read_csv(res_path)
    return pd.DataFrame()


# ---------------------------------------------------------------------------
# Session state initialization (exact original defaults preserved)
# ---------------------------------------------------------------------------
def _init_state() -> None:
    defaults = {
        "process": "GTAW",
        "voltage_v": 12.0,
        "current_a": 120.0,
        "speed_mm_s": 2.0,
        "thickness_mm": 10.0,
        "preheat_c": 25.0,
        "model_choice": "AUTO",
        "use_custom_eta": False,
        "custom_eta": 0.60,
        # Image measurement tool state (stored in ORIGINAL full-res pixel coords)
        "img_id": None,
        "cal_pts": [],
        "fz_pts": [],
        "haz_pts": [],
        "last_click_token": None,
        "known_scale_mm": 4.0,
        # Pure UI experience state
        "lab_theme": "Dark Lab",
        "beginner_guide": True,
        "show_onboarding": True,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


_init_state()


def _apply_preset(
    process: str,
    voltage_v: float,
    current_a: float,
    speed_mm_s: float,
    thickness_mm: float,
    preheat_c: float,
    model_choice: str = "AUTO",
) -> None:
    st.session_state["process"] = process
    st.session_state["voltage_v"] = float(voltage_v)
    st.session_state["current_a"] = float(current_a)
    st.session_state["speed_mm_s"] = float(speed_mm_s)
    st.session_state["thickness_mm"] = float(thickness_mm)
    st.session_state["preheat_c"] = float(preheat_c)
    st.session_state["model_choice"] = model_choice
    st.session_state["use_custom_eta"] = False
    st.session_state["custom_eta"] = PROCESS_EFFICIENCIES.get(process, 0.60)


# ---------------------------------------------------------------------------
# Sidebar — Lab Display Controls, Presets, Welding Parameters & Materials
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🔥 Welding Research Console")
    st.caption("MME-429(L) Lab-VI · Group 3 Control Panel")

    # Pure presentation controls (stacked neatly so labels never truncate in sidebar)
    lab_theme = st.radio(
        "Lab Theme",
        options=["Dark Lab", "Light Lab"],
        key="lab_theme",
        horizontal=True,
    )
    beginner_mode = st.toggle(
        "Beginner Guide & Explanations",
        key="beginner_guide",
        help="Show plain-English explanations alongside scientific/technical details.",
    )

    dark_mode = lab_theme == "Dark Lab"
    palette = inject_lab_theme(dark_mode=dark_mode)

    st.divider()
    st.subheader("1. Quick Presets (Optional)")
    practice_df = load_practice_cases()
    preset_options = [
        "Manual Default — GTAW (12 V, 120 A, 2 mm/s, 10 mm)",
        "Example — SMAW Thick Plate (24 V, 150 A, 3 mm/s, 16 mm)",
        "Example — GTAW Thin Sheet (14 V, 110 A, 3 mm/s, 3 mm)",
    ]
    if not practice_df.empty:
        for _, row in practice_df.iterrows():
            preset_options.append(
                f"Practice Case {row['case_id']} — {row['process']} ({row['thickness_mm']} mm)"
            )

    chosen_preset = st.selectbox("Load parameter preset", preset_options, index=0)
    if st.button("Load Selected Preset", width="stretch"):
        if chosen_preset.startswith("Manual Default"):
            _apply_preset("GTAW", 12.0, 120.0, 2.0, 10.0, 25.0, "AUTO")
        elif "SMAW Thick Plate" in chosen_preset:
            _apply_preset("SMAW", 24.0, 150.0, 3.0, 16.0, 100.0, "AUTO")
        elif "GTAW Thin Sheet" in chosen_preset:
            _apply_preset("GTAW", 14.0, 110.0, 3.0, 3.0, 25.0, "AUTO")
        elif chosen_preset.startswith("Practice Case") and not practice_df.empty:
            cid = chosen_preset.split()[2]
            match = practice_df[practice_df["case_id"] == cid].iloc[0]
            t0_val = 25.0 if pd.isna(match["preheat_c"]) else float(match["preheat_c"])
            _apply_preset(
                str(match["process"]),
                float(match["voltage_v"]),
                float(match["current_a"]),
                float(match["speed_mm_s"]),
                float(match["thickness_mm"]),
                t0_val,
                "AUTO",
            )
        st.rerun()

    st.divider()
    st.subheader("2. Welding Parameters")
    if beginner_mode:
        st.caption(
            "Adjust electrical power (V, I), torch speed (v), plate thickness (d), and starting temperature (T0). "
            "Every output updates live."
        )

    process = st.selectbox(
        "Welding Process (sets default η)",
        options=list(PROCESS_EFFICIENCIES.keys()),
        key="process",
        help="Beginner: Choose how the arc is generated. Technical: Sets arc thermal efficiency η (GTAW=0.60, SMAW=0.80).",
    )
    default_eta = PROCESS_EFFICIENCIES[process]
    st.caption(f"Process efficiency: **{PROCESS_DESCRIPTIONS[process]}**")

    use_custom_eta = st.checkbox(
        "Override arc efficiency η manually",
        key="use_custom_eta",
    )
    if use_custom_eta:
        eta_val = st.number_input(
            "Custom Arc Efficiency, η (dimensionless)",
            min_value=0.05,
            max_value=1.00,
            step=0.05,
            format="%.2f",
            key="custom_eta",
        )
        eta_status = f"User-modified (η = {eta_val:.2f}; process default is {default_eta:.2f})"
    else:
        eta_val = default_eta
        eta_status = f"Process default (η = {eta_val:.2f})"

    voltage_v = st.number_input(
        "Arc Voltage, V (V)",
        min_value=-50.0,
        max_value=120.0,
        step=0.5,
        format="%.2f",
        key="voltage_v",
        help="Beginner: Controls arc length & bead width. Typical arc welding: 10–35 V. Must be > 0 V.",
    )
    current_a = st.number_input(
        "Welding Current, I (A)",
        min_value=-100.0,
        max_value=2000.0,
        step=5.0,
        format="%.1f",
        key="current_a",
        help="Beginner: Main heat dial — higher current melts deeper and widens the HAZ. Typical: 50–400 A.",
    )
    speed_mm_s = st.number_input(
        "Travel Speed, v (mm/s)",
        min_value=0.0,
        max_value=100.0,
        step=0.1,
        format="%.2f",
        key="speed_mm_s",
        help="Beginner: How fast the torch moves. Faster speed = less heat per mm. Entering 0 triggers a safety warning.",
    )
    thickness_mm = st.number_input(
        "Plate Thickness, d or g (mm)",
        min_value=0.0,
        max_value=250.0,
        step=0.5,
        format="%.2f",
        key="thickness_mm",
        help="Beginner: Thick plates pull heat away in 3D (faster cooling); thin sheets trap heat laterally in 2D.",
    )
    preheat_c = st.number_input(
        "Preheat / Initial Temperature, T0 (°C)",
        min_value=-50.0,
        max_value=600.0,
        step=5.0,
        format="%.1f",
        key="preheat_c",
        help="Beginner: Warming the steel before welding slows cooling and helps prevent brittle cracks. Must be < 500 °C for t8/5.",
    )
    model_choice = st.radio(
        "Thermal Model Selection",
        options=["AUTO", "THICK", "THIN"],
        format_func=lambda m: {
            "AUTO": "AUTO (EN 1011-2 d_trans criterion)",
            "THICK": "Thick Plate (3D Rosenthal)",
            "THIN": "Thin Plate (2D Rosenthal)",
        }[m],
        key="model_choice",
        help="AUTO compares plate thickness d against EN 1011-2 transition thickness d_trans to select 3D or 2D physically.",
    )

    st.divider()
    with st.expander("3. Material Properties (Kou, 2003 Defaults)", expanded=False):
        mat_df = load_materials_table()
        mat_names = mat_df["material"].tolist()
        sel_mat_name = st.selectbox("Reference Material", mat_names, index=0)
        mat_row = mat_df[mat_df["material"] == sel_mat_name].iloc[0]

        k_in = st.number_input(
            "Thermal Conductivity, k (W/m·K)",
            min_value=1.0,
            max_value=450.0,
            value=float(mat_row["k_w_mk"]),
            step=1.0,
            format="%.1f",
        )
        rho_c_mj = st.number_input(
            "Volumetric Heat Capacity, ρC (×10⁶ J/m³·K)",
            min_value=0.5,
            max_value=15.0,
            value=float(mat_row["rho_c_j_m3k"]) / 1e6,
            step=0.1,
            format="%.2f",
        )
        alpha_e6 = st.number_input(
            "Thermal Diffusivity, α (×10⁻⁶ m²/s)",
            min_value=0.5,
            max_value=150.0,
            value=float(mat_row["alpha_m2_s"]) * 1e6,
            step=0.5,
            format="%.2f",
        )
        tm_in = st.number_input(
            "Melting Temperature, Tm (°C)",
            min_value=400.0,
            max_value=2500.0,
            value=float(mat_row["t_melt_c"]),
            step=10.0,
            format="%.1f",
        )
        a1_in = st.number_input(
            "Lower Critical Temp, A1 (°C)",
            min_value=300.0,
            max_value=1200.0,
            value=float(mat_row["a1_c"]),
            step=1.0,
            format="%.1f",
        )
        a3_in = st.number_input(
            "Upper Critical Temp, A3 (°C)",
            min_value=500.0,
            max_value=1300.0,
            value=float(mat_row["a3_c"]),
            step=5.0,
            format="%.1f",
        )
        cghaz_in = st.number_input(
            "CGHAZ Lower Threshold (°C)",
            min_value=900.0,
            max_value=1450.0,
            value=1100.0,
            step=10.0,
            format="%.1f",
        )

        is_default_mat = (
            abs(k_in - DEFAULT_MILD_STEEL.k_w_mk) < 1e-6
            and abs(rho_c_mj * 1e6 - DEFAULT_MILD_STEEL.rho_c_j_m3k) < 1e-3
            and abs(alpha_e6 * 1e-6 - DEFAULT_MILD_STEEL.alpha_m2_s) < 1e-9
            and abs(tm_in - DEFAULT_MILD_STEEL.t_melt_c) < 1e-6
            and abs(a1_in - DEFAULT_MILD_STEEL.a1_c) < 1e-6
            and abs(a3_in - DEFAULT_MILD_STEEL.a3_c) < 1e-6
        )
        mat_source_tag = (
            f"Default ({mat_row['source']})"
            if is_default_mat
            else f"User-modified (base preset: {sel_mat_name})"
        )
        st.caption(f"Property status: **{mat_source_tag}**")

    material = MaterialProperties(
        name=sel_mat_name if is_default_mat else f"{sel_mat_name} (Custom)",
        k_w_mk=float(k_in),
        rho_c_j_m3k=float(rho_c_mj) * 1e6,
        alpha_m2_s=float(alpha_e6) * 1e-6,
        t_melt_c=float(tm_in),
        a1_c=float(a1_in),
        a3_c=float(a3_in),
        t_cghaz_c=float(cghaz_in),
        source=str(mat_row["source"]),
    )

    params = WeldingParams(
        process=process,
        voltage_v=float(voltage_v),
        current_a=float(current_a),
        speed_mm_s=float(speed_mm_s),
        thickness_mm=float(thickness_mm),
        preheat_c=float(preheat_c),
        model_choice=model_choice,
        efficiency_override=float(eta_val) if use_custom_eta else None,
    )

# ---------------------------------------------------------------------------
# Run master simulation (protected scientific core — unchanged!)
# ---------------------------------------------------------------------------
sim = run_simulation(params, material)

# Futuristic Command Hero Banner + Always-Visible Engineering Limitations Banner
render_hero_banner(sim, process, params.efficiency)
render_limitations_banner()

# Interactive Beginner Onboarding Journey (short, engaging, 1-click dismissible)
if beginner_mode and st.session_state["show_onboarding"]:
    with st.container():
        st.markdown(
            """
            <div class="lab-onboard">
              <strong style="font-family:'Space Grotesk',sans-serif;font-size:1.0rem;color:var(--lab-cyan);">
                Welcome to the Welding Thermal Lab — New to Welding? Start Here in 30 Seconds
              </strong><br/>
              <span style="font-size:0.87rem;">
                When a welding torch moves across steel, it melts a narrow <strong>Fusion Zone (FZ)</strong> and heats a surrounding
                <strong>Heat-Affected Zone (HAZ)</strong> whose crystal structure changes without melting. If the weld cools too fast,
                hard brittle martensite can crack; if it cools too slowly, coarse grains weaken the joint.
                Try a 1-click guided experiment below or enter your own parameters in the sidebar!
              </span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        ob1, ob2, ob3, ob4 = st.columns([1.15, 1.25, 1.15, 0.75])
        ob1.button(
            "Thin Sheet (2D)",
            width="stretch",
            on_click=_apply_preset,
            args=("GTAW", 14.0, 110.0, 3.0, 3.0, 25.0, "AUTO"),
        )
        ob2.button(
            "Thick Plate + Preheat (3D)",
            width="stretch",
            on_click=_apply_preset,
            args=("SMAW", 24.0, 150.0, 3.0, 16.0, 100.0, "AUTO"),
        )
        ob3.button(
            "Real S355 Weld (PC01)",
            width="stretch",
            on_click=_apply_preset,
            args=("SMAW", 20.3, 160.0, 4.26, 10.0, 20.0, "AUTO"),
        )
        ob4.button(
            "Hide Guide",
            width="stretch",
            on_click=lambda: st.session_state.__setitem__("show_onboarding", False),
        )

# Display blocking validation errors clearly without crashing
if not sim["ok"]:
    st.error("Simulation paused — please correct the following input issue(s) in the sidebar:")
    for err in sim["validation"].errors:
        st.warning(f"Input Error: {err}")
else:
    for warn in sim["validation"].warnings:
        st.warning(f"Engineering Warning: {warn}")
    if sim["model_selection"]["mismatch_warning"]:
        st.info(sim["model_selection"]["mismatch_warning"])

# ---------------------------------------------------------------------------
# Main Navigation Tabs (All 7 required outputs + Practice Cases & Science)
# ---------------------------------------------------------------------------
tabs = st.tabs(
    [
        "1. Lab Command & Results",
        "2. Heat Map (Output 1)",
        "3. Thermal History (Output 3)",
        "4. HAZ Zones (Output 4)",
        "5. Macrograph Lab (Output 5)",
        "6. Cooling & t8/5 (Output 6)",
        "7. Procedure Optimizer (Output 7)",
        "8. Real Welds & Self-Checks",
        "9. Science, Limits & Sources",
    ]
)

# ===========================================================================
# TAB 1: LAB COMMAND & RESULTS DASHBOARD (OUTPUT 2)
# ===========================================================================
with tabs[0]:
    render_workflow_stepper(active_step=5 if sim["ok"] else 3)
    st.subheader("Live Simulation Telemetry Dashboard (Output 2)")

    if not sim["ok"]:
        st.info("Enter valid positive welding parameters in the sidebar to compute live predictions.")
    else:
        hi = sim["heat_input"]
        sel = sim["model_selection"]
        zones = sim["zones"]
        zones_alt = sim["zones_alt"]
        cool = sim["cooling"]

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Net Heat Input (Hnet)", f"{hi['h_net_kj_mm']:.3f} kJ/mm", f"{hi['h_net_j_mm']:.1f} J/mm")
        c2.metric("Gross Heat Input", f"{hi['h_gross_kj_mm']:.3f} kJ/mm", f"η = {params.efficiency:.2f} ({params.process})")
        c3.metric("Predicted Fusion Zone Width", f"{zones['fz_width_mm']:.2f} mm", f"Half-width = {zones['fz_half_width_mm']:.2f} mm")
        c4.metric("Predicted HAZ Width (per side)", f"{zones['haz_width_mm']:.2f} mm", f"Total span = {zones['total_haz_span_mm']:.2f} mm")

        c5, c6, c7, c8 = st.columns(4)
        short_model = "3D (Thick)" if sel["resolved_model"] == "3D" else "2D (Thin)"
        c5.metric("Active Thermal Model", short_model, str(sel["selection_mode"]))
        t85_str = f"{cool['t85_selected_s']:.2f} s" if math.isfinite(cool["t85_selected_s"]) else "Undefined (T0 ≥ 500 °C)"
        c6.metric("EN 1011-2 t8/5", t85_str, f"Risk: {cool['metallurgy']['risk_level']}")
        c7.metric("Centreline Cooling Rate (550 °C)", f"{cool['cooling_rate_selected_c_s']:.1f} °C/s", f"Model: {cool['resolved_model']}")
        c8.metric("Peak Temp at Fusion Boundary", f"{material.t_melt_c:.0f} °C", f"HAZ outer = {material.a1_c:.0f} °C")

        # Conceptual live-labeled cross-section visual guide
        render_conceptual_weld_svg(
            zones=zones,
            process=params.process,
            thickness_mm=params.thickness_mm,
            resolved_model=str(sel["resolved_model"]),
            dark_mode=dark_mode,
        )

        # 3-Question Beginner Result Decoder
        render_result_explainer(
            what=(
                f"Your {params.process} arc delivers <strong>{hi['h_net_kj_mm']:.3f} kJ/mm</strong> of net energy, "
                f"melting a <strong>{zones['fz_width_mm']:.2f} mm</strong> wide Fusion Zone and creating a "
                f"<strong>{zones['haz_width_mm']:.2f} mm</strong> Heat-Affected Zone on each side."
            ),
            meaning=(
                f"At plate thickness <strong>{params.thickness_mm:.1f} mm</strong>, heat conducts primarily in "
                f"<strong>{sel['label']}</strong> mode. The steel cools from 800 °C to 500 °C in "
                f"<strong>{t85_str}</strong> ({cool['metallurgy']['category']})."
            ),
            why_it_matters=(
                "Weld strength and toughness depend on keeping the HAZ narrow while avoiding ultra-fast cooling "
                "(t8/5 < 5 s can form brittle martensite and cold cracks) or excessively slow cooling (> 25 s coarsens grains)."
            ),
            technical_note=(
                f"- **Physical Regime:** {sel['regime_description']}\n"
                f"- **EN 1011-2 Transition Thickness:** $d_{{\\text{{trans}}}} = {sel['d_trans_mm']:.2f}\\text{{ mm}}$ "
                f"| **Kou Relative Thickness:** $\\tau = {sel['tau']:.3f}$ (evaluated at 550 °C)\n"
                f"- **Arc Efficiency:** {eta_status}\n"
                f"- **Material Properties:** {mat_source_tag} "
                f"($k={material.k_w_mk:.1f}\\text{{ W/m·K}}$, $\\rho C={material.rho_c_j_m3k/1e6:.2f}\\times 10^6\\text{{ J/m}}^3\\text{{·K}}$, "
                f"$\\alpha={material.alpha_m2_s*1e6:.2f}\\times 10^{{-6}}\\text{{ m}}^2\\text{{/s}}$)"
            ),
            show_beginner=beginner_mode,
        )

        st.markdown("#### Model Selection Diagnostics & 2D vs. 3D Comparison")
        col_left, col_right = st.columns([1.15, 1.0])
        with col_left:
            d_tr_txt = f"{sel['d_trans_mm']:.2f} mm" if math.isfinite(sel["d_trans_mm"]) else "N/A"
            tau_txt = f"{sel['tau']:.3f}" if math.isfinite(sel["tau"]) else "N/A"
            st.info(
                f"**Physical Regime Classification:** {sel['regime_description']}\n\n"
                f"- Plate thickness: **{params.thickness_mm:.2f} mm** | "
                f"EN 1011-2 $d_{{\\text{{trans}}}}$: **{d_tr_txt}** | "
                f"Kou $\\tau$ (550 °C): **{tau_txt}**\n"
                f"- Arc efficiency: **{eta_status}**\n"
                f"- Material: **{mat_source_tag}**"
            )
        with col_right:
            comp_df = pd.DataFrame(
                [
                    {
                        "Metric": "Fusion Zone Width (mm)",
                        f"Selected ({zones['model']})": round(zones["fz_width_mm"], 2),
                        f"Alt ({zones_alt['model']})": round(zones_alt["fz_width_mm"], 2),
                    },
                    {
                        "Metric": "HAZ Width / Side (mm)",
                        f"Selected ({zones['model']})": round(zones["haz_width_mm"], 2),
                        f"Alt ({zones_alt['model']})": round(zones_alt["haz_width_mm"], 2),
                    },
                    {
                        "Metric": "Adams 2D HAZ (mm)",
                        f"Selected ({zones['model']})": round(zones["adams_haz_width_mm"], 2),
                        f"Alt ({zones_alt['model']})": round(zones_alt["adams_haz_width_mm"], 2),
                    },
                    {
                        "Metric": "t8/5 EN 1011-2 (s)",
                        f"Selected ({zones['model']})": round(cool["t85_selected_s"], 2) if math.isfinite(cool["t85_selected_s"]) else np.nan,
                        f"Alt ({zones_alt['model']})": round(
                            cool["t85_2d_s"] if zones["model"] == "3D" else cool["t85_3d_s"], 2
                        ) if math.isfinite(cool["t85_selected_s"]) else np.nan,
                    },
                ]
            )
            st.dataframe(comp_df, width="stretch", hide_index=True)

        with st.expander("View Original Unrounded Numerical Output Summary", expanded=False):
            raw_out = pd.DataFrame(
                [
                    {"Quantity": "Gross Arc Power q_gross (W)", "Value": f"{hi['q_gross_w']:.4f}"},
                    {"Quantity": "Net Arc Power q_net (W)", "Value": f"{hi['q_net_w']:.4f}"},
                    {"Quantity": "Net Heat Input H_net (J/mm)", "Value": f"{hi['h_net_j_mm']:.4f}"},
                    {"Quantity": "Net Heat Input Q (kJ/mm)", "Value": f"{hi['h_net_kj_mm']:.6f}"},
                    {"Quantity": "FZ Width (mm)", "Value": f"{zones['fz_width_mm']:.6f}"},
                    {"Quantity": "HAZ Width per Side (mm)", "Value": f"{zones['haz_width_mm']:.6f}"},
                    {"Quantity": "CGHAZ / FGHAZ / ICHAZ Widths (mm)", "Value": f"{zones['cghaz_width_mm']:.4f} / {zones['fghaz_width_mm']:.4f} / {zones['ichaz_width_mm']:.4f}"},
                    {"Quantity": "EN 1011-2 t8/5 3D / 2D (s)", "Value": f"{cool['t85_3d_s']:.4f} / {cool['t85_2d_s']:.4f}"},
                    {"Quantity": "Cooling Rate at 550 °C 3D / 2D (°C/s)", "Value": f"{cool['cooling_rate_3d_c_s']:.4f} / {cool['cooling_rate_2d_c_s']:.4f}"},
                ]
            )
            st.dataframe(raw_out, width="stretch", hide_index=True)

# ===========================================================================
# TAB 2: TEMPERATURE DISTRIBUTION MAP (OUTPUT 1)
# ===========================================================================
with tabs[1]:
    st.subheader("2D Moving-Arc Surface Temperature Map (Output 1)")
    if not sim["ok"]:
        st.info("Fix sidebar input errors to render the temperature distribution map.")
    else:
        col_m1, col_m2, col_m3 = st.columns([1.25, 1.0, 1.0])
        with col_m1:
            map_model_override = st.radio(
                "View model on contour map",
                options=["Use Sidebar Model", "Thick Plate (3D)", "Thin Plate (2D)"],
                horizontal=True,
            )
        with col_m2:
            auto_zoom = st.checkbox("Auto-frame window around HAZ", value=True)
        with col_m3:
            cap_temp = st.slider("Colour-scale upper display cap (°C)", 1600, 3500, 2400, 100)

        x_min_opt, x_max_opt, y_max_opt = None, None, None
        if not auto_zoom:
            c_z1, c_z2, c_z3 = st.columns(3)
            x_min_opt = c_z1.number_input("Min ξ behind arc (mm)", value=-35.0, max_value=-2.0, step=5.0)
            x_max_opt = c_z2.number_input("Max ξ ahead of arc (mm)", value=10.0, min_value=1.0, step=2.0)
            y_max_opt = c_z3.number_input("Max |y| half-span (mm)", value=12.0, min_value=2.0, step=2.0)

        override_key = (
            None
            if map_model_override == "Use Sidebar Model"
            else ("3D" if "3D" in map_model_override else "2D")
        )
        grid = compute_temperature_grid(
            params,
            material,
            model=override_key,
            x_min_mm=x_min_opt,
            x_max_mm=x_max_opt,
            y_max_mm=y_max_opt,
            cap_temp_c=float(cap_temp),
        )
        fig_map = plot_temperature_contour(grid, material, params, dark_mode=dark_mode)
        st.plotly_chart(fig_map, width="stretch", theme=None)

        gz = grid["zones"]
        st.caption(
            f"Active contour model: **{grid['model_label']}** | "
            f"Fusion Zone contour ($T_m = {material.t_melt_c:.0f}\\ ^\\circ\\text{{C}}$): "
            f"full width = **{gz['fz_width_mm']:.2f} mm** | "
            f"HAZ contour ($A_1 = {material.a1_c:.0f}\\ ^\\circ\\text{{C}}$): "
            f"per-side width = **{gz['haz_width_mm']:.2f} mm**, outer span = **{gz['total_haz_span_mm']:.2f} mm**."
        )

        render_result_explainer(
            what="A top-down infrared-style thermal map showing temperature around the welding torch (green star at 0, 0) moving to the right.",
            meaning="Inside the solid white oval (1510 °C), steel is completely molten. Between the white line and dashed cyan line (727 °C) lies the solid Heat-Affected Zone.",
            why_it_matters="A longer comet-shaped tail indicates slower cooling; a wider cyan contour means a wider zone of base steel has altered microstructure. Toggle 3D vs. 2D above to watch how thin plates trap heat.",
            technical_note=(
                "Rosenthal isotherms are strictly symmetric about $y = 0$ on a flat plate. Ahead of the arc ($\\xi > 0$), "
                "steep thermal gradients compress contours; behind the arc ($\\xi < 0$), heat trails in a teardrop profile governed by the Peclet ratio $v / (2\\alpha)$."
            ),
            show_beginner=beginner_mode,
        )

# ===========================================================================
# TAB 3: THERMAL CYCLE PLOTS (OUTPUT 3)
# ===========================================================================
with tabs[2]:
    st.subheader("Weld Thermal History T(t) at Selected Distances (Output 3)")
    if not sim["ok"]:
        st.info("Fix sidebar input errors to compute thermal cycles.")
    else:
        zones = sim["zones"]
        y_fz = zones["fz_half_width_mm"]
        y_haz = zones["y_ichaz_mm"]

        default_dists = [
            round(max(y_fz + 0.25 * zones["haz_width_mm"], 0.5), 2),
            round(max(y_fz + 0.60 * zones["haz_width_mm"], 1.0), 2),
            round(max(y_haz, 1.5), 2),
            round(max(y_haz * 1.4, 2.5), 2),
        ]

        c_tc1, c_tc2 = st.columns([2.0, 1.0])
        with c_tc1:
            dist_text = st.text_input(
                "Observation distances y from weld centreline (mm, comma-separated)",
                value=", ".join(f"{d:.2f}" for d in default_dists),
                help="Enter positive transverse distances in mm (e.g. 1.5, 2.5, 4.0, 6.0).",
            )
        with c_tc2:
            t_max_slider = st.slider("Cooling duration shown, t_max (s)", 10, 150, 45, 5)

        parsed_dists: List[float] = []
        bad_tokens: List[str] = []
        for tok in dist_text.split(","):
            tok_s = tok.strip()
            if not tok_s:
                continue
            try:
                val = float(tok_s)
                if val > 0 and math.isfinite(val):
                    parsed_dists.append(val)
                else:
                    bad_tokens.append(tok_s)
            except ValueError:
                bad_tokens.append(tok_s)

        if bad_tokens:
            st.warning(f"Ignored invalid distance entries (must be positive numbers in mm): {', '.join(bad_tokens)}")

        if not parsed_dists:
            st.warning("Enter at least one positive observation distance in mm to plot thermal cycles.")
        else:
            parsed_dists = sorted(set(parsed_dists))[:7]
            tc_data = compute_thermal_cycles(
                parsed_dists, params, material, t_min_s=-5.0, t_max_s=float(t_max_slider)
            )
            st.plotly_chart(plot_thermal_cycles(tc_data, material, params, dark_mode=dark_mode), width="stretch", theme=None)

            rows = []
            for cyc in tc_data["cycles"]:
                rows.append(
                    {
                        "Distance y (mm)": f"{cyc['y_mm']:.2f}",
                        "Peak Temperature Tp (°C)": f"{cyc['peak_temp_c']:.1f}",
                        "Time of Peak (s)": f"{cyc['t_peak_s']:.2f}",
                        "Metallurgical Zone": cyc["zone"],
                        "Local Cycle t8/5 (s)": (
                            f"{cyc['t85_cycle_s']:.2f}"
                            if math.isfinite(cyc["t85_cycle_s"])
                            else "N/A (Tp < 800 °C or T_end > 500 °C)"
                        ),
                    }
                )
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

            render_result_explainer(
                what="Temperature-versus-time curves recorded by virtual thermocouples placed at fixed distances from the weld centreline.",
                meaning="Left of t = 0 s shows rapid heating as the arc approaches; right of t = 0 s shows cooling. Curves farther from the weld peak lower and slightly later.",
                why_it_matters="The time spent cooling through the shaded 800 → 500 °C band dictates whether steel transforms into tough ferrite/bainite or brittle martensite.",
                technical_note="Computed via the quasi-steady moving-coordinate transformation $t = -\\xi / v$ at fixed $y$. Local cycle $t_{8/5}$ is numerically interpolated along each cooling branch when $T_p \\ge 800\\ ^\\circ\\text{C}$.",
                show_beginner=beginner_mode,
            )

# ===========================================================================
# TAB 4: HAZ SUB-ZONE MAP & ADAMS EQUATION (OUTPUT 4)
# ===========================================================================
with tabs[3]:
    st.subheader("HAZ Sub-Zone Architecture & Adams Equation (Output 4)")
    if not sim["ok"]:
        st.info("Fix sidebar input errors to render the HAZ sub-zone map.")
    else:
        zones = sim["zones"]
        hi = sim["heat_input"]

        st.plotly_chart(
            plot_haz_subzone_map(zones, params, material, hi, dark_mode=dark_mode),
            width="stretch",
            theme=None,
        )

        st.markdown("#### Predicted HAZ Sub-Zone Widths & Microstructural Meaning (Mild / C-Mn Steel)")
        sub_df = pd.DataFrame(
            [
                {
                    "Zone": "Fusion Zone (FZ — half-width)",
                    "Peak Temp Range": f"Tp ≥ {material.t_melt_c:.0f} °C",
                    "Distance from Centreline (mm)": f"0.00 – {zones['fz_half_width_mm']:.2f}",
                    "Width per Side (mm)": f"{zones['fz_half_width_mm']:.2f} (Full bead = {zones['fz_width_mm']:.2f})",
                    "Metallurgical Characteristics": "Complete melting & solidification; columnar dendritic weld metal.",
                },
                {
                    "Zone": "Coarse-Grained HAZ (CGHAZ)",
                    "Peak Temp Range": f"{material.t_cghaz_c:.0f} – {material.t_melt_c:.0f} °C",
                    "Distance from Centreline (mm)": f"{zones['fz_half_width_mm']:.2f} – {zones['y_cghaz_mm']:.2f}",
                    "Width per Side (mm)": f"{zones['cghaz_width_mm']:.2f}",
                    "Metallurgical Characteristics": "Severe austenite grain growth; highest hardenability & cold-cracking risk.",
                },
                {
                    "Zone": "Fine-Grained HAZ (FGHAZ)",
                    "Peak Temp Range": f"{material.a3_c:.0f} – {material.t_cghaz_c:.0f} °C",
                    "Distance from Centreline (mm)": f"{zones['y_cghaz_mm']:.2f} – {zones['y_fghaz_mm']:.2f}",
                    "Width per Side (mm)": f"{zones['fghaz_width_mm']:.2f}",
                    "Metallurgical Characteristics": "Complete austenitization & recrystallization; fine, tough grain structure.",
                },
                {
                    "Zone": "Intercritical HAZ (ICHAZ)",
                    "Peak Temp Range": f"{material.a1_c:.0f} – {material.a3_c:.0f} °C",
                    "Distance from Centreline (mm)": f"{zones['y_fghaz_mm']:.2f} – {zones['y_ichaz_mm']:.2f}",
                    "Width per Side (mm)": f"{zones['ichaz_width_mm']:.2f}",
                    "Metallurgical Characteristics": "Partial austenitization (ferrite + austenite); localized M-A islands possible.",
                },
                {
                    "Zone": "Subcritical HAZ (SCHAZ)",
                    "Peak Temp Range": f"Below A1 (< {material.a1_c:.0f} °C)",
                    "Distance from Centreline (mm)": f"> {zones['y_ichaz_mm']:.2f}",
                    "Width per Side (mm)": (
                        f"{zones['schaz_500c_width_mm']:.2f} (727 → 500 °C tempering band)"
                        if math.isfinite(zones["schaz_500c_width_mm"])
                        else "Extends to T0"
                    ),
                    "Metallurgical Characteristics": "No allotropic transformation; carbide spheroidization / tempering only.",
                },
            ]
        )
        st.dataframe(sub_df, width="stretch", hide_index=True)

        st.markdown("#### Adams Thin-Plate Peak Temperature Equation Comparison")
        st.latex(
            r"\frac{1}{T_p - T_0} = \frac{4.13\,\rho C\,g\,Y}{H_{\text{net}}} + \frac{1}{T_m - T_0}"
        )
        st.write(
            f"- **Rosenthal ({zones['model']}) total HAZ width ($T_m \\to A_1$):** **{zones['haz_width_mm']:.2f} mm** per side\n"
            f"- **Adams 2D closed-form HAZ width ($Y$ at $T_p = {material.a1_c:.0f}\\ ^\\circ\\text{{C}}$):** "
            f"**{zones['adams_haz_width_mm']:.2f} mm** per side "
            f"(CGHAZ: {zones['adams_cghaz_width_mm']:.2f} mm, FGHAZ: {zones['adams_fghaz_width_mm']:.2f} mm, "
            f"ICHAZ: {zones['adams_ichaz_width_mm']:.2f} mm)"
        )

        render_result_explainer(
            what="A slice moving sideways away from the weld centreline showing peak temperature and all four steel HAZ sub-zones.",
            meaning="Right next to melted metal sits the Coarse-Grained HAZ (orange, >1100 °C), followed by Fine-Grained (yellow), Intercritical (blue), and unaffected base metal.",
            why_it_matters="The Coarse-Grained HAZ (CGHAZ) is usually the weakest link in a welded steel joint — minimizing CGHAZ width preserves impact toughness and crack resistance.",
            technical_note=f"Adams's constant $4.13 = \\sqrt{{2\\pi e}}$ comes from the high-speed 2D Rosenthal asymptote. Uses $A_1 = {material.a1_c:.0f}\\ ^\\circ\\text{{C}}$ and documented $A_3 = {material.a3_c:.0f}\\ ^\\circ\\text{{C}}$.",
            show_beginner=beginner_mode,
        )

# ===========================================================================
# TAB 5: MACROGRAPH LAB — IMAGE MEASUREMENT & COMPARISON TOOL (OUTPUT 5)
# ===========================================================================
with tabs[4]:
    st.subheader("Macrograph Metrology Lab — Image Measurement & Comparison (Output 5)")
    st.info(
        "**Metallurgical Guidance:** Measurement accuracy depends on correctly identifying the etched "
        "fusion boundary (solidified dendritic weld metal vs. recrystallized HAZ) and the outer HAZ "
        "boundary (transformed HAZ vs. unaffected base metal). All coordinates are stored in "
        "original full-resolution pixels so changing the display width slider NEVER invalidates your scale calibration."
    )

    # Step 1: Image Upload OR Built-in Practice Case Macrograph
    st.markdown("### Step 1: Upload Etched Weld Cross-Section Image (JPG or PNG)")
    c_u1, c_u2 = st.columns([1.6, 1.0])
    with c_u1:
        uploaded = st.file_uploader(
            "Upload weld cross-section photo (JPG, JPEG, PNG)",
            type=["jpg", "jpeg", "png"],
            help="Upload any unseen instructor macrograph with a visible ruler or scale bar.",
        )
    with c_u2:
        sample_choices = ["None (use uploaded image)"]
        if not practice_df.empty:
            for _, row in practice_df.iterrows():
                sample_choices.append(f"{row['case_id']}: {Path(row['image_file']).name}")
        sample_pick = st.selectbox("Or test with an open-access practice macrograph", sample_choices)

    raw_bytes: Optional[bytes] = None
    active_img_id: Optional[str] = None
    if uploaded is not None:
        raw_bytes = uploaded.getvalue()
        active_img_id = f"upload:{uploaded.name}:{len(raw_bytes)}"
    elif sample_pick != "None (use uploaded image)" and not practice_df.empty:
        cid = sample_pick.split(":")[0].strip()
        row = practice_df[practice_df["case_id"] == cid].iloc[0]
        img_path = REPO_ROOT / str(row["image_file"])
        if img_path.exists():
            raw_bytes = img_path.read_bytes()
            active_img_id = f"sample:{cid}"

    if raw_bytes is None:
        render_macrograph_stepper(False, False, False, False, bool(sim["ok"]))
        st.warning("Upload a JPG/PNG weld macrograph above (or select a practice macrograph) to begin Steps 2–6.")
    else:
        orig_img, img_err = load_weld_image(raw_bytes)
        if img_err is not None or orig_img is None:
            st.error(f"Invalid image file: {img_err}")
        else:
            if st.session_state["img_id"] != active_img_id:
                st.session_state["img_id"] = active_img_id
                st.session_state["cal_pts"] = []
                st.session_state["fz_pts"] = []
                st.session_state["haz_pts"] = []
                st.session_state["last_click_token"] = None

            orig_w, orig_h = orig_img.size

            # Pre-compute calibration/measurement state for live stepper progress
            cal_obj: Optional[ScaleCalibration] = None
            cal_err: Optional[str] = None
            if len(st.session_state["cal_pts"]) == 2:
                cal_obj, cal_err = calibrate_scale(
                    st.session_state["cal_pts"][0],
                    st.session_state["cal_pts"][1],
                    float(st.session_state["known_scale_mm"]),
                )

            fz_meas_mm: Optional[float] = None
            fz_err: Optional[str] = None
            if len(st.session_state["fz_pts"]) == 2:
                fz_meas_mm, fz_err = measure_distance_mm(
                    st.session_state["fz_pts"][0], st.session_state["fz_pts"][1], cal_obj
                )

            haz_raw_mm: Optional[float] = None
            haz_err: Optional[str] = None
            if len(st.session_state["haz_pts"]) == 2:
                haz_raw_mm, haz_err = measure_distance_mm(
                    st.session_state["haz_pts"][0], st.session_state["haz_pts"][1], cal_obj
                )

            render_macrograph_stepper(
                has_image=True,
                has_cal=cal_obj is not None,
                has_fz=fz_meas_mm is not None,
                has_haz=haz_raw_mm is not None,
                has_sim=bool(sim["ok"]),
            )
            st.caption(f"Loaded image: **{orig_w} × {orig_h} px** (original resolution preserved for metrology)")

            # Workflow controls in clean horizontal columns above the full-width click canvas
            st.markdown("### Steps 3–5: Click Mode, Scale Calibration & Reset Controls")
            ctrl_left, ctrl_right = st.columns([1.2, 1.0])
            with ctrl_left:
                click_mode = st.radio(
                    "Select active measurement step",
                    options=[
                        "Step 3: Scale Calibration (2 ruler clicks)",
                        "Step 4: Fusion Zone Width (2 clicks across FZ)",
                        "Step 5: HAZ Width (2 clicks across HAZ)",
                    ],
                )
                haz_convention = st.radio(
                    "HAZ measurement convention",
                    options=[
                        "Single-side HAZ (fusion boundary → outer HAZ edge)",
                        "Total outer HAZ span (left outer HAZ → right outer HAZ)",
                    ],
                    help=(
                        "Rosenthal & Adams predict single-sided HAZ width (fusion boundary to A1). "
                        "If you click across the full outer-to-outer HAZ span, select the second option "
                        "to automatically convert via (Total Span − FZ Width) / 2."
                    ),
                )
            with ctrl_right:
                known_scale_mm = st.number_input(
                    "Known distance between the 2 ruler clicks (mm)",
                    min_value=0.01,
                    max_value=500.0,
                    step=0.5,
                    format="%.2f",
                    key="known_scale_mm",
                )
                disp_width = st.slider(
                    "Display zoom width (px) — does not affect calibration",
                    min_value=360,
                    max_value=840,
                    value=640,
                    step=40,
                )
                b_row1_1, b_row1_2 = st.columns(2)
                if b_row1_1.button("Clear Scale", width="stretch"):
                    st.session_state["cal_pts"] = []
                    st.rerun()
                if b_row1_2.button("Clear FZ", width="stretch"):
                    st.session_state["fz_pts"] = []
                    st.rerun()
                b_row2_1, b_row2_2 = st.columns(2)
                if b_row2_1.button("Clear HAZ", width="stretch"):
                    st.session_state["haz_pts"] = []
                    st.rerun()
                if b_row2_2.button("Reset All Points", width="stretch"):
                    st.session_state["cal_pts"] = []
                    st.session_state["fz_pts"] = []
                    st.session_state["haz_pts"] = []
                    st.rerun()

            # Recompute calibration using latest known_scale_mm widget value
            cal_obj = None
            cal_err = None
            status_cols = st.columns(3)
            with status_cols[0]:
                if len(st.session_state["cal_pts"]) == 2:
                    cal_obj, cal_err = calibrate_scale(
                        st.session_state["cal_pts"][0],
                        st.session_state["cal_pts"][1],
                        float(known_scale_mm),
                    )
                    if cal_err:
                        st.warning(cal_err)
                    elif cal_obj:
                        st.success(
                            f"Scale: **{cal_obj.px_per_mm:.2f} px/mm** "
                            f"({cal_obj.pixel_distance:.1f} px = {cal_obj.known_mm:.2f} mm)"
                        )
                else:
                    st.info(f"Scale clicks: **{len(st.session_state['cal_pts'])} / 2** (click 2 ruler points)")

            fz_meas_mm = None
            with status_cols[1]:
                if len(st.session_state["fz_pts"]) == 2:
                    fz_meas_mm, fz_err = measure_distance_mm(
                        st.session_state["fz_pts"][0],
                        st.session_state["fz_pts"][1],
                        cal_obj,
                    )
                    if fz_err:
                        st.warning(fz_err)
                    elif fz_meas_mm is not None:
                        st.success(f"Measured FZ width: **{fz_meas_mm:.2f} mm**")
                else:
                    st.info(f"FZ clicks: **{len(st.session_state['fz_pts'])} / 2**")

            haz_raw_mm = None
            haz_meas_mm: Optional[float] = None
            with status_cols[2]:
                if len(st.session_state["haz_pts"]) == 2:
                    haz_raw_mm, haz_err = measure_distance_mm(
                        st.session_state["haz_pts"][0],
                        st.session_state["haz_pts"][1],
                        cal_obj,
                    )
                    if haz_err:
                        st.warning(haz_err)
                    elif haz_raw_mm is not None:
                        if haz_convention.startswith("Total outer"):
                            if fz_meas_mm is not None and haz_raw_mm > fz_meas_mm:
                                haz_meas_mm = (haz_raw_mm - fz_meas_mm) / 2.0
                                st.success(
                                    f"Outer HAZ: **{haz_raw_mm:.2f} mm** → Per-side = **{haz_meas_mm:.2f} mm**"
                                )
                            else:
                                st.warning("Measure FZ width first (and outer HAZ > FZ) to convert total span.")
                        else:
                            haz_meas_mm = haz_raw_mm
                            st.success(f"Measured HAZ width: **{haz_meas_mm:.2f} mm**")
                else:
                    st.info(f"HAZ clicks: **{len(st.session_state['haz_pts'])} / 2**")

            st.markdown("### Step 2: Click Directly on the Macrograph")
            annotated_img, disp_size = render_annotated_image(
                orig_img,
                display_width=int(disp_width),
                cal_points=st.session_state["cal_pts"],
                fz_points=st.session_state["fz_pts"],
                haz_points=st.session_state["haz_pts"],
                calibration=cal_obj,
                fz_mm=fz_meas_mm,
                haz_mm=haz_raw_mm,
            )
            mode_tag = "scale" if click_mode.startswith("Step 3") else ("fz" if click_mode.startswith("Step 4") else "haz")
            click_val = streamlit_image_coordinates(
                annotated_img,
                width=disp_size[0],
                height=disp_size[1],
                key=f"weld_img_coord_{active_img_id}_{disp_width}_{mode_tag}",
            )
            if click_val is not None:
                click_token = (
                    active_img_id,
                    mode_tag,
                    click_val["x"],
                    click_val["y"],
                    disp_width,
                    click_val.get("unix_time"),
                )
                if click_token != st.session_state["last_click_token"]:
                    st.session_state["last_click_token"] = click_token
                    orig_pt = display_to_original_coords(
                        (click_val["x"], click_val["y"]), disp_size, (orig_w, orig_h)
                    )
                    if mode_tag == "scale":
                        pts = list(st.session_state["cal_pts"])
                        st.session_state["cal_pts"] = [orig_pt] if len(pts) >= 2 else pts + [orig_pt]
                    elif mode_tag == "fz":
                        pts = list(st.session_state["fz_pts"])
                        st.session_state["fz_pts"] = [orig_pt] if len(pts) >= 2 else pts + [orig_pt]
                    else:
                        pts = list(st.session_state["haz_pts"])
                        st.session_state["haz_pts"] = [orig_pt] if len(pts) >= 2 else pts + [orig_pt]
                    st.rerun()

            st.caption(
                "Legend on image: **Cyan (S1–S2)** = Ruler Scale Calibration · "
                "**Red (F1–F2)** = Fusion Zone (FZ) · **Amber (H1–H2)** = Heat-Affected Zone (HAZ)."
            )

            # Step 6: Measured vs Predicted Comparison
            st.divider()
            st.markdown("### Step 6: Measured vs. Model-Predicted Width Comparison")
            if not sim["ok"]:
                st.warning("Enter valid welding parameters in the sidebar to compute predicted widths for comparison.")
            else:
                z = sim["zones"]
                comp = compare_measured_vs_predicted(
                    fz_measured_mm=fz_meas_mm,
                    fz_predicted_mm=z["fz_width_mm"],
                    haz_measured_mm=haz_meas_mm,
                    haz_predicted_mm=z["haz_width_mm"],
                )

                m1, m2, m3, m4 = st.columns(4)
                m1.metric(
                    "Measured FZ Width",
                    f"{comp['fz_measured_mm']:.2f} mm" if comp["fz_measured_mm"] is not None else "Pending clicks",
                    f"Predicted: {comp['fz_predicted_mm']:.2f} mm",
                )
                m2.metric(
                    "FZ % Difference",
                    f"{comp['fz_diff_percent']:+.1f}%" if comp["fz_diff_percent"] is not None else "—",
                    "Signed: (Meas − Pred) / Pred",
                )
                m3.metric(
                    "Measured HAZ Width (per side)",
                    f"{comp['haz_measured_mm']:.2f} mm" if comp["haz_measured_mm"] is not None else "Pending clicks",
                    f"Predicted: {comp['haz_predicted_mm']:.2f} mm",
                )
                m4.metric(
                    "HAZ % Difference",
                    f"{comp['haz_diff_percent']:+.1f}%" if comp["haz_diff_percent"] is not None else "—",
                    f"Model: {z['model']}",
                )

                comp_table = pd.DataFrame(
                    [
                        {
                            "Feature": "Fusion Zone (FZ) Width",
                            "Measured (mm)": round(comp["fz_measured_mm"], 2) if comp["fz_measured_mm"] is not None else np.nan,
                            "Predicted (mm)": round(comp["fz_predicted_mm"], 2),
                            "Absolute Difference (mm)": round(comp["fz_abs_err_mm"], 2) if comp["fz_abs_err_mm"] is not None else np.nan,
                            "Percentage Difference (%)": round(comp["fz_diff_percent"], 1) if comp["fz_diff_percent"] is not None else np.nan,
                        },
                        {
                            "Feature": "HAZ Width (per side)",
                            "Measured (mm)": round(comp["haz_measured_mm"], 2) if comp["haz_measured_mm"] is not None else np.nan,
                            "Predicted (mm)": round(comp["haz_predicted_mm"], 2),
                            "Absolute Difference (mm)": round(comp["haz_abs_err_mm"], 2) if comp["haz_abs_err_mm"] is not None else np.nan,
                            "Percentage Difference (%)": round(comp["haz_diff_percent"], 1) if comp["haz_diff_percent"] is not None else np.nan,
                        },
                    ]
                )
                st.dataframe(comp_table, width="stretch", hide_index=True)

# ===========================================================================
# TAB 6: t8/5 AND COOLING RATE CALCULATOR (OUTPUT 6)
# ===========================================================================
with tabs[5]:
    st.subheader("t8/5 Cooling Time & Cracking Risk Explorer (Output 6)")
    if not sim["ok"]:
        st.info("Fix sidebar input errors to evaluate t8/5 and cooling rate.")
    else:
        c_p1, c_p2 = st.columns([1.4, 1.0])
        with c_p1:
            live_preheat = st.slider(
                "Interactive Preheat Temperature Explorer, T0 (°C)",
                min_value=0,
                max_value=350,
                value=int(min(max(round(params.preheat_c), 0), 350)),
                step=5,
                help="Move slider to observe immediate effects of preheat on t8/5 and cooling rate.",
            )
        with c_p2:
            eval_temp = st.number_input(
                "Cooling-rate evaluation temperature, T (°C)",
                min_value=400.0,
                max_value=900.0,
                value=550.0,
                step=25.0,
                format="%.0f",
                help="550 °C is the typical ferrite/pearlite transformation nose in mild steel (Kou, Ch. 2).",
            )

        preheat_params = WeldingParams(
            process=params.process,
            voltage_v=params.voltage_v,
            current_a=params.current_a,
            speed_mm_s=params.speed_mm_s,
            thickness_mm=params.thickness_mm,
            preheat_c=float(live_preheat),
            model_choice=params.model_choice,
            efficiency_override=params.efficiency_override,
        )
        cool_live = compute_cooling_metrics(preheat_params, material, eval_temp_c=float(eval_temp))
        hi_live = sim["heat_input"]

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Selected t8/5", f"{cool_live['t85_selected_s']:.2f} s", f"Model: {cool_live['model_label']}")
        k2.metric(f"Cooling Rate |dT/dt| ({eval_temp:.0f} °C)", f"{cool_live['cooling_rate_selected_c_s']:.1f} °C/s", f"T0 = {live_preheat} °C")
        k3.metric("t8/5 (3D Thick Plate)", f"{cool_live['t85_3d_s']:.2f} s", f"|dT/dt|3D = {cool_live['cooling_rate_3d_c_s']:.1f} °C/s")
        k4.metric("t8/5 (2D Thin Plate)", f"{cool_live['t85_2d_s']:.2f} s", f"|dT/dt|2D = {cool_live['cooling_rate_2d_c_s']:.1f} °C/s")

        met = cool_live["metallurgy"]
        bg_map = {
            "HIGH": palette["risk_high_bg"],
            "MODERATE / ACCEPTABLE": palette["risk_mod_bg"],
            "ELEVATED": palette["risk_elev_bg"],
        }
        bg = bg_map.get(met["risk_level"], palette["bg_card_solid"])
        st.markdown(
            f"""
            <div class="risk-badge" style="background-color: {bg};">
              <strong>Metallurgical Cooling Assessment (Text + Status):</strong>
              <strong>{met['category']}</strong> &nbsp;|&nbsp; Risk Level: <strong>{met['risk_level']}</strong><br/>
              {met['microstructure_note']}<br/>
              <strong>Engineering Action:</strong> {met['action']}
            </div>
            """,
            unsafe_allow_html=True,
        )

        fig_preheat = plot_preheat_sensitivity(
            preheat_params, material, hi_live, str(cool_live["resolved_model"]), float(eval_temp), dark_mode=dark_mode
        )
        st.plotly_chart(fig_preheat, width="stretch", theme=None)

        st.caption(
            f"EN 1011-2 Transition thickness at $Q = {hi_live['h_net_kj_mm']:.3f}\\text{{ kJ/mm}}$, "
            f"$T_0 = {live_preheat}\\ ^\\circ\\text{{C}}$: **$d_{{\\text{{trans}}}} = {cool_live['d_trans_mm']:.2f}\\text{{ mm}}$** "
            f"(plate $d = {params.thickness_mm:.2f}\\text{{ mm}}$, Kou $\\tau = {cool_live['tau']:.3f}$)."
        )

        render_result_explainer(
            what="t8/5 is the exact number of seconds it takes the hot weld zone to cool from 800 °C down to 500 °C.",
            meaning=f"At T0 = {live_preheat} °C, t8/5 = {cool_live['t85_selected_s']:.2f} s ({met['category']}). Drag the preheat slider right to watch t8/5 climb and cooling rate drop.",
            why_it_matters="800 → 500 °C is when steel decides its final crystal structure. Rapid quenching (< 5 s) creates glass-hard martensite prone to delayed hydrogen cracking.",
            technical_note="Calculated via EN 1011-2 Annex D (3D thick-plate linear in $Q$; 2D thin-plate quadratic in $Q/d$). Centreline cooling rate magnitude $|dT/dt|$ follows Rosenthal's exact thick/thin asymptotes.",
            show_beginner=beginner_mode,
        )

# ===========================================================================
# TAB 7: WELDING PROCEDURE OPTIMIZER (OUTPUT 7)
# ===========================================================================
with tabs[6]:
    st.subheader("Welding Procedure Optimizer — Feasible Current–Speed Window (Output 7)")
    st.warning(
        "**Model-Based Advisory Only:** Recommended current–speed combinations are calculated from "
        "analytical Rosenthal and EN 1011-2 equations at fixed voltage, thickness, and preheat. "
        "They are **not** pre-qualified welding procedures (WPS/WPQR) and require experimental "
        "weld trials, macro-etching, and mechanical testing."
    )

    if not sim["ok"]:
        st.info("Fix sidebar input errors before running the procedure optimizer.")
    else:
        o1, o2, o3 = st.columns(3)
        target_t85 = o1.number_input("Target t8/5 (s)", min_value=1.0, max_value=120.0, value=10.0, step=1.0)
        t85_tol = o2.number_input("Allowed t8/5 tolerance (± s)", min_value=0.5, max_value=40.0, value=3.0, step=0.5)
        max_haz = o3.number_input("Maximum allowable HAZ width per side (mm)", min_value=0.3, max_value=30.0, value=4.0, step=0.2)

        r1, r2, r3, r4 = st.columns(4)
        i_min = r1.number_input("Min Current I_min (A)", min_value=20.0, max_value=800.0, value=60.0, step=10.0)
        i_max = r2.number_input("Max Current I_max (A)", min_value=30.0, max_value=1000.0, value=260.0, step=10.0)
        v_min = r3.number_input("Min Travel Speed v_min (mm/s)", min_value=0.5, max_value=30.0, value=1.0, step=0.2)
        v_max = r4.number_input("Max Travel Speed v_max (mm/s)", min_value=1.0, max_value=40.0, value=8.0, step=0.5)

        opt_res = run_procedure_optimizer(
            base_params=params,
            target_t85_s=float(target_t85),
            t85_tolerance_s=float(t85_tol),
            max_haz_mm=float(max_haz),
            current_min_a=float(i_min),
            current_max_a=float(i_max),
            speed_min_mm_s=float(v_min),
            speed_max_mm_s=float(v_max),
            material=material,
            n_current=24,
            n_speed=24,
            top_n=12,
        )

        if not opt_res["ok"]:
            for e in opt_res["validation"].errors:
                st.error(e)
        else:
            st.plotly_chart(
                plot_optimizer_window(opt_res, float(target_t85), float(t85_tol), float(max_haz), dark_mode=dark_mode),
                width="stretch",
                theme=None,
            )

            n_feas = opt_res["n_feasible"]
            n_tot = opt_res["n_total"]
            if n_feas == 0:
                st.warning(
                    f"No parameter combinations out of {n_tot} satisfied BOTH "
                    f"t8/5 = {target_t85:.1f} ± {t85_tol:.1f} s AND HAZ ≤ {max_haz:.2f} mm. "
                    "Try adjusting preheat temperature, widening the current/speed range, or relaxing the HAZ/t8/5 limits."
                )
            else:
                best = opt_res["best"]
                st.success(
                    f"Found **{n_feas} feasible combinations** out of {n_tot} grid points. "
                    f"**Best match:** Current = **{best['current_a']:.1f} A**, "
                    f"Travel Speed = **{best['speed_mm_s']:.2f} mm/s** → "
                    f"$H_{{\\text{{net}}}} = {best['net_heat_input_kj_mm']:.3f}\\text{{ kJ/mm}}$, "
                    f"HAZ = **{best['haz_width_mm']:.2f} mm**, $t_{{8/5}}$ = **{best['t85_s']:.2f} s** ({best['model']} model)."
                )
                rec_df: pd.DataFrame = opt_res["recommended_df"]
                st.dataframe(rec_df, width="stretch", hide_index=True)

                csv_bytes = rec_df.to_csv(index=False).encode("utf-8")
                st.download_button(
                    label="Download Recommended Procedure Summary (CSV)",
                    data=csv_bytes,
                    file_name=f"weld_procedure_recommendations_{params.process}.csv",
                    mime="text/csv",
                )

            render_result_explainer(
                what="A map of every tested (Current, Travel Speed) pair showing which combinations satisfy BOTH your target cooling window and maximum HAZ limit.",
                meaning="Green shaded points pass both engineering constraints simultaneously; the gold star marks the closest hit to your target t8/5 with minimal HAZ width.",
                why_it_matters="Instead of trial-and-error welding on expensive plates, engineers narrow down a safe starting parameter envelope before cutting real qualification coupons.",
                show_beginner=beginner_mode,
            )

# ===========================================================================
# TAB 8: REAL WELDS (PRACTICE CASES) & MANDATORY SELF-CHECKS
# ===========================================================================
with tabs[7]:
    st.subheader("Published Open-Access Practice Cases & Automated Self-Checks")
    st.markdown("#### A. Published Open-Access Experimental Practice Cases")
    clean_res = load_clean_results()
    if not practice_df.empty:
        st.dataframe(practice_df, width="stretch", hide_index=True)
    if not clean_res.empty:
        st.markdown("#### B. Measured vs. Rosenthal-Predicted Comparison (`data/clean/results.csv`)")
        st.dataframe(clean_res, width="stretch", hide_index=True)
        st.plotly_chart(plot_practice_case_comparison(clean_res, dark_mode=dark_mode), width="stretch", theme=None)
    else:
        st.info("Run `notebooks/analysis.ipynb` to populate `data/clean/results.csv`.")

    st.divider()
    st.markdown("#### C. Live Execution of the Three Mandatory Self-Checks (MME-429(L) Manual)")
    p1_a = WeldingParams("GTAW", 12.0, 120.0, 2.0, 6.0, 25.0, "THICK")
    p1_b = WeldingParams("GTAW", 12.0, 240.0, 2.0, 6.0, 25.0, "THICK")
    z1_a, z1_b = predict_weld_zones(p1_a), predict_weld_zones(p1_b)
    p1_2d_a = WeldingParams("GTAW", 12.0, 120.0, 2.0, 6.0, 25.0, "THIN")
    p1_2d_b = WeldingParams("GTAW", 12.0, 240.0, 2.0, 6.0, 25.0, "THIN")
    z1_2d_a, z1_2d_b = predict_weld_zones(p1_2d_a), predict_weld_zones(p1_2d_b)
    t1_pass = (z1_b["haz_width_mm"] > z1_a["haz_width_mm"]) and (z1_2d_b["haz_width_mm"] > z1_2d_a["haz_width_mm"])

    c2_low_3d = compute_cooling_metrics(WeldingParams("SMAW", 24.0, 140.0, 3.0, 10.0, 25.0, "THICK"))
    c2_hi_3d = compute_cooling_metrics(WeldingParams("SMAW", 24.0, 140.0, 3.0, 10.0, 150.0, "THICK"))
    c2_low_2d = compute_cooling_metrics(WeldingParams("SMAW", 24.0, 140.0, 3.0, 10.0, 25.0, "THIN"))
    c2_hi_2d = compute_cooling_metrics(WeldingParams("SMAW", 24.0, 140.0, 3.0, 10.0, 150.0, "THIN"))
    t2_pass = (c2_hi_3d["t85_selected_s"] > c2_low_3d["t85_selected_s"]) and (
        c2_hi_2d["t85_selected_s"] > c2_low_2d["t85_selected_s"]
    )

    g3_3d = compute_temperature_grid(WeldingParams("GTAW", 12.0, 120.0, 2.0, 6.0, 25.0, "THICK"), nx=80, ny=81)
    g3_2d = compute_temperature_grid(WeldingParams("GTAW", 12.0, 120.0, 2.0, 6.0, 25.0, "THIN"), nx=80, ny=81)
    asym_3d = float(np.max(np.abs(g3_3d["T_raw_c"] - g3_3d["T_raw_c"][::-1, :])))
    asym_2d = float(np.max(np.abs(g3_2d["T_raw_c"] - g3_2d["T_raw_c"][::-1, :])))
    t3_pass = (asym_3d < 1e-10) and (asym_2d < 1e-10)

    checks_df = pd.DataFrame(
        [
            {
                "Self-Check": "TEST 1: Doubling Current Increases HAZ Width",
                "Observed Numerical Evidence": (
                    f"3D: {z1_a['haz_width_mm']:.2f} → {z1_b['haz_width_mm']:.2f} mm | "
                    f"2D: {z1_2d_a['haz_width_mm']:.2f} → {z1_2d_b['haz_width_mm']:.2f} mm"
                ),
                "Status": "PASS" if t1_pass else "FAIL",
            },
            {
                "Self-Check": "TEST 2: Increasing Preheat (25 → 150 °C) Increases t8/5",
                "Observed Numerical Evidence": (
                    f"3D: {c2_low_3d['t85_selected_s']:.2f} → {c2_hi_3d['t85_selected_s']:.2f} s | "
                    f"2D: {c2_low_2d['t85_selected_s']:.2f} → {c2_hi_2d['t85_selected_s']:.2f} s"
                ),
                "Status": "PASS" if t2_pass else "FAIL",
            },
            {
                "Self-Check": "TEST 3: Isotherms Symmetric About Weld Centreline (y = 0)",
                "Observed Numerical Evidence": f"Max |T(ξ,y) − T(ξ,−y)|: 3D = {asym_3d:.2e} °C, 2D = {asym_2d:.2e} °C",
                "Status": "PASS" if t3_pass else "FAIL",
            },
        ]
    )
    st.dataframe(checks_df, width="stretch", hide_index=True)

# ===========================================================================
# TAB 9: SCIENCE, GLOSSARY, LIMITATIONS & REFERENCES
# ===========================================================================
with tabs[8]:
    st.subheader("Governing Equations, Plain-English Glossary, Limitations & References")

    with st.expander("Beginner Glossary — Key Welding Terms Explained Simply", expanded=beginner_mode):
        st.markdown(
            """
            - **Arc Efficiency ($\\eta$):** What percentage of electrical energy from the welder actually enters the metal plate (vs. heating the air).
            - **Fusion Zone (FZ):** The central pool of steel that completely melted ($\\ge 1510\\ ^\\circ\\text{C}$) and froze back together.
            - **Heat-Affected Zone (HAZ):** Solid steel next to the weld that never melted, yet got hot enough ($\\ge 727\\ ^\\circ\\text{C}$) to alter its internal crystal grains.
            - **Cooling Time $t_{8/5}$:** Seconds required for the hot steel to cool from 800 °C to 500 °C — the crucial window that sets hardness and cracking resistance.
            - **Preheat ($T_0$):** Warming the steel plate before welding to slow down cooling and reduce brittle martensite formation.
            """
        )

    st.markdown("#### 1. Governing Equations Implemented (MME-429(L) Manual)")
    st.latex(r"H_{\text{net}} = \frac{\eta\,V\,I}{v}\quad [\text{J/mm}], \qquad Q = \frac{H_{\text{net}}}{1000}\quad [\text{kJ/mm}]")
    st.latex(r"\text{Rosenthal Thick Plate (3D):}\quad T - T_0 = \frac{q}{2\pi k R}\exp\!\left[-\frac{v(R+\xi)}{2\alpha}\right]")
    st.latex(r"\text{Rosenthal Thin Plate (2D):}\quad T - T_0 = \frac{q}{2\pi k g}\exp\!\left(-\frac{v\xi}{2\alpha}\right)K_0\!\left(\frac{vr}{2\alpha}\right)")
    st.latex(r"\text{Adams Peak Temperature (Thin Plate):}\quad \frac{1}{T_p - T_0} = \frac{4.13\,\rho C\,g\,Y}{H_{\text{net}}} + \frac{1}{T_m - T_0}")
    st.latex(r"\text{Centreline Cooling Rate:}\quad \left|\frac{dT}{dt}\right|_{\text{3D}} = \frac{2\pi k (T-T_0)^2}{H_{\text{net}}}, \qquad \left|\frac{dT}{dt}\right|_{\text{2D}} = 2\pi k \rho C \left(\frac{g}{H_{\text{net}}}\right)^2 (T-T_0)^3")
    st.latex(r"\text{EN 1011-2 Annex D } t_{8/5}\text{ (3D):}\quad t_{8/5} = (6700 - 5T_0)\,Q\left(\frac{1}{500-T_0} - \frac{1}{800-T_0}\right)")
    st.latex(r"\text{EN 1011-2 Annex D } t_{8/5}\text{ (2D):}\quad t_{8/5} = (4300 - 4.3T_0)\times 10^5\,\frac{Q^2}{d^2}\left[\left(\frac{1}{500-T_0}\right)^2 - \left(\frac{1}{800-T_0}\right)^2\right]")

    st.markdown(
        """
        #### 2. Key Physical Limitations
        1. **Point/Line Heat Source Singularity:** Predicts $T \\to \\infty$ as $R \\to 0$ (clamped numerically at $\\epsilon = 0.1\\text{ mm}$), making temperatures inside and near the molten pool inaccurate compared to distributed Gaussian / Goldak double-ellipsoidal FEA sources.
        2. **Constant Thermophysical Properties:** Thermal conductivity $k$ and volumetric heat capacity $\\rho C$ vary significantly with temperature in steel (including the Curie transition around 768 °C), which Rosenthal neglects.
        3. **No Latent Heat or Fluid Flow:** Latent heat of fusion, solid-state transformation enthalpies, and Marangoni weld-pool convection are neglected.
        4. **Adiabatic Plate Surfaces:** Radiative and convective heat losses and fixture clamping heat sinks are ignored, which can cause 2D Rosenthal to overpredict HAZ widths on thin sheets.
        5. **Single-Pass Quasi-Steady State:** Valid away from weld start/stop transients for single-pass welds; multi-pass thermal tempering is not modeled.

        #### 3. References
        1. D. Rosenthal, *"The theory of moving sources of heat and its application to metal treatments,"* Trans. ASME, 68, 849–866, 1946.
        2. S. Kou, *Welding Metallurgy*, 2nd ed., John Wiley & Sons, 2003, Ch. 2 (default steel thermophysical properties and heat flow).
        3. K. E. Easterling, *Introduction to the Physical Metallurgy of Welding*, 2nd ed., Butterworth-Heinemann, 1992.
        4. C. M. Adams, *"Cooling rates and peak temperatures in fusion welding,"* Welding Journal, 37(5), 210s–215s, 1958.
        5. EN 1011-2, *Welding — Recommendations for welding of metallic materials — Part 2: Arc welding of ferritic steels*, Annex D.
        6. Open-access practice case sources: `doi:10.3390/ma17092051` (CC-BY 4.0), `doi:10.1038/s41598-025-90998-x` (CC-BY 4.0), `doi:10.1016/j.heliyon.2023.e19708` (CC-BY 4.0).
        """
    )

# ---------------------------------------------------------------------------
# Persistent Footer (A7 requirement: sources cited in the app footer)
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div class="footer-note">
      <strong>Sources &amp; Attribution:</strong> Equations from Rosenthal (1946), Adams (1958), Kou (<em>Welding Metallurgy</em>, 2nd ed., 2003),
      Easterling (1992), and EN 1011-2 Annex D. Default steel properties from Kou (2003). Open-access practice macrographs cited via DOIs
      <code>10.3390/ma17092051</code>, <code>10.1038/s41598-025-90998-x</code>, and <code>10.1016/j.heliyon.2023.e19708</code> (CC-BY 4.0).
      &nbsp;|&nbsp; MME-429(L) Materials Engineering Lab-VI, Group 3.
    </div>
    """,
    unsafe_allow_html=True,
)
