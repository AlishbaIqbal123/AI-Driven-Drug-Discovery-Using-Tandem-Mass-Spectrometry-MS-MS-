/* SpecElucidate AI — Interactive Frontend Studio */

const state = {
  library: [],
  samples: [],
  activeSampleFilename: null,
  currentCompound: null,
  currentAdduct: "[M+H]+",
  lastElucidation: null,
  selectedCandidateIdx: 0,
  benchmarkLoaded: false,
  docsCache: {},
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

async function apiGet(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
  return res.json();
}

async function apiPost(url, payload) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
  return res.json();
}

/* ==================== MULTI-PAGE ROUTER & NAVIGATION ==================== */
const TAB_TO_ROUTE = {
  home: "/",
  studio: "/dashboard",
  simulator: "/simulator",
  benchmark: "/benchmarks",
  workflow: "/workflow",
  docs: "/documentation",
};

const ROUTE_TO_TAB = {
  "/": "home",
  "/home": "home",
  "/dashboard": "studio",
  "/studio": "studio",
  "/app": "studio",
  "/elucidate": "studio",
  "/simulator": "simulator",
  "/benchmarks": "benchmark",
  "/benchmark": "benchmark",
  "/workflow": "workflow",
  "/documentation": "docs",
  "/srs": "docs",
  "/report": "docs",
  "/docs-viewer": "docs",
};

const TAB_TITLES = {
  home: "SpecElucidate AI — AI-Driven Drug Discovery Using MS/MS",
  studio: "Dashboard — SpecElucidate AI",
  simulator: "Forward MS/MS Simulator — SpecElucidate AI",
  benchmark: "Benchmarks & Metrics — SpecElucidate AI",
  workflow: "Workflow & Architecture — SpecElucidate AI",
  docs: "SRS & Research Report — SpecElucidate AI",
};

function resolveTabFromPath(pathname) {
  const clean = (pathname || "/").replace(/\/+$/, "") || "/";
  return ROUTE_TO_TAB[clean.toLowerCase()] || "home";
}

function switchTab(target, { pushHistory = true, scrollTop = true } = {}) {
  const validTab = TAB_TO_ROUTE[target] ? target : "home";
  $$(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === validTab));
  $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${validTab}`));

  const targetRoute = TAB_TO_ROUTE[validTab];
  if (pushHistory && window.location.pathname !== targetRoute) {
    try {
      window.history.pushState({ tab: validTab }, "", targetRoute);
    } catch (_err) {
      // Fallback cleanly if history API is unavailable
    }
  }
  document.title = TAB_TITLES[validTab] || TAB_TITLES.home;
  if (scrollTop) {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  if (validTab === "benchmark" && !state.benchmarkLoaded) {
    loadBenchmark();
  }
  if (validTab === "docs" && $("#docContent") && !$("#docContent").dataset.loaded) {
    loadDoc("srs");
  }
}

function initTabs() {
  $$("[data-nav-link]").forEach((el) => {
    el.addEventListener("click", (e) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      const targetTab = el.dataset.tab || resolveTabFromPath(el.getAttribute("href"));
      switchTab(targetTab, { pushHistory: true, scrollTop: true });
    });
  });

  window.addEventListener("popstate", () => {
    const tab = resolveTabFromPath(window.location.pathname);
    switchTab(tab, { pushHistory: false, scrollTop: false });
  });

  if ($("#jumpDatasetBtn")) {
    $("#jumpDatasetBtn").addEventListener("click", () => {
      const target = $("#dashboardDatasetSection");
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  const initialTab = resolveTabFromPath(window.location.pathname);
  const canonicalRoute = TAB_TO_ROUTE[initialTab];
  if (window.location.pathname !== canonicalRoute) {
    try {
      window.history.replaceState({ tab: initialTab }, "", canonicalRoute);
    } catch (_err) {
      // Ignore
    }
  }
  switchTab(initialTab, { pushHistory: false, scrollTop: false });
}

/* ==================== PROVENANCE & SAMPLE MATCHING ==================== */
function updateProvenanceBanners(samplesCount = null) {
  if (state.library.length > 0) {
    const uniqueFormulas = new Set(state.library.map((r) => r.formula).filter(Boolean)).size;
    const uniqueClasses = new Set(state.library.map((r) => r.drug_class).filter(Boolean)).size;
    const summaryText = `(${state.library.length} curated drugs, metabolites & structural isomers; ${uniqueFormulas} formulas; ${uniqueClasses} classes)`;
    if ($("#dashLibCount")) {
      $("#dashLibCount").textContent = `${state.library.length} Drugs`;
    }
    if ($("#studioDatasetStats")) $("#studioDatasetStats").textContent = summaryText;
    if ($("#workflowDatasetStats")) $("#workflowDatasetStats").textContent = summaryText;
  }
  if (typeof samplesCount === "number") {
    const sampleText = `(${samplesCount} .mgf / .json challenge files)`;
    if ($("#studioSampleStats")) $("#studioSampleStats").textContent = sampleText;
    if ($("#workflowSampleStats")) $("#workflowSampleStats").textContent = sampleText;
  }
}

function matchLibraryCompound({ title = "", filename = "", formula = "", precursor_mz = null }) {
  if (!state.library.length) return null;
  const haystack = `${title} ${filename}`.toLowerCase();

  // 1. Prefer exact compound name match in title or filename (longest name first)
  const byNameLen = [...state.library].sort((a, b) => (b.name || "").length - (a.name || "").length);
  for (const rec of byNameLen) {
    const nameLower = (rec.name || "").trim().toLowerCase();
    if (nameLower && haystack.includes(nameLower)) {
      if (precursor_mz == null || Math.abs(rec.precursor_mz - Number(precursor_mz)) <= 0.5) {
        return rec;
      }
    }
  }

  // 2. Fallback: exact formula + precursor m/z within 0.02 Da
  const normFormula = String(formula || "").trim().toUpperCase();
  const prec = Number(precursor_mz);
  if (normFormula && Number.isFinite(prec)) {
    return (
      state.library.find(
        (rec) =>
          (rec.formula || "").trim().toUpperCase() === normFormula &&
          Math.abs(rec.precursor_mz - prec) <= 0.02
      ) || null
    );
  }
  return null;
}

function setAdductUI(adduct) {
  const val = adduct || "[M+H]+";
  state.currentAdduct = val;
  const sel = $("#queryAdductSelect");
  if (sel) {
    const hasOpt = Array.from(sel.options).some((opt) => opt.value === val);
    if (!hasOpt) {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = val;
      sel.appendChild(opt);
    }
    sel.value = val;
  }
  if ($("#queryAdductBadge")) {
    $("#queryAdductBadge").textContent = `${val} MS2`;
  }
}

function updateQueryStatusUI({ sourceLabel = "", matchedCompound = null, isExternal = false }) {
  const el = $("#activeQueryStatus");
  if (!el) return;
  el.classList.remove("is-matched", "is-external");
  if (matchedCompound) {
    el.classList.add("is-matched");
    el.innerHTML = `<strong>Matched DB Ground Truth:</strong> ${escapeHtml(matchedCompound.name)} (<code>${escapeHtml(matchedCompound.id)}</code>, ${escapeHtml(matchedCompound.formula)}) &bull; Hide-from-DB &amp; Tanimoto/MCES active.`;
  } else {
    el.classList.add("is-external");
    const reason = isExternal
      ? `External Upload (${escapeHtml(sourceLabel || "Custom file")})`
      : escapeHtml(sourceLabel || "Custom Spectrum");
    el.innerHTML = `<strong>${reason}:</strong> No matching DB reference &bull; Unknown discovery mode (Hide-from-DB &amp; GT metrics disabled).`;
  }
}

function renderSampleQueries(samples, errorMsg = "") {
  const container = $("#sampleQueriesList");
  const statusEl = $("#sampleQueriesStatus");
  if (!container) return;

  if (errorMsg) {
    if (statusEl) statusEl.textContent = "Unavailable";
    container.innerHTML = `<div class="muted" style="grid-column:1/-1;font-size:0.78rem;">Built-in sample list unavailable (${escapeHtml(errorMsg)}). Use the library selector or Upload .MGF / .JSON below.</div>`;
    return;
  }

  if (!samples || !samples.length) {
    if (statusEl) statusEl.textContent = "0 files";
    container.innerHTML = `<div class="muted" style="grid-column:1/-1;font-size:0.78rem;">No sample files found in <code>data/sample_queries/</code>.</div>`;
    return;
  }

  if (statusEl) statusEl.textContent = `${samples.length} ready`;
  container.innerHTML = samples
    .map((s) => {
      const isActive = state.activeSampleFilename === s.filename;
      const badgeClass = String(s.format || "").toUpperCase() === "JSON" ? "badge-novelty" : "badge-info";
      return `
        <button type="button" class="sample-btn ${isActive ? "active" : ""}" data-sample-file="${escapeHtml(s.filename)}" title="${escapeHtml(s.title || s.filename)}">
          <div class="sample-btn-top">
            <span class="sample-btn-name">${escapeHtml(s.filename)}</span>
            <span class="badge ${badgeClass}">${escapeHtml(s.format || "MS2")}</span>
          </div>
          <div class="sample-btn-meta">${escapeHtml(s.formula || "No formula")} &bull; m/z ${Number(s.precursor_mz).toFixed(2)} &bull; ${Number(s.peak_count || 0)} peaks</div>
        </button>
      `;
    })
    .join("");

  $$(".sample-btn[data-sample-file]").forEach((btn) => {
    btn.addEventListener("click", () => loadSampleQuery(btn.dataset.sampleFile));
  });
}

function updateSampleButtonSelection() {
  $$(".sample-btn[data-sample-file]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.sampleFile === state.activeSampleFilename);
  });
}

async function loadSampleQuery(filename) {
  if (!filename) return;
  try {
    const sample = await apiGet(`/api/samples/${encodeURIComponent(filename)}`);
    state.activeSampleFilename = sample.filename || filename;
    updateSampleButtonSelection();

    const title = sample.title || sample.filename || filename;
    if ($("#queryTitleInput")) $("#queryTitleInput").value = title;
    setAdductUI(sample.adduct || "[M+H]+");
    $("#precursorInput").value = Number(sample.precursor_mz).toFixed(4);
    $("#formulaInput").value = sample.formula || "";
    $("#peaksTextarea").value = (sample.peaks || [])
      .map((p) => `${Number(p.mz).toFixed(4)} ${Number(p.intensity).toFixed(4)}`)
      .join("\n");

    const matched = matchLibraryCompound({
      title,
      filename: sample.filename || filename,
      formula: sample.formula || "",
      precursor_mz: sample.precursor_mz,
    });
    state.currentCompound = matched;
    $("#sampleSelect").value = matched ? matched.id : "";
    updateQueryStatusUI({
      sourceLabel: sample.filename || filename,
      matchedCompound: matched,
      isExternal: !matched,
    });

    await runElucidation();
  } catch (err) {
    alert(`Failed to load sample query ${filename}: ${err.message}`);
  }
}

/* ==================== LIBRARY & QUERY INPUT ==================== */
async function initApp() {
  initTabs();
  bindControls();

  try {
    const [health, lib] = await Promise.all([apiGet("/api/health"), apiGet("/api/library")]);
    state.library = lib.items || [];
    $("#statusText").textContent = `Models Ready · ${health.library_size} Drugs & Metabolites`;

    const sel = $("#sampleSelect");
    const customOpt = `<option value="">-- Custom / External Spectrum --</option>`;
    sel.innerHTML =
      customOpt +
      state.library
        .map(
          (r) =>
            `<option value="${escapeHtml(r.id)}">${escapeHtml(r.name)} (${escapeHtml(r.formula)}, m/z ${Number(r.precursor_mz).toFixed(2)}) — ${escapeHtml(r.drug_class)}</option>`
        )
        .join("");

    updateProvenanceBanners();
    renderDatasetInspector($("#datasetSearchInput") ? $("#datasetSearchInput").value : "");

    try {
      const samplesResp = await apiGet("/api/samples");
      state.samples = samplesResp.items || [];
      renderSampleQueries(state.samples);
      updateProvenanceBanners(state.samples.length);
    } catch (sampleErr) {
      state.samples = [];
      renderSampleQueries([], sampleErr.message);
    }

    if (state.library.length > 0) {
      loadCompoundIntoInput(state.library[0]);
      await runElucidation();
    }
    await runSimulation();
  } catch (err) {
    $("#statusText").textContent = `Error: ${err.message}`;
  }
}

function loadCompoundIntoInput(rec) {
  state.currentCompound = rec;
  state.activeSampleFilename = null;
  updateSampleButtonSelection();

  $("#sampleSelect").value = rec.id;
  if ($("#queryTitleInput")) $("#queryTitleInput").value = `${rec.name} (${rec.id})`;
  setAdductUI(rec.adduct || "[M+H]+");
  $("#precursorInput").value = Number(rec.precursor_mz).toFixed(4);
  $("#formulaInput").value = ""; // Leave optional by default to showcase mass-based elucidation
  $("#peaksTextarea").value = (rec.peaks || [])
    .map((p) => `${Number(p.mz).toFixed(4)} ${Number(p.intensity).toFixed(4)}`)
    .join("\n");

  updateQueryStatusUI({ sourceLabel: rec.name, matchedCompound: rec, isExternal: false });
}

function parsePeakTextarea() {
  const lines = $("#peaksTextarea").value.trim().split(/\r?\n/);
  const peaks = [];
  for (const line of lines) {
    const parts = line.trim().split(/[\s,;\t]+/);
    if (parts.length >= 2) {
      const mz = parseFloat(parts[0]);
      const inten = parseFloat(parts[1]);
      if (!Number.isNaN(mz) && !Number.isNaN(inten) && mz > 0 && inten > 0) {
        peaks.push({ mz, intensity: inten });
      }
    }
  }
  return peaks;
}

function bindControls() {
  $("#sampleSelect").addEventListener("change", (e) => {
    const rec = state.library.find((r) => r.id === e.target.value);
    if (rec) {
      loadCompoundIntoInput(rec);
      runElucidation();
    }
  });

  $$(".chip[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const rec = state.library.find((r) => r.name.toLowerCase() === btn.dataset.preset.toLowerCase());
      if (rec) {
        loadCompoundIntoInput(rec);
        runElucidation();
      }
    });
  });

  if ($("#queryAdductSelect")) {
    $("#queryAdductSelect").addEventListener("change", (e) => {
      setAdductUI(e.target.value);
    });
  }

  $("#simWeightSlider").addEventListener("input", (e) => {
    $("#simWeightVal").textContent = parseFloat(e.target.value).toFixed(2);
  });
  $("#simWeightSlider").addEventListener("change", () => runElucidation());

  $("#massTolSlider").addEventListener("input", (e) => {
    $("#massTolVal").textContent = `${e.target.value} Da`;
  });

  $("#addNoiseBtn").addEventListener("click", () => {
    const peaks = parsePeakTextarea();
    if (!peaks.length) return;
    const prec = parseFloat($("#precursorInput").value) || 250;
    const noisy = peaks
      .filter((p, idx) => idx === 0 || p.intensity > 0.65 || Math.random() > 0.18)
      .map((p) => ({
        mz: +(p.mz + (Math.random() - 0.5) * 0.04).toFixed(4),
        intensity: +Math.max(0.05, p.intensity * (0.7 + Math.random() * 0.6)).toFixed(4),
      }));
    for (let i = 0; i < 3; i++) {
      noisy.push({
        mz: +(50 + Math.random() * Math.max(40, prec - 60)).toFixed(4),
        intensity: +(0.03 + Math.random() * 0.09).toFixed(4),
      });
    }
    noisy.sort((a, b) => a.mz - b.mz);
    $("#peaksTextarea").value = noisy.map((p) => `${p.mz.toFixed(4)} ${p.intensity.toFixed(4)}`).join("\n");
    runElucidation();
  });

  $("#spectrumFileInput").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await fetch("/api/parse-spectrum", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Upload failed");

      state.currentCompound = null;
      state.activeSampleFilename = null;
      updateSampleButtonSelection();
      $("#sampleSelect").value = "";

      if ($("#queryTitleInput")) $("#queryTitleInput").value = data.title || file.name;
      setAdductUI(data.adduct || "[M+H]+");
      $("#precursorInput").value = Number(data.precursor_mz).toFixed(4);
      $("#formulaInput").value = data.formula || "";
      $("#peaksTextarea").value = (data.peaks || [])
        .map((p) => `${Number(p.mz).toFixed(4)} ${Number(p.intensity).toFixed(4)}`)
        .join("\n");

      updateQueryStatusUI({ sourceLabel: file.name, matchedCompound: null, isExternal: true });
      runElucidation();
    } catch (err) {
      alert(`Failed to parse spectrum file: ${err.message}`);
    } finally {
      e.target.value = "";
    }
  });

  $("#runElucidateBtn").addEventListener("click", () => runElucidation());

  // Forward Simulator tab
  $$(".sim-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("#simSmilesInput").value = btn.dataset.smiles;
      runSimulation();
    });
  });
  $("#runSimulateBtn").addEventListener("click", () => runSimulation());

  // Benchmark tab
  $("#runBenchmarkBtn").addEventListener("click", () => loadBenchmark(true));

  // Dataset Inspector in Workflow tab
  if ($("#datasetSearchInput")) {
    $("#datasetSearchInput").addEventListener("input", (e) => {
      renderDatasetInspector(e.target.value);
    });
  }
  if ($("#datasetInspectorBody")) {
    $("#datasetInspectorBody").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-load-compound-id]");
      if (!btn) return;
      const cid = btn.dataset.loadCompoundId;
      const rec = state.library.find((r) => r.id === cid);
      if (rec) {
        switchTab("studio");
        loadCompoundIntoInput(rec);
        runElucidation();
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    });
  }

  // Docs tab
  $$(".doc-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      $$(".doc-btn").forEach((b) => {
        b.classList.toggle("active", b === btn);
        b.classList.toggle("btn-primary", b === btn);
        b.classList.toggle("btn-secondary", b !== btn);
      });
      loadDoc(btn.dataset.doc);
    });
  });
}

/* ==================== DATASET INSPECTOR (TAB 4) ==================== */
function renderDatasetInspector(searchText = "") {
  const tbody = $("#datasetInspectorBody");
  const countBadge = $("#datasetCountBadge");
  if (!tbody) return;

  const q = searchText.trim().toLowerCase();
  const filtered = state.library.filter((r) => {
    if (!q) return true;
    return (
      (r.id || "").toLowerCase().includes(q) ||
      (r.name || "").toLowerCase().includes(q) ||
      (r.formula || "").toLowerCase().includes(q) ||
      (r.drug_class || "").toLowerCase().includes(q)
    );
  });

  if (countBadge) {
    countBadge.textContent = `${filtered.length} / ${state.library.length} compounds`;
  }

  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="muted">No compounds match "${escapeHtml(searchText)}".</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered
    .map(
      (r) => `
      <tr>
        <td class="mono">${escapeHtml(r.id)}</td>
        <td><strong>${escapeHtml(r.name)}</strong></td>
        <td class="mono">${escapeHtml(r.formula)}</td>
        <td class="mono">${Number(r.precursor_mz).toFixed(4)}</td>
        <td>${escapeHtml(r.drug_class)}</td>
        <td>
          <button type="button" class="btn btn-secondary btn-sm" data-load-compound-id="${escapeHtml(r.id)}">
            Load in Studio
          </button>
        </td>
      </tr>`
    )
    .join("");
}

/* ==================== RUN 3-STAGE ELUCIDATION ==================== */
async function runElucidation() {
  const peaks = parsePeakTextarea();
  const precursor = parseFloat($("#precursorInput").value);
  if (!peaks.length || Number.isNaN(precursor)) {
    alert("Please enter a valid precursor m/z and at least one (m/z, intensity) peak.");
    return;
  }

  const btn = $("#runElucidateBtn");
  btn.disabled = true;
  btn.textContent = "Running 3-Stage AI Pipeline...";

  try {
    const hideDb = $("#hideFromDbChk").checked && state.currentCompound ? state.currentCompound.id : null;
    const adduct = ($("#queryAdductSelect") && $("#queryAdductSelect").value) || state.currentAdduct || "[M+H]+";
    const payload = {
      precursor_mz: precursor,
      adduct,
      formula: $("#formulaInput").value.trim() || null,
      peaks,
      sim_weight: parseFloat($("#simWeightSlider").value),
      include_de_novo: $("#includeDeNovoChk").checked,
      mass_tolerance_da: parseFloat($("#massTolSlider").value),
      top_k: 9,
      hide_compound_id: hideDb,
      ground_truth_smiles: state.currentCompound ? state.currentCompound.smiles : null,
    };

    const res = await apiPost("/api/elucidate", payload);
    state.lastElucidation = res;
    state.selectedCandidateIdx = 0;
    renderElucidationResults(res);
  } catch (err) {
    alert(`Elucidation error: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Run 3-Stage AI Elucidation";
  }
}

function renderElucidationResults(res) {
  $("#stage1Meta").textContent = `${res.summary.stage1_candidates} DB hits · ${res.timings_ms.stage1_retrieval} ms`;
  $("#stage2Meta").textContent = `${res.summary.stage2_denovo_generated} novel structures · ${res.timings_ms.stage2_denovo} ms`;
  $("#stage3Meta").textContent = `Top-1: ${res.summary.stage3_top1_name || "-"} · ${res.timings_ms.stage3_simulation_rerank} ms`;

  // Rerank status banner
  const banner = $("#rerankBanner");
  if (res.summary.top1_changed_by_rerank) {
    banner.innerHTML = `<span class="badge badge-novelty">Stage 3 Promoted New Top-1 (${escapeHtml(res.summary.stage1_top1_name)} &rarr; ${escapeHtml(res.summary.stage3_top1_name)})</span>`;
  } else {
    banner.innerHTML = `<span class="badge badge-db">Stage 3 Confirmed Top-1 · Total ${escapeHtml(res.timings_ms.total)} ms</span>`;
  }

  // Fingerprint heatmap
  const fpEl = $("#fpHeatmap");
  fpEl.innerHTML = res.predicted_fingerprint_top_bits
    .map((b) => {
      const alpha = Math.max(0.14, Math.min(1, b.probability));
      return `<div class="fp-cell" style="background: rgba(15,76,129,${alpha.toFixed(2)});" title="ECFP4 Bit #${escapeHtml(b.bit)}: ${(b.probability * 100).toFixed(1)}% probability"></div>`;
    })
    .join("");

  renderCandidatesGrid(res);
  if (res.candidates.length > 0) {
    selectCandidate(0);
  }
}

function renderCandidatesGrid(res) {
  const grid = $("#candidatesGrid");
  grid.innerHTML = res.candidates
    .map((c, idx) => {
      const isDeNovo = c.source === "DE_NOVO";
      const srcBadge = isDeNovo
        ? `<span class="badge badge-denovo">DE NOVO</span>`
        : `<span class="badge badge-db">DATABASE</span>`;

      let deltaBadge = `<span class="badge badge-info">Rank #${escapeHtml(c.rank_stage1)} &rarr; #${escapeHtml(c.rank_stage3)}</span>`;
      if (c.rank_delta > 0) {
        deltaBadge = `<span class="badge badge-up">&uarr; +${escapeHtml(c.rank_delta)} (#${escapeHtml(c.rank_stage1)}&rarr;#${escapeHtml(c.rank_stage3)})</span>`;
      } else if (c.rank_delta < 0) {
        deltaBadge = `<span class="badge badge-down">&darr; ${escapeHtml(c.rank_delta)} (#${escapeHtml(c.rank_stage1)}&rarr;#${escapeHtml(c.rank_stage3)})</span>`;
      }

      const gtRow =
        c.gt_tanimoto !== undefined
          ? `<span>GT Tanimoto: <strong>${Number(c.gt_tanimoto).toFixed(2)}</strong></span><span>MCES: <strong>${escapeHtml(c.gt_mces)}</strong></span>`
          : "";

      return `
      <div class="cand-card ${idx === state.selectedCandidateIdx ? "selected" : ""}" data-idx="${idx}">
        <div class="cand-top">
          <span class="rank-pill">#${escapeHtml(c.rank_stage3)}</span>
          <div style="display:flex;gap:5px;flex-wrap:wrap;">${srcBadge}${deltaBadge}</div>
        </div>
        <div class="cand-title">${escapeHtml(c.name)}</div>
        <div class="cand-sub">${escapeHtml(c.drug_class)}</div>
        <div class="mol-svg-box">${c.svg || ""}</div>
        <div class="score-bars">
          <div class="score-row">
            <span>Final Hybrid</span>
            <div class="bar-track"><div class="bar-fill bar-green" style="width:${(c.final_score * 100).toFixed(1)}%"></div></div>
            <span class="mono">${(c.final_score * 100).toFixed(0)}%</span>
          </div>
          <div class="score-row">
            <span>Stage 1 Retrieval</span>
            <div class="bar-track"><div class="bar-fill bar-cyan" style="width:${(c.retrieval_score * 100).toFixed(1)}%"></div></div>
            <span class="mono">${(c.retrieval_score * 100).toFixed(0)}%</span>
          </div>
          <div class="score-row">
            <span>Stage 3 Sim Match</span>
            <div class="bar-track"><div class="bar-fill bar-amber" style="width:${(c.simulation_score * 100).toFixed(1)}%"></div></div>
            <span class="mono">${(c.simulation_score * 100).toFixed(0)}%</span>
          </div>
        </div>
        <div class="cand-props">
          <span>${escapeHtml(c.formula)}</span>
          <span>m/z ${Number(c.precursor_mz).toFixed(2)}</span>
          <span>&Delta; ${Number(c.mass_error_da).toFixed(2)} Da</span>
          <span>Matched: ${escapeHtml(c.matched_peaks_count)}</span>
          <span>QED ${escapeHtml(c.qed)}</span>
          <span>LogP ${escapeHtml(c.logp)}</span>
          ${gtRow}
        </div>
      </div>`;
    })
    .join("");

  $$(".cand-card").forEach((card) => {
    card.addEventListener("click", () => selectCandidate(parseInt(card.dataset.idx, 10)));
  });
}

function selectCandidate(idx) {
  if (!state.lastElucidation || !state.lastElucidation.candidates[idx]) return;
  state.selectedCandidateIdx = idx;
  $$(".cand-card").forEach((el) => el.classList.toggle("selected", parseInt(el.dataset.idx, 10) === idx));

  const cand = state.lastElucidation.candidates[idx];
  const query = state.lastElucidation.query;

  $("#mirrorTitle").textContent = `Mirror MS/MS Plot: Experimental Query vs. #${cand.rank_stage3} ${cand.name}`;
  $("#mirrorMetrics").innerHTML = `
    <div class="metric-chip">Cosine: <strong>${(cand.cosine_similarity * 100).toFixed(1)}%</strong></div>
    <div class="metric-chip">Mod-Cosine: <strong>${(cand.modified_cosine * 100).toFixed(1)}%</strong></div>
    <div class="metric-chip">Matched Peaks: <strong>${escapeHtml(cand.matched_peaks_count)}</strong></div>
    <div class="metric-chip">Final Score: <strong>${(cand.final_score * 100).toFixed(1)}%</strong></div>
  `;

  drawMirrorPlot($("#mirrorPlotContainer"), query.peaks, cand.simulated_peaks, cand.matched_peaks || []);
}

/* ==================== CUSTOM SVG MIRROR & STICK PLOTS ==================== */
function drawMirrorPlot(container, expPeaks, simPeaks, matchedPairs) {
  const W = 820;
  const H = 280;
  const padL = 52;
  const padR = 24;
  const padT = 22;
  const padB = 30;
  const midY = (H - padB + padT) / 2;
  const halfH = midY - padT - 6;

  const allMz = [...expPeaks.map((p) => p.mz), ...simPeaks.map((p) => p.mz)];
  const minMz = Math.max(0, Math.floor((Math.min(...allMz, 50) - 15) / 10) * 10);
  const maxMz = Math.ceil((Math.max(...allMz, 200) + 18) / 10) * 10;
  const scaleX = (mz) => padL + ((mz - minMz) / Math.max(1, maxMz - minMz)) * (W - padL - padR);

  const matchedExpSet = new Set(matchedPairs.map((m) => m.exp_mz.toFixed(3)));
  const matchedSimSet = new Set(matchedPairs.map((m) => m.sim_mz.toFixed(3)));

  let grid = "";
  const ticks = 6;
  for (let i = 0; i <= ticks; i++) {
    const mzVal = minMz + (i / ticks) * (maxMz - minMz);
    const x = scaleX(mzVal);
    grid += `<line x1="${x}" y1="${padT}" x2="${x}" y2="${H - padB}" stroke="#e6e4dc" stroke-dasharray="3,3"/>`;
    grid += `<text x="${x}" y="${H - 10}" text-anchor="middle" fill="#4a5562" font-size="11">${mzVal.toFixed(0)}</text>`;
  }

  let expSvg = "";
  for (const p of expPeaks) {
    const x = scaleX(p.mz);
    const y = midY - p.intensity * halfH;
    const isMatch = matchedExpSet.has(p.mz.toFixed(3));
    const color = isMatch ? "#0d7a5f" : "#0f4c81";
    expSvg += `<line x1="${x}" y1="${midY}" x2="${x}" y2="${y}" stroke="${color}" stroke-width="${isMatch ? 3 : 2}" stroke-linecap="round">
      <title>Experimental Peak: m/z ${p.mz.toFixed(4)} | Int ${(p.intensity * 100).toFixed(1)}%${isMatch ? " (MATCHED)" : ""}</title></line>`;
    if (p.intensity >= 0.42 || isMatch) {
      expSvg += `<text x="${x}" y="${y - 4}" text-anchor="middle" fill="${color}" font-size="9.5" font-weight="600">${p.mz.toFixed(1)}</text>`;
    }
  }

  let simSvg = "";
  for (const p of simPeaks) {
    const x = scaleX(p.mz);
    const y = midY + p.intensity * halfH;
    const isMatch = matchedSimSet.has(p.mz.toFixed(3));
    const color = isMatch ? "#0d7a5f" : "#b45309";
    simSvg += `<line x1="${x}" y1="${midY}" x2="${x}" y2="${y}" stroke="${color}" stroke-width="${isMatch ? 3 : 2}" stroke-linecap="round">
      <title>Simulated Peak: m/z ${p.mz.toFixed(4)} | Int ${(p.intensity * 100).toFixed(1)}% | ${escapeHtml(p.annotation || "")}</title></line>`;
    if (p.intensity >= 0.48 || isMatch) {
      simSvg += `<text x="${x}" y="${y + 11}" text-anchor="middle" fill="${color}" font-size="9.5" font-weight="600">${p.mz.toFixed(1)}</text>`;
    }
  }

  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="280">
      ${grid}
      <line x1="${padL}" y1="${midY}" x2="${W - padR}" y2="${midY}" stroke="#64748b" stroke-width="1.4"/>
      <text x="${padL - 8}" y="${padT + 10}" text-anchor="end" fill="#0f4c81" font-size="10">100%</text>
      <text x="${padL - 8}" y="${midY + 4}" text-anchor="end" fill="#64748b" font-size="10">0%</text>
      <text x="${padL - 8}" y="${H - padB - 2}" text-anchor="end" fill="#b45309" font-size="10">100%</text>
      <text x="${W - padR}" y="${padT + 10}" text-anchor="end" fill="#0f4c81" font-size="10.5" font-weight="700">&uarr; Experimental MS/MS</text>
      <text x="${W - padR}" y="${H - padB - 4}" text-anchor="end" fill="#b45309" font-size="10.5" font-weight="700">&darr; Forward Simulated MS/MS</text>
      ${expSvg}
      ${simSvg}
      <text x="${W / 2}" y="${H - 1}" text-anchor="middle" fill="#4a5562" font-size="10">Mass-to-Charge Ratio (m/z, Da)</text>
    </svg>`;
}

function drawStickPlot(container, peaks) {
  const W = 680;
  const H = 250;
  const padL = 48;
  const padR = 20;
  const padT = 22;
  const padB = 34;
  const baseY = H - padB;
  const plotH = baseY - padT;

  const allMz = peaks.map((p) => p.mz);
  const minMz = Math.max(0, Math.floor((Math.min(...allMz, 50) - 15) / 10) * 10);
  const maxMz = Math.ceil((Math.max(...allMz, 200) + 18) / 10) * 10;
  const scaleX = (mz) => padL + ((mz - minMz) / Math.max(1, maxMz - minMz)) * (W - padL - padR);

  let bars = "";
  for (const p of peaks) {
    const x = scaleX(p.mz);
    const y = baseY - p.intensity * plotH;
    bars += `<line x1="${x}" y1="${baseY}" x2="${x}" y2="${y}" stroke="#0f4c81" stroke-width="2.6" stroke-linecap="round">
      <title>m/z ${p.mz.toFixed(4)} (${(p.intensity * 100).toFixed(1)}%) — ${escapeHtml(p.annotation || "")}</title></line>`;
    if (p.intensity >= 0.36) {
      bars += `<text x="${x}" y="${y - 5}" text-anchor="middle" fill="#0f4c81" font-size="9.5" font-weight="600">${p.mz.toFixed(1)}</text>`;
    }
  }

  let ticks = "";
  for (let i = 0; i <= 5; i++) {
    const mzVal = minMz + (i / 5) * (maxMz - minMz);
    const x = scaleX(mzVal);
    ticks += `<text x="${x}" y="${H - 12}" text-anchor="middle" fill="#4a5562" font-size="10.5">${mzVal.toFixed(0)}</text>`;
  }

  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="250">
      <line x1="${padL}" y1="${baseY}" x2="${W - padR}" y2="${baseY}" stroke="#64748b" stroke-width="1.4"/>
      <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${baseY}" stroke="#94a3b8" stroke-width="1"/>
      <text x="${padL - 8}" y="${padT + 8}" text-anchor="end" fill="#4a5562" font-size="10">100%</text>
      <text x="${padL - 8}" y="${baseY}" text-anchor="end" fill="#4a5562" font-size="10">0%</text>
      ${ticks}
      ${bars}
      <text x="${W / 2}" y="${H - 1}" text-anchor="middle" fill="#4a5562" font-size="10">Simulated Fragment m/z (Da)</text>
    </svg>`;
}

/* ==================== TAB 2: FORWARD SIMULATOR ==================== */
async function runSimulation() {
  const smiles = $("#simSmilesInput").value.trim();
  const adduct = $("#simAdductSelect").value;
  if (!smiles) return;

  try {
    const data = await apiPost("/api/simulate", { smiles, adduct });
    $("#simMolSvg").innerHTML = data.svg;
    const p = data.properties;
    $("#simMolProps").innerHTML = `
      <div class="prop-box"><div class="k">Formula</div><div class="v">${escapeHtml(p.formula)}</div></div>
      <div class="prop-box"><div class="k">Precursor m/z</div><div class="v">${escapeHtml(p.precursor_mz)}</div></div>
      <div class="prop-box"><div class="k">Exact Mass</div><div class="v">${escapeHtml(p.exact_mass)} Da</div></div>
      <div class="prop-box"><div class="k">QED Drug-Likeness</div><div class="v">${escapeHtml(p.qed)}</div></div>
      <div class="prop-box"><div class="k">LogP / TPSA</div><div class="v">${escapeHtml(p.logp)} / ${escapeHtml(p.tpsa)}</div></div>
      <div class="prop-box"><div class="k">Lipinski Ro5</div><div class="v">${p.drug_like ? "Pass" : "Violation"} (${escapeHtml(p.lipinski_violations)})</div></div>
    `;
    drawStickPlot($("#simPlotContainer"), data.simulated_peaks);
    $("#simPeaksTableBody").innerHTML = [...data.simulated_peaks]
      .sort((a, b) => b.intensity - a.intensity)
      .map(
        (pk) =>
          `<tr><td class="mono">${pk.mz.toFixed(4)}</td><td class="mono">${(pk.intensity * 100).toFixed(1)}%</td><td>${escapeHtml(pk.annotation || "Predicted ion")}</td></tr>`
      )
      .join("");
  } catch (err) {
    alert(`Simulation error: ${err.message}`);
  }
}

/* ==================== TAB 3: BENCHMARK ==================== */
async function loadBenchmark(force = false) {
  if (state.benchmarkLoaded && !force) return;
  $("#benchmarkKpis").innerHTML = `<div class="kpi-card"><div class="kpi-label">Running Evaluation</div><div class="kpi-value">...</div><div class="kpi-sub">Evaluating 64 noisy MS/MS spectra + LOO De Novo</div></div>`;

  try {
    const sw = parseFloat($("#simWeightSlider").value);
    const data = await apiGet(`/api/benchmark?sim_weight=${sw}`);
    state.benchmarkLoaded = true;

    const s1 = data.stage1_baseline;
    const s3 = data.stage3_reranked;
    const gain = data.reranking_gain;
    const dn = data.denovo_discovery_probe;

    $("#benchmarkKpis").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Stage 3 Top-1 Accuracy</div>
        <div class="kpi-value">${s3.top1_accuracy.toFixed(1)}%</div>
        <div class="kpi-sub">${gain.top1_delta_pct >= 0 ? "+" : ""}${gain.top1_delta_pct.toFixed(1)}% vs Stage 1 (${s1.top1_accuracy.toFixed(1)}%)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Stage 3 Top-10 Accuracy</div>
        <div class="kpi-value">${s3.top10_accuracy.toFixed(1)}%</div>
        <div class="kpi-sub">Stage 1: ${s1.top10_accuracy.toFixed(1)}% · ${escapeHtml(data.evaluated_spectra)} Spectra</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Mean Top-1 Tanimoto</div>
        <div class="kpi-value">${s3.mean_tanimoto.toFixed(3)}</div>
        <div class="kpi-sub">${gain.tanimoto_delta >= 0 ? "+" : ""}${gain.tanimoto_delta.toFixed(3)} vs Stage 1 (${s1.mean_tanimoto.toFixed(3)})</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Mean Top-1 MCES Dist.</div>
        <div class="kpi-value">${s3.mean_mces.toFixed(2)}</div>
        <div class="kpi-sub">Lower is better (Stage 1: ${s1.mean_mces.toFixed(2)})</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">De Novo Validity (LOO)</div>
        <div class="kpi-value">${dn.chemical_validity_pct.toFixed(0)}%</div>
        <div class="kpi-sub">${escapeHtml(dn.total_valid_denovo_generated)} valid novel mols · Best Tanimoto ${dn.mean_best_tanimoto.toFixed(2)}</div>
      </div>
    `;

    const metrics = [
      { label: "Top-1 Accuracy (%)", v1: s1.top1_accuracy, v3: s3.top1_accuracy, max: 100 },
      { label: "Top-5 Accuracy (%)", v1: s1.top5_accuracy, v3: s3.top5_accuracy, max: 100 },
      { label: "Top-10 Accuracy (%)", v1: s1.top10_accuracy, v3: s3.top10_accuracy, max: 100 },
      { label: "Mean Tanimoto (×100)", v1: s1.mean_tanimoto * 100, v3: s3.mean_tanimoto * 100, max: 100 },
    ];
    $("#benchmarkBarChart").innerHTML = metrics
      .map(
        (m) => `
      <div class="chart-bar-group">
        <div class="chart-bar-label"><span>${escapeHtml(m.label)}</span><span class="mono">S1: ${m.v1.toFixed(1)} &rarr; S3: <strong>${m.v3.toFixed(1)}</strong></span></div>
        <div class="bar-track"><div class="bar-fill bar-cyan" style="width:${(m.v1 / m.max) * 100}%"></div></div>
        <div class="bar-track"><div class="bar-fill bar-green" style="width:${(m.v3 / m.max) * 100}%"></div></div>
      </div>`
      )
      .join("");

    $("#litBenchmarkChart").innerHTML = data.literature_reference_benchmarks
      .map(
        (item) => `
      <div class="chart-bar-group">
        <div class="chart-bar-label">
          <span><strong>${escapeHtml(item.model)}</strong> <span class="muted">(${escapeHtml(item.task)})</span></span>
          <span class="mono">${escapeHtml(item.top1_pct)}% Top-1</span>
        </div>
        <div class="bar-track"><div class="bar-fill ${String(item.task || "").includes("De Novo") ? "bar-amber" : "bar-cyan"}" style="width:${Math.min(100, Math.max(0, Number(item.top1_pct) || 0))}%"></div></div>
        <div class="muted" style="font-size:0.74rem;">${escapeHtml(item.notes)}</div>
      </div>`
      )
      .join("");

    $("#benchmarkTableBody").innerHTML = data.per_compound
      .map(
        (r) => `
      <tr>
        <td><strong>${escapeHtml(r.name)}</strong></td>
        <td class="mono">${escapeHtml(r.formula)}</td>
        <td>${escapeHtml(r.drug_class)}</td>
        <td class="mono">${escapeHtml(r.stage1_rank ?? ">10")}</td>
        <td class="mono">${r.rank_improved ? `<strong style="color:#34d399;">${escapeHtml(r.stage3_rank)} (&uarr;)</strong>` : escapeHtml(r.stage3_rank ?? ">10")}</td>
        <td class="mono">${Number(r.stage1_tanimoto).toFixed(3)}</td>
        <td class="mono">${Number(r.stage3_tanimoto).toFixed(3)}</td>
        <td class="mono">${escapeHtml(r.stage3_mces)}</td>
      </tr>`
      )
      .join("");
  } catch (err) {
    $("#benchmarkKpis").innerHTML = `<div class="kpi-card">Error: ${escapeHtml(err.message)}</div>`;
  }
}

/* ==================== TAB 5: DOCS VIEWER ==================== */
async function loadDoc(name) {
  const el = $("#docContent");
  el.dataset.loaded = "true";
  if (state.docsCache[name]) {
    el.innerHTML = renderMarkdown(state.docsCache[name]);
    return;
  }
  el.innerHTML = "<p class='muted'>Loading documentation...</p>";
  try {
    const data = await apiGet(`/api/docs/${encodeURIComponent(name)}`);
    state.docsCache[name] = data.content;
    el.innerHTML = renderMarkdown(data.content);
  } catch (err) {
    el.innerHTML = `<p>Could not load document: ${escapeHtml(err.message)}</p>`;
  }
}

/* Lightweight safe Markdown -> HTML renderer (headings, tables, lists, code blocks, links) */
function renderMarkdown(md) {
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  let html = "";
  let inCode = false;
  let inUl = false;
  let inTable = false;

  const flushLists = () => {
    if (inUl) { html += "</ul>"; inUl = false; }
    if (inTable) { html += "</tbody></table>"; inTable = false; }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.trim().startsWith("```")) {
      flushLists();
      if (!inCode) {
        inCode = true;
        html += "<pre><code>";
      } else {
        inCode = false;
        html += "</code></pre>";
      }
      continue;
    }
    if (inCode) {
      html += escapeHtml(line) + "\n";
      continue;
    }

    // Tables
    if (line.trim().startsWith("|") && line.trim().endsWith("|")) {
      if (inUl) { html += "</ul>"; inUl = false; }
      const cells = line.trim().slice(1, -1).split("|").map((c) => c.trim());
      if (cells.every((c) => /^[-:]+$/.test(c))) continue;
      if (!inTable) {
        inTable = true;
        html += `<table><thead><tr>${cells.map((c) => `<th>${inlineMd(c)}</th>`).join("")}</tr></thead><tbody>`;
      } else {
        html += `<tr>${cells.map((c) => `<td>${inlineMd(c)}</td>`).join("")}</tr>`;
      }
      continue;
    } else if (inTable) {
      html += "</tbody></table>";
      inTable = false;
    }

    if (/^###\s+/.test(line)) { flushLists(); html += `<h3>${inlineMd(line.replace(/^###\s+/, ""))}</h3>`; continue; }
    if (/^##\s+/.test(line)) { flushLists(); html += `<h2>${inlineMd(line.replace(/^##\s+/, ""))}</h2>`; continue; }
    if (/^#\s+/.test(line)) { flushLists(); html += `<h1>${inlineMd(line.replace(/^#\s+/, ""))}</h1>`; continue; }

    if (/^\s*[-*]\s+/.test(line)) {
      if (!inUl) { html += "<ul>"; inUl = true; }
      html += `<li>${inlineMd(line.replace(/^\s*[-*]\s+/, ""))}</li>`;
      continue;
    }
    if (/^\s*\d+\.\s+/.test(line)) {
      if (!inUl) { html += "<ul>"; inUl = true; }
      html += `<li>${inlineMd(line.replace(/^\s*\d+\.\s+/, ""))}</li>`;
      continue;
    }

    if (line.trim() === "") {
      flushLists();
      continue;
    }
    flushLists();
    html += `<p>${inlineMd(line)}</p>`;
  }
  flushLists();
  return html;
}

function inlineMd(s) {
  let out = escapeHtml(s);
  out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  out = out.replace(/\*([^*]+)\*/g, "<em>$1</em>");
  out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  return out;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

document.addEventListener("DOMContentLoaded", initApp);
