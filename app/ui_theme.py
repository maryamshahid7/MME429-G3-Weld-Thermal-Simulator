"""Futuristic Scientific Laboratory UI Design System & Presentation Helpers.

Pure presentation layer — performs ZERO engineering calculations and NEVER
modifies model inputs, validation rules, or outputs.
Supports Dark Lab (default aerospace theme) and Light Lab (scientific daylight),
prefers-reduced-motion accessibility, responsive breakpoints, conceptual SVG
schematics, and dual-layer Beginner/Technical explainers.
"""

from __future__ import annotations

import html
import math
from typing import Dict, List, Optional, Tuple

import streamlit as st


def get_theme_palette(dark_mode: bool = True) -> Dict[str, str]:
    """Return cohesive design tokens for Dark Lab or Light Lab mode."""
    if dark_mode:
        return {
            "bg_app": "#070B14",
            "bg_radial": "radial-gradient(circle at 12% 8%, rgba(56,189,248,0.12), transparent 36%), radial-gradient(circle at 88% 12%, rgba(249,115,22,0.08), transparent 32%), #070B14",
            "bg_sidebar": "#0B1222",
            "bg_card": "rgba(15, 23, 42, 0.78)",
            "bg_card_solid": "#0F172A",
            "bg_card_hover": "rgba(22, 34, 58, 0.92)",
            "border": "rgba(56, 189, 248, 0.20)",
            "border_strong": "rgba(56, 189, 248, 0.45)",
            "text_primary": "#F1F5F9",
            "text_secondary": "#CBD5E1",
            "text_muted": "#94A3B8",
            "accent_cyan": "#38BDF8",
            "accent_blue": "#3B82F6",
            "accent_amber": "#F97316",
            "accent_green": "#22C55E",
            "accent_red": "#EF4444",
            "limit_bg": "rgba(245, 158, 11, 0.11)",
            "limit_border": "#F59E0B",
            "limit_text": "#FDE68A",
            "plot_font": "#E2E8F0",
            "plot_grid": "rgba(148, 163, 184, 0.16)",
            "plot_bg": "rgba(15, 23, 42, 0.55)",
            "risk_high_bg": "rgba(239, 68, 68, 0.14)",
            "risk_mod_bg": "rgba(34, 197, 94, 0.14)",
            "risk_elev_bg": "rgba(245, 158, 11, 0.14)",
        }
    return {
        "bg_app": "#F4F7FB",
        "bg_radial": "radial-gradient(circle at 12% 6%, rgba(14,165,233,0.10), transparent 38%), radial-gradient(circle at 88% 10%, rgba(234,88,12,0.06), transparent 32%), #F4F7FB",
        "bg_sidebar": "#FFFFFF",
        "bg_card": "rgba(255, 255, 255, 0.94)",
        "bg_card_solid": "#FFFFFF",
        "bg_card_hover": "#FFFFFF",
        "border": "rgba(15, 23, 42, 0.12)",
        "border_strong": "rgba(2, 132, 199, 0.42)",
        "text_primary": "#0F172A",
        "text_secondary": "#334155",
        "text_muted": "#64748B",
        "accent_cyan": "#0284C7",
        "accent_blue": "#1D4ED8",
        "accent_amber": "#EA580C",
        "accent_green": "#15803D",
        "accent_red": "#DC2626",
        "limit_bg": "#FFFBEB",
        "limit_border": "#D97706",
        "limit_text": "#78350F",
        "plot_font": "#0F172A",
        "plot_grid": "rgba(15, 23, 42, 0.10)",
        "plot_bg": "#FFFFFF",
        "risk_high_bg": "#FEF2F2",
        "risk_mod_bg": "#F0FDF4",
        "risk_elev_bg": "#FFFBEB",
    }


def inject_lab_theme(dark_mode: bool = True) -> Dict[str, str]:
    """Inject the cohesive futuristic laboratory CSS design system into Streamlit."""
    p = get_theme_palette(dark_mode)
    input_bg = "#111B30" if dark_mode else "#FFFFFF"
    tab_bg = "rgba(15, 23, 42, 0.65)" if dark_mode else "#E2E8F0"
    tab_active_bg = "linear-gradient(135deg, #0284C7 0%, #2563EB 100%)"
    onboard_bg = (
        "linear-gradient(135deg, rgba(14,165,233,0.14), rgba(15,23,42,0.72))"
        if dark_mode
        else "linear-gradient(135deg, #EFF6FF 0%, #F0F9FF 100%)"
    )
    delta_bg = "rgba(56, 189, 248, 0.14)" if dark_mode else "#E0F2FE"
    delta_txt = "#E2E8F0" if dark_mode else "#0C4A6E"
    select_bg = "#111B30" if dark_mode else "#FFFFFF"
    select_border = "rgba(56, 189, 248, 0.28)" if dark_mode else "#CBD5E1"
    light_alert_css = (
        ""
        if dark_mode
        else """
        /* High-contrast Streamlit alert boxes & expanders in Light Lab */
        div[data-testid="stAlert"], div[data-testid="stAlert"] > div {
            background-color: #EFF6FF !important;
            border: 1px solid #93C5FD !important;
            color: #0F172A !important;
        }
        div[data-testid="stAlert"] p, div[data-testid="stAlert"] li,
        div[data-testid="stAlert"] span, div[data-testid="stAlert"] strong {
            color: #0F172A !important;
        }
        details[data-testid="stExpander"], div[data-testid="stExpander"] {
            background-color: #FFFFFF !important;
            border-color: rgba(15, 23, 42, 0.14) !important;
        }
        div[data-testid="stExpander"] summary, div[data-testid="stExpander"] summary * {
            color: #0F172A !important;
        }
        """
    )

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');

        :root {{
            --lab-bg: {p['bg_app']};
            --lab-card: {p['bg_card']};
            --lab-border: {p['border']};
            --lab-border-strong: {p['border_strong']};
            --lab-text: {p['text_primary']};
            --lab-sub: {p['text_secondary']};
            --lab-muted: {p['text_muted']};
            --lab-cyan: {p['accent_cyan']};
            --lab-amber: {p['accent_amber']};
            --lab-green: {p['accent_green']};
            --lab-red: {p['accent_red']};
        }}

        /* App canvas & typography */
        .stApp {{
            background: {p['bg_radial']} !important;
            color: var(--lab-text) !important;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
        }}
        .stApp h1, .stApp h2, .stApp h3, .stApp h4 {{
            font-family: 'Space Grotesk', 'Inter', sans-serif !important;
            color: var(--lab-text) !important;
            letter-spacing: -0.015em;
        }}
        .stApp p, .stApp li, .stApp label, .stApp span {{
            color: var(--lab-sub);
        }}
        .stApp strong {{
            color: var(--lab-text);
        }}
        .stApp code {{
            font-family: 'JetBrains Mono', monospace !important;
            color: var(--lab-cyan) !important;
            background: rgba(56, 189, 248, 0.10) !important;
            padding: 0.12rem 0.35rem;
            border-radius: 0.25rem;
        }}

        /* Main container top spacing so Streamlit header never overlaps hero on mobile/tablet */
        .block-container {{
            padding-top: 2.8rem !important;
            padding-bottom: 2.5rem !important;
        }}
        @media (max-width: 960px) {{
            .block-container {{
                padding-top: 3.9rem !important;
            }}
        }}

        /* Sidebar futuristic control console */
        section[data-testid="stSidebar"] {{
            background: {p['bg_sidebar']} !important;
            border-right: 1px solid var(--lab-border) !important;
        }}
        section[data-testid="stSidebar"] .stMarkdown h1,
        section[data-testid="stSidebar"] .stMarkdown h2,
        section[data-testid="stSidebar"] .stMarkdown h3 {{
            color: var(--lab-text) !important;
        }}
        section[data-testid="stSidebar"] input,
        section[data-testid="stSidebar"] select,
        section[data-testid="stSidebar"] [data-baseweb="select"] > div {{
            background-color: {select_bg} !important;
            color: var(--lab-text) !important;
            border-color: {select_border} !important;
        }}
        section[data-testid="stSidebar"] [data-baseweb="select"] > div > div,
        section[data-testid="stSidebar"] [data-baseweb="select"] > div > div *,
        section[data-testid="stSidebar"] [data-baseweb="select"] [aria-hidden="true"] {{
            background: transparent !important;
            background-color: transparent !important;
        }}
        section[data-testid="stSidebar"] [data-baseweb="select"] svg {{
            fill: var(--lab-text) !important;
            color: var(--lab-text) !important;
            background: transparent !important;
        }}
        {light_alert_css}

        /* Header bar cleanup */
        header[data-testid="stHeader"] {{
            background: transparent !important;
        }}

        /* Pill-style Aerospace Tabs */
        .stTabs [data-baseweb="tab-list"] {{
            gap: 0.38rem;
            background: {tab_bg};
            padding: 0.35rem;
            border-radius: 0.75rem;
            border: 1px solid var(--lab-border);
            flex-wrap: wrap;
        }}
        .stTabs [data-baseweb="tab"] {{
            border-radius: 0.52rem !important;
            padding: 0.45rem 0.85rem !important;
            font-family: 'Space Grotesk', 'Inter', sans-serif !important;
            font-size: 0.84rem !important;
            font-weight: 600 !important;
            color: var(--lab-sub) !important;
            background: transparent !important;
            border: 1px solid transparent !important;
            transition: all 0.18s ease !important;
        }}
        .stTabs [data-baseweb="tab"]:hover {{
            border-color: var(--lab-border-strong) !important;
            color: var(--lab-text) !important;
            background: rgba(56, 189, 248, 0.08) !important;
        }}
        .stTabs [aria-selected="true"] {{
            background: {tab_active_bg} !important;
            color: #FFFFFF !important;
            border-color: rgba(255,255,255,0.22) !important;
            box-shadow: 0 4px 14px rgba(2, 132, 199, 0.32) !important;
        }}
        .stTabs [aria-selected="true"] p, .stTabs [aria-selected="true"] span {{
            color: #FFFFFF !important;
        }}
        .stTabs [data-baseweb="tab-highlight"] {{
            display: none !important;
        }}

        /* Elevated Glassmorphic Metric Cards (native st.metric) */
        div[data-testid="stMetric"] {{
            background: var(--lab-card);
            backdrop-filter: blur(10px);
            border: 1px solid var(--lab-border);
            border-top: 2px solid var(--lab-cyan);
            border-radius: 0.75rem;
            padding: 0.85rem 1.0rem;
            box-shadow: 0 6px 20px rgba(2, 6, 23, 0.14);
            transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
        }}
        div[data-testid="stMetric"]:hover {{
            transform: translateY(-2px);
            border-color: var(--lab-border-strong);
            box-shadow: 0 10px 28px rgba(56, 189, 248, 0.14);
        }}
        [data-testid="stMetricLabel"],
        [data-testid="stMetricLabel"] > div,
        [data-testid="stMetricLabel"] [data-testid="stMarkdownContainer"],
        [data-testid="stMetricLabel"] p {{
            font-size: 0.73rem !important;
            font-weight: 600 !important;
            text-transform: uppercase;
            letter-spacing: 0.02em;
            color: var(--lab-muted) !important;
            white-space: normal !important;
            overflow: visible !important;
            text-overflow: clip !important;
            line-height: 1.25 !important;
            width: 100% !important;
        }}
        div[data-testid="stMetricValue"] {{
            font-family: 'JetBrains Mono', monospace !important;
            font-size: 1.38rem !important;
            font-weight: 700 !important;
            color: var(--lab-text) !important;
        }}
        div[data-testid="stMetricDelta"] {{
            font-family: 'Inter', sans-serif !important;
            font-size: 0.76rem !important;
            background: {delta_bg} !important;
            color: {delta_txt} !important;
            padding: 0.14rem 0.48rem !important;
            border-radius: 999px !important;
            display: inline-flex !important;
            width: fit-content !important;
        }}
        div[data-testid="stMetricDelta"] svg {{
            display: none !important;
        }}
        div[data-testid="stMetricDelta"] > div {{
            color: {delta_txt} !important;
        }}

        /* Buttons with crisp tactile hover */
        .stButton > button, .stDownloadButton > button {{
            border-radius: 0.55rem !important;
            border: 1px solid var(--lab-border-strong) !important;
            background: linear-gradient(135deg, rgba(14,165,233,0.16), rgba(37,99,235,0.16)) !important;
            color: var(--lab-text) !important;
            font-weight: 600 !important;
            transition: all 0.18s ease !important;
        }}
        .stButton > button:hover, .stDownloadButton > button:hover {{
            transform: translateY(-1px);
            border-color: var(--lab-cyan) !important;
            box-shadow: 0 4px 16px rgba(56, 189, 248, 0.28) !important;
        }}
        .stButton > button:focus-visible, .stDownloadButton > button:focus-visible {{
            outline: 2px solid var(--lab-cyan) !important;
            outline-offset: 2px !important;
        }}

        /* Hero Command Banner */
        .lab-hero {{
            background: linear-gradient(135deg, #091326 0%, #102446 55%, #162E52 100%);
            border: 1px solid rgba(56, 189, 248, 0.34);
            border-radius: 1rem;
            padding: 1.35rem 1.6rem;
            margin-bottom: 0.9rem;
            box-shadow: 0 14px 36px rgba(2, 6, 23, 0.30);
            position: relative;
            overflow: hidden;
        }}
        .lab-hero::after {{
            content: "";
            position: absolute;
            top: -40%;
            right: -8%;
            width: 260px;
            height: 260px;
            background: radial-gradient(circle, rgba(249,115,22,0.18) 0%, rgba(56,189,248,0.08) 45%, transparent 72%);
            pointer-events: none;
        }}
        .lab-eyebrow {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.74rem;
            letter-spacing: 0.11em;
            text-transform: uppercase;
            color: #38BDF8 !important;
            margin-bottom: 0.3rem;
        }}
        .lab-hero-title {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 1.72rem;
            font-weight: 700;
            color: #F8FAFC !important;
            margin: 0 0 0.35rem 0;
            line-height: 1.2;
        }}
        .lab-hero-sub {{
            font-size: 0.92rem;
            color: #CBD5E1 !important;
            margin: 0 0 0.9rem 0;
            max-width: 820px;
        }}
        .lab-telemetry-row {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.55rem;
        }}
        .lab-pill {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.77rem;
            padding: 0.30rem 0.68rem;
            border-radius: 999px;
            background: rgba(15, 23, 42, 0.72);
            border: 1px solid rgba(56, 189, 248, 0.35);
            color: #E2E8F0 !important;
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
        }}
        .lab-pill-accent {{
            border-color: rgba(249, 115, 22, 0.55);
            color: #FED7AA !important;
        }}
        .lab-pill-ok {{
            border-color: rgba(34, 197, 94, 0.55);
            color: #BBF7D0 !important;
        }}
        .lab-pill-warn {{
            border-color: rgba(239, 68, 68, 0.60);
            color: #FECACA !important;
        }}

        /* Always-visible Engineering Limitations notice */
        .limitations-box {{
            background: {p['limit_bg']};
            border: 1px solid {p['limit_border']};
            border-left: 5px solid {p['limit_border']};
            padding: 0.72rem 1rem;
            border-radius: 0.55rem;
            color: {p['limit_text']} !important;
            font-size: 0.86rem;
            margin-bottom: 0.9rem;
            line-height: 1.48;
        }}
        .limitations-box strong, .limitations-box em {{
            color: {p['limit_text']} !important;
        }}

        /* Guided Workflow Stepper */
        .lab-stepper {{
            display: grid;
            grid-template-columns: repeat(6, minmax(0, 1fr));
            gap: 0.45rem;
            margin: 0.6rem 0 1.0rem 0;
        }}
        .lab-step-item {{
            background: var(--lab-card);
            border: 1px solid var(--lab-border);
            border-radius: 0.55rem;
            padding: 0.50rem 0.60rem;
            font-size: 0.76rem;
            transition: border-color 0.2s ease;
        }}
        .lab-step-item.active {{
            border-color: var(--lab-cyan);
            box-shadow: 0 0 0 1px rgba(56,189,248,0.28);
        }}
        .lab-step-item.done {{
            border-color: rgba(34, 197, 94, 0.45);
        }}
        .lab-step-num {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.69rem;
            color: var(--lab-cyan) !important;
            font-weight: 700;
            text-transform: uppercase;
        }}
        .lab-step-title {{
            font-weight: 600;
            color: var(--lab-text) !important;
            margin-top: 0.1rem;
        }}

        /* Result Explainer 3-Question Cards */
        .lab-explain-grid {{
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.7rem;
            margin: 0.65rem 0 0.95rem 0;
        }}
        .lab-explain-card {{
            background: var(--lab-card);
            border: 1px solid var(--lab-border);
            border-radius: 0.7rem;
            padding: 0.85rem 1.0rem;
            transition: transform 0.18s ease, border-color 0.18s ease;
        }}
        .lab-explain-card:hover {{
            transform: translateY(-2px);
            border-color: var(--lab-border-strong);
        }}
        .lab-explain-q {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 0.80rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: var(--lab-cyan) !important;
            margin-bottom: 0.35rem;
        }}
        .lab-explain-a {{
            font-size: 0.86rem;
            color: var(--lab-sub) !important;
            line-height: 1.48;
        }}

        /* Risk Badge Panel */
        .risk-badge {{
            padding: 0.9rem 1.1rem;
            border-radius: 0.7rem;
            border: 1px solid var(--lab-border-strong);
            margin: 0.6rem 0 0.9rem 0;
            color: var(--lab-text) !important;
            line-height: 1.5;
        }}
        .risk-badge strong {{
            color: var(--lab-text) !important;
        }}

        /* Schematic container */
        .lab-schematic-box {{
            background: var(--lab-card);
            border: 1px solid var(--lab-border);
            border-radius: 0.85rem;
            padding: 0.95rem 1.1rem;
            margin: 0.7rem 0 1.0rem 0;
        }}
        .lab-schematic-hdr {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 0.4rem;
            margin-bottom: 0.5rem;
        }}
        .lab-schematic-tag {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.70rem;
            padding: 0.18rem 0.55rem;
            border-radius: 999px;
            background: rgba(249, 115, 22, 0.15);
            border: 1px solid rgba(249, 115, 22, 0.45);
            color: var(--lab-amber) !important;
        }}

        /* Onboarding Journey Card */
        .lab-onboard {{
            background: {onboard_bg};
            border: 1px solid var(--lab-border-strong);
            border-radius: 0.85rem;
            padding: 1.0rem 1.2rem;
            margin-bottom: 0.9rem;
            color: var(--lab-text) !important;
        }}

        /* Footer */
        .footer-note {{
            border-top: 1px solid var(--lab-border);
            margin-top: 2rem;
            padding-top: 0.9rem;
            font-size: 0.82rem;
            color: var(--lab-muted) !important;
        }}

        /* Pulse dot for active telemetry */
        .lab-dot {{
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #22C55E;
            display: inline-block;
            box-shadow: 0 0 8px #22C55E;
            animation: labPulse 2.2s ease-in-out infinite;
        }}
        @keyframes labPulse {{
            0%, 100% {{ opacity: 1; transform: scale(1); }}
            50% {{ opacity: 0.45; transform: scale(0.85); }}
        }}

        /* Tablet & Mobile Responsive Adaptations */
        @media (max-width: 960px) {{
            .lab-stepper {{
                grid-template-columns: repeat(3, minmax(0, 1fr));
            }}
            .lab-explain-grid {{
                grid-template-columns: 1fr;
            }}
            .lab-hero-title {{
                font-size: 1.38rem;
            }}
        }}
        @media (max-width: 600px) {{
            .lab-stepper {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }}
            div[data-testid="stMetricValue"] {{
                font-size: 1.2rem !important;
            }}
        }}

        /* Accessibility: respect reduced-motion preference */
        @media (prefers-reduced-motion: reduce) {{
            *, *::before, *::after {{
                animation: none !important;
                transition: none !important;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    return p


def render_hero_banner(
    sim: Dict[str, object],
    process: str,
    efficiency: float,
) -> None:
    """Render futuristic aerospace laboratory command banner with live status pills."""
    if sim.get("ok"):
        hi = sim["heat_input"]
        sel = sim["model_selection"]
        cool = sim["cooling"]
        risk = str(cool["metallurgy"]["risk_level"])
        t85_val = cool["t85_selected_s"]
        t85_txt = f"{t85_val:.2f} s" if math.isfinite(t85_val) else "N/A"
        risk_cls = "lab-pill-warn" if risk == "HIGH" else ("lab-pill-ok" if "MODERATE" in risk else "lab-pill-accent")
        pills = (
            f'<span class="lab-pill"><span class="lab-dot"></span> ENGINE LIVE</span>'
            f'<span class="lab-pill">PROCESS: {html.escape(process)} (η = {efficiency:.2f})</span>'
            f'<span class="lab-pill lab-pill-accent">Hnet = {hi["h_net_kj_mm"]:.3f} kJ/mm</span>'
            f'<span class="lab-pill">MODEL: {html.escape(str(sel["label"]))}</span>'
            f'<span class="lab-pill {risk_cls}">t8/5 = {t85_txt} · RISK: {html.escape(risk)}</span>'
        )
    else:
        pills = (
            '<span class="lab-pill lab-pill-warn">INPUT VALIDATION PAUSED — CHECK SIDEBAR</span>'
            f'<span class="lab-pill">PROCESS: {html.escape(process)}</span>'
        )

    st.markdown(
        f"""
        <div class="lab-hero">
          <div class="lab-eyebrow">MME-429(L) MATERIALS ENGINEERING LAB-VI · GROUP 3 · COMPUTATIONAL WELDING LABORATORY</div>
          <div class="lab-hero-title">Weld Thermal Simulator — Rosenthal Heat-Flow &amp; HAZ Lab</div>
          <div class="lab-hero-sub">
            Explore how an electric welding arc heats, melts, and cools structural steel in real time.
            Inspect 2D/3D temperature contours, HAZ sub-zones, cooling-rate cracking risk, real etched macrographs,
            and feasible current–speed welding windows.
          </div>
          <div class="lab-telemetry-row">{pills}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_limitations_banner() -> None:
    """Render always-visible engineering limitations notice (MME-429(L) requirement)."""
    st.markdown(
        """
        <div class="limitations-box">
          <strong>Engineering Limitations Notice (Always Visible):</strong>
          Rosenthal's analytical solutions assume a <strong>moving point (3D) or line (2D) heat source</strong>,
          <strong>constant temperature-independent material properties</strong> (<em>k</em>, <em>ρC</em>, <em>α</em>),
          quasi-steady heat conduction, zero latent heat of fusion/transformation, and zero surface radiation/convection losses.
          Predictions are <strong>least accurate near the welding arc and inside the molten pool</strong>.
          Optimizer suggestions are model-based estimates only and <strong>must be validated experimentally</strong>
          (e.g., macro-etching and WPQR testing) before industrial use.
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_workflow_stepper(active_step: int = 4) -> None:
    """Visual 6-step guided laboratory workflow bar."""
    steps = [
        ("01", "Understand", "How arc heat forms HAZ"),
        ("02", "Configure", "Set V, I, v, d & T0"),
        ("03", "Validate", "Automatic physics checks"),
        ("04", "Simulate", "Rosenthal 2D/3D + t8/5"),
        ("05", "Explore", "Maps, cycles & macrographs"),
        ("06", "Optimize", "Safe I–v window & CSV"),
    ]
    items_html = []
    for idx, (num, title, desc) in enumerate(steps, start=1):
        cls = "done" if idx < active_step else ("active" if idx == active_step else "")
        items_html.append(
            f'<div class="lab-step-item {cls}">'
            f'<div class="lab-step-num">Step {num}</div>'
            f'<div class="lab-step-title">{title}</div>'
            f'<div style="color:var(--lab-muted);font-size:0.71rem;">{desc}</div>'
            f"</div>"
        )
    st.markdown(f'<div class="lab-stepper">{"".join(items_html)}</div>', unsafe_allow_html=True)


def render_result_explainer(
    what: str,
    meaning: str,
    why_it_matters: str,
    technical_note: Optional[str] = None,
    show_beginner: bool = True,
) -> None:
    """Render the 3-question beginner-friendly result decoder + optional technical note."""
    if show_beginner:
        st.markdown(
            f"""
            <div class="lab-explain-grid">
              <div class="lab-explain-card">
                <div class="lab-explain-q">1. What Is This Result?</div>
                <div class="lab-explain-a">{what}</div>
              </div>
              <div class="lab-explain-card">
                <div class="lab-explain-q">2. What Does It Mean?</div>
                <div class="lab-explain-a">{meaning}</div>
              </div>
              <div class="lab-explain-card">
                <div class="lab-explain-q">3. Why It Matters in Welding</div>
                <div class="lab-explain-a">{why_it_matters}</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    if technical_note:
        with st.expander("Technical / Metallurgical Details (Researcher View)", expanded=False):
            st.markdown(technical_note)


def render_conceptual_weld_svg(
    zones: Dict[str, float],
    process: str,
    thickness_mm: float,
    resolved_model: str,
    dark_mode: bool = True,
) -> None:
    """Render a conceptually accurate, live-labeled cross-section schematic of weld zones.

    Clearly badged as a Conceptual Schematic (illustrative learning aid, not FEA).
    Displays the user's exact model-predicted widths without altering any number.
    """
    fz_w = zones["fz_width_mm"]
    cg_w = zones["cghaz_width_mm"]
    fg_w = zones["fghaz_width_mm"]
    ic_w = zones["ichaz_width_mm"]
    haz_w = zones["haz_width_mm"]

    bg = "#0B1325" if dark_mode else "#F8FAFC"
    plate_fill = "#1E293B" if dark_mode else "#CBD5E1"
    plate_stroke = "#475569" if dark_mode else "#64748B"
    txt_main = "#F1F5F9" if dark_mode else "#0F172A"
    txt_sub = "#94A3B8" if dark_mode else "#475569"

    # Normalized visual radii for clear schematic legibility (never distorted data plot)
    pen_text = "Full-depth 2D line heat flow" if resolved_model == "2D" else "Semi-elliptical 3D radial heat flow"

    # IMPORTANT: Keep zero leading indentation so Streamlit's Markdown parser NEVER
    # interprets indented SVG tags as a fenced code block! Also use CSS style
    # height:auto rather than SVG attribute height="auto" to avoid browser SVG errors.
    svg = (
        f'<div class="lab-schematic-box">'
        f'<div class="lab-schematic-hdr">'
        f'<span style="font-family:\'Space Grotesk\',sans-serif;font-weight:700;font-size:0.98rem;color:{txt_main};">'
        f'Interactive Cross-Section Concept Map — {html.escape(process)} ({html.escape(resolved_model)} Regime, Plate d = {thickness_mm:.1f} mm)'
        f'</span>'
        f'<span class="lab-schematic-tag">CONCEPTUAL ILLUSTRATION · LIVE MODEL WIDTHS LABELED</span>'
        f'</div>'
        f'<svg viewBox="0 0 860 220" style="width:100%;height:auto;display:block;border-radius:10px;" role="img" aria-label="Conceptual welding cross-section showing fusion zone and HAZ sub-zones">'
        f'<defs>'
        f'<linearGradient id="arcGlow" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="#38BDF8" stop-opacity="0.95"/>'
        f'<stop offset="100%" stop-color="#F97316" stop-opacity="0.90"/>'
        f'</linearGradient>'
        f'<radialGradient id="fzGrad" cx="50%" cy="20%" r="75%">'
        f'<stop offset="0%" stop-color="#FEF08A"/>'
        f'<stop offset="45%" stop-color="#F97316"/>'
        f'<stop offset="100%" stop-color="#DC2626"/>'
        f'</radialGradient>'
        f'</defs>'
        f'<rect x="0" y="0" width="860" height="220" rx="10" fill="{bg}"/>'
        f'<rect x="40" y="88" width="780" height="104" rx="4" fill="{plate_fill}" stroke="{plate_stroke}" stroke-width="1.5"/>'
        f'<ellipse cx="430" cy="88" rx="225" ry="92" fill="#3B82F6" fill-opacity="0.28"/>'
        f'<ellipse cx="430" cy="88" rx="178" ry="76" fill="#EAB308" fill-opacity="0.34"/>'
        f'<ellipse cx="430" cy="88" rx="132" ry="59" fill="#F97316" fill-opacity="0.45"/>'
        f'<ellipse cx="430" cy="88" rx="86" ry="42" fill="url(#fzGrad)" stroke="#FFFFFF" stroke-width="1.8"/>'
        f'<rect x="0" y="0" width="860" height="88" fill="{bg}"/>'
        f'<path d="M 344 88 Q 430 62 516 88 Z" fill="url(#fzGrad)" stroke="#FFFFFF" stroke-width="1.5"/>'
        f'<polygon points="416,8 444,8 437,46 423,46" fill="#64748B" stroke="#CBD5E1" stroke-width="1.2"/>'
        f'<polygon points="424,46 436,46 444,74 416,74" fill="url(#arcGlow)" opacity="0.92"/>'
        f'<text x="454" y="28" fill="#38BDF8" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600">Welding Arc ({html.escape(process)})</text>'
        f'<text x="454" y="44" fill="{txt_sub}" font-family="Inter, sans-serif" font-size="10.5">{pen_text}</text>'
        f'<text x="430" y="108" text-anchor="middle" fill="#FFFFFF" font-family="Space Grotesk, sans-serif" font-size="12" font-weight="700">FUSION ZONE</text>'
        f'<text x="430" y="122" text-anchor="middle" fill="#FEF9C3" font-family="JetBrains Mono, monospace" font-size="10.5">Width = {fz_w:.2f} mm</text>'
        f'<line x1="538" y1="108" x2="665" y2="108" stroke="#F97316" stroke-width="1.3"/>'
        f'<text x="672" y="112" fill="#EA580C" font-family="JetBrains Mono, monospace" font-size="10.5" font-weight="600">CGHAZ: {cg_w:.2f} mm</text>'
        f'<line x1="584" y1="128" x2="665" y2="128" stroke="#CA8A04" stroke-width="1.3"/>'
        f'<text x="672" y="132" fill="#CA8A04" font-family="JetBrains Mono, monospace" font-size="10.5" font-weight="600">FGHAZ: {fg_w:.2f} mm</text>'
        f'<line x1="630" y1="148" x2="665" y2="148" stroke="#0284C7" stroke-width="1.3"/>'
        f'<text x="672" y="152" fill="#0284C7" font-family="JetBrains Mono, monospace" font-size="10.5" font-weight="600">ICHAZ: {ic_w:.2f} mm</text>'
        f'<text x="58" y="116" fill="{txt_main}" font-family="Space Grotesk, sans-serif" font-size="11.5" font-weight="700">Unaffected Base Metal</text>'
        f'<text x="58" y="132" fill="{txt_sub}" font-family="Inter, sans-serif" font-size="10.5">Peak Temp &lt; A1 (727 °C)</text>'
        f'<text x="58" y="156" fill="#0284C7" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600">Total HAZ / side: {haz_w:.2f} mm</text>'
        f'<line x1="26" y1="88" x2="26" y2="192" stroke="{txt_sub}" stroke-width="1.3"/>'
        f'<line x1="21" y1="88" x2="31" y2="88" stroke="{txt_sub}" stroke-width="1.3"/>'
        f'<line x1="21" y1="192" x2="31" y2="192" stroke="{txt_sub}" stroke-width="1.3"/>'
        f'<text x="19" y="145" fill="{txt_sub}" font-family="JetBrains Mono, monospace" font-size="9.5" transform="rotate(-90 19 145)" text-anchor="middle">d = {thickness_mm:.1f} mm</text>'
        f'<text x="430" y="210" text-anchor="middle" fill="{txt_sub}" font-family="Inter, sans-serif" font-size="10">'
        f'Schematic layers illustrate relative zone ordering from weld centreline outward; inspect Tabs 2 &amp; 4 for exact scaled Rosenthal contours.'
        f'</text>'
        f'</svg>'
        f'</div>'
    )
    st.markdown(svg, unsafe_allow_html=True)


def render_macrograph_stepper(
    has_image: bool,
    has_cal: bool,
    has_fz: bool,
    has_haz: bool,
    has_sim: bool,
) -> None:
    """Visual 6-step progress indicator for Output 5 (Image Measurement Tool)."""
    step_states = [
        ("01", "Upload", "Load JPG/PNG", has_image),
        ("02", "Inspect", "Check ruler & etch", has_image),
        ("03", "Calibrate", "2 clicks on ruler", has_cal),
        ("04", "Measure FZ", "2 clicks across FZ", has_fz),
        ("05", "Measure HAZ", "2 clicks across HAZ", has_haz),
        ("06", "Compare", "Meas vs Predicted", has_cal and (has_fz or has_haz) and has_sim),
    ]
    # First incomplete step becomes active
    first_todo = next((i for i, s in enumerate(step_states) if not s[3]), len(step_states))
    cards = []
    for idx, (num, title, desc, done) in enumerate(step_states):
        cls = "done" if done else ("active" if idx == first_todo else "")
        badge = "DONE" if done else ("NEXT" if idx == first_todo else "WAIT")
        cards.append(
            f'<div class="lab-step-item {cls}">'
            f'<div class="lab-step-num">Step {num} · {badge}</div>'
            f'<div class="lab-step-title">{title}</div>'
            f'<div style="color:var(--lab-muted);font-size:0.71rem;">{desc}</div>'
            f"</div>"
        )
    st.markdown(f'<div class="lab-stepper">{"".join(cards)}</div>', unsafe_allow_html=True)
