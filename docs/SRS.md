# Software Requirements Specification (SRS)
## SpecElucidate AI: AI-Driven Drug Discovery & Molecular Structure Elucidation Using Tandem Mass Spectrometry (MS/MS)

**Document Version:** 1.1  
**Standard Alignment:** IEEE Std 830 / ISO/IEC/IEEE 29148  
**Project Workspace:** `MLfinal`  
**Date:** December 22, 2026  

---

## 1. Introduction

### 1.1 Purpose
This Software Requirements Specification (SRS) defines the complete functional requirements, non-functional requirements, system interfaces, data specifications, and verification criteria for **SpecElucidate AI** — an interactive, web-based machine learning platform that infers small-molecule chemical structures from tandem mass spectrometry (MS/MS) spectra and validates candidates via forward spectrum simulation reranking.

### 1.2 Scope
SpecElucidate AI addresses the core bottleneck in AI-driven drug discovery, drug metabolite identification, and untargeted metabolomics: translating an unknown compound's MS/MS fragmentation spectrum into a trustworthy 2D chemical structure. The platform operationalizes a modular three-stage AI pipeline:
1. **Stage 1 — Baseline Spectral Retrieval (MIST-inspired):** Encodes experimental MS/MS spectra into dual-domain features (fragment `m/z` + neutral-loss bins, 404-D) and predicts 256-bit Morgan (ECFP4) fingerprints to retrieve ranked candidate structures from `data/drugs_metabolites.json`.
2. **Stage 2 — Conditioned *De Novo* Structure Generation (MSNovelist/MADGEN-inspired):** Generates chemically valid novel molecular structures absent from reference libraries via fingerprint- and mass-conditioned medicinal-chemistry transformations (15 SMARTS reactions) and BRICS fragment recombination.
3. **Stage 3 — Forward Spectrum Simulation & Hybrid Reranking (MassFormer/ICEBERG-inspired, Core Novelty):** Predicts an expected MS/MS spectrum for every retrieved and *de novo* candidate using combined RDKit CID/BRICS bond-cleavage fragmentation and neural intensity prediction, then reranks all candidates against the experimental spectrum using peak-matched cosine and modified cosine similarity.

### 1.3 Definitions, Acronyms, and Abbreviations
| Term / Acronym | Definition |
|---|---|
| **MS/MS (MS2)** | Tandem mass spectrometry; fragments an isolated precursor ion and measures fragment `m/z` and relative intensities. |
| **m/z** | Mass-to-charge ratio of an ion, expressed in Daltons (Da) for singly charged ions (`z = 1`). |
| **Precursor Ion** | Intact ionized molecule (e.g., `[M+H]+`, `[M+Na]+`, `[M+NH4]+`, `[M-H]-`) selected before fragmentation. |
| **CID** | Collision-Induced Dissociation; energetic fragmentation of precursor ions in a collision cell. |
| **SMILES** | Simplified Molecular Input Line Entry System; ASCII string representation of a 2D molecular graph. |
| **ECFP4 / Morgan FP** | Extended-Connectivity Fingerprint (radius 2); binary bit vector capturing local atomic neighborhoods (`256`-bit model / `1024`-bit eval). |
| **BRICS** | Breaking of Retrosynthetically Interesting Chemical Substructures; chemical fragmentation/recombination grammar. |
| **Tanimoto Similarity** | Jaccard similarity over molecular fingerprints ($T(A,B) = \frac{|A \cap B|}{|A \cup B|} \in [0,1]$). |
| **MCES Distance** | Maximum Common Edge Subgraph edit distance; graph-based structural distance used in MassSpecGym (`0` = exact graph match). |
| **QED** | Quantitative Estimate of Drug-likeness ($\in [0, 1]$). |
| **Lipinski Ro5** | Lipinski's Rule of Five heuristic for oral drug-likeness (`MW <= 500`, `LogP <= 5`, `HBD <= 5`, `HBA <= 10`). |
| **MGF** | Mascot Generic Format; standard plain-text spectral interchange format used in GNPS and MassSpecGym. |

### 1.4 System Context Diagram
```mermaid
flowchart LR
    U1["Medicinal Chemist /<br/>Drug Discovery Scientist"] --> UI["SpecElucidate AI<br/>Web Studio UI"]
    U2["Analytical Chemist /<br/>Metabolomics Researcher"] --> UI
    U3["ML Researcher /<br/>Evaluator"] --> UI

    UI <-->|"HTTP / JSON REST API"| API["FastAPI Backend<br/>(src/api/main.py + api/index.py)"]
    API <--> PIPE["3-Stage AI Pipeline<br/>(src/models/pipeline.py)"]
    PIPE <--> CHEM["RDKit Cheminformatics<br/>(src/chemistry.py)"]
    PIPE <--> SPEC["MS/MS Processor<br/>(src/spectrum.py)"]
    PIPE <--> DB[("data/drugs_metabolites.json<br/>64 Drugs & Metabolites")]
    PIPE <--> SAMPLES[("data/sample_queries/<br/>5 Challenge Spectra")]
    PIPE <--> CACHE[("data/model_cache/<br/>trained_pipeline_v1.pkl")]
```

---

## 2. Overall Description

### 2.1 Product Perspective
SpecElucidate AI is a self-contained web application comprising a Python 3.12+ / FastAPI / RDKit / scikit-learn computational backend and a responsive browser-based Scientific Studio frontend (`frontend/`). It runs locally (`run_app.py`) with zero external cloud dependencies and also ships with a Vercel ASGI deployment wrapper (`api/index.py`, `vercel.json`, `.vercelignore`) and read-only filesystem cache fallback (`/tmp/specelucidate_cache`).

### 2.2 User Classes and Characteristics
| User Persona | Primary Goals | Key Interactions |
|---|---|---|
| **Medicinal Chemist** | Identify unknown bioactive leads, analogs, and Phase-I metabolites; assess QED and Lipinski drug-likeness. | Loads built-in samples or uploads MS/MS spectra, toggles *de novo* generation, inspects 2D structures and drug-likeness descriptors. |
| **Analytical / MS Scientist** | Validate structural hypotheses against raw fragment ions and neutral losses. | Inspects interactive mirror plots, matched fragment annotations, mass errors (`ΔDa`), and forward simulator outputs. |
| **ML Researcher / Evaluator** | Reproduce baseline retrieval, quantify Stage 3 simulation reranking gains, and compare with MassSpecGym literature. | Runs live benchmarks, adjusts reranking weight `α`, tests leave-one-out hidden-compound discovery (`exclude_ids`), inspects dataset & SRS. |

### 2.3 Operating Environment
- **Local Operating System:** Windows 10/11 (primary verified target), macOS, or Linux.
- **Python Runtime:** Python 3.12+ (verified locally on Python `3.13.17` inside `.venv`; recommended `PYTHON_VERSION=3.12` on Vercel).
- **Core Libraries:** `RDKit`, `scikit-learn`, `NumPy`, `SciPy`, `FastAPI`, `Uvicorn`, `Pydantic`, `python-multipart`.
- **Serverless Deployment Target:** Vercel Python ASGI runtime (`api/index.py`, `vercel.json`), with **Fluid Compute** (`500 MB` bundle / `300s` timeout) recommended over legacy Hobby (`250 MB` / `10s`) due to the ~`221 MB` uncompressed `rdkit` + `scipy` + `scikit-learn` + `numpy` + `data/` footprint.
- **Client Browser:** Any modern evergreen desktop browser (Chrome, Edge, Firefox, Safari) with SVG and ES6 support; zero console/404 errors including `/favicon.ico`.

### 2.4 Design Constraints & Assumptions
- **Compute Constraint:** Must load cached models and run end-to-end inference rapidly on standard CPUs without requiring a discrete GPU.
- **Chemical Validity Constraint:** Every *de novo* generated structure must pass strict RDKit valence and sanitization checks (`100%` validity) before being scored or displayed.
- **Formula Independence Assumption:** Because formula prediction errors propagate in existing pipelines, molecular formula input MUST remain optional; precursor `m/z` alone must be sufficient to run all three stages.
- **Read-Only Filesystem Constraint (Serverless):** On Vercel and similar read-only deployments, `pipeline.initialize()` MUST read `data/model_cache/trained_pipeline_v1.pkl` cleanly without failing on `mkdir`/`open("wb")` and redirect any fallback cache writes to `tempfile.gettempdir()`.
- **Pre-Trained Artifact Preservation:** Evaluation and testing MUST NOT overwrite `data/model_cache/trained_pipeline_v1.pkl` or `data/drugs_metabolites.json`.

---

## 3. Functional Requirements (FR)

### FR-1: MS/MS Spectrum Ingestion, Built-In Samples & Parsing
| ID | Requirement Description | Priority | Acceptance Criteria |
|---|---|---|---|
| **FR-1.1** | The system shall accept MS/MS spectra via file upload in `.mgf` (Mascot Generic Format), `.json`, `.csv`, and plain-text `m/z intensity` formats. | High | Uploading `data/sample_queries/*.mgf` or `.json` populates precursor `m/z`, optional formula, and normalized peaks without error. |
| **FR-1.2** | The system shall provide a curated built-in library of >= 60 authentic drugs, metabolites, and structural isomers (`data/drugs_metabolites.json`) selectable in the UI and searchable in the Dataset Inspector. | High | Library exposes 64 drugs across 61 formulas and 57 classes; selecting or clicking `"Load in Studio"` loads its spectrum immediately. |
| **FR-1.3** | The system shall expose the built-in challenge files in `data/sample_queries/` via `GET /api/samples` and `GET /api/samples/{sample_name}` using a strict filename allowlist, and render one-click sample buttons in the UI. | High | `/api/samples` lists all 5 challenge files; clicking any sample button loads peaks/precursor/formula, matches ground truth in `state.library` when applicable, and runs elucidation. |
| **FR-1.4** | The system shall strictly validate spectrum inputs (`src/spectrum.py` `_to_finite_float` + type checks) and reject malformed JSON primitives (`null`, numbers, strings), non-list `peaks`, `null`/`bool`/`NaN`/`Inf` peak fields, empty peak lists, or non-positive `precursor_mz` with descriptive HTTP 400 error messages. | High | All 10 malformed JSON regression cases on `/api/parse-spectrum-text` and `/api/parse-spectrum` return HTTP 400 without `500` errors. |
| **FR-1.5** | The system shall allow users to inject simulated experimental instrument noise (m/z jitter, intensity variance, peak dropout, background peaks) into any loaded spectrum. | Medium | Clicking `+ Simulate Noise` perturbs peaks and re-runs elucidation cleanly. |

### FR-2: Spectrum Preprocessing & Feature Encoding
| ID | Requirement Description | Priority | Acceptance Criteria |
|---|---|---|---|
| **FR-2.1** | The system shall normalize peak intensities to relative base-peak scale `[0, 1]`, remove sub-threshold noise peaks, and merge near-duplicate peaks within `0.015 Da`. | High | Output peaks are sorted ascending by `m/z`, maximum intensity equals `1.0`, and duplicates within `0.015 Da` are merged. |
| **FR-2.2** | The system shall encode spectra into a dual-domain feature vector combining binned fragment `m/z` intensities (`40–540 Da`, 250 dims), binned neutral-loss intensities (`0–300 Da`, 150 dims), and global spectral statistics (4 dims). | High | Feature vector has deterministic fixed shape `(404,)` with finite `float32` values. |

### FR-3: Stage 1 — Neural Fingerprint Prediction & Database Retrieval
| ID | Requirement Description | Priority | Acceptance Criteria |
|---|---|---|---|
| **FR-3.1** | The system shall train a multi-output neural network (`MLPRegressor`) on clean and augmented MS/MS spectra (9× per molecule = `576` samples) to predict a continuous 256-bit Morgan (ECFP4) probability fingerprint $\hat{f} \in [0, 1]^{256}$. | High | Pre-trained artifact loads in < 1s; cold-start CPU training completes in < 30s (`5.09s` measured) and outputs bounded probabilities in `[0, 1]`. |
| **FR-3.2** | The system shall retrieve and rank database candidates within the configurable precursor mass tolerance window (with automatic fallback expansion) using fingerprint Tanimoto similarity and Gaussian mass proximity. | High | Returns ranked candidates tagged `DATABASE` with `rank_stage1`, `fp_similarity`, `mass_error_da`, and `retrieval_score`. |
| **FR-3.3** | The system shall support a "Hide Selected Drug from DB" mode (`exclude_ids`) that masks excluded IDs from Stage 1 retrieval AND masks their SMILES from Stage 2 `known_smiles` deduplication. | High | Excluded compound ID never appears in Stage 1 results; Stage 2 can genuinely rediscover the hidden molecule *de novo* (`15/64` LOO Top-1 recovery verified). |

### FR-4: Stage 2 — Conditioned *De Novo* Structure Generation
| ID | Requirement Description | Priority | Acceptance Criteria |
|---|---|---|---|
| **FR-4.1** | When enabled, the system shall generate novel candidate structures absent from the active reference database (`known_smiles - excluded_smiles`), conditioned on the Stage 1 predicted fingerprint, precursor `m/z`, and top retrieved scaffolds. | High | Generated molecules are distinct from unmasked reference library canonical SMILES and tagged `DE_NOVO`. |
| **FR-4.2** | Generation shall combine 15 medicinal-chemistry / Phase-I metabolic graph edits with BRICS fragment recombination. | High | Produces chemically plausible structural analogs/metabolites with origin provenance labels. |
| **FR-4.3** | Every generated structure shall be sanitized and verified with RDKit before inclusion, ensuring 100% chemical validity. | Critical | `Chem.MolFromSmiles` + `Chem.SanitizeMol` succeeds for `100.0%` of returned `DE_NOVO` candidates (`355/355` in 8-fold CV, `349/349` in LOO). |

### FR-5: Stage 3 — Forward Spectrum Simulation & Hybrid Reranking (Core Novelty)
| ID | Requirement Description | Priority | Acceptance Criteria |
|---|---|---|---|
| **FR-5.1** | The system shall predict a forward ESI-MS/MS spectrum for any valid SMILES (both database and *de novo* candidates) using RDKit CID/BRICS bond-cleavage + neutral-loss rules blended with a trained neural intensity model (`264 -> 256 -> 256 -> 250`). | Critical | `simulate_spectrum(smiles)` produces non-empty annotated peaks with exact fragment masses for any valid organic SMILES. |
| **FR-5.2** | The system shall compute weighted peak-matched Cosine Similarity, GNPS-style Modified Cosine Similarity, and exact matched peak pairs between each candidate's simulated spectrum and the experimental query. | Critical | Returns `cosine_similarity`, `modified_cosine`, `matched_peaks_count`, and per-peak `matched_peaks` list. |
| **FR-5.3** | The system shall compute a hybrid final score $S_{\text{final}} = (1 - \alpha) S_{\text{retrieval}} + \alpha S_{\text{simulation}}$ with user-adjustable weight $\alpha \in [0, 1]$, rerank all candidates, and expose `rank_stage1`, `rank_stage3`, and `rank_delta`. | Critical | Changing `α` dynamically updates final scores and candidate rankings; on leak-free 8-fold unseen CV (`α=0.55`), Stage 3 boosts Top-1 from `10.94%` to `17.19%` (`+6.25 pp`). |
| **FR-5.4** | The system shall provide a standalone **Forward Simulator** tab where users enter any SMILES and ionization adduct (`[M+H]+`, `[M+Na]+`, `[M+NH4]+`, `[M-H]-`) to inspect its predicted MS/MS spectrum and drug-likeness profile. | High | Submitting any valid SMILES renders its 2D SVG, descriptors, predicted spectrum plot, and fragment table. |

### FR-6: Interactive Visualization, Favicon & Drug-Discovery Decision Support
| ID | Requirement Description | Priority | Acceptance Criteria |
|---|---|---|---|
| **FR-6.1** | The UI shall render an interactive **Mirror MS/MS Spectrum Plot** with experimental peaks pointing upward, simulated peaks pointing downward, and matched diagnostic peaks visually highlighted in green with hover tooltips. | High | Clicking any candidate updates the mirror plot immediately with matched peaks highlighted. |
| **FR-6.2** | The UI shall render crisp 2D chemical structure SVGs generated by RDKit alongside drug-discovery descriptors (`Formula`, `Precursor m/z`, `ΔDa`, `LogP`, `QED`, `Matched Peaks`). | High | Every candidate card displays an inline RDKit 2D SVG and complete medicinal-chemistry properties. |
| **FR-6.3** | The UI shall visualize the Stage 1 neural model's top 32 predicted ECFP4 fingerprint bit activations for explainability. | Medium | Heatmap displays 32 interactive cells with bit indices and predicted probabilities on hover. |
| **FR-6.4** | The application shall serve a valid multi-resolution `/favicon.ico` asset (`frontend/favicon.ico`, `image/x-icon`) referenced in HTML `<head>` so page loads produce zero 404 or browser console errors. | High | `GET /favicon.ico` returns HTTP `200`, valid ICO header (`00 00 01 00`), and `frontend/index.html` links `/favicon.ico`. |

### FR-7: Quantitative Benchmark & Unseen-Molecule Evaluation
| ID | Requirement Description | Priority | Acceptance Criteria |
|---|---|---|---|
| **FR-7.1** | The system shall evaluate Stage 1+2 vs. Stage 1+2+3 under **strict leak-free 8-fold unseen cross-validation** (plus explicit train/memorized-in-library vs. held-out comparison, subgroup breakdown, and regularization/leakage audits) and report **Top-1, Top-5, Top-10 Accuracy**, **Mean Top-1 Tanimoto Similarity**, and **Mean Top-1 MCES Distance**. | High | `/api/benchmark` returns honest unseen held-out CV metrics (`10.94% -> 17.19%` Top-1; `39.29%` analog-supported; `0.00%` scaffold-isolated; `100.0%` de novo validity), train-vs-held-out comparison (`100.0%` memorized vs `17.19%` unseen), and regularization/leakage checks. |
| **FR-7.2** | An offline research evaluation script (`scripts/evaluate_research.py`) shall execute 5-sample testing, 64-compound LOO (`23.44%` Top-1), and strict leak-free 8-fold unseen CV (`10.94% -> 17.19%` Top-1) without modifying `trained_pipeline_v1.pkl`. | High | `docs/EVALUATION_RESULTS.json` is generated cleanly with preserved SHA-256 checksums for `.json` and `.pkl` artifacts. |

### FR-8: Integrated Documentation, Dataset Provenance & Workflow Transparency
| ID | Requirement Description | Priority | Acceptance Criteria |
|---|---|---|---|
| **FR-8.1** | The UI shall display a System & Dataset Provenance Banner (`data/drugs_metabolites.json`, `data/model_cache/trained_pipeline_v1.pkl`, `data/sample_queries/`), a 3-click sample testing guide, a 5-step pipeline walkthrough, a searchable 64-compound Dataset Inspector, and dedicated **Workflow & Problem** / **SRS & References** tabs. | High | All banners, inspector rows, walkthrough cards, and `/api/docs/*` tabs render cleanly with zero broken links. |

---

## 4. Non-Functional Requirements (NFR)

### NFR-1: Performance & Latency
- **NFR-1.1 (Inference Latency):** End-to-end 3-stage elucidation completes in **< 2.5 seconds** on a standard laptop CPU (`171.8 ms – 1167.8 ms` measured across the 5 sample queries).
- **NFR-1.2 (Startup Time):** Loading cached artifacts from `data/model_cache/trained_pipeline_v1.pkl` completes in **< 3 seconds**; cold-start training completes in **< 30 seconds** (`5.09s` measured).
- **NFR-1.3 (Forward Simulation Latency):** Single-molecule forward simulation (`/api/simulate`) responds in **< 400 ms**.

### NFR-2: Scientific Validity & Accuracy
- **NFR-2.1 (Chemical Validity):** `100.0%` of *de novo* generated structures returned pass RDKit chemical sanitization (`355/355` in 8-fold CV, `349/349` in LOO).
- **NFR-2.2 (Mass Conservation):** All simulated fragment ions satisfy `40.0 Da <= fragment_mz <= precursor_mz + 1.5 Da`.
- **NFR-2.3 (Reranking Utility):** On strict leak-free 8-fold unseen CV, Stage 3 hybrid simulation reranking (`α=0.55`) improves Top-1 accuracy by **+6.25 pp** (`10.94% → 17.19%`) and Mean Tanimoto by **+0.0498** (`0.3288 → 0.3786`), while matching or outperforming Stage 1 on the noisy in-library benchmark (`100.0%`).

### NFR-3: Reliability & Reproducibility
- **NFR-3.1 (Deterministic Seeding):** ML training (`random_state=42`) and benchmark perturbations (`seed=2026`) use fixed PRNG seeds for reproducible metrics.
- **NFR-3.2 (Graceful Error Handling):** Invalid SMILES, corrupted MGF/JSON files, missing sample keys, or read-only filesystems are caught cleanly without crashing the server.

### NFR-4: Usability & Accessibility
- **NFR-4.1 (Zero-Config Onboarding):** Visitors land directly on a working pre-loaded elucidation, one-click sample query buttons (`data/sample_queries/`), and a 3-click testing guide.
- **NFR-4.2 (Visual Clarity):** 2D chemical structures render on high-contrast white cards, while spectral plots use color-blind-distinguishable encodings (cyan experimental, amber simulated, emerald matched) plus hover tooltips.
- **NFR-4.3 (Responsive Layout):** Studio UI adapts cleanly across laptop (`1280×720`) and widescreen (`1920×1080`) viewports without horizontal overflow.

### NFR-5: Security & Privacy
- **NFR-5.1 (Data Privacy & Local/Self-Hosted Execution):** Spectral data and ML inference execute inside the local or user-deployed FastAPI runtime without transmitting spectra to external third-party AI APIs.
- **NFR-5.2 (Input Sanitization & XSS Prevention):** All user-provided strings, sample metadata, and Markdown content rendered in the browser are HTML-escaped (`escapeHtml`) to prevent XSS.
- **NFR-5.3 (Path Traversal Protection):** Both `/api/docs/{doc_name}` and `/api/samples/{sample_name}` enforce strict static/directory allowlists and reject `..`, `/`, and `\` path segments.

### NFR-6: Maintainability & Modularity
- **NFR-6.1 (Separation of Concerns):** Cheminformatics (`src/chemistry.py`), spectral math (`src/spectrum.py`), ML stages (`src/models/*`), orchestration (`pipeline.py`), API (`src/api/main.py`), serverless entry (`api/index.py`), and UI (`frontend/`) reside in independent modules.
- **NFR-6.2 (Automated Testing):** Core chemistry, spectrum parsing/hardened JSON validation, 3-stage pipeline execution, `/favicon.ico`, `/api/samples`, `exclude_ids` masking, Vercel ASGI import, and evaluation/report integrity are covered by **43 automated pytest tests** across `tests/test_pipeline.py` (4), `tests/test_deployment_and_eval.py` (29), and `tests/test_parse_spectrum_regression.py` (10).

### NFR-7: Portability, Compatibility & Serverless Deployment
- **NFR-7.1 (Cross-Platform Python):** File paths use `pathlib.Path` with UTF-8 encoding across Windows, macOS, and Linux.
- **NFR-7.2 (Zero Frontend Build Toolchain):** Web UI uses standards-compliant HTML5, CSS3, ES6 JavaScript, and inline SVG with zero npm/bundler dependencies.
- **NFR-7.3 (Serverless Compatibility):** `api/index.py`, `vercel.json`, `.vercelignore`, and `/tmp/specelucidate_cache` fallback writes enable deployment on Vercel (recommended: Python `3.12` + **Fluid Compute** `500 MB` / `300s` vs legacy `250 MB` / `10s` Hobby limit).

---

## 5. System Interfaces

### 5.1 REST API Interface Summary
| Endpoint | Method | Description |
|---|---|---|
| `/` | `GET` | Serves the SpecElucidate AI Web Studio (`frontend/index.html`). |
| `/favicon.ico` | `GET` | Serves multi-resolution `frontend/favicon.ico` (`image/x-icon`, HTTP `200`). |
| `/static/*` | `GET` | Serves static frontend assets (`styles.css`, `app.js`, `favicon.ico`). |
| `/api/health` | `GET` | Returns system health, library size (`64`), and model training telemetry. |
| `/api/library` | `GET` | Lists curated drugs & metabolites (supports `?search=` query). |
| `/api/library/{compound_id}` | `GET` | Returns full metadata, spectrum, and 2D SVG for one compound. |
| `/api/samples` | `GET` | Lists all 5 built-in sample query files in `data/sample_queries/` plus dataset/cache paths. |
| `/api/samples/{sample_name}` | `GET` | Parses and returns a built-in `.mgf`/`.json` sample (`filename`, `raw_text`, `title`, `precursor_mz`, `adduct`, `formula`, `peaks`). |
| `/api/parse-spectrum` | `POST` | Parses uploaded `.mgf`, `.json`, or `.txt` spectrum file (`multipart/form-data`). |
| `/api/parse-spectrum-text` | `POST` | Parses raw spectrum text payload. |
| `/api/elucidate` | `POST` | Runs the full 3-stage pipeline (`hide_compound_id` supported) and returns ranked candidates, mirror plots, SVGs, and timings. |
| `/api/simulate` | `POST` | Runs Stage 3 forward simulator on any user-entered SMILES and adduct. |
| `/api/benchmark` | `GET` | Executes strict leak-free 8-fold unseen CV benchmark (`sim_weight` in `[0, 1]`), returning held-out metrics, subgroup breakdown, train-vs-held-out comparison, regularization checks, and generalization gap audit. |
| `/api/docs/{doc_name}` | `GET` | Returns project documentation (`srs`, `report`, `architecture`). |

### 5.2 Execution Sequence Diagram
```mermaid
sequenceDiagram
    actor User as Scientist / User
    participant UI as Web Studio UI
    participant API as FastAPI Server
    participant S1 as Stage 1: Retriever
    participant S2 as Stage 2: De Novo Gen
    participant S3 as Stage 3: Simulator

    User->>UI: Click Sample Query / Upload MS/MS & Set alpha
    UI->>API: GET /api/samples/{sample_name} (optional)
    API-->>UI: Parsed peaks, precursor_mz, formula, adduct
    UI->>API: POST /api/elucidate (peaks, precursor_mz, alpha, hide_compound_id)
    API->>S1: Encode m/z + neutral-loss bins -> predict ECFP4 FP (excluding hide_compound_id)
    S1-->>API: Predicted FP + Top-K Database Candidates
    opt include_de_novo == true
        API->>S2: Condition on FP + precursor_mz + Top Scaffolds (known_smiles minus excluded)
        S2-->>API: Validated Novel De Novo Candidates (100% RDKit valid)
    end
    API->>S3: Simulate MS/MS for each DB + De Novo candidate
    S3->>S3: Compute Cosine, Mod-Cosine & Hybrid Final Score
    S3-->>API: Reranked Candidates + Matched Peaks + Simulated Spectra
    API-->>UI: JSON Response (Candidates, 2D SVGs, Timings, FP Bits)
    UI-->>User: Render Mirror Plot, Rank Deltas & Drug-Likeness Cards
```

---

## 6. Requirements Traceability Matrix (RTM)

| Research Gap / Goal | Requirement IDs | Implementation Module(s) | Verification Method |
|---|---|---|---|
| **Database coverage bottleneck** | FR-3.3, FR-4.1 – FR-4.3, NFR-2.1 | `src/models/generator.py`, `src/models/pipeline.py` | Unit tests + 64-compound LOO (`23.44%`) + 8-fold unseen CV (`100%` validity) |
| **Formula error propagation** | FR-1.1, FR-3.2, NFR-3.2 | `src/models/retrieval.py`, `src/spectrum.py` | Elucidation with `formula=None` across LOO and 8-fold CV |
| **Validation gap for generated structures** | FR-5.1 – FR-5.4, FR-6.1, NFR-2.3 | `src/models/simulator.py`, `frontend/app.js` | Mirror plot inspection + `+6.25 pp` unseen Top-1 gain (`10.94% -> 17.19%`) |
| **Inconsistent benchmark evaluation** | FR-7.1 – FR-7.2, NFR-3.1 | `src/models/pipeline.py`, `scripts/evaluate_research.py` | Reproducible `/api/benchmark` + `docs/EVALUATION_RESULTS.json` |
| **Favicon 404 elimination & Vercel readiness** | FR-6.4, NFR-5.3, NFR-7.3 | `frontend/favicon.ico`, `frontend/index.html`, `src/api/main.py`, `api/index.py`, `vercel.json` | `GET /favicon.ico == 200` + `TestClient` + `tests/test_deployment_and_eval.py` |
| **Usable visual product, sample workflow & docs** | FR-1.3, FR-6.1 – FR-6.3, FR-8.1, NFR-4.1 – NFR-7.2 | `frontend/*`, `src/api/main.py`, `docs/*` | End-to-end API, `/api/samples/*`, Dataset Inspector & `.docx` report |
