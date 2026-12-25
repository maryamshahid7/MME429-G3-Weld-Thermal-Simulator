"""Weld cross-section image calibration, measurement, annotation, and comparison tool.

Implements Output 5 (MME-429(L) Group 3):
  - Safe loading & validation of JPG/PNG images (never crashes on invalid files).
  - Resolution-invariant coordinate mapping: clicks made on a resized display
    image are converted to original full-resolution pixel coordinates so that
    display resizing never invalidates scale calibration.
  - Scale calibration from two clicks on a visible ruler / scale bar.
  - Fusion Zone (FZ) and Heat-Affected Zone (HAZ) width measurements in mm.
  - Percentage difference comparison against Rosenthal model predictions.
  - Clean high-contrast Pillow overlay annotations for calibration, FZ, and HAZ.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

Point = Tuple[float, float]


@dataclass
class ScaleCalibration:
    """Ruler calibration stored in original full-resolution image pixel coordinates."""

    p1_orig: Point
    p2_orig: Point
    known_mm: float
    pixel_distance: float
    px_per_mm: float


def load_weld_image(file_bytes: bytes) -> Tuple[Optional[Image.Image], Optional[str]]:
    """Safely load a JPG/PNG image from bytes. Returns (PIL.Image, error_message)."""
    if not file_bytes:
        return None, "Uploaded file is empty. Please upload a valid JPG or PNG weld macrograph."
    try:
        img = Image.open(io.BytesIO(file_bytes))
        img.load()
        if img.width < 10 or img.height < 10:
            return None, "Image dimensions are too small (< 10 px). Upload a clear weld cross-section."
        return img.convert("RGB"), None
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        return None, f"Unable to open image file ({exc}). Supported formats: JPG, JPEG, PNG."


def display_to_original_coords(
    click_xy: Point,
    display_size: Tuple[int, int],
    original_size: Tuple[int, int],
) -> Point:
    """Map click coordinates on a resized display image back to original pixel coordinates.

    Guarantees that changing display width/zoom never invalidates scale calibration.
    """
    disp_w, disp_h = display_size
    orig_w, orig_h = original_size
    if disp_w <= 0 or disp_h <= 0:
        raise ValueError("Display dimensions must be strictly positive.")
    sx = orig_w / float(disp_w)
    sy = orig_h / float(disp_h)
    return (float(click_xy[0]) * sx, float(click_xy[1]) * sy)


def original_to_display_coords(
    orig_xy: Point,
    display_size: Tuple[int, int],
    original_size: Tuple[int, int],
) -> Point:
    """Map original pixel coordinates to current display image coordinates."""
    disp_w, disp_h = display_size
    orig_w, orig_h = original_size
    return (
        float(orig_xy[0]) * (disp_w / float(orig_w)),
        float(orig_xy[1]) * (disp_h / float(orig_h)),
    )


def euclidean_distance(p1: Point, p2: Point) -> float:
    """Euclidean distance between two 2D points."""
    return math.hypot(float(p2[0]) - float(p1[0]), float(p2[1]) - float(p1[1]))


def calibrate_scale(
    p1_orig: Point,
    p2_orig: Point,
    known_distance_mm: float,
) -> Tuple[Optional[ScaleCalibration], Optional[str]]:
    """Compute pixels-per-mm calibration from two clicks on a ruler/scale bar."""
    if known_distance_mm is None or not math.isfinite(float(known_distance_mm)) or float(known_distance_mm) <= 0:
        return None, "Known ruler distance must be a strictly positive number in mm."
    px_dist = euclidean_distance(p1_orig, p2_orig)
    if px_dist < 2.0:
        return None, (
            "The two calibration clicks are too close (< 2 pixels). "
            "Click two clearly separated points on the ruler or scale bar."
        )
    px_per_mm = px_dist / float(known_distance_mm)
    return (
        ScaleCalibration(
            p1_orig=p1_orig,
            p2_orig=p2_orig,
            known_mm=float(known_distance_mm),
            pixel_distance=px_dist,
            px_per_mm=px_per_mm,
        ),
        None,
    )


def measure_distance_mm(
    p1_orig: Point,
    p2_orig: Point,
    calibration: Optional[ScaleCalibration],
) -> Tuple[Optional[float], Optional[str]]:
    """Convert two original-image clicks into physical distance in mm."""
    if calibration is None or calibration.px_per_mm <= 0:
        return None, "Scale is not calibrated yet. Complete Step 3 (Ruler Scale Calibration) first."
    px_dist = euclidean_distance(p1_orig, p2_orig)
    if px_dist < 1.0:
        return None, "Measurement points coincide (< 1 pixel). Click across two distinct boundary points."
    return px_dist / calibration.px_per_mm, None


def calculate_percentage_difference(
    measured_mm: Optional[float],
    predicted_mm: Optional[float],
) -> Optional[float]:
    """Compute signed percentage difference: (measured - predicted) / predicted * 100.

    Returns None when either input is missing or predicted_mm <= 0.
    """
    if measured_mm is None or predicted_mm is None:
        return None
    if not (math.isfinite(measured_mm) and math.isfinite(predicted_mm)):
        return None
    if predicted_mm <= 0:
        return None
    return ((measured_mm - predicted_mm) / predicted_mm) * 100.0


def compare_measured_vs_predicted(
    fz_measured_mm: Optional[float],
    fz_predicted_mm: float,
    haz_measured_mm: Optional[float],
    haz_predicted_mm: float,
) -> Dict[str, Optional[float]]:
    """Return structured comparison metrics between measured and predicted widths."""
    fz_diff_pct = calculate_percentage_difference(fz_measured_mm, fz_predicted_mm)
    haz_diff_pct = calculate_percentage_difference(haz_measured_mm, haz_predicted_mm)
    return {
        "fz_measured_mm": fz_measured_mm,
        "fz_predicted_mm": fz_predicted_mm,
        "fz_abs_err_mm": (
            abs(fz_measured_mm - fz_predicted_mm)
            if (fz_measured_mm is not None and math.isfinite(fz_predicted_mm))
            else None
        ),
        "fz_diff_percent": fz_diff_pct,
        "haz_measured_mm": haz_measured_mm,
        "haz_predicted_mm": haz_predicted_mm,
        "haz_abs_err_mm": (
            abs(haz_measured_mm - haz_predicted_mm)
            if (haz_measured_mm is not None and math.isfinite(haz_predicted_mm))
            else None
        ),
        "haz_diff_percent": haz_diff_pct,
    }


def render_annotated_image(
    orig_image: Image.Image,
    display_width: int = 720,
    cal_points: Optional[List[Point]] = None,
    fz_points: Optional[List[Point]] = None,
    haz_points: Optional[List[Point]] = None,
    calibration: Optional[ScaleCalibration] = None,
    fz_mm: Optional[float] = None,
    haz_mm: Optional[float] = None,
) -> Tuple[Image.Image, Tuple[int, int]]:
    """Resize image for display and draw crisp measurement lines & text labels.

    All input points are expected in ORIGINAL full-resolution coordinates.
    Returns (annotated_display_image, (disp_w, disp_h)).
    """
    orig_w, orig_h = orig_image.size
    disp_w = max(240, min(int(display_width), 1200))
    disp_h = max(120, int(round(orig_h * (disp_w / float(orig_w)))))
    canvas = orig_image.resize((disp_w, disp_h), Image.Resampling.LANCZOS).copy()
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    def _draw_segment(
        pts: Optional[List[Point]],
        color: Tuple[int, int, int],
        tag: str,
        label_text: Optional[str] = None,
    ) -> None:
        if not pts:
            return
        disp_pts = [original_to_display_coords(p, (disp_w, disp_h), (orig_w, orig_h)) for p in pts]
        r = 5
        for idx, (x, y) in enumerate(disp_pts):
            # High-contrast white halo + coloured marker
            draw.ellipse((x - r - 1, y - r - 1, x + r + 1, y + r + 1), fill=(255, 255, 255))
            draw.ellipse((x - r, y - r, x + r, y + r), fill=color, outline=(0, 0, 0), width=1)
            draw.text((x + 7, y - 10), f"{tag}{idx + 1}", fill=(255, 255, 255), font=font)
        if len(disp_pts) >= 2:
            p1, p2 = disp_pts[0], disp_pts[1]
            draw.line([p1, p2], fill=(0, 0, 0), width=5)
            draw.line([p1, p2], fill=color, width=3)
            if label_text:
                bbox = draw.textbbox((0, 0), label_text, font=font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                pad = 3
                mx = (p1[0] + p2[0]) * 0.5 - tw * 0.5
                my = min(p1[1], p2[1]) - th - 10
                # Clamp badge cleanly inside the image frame so labels never clip at borders
                mx = max(pad + 2, min(mx, disp_w - tw - pad - 4))
                my = max(pad + 2, min(my, disp_h - th - pad - 4))
                draw.rectangle(
                    (mx - pad, my - pad, mx + tw + pad, my + th + pad),
                    fill=(15, 23, 42),
                    outline=color,
                    width=1,
                )
                draw.text((mx, my), label_text, fill=(255, 255, 255), font=font)

    cal_lbl = (
        f"SCALE: {calibration.known_mm:.2f} mm ({calibration.px_per_mm:.1f} px/mm)"
        if calibration
        else None
    )
    fz_lbl = f"FZ: {fz_mm:.2f} mm" if fz_mm is not None else None
    haz_lbl = f"HAZ: {haz_mm:.2f} mm" if haz_mm is not None else None

    _draw_segment(cal_points, (0, 200, 255), "S", cal_lbl)
    _draw_segment(fz_points, (255, 75, 75), "F", fz_lbl)
    _draw_segment(haz_points, (255, 195, 0), "H", haz_lbl)

    return canvas, (disp_w, disp_h)
