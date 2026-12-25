"""Headless integration tests for app/app.py using Streamlit AppTest.

Verifies:
  - App renders cleanly without uncaught exceptions on default inputs.
  - All 6 instructor evaluation conditions (predict, robustness on zero speed,
    negative inputs, process switching, etc.).
  - Always-visible limitations banner and footer citations are rendered.
"""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parent.parent / "app" / "app.py")


def test_streamlit_app_renders_cleanly_on_defaults() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    assert not at.exception, f"Uncaught exception in app: {at.exception}"
    # Verify limitations box and footer text exist in rendered markdown
    all_md = "\n".join(m.value for m in at.markdown)
    assert "Limitations" in all_md
    assert "Rosenthal" in all_md
    # Verify metrics cards are populated (Output 2)
    assert len(at.metric) >= 8


def test_streamlit_app_robustness_zero_speed_shows_warning_no_crash() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    # Set travel speed (sidebar number_input with key='speed_mm_s') to 0.0
    at.sidebar.number_input(key="speed_mm_s").set_value(0.0).run()
    assert not at.exception, f"App crashed on zero speed: {at.exception}"
    warnings_text = " ".join(w.value for w in at.warning)
    errors_text = " ".join(e.value for e in at.error)
    assert "speed" in (warnings_text + " " + errors_text).lower()


def test_streamlit_app_robustness_negative_current_and_zero_thickness() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    at.sidebar.number_input(key="current_a").set_value(-50.0)
    at.sidebar.number_input(key="thickness_mm").set_value(0.0).run()
    assert not at.exception, f"App crashed on invalid inputs: {at.exception}"
    combined = " ".join([w.value for w in at.warning] + [e.value for e in at.error]).lower()
    assert "current" in combined
    assert "thickness" in combined


def test_streamlit_app_process_and_model_switching() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    at.sidebar.selectbox(key="process").select("SMAW")
    at.sidebar.number_input(key="voltage_v").set_value(24.0)
    at.sidebar.number_input(key="current_a").set_value(160.0)
    at.sidebar.number_input(key="speed_mm_s").set_value(3.0)
    at.sidebar.number_input(key="thickness_mm").set_value(16.0)
    at.sidebar.radio(key="model_choice").set_value("THICK").run()
    assert not at.exception, f"App crashed on SMAW thick-plate switch: {at.exception}"
    # Verify net heat input card reflects 0.8 * 24 * 160 / 3000 = 1.024 kJ/mm
    metric_vals = [m.value for m in at.metric]
    assert any("1.024 kJ/mm" in v for v in metric_vals)


def test_streamlit_app_theme_and_beginner_toggle_preserve_exact_outputs() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    assert not at.exception
    dark_metrics = [(m.label, m.value) for m in at.metric]

    # Switch to Light Lab & turn off Beginner Guide -> numerical metrics must remain IDENTICAL!
    at.sidebar.radio(key="lab_theme").set_value("Light Lab")
    at.sidebar.toggle(key="beginner_guide").set_value(False).run()
    assert not at.exception, f"App crashed on Light Lab toggle: {at.exception}"
    light_metrics = [(m.label, m.value) for m in at.metric]
    assert light_metrics == dark_metrics


def test_streamlit_app_onboarding_preset_and_svg_clean() -> None:
    """Verify onboarding preset callback works cleanly (no StreamlitAPIException) and SVG has no code-block leak."""
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    assert not at.exception

    all_md = "\n".join(m.value for m in at.markdown)
    # Must contain inline conceptual SVG with valid CSS auto-height (not invalid height="auto" SVG attribute)
    assert 'viewBox="0 0 860 220"' in all_md
    assert 'height="auto"' not in all_md
    # Must not have 4-space indented SVG lines that Markdown turns into raw code blocks
    assert "\n    <svg" not in all_md

    # Click onboarding preset button "Thick Plate + Preheat (3D)" via on_click callback
    preset_btn = next(b for b in at.button if "Thick Plate + Preheat (3D)" in b.label)
    preset_btn.click().run()
    assert not at.exception, f"Onboarding preset button crashed: {at.exception}"

    metric_vals = [m.value for m in at.metric]
    assert any("0.960 kJ/mm" in v for v in metric_vals), f"Expected 0.960 kJ/mm in {metric_vals}"
    assert any("9.10 mm" in v for v in metric_vals), f"Expected 9.10 mm in {metric_vals}"
    assert any("3.15 mm" in v for v in metric_vals), f"Expected 3.15 mm in {metric_vals}"
    assert any("6.38 s" in v for v in metric_vals), f"Expected 6.38 s in {metric_vals}"
