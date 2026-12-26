/**
 * Weld Thermal Simulator — Interactive Client-Side Controller (app.js)
 * Connects thermal-core.js to all 9 tabs, Plotly.js charts, HTML5 Canvas
 * Macrograph Metrology Lab (Output 5), Procedure Optimizer + CSV Export (Output 7),
 * Dark/Light Lab themes, and Beginner Guide explanations.
 */

(function () {
  "use strict";

  const C = window.WeldCore;

  // ---------------------------------------------------------------------------
  // Application State
  // ---------------------------------------------------------------------------
  const state = {
    darkMode: true,
    beginnerMode: true,
    activeTab: "tab-overview",
    modelChoice: "AUTO",
    lastSim: null,
    lastOpt: null,
    // Macrograph metrology state (all coordinates stored in ORIGINAL full-res px)
    macro: {
      img: null,
      imgName: "",
      mode: "scale", // "scale" | "fz" | "haz"
      calPts: [],
      fzPts: [],
      hazPts: [],
      hoverDisp: null,
      errorMsg: "",
    },
  };

  const PRESETS = {
    default_gtaw: { process: "GTAW", voltage_v: 12.0, current_a: 120.0, speed_mm_s: 2.0, thickness_mm: 10.0, preheat_c: 25.0, model_choice: "AUTO" },
    smaw_thick: { process: "SMAW", voltage_v: 24.0, current_a: 150.0, speed_mm_s: 3.0, thickness_mm: 16.0, preheat_c: 100.0, model_choice: "AUTO" },
    gtaw_thin: { process: "GTAW", voltage_v: 11.0, current_a: 140.0, speed_mm_s: 3.0, thickness_mm: 3.0, preheat_c: 25.0, model_choice: "AUTO" },
  };
  for (const pc of C.PRACTICE_CASES) {
    PRESETS[pc.case_id] = {
      process: pc.process,
      voltage_v: pc.voltage_v,
      current_a: pc.current_a,
      speed_mm_s: pc.speed_mm_s,
      thickness_mm: pc.thickness_mm,
      preheat_c: pc.preheat_c,
      model_choice: "AUTO",
    };
  }

  // ---------------------------------------------------------------------------
  // DOM Helpers
  // ---------------------------------------------------------------------------
  const $ = (id) => document.getElementById(id);

  function fmt(val, dec = 2, suffix = "") {
    if (val === null || val === undefined || !Number.isFinite(val)) return "N/A";
    return `${val.toFixed(dec)}${suffix}`;
  }

  function readParams() {
    const chkEta = $("chk-eta-override").checked;
    const rawEta = $("inp-eta-custom").value;
    return {
      process: $("inp-process").value,
      voltage_v: $("inp-voltage").value === "" ? NaN : Number($("inp-voltage").value),
      current_a: $("inp-current").value === "" ? NaN : Number($("inp-current").value),
      speed_mm_s: $("inp-speed").value === "" ? NaN : Number($("inp-speed").value),
      thickness_mm: $("inp-thickness").value === "" ? NaN : Number($("inp-thickness").value),
      preheat_c: $("inp-preheat").value === "" ? NaN : Number($("inp-preheat").value),
      model_choice: state.modelChoice,
      efficiency_override: chkEta ? (rawEta === "" ? NaN : Number(rawEta)) : null,
    };
  }

  function readMaterial() {
    const v = (id) => ($(id).value === "" ? NaN : Number($(id).value));
    return {
      name: "Mild Steel (Kou, 2003 / User)",
      k_w_mk: v("mat-k"),
      rho_c_j_m3k: v("mat-rhoc") * 1e6,
      alpha_m2_s: v("mat-alpha") * 1e-6,
      t_melt_c: v("mat-tm"),
      a1_c: v("mat-a1"),
      a3_c: v("mat-a3"),
      t_cghaz_c: v("mat-cghaz"),
      source: C.DEFAULT_MILD_STEEL.source,
    };
  }

  function applyPreset(key) {
    const p = PRESETS[key];
    if (!p) return;
    $("sel-preset").value = key;
    $("inp-process").value = p.process;
    $("chk-eta-override").checked = false;
    $("eta-override-wrap").style.display = "none";
    $("inp-eta-custom").value = C.PROCESS_EFFICIENCIES[p.process].toFixed(2);
    $("inp-voltage").value = p.voltage_v;
    $("inp-current").value = p.current_a;
    $("inp-speed").value = p.speed_mm_s;
    $("inp-thickness").value = p.thickness_mm;
    $("inp-preheat").value = p.preheat_c;
    setModelChoice(p.model_choice || "AUTO", false);
    runAndRenderAll();
  }

  function setModelChoice(choice, triggerRender = true) {
    state.modelChoice = choice;
    document.querySelectorAll("#model-radio-group .radio-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.model === choice);
    });
    if (triggerRender) runAndRenderAll();
  }

  // ---------------------------------------------------------------------------
  // Plotly Shared Lab Styling
  // ---------------------------------------------------------------------------
  function labLayoutBase() {
    const dark = state.darkMode;
    return {
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: dark ? "rgba(15, 23, 42, 0.68)" : "#FFFFFF",
      font: {
        family: "Inter, -apple-system, sans-serif",
        color: dark ? "#E2E8F0" : "#0F172A",
        size: 12,
      },
      hoverlabel: {
        bgcolor: dark ? "#0F172A" : "#FFFFFF",
        bordercolor: dark ? "#38BDF8" : "#0284C7",
        font: { family: "JetBrains Mono, monospace", size: 11.5, color: dark ? "#E2E8F0" : "#0F172A" },
      },
      legend: {
        bgcolor: "rgba(0,0,0,0)",
        font: { color: dark ? "#E2E8F0" : "#0F172A", size: 11 },
      },
    };
  }

  function axisStyle(title) {
    const dark = state.darkMode;
    return {
      title: title,
      gridcolor: dark ? "rgba(148, 163, 184, 0.16)" : "rgba(15, 23, 42, 0.10)",
      zerolinecolor: dark ? "rgba(148, 163, 184, 0.30)" : "rgba(15, 23, 42, 0.25)",
      linecolor: dark ? "rgba(148, 163, 184, 0.22)" : "rgba(15, 23, 42, 0.16)",
    };
  }

  // ---------------------------------------------------------------------------
  // Master Simulation Runner & UI Updater
  // ---------------------------------------------------------------------------
  function runAndRenderAll() {
    const params = readParams();
    const mat = readMaterial();
    const eff = C.getEfficiency(params);
    $("lbl-eta").textContent = Number.isFinite(eff) ? `η = ${eff.toFixed(2)}` : "η = ?";

    const sim = C.runSimulation(params, mat, Number($("inp-eval-temp").value) || 550.0);
    state.lastSim = sim;

    // Render validation errors & warnings
    const vBox = $("validation-container");
    let vHtml = "";
    if (sim.validation && sim.validation.errors.length > 0) {
      vHtml += `<div class="alert-box alert-error"><strong>Input Validation Error — Simulation Paused:</strong><ul style="margin:0.35rem 0 0 1.2rem;">${sim.validation.errors
        .map((e) => `<li>${e}</li>`)
        .join("")}</ul></div>`;
    }
    if (sim.validation && sim.validation.warnings.length > 0) {
      vHtml += `<div class="alert-box alert-warn"><strong>Engineering Advisory Warnings:</strong><ul style="margin:0.35rem 0 0 1.2rem;">${sim.validation.warnings
        .map((w) => `<li>${w}</li>`)
        .join("")}</ul></div>`;
    }
    vBox.innerHTML = vHtml;

    if (!sim.ok) {
      $("tele-hnet").textContent = "Hnet = INVALID INPUT";
      $("tele-t85").textContent = "CHECK VALIDATION";
      $("tele-t85").className = "tele-pill warn";
      return;
    }

    // Sync live preheat slider smoothly when preheat is in [0, 350]
    if (params.preheat_c >= 0 && params.preheat_c <= 350) {
      $("sld-preheat-live").value = params.preheat_c;
      $("lbl-preheat-live").textContent = `${params.preheat_c.toFixed(0)} °C`;
    }

    updateTelemetryBar(sim);
    renderOverview(sim);
    renderMacroComparison();
    renderActiveTabPlots();
  }

  function updateTelemetryBar(sim) {
    const { params, heat_input: hi, model_selection: sel, cooling } = sim;
    $("tele-process").textContent = `PROCESS: ${params.process} (η = ${params.efficiency.toFixed(2)})`;
    $("tele-hnet").textContent = `Hnet = ${hi.h_net_kj_mm.toFixed(3)} kJ/mm`;
    $("tele-model").textContent = `MODEL: ${sel.label}`;
    $("lbl-model-resolved").textContent = sel.selection_mode;

    const risk = cooling.metallurgy.risk_level;
    const t85Txt = Number.isFinite(cooling.t85_selected_s) ? `${cooling.t85_selected_s.toFixed(2)} s` : "N/A";
    $("tele-t85").textContent = `t8/5 = ${t85Txt} · RISK: ${risk}`;
    $("tele-t85").className =
      "tele-pill " + (risk === "HIGH" ? "warn" : risk === "MODERATE / ACCEPTABLE" ? "ok" : "accent");
  }

  // ---------------------------------------------------------------------------
  // TAB 1: Overview Dashboard (Output 2)
  // ---------------------------------------------------------------------------
  function renderOverview(sim) {
    const { params, material: mat, heat_input: hi, model_selection: sel, zones, zones_alt, cooling } = sim;

    $("kpi-hnet").textContent = `${hi.h_net_kj_mm.toFixed(3)} kJ/mm`;
    $("kpi-hnet-sub").textContent = `${hi.h_net_j_mm.toFixed(1)} J/mm`;

    $("kpi-hgross").textContent = `${hi.h_gross_kj_mm.toFixed(3)} kJ/mm`;
    $("kpi-hgross-sub").textContent = `η = ${params.efficiency.toFixed(2)} (${params.process})`;

    $("kpi-fz").textContent = `${zones.fz_width_mm.toFixed(2)} mm`;
    $("kpi-fz-sub").textContent = `Half-width = ${zones.fz_half_width_mm.toFixed(2)} mm`;

    $("kpi-haz").textContent = `${zones.haz_width_mm.toFixed(2)} mm`;
    $("kpi-haz-sub").textContent = `Total span = ${zones.total_haz_span_mm.toFixed(2)} mm`;

    $("kpi-model").textContent = sel.resolved_model === "3D" ? "3D (Thick)" : "2D (Thin)";
    $("kpi-model-sub").textContent = sel.selection_mode;

    $("kpi-t85").textContent = Number.isFinite(cooling.t85_selected_s) ? `${cooling.t85_selected_s.toFixed(2)} s` : "N/A";
    $("kpi-t85-sub").textContent = `Risk: ${cooling.metallurgy.risk_level}`;

    $("kpi-cr").textContent = `${cooling.cooling_rate_selected_c_s.toFixed(1)} °C/s`;
    $("kpi-cr-sub").textContent = `Model: ${sel.resolved_model}`;

    $("kpi-tm").textContent = `${mat.t_melt_c.toFixed(0)} °C`;
    $("kpi-tm-sub").textContent = `HAZ outer = ${mat.a1_c.toFixed(0)} °C`;

    // Conceptual Cross-Section SVG
    const dark = state.darkMode;
    const bg = dark ? "#0B1325" : "#F8FAFC";
    const plateFill = dark ? "#1E293B" : "#CBD5E1";
    const plateStroke = dark ? "#475569" : "#64748B";
    const txtMain = dark ? "#F1F5F9" : "#0F172A";
    const txtSub = dark ? "#94A3B8" : "#475569";
    const penText = sel.resolved_model === "2D" ? "Full-depth 2D line heat flow" : "Semi-elliptical 3D radial heat flow";

    $("conceptual-svg-card").innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.4rem;margin-bottom:0.55rem;">
        <strong style="font-family:'Space Grotesk',sans-serif;font-size:0.98rem;">Interactive Cross-Section Concept Map — ${params.process} (${sel.resolved_model} Regime, Plate d = ${params.thickness_mm.toFixed(1)} mm)</strong>
        <span class="mono" style="font-size:0.7rem;padding:0.18rem 0.55rem;border-radius:999px;background:rgba(249,115,22,0.15);border:1px solid rgba(249,115,22,0.45);color:var(--amber);">CONCEPTUAL ILLUSTRATION · LIVE MODEL WIDTHS</span>
      </div>
      <svg viewBox="0 0 860 218" style="width:100%;height:auto;display:block;border-radius:10px;" role="img" aria-label="Conceptual weld cross-section zones">
        <defs>
          <linearGradient id="arcG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#38BDF8" stop-opacity="0.95"/><stop offset="100%" stop-color="#F97316" stop-opacity="0.9"/></linearGradient>
          <radialGradient id="fzG" cx="50%" cy="20%" r="75%"><stop offset="0%" stop-color="#FEF08A"/><stop offset="45%" stop-color="#F97316"/><stop offset="100%" stop-color="#DC2626"/></radialGradient>
        </defs>
        <rect x="0" y="0" width="860" height="218" rx="10" fill="${bg}"/>
        <rect x="40" y="86" width="780" height="104" rx="4" fill="${plateFill}" stroke="${plateStroke}" stroke-width="1.5"/>
        <ellipse cx="430" cy="86" rx="225" ry="90" fill="#3B82F6" fill-opacity="0.28"/>
        <ellipse cx="430" cy="86" rx="178" ry="74" fill="#EAB308" fill-opacity="0.34"/>
        <ellipse cx="430" cy="86" rx="132" ry="57" fill="#F97316" fill-opacity="0.45"/>
        <ellipse cx="430" cy="86" rx="86" ry="40" fill="url(#fzG)" stroke="#FFFFFF" stroke-width="1.8"/>
        <rect x="0" y="0" width="860" height="86" fill="${bg}"/>
        <path d="M 344 86 Q 430 60 516 86 Z" fill="url(#fzG)" stroke="#FFFFFF" stroke-width="1.5"/>
        <polygon points="416,8 444,8 437,44 423,44" fill="#64748B" stroke="#CBD5E1" stroke-width="1.2"/>
        <polygon points="424,44 436,44 444,72 416,72" fill="url(#arcG)" opacity="0.92"/>
        <text x="454" y="28" fill="#38BDF8" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600">Welding Arc (${params.process})</text>
        <text x="454" y="44" fill="${txtSub}" font-family="Inter, sans-serif" font-size="10.5">${penText}</text>
        <text x="430" y="106" text-anchor="middle" fill="#FFFFFF" font-family="Space Grotesk, sans-serif" font-size="12" font-weight="700">FUSION ZONE</text>
        <text x="430" y="120" text-anchor="middle" fill="#FEF9C3" font-family="JetBrains Mono, monospace" font-size="10.5">Width = ${zones.fz_width_mm.toFixed(2)} mm</text>
        <line x1="538" y1="106" x2="665" y2="106" stroke="#F97316" stroke-width="1.3"/>
        <text x="672" y="110" fill="#EA580C" font-family="JetBrains Mono, monospace" font-size="10.5" font-weight="600">CGHAZ: ${zones.cghaz_width_mm.toFixed(2)} mm</text>
        <line x1="584" y1="126" x2="665" y2="126" stroke="#CA8A04" stroke-width="1.3"/>
        <text x="672" y="130" fill="#CA8A04" font-family="JetBrains Mono, monospace" font-size="10.5" font-weight="600">FGHAZ: ${zones.fghaz_width_mm.toFixed(2)} mm</text>
        <line x1="630" y1="146" x2="665" y2="146" stroke="#0284C7" stroke-width="1.3"/>
        <text x="672" y="150" fill="#0284C7" font-family="JetBrains Mono, monospace" font-size="10.5" font-weight="600">ICHAZ: ${zones.ichaz_width_mm.toFixed(2)} mm</text>
        <text x="58" y="114" fill="${txtMain}" font-family="Space Grotesk, sans-serif" font-size="11.5" font-weight="700">Unaffected Base Metal</text>
        <text x="58" y="130" fill="${txtSub}" font-family="Inter, sans-serif" font-size="10.5">Peak Temp &lt; A1 (${mat.a1_c.toFixed(0)} °C)</text>
        <text x="58" y="154" fill="#0284C7" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600">Total HAZ / side: ${zones.haz_width_mm.toFixed(2)} mm</text>
        <line x1="26" y1="86" x2="26" y2="190" stroke="${txtSub}" stroke-width="1.3"/>
        <line x1="21" y1="86" x2="31" y2="86" stroke="${txtSub}" stroke-width="1.3"/>
        <line x1="21" y1="190" x2="31" y2="190" stroke="${txtSub}" stroke-width="1.3"/>
        <text x="19" y="143" fill="${txtSub}" font-family="JetBrains Mono, monospace" font-size="9.5" transform="rotate(-90 19 143)" text-anchor="middle">d = ${params.thickness_mm.toFixed(1)} mm</text>
        <text x="430" y="208" text-anchor="middle" fill="${txtSub}" font-family="Inter, sans-serif" font-size="10">Schematic shows relative zone ordering outward from centreline; open Tab 2 &amp; Tab 4 for exact scaled Rosenthal plots.</text>
      </svg>`;

    // 3-Question Beginner Decoder
    const t85Str = Number.isFinite(cooling.t85_selected_s) ? `${cooling.t85_selected_s.toFixed(2)} s` : "N/A";
    $("overview-decoder").innerHTML = `
      <div class="decoder-card">
        <div class="decoder-q">1. What is this result?</div>
        <div class="decoder-a">Your <strong>${params.process}</strong> arc delivers <strong>${hi.h_net_kj_mm.toFixed(3)} kJ/mm</strong> of net heat, melting a <strong>${zones.fz_width_mm.toFixed(2)} mm</strong> wide Fusion Zone and creating a <strong>${zones.haz_width_mm.toFixed(2)} mm</strong> HAZ on each side.</div>
      </div>
      <div class="decoder-card">
        <div class="decoder-q">2. What does it mean?</div>
        <div class="decoder-a">At thickness <strong>${params.thickness_mm.toFixed(1)} mm</strong>, heat conducts primarily in <strong>${sel.label}</strong> mode. Cooling from 800 → 500 °C takes <strong>${t85Str}</strong> (${cooling.metallurgy.category}).</div>
      </div>
      <div class="decoder-card">
        <div class="decoder-q">3. Why does it matter?</div>
        <div class="decoder-a">Sound welds keep the HAZ narrow while avoiding ultra-fast cooling (<em>t</em><sub>8/5</sub> &lt; 5 s risks brittle martensite &amp; cold cracking) or overly slow cooling (&gt; 25 s coarsens grains).</div>
      </div>`;

    // Model selection diagnostics box
    const dTr = Number.isFinite(sel.d_trans_mm) ? `${sel.d_trans_mm.toFixed(2)} mm` : "N/A";
    const tauTxt = Number.isFinite(sel.tau) ? sel.tau.toFixed(3) : "N/A";
    $("regime-box").innerHTML = `
      <strong>Physical Regime Classification:</strong> ${sel.regime_description}<br/>
      <strong>EN 1011-2 Transition Thickness:</strong> d_trans = ${dTr} &nbsp;|&nbsp; <strong>Kou Relative Thickness:</strong> τ = ${tauTxt} (at 550 °C)
      ${sel.mismatch_warning ? `<br/><strong style="color:var(--amber);">${sel.mismatch_warning}</strong>` : ""}`;

    // 2D vs 3D table
    const actT85 = sel.resolved_model === "3D" ? cooling.t85_3d_s : cooling.t85_2d_s;
    const altT85 = sel.resolved_model === "3D" ? cooling.t85_2d_s : cooling.t85_3d_s;
    const actCR = sel.resolved_model === "3D" ? cooling.cooling_rate_3d_c_s : cooling.cooling_rate_2d_c_s;
    const altCR = sel.resolved_model === "3D" ? cooling.cooling_rate_2d_c_s : cooling.cooling_rate_3d_c_s;
    const ths = $("tbl-2d3d").querySelectorAll("thead th");
    ths[1].textContent = `Active (${sel.resolved_model})`;
    ths[2].textContent = `Alternative (${zones_alt.model})`;

    const cmpRows = [
      ["Fusion Zone Width (Full)", fmt(zones.fz_width_mm, 2), fmt(zones_alt.fz_width_mm, 2), "mm"],
      ["HAZ Width (Per Side, Tm → A1)", fmt(zones.haz_width_mm, 2), fmt(zones_alt.haz_width_mm, 2), "mm"],
      ["Adams 2D HAZ Width (Reference)", fmt(zones.adams_haz_width_mm, 2), fmt(zones_alt.adams_haz_width_mm, 2), "mm"],
      ["CGHAZ Width (Per Side)", fmt(zones.cghaz_width_mm, 2), fmt(zones_alt.cghaz_width_mm, 2), "mm"],
      ["EN 1011-2 Cooling Time t8/5", fmt(actT85, 2), fmt(altT85, 2), "s"],
      ["Centreline Cooling Rate |dT/dt|", fmt(actCR, 1), fmt(altCR, 1), "°C/s"],
    ];
    $("tbl-2d3d").querySelector("tbody").innerHTML = cmpRows
      .map((r) => `<tr><td>${r[0]}</td><td class="mono"><strong>${r[1]}</strong></td><td class="mono">${r[2]}</td><td class="mono">${r[3]}</td></tr>`)
      .join("");

    // Raw JSON readout
    $("raw-json-out").textContent = JSON.stringify(
      { heat_input: hi, model_selection: { resolved_model: sel.resolved_model, d_trans_mm: sel.d_trans_mm, tau: sel.tau }, zones, cooling },
      null,
      2
    );
  }

  // ---------------------------------------------------------------------------
  // TAB 2: 2D Temperature Contour Map (Output 1)
  // ---------------------------------------------------------------------------
  function renderHeatMap(sim) {
    if (typeof Plotly === "undefined") return;
    const mapChoice = $("sel-map-model").value;
    const modelArg = mapChoice === "ACTIVE" ? sim.model_selection.resolved_model : mapChoice;
    const grid = C.computeTemperatureGrid(sim.params, sim.material, modelArg, 170, 110);
    const dark = state.darkMode;
    const fontCol = dark ? "#E2E8F0" : "#0F172A";
    const tmCol = dark ? "#FFFFFF" : "#0F172A";

    const traces = [
      {
        type: "contour",
        x: grid.x_mm,
        y: grid.y_mm,
        z: grid.T_c,
        colorscale: "Inferno",
        ncontours: 24,
        contours: {
          coloring: "heatmap",
          showlabels: false,
          start: sim.params.preheat_c,
          end: Math.max(sim.material.t_melt_c + 200, 1800),
        },
        colorbar: {
          title: { text: "Temperature (°C)", side: "right", font: { color: fontCol } },
          tickfont: { color: fontCol },
        },
        hovertemplate: "ξ = %{x:.2f} mm<br>y = %{y:.2f} mm<br>T = %{z:.1f} °C<extra></extra>",
        name: "Temperature Field",
      },
      {
        type: "contour",
        x: grid.x_mm,
        y: grid.y_mm,
        z: grid.T_c,
        contours: { coloring: "none", start: sim.material.a1_c, end: sim.material.a1_c, size: 1, showlabels: true, labelfont: { size: 11, color: "#38BDF8" } },
        line: { color: "#38BDF8", width: 2.8, dash: "dash" },
        showscale: false,
        showlegend: true,
        name: `HAZ Boundary (A1 = ${sim.material.a1_c.toFixed(0)} °C)`,
        hoverinfo: "skip",
      },
      {
        type: "contour",
        x: grid.x_mm,
        y: grid.y_mm,
        z: grid.T_c,
        contours: { coloring: "none", start: sim.material.t_cghaz_c, end: sim.material.t_cghaz_c, size: 1, showlabels: false },
        line: { color: "#FACC15", width: 2.0, dash: "dot" },
        showscale: false,
        showlegend: true,
        name: `CGHAZ Limit (${sim.material.t_cghaz_c.toFixed(0)} °C)`,
        hoverinfo: "skip",
      },
      {
        type: "contour",
        x: grid.x_mm,
        y: grid.y_mm,
        z: grid.T_c,
        contours: { coloring: "none", start: sim.material.t_melt_c, end: sim.material.t_melt_c, size: 1, showlabels: true, labelfont: { size: 11, color: tmCol } },
        line: { color: tmCol, width: 3.0 },
        showscale: false,
        showlegend: true,
        name: `Fusion Boundary (Tm = ${sim.material.t_melt_c.toFixed(0)} °C)`,
        hoverinfo: "skip",
      },
      {
        type: "scatter",
        x: [0],
        y: [0],
        mode: "markers",
        marker: { symbol: "star", size: 13, color: "#22C55E", line: { color: "#FFFFFF", width: 1.2 } },
        name: "Moving Heat Source (0, 0)",
        hovertemplate: "Welding Arc Origin (0 mm, 0 mm)<extra></extra>",
      },
    ];

    const layout = {
      ...labLayoutBase(),
      title: {
        text: `2D Temperature Field — ${grid.model_label}<br><sup>${sim.params.process}: ${sim.params.current_a.toFixed(0)} A, ${sim.params.voltage_v.toFixed(1)} V, ${sim.params.speed_mm_s.toFixed(2)} mm/s</sup>`,
        font: { size: 13.5, family: "Space Grotesk, Inter, sans-serif" },
      },
      xaxis: axisStyle("Longitudinal Distance Relative to Arc, ξ (mm) [Arc moves → +ξ]"),
      yaxis: { ...axisStyle("Transverse Distance from Weld Centreline, y (mm)"), scaleanchor: "x", scaleratio: 1 },
      shapes: [{ type: "line", x0: grid.x_mm[0], x1: grid.x_mm[grid.x_mm.length - 1], y0: 0, y1: 0, line: { color: "rgba(255,255,255,0.45)", width: 1, dash: "dashdot" } }],
      legend: { orientation: "h", yanchor: "top", y: -0.18, xanchor: "left", x: 0 },
      height: 520,
      margin: { l: 60, r: 35, t: 55, b: 105 },
    };

    Plotly.react("plot-contour", traces, layout, { responsive: true });

    $("heatmap-decoder").innerHTML = `
      <div class="decoder-card"><div class="decoder-q">1. What is shown?</div><div class="decoder-a">A top-down infrared heatmap of the moving arc at (0, 0). The solid boundary is molten metal (≥ ${sim.material.t_melt_c.toFixed(0)} °C); the dashed cyan line is the outer HAZ edge (${sim.material.a1_c.toFixed(0)} °C).</div></div>
      <div class="decoder-card"><div class="decoder-q">2. Why the teardrop shape?</div><div class="decoder-a">As the arc advances right (+ξ), cold steel ahead compresses temperature lines steeply, while heated metal behind (−ξ) leaves a long cooling thermal tail.</div></div>
      <div class="decoder-card"><div class="decoder-q">3. Predicted contour span</div><div class="decoder-a">Active <strong>${grid.model_label}</strong> model predicts FZ width = <strong>${grid.zones.fz_width_mm.toFixed(2)} mm</strong> and per-side HAZ = <strong>${grid.zones.haz_width_mm.toFixed(2)} mm</strong> (outer span ${grid.zones.total_haz_span_mm.toFixed(2)} mm).</div></div>`;
  }

  // ---------------------------------------------------------------------------
  // TAB 3: Thermal Cycles T(t) (Output 3)
  // ---------------------------------------------------------------------------
  function renderThermalCycles(sim) {
    if (typeof Plotly === "undefined") return;
    const rawList = $("inp-cycle-y")
      .value.split(",")
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isFinite(n) && n >= 0);
    const dists = rawList.length > 0 ? rawList : [1.5, 2.5, 3.5, 5.0];
    const tMax = Math.max(10, Math.min(180, Number($("inp-cycle-tmax").value) || 30));

    const tc = C.computeThermalCycles(dists, sim.params, sim.material, sim.model_selection.resolved_model, -5.0, tMax, 380);
    const dark = state.darkMode;
    const palette = ["#FB7185", "#FB923C", "#FACC15", "#34D399", "#38BDF8", "#A78BFA", "#F472B6"];
    const traces = [];

    tc.cycles.forEach((cyc, idx) => {
      const col = palette[idx % palette.length];
      traces.push({
        type: "scatter",
        mode: "lines",
        x: cyc.t_s,
        y: cyc.temp_c,
        line: { color: col, width: 2.5 },
        name: `y = ${cyc.y_mm.toFixed(2)} mm (Tp = ${cyc.peak_temp_c.toFixed(0)} °C — ${cyc.zone})`,
        hovertemplate: `t = %{x:.2f} s<br>T = %{y:.1f} °C<extra>y = ${cyc.y_mm.toFixed(2)} mm</extra>`,
      });
      traces.push({
        type: "scatter",
        mode: "markers",
        x: [cyc.t_peak_s],
        y: [Math.min(cyc.peak_temp_c, sim.material.t_melt_c * 1.15)],
        marker: { color: col, size: 9, symbol: "diamond", line: { color: "#FFFFFF", width: 1.2 } },
        showlegend: false,
        hovertemplate: `Peak at y=${cyc.y_mm.toFixed(2)} mm: Tp=${cyc.peak_temp_c.toFixed(1)} °C at t=${cyc.t_peak_s.toFixed(2)} s<extra></extra>`,
      });
    });

    const shapes = [
      { type: "rect", xref: "paper", x0: 0, x1: 1, y0: 500, y1: 800, fillcolor: "rgba(56, 189, 248, 0.12)", line: { width: 0 } },
      { type: "line", x0: 0, x1: 0, y0: 0, y1: sim.material.t_melt_c * 1.18, line: { color: "rgba(148,163,184,0.6)", width: 1.3, dash: "dash" } },
    ];
    const annotations = [
      { x: 0.02, y: sim.material.t_melt_c * 1.12, xref: "x", yref: "y", xanchor: "left", showarrow: false, text: "Arc passes (t = 0 s) | ← Heating | Cooling →", font: { size: 10.5, color: dark ? "#CBD5E1" : "#475569" } },
      { x: 0.99, y: 515, xref: "paper", yref: "y", xanchor: "right", yanchor: "bottom", showarrow: false, text: "t8/5 Band (800 → 500 °C)", font: { size: 10.5, color: dark ? "#38BDF8" : "#0284C7" } },
    ];
    for (const [temp, lbl, col] of [
      [sim.material.t_melt_c, `Tm (${sim.material.t_melt_c.toFixed(0)} °C)`, dark ? "#F87171" : "#DC2626"],
      [sim.material.t_cghaz_c, `CGHAZ (${sim.material.t_cghaz_c.toFixed(0)} °C)`, dark ? "#FBBF24" : "#D97706"],
      [sim.material.a3_c, `A3 (${sim.material.a3_c.toFixed(0)} °C)`, dark ? "#C084FC" : "#7C3AED"],
      [sim.material.a1_c, `A1 (${sim.material.a1_c.toFixed(0)} °C)`, dark ? "#38BDF8" : "#0284C7"],
    ]) {
      shapes.push({ type: "line", xref: "paper", x0: 0, x1: 1, y0: temp, y1: temp, line: { color: col, width: 1.1, dash: "dot" } });
      annotations.push({ x: 0.99, y: temp, xref: "paper", yref: "y", xanchor: "right", yanchor: "bottom", showarrow: false, text: lbl, font: { size: 10, color: col } });
    }

    const layout = {
      ...labLayoutBase(),
      title: { text: `Weld Thermal Cycles T(t) — ${tc.model_label} (t = −ξ/v)`, font: { size: 13.5, family: "Space Grotesk, Inter, sans-serif" } },
      xaxis: { ...axisStyle("Time Relative to Arc Passage, t (s)"), range: [-5, tMax] },
      yaxis: { ...axisStyle("Temperature, T (°C)"), range: [Math.max(0, sim.params.preheat_c - 20), sim.material.t_melt_c * 1.18] },
      shapes,
      annotations,
      legend: { orientation: "h", yanchor: "top", y: -0.22, xanchor: "left", x: 0 },
      height: 500,
      margin: { l: 60, r: 25, t: 55, b: 135 },
    };

    Plotly.react("plot-cycles", traces, layout, { responsive: true });

    $("tbl-cycles").querySelector("tbody").innerHTML = tc.cycles
      .map(
        (c) => `<tr>
          <td class="mono">${c.y_mm.toFixed(2)}</td>
          <td class="mono"><strong>${c.peak_temp_c.toFixed(1)}</strong></td>
          <td class="mono">${c.t_peak_s.toFixed(2)}</td>
          <td>${c.zone}</td>
          <td class="mono">${Number.isFinite(c.t85_cycle_s) ? c.t85_cycle_s.toFixed(2) : "Peak < 800 °C"}</td>
        </tr>`
      )
      .join("");
  }

  // ---------------------------------------------------------------------------
  // TAB 4: HAZ Sub-Zone Map (Output 4)
  // ---------------------------------------------------------------------------
  function renderHazSubzones(sim) {
    if (typeof Plotly === "undefined") return;
    const { params, material: mat, heat_input: hi, zones } = sim;
    const resolved = zones.model;
    const y_fz = zones.fz_half_width_mm;
    const y_cg = zones.y_cghaz_mm;
    const y_fg = zones.y_fghaz_mm;
    const y_ic = zones.y_ichaz_mm;
    const y_end = Math.max(y_ic * 1.45, y_ic + 2.5);

    const nPts = 110;
    const y_vals = [];
    const tp_vals = [];
    const yStart = Math.max(y_fz * 0.4, 0.05);
    for (let i = 0; i < nPts; i++) {
      const y = yStart + ((y_end - yStart) * i) / (nPts - 1);
      y_vals.push(y);
      const [tp] =
        resolved === "3D"
          ? C.peakTemperature3D(y * 1e-3, hi.q_net_w, params.speed_mm_s * 1e-3, mat.k_w_mk, mat.alpha_m2_s, params.preheat_c)
          : C.peakTemperature2D(y * 1e-3, hi.q_net_w, params.speed_mm_s * 1e-3, params.thickness_mm * 1e-3, mat.k_w_mk, mat.alpha_m2_s, params.preheat_c);
      tp_vals.push(Math.min(tp, mat.t_melt_c * 1.22));
    }

    const y_adams_x = [];
    const tp_adams = [];
    const adamsSpan = Math.max(y_end - y_fz, 0.5);
    for (let i = 0; i < 80; i++) {
      const dFb = (adamsSpan * i) / 79;
      y_adams_x.push(y_fz + dFb);
      tp_adams.push(C.adamsPeakTemperature(dFb, hi.h_net_j_m, params.thickness_mm, mat.rho_c_j_m3k, params.preheat_c, mat.t_melt_c));
    }

    const dark = state.darkMode;
    const bands = [
      [0, y_fz, "rgba(239,68,68,0.22)", "#DC2626", "FZ", `≥ ${mat.t_melt_c.toFixed(0)} °C`],
      [y_fz, y_cg, "rgba(249,115,22,0.24)", "#EA580C", "CGHAZ", `${mat.t_cghaz_c.toFixed(0)}–${mat.t_melt_c.toFixed(0)} °C`],
      [y_cg, y_fg, "rgba(234,179,8,0.22)", "#CA8A04", "FGHAZ", `${mat.a3_c.toFixed(0)}–${mat.t_cghaz_c.toFixed(0)} °C`],
      [y_fg, y_ic, "rgba(56,189,248,0.22)", "#2563EB", "ICHAZ", `${mat.a1_c.toFixed(0)}–${mat.a3_c.toFixed(0)} °C`],
      [y_ic, y_end, "rgba(100,116,139,0.18)", "#475569", "SCHAZ/BM", `< ${mat.a1_c.toFixed(0)} °C`],
    ];

    const traces = [
      {
        type: "scatter",
        mode: "lines",
        x: y_vals,
        y: tp_vals,
        yaxis: "y",
        line: { color: dark ? "#F8FAFC" : "#0F172A", width: 3.0 },
        name: `Rosenthal ${resolved} Peak Temp Tp(y)`,
        hovertemplate: "y = %{x:.2f} mm<br>Tp = %{y:.1f} °C<extra></extra>",
      },
      {
        type: "scatter",
        mode: "lines",
        x: y_adams_x,
        y: tp_adams,
        yaxis: "y",
        line: { color: dark ? "#2DD4BF" : "#0D9488", width: 2.3, dash: "dash" },
        name: "Adams 2D Tp(Y) (from Fusion Boundary)",
        hovertemplate: "y = %{x:.2f} mm<br>Adams Tp = %{y:.1f} °C<extra></extra>",
      },
    ];

    const shapes = [];
    for (const [x0, x1, fill, solid, name, trange] of bands) {
      shapes.push({ type: "rect", x0, x1, y0: params.preheat_c, y1: mat.t_melt_c * 1.15, yref: "y", fillcolor: fill, line: { width: 0 } });
      traces.push({
        type: "bar",
        orientation: "h",
        x: [Math.max(x1 - x0, 0.01)],
        y: ["Zones"],
        base: [x0],
        yaxis: "y2",
        marker: { color: solid, line: { color: "#FFFFFF", width: 1.1 } },
        name: `${name} (${trange}): ${(x1 - x0).toFixed(2)} mm`,
        text: `<b>${name}</b><br>${(x1 - x0).toFixed(2)} mm`,
        textposition: "inside",
        insidetextanchor: "middle",
        textfont: { color: "#FFFFFF", size: 10.5 },
        hovertemplate: `<b>${name}</b> (${trange})<br>Span: ${x0.toFixed(2)}–${x1.toFixed(2)} mm<br>Width: ${(x1 - x0).toFixed(2)} mm<extra></extra>`,
      });
    }

    const layout = {
      ...labLayoutBase(),
      title: { text: `Peak Temperature Profile Tp(y) & Cross-Sectional HAZ Sub-Zone Strip (${resolved})`, font: { size: 13.5, family: "Space Grotesk, Inter, sans-serif" } },
      xaxis: { ...axisStyle("Transverse Distance from Weld Centreline, y (mm)"), range: [0, y_end] },
      yaxis: { ...axisStyle("Peak Temperature, Tp (°C)"), domain: [0.36, 1.0], range: [params.preheat_c, mat.t_melt_c * 1.15] },
      yaxis2: { domain: [0.0, 0.20], showticklabels: false, showgrid: false },
      barmode: "overlay",
      shapes,
      legend: { orientation: "h", yanchor: "top", y: -0.18, xanchor: "left", x: 0 },
      height: 540,
      margin: { l: 60, r: 25, t: 55, b: 125 },
    };

    Plotly.react("plot-haz", traces, layout, { responsive: true });

    const rows = [
      ["Fusion Zone (FZ — Half-Width)", `≥ ${mat.t_melt_c.toFixed(0)}`, `0.00 – ${y_fz.toFixed(2)}`, y_fz.toFixed(2), "— (Starts at FB)"],
      ["Coarse-Grained HAZ (CGHAZ)", `${mat.t_cghaz_c.toFixed(0)} – ${mat.t_melt_c.toFixed(0)}`, `${y_fz.toFixed(2)} – ${y_cg.toFixed(2)}`, zones.cghaz_width_mm.toFixed(2), zones.adams_cghaz_width_mm.toFixed(2)],
      ["Fine-Grained HAZ (FGHAZ)", `${mat.a3_c.toFixed(0)} – ${mat.t_cghaz_c.toFixed(0)}`, `${y_cg.toFixed(2)} – ${y_fg.toFixed(2)}`, zones.fghaz_width_mm.toFixed(2), zones.adams_fghaz_width_mm.toFixed(2)],
      ["Intercritical HAZ (ICHAZ)", `${mat.a1_c.toFixed(0)} – ${mat.a3_c.toFixed(0)}`, `${y_fg.toFixed(2)} – ${y_ic.toFixed(2)}`, zones.ichaz_width_mm.toFixed(2), zones.adams_ichaz_width_mm.toFixed(2)],
      ["Total HAZ (Per Side, Tm → A1)", `${mat.a1_c.toFixed(0)} – ${mat.t_melt_c.toFixed(0)}`, `${y_fz.toFixed(2)} – ${y_ic.toFixed(2)}`, `<strong>${zones.haz_width_mm.toFixed(2)}</strong>`, `<strong>${zones.adams_haz_width_mm.toFixed(2)}</strong>`],
      ["Subcritical HAZ (500 °C → A1)", `500 – ${mat.a1_c.toFixed(0)}`, Number.isFinite(zones.y_schaz_500c_mm) ? `${y_ic.toFixed(2)} – ${zones.y_schaz_500c_mm.toFixed(2)}` : "N/A", fmt(zones.schaz_500c_width_mm, 2), "—"],
    ];
    $("tbl-haz").querySelector("tbody").innerHTML = rows
      .map((r) => `<tr><td>${r[0]}</td><td class="mono">${r[1]}</td><td class="mono">${r[2]}</td><td class="mono">${r[3]}</td><td class="mono">${r[4]}</td></tr>`)
      .join("");
  }

  // ---------------------------------------------------------------------------
  // TAB 5: HTML5 Canvas Weld Macrograph Calibration & Measurement (Output 5)
  // ---------------------------------------------------------------------------
  function dist2D(p1, p2) {
    return Math.hypot(p2[0] - p1[0], p2[1] - p1[1]);
  }

  function getCalibration() {
    const knownMm = Number($("inp-ruler-mm").value);
    if (state.macro.calPts.length < 2) return { cal: null, err: null };
    if (!Number.isFinite(knownMm) || knownMm <= 0) {
      return { cal: null, err: "Known ruler distance must be strictly positive (mm)." };
    }
    const px = dist2D(state.macro.calPts[0], state.macro.calPts[1]);
    if (px < 2.0) {
      return { cal: null, err: "The two calibration clicks are too close (< 2 pixels). Clear scale and click two separated ruler endpoints." };
    }
    return { cal: { knownMm, pxDist: px, pxPerMm: px / knownMm }, err: null };
  }

  function renderMacroStepper() {
    const hasImg = !!state.macro.img;
    const { cal } = getCalibration();
    const hasCal = !!cal;
    const hasFz = hasCal && state.macro.fzPts.length === 2;
    const hasHaz = hasCal && state.macro.hazPts.length === 2;
    const hasSim = !!(state.lastSim && state.lastSim.ok);
    const steps = [
      ["01", "Upload", "Load JPG/PNG", hasImg],
      ["02", "Inspect", "Verify ruler", hasImg],
      ["03", "Calibrate", "2 ruler clicks", hasCal],
      ["04", "Measure FZ", "2 FZ clicks", hasFz],
      ["05", "Measure HAZ", "2 HAZ clicks", hasHaz],
      ["06", "Compare", "Meas vs Pred", hasCal && (hasFz || hasHaz) && hasSim],
    ];
    const firstTodo = steps.findIndex((s) => !s[3]);
    $("macro-stepper").innerHTML = steps
      .map(([num, title, desc, done], idx) => {
        const cls = done ? "done" : idx === firstTodo ? "active" : "";
        const tag = done ? "DONE" : idx === firstTodo ? "NEXT" : "WAIT";
        return `<div class="step-tile ${cls}"><div class="step-tile-tag">Step ${num} · ${tag}</div><div class="step-tile-title">${title}</div><div class="step-tile-desc">${desc}</div></div>`;
      })
      .join("");
  }

  function updateMacroToolbar() {
    document.querySelectorAll(".mode-btn").forEach((btn) => {
      const m = btn.dataset.mode;
      btn.classList.toggle("active", m === state.macro.mode);
      if (m === "scale") btn.textContent = `Step 3: Ruler Scale (${state.macro.calPts.length}/2)`;
      if (m === "fz") btn.textContent = `Step 4: Fusion Zone (${state.macro.fzPts.length}/2)`;
      if (m === "haz") btn.textContent = `Step 5: HAZ Width (${state.macro.hazPts.length}/2)`;
    });
    const { cal, err } = getCalibration();
    if (cal) {
      $("lbl-scale-status").textContent = `Scale: ${cal.pxPerMm.toFixed(2)} px/mm (${cal.knownMm.toFixed(2)} mm = ${cal.pxDist.toFixed(1)} px)`;
    } else {
      $("lbl-scale-status").textContent = "Scale: Not calibrated";
    }
    const alertMsg = state.macro.errorMsg || err || "";
    $("macro-alert").innerHTML = alertMsg ? `<div class="alert-box alert-warn">${alertMsg}</div>` : "";
  }

  function drawMacroCanvas() {
    const canvas = $("macro-canvas");
    const ctx = canvas.getContext("2d");
    const img = state.macro.img;

    if (!img) {
      canvas.width = 720;
      canvas.height = 300;
      ctx.fillStyle = "#0B1325";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.strokeStyle = "rgba(56,189,248,0.35)";
      ctx.setLineDash([6, 6]);
      ctx.strokeRect(20, 20, canvas.width - 40, canvas.height - 40);
      ctx.setLineDash([]);
      ctx.fillStyle = "#94A3B8";
      ctx.font = "600 15px Space Grotesk, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("Upload a JPG/PNG Etched Weld Cross-Section or Select Practice Case PC01–PC04 Above", canvas.width / 2, canvas.height / 2 - 6);
      ctx.font = "12px Inter, sans-serif";
      ctx.fillText("Step 3: 2 clicks on ruler → Step 4: 2 clicks across FZ → Step 5: 2 clicks across HAZ", canvas.width / 2, canvas.height / 2 + 20);
      renderMacroStepper();
      updateMacroToolbar();
      renderMacroComparison();
      return;
    }

    const dispW = Number($("inp-macro-zoom").value) || 720;
    const scale = dispW / img.naturalWidth;
    const dispH = Math.max(120, Math.round(img.naturalHeight * scale));
    canvas.width = dispW;
    canvas.height = dispH;
    ctx.drawImage(img, 0, 0, dispW, dispH);

    const { cal } = getCalibration();
    const toDisp = (p) => [p[0] * scale, p[1] * scale];

    function drawSegment(pts, color, tag, label) {
      if (!pts.length) return;
      const dPts = pts.map(toDisp);
      if (dPts.length >= 2) {
        ctx.beginPath();
        ctx.moveTo(dPts[0][0], dPts[0][1]);
        ctx.lineTo(dPts[1][0], dPts[1][1]);
        ctx.strokeStyle = "#000000";
        ctx.lineWidth = 5;
        ctx.stroke();
        ctx.strokeStyle = color;
        ctx.lineWidth = 2.8;
        ctx.stroke();

        if (label) {
          ctx.font = "700 12px JetBrains Mono, monospace";
          const tw = ctx.measureText(label).width;
          const pad = 5;
          let mx = (dPts[0][0] + dPts[1][0]) * 0.5 - tw / 2;
          let my = Math.min(dPts[0][1], dPts[1][1]) - 18;
          mx = Math.max(pad + 4, Math.min(mx, dispW - tw - pad - 4));
          my = Math.max(20, Math.min(my, dispH - 10));
          ctx.fillStyle = "rgba(15, 23, 42, 0.90)";
          ctx.strokeStyle = color;
          ctx.lineWidth = 1.3;
          ctx.fillRect(mx - pad, my - 13, tw + pad * 2, 18);
          ctx.strokeRect(mx - pad, my - 13, tw + pad * 2, 18);
          ctx.fillStyle = "#FFFFFF";
          ctx.textAlign = "left";
          ctx.fillText(label, mx, my);
        }
      }
      dPts.forEach(([x, y], idx) => {
        ctx.beginPath();
        ctx.arc(x, y, 6.5, 0, Math.PI * 2);
        ctx.fillStyle = "#FFFFFF";
        ctx.fill();
        ctx.beginPath();
        ctx.arc(x, y, 4.8, 0, Math.PI * 2);
        ctx.fillStyle = color;
        ctx.fill();
        ctx.strokeStyle = "#000000";
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.font = "700 11px JetBrains Mono, monospace";
        ctx.fillStyle = "#FFFFFF";
        ctx.textAlign = "left";
        ctx.fillText(`${tag}${idx + 1}`, x + 8, y - 6);
      });
    }

    const calLbl = cal ? `SCALE: ${cal.knownMm.toFixed(2)} mm (${cal.pxPerMm.toFixed(1)} px/mm)` : null;
    const fzMm = cal && state.macro.fzPts.length === 2 ? dist2D(state.macro.fzPts[0], state.macro.fzPts[1]) / cal.pxPerMm : null;
    const hazMm = cal && state.macro.hazPts.length === 2 ? dist2D(state.macro.hazPts[0], state.macro.hazPts[1]) / cal.pxPerMm : null;

    drawSegment(state.macro.calPts, "#00C8FF", "S", calLbl);
    drawSegment(state.macro.fzPts, "#FF4B4B", "F", fzMm !== null ? `FZ: ${fzMm.toFixed(2)} mm` : null);
    drawSegment(state.macro.hazPts, "#FFC300", "H", hazMm !== null ? `HAZ: ${hazMm.toFixed(2)} mm` : null);

    $("macro-canvas-hint").textContent = `Loaded: ${state.macro.imgName} (${img.naturalWidth} × ${img.naturalHeight} px original) · Legend: Cyan = Scale | Red = Fusion Zone | Amber = HAZ`;
    renderMacroStepper();
    updateMacroToolbar();
    renderMacroComparison();
  }

  function renderMacroComparison() {
    const tbody = $("tbl-macro-compare").querySelector("tbody");
    const { cal } = getCalibration();
    const fzMeas = cal && state.macro.fzPts.length === 2 ? dist2D(state.macro.fzPts[0], state.macro.fzPts[1]) / cal.pxPerMm : null;
    const hazMeas = cal && state.macro.hazPts.length === 2 ? dist2D(state.macro.hazPts[0], state.macro.hazPts[1]) / cal.pxPerMm : null;
    const fzPred = state.lastSim && state.lastSim.ok ? state.lastSim.zones.fz_width_mm : null;
    const hazPred = state.lastSim && state.lastSim.ok ? state.lastSim.zones.haz_width_mm : null;

    function rowHtml(name, meas, pred) {
      const absDiff = meas !== null && pred !== null ? Math.abs(meas - pred) : null;
      const pct = meas !== null && pred !== null && pred > 0 ? ((meas - pred) / pred) * 100.0 : null;
      return `<tr>
        <td><strong>${name}</strong></td>
        <td class="mono">${meas !== null ? meas.toFixed(2) : "Not measured yet"}</td>
        <td class="mono">${pred !== null ? pred.toFixed(2) : "—"}</td>
        <td class="mono">${absDiff !== null ? absDiff.toFixed(2) : "—"}</td>
        <td class="mono">${pct !== null ? `${pct >= 0 ? "+" : ""}${pct.toFixed(1)}%` : "—"}</td>
      </tr>`;
    }
    tbody.innerHTML = rowHtml("Fusion Zone (FZ) Width", fzMeas, fzPred) + rowHtml("Heat-Affected Zone (HAZ) Width (per side)", hazMeas, hazPred);
  }

  function loadMacroImageUrl(url, name, knownMm = null) {
    state.macro.errorMsg = "";
    const img = new Image();
    img.onload = () => {
      state.macro.img = img;
      state.macro.imgName = name;
      state.macro.calPts = [];
      state.macro.fzPts = [];
      state.macro.hazPts = [];
      state.macro.mode = "scale";
      if (knownMm !== null) $("inp-ruler-mm").value = knownMm;
      drawMacroCanvas();
    };
    img.onerror = () => {
      state.macro.errorMsg = `Unable to load image "${name}". Please upload a valid JPG or PNG file.`;
      updateMacroToolbar();
    };
    img.src = url;
  }

  // ---------------------------------------------------------------------------
  // TAB 6: t8/5 & Cooling Rate (Output 6)
  // ---------------------------------------------------------------------------
  function renderCoolingTab(sim) {
    if (typeof Plotly === "undefined") return;
    const { params, material: mat, heat_input: hi, model_selection: sel, cooling } = sim;
    const evalTemp = Number($("inp-eval-temp").value) || 550.0;
    const m = cooling.metallurgy;

    const badge = $("cooling-risk-badge");
    badge.className = "alert-box " + (m.risk_level === "HIGH" ? "alert-error" : m.risk_level === "MODERATE / ACCEPTABLE" ? "alert-ok" : "alert-warn");
    badge.innerHTML = `<strong>[${m.risk_level}] ${m.category}</strong><br/>${m.microstructure_note}<br/><em>Recommended engineering action:</em> ${m.action}`;

    $("cool-t85-active").textContent = fmt(cooling.t85_selected_s, 2, " s");
    $("cool-model-tag").textContent = sel.label;
    $("cool-cr-active").textContent = fmt(cooling.cooling_rate_selected_c_s, 1, " °C/s");
    $("cool-eval-tag").textContent = `at ${evalTemp.toFixed(0)} °C (${sel.resolved_model})`;
    $("cool-t85-3d").textContent = fmt(cooling.t85_3d_s, 2, " s");
    $("cool-cr-3d").textContent = `|dT/dt| = ${cooling.cooling_rate_3d_c_s.toFixed(1)} °C/s`;
    $("cool-t85-2d").textContent = fmt(cooling.t85_2d_s, 2, " s");
    $("cool-cr-2d").textContent = `|dT/dt| = ${cooling.cooling_rate_2d_c_s.toFixed(1)} °C/s`;

    // Dual subplots: t8/5 vs T0 and |dT/dt| vs T0
    const t0Vals = [];
    const t85_3 = [], t85_2 = [], cr_3 = [], cr_2 = [];
    for (let t0 = 0; t0 <= 350; t0 += 5) {
      t0Vals.push(t0);
      t85_3.push(C.t85Thick3D(hi.h_net_kj_mm, t0));
      t85_2.push(C.t85Thin2D(hi.h_net_kj_mm, params.thickness_mm, t0));
      cr_3.push(C.coolingRateThick3D(evalTemp, t0, hi.h_net_j_m, mat.k_w_mk));
      cr_2.push(C.coolingRateThin2D(evalTemp, t0, hi.h_net_j_m, params.thickness_mm, mat.k_w_mk, mat.rho_c_j_m3k));
    }

    const dark = state.darkMode;
    const c3d = dark ? "#38BDF8" : "#2563EB";
    const c2d = dark ? "#FB923C" : "#EA580C";
    const mkCol = dark ? "#F8FAFC" : "#0F172A";
    const resolved = sel.resolved_model;

    const traces = [
      { type: "scatter", mode: "lines", x: t0Vals, y: t85_3, xaxis: "x", yaxis: "y", name: "t8/5 — 3D Thick Plate", line: { color: c3d, width: resolved === "3D" ? 3 : 1.7, dash: resolved === "3D" ? "solid" : "dash" } },
      { type: "scatter", mode: "lines", x: t0Vals, y: t85_2, xaxis: "x", yaxis: "y", name: "t8/5 — 2D Thin Plate", line: { color: c2d, width: resolved === "2D" ? 3 : 1.7, dash: resolved === "2D" ? "solid" : "dash" } },
      { type: "scatter", mode: "lines", x: t0Vals, y: cr_3, xaxis: "x2", yaxis: "y2", name: "|dT/dt| — 3D", showlegend: false, line: { color: c3d, width: resolved === "3D" ? 3 : 1.7, dash: resolved === "3D" ? "solid" : "dash" } },
      { type: "scatter", mode: "lines", x: t0Vals, y: cr_2, xaxis: "x2", yaxis: "y2", name: "|dT/dt| — 2D", showlegend: false, line: { color: c2d, width: resolved === "2D" ? 3 : 1.7, dash: resolved === "2D" ? "solid" : "dash" } },
    ];
    if (Number.isFinite(cooling.t85_selected_s)) {
      traces.push({
        type: "scatter",
        mode: "markers+text",
        x: [params.preheat_c],
        y: [cooling.t85_selected_s],
        xaxis: "x",
        yaxis: "y",
        marker: { size: 12, color: mkCol, symbol: "diamond", line: { color: "#38BDF8", width: 1.5 } },
        text: [` ${cooling.t85_selected_s.toFixed(1)} s`],
        textposition: params.preheat_c < 100 ? "top right" : "top left",
        textfont: { color: mkCol, size: 11.5 },
        name: `Active (${resolved})`,
      });
    }
    if (Number.isFinite(cooling.cooling_rate_selected_c_s)) {
      traces.push({
        type: "scatter",
        mode: "markers+text",
        x: [params.preheat_c],
        y: [cooling.cooling_rate_selected_c_s],
        xaxis: "x2",
        yaxis: "y2",
        marker: { size: 12, color: mkCol, symbol: "diamond", line: { color: "#38BDF8", width: 1.5 } },
        text: [` ${cooling.cooling_rate_selected_c_s.toFixed(1)} °C/s`],
        textposition: "top right",
        textfont: { color: mkCol, size: 11.5 },
        showlegend: false,
      });
    }

    const layout = {
      ...labLayoutBase(),
      grid: { rows: 1, columns: 2, pattern: "independent" },
      xaxis: { ...axisStyle("Preheat Temperature, T0 (°C)"), domain: [0, 0.46] },
      yaxis: axisStyle("t8/5 Cooling Time (s)"),
      xaxis2: { ...axisStyle("Preheat Temperature, T0 (°C)"), domain: [0.54, 1] },
      yaxis2: { ...axisStyle(`Cooling Rate |dT/dt| at ${evalTemp.toFixed(0)} °C (°C/s)`), anchor: "x2" },
      shapes: [
        { type: "rect", xref: "x", yref: "y", x0: 0, x1: 350, y0: 0, y1: 5, fillcolor: "rgba(239,68,68,0.13)", line: { width: 0 } },
        { type: "rect", xref: "x", yref: "y", x0: 0, x1: 350, y0: 5, y1: 25, fillcolor: "rgba(34,197,94,0.12)", line: { width: 0 } },
      ],
      legend: { orientation: "h", yanchor: "top", y: -0.2, xanchor: "left", x: 0 },
      height: 430,
      margin: { l: 55, r: 25, t: 35, b: 95 },
    };

    Plotly.react("plot-preheat", traces, layout, { responsive: true });
  }

  // ---------------------------------------------------------------------------
  // TAB 7: Procedure Optimizer (Output 7)
  // ---------------------------------------------------------------------------
  function renderOptimizer(sim) {
    if (typeof Plotly === "undefined") return;
    const t85 = Number($("opt-t85").value);
    const tol = Number($("opt-tol").value);
    const maxHaz = Number($("opt-haz").value);
    const iMin = Number($("opt-imin").value);
    const iMax = Number($("opt-imax").value);
    const vMin = Number($("opt-vmin").value);
    const vMax = Number($("opt-vmax").value);

    const opt = C.runProcedureOptimizer(sim.params, t85, tol, maxHaz, iMin, iMax, vMin, vMax, sim.material, 20, 20, 10);
    state.lastOpt = opt;

    const statusEl = $("opt-status");
    const dlBtn = $("btn-download-csv");
    const tbody = $("tbl-opt").querySelector("tbody");

    if (!opt.ok) {
      statusEl.innerHTML = `<div class="alert-box alert-error">${opt.validation.errors.join("<br/>")}</div>`;
      dlBtn.disabled = true;
      tbody.innerHTML = "";
      return;
    }

    if (opt.n_feasible === 0) {
      statusEl.innerHTML = `<div class="alert-box alert-warn">No parameter combinations satisfied both constraints (t8/5 = ${t85.toFixed(1)} ± ${tol.toFixed(1)} s AND HAZ ≤ ${maxHaz.toFixed(2)} mm) across ${opt.n_total} grid points. Try increasing preheat, widening I/v search ranges, or relaxing max HAZ.</div>`;
      dlBtn.disabled = true;
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;">No feasible combinations in current bounds.</td></tr>`;
    } else {
      const b = opt.best;
      statusEl.innerHTML = `<div class="alert-box alert-ok"><strong>Found ${opt.n_feasible} / ${opt.n_total} feasible combinations!</strong> Best match: <strong>I = ${b.current_a.toFixed(1)} A, v = ${b.speed_mm_s.toFixed(2)} mm/s</strong> (${b.model}) → Hnet = ${b.net_heat_input_kj_mm.toFixed(3)} kJ/mm, FZ = ${b.fz_width_mm.toFixed(2)} mm, HAZ = ${b.haz_width_mm.toFixed(2)} mm, t8/5 = ${b.t85_s.toFixed(2)} s.</div>`;
      dlBtn.disabled = false;
      tbody.innerHTML = opt.recommended_rows
        .map(
          (r) => `<tr>
            <td>${r.process}</td><td class="mono">${r.current_a.toFixed(1)}</td><td class="mono">${r.speed_mm_s.toFixed(2)}</td>
            <td class="mono">${r.model}</td><td class="mono">${r.net_heat_input_kj_mm.toFixed(3)}</td>
            <td class="mono">${r.fz_width_mm.toFixed(2)}</td><td class="mono">${r.haz_width_mm.toFixed(2)}</td>
            <td class="mono"><strong>${r.t85_s.toFixed(2)}</strong></td><td class="mono">${r.t85_error_s >= 0 ? "+" : ""}${r.t85_error_s.toFixed(2)}</td>
          </tr>`
        )
        .join("");
    }

    const dark = state.darkMode;
    const traces = [
      {
        type: "heatmap",
        x: opt.currents_a,
        y: opt.speeds_mm_s,
        z: opt.feasible_grid,
        colorscale: [
          [0, dark ? "#0F172A" : "#F1F5F9"],
          [1, dark ? "#14532D" : "#BBF7D0"],
        ],
        showscale: false,
        hoverinfo: "skip",
        name: "Feasible Region",
      },
      {
        type: "contour",
        x: opt.currents_a,
        y: opt.speeds_mm_s,
        z: opt.t85_grid_s,
        contours: { coloring: "none", showlabels: true, labelfont: { size: 10, color: dark ? "#38BDF8" : "#2563EB" } },
        line: { color: dark ? "#38BDF8" : "#2563EB", width: 1.5 },
        showscale: false,
        name: "t8/5 Contours (s)",
        hovertemplate: "I = %{x:.1f} A<br>v = %{y:.2f} mm/s<br>t8/5 = %{z:.2f} s<extra></extra>",
      },
      {
        type: "contour",
        x: opt.currents_a,
        y: opt.speeds_mm_s,
        z: opt.haz_grid_mm,
        contours: { coloring: "none", start: maxHaz, end: maxHaz, size: 1, showlabels: true, labelfont: { size: 11, color: dark ? "#FB7185" : "#DC2626" } },
        line: { color: dark ? "#FB7185" : "#DC2626", width: 3.0, dash: "dash" },
        showscale: false,
        name: `Max HAZ Limit (${maxHaz.toFixed(2)} mm)`,
        hoverinfo: "skip",
      },
      {
        type: "contour",
        x: opt.currents_a,
        y: opt.speeds_mm_s,
        z: opt.t85_grid_s,
        contours: { coloring: "none", start: t85, end: t85, size: 1, showlabels: true, labelfont: { size: 11, color: dark ? "#4ADE80" : "#059669" } },
        line: { color: dark ? "#4ADE80" : "#059669", width: 3.0 },
        showscale: false,
        name: `Target t8/5 (${t85.toFixed(1)} ± ${tol.toFixed(1)} s)`,
        hoverinfo: "skip",
      },
    ];

    if (opt.recommended_rows.length > 0) {
      traces.push({
        type: "scatter",
        mode: "markers",
        x: opt.recommended_rows.map((r) => r.current_a),
        y: opt.recommended_rows.map((r) => r.speed_mm_s),
        marker: { color: "#22C55E", size: 9, line: { color: "#FFFFFF", width: 1.1 } },
        name: "Top Recommended",
        hovertemplate: "I = %{x:.1f} A, v = %{y:.2f} mm/s<extra>Feasible</extra>",
      });
      const b = opt.best;
      traces.push({
        type: "scatter",
        mode: "markers+text",
        x: [b.current_a],
        y: [b.speed_mm_s],
        marker: { color: "#FACC15", size: 16, symbol: "star", line: { color: "#0F172A", width: 1.4 } },
        text: [`Best: ${b.current_a.toFixed(0)} A, ${b.speed_mm_s.toFixed(2)} mm/s`],
        textposition: "top center",
        textfont: { color: dark ? "#FEF08A" : "#0F172A", size: 11.5 },
        name: "Best Match",
      });
    }

    const layout = {
      ...labLayoutBase(),
      title: { text: `Feasible Current–Speed Window (t8/5 = ${t85.toFixed(1)}±${tol.toFixed(1)} s, HAZ ≤ ${maxHaz.toFixed(2)} mm)`, font: { size: 13.5, family: "Space Grotesk, Inter, sans-serif" } },
      xaxis: axisStyle("Welding Current, I (A)"),
      yaxis: axisStyle("Welding Travel Speed, v (mm/s)"),
      legend: { orientation: "h", yanchor: "top", y: -0.24, xanchor: "left", x: 0 },
      height: 520,
      margin: { l: 60, r: 25, t: 55, b: 140 },
    };

    Plotly.react("plot-optimizer", traces, layout, { responsive: true });
  }

  // ---------------------------------------------------------------------------
  // TAB 8: Practice Cases & Live Mandatory Self-Checks
  // ---------------------------------------------------------------------------
  function renderCasesAndChecks(sim) {
    const mat = sim.material;
    const rows = C.PRACTICE_CASES.map((pc) => {
      const s = C.runSimulation(
        { process: pc.process, voltage_v: pc.voltage_v, current_a: pc.current_a, speed_mm_s: pc.speed_mm_s, thickness_mm: pc.thickness_mm, preheat_c: pc.preheat_c, model_choice: "AUTO" },
        C.DEFAULT_MILD_STEEL
      );
      const diffPct = ((pc.haz_measured_mm - s.zones.haz_width_mm) / s.zones.haz_width_mm) * 100.0;
      return { pc, s, diffPct };
    });

    $("tbl-cases").querySelector("tbody").innerHTML = rows
      .map(
        ({ pc, s, diffPct }) => `<tr>
          <td><strong>${pc.case_id}</strong></td>
          <td>${pc.process}</td>
          <td class="mono">${pc.voltage_v}V / ${pc.current_a}A / ${pc.speed_mm_s}</td>
          <td class="mono">${pc.thickness_mm.toFixed(1)}</td>
          <td class="mono">${s.heat_input.h_net_kj_mm.toFixed(3)}</td>
          <td class="mono">${pc.fz_measured_mm.toFixed(2)} / ${s.zones.fz_width_mm.toFixed(2)}</td>
          <td class="mono">${pc.haz_measured_mm.toFixed(2)} / ${s.zones.haz_width_mm.toFixed(2)}</td>
          <td class="mono">${diffPct >= 0 ? "+" : ""}${diffPct.toFixed(1)}%</td>
          <td class="mono">${s.cooling.t85_selected_s.toFixed(2)}</td>
          <td><button type="button" class="btn btn-sm" data-load-case="${pc.case_id}">Load &amp; Open</button></td>
        </tr>`
      )
      .join("");

    document.querySelectorAll("[data-load-case]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.loadCase;
        const pc = C.PRACTICE_CASES.find((x) => x.case_id === id);
        applyPreset(id);
        if (pc) {
          $("sel-macro-sample").value = id;
          loadMacroImageUrl(pc.image_url, pc.label, pc.known_scale_mm);
        }
        switchTab("tab-macro");
      });
    });

    if (typeof Plotly !== "undefined") {
      const dark = state.darkMode;
      const ids = rows.map((r) => r.pc.case_id);
      const cMeas = dark ? "#2DD4BF" : "#0F766E";
      const cPred = dark ? "#FB923C" : "#F97316";
      const traces = [
        { type: "bar", name: "Measured (Macrograph)", x: ids, y: rows.map((r) => r.pc.fz_measured_mm), xaxis: "x", yaxis: "y", marker: { color: cMeas } },
        { type: "bar", name: "Predicted (Rosenthal)", x: ids, y: rows.map((r) => r.s.zones.fz_width_mm), xaxis: "x", yaxis: "y", marker: { color: cPred } },
        { type: "bar", name: "Measured (Macrograph)", x: ids, y: rows.map((r) => r.pc.haz_measured_mm), xaxis: "x2", yaxis: "y2", marker: { color: cMeas }, showlegend: false },
        { type: "bar", name: "Predicted (Rosenthal)", x: ids, y: rows.map((r) => r.s.zones.haz_width_mm), xaxis: "x2", yaxis: "y2", marker: { color: cPred }, showlegend: false },
      ];
      const layout = {
        ...labLayoutBase(),
        barmode: "group",
        grid: { rows: 1, columns: 2, pattern: "independent" },
        xaxis: { ...axisStyle("Fusion Zone Width (FZ)"), domain: [0, 0.46] },
        yaxis: axisStyle("Width (mm)"),
        xaxis2: { ...axisStyle("HAZ Width per Side (Tm → A1)"), domain: [0.54, 1] },
        yaxis2: { ...axisStyle("Width (mm)"), anchor: "x2" },
        legend: { orientation: "h", yanchor: "top", y: -0.2, xanchor: "left", x: 0 },
        height: 390,
        margin: { l: 55, r: 20, t: 30, b: 85 },
      };
      Plotly.react("plot-cases", traces, layout, { responsive: true });
    }

    // Live Self-Checks
    const checks = C.runMandatorySelfChecks(sim.params, mat);
    $("self-checks-list").innerHTML = checks
      .map(
        (ch) => `<div class="check-card">
          <div><strong>${ch.id}: ${ch.name}</strong><div class="small-note" style="margin-top:0.2rem;">${ch.detail}</div></div>
          <span class="${ch.passed ? "badge-pass" : "badge-fail"}">${ch.passed ? "PASS" : "FAIL"}</span>
        </div>`
      )
      .join("");
  }

  // ---------------------------------------------------------------------------
  // Tab Switching & Active Plot Rendering
  // ---------------------------------------------------------------------------
  function renderActiveTabPlots() {
    const sim = state.lastSim;
    if (!sim || !sim.ok) return;
    if (state.activeTab === "tab-heatmap") renderHeatMap(sim);
    else if (state.activeTab === "tab-cycles") renderThermalCycles(sim);
    else if (state.activeTab === "tab-haz") renderHazSubzones(sim);
    else if (state.activeTab === "tab-macro") drawMacroCanvas();
    else if (state.activeTab === "tab-cooling") renderCoolingTab(sim);
    else if (state.activeTab === "tab-optimizer") renderOptimizer(sim);
    else if (state.activeTab === "tab-cases") renderCasesAndChecks(sim);
  }

  function switchTab(tabId) {
    state.activeTab = tabId;
    document.querySelectorAll("#step-nav .nav-tab").forEach((btn) => {
      const isAct = btn.dataset.tab === tabId;
      btn.classList.toggle("active", isAct);
      btn.setAttribute("aria-selected", isAct ? "true" : "false");
    });
    document.querySelectorAll(".tab-panel").forEach((sec) => {
      sec.classList.toggle("active", sec.id === tabId);
    });
    renderActiveTabPlots();
  }

  // ---------------------------------------------------------------------------
  // Event Wiring
  // ---------------------------------------------------------------------------
  function bindEvents() {
    // Tab navigation
    document.querySelectorAll("#step-nav .nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    // Theme toggle
    $("btn-theme").addEventListener("click", () => {
      state.darkMode = !state.darkMode;
      document.body.classList.toggle("light-lab", !state.darkMode);
      $("btn-theme").textContent = state.darkMode ? "Light Lab" : "Dark Lab";
      if (state.lastSim && state.lastSim.ok) {
        renderOverview(state.lastSim);
        renderActiveTabPlots();
      }
    });

    // Beginner guide toggle
    $("btn-beginner").addEventListener("click", () => {
      state.beginnerMode = !state.beginnerMode;
      $("btn-beginner").classList.toggle("active", state.beginnerMode);
      $("btn-beginner").textContent = state.beginnerMode ? "Beginner Guide: ON" : "Beginner Guide: OFF";
      document.querySelectorAll(".beginner-only").forEach((el) => {
        el.classList.toggle("beginner-hidden", !state.beginnerMode);
      });
    });

    // Presets (sidebar select & Tab 1 onboarding quick buttons)
    $("sel-preset").addEventListener("change", (e) => applyPreset(e.target.value));
    document.querySelectorAll("[data-quick]").forEach((btn) => {
      btn.addEventListener("click", () => applyPreset(btn.dataset.quick));
    });

    // Process & efficiency override
    $("inp-process").addEventListener("change", (e) => {
      if (!$("chk-eta-override").checked) {
        $("inp-eta-custom").value = (C.PROCESS_EFFICIENCIES[e.target.value] || 0.6).toFixed(2);
      }
      runAndRenderAll();
    });
    $("chk-eta-override").addEventListener("change", (e) => {
      $("eta-override-wrap").style.display = e.target.checked ? "block" : "none";
      runAndRenderAll();
    });

    // Model radio pills
    document.querySelectorAll("#model-radio-group .radio-pill").forEach((btn) => {
      btn.addEventListener("click", () => setModelChoice(btn.dataset.model, true));
    });

    // Live recalculation on all numeric sidebar inputs
    [
      "inp-voltage",
      "inp-current",
      "inp-speed",
      "inp-thickness",
      "inp-preheat",
      "inp-eta-custom",
      "mat-k",
      "mat-rhoc",
      "mat-alpha",
      "mat-tm",
      "mat-a1",
      "mat-a3",
      "mat-cghaz",
    ].forEach((id) => {
      $(id).addEventListener("input", runAndRenderAll);
    });

    $("btn-reset-mat").addEventListener("click", () => {
      $("mat-k").value = 40.0;
      $("mat-rhoc").value = 4.5;
      $("mat-alpha").value = 9.0;
      $("mat-tm").value = 1510;
      $("mat-a1").value = 727;
      $("mat-a3").value = 880;
      $("mat-cghaz").value = 1100;
      runAndRenderAll();
    });

    // Tab 2 map model switcher
    $("sel-map-model").addEventListener("change", () => {
      if (state.lastSim && state.lastSim.ok) renderHeatMap(state.lastSim);
    });

    // Tab 3 thermal cycle controls
    $("inp-cycle-y").addEventListener("change", () => state.lastSim && state.lastSim.ok && renderThermalCycles(state.lastSim));
    $("inp-cycle-tmax").addEventListener("change", () => state.lastSim && state.lastSim.ok && renderThermalCycles(state.lastSim));
    $("btn-cycle-auto").addEventListener("click", () => {
      if (!state.lastSim || !state.lastSim.ok) return;
      const z = state.lastSim.zones;
      const pts = [
        Math.max(0.5, z.fz_half_width_mm * 0.75),
        z.fz_half_width_mm + z.cghaz_width_mm * 0.5,
        z.y_cghaz_mm + z.fghaz_width_mm * 0.5,
        z.y_ichaz_mm * 1.15,
      ].map((v) => v.toFixed(2));
      $("inp-cycle-y").value = pts.join(", ");
      renderThermalCycles(state.lastSim);
    });

    // Tab 5 Macrograph Lab
    $("inp-macro-file").addEventListener("change", (e) => {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      if (!/\.(jpe?g|png)$/i.test(file.name) && !/^image\/(jpeg|png)$/i.test(file.type)) {
        state.macro.errorMsg = "Unsupported file format. Please upload a valid JPG, JPEG, or PNG weld macrograph.";
        updateMacroToolbar();
        return;
      }
      const reader = new FileReader();
      reader.onload = (ev) => loadMacroImageUrl(ev.target.result, file.name);
      reader.onerror = () => {
        state.macro.errorMsg = "Could not read uploaded file. Please try another JPG/PNG image.";
        updateMacroToolbar();
      };
      reader.readAsDataURL(file);
    });

    $("sel-macro-sample").addEventListener("change", (e) => {
      const id = e.target.value;
      if (!id) return;
      const pc = C.PRACTICE_CASES.find((x) => x.case_id === id);
      if (pc) {
        loadMacroImageUrl(pc.image_url, pc.label, pc.known_scale_mm);
      }
    });

    $("inp-ruler-mm").addEventListener("input", () => drawMacroCanvas());
    $("inp-macro-zoom").addEventListener("input", (e) => {
      $("lbl-zoom").textContent = `${e.target.value} px`;
      drawMacroCanvas();
    });

    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.macro.mode = btn.dataset.mode;
        state.macro.errorMsg = "";
        updateMacroToolbar();
      });
    });

    $("btn-clear-active").addEventListener("click", () => {
      if (state.macro.mode === "scale") state.macro.calPts = [];
      else if (state.macro.mode === "fz") state.macro.fzPts = [];
      else if (state.macro.mode === "haz") state.macro.hazPts = [];
      state.macro.errorMsg = "";
      drawMacroCanvas();
    });

    $("btn-clear-all").addEventListener("click", () => {
      state.macro.calPts = [];
      state.macro.fzPts = [];
      state.macro.hazPts = [];
      state.macro.errorMsg = "";
      drawMacroCanvas();
    });

    $("macro-canvas").addEventListener("click", (e) => {
      const img = state.macro.img;
      if (!img) {
        state.macro.errorMsg = "Please upload a weld cross-section image or select a Practice Case first (Step 1).";
        updateMacroToolbar();
        return;
      }
      const canvas = $("macro-canvas");
      const rect = canvas.getBoundingClientRect();
      const dispX = ((e.clientX - rect.left) * canvas.width) / rect.width;
      const dispY = ((e.clientY - rect.top) * canvas.height) / rect.height;
      // Convert display click back to original full-resolution pixel coordinates (zoom-invariant!)
      const origX = (dispX / canvas.width) * img.naturalWidth;
      const origY = (dispY / canvas.height) * img.naturalHeight;

      state.macro.errorMsg = "";
      if (state.macro.mode === "scale") {
        if (state.macro.calPts.length >= 2) state.macro.calPts = [];
        state.macro.calPts.push([origX, origY]);
      } else if (state.macro.mode === "fz") {
        const { cal } = getCalibration();
        if (!cal) {
          state.macro.errorMsg = "Scale is not calibrated yet. Complete Step 3 (2 clicks on the ruler) before measuring FZ.";
        } else {
          if (state.macro.fzPts.length >= 2) state.macro.fzPts = [];
          state.macro.fzPts.push([origX, origY]);
        }
      } else if (state.macro.mode === "haz") {
        const { cal } = getCalibration();
        if (!cal) {
          state.macro.errorMsg = "Scale is not calibrated yet. Complete Step 3 (2 clicks on the ruler) before measuring HAZ.";
        } else {
          if (state.macro.hazPts.length >= 2) state.macro.hazPts = [];
          state.macro.hazPts.push([origX, origY]);
        }
      }
      drawMacroCanvas();
    });

    // Tab 6 Interactive Preheat Slider & Eval Temp
    $("sld-preheat-live").addEventListener("input", (e) => {
      $("lbl-preheat-live").textContent = `${e.target.value} °C`;
      $("inp-preheat").value = e.target.value;
      runAndRenderAll();
    });
    $("inp-eval-temp").addEventListener("input", runAndRenderAll);

    // Tab 7 Procedure Optimizer & CSV Download
    $("btn-run-opt").addEventListener("click", () => {
      if (state.lastSim && state.lastSim.ok) renderOptimizer(state.lastSim);
    });
    $("btn-download-csv").addEventListener("click", () => {
      if (!state.lastOpt || !state.lastOpt.ok || !state.lastOpt.recommended_rows.length) return;
      const csv = C.rowsToCsv(state.lastOpt.recommended_rows);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `weld_procedure_recommendations_${state.lastSim.params.process}.csv`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    });
  }

  // Expose testing hook for automated numerical parity verification
  window.__WELD_APP_TEST__ = {
    applyPreset,
    switchTab,
    getState: () => state,
    runCore: C.runSimulation,
    runOptimizer: C.runProcedureOptimizer,
  };

  // Boot cleanly
  document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    runAndRenderAll();
    drawMacroCanvas();
  });
})();
