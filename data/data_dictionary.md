# Data Dictionary — MME-429(L) Group 3: Weld Thermal Simulator

This document describes every dataset file, variable name, physical unit, data type, missing-value policy, and original data source in the repository.

## Data Governance Rules
1. **Immutability of raw data:** Files in `data/raw/` (`test_cases.csv`, `image_measurements.csv`, and open-access macrographs in `data/raw/images/`) are never modified manually.
2. **Programmatic cleaning:** All files in `data/clean/` (`materials.csv`, `results.csv`) are generated reproducibly by executing `notebooks/analysis.ipynb`.
3. **Missing values:** Unreported parameters in source literature (such as `preheat_c` for `PC03` and `PC04`) are left **blank** in `data/raw/test_cases.csv`, never replaced with `0`. During notebook analysis, missing preheat temperatures are explicitly flagged and evaluated at an assumed ambient laboratory temperature of **25 °C**.
4. **Units in column names:** Every numerical column carries its SI or engineering unit suffix (`_v`, `_a`, `_mm_s`, `_mm`, `_c`, `_kj_mm`, `_s`, `_w_mk`, `_j_m3k`, `_m2_s`, `_px`, `_percent`).
5. **Licensing and attribution:** All macrographs in `data/raw/images/` are cropped directly from open-access (CC-BY 4.0) peer-reviewed publications with full DOI attribution.

---

## 1. `data/raw/test_cases.csv`
Published experimental arc-welding practice cases extracted from open-access peer-reviewed literature.

| Column | Meaning | Unit | Type | Missing Policy / Notes | Source |
|---|---|---|---|---|---|
| `case_id` | Unique practice-case identifier (`PC01`–`PC04`) | — | string | Required | Group 3 curation |
| `image_file` | Repository-relative path to open-access etched weld cross-section macrograph | — | string | Required; JPG format | Open-access papers (see `source`) |
| `process` | Arc welding process (`GTAW` or `SMAW`) | — | string | Required; sets default arc efficiency $\eta$ | Source paper experimental section |
| `voltage_v` | Arc voltage $V$ | V | float | Required | Source paper parameter table |
| `current_a` | Welding current $I$ | A | float | Required | Source paper parameter table |
| `speed_mm_s` | Welding travel speed $v$ | mm/s | float | Required; for `PC01`/`PC02` derived directly from paper's Eq. (1) $Q = 0.8 U I / (1000 v)$ | Source paper parameter table |
| `thickness_mm` | Base-metal plate thickness $g$ (or $d$) | mm | float | Required | Source paper specimen geometry |
| `preheat_c` | Reported initial / preheat temperature $T_0$ | °C | float | Left **blank** if unreported in paper (`PC03`, `PC04`) | Source paper experimental setup |
| `source` | Permanent DOI, specimen ID, material grade, and table/figure reference | — | string | Required | Peer-reviewed DOI |

---

## 2. `data/raw/image_measurements.csv`
Calibrated pixel metrology performed on the open-access macrographs in `data/raw/images/` using the same two-click ruler-calibration geometry implemented in the application's Image Measurement Tool.

| Column | Meaning | Unit | Type | Notes | Source |
|---|---|---|---|---|---|
| `case_id` | Matches `case_id` in `data/raw/test_cases.csv` | — | string | Primary key | Group 3 metrology |
| `calibration_ref` | Physical reference used for scale calibration (scale bar, ruler, or plate thickness) | — | string | Documented explicitly per image | Source macrograph |
| `known_scale_mm` | True physical length of the calibration feature | mm | float | Positive | Source macrograph |
| `scale_p1_x_px`, `scale_p1_y_px`, `scale_p2_x_px`, `scale_p2_y_px` | Original-resolution pixel endpoints of the calibration segment | px | float | Full-resolution coordinates | Image metrology |
| `px_per_mm` | Calibrated spatial resolution | px/mm | float | $\sqrt{\Delta x^2 + \Delta y^2} / \text{known\_scale\_mm}$ | Calculated |
| `fz_p1_*_px`, `fz_p2_*_px` | Original-resolution pixel endpoints across Fusion Zone (FZ) width | px | float | Full bead width across weld centreline | Image metrology |
| `fz_measured_mm` | Experimentally measured Fusion Zone width from macrograph | mm | float | Converted via `px_per_mm` | Image metrology |
| `haz_p1_*_px`, `haz_p2_*_px` | Original-resolution pixel endpoints across single-sided HAZ width (fusion boundary to outer HAZ edge) | px | float | Per-side HAZ convention matching Adams / Kou | Image metrology |
| `haz_measured_mm` | Experimentally measured single-sided HAZ width from macrograph | mm | float | Converted via `px_per_mm` | Image metrology |
| `notes` | Cross-checks against published table dimensions and plate thickness | — | string | Transparency note | Source paper & metrology |
| `source` | Permanent DOI of the source macrograph | — | string | Required | Peer-reviewed DOI |

---

## 3. `data/clean/materials.csv`
Thermophysical and phase-transformation properties used by the Rosenthal model and HAZ sub-zone classifier. Generated programmatically by `notebooks/analysis.ipynb`.

| Column | Meaning | Unit | Type | Notes | Source |
|---|---|---|---|---|---|
| `material` | Steel / alloy name | — | string | First row is the MME-429(L) manual default mild steel | Kou (2003) / literature |
| `k_w_mk` | Thermal conductivity $k$ | W/(m·K) | float | Default mild steel: `40.0` | Kou, *Welding Metallurgy*, 2nd ed., 2003, Ch. 2 |
| `rho_c_j_m3k` | Volumetric heat capacity $\rho C$ | J/(m³·K) | float | Default mild steel: `4500000.0` ($4.5 \times 10^6$) | Kou (2003), Ch. 2 |
| `alpha_m2_s` | Thermal diffusivity $\alpha$ | m²/s | float | Default mild steel: `9.0e-6` | Kou (2003), Ch. 2 |
| `t_melt_c` | Melting / liquidus temperature $T_m$ | °C | float | Default mild steel: `1510.0` | Kou (2003), Ch. 2 |
| `a1_c` | Lower critical eutectoid temperature $A_1$ | °C | float | Mild/C-Mn steel: `727.0` | Fe–Fe₃C phase diagram / MME-429(L) Manual |
| `a3_c` | Upper critical austenite temperature $A_3$ | °C | float | Default mild steel: `880.0` (midpoint of 850–910 °C manual range) | MME-429(L) Manual / Easterling (1992) |
| `source` | Citation for the thermophysical property set | — | string | Required | Textbook / standard |

---

## 4. `data/clean/results.csv`
Model predictions compared against experimentally measured widths for the open-access practice cases. Generated strictly by `notebooks/analysis.ipynb`.

| Column | Meaning | Unit | Type | Notes | Source |
|---|---|---|---|---|---|
| `case_id` | Practice-case identifier (`PC01`–`PC04`) | — | string | Links to `data/raw/test_cases.csv` | Notebook pipeline |
| `heat_input_kj_mm` | Net welding heat input $Q = \eta V I / (1000 v)$ | kJ/mm | float | Uses $\eta=0.6$ (GTAW), $\eta=0.8$ (SMAW) | Computed |
| `model` | Thermal heat-flow model selected automatically (`3D` or `2D`) via EN 1011-2 $d_{\text{trans}}$ | — | string | `3D` (thick) when $d \ge d_{\text{trans}}$, else `2D` (thin) | Computed |
| `fz_measured_mm` | Experimentally measured Fusion Zone width from macrograph | mm | float | From `data/raw/image_measurements.csv` | Image metrology |
| `fz_predicted_mm` | Model-predicted Fusion Zone width ($2 y_{T_m}$) | mm | float | Rosenthal peak-temperature contour at $T_m$ | Computed |
| `haz_measured_mm` | Experimentally measured single-sided HAZ width from macrograph | mm | float | From `data/raw/image_measurements.csv` | Image metrology |
| `haz_predicted_mm` | Model-predicted single-sided HAZ width ($y_{A_1} - y_{T_m}$) | mm | float | Rosenthal peak-temperature contours | Computed |
| `difference_percent` | Signed percentage difference in HAZ width: $(\text{HAZ}_{\text{meas}} - \text{HAZ}_{\text{pred}}) / \text{HAZ}_{\text{pred}} \times 100$ | % | float | Clearly distinguished from FZ error | Computed |
| `t85_s` | Predicted cooling time from 800 °C to 500 °C ($t_{8/5}$) | s | float | EN 1011-2 Annex D equation matching `model` | Computed |
