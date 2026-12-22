/* SpecElucidate AI — Interactive Frontend Studio & Zero-CDN Documentation Renderer */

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
  heroPreset: "Caffeine",
  heroSvgCache: {},
};

const HERO_PRESETS = {
  Caffeine: {
    name: "Caffeine",
    formula: "C8H10N4O2",
    adduct: "[M+H]+",
    precursor_mz: 195.0877,
    filename: "caffeine_unknown.mgf",
    note: "Green peaks match simulated CID ions (\u2264 0.08 Da)",
    expPeaks: [
      { mz: 69.0447, intensity: 0.18 },
      { mz: 83.0604, intensity: 0.24 },
      { mz: 110.0713, intensity: 0.48 },
      { mz: 138.0662, intensity: 1.0 },
      { mz: 167.0564, intensity: 0.19 },
      { mz: 181.072, intensity: 0.42 },
      { mz: 195.0877, intensity: 0.85 },
    ],
    simPeaks: [
      { mz: 83.0604, intensity: 0.28, matched: true },
      { mz: 110.0713, intensity: 0.54, matched: true },
      { mz: 138.0662, intensity: 0.96, matched: true },
      { mz: 151.061, intensity: 0.26, matched: false },
      { mz: 181.072, intensity: 0.45, matched: true },
      { mz: 195.0877, intensity: 0.78, matched: true },
    ],
    fallbackSvg: `<svg viewBox="0 0 180 120" width="160" height="106" aria-hidden="true">
      <polygon points="48,45 72,31 96,45 96,73 72,87 48,73" fill="none" stroke="#0f4c81" stroke-width="2.2"/>
      <polygon points="96,45 123,36 138,59 123,82 96,73" fill="none" stroke="#0d9488" stroke-width="2.2"/>
      <circle cx="72" cy="31" r="4" fill="#e11d48"/><circle cx="48" cy="73" r="4" fill="#e11d48"/>
      <circle cx="123" cy="36" r="4" fill="#0f4c81"/><circle cx="123" cy="82" r="4" fill="#0f4c81"/>
    </svg>`,
  },
  Acetaminophen: {
    name: "Acetaminophen",
    formula: "C8H9NO2",
    adduct: "[M+H]+",
    precursor_mz: 152.0706,
    filename: "acetaminophen_unknown.json",
    note: "Recovered 100% de novo when hidden from DB",
    expPeaks: [
      { mz: 45.0335, intensity: 0.42 },
      { mz: 65.0386, intensity: 0.2 },
      { mz: 93.0335, intensity: 0.38 },
      { mz: 110.06, intensity: 1.0 },
      { mz: 134.06, intensity: 0.31 },
      { mz: 152.0706, intensity: 0.72 },
    ],
    simPeaks: [
      { mz: 65.0386, intensity: 0.24, matched: true },
      { mz: 93.0335, intensity: 0.44, matched: true },
      { mz: 110.06, intensity: 0.94, matched: true },
      { mz: 124.0757, intensity: 0.29, matched: false },
      { mz: 152.0706, intensity: 0.68, matched: true },
    ],
    fallbackSvg: `<svg viewBox="0 0 180 120" width="160" height="106" aria-hidden="true">
      <polygon points="56,42 80,28 104,42 104,70 80,84 56,70" fill="none" stroke="#0f4c81" stroke-width="2.2"/>
      <line x1="56" y1="56" x2="34" y2="56" stroke="#e11d48" stroke-width="2.2"/>
      <line x1="104" y1="56" x2="128" y2="56" stroke="#0d9488" stroke-width="2.2"/>
      <line x1="128" y1="56" x2="144" y2="40" stroke="#0f4c81" stroke-width="2.2"/>
      <line x1="128" y1="56" x2="144" y2="74" stroke="#e11d48" stroke-width="2.2"/>
      <circle cx="34" cy="56" r="4" fill="#e11d48"/><circle cx="128" cy="56" r="3.5" fill="#0d9488"/>
    </svg>`,
  },
  Aspirin: {
    name: "Aspirin",
    formula: "C9H8O4",
    adduct: "[M+H]+",
    precursor_mz: 181.0495,
    filename: "DRUG008 · Reference",
    note: "Diagnostic salicyloyl ion m/z 121.03 confirmed",
    expPeaks: [
      { mz: 47.0128, intensity: 0.38 },
      { mz: 79.0542, intensity: 0.36 },
      { mz: 93.0335, intensity: 0.25 },
      { mz: 121.0284, intensity: 1.0 },
      { mz: 139.0389, intensity: 0.68 },
      { mz: 163.039, intensity: 0.31 },
      { mz: 181.0495, intensity: 0.45 },
    ],
    simPeaks: [
      { mz: 79.0542, intensity: 0.34, matched: true },
      { mz: 121.0284, intensity: 0.96, matched: true },
      { mz: 139.0389, intensity: 0.64, matched: true },
      { mz: 153.0546, intensity: 0.32, matched: false },
      { mz: 181.0495, intensity: 0.48, matched: true },
    ],
    fallbackSvg: `<svg viewBox="0 0 180 120" width="160" height="106" aria-hidden="true">
      <polygon points="56,48 80,34 104,48 104,76 80,90 56,76" fill="none" stroke="#0f4c81" stroke-width="2.2"/>
      <line x1="80" y1="34" x2="80" y2="16" stroke="#e11d48" stroke-width="2.2"/>
      <line x1="104" y1="48" x2="128" y2="34" stroke="#0d9488" stroke-width="2.2"/>
      <line x1="128" y1="34" x2="148" y2="46" stroke="#e11d48" stroke-width="2.2"/>
      <circle cx="80" cy="16" r="4" fill="#e11d48"/><circle cx="148" cy="46" r="4" fill="#e11d48"/>
    </svg>`,
  },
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
  benchmark: "Honest Benchmarks & Generalization — SpecElucidate AI",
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

/* ==================== HERO INTERACTIVE SPECIMEN SWITCHER ==================== */
function renderHeroMirrorSvg(preset) {
  const W = 290;
  const H = 132;
  const midY = 66;
  const halfH = 44;
  const padL = 14;
  const padR = 14;
  const allMz = [...preset.expPeaks.map((p) => p.mz), ...preset.simPeaks.map((p) => p.mz)];
  const minMz = Math.max(0, Math.floor((Math.min(...allMz, 40) - 12) / 10) * 10);
  const maxMz = Math.ceil((Math.max(...allMz, 180) + 14) / 10) * 10;
  const sx = (mz) => padL + ((mz - minMz) / Math.max(1, maxMz - minMz)) * (W - padL - padR);

  const matchedExp = new Set(
    preset.simPeaks.filter((s) => s.matched).map((s) => s.mz.toFixed(1))
  );

  let expSvg = "";
  preset.expPeaks.forEach((p, idx) => {
    const x = sx(p.mz);
    const y = midY - p.intensity * halfH;
    const hit = matchedExp.has(p.mz.toFixed(1));
    const col = hit ? "#0d9488" : "#0f4c81";
    expSvg += `<line class="hero-peak" style="animation-delay:${(idx * 0.25).toFixed(2)}s" x1="${x.toFixed(1)}" y1="${midY}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="${col}" stroke-width="${hit ? 3.2 : 2.2}" stroke-linecap="round"/>`;
    if (p.intensity >= 0.65) {
      expSvg += `<text x="${x.toFixed(1)}" y="${Math.max(11, y - 4).toFixed(1)}" text-anchor="middle" fill="${col}" font-size="8.5" font-weight="700">${p.mz.toFixed(1)}</text>`;
    }
  });

  let simSvg = "";
  preset.simPeaks.forEach((p, idx) => {
    const x = sx(p.mz);
    const y = midY + p.intensity * halfH;
    const col = p.matched ? "#0d9488" : "#d97706";
    simSvg += `<line class="hero-peak" style="animation-delay:${(idx * 0.22 + 0.1).toFixed(2)}s" x1="${x.toFixed(1)}" y1="${midY}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="${col}" stroke-width="${p.matched ? 3.2 : 2.2}" stroke-linecap="round"/>`;
  });

  return `
    <svg viewBox="0 0 ${W} ${H}" class="hero-svg" role="img" aria-label="${escapeHtml(preset.name)} interactive mirror spectrum preview">
      <line x1="${padL}" y1="24" x2="${W - padR}" y2="24" stroke="#e2ebe6" stroke-dasharray="3,3"/>
      <line x1="${padL}" y1="108" x2="${W - padR}" y2="108" stroke="#e2ebe6" stroke-dasharray="3,3"/>
      <line x1="${padL}" y1="${midY}" x2="${W - padR}" y2="${midY}" stroke="#64748b" stroke-width="1.2"/>
      <text x="${padL}" y="14" fill="#0f4c81" font-size="8.5" font-weight="700">Exp. MS/MS</text>
      <text x="${padL}" y="${H - 5}" fill="#d97706" font-size="8.5" font-weight="700">Sim. Check</text>
      ${expSvg}
      ${simSvg}
    </svg>`;
}

async function selectHeroPreset(name) {
  const preset = HERO_PRESETS[name] || HERO_PRESETS.Caffeine;
  state.heroPreset = preset.name;

  $$(".hero-preset-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.heroPreset === preset.name);
  });

  if ($("#heroSpecimenTitle")) $("#heroSpecimenTitle").textContent = `${preset.name} \u00B7 ${preset.formula}`;
  if ($("#heroSpecimenMz")) $("#heroSpecimenMz").textContent = `${preset.adduct} ${preset.precursor_mz.toFixed(2)} Da`;
  if ($("#heroSpecimenNote")) $("#heroSpecimenNote").textContent = preset.note;
  if ($("#heroSpecimenFile")) $("#heroSpecimenFile").textContent = preset.filename;
  if ($("#heroMirrorPreview")) $("#heroMirrorPreview").innerHTML = renderHeroMirrorSvg(preset);

  const molBox = $("#heroMolPreview");
  if (molBox) {
    if (state.heroSvgCache[preset.name]) {
      molBox.innerHTML = state.heroSvgCache[preset.name];
    } else {
      molBox.innerHTML = preset.fallbackSvg;
      const rec = state.library.find((r) => (r.name || "").toLowerCase() === preset.name.toLowerCase());
      if (rec) {
        try {
          const detail = await apiGet(`/api/library/${encodeURIComponent(rec.id)}`);
          if (detail && detail.svg) {
            state.heroSvgCache[preset.name] = detail.svg;
            if (state.heroPreset === preset.name) {
              molBox.innerHTML = detail.svg;
            }
          }
        } catch (_err) {
          // Keep fallback SVG cleanly
        }
      }
    }
  }
}

function initHeroSwitcher() {
  $$(".hero-preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => selectHeroPreset(btn.dataset.heroPreset));
  });
  if ($("#heroOpenPresetBtn")) {
    $("#heroOpenPresetBtn").addEventListener("click", () => {
      const rec = state.library.find((r) => (r.name || "").toLowerCase() === state.heroPreset.toLowerCase());
      if (rec) {
        loadCompoundIntoInput(rec);
        runElucidation();
      }
    });
  }
  selectHeroPreset("Caffeine");
}

/* ==================== PROVENANCE & SAMPLE MATCHING ==================== */
function updateProvenanceBanners(samplesCount = null) {
  if (state.library.length > 0) {
    const uniqueFormulas = new Set(state.library.map((r) => r.formula).filter(Boolean)).size;
    const uniqueClasses = new Set(state.library.map((r) => r.drug_class).filter(Boolean)).size;
    const summaryText = `(${state.library.length} curated drugs, metabolites & isomers; ${uniqueFormulas} formulas; ${uniqueClasses} classes)`;
    if ($("#dashLibCount")) $("#dashLibCount").textContent = `${state.library.length} Drugs`;
    if ($("#studioDatasetStats")) $("#studioDatasetStats").textContent = summaryText;
    if ($("#workflowDatasetStats")) $("#workflowDatasetStats").textContent = summaryText;
  }
  if (typeof samplesCount === "number") {
    const sampleText = `(${samplesCount} .mgf / .json files)`;
    if ($("#studioSampleStats")) $("#studioSampleStats").textContent = sampleText;
    if ($("#workflowSampleStats")) $("#workflowSampleStats").textContent = sampleText;
  }
}

function matchLibraryCompound({ title = "", filename = "", formula = "", precursor_mz = null }) {
  if (!state.library.length) return null;
  const haystack = `${title} ${filename}`.toLowerCase();

  const byNameLen = [...state.library].sort((a, b) => (b.name || "").length - (a.name || "").length);
  for (const rec of byNameLen) {
    const nameLower = (rec.name || "").trim().toLowerCase();
    if (nameLower && haystack.includes(nameLower)) {
      if (precursor_mz == null || Math.abs(rec.precursor_mz - Number(precursor_mz)) <= 0.5) {
        return rec;
      }
    }
  }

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
    el.innerHTML = `<strong>${reason}:</strong> No matching DB reference &bull; Unknown discovery mode.`;
  }
}

function renderSampleQueries(samples, errorMsg = "") {
  const container = $("#sampleQueriesList");
  const statusEl = $("#sampleQueriesStatus");
  if (!container) return;

  if (errorMsg) {
    if (statusEl) statusEl.textContent = "Unavailable";
    container.innerHTML = `<div class="muted" style="grid-column:1/-1;font-size:0.78rem;">Built-in sample list unavailable (${escapeHtml(errorMsg)}).</div>`;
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

/* ==================== LIBRARY & APP INITIALIZATION ==================== */
async function initApp() {
  initTabs();
  initHeroSwitcher();
  bindControls();

  try {
    const [health, lib] = await Promise.all([apiGet("/api/health"), apiGet("/api/library")]);
    state.library = lib.items || [];
    $("#statusText").textContent = `Ready \u00B7 ${health.library_size} Drugs`;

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
    selectHeroPreset(state.heroPreset);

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
  $("#formulaInput").value = "";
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

  $$(".sim-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("#simSmilesInput").value = btn.dataset.smiles;
      runSimulation();
    });
  });
  $("#runSimulateBtn").addEventListener("click", () => runSimulation());

  $("#runBenchmarkBtn").addEventListener("click", () => loadBenchmark(true));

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

/* ==================== DATASET INSPECTOR ==================== */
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
  $("#stage1Meta").textContent = `${res.summary.stage1_candidates} DB hits \u00B7 ${res.timings_ms.stage1_retrieval} ms`;
  $("#stage2Meta").textContent = `${res.summary.stage2_denovo_generated} novel \u00B7 ${res.timings_ms.stage2_denovo} ms`;
  $("#stage3Meta").textContent = `Top-1: ${res.summary.stage3_top1_name || "-"} \u00B7 ${res.timings_ms.stage3_simulation_rerank} ms`;

  const banner = $("#rerankBanner");
  if (res.summary.top1_changed_by_rerank) {
    banner.innerHTML = `<span class="badge badge-novelty">Stage 3 Promoted Top-1 (${escapeHtml(res.summary.stage1_top1_name)} &rarr; ${escapeHtml(res.summary.stage3_top1_name)})</span>`;
  } else {
    banner.innerHTML = `<span class="badge badge-db">Stage 3 Confirmed Top-1 \u00B7 ${escapeHtml(res.timings_ms.total)} ms</span>`;
  }

  const fpEl = $("#fpHeatmap");
  fpEl.innerHTML = res.predicted_fingerprint_top_bits
    .map((b) => {
      const alpha = Math.max(0.16, Math.min(1, b.probability));
      return `<div class="fp-cell" style="background: rgba(13,148,136,${alpha.toFixed(2)});" title="ECFP4 Bit #${escapeHtml(b.bit)}: ${(b.probability * 100).toFixed(1)}% probability"></div>`;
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

      let deltaBadge = `<span class="badge badge-info">#${escapeHtml(c.rank_stage1)} &rarr; #${escapeHtml(c.rank_stage3)}</span>`;
      if (c.rank_delta > 0) {
        deltaBadge = `<span class="badge badge-up">&uarr; +${escapeHtml(c.rank_delta)} (#${escapeHtml(c.rank_stage1)}&rarr;#${escapeHtml(c.rank_stage3)})</span>`;
      } else if (c.rank_delta < 0) {
        deltaBadge = `<span class="badge badge-down">&darr; ${escapeHtml(c.rank_delta)} (#${escapeHtml(c.rank_stage1)}&rarr;#${escapeHtml(c.rank_stage3)})</span>`;
      }

      const gtRow =
        c.gt_tanimoto !== undefined
          ? `<span>GT Tan: <strong>${Number(c.gt_tanimoto).toFixed(2)}</strong></span><span>MCES: <strong>${escapeHtml(c.gt_mces)}</strong></span>`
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
            <span>Stage 1 FP</span>
            <div class="bar-track"><div class="bar-fill bar-cyan" style="width:${(c.retrieval_score * 100).toFixed(1)}%"></div></div>
            <span class="mono">${(c.retrieval_score * 100).toFixed(0)}%</span>
          </div>
          <div class="score-row">
            <span>Stage 3 Sim</span>
            <div class="bar-track"><div class="bar-fill bar-amber" style="width:${(c.simulation_score * 100).toFixed(1)}%"></div></div>
            <span class="mono">${(c.simulation_score * 100).toFixed(0)}%</span>
          </div>
        </div>
        <div class="cand-props">
          <span>${escapeHtml(c.formula)}</span>
          <span>m/z ${Number(c.precursor_mz).toFixed(2)}</span>
          <span>&Delta; ${Number(c.mass_error_da).toFixed(2)} Da</span>
          <span>Peaks ${escapeHtml(c.matched_peaks_count)}</span>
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

  $("#mirrorTitle").textContent = `Mirror MS/MS Plot: Query vs. #${cand.rank_stage3} ${cand.name}`;
  $("#mirrorMetrics").innerHTML = `
    <div class="metric-chip">Cosine: <strong>${(cand.cosine_similarity * 100).toFixed(1)}%</strong></div>
    <div class="metric-chip">Mod-Cos: <strong>${(cand.modified_cosine * 100).toFixed(1)}%</strong></div>
    <div class="metric-chip">Matched: <strong>${escapeHtml(cand.matched_peaks_count)}</strong></div>
    <div class="metric-chip">Final: <strong>${(cand.final_score * 100).toFixed(1)}%</strong></div>
  `;

  drawMirrorPlot($("#mirrorPlotContainer"), query.peaks, cand.simulated_peaks, cand.matched_peaks || []);
}

/* ==================== CUSTOM SVG MIRROR & STICK PLOTS ==================== */
function drawMirrorPlot(container, expPeaks, simPeaks, matchedPairs) {
  const W = 820;
  const H = 276;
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
    grid += `<line x1="${x}" y1="${padT}" x2="${x}" y2="${H - padB}" stroke="#e2ebe6" stroke-dasharray="3,3"/>`;
    grid += `<text x="${x}" y="${H - 10}" text-anchor="middle" fill="#475569" font-size="11">${mzVal.toFixed(0)}</text>`;
  }

  let expSvg = "";
  for (const p of expPeaks) {
    const x = scaleX(p.mz);
    const y = midY - p.intensity * halfH;
    const isMatch = matchedExpSet.has(p.mz.toFixed(3));
    const color = isMatch ? "#0d9488" : "#0f4c81";
    expSvg += `<line x1="${x}" y1="${midY}" x2="${x}" y2="${y}" stroke="${color}" stroke-width="${isMatch ? 3.2 : 2.1}" stroke-linecap="round">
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
    const color = isMatch ? "#0d9488" : "#d97706";
    simSvg += `<line x1="${x}" y1="${midY}" x2="${x}" y2="${y}" stroke="${color}" stroke-width="${isMatch ? 3.2 : 2.1}" stroke-linecap="round">
      <title>Simulated Peak: m/z ${p.mz.toFixed(4)} | Int ${(p.intensity * 100).toFixed(1)}% | ${escapeHtml(p.annotation || "")}</title></line>`;
    if (p.intensity >= 0.48 || isMatch) {
      simSvg += `<text x="${x}" y="${y + 11}" text-anchor="middle" fill="${color}" font-size="9.5" font-weight="600">${p.mz.toFixed(1)}</text>`;
    }
  }

  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="276">
      ${grid}
      <line x1="${padL}" y1="${midY}" x2="${W - padR}" y2="${midY}" stroke="#64748b" stroke-width="1.4"/>
      <text x="${padL - 8}" y="${padT + 10}" text-anchor="end" fill="#0f4c81" font-size="10">100%</text>
      <text x="${padL - 8}" y="${midY + 4}" text-anchor="end" fill="#64748b" font-size="10">0%</text>
      <text x="${padL - 8}" y="${H - padB - 2}" text-anchor="end" fill="#d97706" font-size="10">100%</text>
      <text x="${W - padR}" y="${padT + 10}" text-anchor="end" fill="#0f4c81" font-size="10.5" font-weight="700">&uarr; Experimental MS/MS</text>
      <text x="${W - padR}" y="${H - padB - 4}" text-anchor="end" fill="#d97706" font-size="10.5" font-weight="700">&darr; Forward Simulated MS/MS</text>
      ${expSvg}
      ${simSvg}
      <text x="${W / 2}" y="${H - 1}" text-anchor="middle" fill="#475569" font-size="10">Mass-to-Charge Ratio (m/z, Da)</text>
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
    bars += `<line x1="${x}" y1="${baseY}" x2="${x}" y2="${y}" stroke="#0d9488" stroke-width="2.6" stroke-linecap="round">
      <title>m/z ${p.mz.toFixed(4)} (${(p.intensity * 100).toFixed(1)}%) — ${escapeHtml(p.annotation || "")}</title></line>`;
    if (p.intensity >= 0.36) {
      bars += `<text x="${x}" y="${y - 5}" text-anchor="middle" fill="#0f4c81" font-size="9.5" font-weight="600">${p.mz.toFixed(1)}</text>`;
    }
  }

  let ticks = "";
  for (let i = 0; i <= 5; i++) {
    const mzVal = minMz + (i / 5) * (maxMz - minMz);
    const x = scaleX(mzVal);
    ticks += `<text x="${x}" y="${H - 12}" text-anchor="middle" fill="#475569" font-size="10.5">${mzVal.toFixed(0)}</text>`;
  }

  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="250">
      <line x1="${padL}" y1="${baseY}" x2="${W - padR}" y2="${baseY}" stroke="#64748b" stroke-width="1.4"/>
      <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${baseY}" stroke="#94a3b8" stroke-width="1"/>
      <text x="${padL - 8}" y="${padT + 8}" text-anchor="end" fill="#475569" font-size="10">100%</text>
      <text x="${padL - 8}" y="${baseY}" text-anchor="end" fill="#475569" font-size="10">0%</text>
      ${ticks}
      ${bars}
      <text x="${W / 2}" y="${H - 1}" text-anchor="middle" fill="#475569" font-size="10">Simulated Fragment m/z (Da)</text>
    </svg>`;
}

/* ==================== FORWARD SIMULATOR ==================== */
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
      <div class="prop-box"><div class="k">QED</div><div class="v">${escapeHtml(p.qed)}</div></div>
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

/* ==================== HONEST BENCHMARK & GENERALIZATION AUDIT ==================== */
async function loadBenchmark(force = false) {
  if (state.benchmarkLoaded && !force) return;
  const label = force ? "Re-running live 8-fold blind test..." : "Loading benchmark results...";
  $("#benchmarkKpis").innerHTML = `<div class="kpi-card"><div class="kpi-label">${label}</div><div class="kpi-value">...</div><div class="kpi-sub">64 unseen molecules across 8 folds</div></div>`;

  try {
    const sw = parseFloat($("#simWeightSlider").value);
    const url = force ? `/api/benchmark?sim_weight=${sw}&recompute=true` : `/api/benchmark?sim_weight=${sw}`;
    const data = await apiGet(url);
    state.benchmarkLoaded = true;
    renderBenchmark(data);
  } catch (err) {
    $("#benchmarkKpis").innerHTML = `<div class="kpi-card is-watermelon">Error: ${escapeHtml(err.message)}</div>`;
  }
}

function renderBenchmark(data) {
  const s1 = data.stage1_baseline || {};
  const s3 = data.stage3_reranked || {};
  const gain = data.reranking_gain || {};
  const dn = data.denovo_discovery_probe || {};
  const cmp = data.train_vs_held_out_comparison || {};
  const mem = cmp.train_memorized_in_library || {};
  const held = cmp.held_out_unseen_cv || {};
  const gap = cmp.generalization_gap || {};
  const subs = data.held_out_subgroups || {};
  const analog = subs.analog_supported || {};
  const isolated = subs.scaffold_isolated || {};
  const reg = data.regularization_and_generalization_checks || {};

  const memTop1 = Number(mem.stage3_top1_accuracy ?? mem.stage1_top1_accuracy ?? 100.0);
  const unseenTop1 = Number(held.stage1_plus_2_plus_3_top1_accuracy ?? s3.top1_accuracy ?? 0);
  const gapPp = Number(gap.top1_gap_pp ?? (memTop1 - unseenTop1));
  const analogAfterTop1 = Number(analog.after_stage3?.top1_accuracy ?? held.analog_supported_top1_accuracy ?? 0);
  const analogBeforeTop1 = Number(analog.before_stage3?.top1_accuracy ?? 0);
  const isoAfterTop1 = Number(isolated.after_stage3?.top1_accuracy ?? held.scaffold_isolated_top1_accuracy ?? 0);

  if ($("#memTop1Val")) $("#memTop1Val").textContent = `${memTop1.toFixed(2)}%`;
  if ($("#memSubText")) {
    $("#memSubText").textContent = mem.note || "Evaluated on perturbed copies of memorized training compounds in DB.";
  }
  if ($("#genGapBadge")) $("#genGapBadge").textContent = `-${Math.abs(gapPp).toFixed(2)} pp`;
  if ($("#genGapSub")) {
    $("#genGapSub").textContent = `Tanimoto gap ${(Number(gap.tanimoto_gap ?? (1.0 - (s3.mean_tanimoto || 0)))).toFixed(3)} \u00B7 MCES gap +${Math.abs(Number(gap.mces_gap ?? s3.mean_mces ?? 0)).toFixed(2)}`;
  }
  if ($("#unseenTop1Val")) $("#unseenTop1Val").textContent = `${unseenTop1.toFixed(2)}%`;
  if ($("#unseenSubText")) {
    $("#unseenSubText").textContent = `${analogAfterTop1.toFixed(2)}% Analog-Supported (n=${analog.n ?? 28}) \u00B7 ${isoAfterTop1.toFixed(2)}% Scaffold-Isolated (n=${isolated.n ?? 36})`;
  }

  $("#benchmarkKpis").innerHTML = `
    <div class="kpi-card is-emerald">
      <div class="kpi-label">Unseen Top-1 (Stage 1+2+3)</div>
      <div class="kpi-value">${Number(s3.top1_accuracy || 0).toFixed(2)}%</div>
      <div class="kpi-sub">${gain.top1_delta_pct >= 0 ? "+" : ""}${Number(gain.top1_delta_pct || 0).toFixed(2)} pp vs S1 (${Number(s1.top1_accuracy || 0).toFixed(2)}%)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Unseen Top-10 Accuracy</div>
      <div class="kpi-value">${Number(s3.top10_accuracy || 0).toFixed(2)}%</div>
      <div class="kpi-sub">Top-5: ${Number(s3.top5_accuracy || 0).toFixed(2)}% \u00B7 ${escapeHtml(data.evaluated_spectra)} Unseen</div>
    </div>
    <div class="kpi-card is-emerald">
      <div class="kpi-label">Analog-Supported Top-1</div>
      <div class="kpi-value">${analogAfterTop1.toFixed(2)}%</div>
      <div class="kpi-sub">Before Stage 3: ${analogBeforeTop1.toFixed(2)}% (n=${escapeHtml(analog.n ?? 28)})</div>
    </div>
    <div class="kpi-card is-watermelon">
      <div class="kpi-label">Scaffold-Isolated Top-1</div>
      <div class="kpi-value">${isoAfterTop1.toFixed(2)}%</div>
      <div class="kpi-sub">Novel cores (n=${escapeHtml(isolated.n ?? 36)}) \u00B7 Honest boundary</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">De Novo Validity &amp; Tanimoto</div>
      <div class="kpi-value">${Number(dn.chemical_validity_pct ?? 100).toFixed(0)}%</div>
      <div class="kpi-sub">${escapeHtml(dn.total_valid_denovo_generated ?? 0)} valid \u00B7 Mean Tan ${Number(s3.mean_tanimoto || 0).toFixed(3)}</div>
    </div>
  `;

  const metrics = [
    { label: "Top-1 Accuracy (%)", v1: Number(s1.top1_accuracy || 0), v3: Number(s3.top1_accuracy || 0), max: 100 },
    { label: "Top-5 Accuracy (%)", v1: Number(s1.top5_accuracy || 0), v3: Number(s3.top5_accuracy || 0), max: 100 },
    { label: "Top-10 Accuracy (%)", v1: Number(s1.top10_accuracy || 0), v3: Number(s3.top10_accuracy || 0), max: 100 },
    { label: "Mean Tanimoto (\u00D7100)", v1: Number(s1.mean_tanimoto || 0) * 100, v3: Number(s3.mean_tanimoto || 0) * 100, max: 100 },
  ];
  $("#benchmarkBarChart").innerHTML = metrics
    .map(
      (m) => `
    <div class="chart-bar-group">
      <div class="chart-bar-label"><span>${escapeHtml(m.label)}</span><span class="mono">S1+2: ${m.v1.toFixed(2)} &rarr; S3: <strong>${m.v3.toFixed(2)}</strong></span></div>
      <div class="bar-track"><div class="bar-fill bar-cyan" style="width:${(m.v1 / m.max) * 100}%"></div></div>
      <div class="bar-track"><div class="bar-fill bar-green" style="width:${(m.v3 / m.max) * 100}%"></div></div>
    </div>`
    )
    .join("");

  if ($("#subgroupBenchmarkChart")) {
    const subBars = [
      {
        label: `Analog-Supported (Tan \u2265 0.45, n=${analog.n ?? 28})`,
        v1: analogBeforeTop1,
        v3: analogAfterTop1,
        cls: "bar-green",
      },
      {
        label: `Scaffold-Isolated (Tan < 0.45, n=${isolated.n ?? 36})`,
        v1: Number(isolated.before_stage3?.top1_accuracy ?? 0),
        v3: isoAfterTop1,
        cls: "bar-watermelon",
      },
    ];
    $("#subgroupBenchmarkChart").innerHTML = subBars
      .map(
        (sb) => `
      <div class="chart-bar-group">
        <div class="chart-bar-label"><span>${escapeHtml(sb.label)}</span><span class="mono">${sb.v1.toFixed(2)}% &rarr; <strong>${sb.v3.toFixed(2)}%</strong></span></div>
        <div class="bar-track"><div class="bar-fill bar-cyan" style="width:${Math.max(1, sb.v1)}%"></div></div>
        <div class="bar-track"><div class="bar-fill ${sb.cls}" style="width:${Math.max(1, sb.v3)}%"></div></div>
      </div>`
      )
      .join("");
  }

  $("#litBenchmarkChart").innerHTML = (data.literature_reference_benchmarks || [])
    .map(
      (item) => `
    <div class="chart-bar-group">
      <div class="chart-bar-label">
        <span><strong>${escapeHtml(item.model)}</strong> <span class="muted">(${escapeHtml(item.task)})</span></span>
        <span class="mono">${escapeHtml(item.top1_pct)}% Top-1</span>
      </div>
      <div class="bar-track"><div class="bar-fill ${String(item.task || "").includes("Unseen") || String(item.task || "").includes("De Novo") ? "bar-green" : "bar-cyan"}" style="width:${Math.min(100, Math.max(0, Number(item.top1_pct) || 0))}%"></div></div>
      <div class="muted" style="font-size:0.74rem;">${escapeHtml(item.notes)}</div>
    </div>`
    )
    .join("");

  // Regularization & Zero-Leakage Audit
  if ($("#regProfileBox")) {
    const s1Reg = reg.stage1_regularization || {};
    const s3Reg = reg.stage3_regularization || {};
    const probe = reg.regularized_probe || {};
    $("#regProfileBox").innerHTML = `
      <div class="audit-check-row">
        <div><strong>Stage 1 Retriever MLP</strong><div class="muted">Layers ${escapeHtml(JSON.stringify(s1Reg.hidden_layers || [256, 256]))} \u00B7 ${escapeHtml(s1Reg.augmentations_per_mol || 9)}\u00D7 aug</div></div>
        <span class="badge badge-info mono">L2 \u03B1=${escapeHtml(s1Reg.l2_alpha ?? 0.001)}</span>
      </div>
      <div class="audit-check-row">
        <div><strong>Stage 3 Simulator MLP</strong><div class="muted">Layers ${escapeHtml(JSON.stringify(s3Reg.hidden_layers || [256, 256]))} \u00B7 early_stop=${escapeHtml(s3Reg.early_stopping ?? false)}</div></div>
        <span class="badge badge-info mono">L2 \u03B1=${escapeHtml(s3Reg.l2_alpha ?? 0.001)}</span>
      </div>
      ${
        probe && (probe.baseline_alpha !== undefined || probe.regularized_alpha !== undefined)
          ? `<div class="audit-check-row">
              <div><strong>Fold Probe (\u03B1=${escapeHtml(probe.baseline_alpha ?? 0.001)} vs. \u03B1=${escapeHtml(probe.regularized_alpha ?? 0.01)})</strong>
              <div class="muted">${escapeHtml(probe.summary || `Unseen Tanimoto: ${Number(probe.baseline_unseen_tanimoto || 0).toFixed(3)} vs. ${Number(probe.regularized_unseen_tanimoto || 0).toFixed(3)}`)}</div></div>
              <span class="badge badge-db">Audited</span>
            </div>`
          : ""
      }
    `;
  }

  if ($("#leakageChecksBox")) {
    const checks = reg.leakage_and_validity_checks || [];
    $("#leakageChecksBox").innerHTML = checks
      .map((chk) => {
        const isWarn = String(chk.status || "").toUpperCase() === "WARN";
        return `
        <div class="audit-check-row">
          <div>
            <strong>${escapeHtml(chk.check)}</strong>
            <div class="muted">${escapeHtml(chk.detail)}</div>
          </div>
          <span class="badge ${isWarn ? "badge-watermelon" : "badge-db"}">${escapeHtml(chk.status)}</span>
        </div>`;
      })
      .join("");
  }

  if ($("#generalizationGapText")) {
    $("#generalizationGapText").textContent =
      data.generalization_gap_explanation ||
      "Memorized in-library evaluation tests perturbed copies of compounds present in Stage 1 training weights, the retrieval DB, and Stage 3's known peak cache (~100%). Strict leak-free 8-fold CV holds out 8 completely unseen compounds per fold with formula=None, revealing 17.19% overall Top-1 (39.29% on analog-supported vs. 0.00% on scaffold-isolated).";
  }

  $("#benchmarkTableBody").innerHTML = (data.per_compound || [])
    .map((r) => {
      const subBadge =
        r.subgroup === "analog_supported"
          ? `<span class="badge badge-db">Analog</span>`
          : `<span class="badge badge-watermelon">Isolated</span>`;
      const s3RankCell = r.rank_improved
        ? `<strong style="color:var(--emerald-deep);">${escapeHtml(r.stage3_rank)} (&uarr;)</strong>`
        : escapeHtml(r.stage3_rank ?? ">10");
      return `
      <tr>
        <td><strong>${escapeHtml(r.name)}</strong></td>
        <td class="mono">${escapeHtml(r.formula)}</td>
        <td class="mono">F${escapeHtml(r.fold ?? "-")}</td>
        <td>${subBadge}</td>
        <td class="mono">${escapeHtml(r.stage1_rank ?? ">10")}</td>
        <td class="mono">${s3RankCell}</td>
        <td class="mono">${Number(r.stage3_tanimoto || 0).toFixed(3)}</td>
        <td class="mono">${escapeHtml(r.stage3_mces)}</td>
      </tr>`;
    })
    .join("");
}

/* ==================== DOCUMENTATION VIEWER ==================== */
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

/* ==================== ZERO-CDN PURE-JS LATEX MATH RENDERER ==================== */
const LATEX_SYMBOLS = {
  cdot: " &middot; ",
  times: " &times; ",
  in: " &isin; ",
  notin: " &notin; ",
  cap: " &cap; ",
  cup: " &cup; ",
  subset: " &sub; ",
  subseteq: " &sube; ",
  Delta: "&Delta;",
  alpha: "&alpha;",
  beta: "&beta;",
  gamma: "&gamma;",
  delta: "&delta;",
  epsilon: "&epsilon;",
  theta: "&theta;",
  lambda: "&lambda;",
  mu: "&mu;",
  pi: "&pi;",
  sigma: "&sigma;",
  Sigma: "&Sigma;",
  Omega: "&Omega;",
  le: " &le; ",
  leq: " &le; ",
  ge: " &ge; ",
  geq: " &ge; ",
  neq: " &ne; ",
  approx: " &approx; ",
  sim: " &sim; ",
  to: " &rarr; ",
  rightarrow: " &rarr; ",
  leftarrow: " &larr; ",
  leftrightarrow: " &harr; ",
  Rightarrow: " &rArr; ",
  infty: "&infin;",
  pm: "&plusmn;",
  sum: "&sum;",
  prod: "&prod;",
};

const LATEX_OPS = new Set(["exp", "log", "ln", "max", "min", "arg", "sin", "cos", "tan"]);
const LATEX_BB = { I: "&#x1D540;", R: "&#x211D;", N: "&#x2115;", Z: "&#x2124;", E: "&#x1D53C;" };

function renderLatexMath(tex, isDisplay = false) {
  const src = String(tex || "").trim();
  let pos = 0;

  function skipWs() {
    while (pos < src.length && /\s/.test(src[pos])) pos++;
  }

  function readBracedRaw() {
    skipWs();
    if (src[pos] !== "{") {
      return src[pos++] || "";
    }
    pos++; // '{'
    let depth = 1;
    let out = "";
    while (pos < src.length && depth > 0) {
      const ch = src[pos++];
      if (ch === "\\" && pos < src.length) {
        const next = src[pos++];
        if (next === "_" || next === "{" || next === "}" || next === "%" || next === "&") {
          out += next;
        } else {
          out += "\\" + next;
        }
      } else if (ch === "{") {
        depth++;
        out += ch;
      } else if (ch === "}") {
        depth--;
        if (depth > 0) out += ch;
      } else {
        out += ch;
      }
    }
    return out;
  }

  function parseGroupOrAtom() {
    skipWs();
    if (pos >= src.length) return "";
    if (src[pos] === "{") {
      pos++;
      const inner = parseExpr("}");
      if (src[pos] === "}") pos++;
      return inner;
    }
    return parseSingleAtom();
  }

  function parseSingleAtom() {
    skipWs();
    if (pos >= src.length) return "";
    const ch = src[pos];
    if (ch === "\\") {
      pos++;
      if (pos >= src.length) return "";
      const next = src[pos];
      if (!/[a-zA-Z]/.test(next)) {
        pos++;
        if (next === "," || next === ";" || next === " ") return "&thinsp;";
        return escapeHtml(next);
      }
      let cmd = "";
      while (pos < src.length && /[a-zA-Z]/.test(src[pos])) {
        cmd += src[pos++];
      }
      if (cmd === "frac") {
        const num = parseGroupOrAtom();
        const den = parseGroupOrAtom();
        return `<span class="math-frac"><span class="math-num">${num}</span><span class="math-den">${den}</span></span>`;
      }
      if (cmd === "sqrt") {
        skipWs();
        if (src[pos] === "[") {
          while (pos < src.length && src[pos] !== "]") pos++;
          if (src[pos] === "]") pos++;
        }
        const body = parseGroupOrAtom();
        return `<span class="math-sqrt"><span class="math-sqrt-sym">&radic;</span><span class="math-sqrt-body">${body}</span></span>`;
      }
      if (cmd === "hat" || cmd === "bar" || cmd === "tilde") {
        const body = parseGroupOrAtom();
        return `<span class="math-hat">${body}</span>`;
      }
      if (cmd === "text" || cmd === "mathrm" || cmd === "operatorname") {
        const raw = readBracedRaw();
        return `<span class="math-text">${escapeHtml(raw)}</span>`;
      }
      if (cmd === "mathbb") {
        const raw = readBracedRaw().trim();
        return `<span class="math-op">${LATEX_BB[raw] || escapeHtml(raw)}</span>`;
      }
      if (cmd === "left" || cmd === "right") {
        skipWs();
        if (pos < src.length) {
          if (src[pos] === "\\") {
            pos++;
            const esc = src[pos++] || "";
            return `<span class="math-delim">${escapeHtml(esc)}</span>`;
          }
          const d = src[pos++];
          if (d === ".") return "";
          return `<span class="math-delim">${escapeHtml(d)}</span>`;
        }
        return "";
      }
      if (LATEX_SYMBOLS[cmd]) return LATEX_SYMBOLS[cmd];
      if (LATEX_OPS.has(cmd)) return `<span class="math-op">${escapeHtml(cmd)}</span>`;
      return `<span class="math-op">${escapeHtml(cmd)}</span>`;
    }

    pos++;
    if (/[a-zA-Z]/.test(ch)) {
      return `<span class="math-var">${escapeHtml(ch)}</span>`;
    }
    if (ch === "=") return " = ";
    if (ch === "+") return " + ";
    if (ch === "-") return " &minus; ";
    if (ch === ",") return ", ";
    return escapeHtml(ch);
  }

  function parseExpr(stopChar = null) {
    let html = "";
    while (pos < src.length) {
      if (/\s/.test(src[pos])) {
        pos++;
        continue;
      }
      if (stopChar && src[pos] === stopChar) break;
      if (src[pos] === "{") {
        pos++;
        let atom = parseExpr("}");
        if (src[pos] === "}") pos++;
        atom = attachScripts(atom);
        html += atom;
        continue;
      }
      if (src[pos] === "_" || src[pos] === "^") {
        html += attachScripts("");
        continue;
      }
      let atom = parseSingleAtom();
      atom = attachScripts(atom);
      html += atom;
    }
    return html;
  }

  function attachScripts(base) {
    let out = base;
    while (true) {
      skipWs();
      if (pos >= src.length) break;
      const op = src[pos];
      if (op !== "_" && op !== "^") break;
      pos++;
      const script = parseGroupOrAtom();
      out += op === "_" ? `<sub>${script}</sub>` : `<sup>${script}</sup>`;
    }
    return out;
  }

  const rendered = parseExpr(null);
  if (isDisplay) {
    return `<div class="math-display" role="math" aria-label="${escapeHtml(src)}">${rendered}</div>`;
  }
  return `<span class="math-inline" role="math" aria-label="${escapeHtml(src)}">${rendered}</span>`;
}

/* ==================== ZERO-CDN PURE-SVG MERMAID RENDERER ==================== */
function splitMermaidLabel(raw) {
  const base = String(raw || "")
    .replace(/^["']|["']$/g, "")
    .split(/<br\s*\/?>/i)
    .map((s) => s.trim())
    .filter((s, idx, arr) => s.length > 0 || arr.length === 1);
  const wrapped = [];
  for (const line of base) {
    if (line.length <= 25) {
      wrapped.push(line);
      continue;
    }
    const words = line.split(/\s+/);
    let cur = "";
    for (const w of words) {
      if (cur && (cur + " " + w).length > 25) {
        wrapped.push(cur);
        cur = w;
      } else {
        cur = cur ? cur + " " + w : w;
      }
    }
    if (cur) wrapped.push(cur);
  }
  return wrapped;
}

function parseMermaidEndpoint(token) {
  const t = token.trim();
  let m;
  if ((m = t.match(/^([A-Za-z0-9_]+)\[\(([\s\S]+)\)\]$/))) {
    return { id: m[1], label: m[2], shape: "cylinder", hasLabel: true };
  }
  if ((m = t.match(/^([A-Za-z0-9_]+)\(\[([\s\S]+)\]\)$/))) {
    return { id: m[1], label: m[2], shape: "pill", hasLabel: true };
  }
  if ((m = t.match(/^([A-Za-z0-9_]+)\{([\s\S]+)\}$/))) {
    return { id: m[1], label: m[2], shape: "diamond", hasLabel: true };
  }
  if ((m = t.match(/^([A-Za-z0-9_]+)\[([\s\S]+)\]$/))) {
    return { id: m[1], label: m[2], shape: "rect", hasLabel: true };
  }
  if ((m = t.match(/^([A-Za-z0-9_]+)\(([\s\S]+)\)$/))) {
    return { id: m[1], label: m[2], shape: "round", hasLabel: true };
  }
  if ((m = t.match(/^([A-Za-z0-9_]+)$/))) {
    return { id: m[1], label: m[1], shape: "rect", hasLabel: false };
  }
  return null;
}

function findMermaidOperator(line) {
  const ops = [
    { re: /\s*(<-->)\s*(?:\|([^|]+)\|)?\s*/, dashed: false, bidir: true },
    { re: /\s*(-\.->)\s*(?:\|([^|]+)\|)?\s*/, dashed: true, bidir: false },
    { re: /\s*(-->)\s*(?:\|([^|]+)\|)?\s*/, dashed: false, bidir: false },
    { re: /\s*(==>)\s*(?:\|([^|]+)\|)?\s*/, dashed: false, bidir: false },
  ];
  let best = null;
  for (const op of ops) {
    const m = op.re.exec(line);
    if (m && (!best || m.index < best.index)) {
      best = {
        index: m.index,
        length: m[0].length,
        label: m[2] ? m[2].replace(/^["']|["']$/g, "").trim() : "",
        dashed: op.dashed,
        bidir: op.bidir,
      };
    }
  }
  return best;
}

function splitMermaidChain(line) {
  const parts = [];
  let rest = line.trim();
  while (rest.length > 0) {
    const op = findMermaidOperator(rest);
    if (!op) {
      parts.push({ token: rest.trim(), edgeAfter: null });
      break;
    }
    const left = rest.slice(0, op.index).trim();
    parts.push({
      token: left,
      edgeAfter: { label: op.label, dashed: op.dashed, bidir: op.bidir },
    });
    rest = rest.slice(op.index + op.length).trim();
  }
  return parts;
}

function renderMermaidSequenceSvg(lines) {
  const participants = [];
  const pMap = {};
  const events = [];
  const optStack = [];

  const ensurePart = (id, label = null) => {
    if (!pMap[id]) {
      const p = { id, label: label || id, idx: participants.length };
      pMap[id] = p;
      participants.push(p);
    } else if (label) {
      pMap[id].label = label;
    }
    return pMap[id];
  };

  for (let i = 1; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line || line.startsWith("%%")) continue;
    let m;
    if ((m = line.match(/^(?:actor|participant)\s+([A-Za-z0-9_]+)(?:\s+as\s+(.+))?$/i))) {
      ensurePart(m[1], m[2] ? m[2].trim() : m[1]);
      continue;
    }
    if ((m = line.match(/^opt\s+(.+)$/i))) {
      const idx = events.length;
      optStack.push({ label: m[1].trim(), startIdx: idx });
      continue;
    }
    if (/^end$/i.test(line)) {
      const opened = optStack.pop();
      if (opened) {
        events.push({ type: "optBox", label: opened.label, startIdx: opened.startIdx, endIdx: events.length - 1 });
      }
      continue;
    }
    if ((m = line.match(/^([A-Za-z0-9_]+)\s*(-->>|->>|-->|->)\s*([A-Za-z0-9_]+)\s*:\s*(.*)$/))) {
      ensurePart(m[1]);
      ensurePart(m[3]);
      events.push({
        type: "msg",
        from: m[1],
        to: m[3],
        dashed: m[2].startsWith("--"),
        text: m[4].trim(),
      });
    }
  }

  if (!participants.length) return "";

  const colW = 180;
  const padX = 36;
  const topBoxH = 44;
  const msgStep = 48;
  const startY = 84;
  const msgEvents = events.filter((e) => e.type === "msg");
  const optBoxes = events.filter((e) => e.type === "optBox");
  const totalW = Math.max(620, padX * 2 + (participants.length - 1) * colW + 170);
  const lifelineEndY = startY + msgEvents.length * msgStep + 26;
  const totalH = lifelineEndY + 56;
  const centerX = (id) => padX + 75 + pMap[id].idx * colW;

  let svg = `
    <defs>
      <marker id="seqArrowSolid" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="#0f4c81"/>
      </marker>
      <marker id="seqArrowReply" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="#0d9488"/>
      </marker>
    </defs>`;

  // Opt frames
  for (const ob of optBoxes) {
    const y1 = startY + ob.startIdx * msgStep - 24;
    const y2 = startY + ob.endIdx * msgStep + 22;
    svg += `<rect x="20" y="${y1}" width="${totalW - 40}" height="${Math.max(46, y2 - y1)}" rx="10" fill="rgba(13,148,136,0.06)" stroke="#0d9488" stroke-width="1.3" stroke-dasharray="5,3"/>`;
    svg += `<rect x="20" y="${y1}" width="185" height="20" rx="6" fill="#0d9488"/>`;
    svg += `<text x="28" y="${y1 + 14}" fill="#ffffff" font-size="10" font-weight="700">opt [${escapeHtml(ob.label)}]</text>`;
  }

  // Lifelines & headers
  for (const p of participants) {
    const cx = centerX(p.id);
    const boxW = 148;
    const linesArr = p.label.length > 20 ? [p.label.slice(0, 20), p.label.slice(20)] : [p.label];
    svg += `<line x1="${cx}" y1="${20 + topBoxH}" x2="${cx}" y2="${lifelineEndY}" stroke="#cbd5e1" stroke-width="1.6" stroke-dasharray="5,4"/>`;
    svg += `<rect x="${cx - boxW / 2}" y="18" width="${boxW}" height="${topBoxH}" rx="10" fill="#ffffff" stroke="#0f4c81" stroke-width="1.6"/>`;
    linesArr.forEach((ln, li) => {
      svg += `<text x="${cx}" y="${linesArr.length === 1 ? 44 : 36 + li * 14}" text-anchor="middle" fill="#0f172a" font-size="11" font-weight="700">${escapeHtml(ln)}</text>`;
    });
    svg += `<rect x="${cx - boxW / 2}" y="${lifelineEndY}" width="${boxW}" height="32" rx="8" fill="#f4f9f6" stroke="#c8d8cf" stroke-width="1.2"/>`;
    svg += `<text x="${cx}" y="${lifelineEndY + 20}" text-anchor="middle" fill="#475569" font-size="10.5" font-weight="600">${escapeHtml(p.id)}</text>`;
  }

  // Messages
  msgEvents.forEach((ev, idx) => {
    const y = startY + idx * msgStep;
    const x1 = centerX(ev.from);
    const x2 = centerX(ev.to);
    const strokeCol = ev.dashed ? "#0d9488" : "#0f4c81";
    const marker = ev.dashed ? "url(#seqArrowReply)" : "url(#seqArrowSolid)";
    const dashAttr = ev.dashed ? `stroke-dasharray="5,3"` : "";

    if (ev.from === ev.to) {
      svg += `<path d="M ${x1} ${y - 8} L ${x1 + 42} ${y - 8} L ${x1 + 42} ${y + 12} L ${x1 + 4} ${y + 12}" fill="none" stroke="${strokeCol}" stroke-width="1.8" ${dashAttr} marker-end="${marker}"/>`;
      svg += `<text x="${x1 - 6}" y="${y - 13}" text-anchor="end" fill="#0f172a" font-size="10" font-weight="600">${escapeHtml(ev.text)}</text>`;
    } else {
      svg += `<line x1="${x1}" y1="${y}" x2="${x2}" y2="${y}" stroke="${strokeCol}" stroke-width="1.8" ${dashAttr} marker-end="${marker}"/>`;
      const midX = (x1 + x2) / 2;
      const lbl = ev.text.length > 56 ? ev.text.slice(0, 54) + "..." : ev.text;
      const badgeW = Math.min(340, Math.max(90, lbl.length * 5.6 + 16));
      svg += `<rect x="${midX - badgeW / 2}" y="${y - 19}" width="${badgeW}" height="15" rx="6" fill="#ffffff" stroke="#e2ebe6" stroke-width="0.9"/>`;
      svg += `<text x="${midX}" y="${y - 8}" text-anchor="middle" fill="#0f172a" font-size="9.5" font-weight="600">${escapeHtml(lbl)}</text>`;
    }
  });

  return `<div class="mermaid-diagram"><svg viewBox="0 0 ${totalW} ${totalH}" width="100%" role="img" aria-label="Sequence Diagram">${svg}</svg></div>`;
}

function renderMermaidFlowchartSvg(lines, dirRaw) {
  const dir = dirRaw === "LR" ? "LR" : "TD";
  const nodes = {};
  const nodeOrder = [];
  const subgraphs = {};
  const subgraphOrder = [];
  const sgStack = [];
  const edges = [];

  const ensureNode = (parsed) => {
    if (!parsed) return null;
    if (subgraphs[parsed.id] && !parsed.hasLabel) {
      return parsed.id;
    }
    if (!nodes[parsed.id]) {
      const sgId = sgStack.length ? sgStack[sgStack.length - 1] : null;
      nodes[parsed.id] = {
        id: parsed.id,
        lines: splitMermaidLabel(parsed.label),
        shape: parsed.shape,
        subgraphId: sgId,
      };
      nodeOrder.push(parsed.id);
      if (sgId && subgraphs[sgId] && !subgraphs[sgId].nodeIds.includes(parsed.id)) {
        subgraphs[sgId].nodeIds.push(parsed.id);
      }
    } else if (parsed.hasLabel) {
      nodes[parsed.id].lines = splitMermaidLabel(parsed.label);
      nodes[parsed.id].shape = parsed.shape;
    }
    return parsed.id;
  };

  for (let i = 1; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line || line.startsWith("%%")) continue;
    let m;
    if ((m = line.match(/^subgraph\s+([A-Za-z0-9_]+)(?:\s*\["?([^"\]]+)"?\])?$/i))) {
      const id = m[1];
      const title = (m[2] || m[1]).trim();
      if (!subgraphs[id]) {
        subgraphs[id] = { id, title, nodeIds: [] };
        subgraphOrder.push(id);
      }
      sgStack.push(id);
      continue;
    }
    if (/^end$/i.test(line)) {
      sgStack.pop();
      continue;
    }

    const parts = splitMermaidChain(line);
    if (parts.length === 1) {
      ensureNode(parseMermaidEndpoint(parts[0].token));
    } else {
      for (let k = 0; k < parts.length; k++) {
        const idCurr = ensureNode(parseMermaidEndpoint(parts[k].token));
        if (k > 0 && parts[k - 1].edgeAfter) {
          const idPrev = ensureNode(parseMermaidEndpoint(parts[k - 1].token));
          if (idPrev && idCurr) {
            edges.push({ from: idPrev, to: idCurr, ...parts[k - 1].edgeAfter });
          }
        }
      }
    }
  }

  // Size every node from its label lines
  for (const id of nodeOrder) {
    const n = nodes[id];
    const maxLen = Math.max(...n.lines.map((l) => l.length), 6);
    n.w = Math.min(205, Math.max(114, Math.round(maxLen * 6.2 + 26)));
    n.h = Math.max(44, n.lines.length * 15 + 20 + (n.shape === "cylinder" ? 12 : 0));
  }

  const hasSubgraphs = subgraphOrder.length > 0;
  let totalW = 800;
  let totalH = 400;

  if (hasSubgraphs) {
    // Hierarchical layout: top-level units = subgraphs + standalone nodes
    const units = [];
    const unitMap = {};
    const nodeToUnit = {};
    for (const sgId of subgraphOrder) {
      const u = { id: sgId, isSg: true, sg: subgraphs[sgId], layer: 0 };
      units.push(u);
      unitMap[sgId] = u;
      for (const nid of subgraphs[sgId].nodeIds) nodeToUnit[nid] = sgId;
    }
    for (const nid of nodeOrder) {
      if (!nodes[nid].subgraphId) {
        const u = { id: nid, isSg: false, node: nodes[nid], layer: 0 };
        units.push(u);
        unitMap[nid] = u;
        nodeToUnit[nid] = nid;
      }
    }

    // Topological layer pass over unit-level edges
    const uEdges = [];
    for (const e of edges) {
      const uFrom = nodeToUnit[e.from] || e.from;
      const uTo = nodeToUnit[e.to] || e.to;
      if (uFrom !== uTo && unitMap[uFrom] && unitMap[uTo]) {
        uEdges.push([uFrom, uTo]);
      }
    }
    for (let iter = 0; iter < units.length; iter++) {
      for (const [uFrom, uTo] of uEdges) {
        if (unitMap[uTo].layer <= unitMap[uFrom].layer) {
          unitMap[uTo].layer = unitMap[uFrom].layer + 1;
        }
      }
    }

    // Layout inside each subgraph first
    const sgPadX = 18;
    const sgPadTop = 36;
    const sgPadBot = 16;
    const nGapX = 16;
    const nGapY = 18;

    for (const sgId of subgraphOrder) {
      const sg = subgraphs[sgId];
      const ids = sg.nodeIds;
      // Internal layers among sg.nodeIds
      const intLayer = {};
      ids.forEach((id) => (intLayer[id] = 0));
      for (let it = 0; it < ids.length; it++) {
        for (const e of edges) {
          if (intLayer[e.from] !== undefined && intLayer[e.to] !== undefined) {
            if (intLayer[e.to] <= intLayer[e.from]) intLayer[e.to] = intLayer[e.from] + 1;
          }
        }
      }
      const maxInt = Math.max(...ids.map((id) => intLayer[id]), 0);
      const rows = [];
      if (maxInt === 0 && ids.length >= 4) {
        // Wrap wide flat subgraphs into balanced 2-row or 3-col grid
        const cols = ids.length === 4 ? 2 : 3;
        for (let r = 0; r < ids.length; r += cols) {
          rows.push(ids.slice(r, r + cols));
        }
      } else {
        for (let l = 0; l <= maxInt; l++) {
          rows.push(ids.filter((id) => intLayer[id] === l));
        }
      }

      const rowWidths = rows.map((row) =>
        row.reduce((acc, id) => acc + nodes[id].w, 0) + Math.max(0, row.length - 1) * nGapX
      );
      const maxRowW = Math.max(...rowWidths, Math.max(180, sg.title.length * 7.2 + 32));
      const rowHeights = rows.map((row) => Math.max(...row.map((id) => nodes[id].h), 40));

      let curY = sgPadTop;
      rows.forEach((row, rIdx) => {
        const rw = rowWidths[rIdx];
        let curX = sgPadX + (maxRowW - rw) / 2;
        row.forEach((id) => {
          const n = nodes[id];
          n.relX = curX;
          n.relY = curY + (rowHeights[rIdx] - n.h) / 2;
          curX += n.w + nGapX;
        });
        curY += rowHeights[rIdx] + nGapY;
      });

      sg.w = maxRowW + sgPadX * 2;
      sg.h = curY - nGapY + sgPadBot;
    }

    // Place top-level units by layer
    const maxLayer = Math.max(...units.map((u) => u.layer), 0);
    const layerUnits = [];
    for (let l = 0; l <= maxLayer; l++) {
      layerUnits.push(units.filter((u) => u.layer === l));
    }
    const uGap = 38;
    if (dir === "TD") {
      const layerWidths = layerUnits.map((lu) =>
        lu.reduce((acc, u) => acc + (u.isSg ? u.sg.w : u.node.w), 0) + Math.max(0, lu.length - 1) * uGap
      );
      const contentW = Math.max(...layerWidths, 560);
      let cy = 28;
      layerUnits.forEach((lu, lIdx) => {
        const lw = layerWidths[lIdx];
        let cx = 28 + (contentW - lw) / 2;
        let rowH = 0;
        lu.forEach((u) => {
          const uw = u.isSg ? u.sg.w : u.node.w;
          const uh = u.isSg ? u.sg.h : u.node.h;
          if (u.isSg) {
            u.sg.x = cx;
            u.sg.y = cy;
            u.sg.nodeIds.forEach((nid) => {
              nodes[nid].x = cx + nodes[nid].relX;
              nodes[nid].y = cy + nodes[nid].relY;
            });
          } else {
            u.node.x = cx;
            u.node.y = cy;
          }
          cx += uw + uGap;
          rowH = Math.max(rowH, uh);
        });
        cy += rowH + 46;
      });
      totalW = contentW + 56;
      totalH = cy - 18;
    } else {
      const layerHeights = layerUnits.map((lu) =>
        lu.reduce((acc, u) => acc + (u.isSg ? u.sg.h : u.node.h), 0) + Math.max(0, lu.length - 1) * uGap
      );
      const contentH = Math.max(...layerHeights, 260);
      let cx = 28;
      layerUnits.forEach((lu, lIdx) => {
        const lh = layerHeights[lIdx];
        let cy = 28 + (contentH - lh) / 2;
        let colW = 0;
        lu.forEach((u) => {
          const uw = u.isSg ? u.sg.w : u.node.w;
          const uh = u.isSg ? u.sg.h : u.node.h;
          if (u.isSg) {
            u.sg.x = cx;
            u.sg.y = cy;
            u.sg.nodeIds.forEach((nid) => {
              nodes[nid].x = cx + nodes[nid].relX;
              nodes[nid].y = cy + nodes[nid].relY;
            });
          } else {
            u.node.x = cx;
            u.node.y = cy;
          }
          cy += uh + uGap;
          colW = Math.max(colW, uw);
        });
        cx += colW + 52;
      });
      totalW = cx - 22;
      totalH = contentH + 56;
    }
  } else {
    // Flat flowchart layout (LR or TD)
    const layerOf = {};
    nodeOrder.forEach((id) => (layerOf[id] = 0));
    for (let it = 0; it < nodeOrder.length; it++) {
      for (const e of edges) {
        if (e.from !== e.to && layerOf[e.to] <= layerOf[e.from]) {
          layerOf[e.to] = layerOf[e.from] + 1;
        }
      }
    }
    const maxL = Math.max(...nodeOrder.map((id) => layerOf[id]), 0);
    const layers = [];
    for (let l = 0; l <= maxL; l++) {
      layers.push(nodeOrder.filter((id) => layerOf[id] === l));
    }

    const topPad = 46; // Room for skip-layer arc labels
    const sidePad = 28;
    if (dir === "LR") {
      const colGap = 32;
      const rowGap = 22;
      const layerHeights = layers.map((ids) =>
        ids.reduce((acc, id) => acc + nodes[id].h, 0) + Math.max(0, ids.length - 1) * rowGap
      );
      const maxH = Math.max(...layerHeights, 120);
      let cx = sidePad;
      layers.forEach((ids, li) => {
        const lh = layerHeights[li];
        let cy = topPad + (maxH - lh) / 2;
        const colW = Math.max(...ids.map((id) => nodes[id].w), 110);
        ids.forEach((id) => {
          const n = nodes[id];
          n.x = cx + (colW - n.w) / 2;
          n.y = cy;
          cy += n.h + rowGap;
        });
        cx += colW + colGap;
      });
      totalW = cx - colGap + sidePad;
      totalH = maxH + topPad + 30;
    } else {
      const colGap = 22;
      const rowGap = 44;
      const layerWidths = layers.map((ids) =>
        ids.reduce((acc, id) => acc + nodes[id].w, 0) + Math.max(0, ids.length - 1) * colGap
      );
      const maxW = Math.max(...layerWidths, 360);
      let cy = 28;
      layers.forEach((ids, li) => {
        const lw = layerWidths[li];
        let cx = sidePad + (maxW - lw) / 2;
        const rowH = Math.max(...ids.map((id) => nodes[id].h), 50);
        ids.forEach((id) => {
          const n = nodes[id];
          n.x = cx;
          n.y = cy + (rowH - n.h) / 2;
          cx += n.w + colGap;
        });
        cy += rowH + rowGap;
      });
      totalW = maxW + sidePad * 2;
      totalH = cy - rowGap + 28;
    }
  }

  let svg = `
    <defs>
      <marker id="mermEnd" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="#0f4c81"/>
      </marker>
      <marker id="mermStart" viewBox="0 0 10 10" refX="2" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto">
        <path d="M 10 1 L 0 5 L 10 9 z" fill="#0f4c81"/>
      </marker>
      <marker id="mermDashEnd" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="#d97706"/>
      </marker>
    </defs>`;

  // Render subgraph containers behind nodes/edges
  for (const sgId of subgraphOrder) {
    const sg = subgraphs[sgId];
    svg += `<rect x="${sg.x}" y="${sg.y}" width="${sg.w}" height="${sg.h}" rx="14" fill="#ffffff" fill-opacity="0.72" stroke="#99e2d6" stroke-width="1.6" stroke-dasharray="6,4"/>`;
    svg += `<rect x="${sg.x + 12}" y="${sg.y + 8}" width="${Math.min(sg.w - 24, sg.title.length * 6.8 + 18)}" height="20" rx="8" fill="#e6f7f4"/>`;
    svg += `<text x="${sg.x + 21}" y="${sg.y + 22}" fill="#0d7a5f" font-size="10.5" font-weight="700">${escapeHtml(sg.title)}</text>`;
  }

  // Helper to resolve either node ID or subgraph ID to bounding box
  const getBox = (id) => nodes[id] || subgraphs[id] || null;

  // Render edges
  edges.forEach((e, idx) => {
    const a = getBox(e.from);
    const b = getBox(e.to);
    if (!a || !b) return;
    const acx = a.x + a.w / 2;
    const acy = a.y + a.h / 2;
    const bcx = b.x + b.w / 2;
    const bcy = b.y + b.h / 2;

    let x1, y1, x2, y2, pathD, lblX, lblY;
    const dx = bcx - acx;
    const dy = bcy - acy;

    if (dir === "LR" && Math.abs(dx) >= Math.abs(dy) * 0.65) {
      const forward = dx >= 0;
      x1 = forward ? a.x + a.w : a.x;
      y1 = acy;
      x2 = forward ? b.x : b.x + b.w;
      y2 = bcy;
      const isSkipArc = e.dashed && Math.abs(dx) > 260;
      if (isSkipArc) {
        const arcY = 14;
        pathD = `M ${acx} ${a.y} C ${acx} ${arcY}, ${bcx} ${arcY}, ${bcx} ${b.y}`;
        lblX = (acx + bcx) / 2;
        lblY = arcY + 10;
      } else {
        const mx = (x1 + x2) / 2;
        pathD = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
        lblX = mx;
        lblY = (y1 + y2) / 2 - 4;
      }
    } else {
      const down = dy >= 0;
      x1 = acx;
      y1 = down ? a.y + a.h : a.y;
      x2 = bcx;
      y2 = down ? b.y : b.y + b.h;
      const my = (y1 + y2) / 2;
      pathD = `M ${x1} ${y1} C ${x1} ${my}, ${x2} ${my}, ${x2} ${y2}`;
      lblX = (x1 + x2) / 2 + (idx % 2 === 0 ? 0 : 8);
      lblY = my;
    }

    const strokeCol = e.dashed ? "#d97706" : "#0f4c81";
    const dashAttr = e.dashed ? `stroke-dasharray="5,4"` : "";
    const mEnd = e.dashed ? `marker-end="url(#mermDashEnd)"` : `marker-end="url(#mermEnd)"`;
    const mStart = e.bidir ? `marker-start="url(#mermStart)"` : "";
    svg += `<path d="${pathD}" fill="none" stroke="${strokeCol}" stroke-width="1.7" ${dashAttr} ${mEnd} ${mStart}/>`;

    if (e.label) {
      const bw = Math.min(220, Math.max(64, e.label.length * 5.8 + 16));
      svg += `<rect x="${lblX - bw / 2}" y="${lblY - 10}" width="${bw}" height="18" rx="8" fill="#ffffff" stroke="#c8d8cf" stroke-width="1"/>`;
      svg += `<text x="${lblX}" y="${lblY + 3}" text-anchor="middle" fill="#0f172a" font-size="9.5" font-weight="600">${escapeHtml(e.label)}</text>`;
    }
  });

  // Render nodes on top
  for (const id of nodeOrder) {
    const n = nodes[id];
    const fill = n.shape === "cylinder" ? "#eef5f1" : "#ffffff";
    const stroke = n.shape === "cylinder" ? "#0d9488" : "#0f4c81";
    if (n.shape === "cylinder") {
      svg += `<rect x="${n.x}" y="${n.y + 6}" width="${n.w}" height="${n.h - 10}" rx="4" fill="${fill}" stroke="${stroke}" stroke-width="1.6"/>`;
      svg += `<ellipse cx="${n.x + n.w / 2}" cy="${n.y + 8}" rx="${n.w / 2}" ry="6" fill="#d9f2ec" stroke="${stroke}" stroke-width="1.5"/>`;
      svg += `<path d="M ${n.x} ${n.y + n.h - 5} A ${n.w / 2} 6 0 0 0 ${n.x + n.w} ${n.y + n.h - 5}" fill="none" stroke="${stroke}" stroke-width="1.5"/>`;
    } else if (n.shape === "diamond") {
      const cx = n.x + n.w / 2;
      const cy = n.y + n.h / 2;
      svg += `<polygon points="${cx},${n.y} ${n.x + n.w},${cy} ${cx},${n.y + n.h} ${n.x},${cy}" fill="${fill}" stroke="${stroke}" stroke-width="1.6"/>`;
    } else {
      const rx = n.shape === "pill" ? n.h / 2 : 10;
      svg += `<rect x="${n.x}" y="${n.y}" width="${n.w}" height="${n.h}" rx="${rx}" fill="${fill}" stroke="${stroke}" stroke-width="1.6"/>`;
    }

    const startTextY = n.y + n.h / 2 - ((n.lines.length - 1) * 15) / 2 + 4 + (n.shape === "cylinder" ? 3 : 0);
    n.lines.forEach((ln, li) => {
      svg += `<text x="${n.x + n.w / 2}" y="${startTextY + li * 15}" text-anchor="middle" fill="${li === 0 ? "#0f172a" : "#475569"}" font-size="${li === 0 ? 11 : 9.8}" font-weight="${li === 0 ? 700 : 500}">${escapeHtml(ln)}</text>`;
    });
  }

  const minWStyle = totalW > 1350 ? ` style="min-width:${Math.round(totalW * 0.62)}px;"` : "";
  return `<div class="mermaid-diagram"><svg viewBox="0 0 ${Math.ceil(totalW)} ${Math.ceil(totalH)}" width="100%"${minWStyle} role="img" aria-label="Architecture Flowchart">${svg}</svg></div>`;
}

function renderMermaidSvg(src) {
  const lines = String(src || "").replace(/\r\n/g, "\n").split("\n").map((l) => l.trimEnd());
  const firstLine = (lines.find((l) => l.trim() && !l.trim().startsWith("%%")) || "").trim();
  if (/^sequenceDiagram\b/i.test(firstLine)) {
    return renderMermaidSequenceSvg(lines);
  }
  const dirMatch = firstLine.match(/^(?:flowchart|graph)\s+(LR|RL|TD|TB|BT)\b/i);
  if (dirMatch) {
    const dir = dirMatch[1].toUpperCase() === "LR" || dirMatch[1].toUpperCase() === "RL" ? "LR" : "TD";
    return renderMermaidFlowchartSvg(lines, dir);
  }
  return `<pre><code>${escapeHtml(src)}</code></pre>`;
}

/* ==================== MARKDOWN + TOKEN-PROTECTED MATH & MERMAID RENDERER ==================== */
function renderMarkdown(md) {
  const normalized = String(md || "").replace(/\r\n/g, "\n");
  const blocks = [];
  const dmaths = [];
  const icodes = [];
  const imaths = [];

  // 1. Extract fenced code blocks first (protecting Mermaid & raw code)
  let work = "";
  const rawLines = normalized.split("\n");
  let inFence = false;
  let fenceLang = "";
  let fenceBuf = [];

  for (let i = 0; i < rawLines.length; i++) {
    const ln = rawLines[i];
    const fenceMatch = ln.trim().match(/^```([A-Za-z0-9_-]*)\s*$/);
    if (!inFence && ln.trim().startsWith("```")) {
      inFence = true;
      fenceLang = (fenceMatch ? fenceMatch[1] : ln.trim().slice(3)).trim().toLowerCase();
      fenceBuf = [];
    } else if (inFence && ln.trim().startsWith("```")) {
      const idx = blocks.length;
      blocks.push({ lang: fenceLang, src: fenceBuf.join("\n") });
      work += `\n@@BLK_${idx}@@\n`;
      inFence = false;
      fenceLang = "";
      fenceBuf = [];
    } else if (inFence) {
      fenceBuf.push(ln);
    } else {
      work += ln + "\n";
    }
  }
  if (inFence) {
    const idx = blocks.length;
    blocks.push({ lang: fenceLang, src: fenceBuf.join("\n") });
    work += `\n@@BLK_${idx}@@\n`;
  }

  // 2. Protect display math $$...$$
  work = work.replace(/\$\$([\s\S]*?)\$\$/g, (_m, tex) => {
    const idx = dmaths.length;
    dmaths.push(tex);
    return `@@DMATH_${idx}@@`;
  });

  // 3. Protect inline code `...`
  work = work.replace(/`([^`\n]+)`/g, (_m, code) => {
    const idx = icodes.length;
    icodes.push(code);
    return `@@ICODE_${idx}@@`;
  });

  // 4. Protect inline math $...$ (single-line, non-empty, not currency)
  work = work.replace(/(?<!\\)\$([^\s$][^$\n]*?[^\s$]|[^\s$])\$(?!\d)/g, (_m, tex) => {
    const idx = imaths.length;
    imaths.push(tex);
    return `@@IMATH_${idx}@@`;
  });

  // 5. Block-level Markdown pass
  const lines = work.split("\n");
  let html = "";
  let listType = null; // "ul" | "ol"
  let inTable = false;
  let quoteLines = [];

  const flushLists = () => {
    if (listType) { html += `</${listType}>`; listType = null; }
    if (inTable) { html += "</tbody></table>"; inTable = false; }
  };

  const flushQuote = () => {
    if (quoteLines.length) {
      html += `<blockquote><p>${inlineMd(quoteLines.join(" "))}</p></blockquote>`;
      quoteLines = [];
    }
  };

  const splitTableRow = (rowLine) => {
    const trimmed = rowLine.trim().slice(1, -1);
    const cells = [];
    let cur = "";
    for (let j = 0; j < trimmed.length; j++) {
      if (trimmed[j] === "\\" && trimmed[j + 1] === "|") {
        cur += "|";
        j++;
      } else if (trimmed[j] === "|") {
        cells.push(cur.trim());
        cur = "";
      } else {
        cur += trimmed[j];
      }
    }
    cells.push(cur.trim());
    return cells;
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();

    if (/^@@BLK_\d+@@$/.test(trimmed)) {
      flushLists();
      flushQuote();
      html += trimmed;
      continue;
    }

    if (/^@@DMATH_\d+@@$/.test(trimmed)) {
      flushLists();
      flushQuote();
      html += trimmed;
      continue;
    }

    // Blockquotes
    if (/^>\s?/.test(trimmed)) {
      flushLists();
      quoteLines.push(trimmed.replace(/^>\s?/, ""));
      continue;
    } else {
      flushQuote();
    }

    // Tables
    if (trimmed.startsWith("|") && trimmed.endsWith("|") && trimmed.length >= 2) {
      if (listType) { html += `</${listType}>`; listType = null; }
      const cells = splitTableRow(trimmed);
      if (cells.every((c) => /^[-:\s]+$/.test(c))) continue;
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

    // Horizontal Rules
    if (/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      flushLists();
      html += `<hr class="md-hr" />`;
      continue;
    }

    if (/^####\s+/.test(line)) { flushLists(); html += `<h4>${inlineMd(line.replace(/^####\s+/, ""))}</h4>`; continue; }
    if (/^###\s+/.test(line)) { flushLists(); html += `<h3>${inlineMd(line.replace(/^###\s+/, ""))}</h3>`; continue; }
    if (/^##\s+/.test(line)) { flushLists(); html += `<h2>${inlineMd(line.replace(/^##\s+/, ""))}</h2>`; continue; }
    if (/^#\s+/.test(line)) { flushLists(); html += `<h1>${inlineMd(line.replace(/^#\s+/, ""))}</h1>`; continue; }

    if (/^\s*[-*]\s+/.test(line)) {
      if (listType !== "ul") {
        flushLists();
        html += "<ul>";
        listType = "ul";
      }
      html += `<li>${inlineMd(line.replace(/^\s*[-*]\s+/, ""))}</li>`;
      continue;
    }
    if (/^\s*\d+\.\s+/.test(line)) {
      if (listType !== "ol") {
        flushLists();
        html += "<ol>";
        listType = "ol";
      }
      html += `<li>${inlineMd(line.replace(/^\s*\d+\.\s+/, ""))}</li>`;
      continue;
    }

    if (trimmed === "") {
      flushLists();
      continue;
    }

    flushLists();
    html += `<p>${inlineMd(line)}</p>`;
  }

  flushLists();
  flushQuote();

  // 6. Restore protected tokens
  html = html.replace(/@@IMATH_(\d+)@@/g, (_m, idx) => renderLatexMath(imaths[Number(idx)], false));
  html = html.replace(/@@DMATH_(\d+)@@/g, (_m, idx) => renderLatexMath(dmaths[Number(idx)], true));
  html = html.replace(/@@ICODE_(\d+)@@/g, (_m, idx) => `<code>${escapeHtml(icodes[Number(idx)])}</code>`);
  html = html.replace(/@@BLK_(\d+)@@/g, (_m, idx) => {
    const blk = blocks[Number(idx)];
    if (!blk) return "";
    if (blk.lang === "mermaid") {
      return renderMermaidSvg(blk.src);
    }
    return `<pre><code>${escapeHtml(blk.src)}</code></pre>`;
  });

  return html;
}

function inlineMd(s) {
  let out = escapeHtml(s);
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
