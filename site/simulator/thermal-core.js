/**
 * Weld Thermal Simulator — Exact Client-Side Scientific Core (thermal-core.js)
 * Ported faithfully from app/thermal_model.py, app/validation.py, and app/optimizer.py.
 *
 * Implements all MME-429(L) Experiment 12 (Group 3) equations:
 *   - Net heat input: Hnet = eta * V * I / v
 *   - Rosenthal 3D thick-plate moving point heat source
 *   - Rosenthal 2D thin-plate moving line heat source (exponentially scaled K0e)
 *   - Exact parametric peak temperatures Tp(y) and isotherm half-widths (Brent's method)
 *   - Adams thin-plate peak temperature & HAZ width equations
 *   - 3D & 2D centreline cooling rates |dT/dt|
 *   - EN 1011-2 Annex D t8/5 cooling times (3D & 2D) + physical AUTO transition d_trans & Kou tau
 *   - Thermal cycles T(t) at fixed transverse distances (t = -xi / v)
 *   - Constrained (I, v) Welding Procedure Optimizer & CSV generator
 *   - All 3 mandatory laboratory self-checks
 */

(function (global) {
  "use strict";

  const PROCESS_EFFICIENCIES = {
    GTAW: 0.60,
    SMAW: 0.80,
    GMAW: 0.85,
    SAW: 0.95,
  };

  const PROCESS_DESCRIPTIONS = {
    GTAW: "Gas Tungsten Arc Welding (TIG) — Manual default η = 0.60",
    SMAW: "Shielded Metal Arc Welding (Stick) — Manual default η = 0.80",
    GMAW: "Gas Metal Arc Welding (MIG/MAG) — Typical η = 0.85 (Kou, 2003)",
    SAW: "Submerged Arc Welding — Typical η = 0.95 (Kou, 2003)",
  };

  const DEFAULT_MILD_STEEL = Object.freeze({
    name: "Mild Steel (Default — Kou, 2003)",
    k_w_mk: 40.0,
    rho_c_j_m3k: 4.5e6,
    alpha_m2_s: 9.0e-6,
    t_melt_c: 1510.0,
    a1_c: 727.0,
    a3_c: 880.0,
    t_cghaz_c: 1100.0,
    source: "S. Kou, Welding Metallurgy, 2nd ed., Wiley, 2003, Ch. 2",
  });

  // Genuine open-access (CC-BY 4.0) practice cases from data/raw/test_cases.csv & data/clean/results.csv
  const PRACTICE_CASES = [
    {
      case_id: "PC01",
      label: "PC01 — SMAW S355 JR (OE1, 10 mm)",
      image_url: "images/case_pc01_smaw_s355_oe1.jpg",
      process: "SMAW",
      voltage_v: 20.3,
      current_a: 160.0,
      speed_mm_s: 4.26,
      thickness_mm: 10.0,
      preheat_c: 20.0,
      preheat_reported: true,
      known_scale_mm: 4.0,
      fz_measured_mm: 11.93,
      haz_measured_mm: 2.29,
      source: "doi:10.3390/ma17092051 (Specimen OE1; EN 10025 S355 JR; Table 2 & Fig. 13c)",
    },
    {
      case_id: "PC02",
      label: "PC02 — SMAW S355 JR (OS1, 10 mm)",
      image_url: "images/case_pc02_smaw_s355_os1.jpg",
      process: "SMAW",
      voltage_v: 19.4,
      current_a: 160.0,
      speed_mm_s: 4.36,
      thickness_mm: 10.0,
      preheat_c: 20.0,
      preheat_reported: true,
      known_scale_mm: 4.0,
      fz_measured_mm: 15.57,
      haz_measured_mm: 2.57,
      source: "doi:10.3390/ma17092051 (Specimen OS1; EN 10025 S355 JR; Table 2 & Fig. 13e)",
    },
    {
      case_id: "PC03",
      label: "PC03 — GTAW P91 Steel (4 mm)",
      image_url: "images/case_pc03_gtaw_p91_tig.jpg",
      process: "GTAW",
      voltage_v: 12.0,
      current_a: 110.0,
      speed_mm_s: 1.67,
      thickness_mm: 4.0,
      preheat_c: 25.0,
      preheat_reported: false,
      known_scale_mm: 5.0,
      fz_measured_mm: 8.49,
      haz_measured_mm: 1.91,
      source: "doi:10.1038/s41598-025-90998-x (Conventional TIG bead-on-plate; P91 ferritic steel; Table 1 & Fig. 8)",
    },
    {
      case_id: "PC04",
      label: "PC04 — GTAW ASTM A36 (Joint-2, 4 mm)",
      image_url: "images/case_pc04_gtaw_a36_j2.jpg",
      process: "GTAW",
      voltage_v: 20.0,
      current_a: 180.0,
      speed_mm_s: 4.0,
      thickness_mm: 4.0,
      preheat_c: 25.0,
      preheat_reported: false,
      known_scale_mm: 5.0,
      fz_measured_mm: 5.76,
      haz_measured_mm: 1.45,
      source: "doi:10.1016/j.heliyon.2023.e19708 (Weld Joint-2; ASTM A36 mild steel; Table 4 & Fig. 4b)",
    },
  ];

  // ---------------------------------------------------------------------------
  // Modified Bessel Functions: exponentially scaled k0e(x) = exp(x)*K0(x), k1e(x) = exp(x)*K1(x)
  // Abramowitz & Stegun 9.8.1-9.8.8 (overflow-safe across (0, infinity), max rel err < 2e-7)
  // ---------------------------------------------------------------------------
  function besselI0(x) {
    const ax = Math.abs(x);
    if (ax < 3.75) {
      const y = (ax / 3.75) * (ax / 3.75);
      return (
        1.0 +
        y *
          (3.5156229 +
            y *
              (3.0899424 +
                y *
                  (1.2067492 +
                    y * (0.2659732 + y * (0.0360768 + y * 0.0045813)))))
      );
    }
    const y = 3.75 / ax;
    return (
      (Math.exp(ax) / Math.sqrt(ax)) *
      (0.39894228 +
        y *
          (0.01328592 +
            y *
              (0.00225319 +
                y *
                  (-0.00157565 +
                    y *
                      (0.00916281 +
                        y *
                          (-0.02057706 +
                            y *
                              (0.02635537 +
                                y * (-0.01647633 + y * 0.00392377))))))))
    );
  }

  function besselI1(x) {
    const ax = Math.abs(x);
    let ans;
    if (ax < 3.75) {
      const y = (ax / 3.75) * (ax / 3.75);
      ans =
        ax *
        (0.5 +
          y *
            (0.87890594 +
              y *
                (0.51498869 +
                  y *
                    (0.15084934 +
                      y *
                        (0.02658733 + y * (0.00301532 + y * 0.00032411))))));
    } else {
      const y = 3.75 / ax;
      ans =
        (Math.exp(ax) / Math.sqrt(ax)) *
        (0.39894228 +
          y *
            (-0.03988024 +
              y *
                (-0.00362018 +
                  y *
                    (0.00163801 +
                      y *
                        (-0.01031555 +
                          y *
                            (0.02282967 +
                              y *
                                (-0.02895312 +
                                  y * (0.01787654 - y * 0.00420059))))))));
    }
    return x < 0 ? -ans : ans;
  }

  function besselK0e(x) {
    const u = Math.max(Number(x), 1e-12);
    if (u <= 2.0) {
      const y = (u * u) / 4.0;
      const k0 =
        -Math.log(u / 2.0) * besselI0(u) +
        (-0.57721566 +
          y *
            (0.4227842 +
              y *
                (0.23069756 +
                  y *
                    (0.0348859 +
                      y * (0.00262698 + y * (0.0001075 + y * 0.0000074))))));
      return Math.exp(u) * k0;
    }
    const y = 2.0 / u;
    return (
      (1.0 / Math.sqrt(u)) *
      (1.25331414 +
        y *
          (-0.07832358 +
            y *
              (0.02189568 +
                y *
                  (-0.01062446 +
                    y * (0.00587872 + y * (-0.0025154 + y * 0.00053208))))))
    );
  }

  function besselK1e(x) {
    const u = Math.max(Number(x), 1e-12);
    if (u <= 2.0) {
      const y = (u * u) / 4.0;
      const k1 =
        Math.log(u / 2.0) * besselI1(u) +
        (1.0 / u) *
          (1.0 +
            y *
              (0.15443144 +
                y *
                  (-0.67278579 +
                    y *
                      (-0.18156897 +
                        y *
                          (-0.01919402 +
                            y * (-0.00110404 - y * 0.00004686))))));
      return Math.exp(u) * k1;
    }
    const y = 2.0 / u;
    return (
      (1.0 / Math.sqrt(u)) *
      (1.25331414 +
        y *
          (0.23498619 +
            y *
              (-0.0365562 +
                y *
                  (0.01504268 +
                    y *
                      (-0.00780353 + y * (0.00325614 - y * 0.00068245))))))
    );
  }

  // ---------------------------------------------------------------------------
  // Brent's Method Root Finder (matches scipy.optimize.brentq)
  // ---------------------------------------------------------------------------
  function brentq(f, a, b, xtol = 1e-12, maxIter = 120) {
    let fa = f(a);
    let fb = f(b);
    if (!Number.isFinite(fa) || !Number.isFinite(fb)) return NaN;
    if (fa === 0) return a;
    if (fb === 0) return b;
    if (fa * fb > 0) return NaN;

    let c = a;
    let fc = fa;
    let d = b - a;
    let e = d;

    for (let iter = 0; iter < maxIter; iter++) {
      if (fb * fc > 0) {
        c = a;
        fc = fa;
        d = b - a;
        e = d;
      }
      if (Math.abs(fc) < Math.abs(fb)) {
        a = b;
        b = c;
        c = a;
        fa = fb;
        fb = fc;
        fc = fa;
      }
      const tol1 = 2 * Number.EPSILON * Math.abs(b) + 0.5 * xtol;
      const xm = 0.5 * (c - b);
      if (Math.abs(xm) <= tol1 || fb === 0) {
        return b;
      }
      if (Math.abs(e) >= tol1 && Math.abs(fa) > Math.abs(fb)) {
        const s = fb / fa;
        let p, q;
        if (a === c) {
          p = 2 * xm * s;
          q = 1 - s;
        } else {
          q = fa / fc;
          const r = fb / fc;
          p = s * (2 * xm * q * (q - r) - (b - a) * (r - 1));
          q = (q - 1) * (r - 1) * (s - 1);
        }
        if (p > 0) q = -q;
        p = Math.abs(p);
        if (2 * p < Math.min(3 * xm * q - Math.abs(tol1 * q), Math.abs(e * q))) {
          e = d;
          d = p / q;
        } else {
          d = xm;
          e = d;
        }
      } else {
        d = xm;
        e = d;
      }
      a = b;
      fa = fb;
      if (Math.abs(d) > tol1) {
        b += d;
      } else {
        b += xm >= 0 ? Math.abs(tol1) : -Math.abs(tol1);
      }
      fb = f(b);
    }
    return b;
  }

  function linspace(start, stop, num) {
    if (num <= 1) return [start];
    const arr = new Array(num);
    const step = (stop - start) / (num - 1);
    for (let i = 0; i < num; i++) {
      arr[i] = i === num - 1 ? stop : start + i * step;
    }
    return arr;
  }

  function getEfficiency(params) {
    if (params.efficiency_override !== null && params.efficiency_override !== undefined && params.efficiency_override !== "") {
      return Number(params.efficiency_override);
    }
    return PROCESS_EFFICIENCIES[(params.process || "GTAW").toUpperCase()] ?? 0.60;
  }

  // ---------------------------------------------------------------------------
  // Validation (matches app/validation.py exactly)
  // ---------------------------------------------------------------------------
  function isMissingOrNaN(val) {
    if (val === null || val === undefined) return true;
    if (typeof val === "string" && val.trim() === "") return true;
    const f = Number(val);
    return !Number.isFinite(f);
  }

  function validateWeldingInputs(params, material = DEFAULT_MILD_STEEL) {
    const errors = [];
    const warnings = [];
    const eff = getEfficiency(params);

    const required = [
      ["Voltage (V)", params.voltage_v],
      ["Current (A)", params.current_a],
      ["Travel speed (mm/s)", params.speed_mm_s],
      ["Plate thickness (mm)", params.thickness_mm],
      ["Preheat temperature (°C)", params.preheat_c],
      ["Arc efficiency (η)", eff],
      ["Thermal conductivity k (W/m·K)", material.k_w_mk],
      ["Volumetric heat capacity ρC (J/m³·K)", material.rho_c_j_m3k],
      ["Thermal diffusivity α (m²/s)", material.alpha_m2_s],
      ["Melting temperature Tm (°C)", material.t_melt_c],
      ["A1 temperature (°C)", material.a1_c],
      ["A3 temperature (°C)", material.a3_c],
      ["CGHAZ threshold (°C)", material.t_cghaz_c],
    ];
    for (const [label, val] of required) {
      if (isMissingOrNaN(val)) {
        errors.push(`Missing or non-numeric input: ${label} must be a valid finite number.`);
      }
    }
    if (errors.length > 0) return { is_valid: false, errors, warnings };

    const v_val = Number(params.voltage_v);
    const i_val = Number(params.current_a);
    const spd = Number(params.speed_mm_s);
    const thk = Number(params.thickness_mm);
    const t0 = Number(params.preheat_c);
    const eta = Number(eff);
    const k = Number(material.k_w_mk);
    const rc = Number(material.rho_c_j_m3k);
    const alp = Number(material.alpha_m2_s);
    const tm = Number(material.t_melt_c);
    const a1 = Number(material.a1_c);
    const a3 = Number(material.a3_c);
    const tcg = Number(material.t_cghaz_c);

    if (v_val <= 0) errors.push(`Voltage must be strictly positive (entered ${v_val} V).`);
    if (i_val <= 0) errors.push(`Welding current must be strictly positive (entered ${i_val} A).`);
    if (spd <= 0) {
      errors.push(
        `Travel speed must be strictly positive (entered ${spd} mm/s). Zero travel speed causes division by zero in net heat input Hnet = ηVI/v.`
      );
    }
    if (thk <= 0) errors.push(`Plate thickness must be strictly positive (entered ${thk} mm).`);
    if (!(eta > 0 && eta <= 1.0)) errors.push(`Arc efficiency η must be in the range (0, 1.0] (entered ${eta}).`);
    if (k <= 0) errors.push(`Thermal conductivity k must be positive (entered ${k} W/m·K).`);
    if (rc <= 0) errors.push(`Volumetric heat capacity ρC must be positive (entered ${rc} J/m³·K).`);
    if (alp <= 0) errors.push(`Thermal diffusivity α must be positive (entered ${alp} m²/s).`);
    if (t0 < -50.0) errors.push(`Preheat / initial temperature (${t0} °C) is unrealistically low (< -50 °C).`);
    if (t0 >= a1) errors.push(`Preheat temperature (${t0} °C) must be strictly below A1 (${a1} °C) and Tm (${tm} °C).`);
    if (!(a1 < a3 && a3 < tcg && tcg < tm)) {
      errors.push(`Critical temperatures must satisfy A1 (${a1} °C) < A3 (${a3} °C) < CGHAZ (${tcg} °C) < Tm (${tm} °C).`);
    }
    const validModels = new Set(["AUTO", "THICK", "THIN", "3D", "2D"]);
    const mChoice = String(params.model_choice || "AUTO").trim().toUpperCase();
    if (!validModels.has(mChoice)) {
      errors.push(`Invalid thermal model '${params.model_choice}'. Choose one of: AUTO, THICK (3D), THIN (2D).`);
    }
    if (errors.length > 0) return { is_valid: false, errors, warnings };

    if (v_val < 5.0 || v_val > 60.0) warnings.push(`Unusual arc voltage (${v_val.toFixed(1)} V): typical arc welding voltages are 8–45 V.`);
    if (i_val < 10.0 || i_val > 1500.0) warnings.push(`Unusual welding current (${i_val.toFixed(1)} A): typical GTAW/SMAW currents are 30–500 A.`);
    if (spd < 0.3 || spd > 50.0) warnings.push(`Unusual travel speed (${spd.toFixed(2)} mm/s): typical manual/mechanized arc speeds are 1–15 mm/s.`);
    if (thk < 0.5 || thk > 200.0) warnings.push(`Unusual plate thickness (${thk.toFixed(2)} mm): verify units (mm) and model applicability.`);
    if (t0 >= 500.0) {
      warnings.push(
        `Preheat temperature (${t0.toFixed(1)} °C) is ≥ 500 °C: EN 1011-2 t8/5 equations are undefined because the plate cannot cool down to 500 °C.`
      );
    } else if (t0 > 350.0) {
      warnings.push(`High preheat temperature (${t0.toFixed(1)} °C): structural steels are rarely preheated above 300 °C.`);
    }

    const h_net_kj_mm = (eta * v_val * i_val) / (spd * 1000.0);
    if (h_net_kj_mm > 6.0) warnings.push(`Very high net heat input (${h_net_kj_mm.toFixed(2)} kJ/mm): typical arc welding is 0.2–4.5 kJ/mm.`);
    else if (h_net_kj_mm < 0.05) warnings.push(`Very low net heat input (${h_net_kj_mm.toFixed(3)} kJ/mm): weld pool may be negligible or lack fusion.`);

    const alphaImplied = k / rc;
    const relAlphaDiff = Math.abs(alp - alphaImplied) / alphaImplied;
    if (relAlphaDiff > 0.15) {
      warnings.push(
        `Material property consistency note: α = ${alp.toExponential(2)} m²/s differs by ${(relAlphaDiff * 100).toFixed(1)}% from k/(ρC) = ${alphaImplied.toExponential(2)} m²/s.`
      );
    }
    return { is_valid: true, errors, warnings };
  }

  function validateOptimizerInputs(target_t85_s, t85_tolerance_s, max_haz_mm, i_min, i_max, v_min, v_max) {
    const errors = [];
    const warnings = [];
    const fields = [
      ["Target t8/5 (s)", target_t85_s],
      ["t8/5 tolerance (s)", t85_tolerance_s],
      ["Maximum allowable HAZ width (mm)", max_haz_mm],
      ["Minimum current (A)", i_min],
      ["Maximum current (A)", i_max],
      ["Minimum travel speed (mm/s)", v_min],
      ["Maximum travel speed (mm/s)", v_max],
    ];
    for (const [label, val] of fields) {
      if (isMissingOrNaN(val)) errors.push(`Missing or non-numeric optimizer input: ${label}.`);
    }
    if (errors.length > 0) return { is_valid: false, errors, warnings };

    if (Number(target_t85_s) <= 0) errors.push("Target t8/5 must be strictly positive (s).");
    if (Number(t85_tolerance_s) <= 0) errors.push("t8/5 tolerance must be strictly positive (s).");
    if (Number(max_haz_mm) <= 0) errors.push("Maximum allowable HAZ width must be strictly positive (mm).");
    if (Number(i_min) <= 0 || Number(i_max) <= Number(i_min)) errors.push("Current search range must satisfy 0 < I_min < I_max (A).");
    if (Number(v_min) <= 0 || Number(v_max) <= Number(v_min)) errors.push("Travel speed search range must satisfy 0 < v_min < v_max (mm/s).");
    return { is_valid: errors.length === 0, errors, warnings };
  }

  // ---------------------------------------------------------------------------
  // 2.1 Net Heat Input
  // ---------------------------------------------------------------------------
  function calculateHeatInput(voltage_v, current_a, speed_mm_s, efficiency) {
    const q_gross_w = voltage_v * current_a;
    const q_net_w = efficiency * q_gross_w;
    const h_gross_j_mm = q_gross_w / speed_mm_s;
    const h_net_j_mm = q_net_w / speed_mm_s;
    return {
      q_gross_w,
      q_net_w,
      h_gross_j_mm,
      h_gross_kj_mm: h_gross_j_mm / 1000.0,
      h_net_j_mm,
      h_net_kj_mm: h_net_j_mm / 1000.0,
      h_net_j_m: h_net_j_mm * 1000.0,
    };
  }

  // ---------------------------------------------------------------------------
  // 2.6 t8/5 (EN 1011-2, Annex D) & Physical AUTO Selection
  // ---------------------------------------------------------------------------
  function t85Thick3D(q_kj_mm, preheat_c) {
    if (preheat_c >= 500.0) return NaN;
    return (6700.0 - 5.0 * preheat_c) * q_kj_mm * (1.0 / (500.0 - preheat_c) - 1.0 / (800.0 - preheat_c));
  }

  function t85Thin2D(q_kj_mm, thickness_mm, preheat_c) {
    if (preheat_c >= 500.0) return NaN;
    const ratio = q_kj_mm / thickness_mm;
    return (
      (4300.0 - 4.3 * preheat_c) *
      1e5 *
      (ratio * ratio) *
      (Math.pow(1.0 / (500.0 - preheat_c), 2) - Math.pow(1.0 / (800.0 - preheat_c), 2))
    );
  }

  function transitionThicknessMm(q_kj_mm, preheat_c) {
    if (preheat_c >= 500.0) return NaN;
    const num =
      (4300.0 - 4.3 * preheat_c) *
      1e5 *
      q_kj_mm *
      (Math.pow(1.0 / (500.0 - preheat_c), 2) - Math.pow(1.0 / (800.0 - preheat_c), 2));
    const den = (6700.0 - 5.0 * preheat_c) * (1.0 / (500.0 - preheat_c) - 1.0 / (800.0 - preheat_c));
    return Math.sqrt(num / den);
  }

  function relativePlateThicknessTau(thickness_mm, h_net_j_m, preheat_c, rho_c_j_m3k = 4.5e6, eval_temp_c = 550.0) {
    if (thickness_mm <= 0 || h_net_j_m <= 0 || eval_temp_c <= preheat_c) return NaN;
    const g_m = thickness_mm * 1e-3;
    return g_m * Math.sqrt((rho_c_j_m3k * (eval_temp_c - preheat_c)) / h_net_j_m);
  }

  function selectThermalModel(model_choice, thickness_mm, q_kj_mm, preheat_c, rho_c_j_m3k = 4.5e6) {
    const choice = String(model_choice || "AUTO").trim().toUpperCase();
    const h_net_j_m = q_kj_mm * 1e6;
    const d_trans = transitionThicknessMm(q_kj_mm, preheat_c);
    const tau = relativePlateThicknessTau(thickness_mm, h_net_j_m, preheat_c, rho_c_j_m3k);

    let recommended;
    if (Number.isFinite(d_trans)) {
      recommended = thickness_mm >= d_trans ? "3D" : "2D";
    } else {
      const tau_a1 = relativePlateThicknessTau(thickness_mm, h_net_j_m, preheat_c, rho_c_j_m3k, 727.0);
      recommended = Number.isNaN(tau_a1) || tau_a1 >= 0.75 ? "3D" : "2D";
    }

    let resolved, selection_mode;
    if (choice === "THICK" || choice === "3D") {
      resolved = "3D";
      selection_mode = "Manual (Thick Plate 3D)";
    } else if (choice === "THIN" || choice === "2D") {
      resolved = "2D";
      selection_mode = "Manual (Thin Plate 2D)";
    } else {
      resolved = recommended;
      selection_mode = `Auto → ${resolved === "3D" ? "Thick Plate (3D)" : "Thin Plate (2D)"}`;
    }

    let regime_description, is_intermediate;
    if (Number.isFinite(tau)) {
      if (tau >= 0.9) {
        regime_description = "Thick-plate (3D) heat-flow regime (τ ≥ 0.90)";
        is_intermediate = false;
      } else if (tau <= 0.6) {
        regime_description = "Thin-plate (2D) heat-flow regime (τ ≤ 0.60)";
        is_intermediate = false;
      } else {
        regime_description =
          "Intermediate transition regime (0.60 < τ < 0.90): plate exhibits mixed 2D/3D heat conduction; compare both thick- and thin-plate predictions.";
        is_intermediate = true;
      }
    } else {
      regime_description = "Preheat ≥ 550 °C: standard τ classification unavailable.";
      is_intermediate = false;
    }

    let mismatch_warning = "";
    if ((choice === "THICK" || choice === "3D") && recommended === "2D") {
      mismatch_warning = `Manual override note: Plate thickness (${thickness_mm.toFixed(1)} mm) is below the EN 1011-2 transition thickness (${d_trans.toFixed(1)} mm), so 2D thin-plate heat flow is physically more representative.`;
    } else if ((choice === "THIN" || choice === "2D") && recommended === "3D") {
      mismatch_warning = `Manual override note: Plate thickness (${thickness_mm.toFixed(1)} mm) exceeds the EN 1011-2 transition thickness (${d_trans.toFixed(1)} mm), so 3D thick-plate heat flow is physically more representative.`;
    }

    return {
      resolved_model: resolved,
      recommended_model: recommended,
      label: resolved === "3D" ? "Thick Plate (3D)" : "Thin Plate (2D)",
      selection_mode,
      d_trans_mm: d_trans,
      tau,
      regime_description,
      is_intermediate,
      mismatch_warning,
    };
  }

  function classifyT85Metallurgy(t85_s) {
    if (!Number.isFinite(t85_s)) {
      return {
        category: "Undefined (T0 ≥ 500 °C)",
        risk_level: "N/A",
        microstructure_note: "EN 1011-2 t8/5 is undefined when preheat T0 ≥ 500 °C.",
        action: "Reduce preheat below 500 °C to evaluate 800–500 °C cooling.",
      };
    }
    if (t85_s < 5.0) {
      return {
        category: "Rapid Cooling (High Hardening Risk)",
        risk_level: "HIGH",
        microstructure_note:
          "Fast cooling (t8/5 < 5 s) promotes martensite/lower bainite formation in the CGHAZ, raising hardness and hydrogen-induced cold-cracking susceptibility.",
        action: "Increase preheat temperature or increase net heat input (higher current / slower speed).",
      };
    }
    if (t85_s <= 25.0) {
      return {
        category: "Moderate / Target Cooling Window",
        risk_level: "MODERATE / ACCEPTABLE",
        microstructure_note:
          "Balanced cooling (5–25 s) typically favours acicular/polygonal ferrite and fine bainite in structural C-Mn steels with good strength–toughness balance.",
        action: "Verify against steel carbon equivalent (CE) and procedure qualification.",
      };
    }
    return {
      category: "Slow Cooling (Coarse-Grain Risk)",
      risk_level: "ELEVATED",
      microstructure_note:
        "Slow cooling (t8/5 > 25 s) extends residence time above A3, promoting austenite grain coarsening, wider HAZ, and potential reduction in HAZ impact toughness.",
      action: "Reduce net heat input (faster travel speed or lower current) or lower preheat.",
    };
  }

  // ---------------------------------------------------------------------------
  // 2.2 Rosenthal 3D & 2.3 Rosenthal 2D
  // ---------------------------------------------------------------------------
  function rosenthalThick3DPoint(xi_m, y_m, q_w, v_m_s, k_w_mk, alpha_m2_s, preheat_c, eps_m = 1e-4) {
    const r = Math.sqrt(xi_m * xi_m + y_m * y_m + eps_m * eps_m);
    const exponent = Math.max(-700.0, Math.min(0.0, (-v_m_s * (r + xi_m)) / (2.0 * alpha_m2_s)));
    return preheat_c + (q_w / (2.0 * Math.PI * k_w_mk * r)) * Math.exp(exponent);
  }

  function rosenthalThin2DPoint(xi_m, y_m, q_w, v_m_s, g_m, k_w_mk, alpha_m2_s, preheat_c, eps_m = 1e-4) {
    const r = Math.sqrt(xi_m * xi_m + y_m * y_m + eps_m * eps_m);
    const arg = Math.max((v_m_s * r) / (2.0 * alpha_m2_s), 1e-12);
    const exponent = Math.max(-700.0, Math.min(0.0, (-v_m_s * (r + xi_m)) / (2.0 * alpha_m2_s)));
    return preheat_c + (q_w / (2.0 * Math.PI * k_w_mk * g_m)) * Math.exp(exponent) * besselK0e(arg);
  }

  // ---------------------------------------------------------------------------
  // 2.4 Exact Peak Temperatures & Adams Equation
  // ---------------------------------------------------------------------------
  function peakTemp3DFromR(r_m, q_w, v_m_s, k_w_mk, alpha_m2_s, preheat_c) {
    const u = (v_m_s * r_m) / (2.0 * alpha_m2_s);
    const y_m = (r_m * Math.sqrt(1.0 + 2.0 * u)) / (1.0 + u);
    const xi_m = (-r_m * u) / (1.0 + u);
    const tp_c = preheat_c + (q_w / (2.0 * Math.PI * k_w_mk * r_m)) * Math.exp(-u / (1.0 + u));
    return [y_m, xi_m, tp_c];
  }

  function peakTemperature3D(y_m, q_w, v_m_s, k_w_mk, alpha_m2_s, preheat_c) {
    const y_abs = Math.max(Math.abs(y_m), 1e-7);
    const r_low = y_abs;
    let r_high = Math.max(y_abs * 2.0, (v_m_s * y_abs * y_abs) / (2.0 * alpha_m2_s) + y_abs * 2.0);
    while (peakTemp3DFromR(r_high, q_w, v_m_s, k_w_mk, alpha_m2_s, preheat_c)[0] < y_abs) {
      r_high *= 2.0;
    }
    const r_star = brentq((r) => peakTemp3DFromR(r, q_w, v_m_s, k_w_mk, alpha_m2_s, preheat_c)[0] - y_abs, r_low, r_high, 1e-12);
    const [, xi_peak, tp_c] = peakTemp3DFromR(r_star, q_w, v_m_s, k_w_mk, alpha_m2_s, preheat_c);
    return [tp_c, xi_peak];
  }

  function peakTemp2DFromU(u, q_w, v_m_s, g_m, k_w_mk, alpha_m2_s, preheat_c) {
    const k0e_val = besselK0e(u);
    const k1e_val = besselK1e(u);
    const cos_t = -Math.min(k0e_val / k1e_val, 1.0 - 1e-15);
    const sin_t = Math.sqrt(Math.max(1.0 - cos_t * cos_t, 0.0));
    const r_m = ((2.0 * alpha_m2_s) / v_m_s) * u;
    const y_m = r_m * sin_t;
    const xi_m = r_m * cos_t;
    const tp_c = preheat_c + (q_w / (2.0 * Math.PI * k_w_mk * g_m)) * Math.exp(-u * (1.0 + cos_t)) * k0e_val;
    return [y_m, xi_m, tp_c];
  }

  function peakTemperature2D(y_m, q_w, v_m_s, g_m, k_w_mk, alpha_m2_s, preheat_c) {
    const y_abs = Math.max(Math.abs(y_m), 1e-7);
    const u_low = 1e-10;
    let u_high = Math.max((v_m_s * y_abs) / (2.0 * alpha_m2_s), 1e-4);
    while (peakTemp2DFromU(u_high, q_w, v_m_s, g_m, k_w_mk, alpha_m2_s, preheat_c)[0] < y_abs) {
      u_high *= 2.0;
    }
    const u_star = brentq((u) => peakTemp2DFromU(u, q_w, v_m_s, g_m, k_w_mk, alpha_m2_s, preheat_c)[0] - y_abs, u_low, u_high, 1e-12);
    const [, xi_peak, tp_c] = peakTemp2DFromU(u_star, q_w, v_m_s, g_m, k_w_mk, alpha_m2_s, preheat_c);
    return [tp_c, xi_peak];
  }

  function adamsPeakTemperature(y_from_fb_mm, h_net_j_m, thickness_mm, rho_c_j_m3k, preheat_c, t_melt_c) {
    const y_m = Math.max(y_from_fb_mm * 1e-3, 0.0);
    const g_m = thickness_mm * 1e-3;
    const inv_dt = (4.13 * rho_c_j_m3k * g_m * y_m) / h_net_j_m + 1.0 / (t_melt_c - preheat_c);
    return preheat_c + 1.0 / inv_dt;
  }

  function adamsHazWidthMm(target_temp_c, h_net_j_m, thickness_mm, rho_c_j_m3k, preheat_c, t_melt_c) {
    if (target_temp_c <= preheat_c || target_temp_c >= t_melt_c) return 0.0;
    const g_m = thickness_mm * 1e-3;
    const y_m = (h_net_j_m / (4.13 * rho_c_j_m3k * g_m)) * (1.0 / (target_temp_c - preheat_c) - 1.0 / (t_melt_c - preheat_c));
    return Math.max(y_m * 1000.0, 0.0);
  }

  function findIsothermHalfWidthMm(target_temp_c, params, material = DEFAULT_MILD_STEEL, model = null) {
    if (target_temp_c <= params.preheat_c) return NaN;
    const eff = getEfficiency(params);
    const hi = calculateHeatInput(params.voltage_v, params.current_a, params.speed_mm_s, eff);
    const q_w = hi.q_net_w;
    const v_m_s = params.speed_mm_s * 1e-3;
    const g_m = params.thickness_mm * 1e-3;

    let resolved;
    if (!model) {
      resolved = selectThermalModel(params.model_choice, params.thickness_mm, hi.h_net_kj_mm, params.preheat_c, material.rho_c_j_m3k).resolved_model;
    } else {
      resolved = model.toUpperCase() === "3D" || model.toUpperCase() === "THICK" ? "3D" : "2D";
    }

    if (resolved === "3D") {
      const f_r = (r) => peakTemp3DFromR(r, q_w, v_m_s, material.k_w_mk, material.alpha_m2_s, params.preheat_c)[2] - target_temp_c;
      let r_low = 1e-7;
      while (f_r(r_low) < 0.0 && r_low > 1e-11) r_low *= 0.1;
      if (f_r(r_low) < 0.0) return 0.0;
      let r_high = 1e-3;
      while (f_r(r_high) > 0.0 && r_high < 10.0) r_high *= 2.0;
      if (f_r(r_high) > 0.0) return NaN;
      const r_star = brentq(f_r, r_low, r_high, 1e-11);
      return peakTemp3DFromR(r_star, q_w, v_m_s, material.k_w_mk, material.alpha_m2_s, params.preheat_c)[0] * 1000.0;
    }

    const f_u = (u) => peakTemp2DFromU(u, q_w, v_m_s, g_m, material.k_w_mk, material.alpha_m2_s, params.preheat_c)[2] - target_temp_c;
    const u_low = 1e-12;
    if (f_u(u_low) < 0.0) return 0.0;
    let u_high = 1e-2;
    while (f_u(u_high) > 0.0 && u_high < 1e6) u_high *= 2.0;
    if (f_u(u_high) > 0.0) return NaN;
    const u_star = brentq(f_u, u_low, u_high, 1e-11);
    return peakTemp2DFromU(u_star, q_w, v_m_s, g_m, material.k_w_mk, material.alpha_m2_s, params.preheat_c)[0] * 1000.0;
  }

  function predictWeldZones(params, material = DEFAULT_MILD_STEEL, model = null) {
    const eff = getEfficiency(params);
    const hi = calculateHeatInput(params.voltage_v, params.current_a, params.speed_mm_s, eff);
    const resolved = model
      ? model.toUpperCase() === "3D" || model.toUpperCase() === "THICK" ? "3D" : "2D"
      : selectThermalModel(params.model_choice, params.thickness_mm, hi.h_net_kj_mm, params.preheat_c, material.rho_c_j_m3k).resolved_model;

    const y_tm = findIsothermHalfWidthMm(material.t_melt_c, params, material, resolved);
    const y_cg = findIsothermHalfWidthMm(material.t_cghaz_c, params, material, resolved);
    const y_a3 = findIsothermHalfWidthMm(material.a3_c, params, material, resolved);
    const y_a1 = findIsothermHalfWidthMm(material.a1_c, params, material, resolved);
    const y_sc_ref = params.preheat_c < 500.0 ? findIsothermHalfWidthMm(500.0, params, material, resolved) : NaN;

    const adams_haz = adamsHazWidthMm(material.a1_c, hi.h_net_j_m, params.thickness_mm, material.rho_c_j_m3k, params.preheat_c, material.t_melt_c);
    const adams_cghaz = adamsHazWidthMm(material.t_cghaz_c, hi.h_net_j_m, params.thickness_mm, material.rho_c_j_m3k, params.preheat_c, material.t_melt_c);
    const adams_a3 = adamsHazWidthMm(material.a3_c, hi.h_net_j_m, params.thickness_mm, material.rho_c_j_m3k, params.preheat_c, material.t_melt_c);

    return {
      model: resolved,
      fz_half_width_mm: y_tm,
      fz_width_mm: 2.0 * y_tm,
      y_cghaz_mm: y_cg,
      y_fghaz_mm: y_a3,
      y_ichaz_mm: y_a1,
      y_schaz_500c_mm: y_sc_ref,
      haz_width_mm: Math.max(y_a1 - y_tm, 0.0),
      total_haz_span_mm: 2.0 * y_a1,
      cghaz_width_mm: Math.max(y_cg - y_tm, 0.0),
      fghaz_width_mm: Math.max(y_a3 - y_cg, 0.0),
      ichaz_width_mm: Math.max(y_a1 - y_a3, 0.0),
      schaz_500c_width_mm: Number.isFinite(y_sc_ref) ? Math.max(y_sc_ref - y_a1, 0.0) : NaN,
      adams_haz_width_mm: adams_haz,
      adams_cghaz_width_mm: adams_cghaz,
      adams_fghaz_width_mm: Math.max(adams_a3 - adams_cghaz, 0.0),
      adams_ichaz_width_mm: Math.max(adams_haz - adams_a3, 0.0),
    };
  }

  // ---------------------------------------------------------------------------
  // 2.5 Centreline Cooling Rates
  // ---------------------------------------------------------------------------
  function coolingRateThick3D(temp_c, preheat_c, h_net_j_m, k_w_mk = 40.0) {
    if (temp_c <= preheat_c) return 0.0;
    return (2.0 * Math.PI * k_w_mk * Math.pow(temp_c - preheat_c, 2)) / h_net_j_m;
  }

  function coolingRateThin2D(temp_c, preheat_c, h_net_j_m, thickness_mm, k_w_mk = 40.0, rho_c_j_m3k = 4.5e6) {
    if (temp_c <= preheat_c) return 0.0;
    const g_m = thickness_mm * 1e-3;
    return 2.0 * Math.PI * k_w_mk * rho_c_j_m3k * Math.pow(g_m / h_net_j_m, 2) * Math.pow(temp_c - preheat_c, 3);
  }

  function computeCoolingMetrics(params, material = DEFAULT_MILD_STEEL, model = null, eval_temp_c = 550.0) {
    const eff = getEfficiency(params);
    const hi = calculateHeatInput(params.voltage_v, params.current_a, params.speed_mm_s, eff);
    const sel = selectThermalModel(model || params.model_choice, params.thickness_mm, hi.h_net_kj_mm, params.preheat_c, material.rho_c_j_m3k);
    const resolved = sel.resolved_model;

    const cr_3d = coolingRateThick3D(eval_temp_c, params.preheat_c, hi.h_net_j_m, material.k_w_mk);
    const cr_2d = coolingRateThin2D(eval_temp_c, params.preheat_c, hi.h_net_j_m, params.thickness_mm, material.k_w_mk, material.rho_c_j_m3k);
    const cr_selected = resolved === "3D" ? cr_3d : cr_2d;

    const t85_3d = t85Thick3D(hi.h_net_kj_mm, params.preheat_c);
    const t85_2d = t85Thin2D(hi.h_net_kj_mm, params.thickness_mm, params.preheat_c);
    const t85_selected = resolved === "3D" ? t85_3d : t85_2d;

    return {
      resolved_model: resolved,
      model_label: sel.label,
      eval_temp_c,
      cooling_rate_3d_c_s: cr_3d,
      cooling_rate_2d_c_s: cr_2d,
      cooling_rate_selected_c_s: cr_selected,
      t85_3d_s: t85_3d,
      t85_2d_s: t85_2d,
      t85_selected_s: t85_selected,
      d_trans_mm: sel.d_trans_mm,
      tau: sel.tau,
      regime_description: sel.regime_description,
      metallurgy: classifyT85Metallurgy(t85_selected),
    };
  }

  // ---------------------------------------------------------------------------
  // 2D Temperature Grid (bit-for-bit antisymmetric y-grid about y = 0)
  // ---------------------------------------------------------------------------
  function computeTemperatureGrid(params, material = DEFAULT_MILD_STEEL, model = null, nx = 180, ny = 120, cap_temp_c = 2500.0) {
    const eff = getEfficiency(params);
    const hi = calculateHeatInput(params.voltage_v, params.current_a, params.speed_mm_s, eff);
    const sel = selectThermalModel(model || params.model_choice, params.thickness_mm, hi.h_net_kj_mm, params.preheat_c, material.rho_c_j_m3k);
    const resolved = sel.resolved_model;
    const zones = predictWeldZones(params, material, resolved);

    const y_ref = Number.isFinite(zones.y_ichaz_mm) ? Math.max(zones.y_ichaz_mm, 2.0) : 10.0;
    const y_lim = Math.max(Math.round(y_ref * 2.2 * 10) / 10, 6.0);
    const x_back = -Math.max(Math.round(y_lim * 3.5 * 10) / 10, 25.0);
    const x_front = Math.max(Math.round(y_lim * 0.9 * 10) / 10, 6.0);

    const x_mm = linspace(x_back, x_front, nx);
    const n_half = Math.max(Math.floor(ny / 2), 2);
    const y_pos = linspace(0.0, y_lim, n_half + 1);
    const y_mm = [];
    for (let i = n_half; i >= 1; i--) y_mm.push(-y_pos[i]);
    for (let i = 0; i <= n_half; i++) y_mm.push(y_pos[i]);

    const v_m_s = params.speed_mm_s * 1e-3;
    const g_m = params.thickness_mm * 1e-3;
    const T_c = new Array(y_mm.length);
    const T_raw_c = new Array(y_mm.length);

    for (let j = 0; j < y_mm.length; j++) {
      const ym = y_mm[j] * 1e-3;
      const rowDisp = new Array(nx);
      const rowRaw = new Array(nx);
      for (let i = 0; i < nx; i++) {
        const xm = x_mm[i] * 1e-3;
        const t =
          resolved === "3D"
            ? rosenthalThick3DPoint(xm, ym, hi.q_net_w, v_m_s, material.k_w_mk, material.alpha_m2_s, params.preheat_c)
            : rosenthalThin2DPoint(xm, ym, hi.q_net_w, v_m_s, g_m, material.k_w_mk, material.alpha_m2_s, params.preheat_c);
        rowRaw[i] = t;
        rowDisp[i] = Math.max(params.preheat_c, Math.min(cap_temp_c, t));
      }
      T_raw_c[j] = rowRaw;
      T_c[j] = rowDisp;
    }

    return { x_mm, y_mm, T_c, T_raw_c, resolved_model: resolved, model_label: sel.label, zones };
  }

  // ---------------------------------------------------------------------------
  // Thermal Cycles T(t) at fixed transverse distances y (t = -xi / v)
  // ---------------------------------------------------------------------------
  function interpDescending(target, yArr, xArr) {
    // yArr is strictly descending (cooling branch); find linear interpolated x where y == target
    for (let i = 0; i < yArr.length - 1; i++) {
      const y0 = yArr[i];
      const y1 = yArr[i + 1];
      if ((y0 >= target && y1 <= target) || (y0 <= target && y1 >= target)) {
        if (y0 === y1) return xArr[i];
        const frac = (target - y0) / (y1 - y0);
        return xArr[i] + frac * (xArr[i + 1] - xArr[i]);
      }
    }
    return NaN;
  }

  function computeThermalCycles(distances_mm, params, material = DEFAULT_MILD_STEEL, model = null, t_min_s = -5.0, t_max_s = null, n_points = 400) {
    const eff = getEfficiency(params);
    const hi = calculateHeatInput(params.voltage_v, params.current_a, params.speed_mm_s, eff);
    const sel = selectThermalModel(model || params.model_choice, params.thickness_mm, hi.h_net_kj_mm, params.preheat_c, material.rho_c_j_m3k);
    const resolved = sel.resolved_model;
    const v_m_s = params.speed_mm_s * 1e-3;
    const g_m = params.thickness_mm * 1e-3;

    let t_end;
    if (t_max_s === null || t_max_s === undefined) {
      const t85_est = resolved === "3D" ? t85Thick3D(hi.h_net_kj_mm, params.preheat_c) : t85Thin2D(hi.h_net_kj_mm, params.thickness_mm, params.preheat_c);
      t_end = Math.min(Math.max(30.0, Number.isFinite(t85_est) ? t85_est * 4.0 : 40.0), 180.0);
    } else {
      t_end = Number(t_max_s);
    }

    const t_s = linspace(t_min_s, t_end, n_points);
    const cycles = [];

    for (const y_mm of distances_mm) {
      const y_m = Math.abs(Number(y_mm)) * 1e-3;
      const temp_c = new Array(n_points);
      let idx_peak = 0;
      let maxT = -Infinity;

      for (let i = 0; i < n_points; i++) {
        const xi_m = -v_m_s * t_s[i];
        const T =
          resolved === "3D"
            ? rosenthalThick3DPoint(xi_m, y_m, hi.q_net_w, v_m_s, material.k_w_mk, material.alpha_m2_s, params.preheat_c, 1e-4)
            : rosenthalThin2DPoint(xi_m, y_m, hi.q_net_w, v_m_s, g_m, material.k_w_mk, material.alpha_m2_s, params.preheat_c, 1e-4);
        temp_c[i] = T;
        if (T > maxT) {
          maxT = T;
          idx_peak = i;
        }
      }

      const [tp_exact, xi_peak] =
        resolved === "3D"
          ? peakTemperature3D(Math.max(y_m, 1e-4), hi.q_net_w, v_m_s, material.k_w_mk, material.alpha_m2_s, params.preheat_c)
          : peakTemperature2D(Math.max(y_m, 1e-4), hi.q_net_w, v_m_s, g_m, material.k_w_mk, material.alpha_m2_s, params.preheat_c);

      const t_peak_s = -xi_peak / v_m_s;
      let zone;
      if (tp_exact >= material.t_melt_c) zone = "Fusion Zone (FZ)";
      else if (tp_exact >= material.t_cghaz_c) zone = "Coarse-Grained HAZ (CGHAZ)";
      else if (tp_exact >= material.a3_c) zone = "Fine-Grained HAZ (FGHAZ)";
      else if (tp_exact >= material.a1_c) zone = "Intercritical HAZ (ICHAZ)";
      else zone = "Subcritical HAZ / Base Metal";

      let t85_cycle_s = NaN;
      if (temp_c[idx_peak] >= 800.0 && temp_c[n_points - 1] <= 500.0) {
        const cool_t = t_s.slice(idx_peak);
        const cool_T = temp_c.slice(idx_peak);
        const t800 = interpDescending(800.0, cool_T, cool_t);
        const t500 = interpDescending(500.0, cool_T, cool_t);
        if (Number.isFinite(t800) && Number.isFinite(t500)) {
          t85_cycle_s = Math.max(t500 - t800, 0.0);
        }
      }

      cycles.push({
        y_mm: Number(y_mm),
        t_s,
        temp_c,
        peak_temp_c: tp_exact,
        t_peak_s,
        idx_peak,
        zone,
        t85_cycle_s,
      });
    }

    return { resolved_model: resolved, model_label: sel.label, t_s, cycles };
  }

  // ---------------------------------------------------------------------------
  // Master Simulation Runner
  // ---------------------------------------------------------------------------
  function runSimulation(params, material = DEFAULT_MILD_STEEL, eval_temp_c = 550.0) {
    const validation = validateWeldingInputs(params, material);
    if (!validation.is_valid) return { ok: false, validation };

    const eff = getEfficiency(params);
    const hi = calculateHeatInput(params.voltage_v, params.current_a, params.speed_mm_s, eff);
    const sel = selectThermalModel(params.model_choice, params.thickness_mm, hi.h_net_kj_mm, params.preheat_c, material.rho_c_j_m3k);
    const resolved = sel.resolved_model;
    const zones = predictWeldZones(params, material, resolved);
    const cooling = computeCoolingMetrics(params, material, resolved, eval_temp_c);
    const other = resolved === "3D" ? "2D" : "3D";
    const zones_alt = predictWeldZones(params, material, other);

    return {
      ok: true,
      validation,
      params: { ...params, efficiency: eff },
      material,
      heat_input: hi,
      model_selection: sel,
      zones,
      zones_alt,
      cooling,
    };
  }

  // ---------------------------------------------------------------------------
  // Procedure Optimizer (Output 7 — matches app/optimizer.py)
  // ---------------------------------------------------------------------------
  function runProcedureOptimizer(
    baseParams,
    target_t85_s,
    t85_tolerance_s,
    max_haz_mm,
    current_min_a,
    current_max_a,
    speed_min_mm_s,
    speed_max_mm_s,
    material = DEFAULT_MILD_STEEL,
    n_current = 20,
    n_speed = 20,
    top_n = 10
  ) {
    const optVal = validateOptimizerInputs(target_t85_s, t85_tolerance_s, max_haz_mm, current_min_a, current_max_a, speed_min_mm_s, speed_max_mm_s);
    const baseVal = validateWeldingInputs(baseParams, material);
    const errors = [...baseVal.errors, ...optVal.errors];
    const warnings = [...baseVal.warnings, ...optVal.warnings];
    if (Number(baseParams.preheat_c) >= 500.0) {
      errors.push("Optimizer requires preheat T0 < 500 °C because EN 1011-2 t8/5 is undefined for T0 ≥ 500 °C.");
    }
    if (errors.length > 0) return { ok: false, validation: { is_valid: false, errors, warnings } };

    const currents = linspace(Number(current_min_a), Number(current_max_a), n_current);
    const speeds = linspace(Number(speed_min_mm_s), Number(speed_max_mm_s), n_speed);
    const eff = getEfficiency(baseParams);

    const t85_grid = [];
    const haz_grid = [];
    const fz_grid = [];
    const feasible_grid = [];
    const rows = [];

    for (let iv = 0; iv < speeds.length; iv++) {
      const spd = speeds[iv];
      const t85Row = [];
      const hazRow = [];
      const fzRow = [];
      const feasRow = [];

      for (let ic = 0; ic < currents.length; ic++) {
        const curr = currents[ic];
        const p = { ...baseParams, current_a: curr, speed_mm_s: spd };
        const hi = calculateHeatInput(p.voltage_v, p.current_a, p.speed_mm_s, eff);
        const q_kj = hi.h_net_kj_mm;
        const sel = selectThermalModel(p.model_choice, p.thickness_mm, q_kj, p.preheat_c, material.rho_c_j_m3k);
        const resolved = sel.resolved_model;
        const t85_val = resolved === "3D" ? t85Thick3D(q_kj, p.preheat_c) : t85Thin2D(q_kj, p.thickness_mm, p.preheat_c);
        const zones = predictWeldZones(p, material, resolved);
        const haz_w = zones.haz_width_mm;
        const fz_w = zones.fz_width_mm;

        t85Row.push(t85_val);
        hazRow.push(haz_w);
        fzRow.push(fz_w);

        const t85_ok = Number.isFinite(t85_val) && Math.abs(t85_val - target_t85_s) <= t85_tolerance_s;
        const haz_ok = Number.isFinite(haz_w) && haz_w <= max_haz_mm && fz_w > 0.1;
        const is_feas = t85_ok && haz_ok;
        feasRow.push(is_feas ? 1 : 0);

        if (is_feas) {
          const t85_err = Math.abs(t85_val - target_t85_s);
          const score = t85_err / Math.max(t85_tolerance_s, 1e-6) + 0.35 * (haz_w / max_haz_mm);
          rows.push({
            process: p.process,
            efficiency_eta: Number(eff.toFixed(3)),
            voltage_v: Number(p.voltage_v.toFixed(2)),
            current_a: Number(curr.toFixed(1)),
            speed_mm_s: Number(spd.toFixed(2)),
            thickness_mm: Number(p.thickness_mm.toFixed(2)),
            preheat_c: Number(p.preheat_c.toFixed(1)),
            model: resolved,
            net_heat_input_kj_mm: Number(q_kj.toFixed(3)),
            fz_width_mm: Number(fz_w.toFixed(2)),
            haz_width_mm: Number(haz_w.toFixed(2)),
            t85_s: Number(t85_val.toFixed(2)),
            t85_error_s: Number((t85_val - target_t85_s).toFixed(2)),
            score: Number(score.toFixed(4)),
          });
        }
      }
      t85_grid.push(t85Row);
      haz_grid.push(hazRow);
      fz_grid.push(fzRow);
      feasible_grid.push(feasRow);
    }

    rows.sort((a, b) => a.score - b.score || a.haz_width_mm - b.haz_width_mm);
    const recommended = rows.slice(0, top_n);

    return {
      ok: true,
      validation: { is_valid: true, errors, warnings },
      currents_a: currents,
      speeds_mm_s: speeds,
      t85_grid_s: t85_grid,
      haz_grid_mm: haz_grid,
      fz_grid_mm: fz_grid,
      feasible_grid,
      n_total: currents.length * speeds.length,
      n_feasible: rows.length,
      feasible_rows: rows,
      recommended_rows: recommended,
      best: recommended.length > 0 ? recommended[0] : null,
    };
  }

  function rowsToCsv(rows) {
    const cols = [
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
    ];
    const lines = [cols.join(",")];
    for (const r of rows) {
      lines.push(cols.map((c) => r[c]).join(","));
    }
    return lines.join("\n");
  }

  // ---------------------------------------------------------------------------
  // Mandatory Self-Checks (Part 6 of Manual)
  // ---------------------------------------------------------------------------
  function runMandatorySelfChecks(params, material = DEFAULT_MILD_STEEL) {
    const results = [];
    const eff = getEfficiency(params);
    const hi1 = calculateHeatInput(params.voltage_v, params.current_a, params.speed_mm_s, eff);
    const sel = selectThermalModel(params.model_choice, params.thickness_mm, hi1.h_net_kj_mm, params.preheat_c, material.rho_c_j_m3k);
    const m = sel.resolved_model;

    // TEST 1: Doubling current increases HAZ width (holding model fixed)
    const z1 = predictWeldZones(params, material, m);
    const z2 = predictWeldZones({ ...params, current_a: params.current_a * 2.0 }, material, m);
    const t1Pass = z2.haz_width_mm > z1.haz_width_mm;
    results.push({
      id: "TEST 1",
      name: "Doubling current increases HAZ width",
      passed: t1Pass,
      detail: `Model ${m}: HAZ at I = ${params.current_a.toFixed(0)} A is ${z1.haz_width_mm.toFixed(2)} mm → at I = ${(params.current_a * 2).toFixed(0)} A is ${z2.haz_width_mm.toFixed(2)} mm (+${(z2.haz_width_mm - z1.haz_width_mm).toFixed(2)} mm).`,
    });

    // TEST 2: Increasing preheat increases t8/5
    const t0Low = Math.min(params.preheat_c, 250.0);
    const t0High = Math.min(t0Low + 100.0, 400.0);
    const t85Low = m === "3D" ? t85Thick3D(hi1.h_net_kj_mm, t0Low) : t85Thin2D(hi1.h_net_kj_mm, params.thickness_mm, t0Low);
    const t85High = m === "3D" ? t85Thick3D(hi1.h_net_kj_mm, t0High) : t85Thin2D(hi1.h_net_kj_mm, params.thickness_mm, t0High);
    const t2Pass = Number.isFinite(t85Low) && Number.isFinite(t85High) && t85High > t85Low;
    results.push({
      id: "TEST 2",
      name: "Increasing preheat increases t8/5",
      passed: t2Pass,
      detail: `Model ${m}: t8/5 at T0 = ${t0Low.toFixed(0)} °C is ${t85Low.toFixed(2)} s → at T0 = ${t0High.toFixed(0)} °C is ${t85High.toFixed(2)} s (+${(t85High - t85Low).toFixed(2)} s).`,
    });

    // TEST 3: Temperature isotherms symmetric about y = 0
    const grid = computeTemperatureGrid(params, material, m, 60, 40);
    let maxAsym = 0.0;
    const ny = grid.y_mm.length;
    const nx = grid.x_mm.length;
    for (let j = 0; j < Math.floor(ny / 2); j++) {
      const opp = ny - 1 - j;
      for (let i = 0; i < nx; i++) {
        const diff = Math.abs(grid.T_raw_c[j][i] - grid.T_raw_c[opp][i]);
        if (diff > maxAsym) maxAsym = diff;
      }
    }
    const t3Pass = maxAsym < 1e-10;
    results.push({
      id: "TEST 3",
      name: "Isotherms symmetric about weld centreline (y = 0)",
      passed: t3Pass,
      detail: `Model ${m}: Max |T(ξ, +y) − T(ξ, −y)| across ${ny}×${nx} grid = ${maxAsym.toExponential(2)} °C (exact symmetry).`,
    });

    return results;
  }

  global.WeldCore = {
    PROCESS_EFFICIENCIES,
    PROCESS_DESCRIPTIONS,
    DEFAULT_MILD_STEEL,
    PRACTICE_CASES,
    besselK0e,
    besselK1e,
    getEfficiency,
    validateWeldingInputs,
    validateOptimizerInputs,
    calculateHeatInput,
    t85Thick3D,
    t85Thin2D,
    transitionThicknessMm,
    relativePlateThicknessTau,
    selectThermalModel,
    classifyT85Metallurgy,
    rosenthalThick3DPoint,
    rosenthalThin2DPoint,
    peakTemperature3D,
    peakTemperature2D,
    adamsPeakTemperature,
    adamsHazWidthMm,
    findIsothermHalfWidthMm,
    predictWeldZones,
    coolingRateThick3D,
    coolingRateThin2D,
    computeCoolingMetrics,
    computeTemperatureGrid,
    computeThermalCycles,
    runSimulation,
    runProcedureOptimizer,
    rowsToCsv,
    runMandatorySelfChecks,
  };
})(typeof window !== "undefined" ? window : globalThis);
