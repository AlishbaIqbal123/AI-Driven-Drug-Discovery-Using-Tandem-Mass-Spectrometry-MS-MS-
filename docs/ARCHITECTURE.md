# System Architecture & Technical Design
## SpecElucidate AI — MS/MS Molecular Structure Elucidation Platform

---

## 1. High-Level Architecture Overview

SpecElucidate AI follows a clean, layered four-tier architecture separating presentation, REST API & serverless ASGI orchestration, machine learning inference, and cheminformatics/spectral primitives:

```mermaid
flowchart TB
    subgraph Client["Presentation Tier (frontend/)"]
        UI1["Elucidation Studio<br/>(One-Click Samples + Mirror Plots + Candidate Cards)"]
        UI2["Forward Simulator<br/>(SMILES -> MS/MS)"]
        UI3["Benchmark Dashboard<br/>(MassSpecGym Metrics)"]
        UI4["Workflow, Dataset Inspector & SRS Viewer"]
    end

    subgraph API["Application / API Tier (src/api/main.py + api/index.py)"]
        FAST["FastAPI REST Service<br/>/favicon.ico, /api/samples/*, /api/elucidate, /static/*"]
    end

    subgraph ML["3-Stage AI Pipeline Tier (src/models/)"]
        ORCH["SpecElucidatePipeline<br/>(pipeline.py: exclude_ids + Read/Write Cache Safety)"]
        M1["Stage 1: SpectrumFingerprintRetriever<br/>(MIST-style Dual-Bin MLP)"]
        M2["Stage 2: DeNovoStructureGenerator<br/>(MedChem SMARTS + BRICS)"]
        M3["Stage 3: ForwardSpectrumSimulator<br/>(CID Cleavage + Neural Intensity MLP)"]
        ORCH --> M1
        ORCH --> M2
        ORCH --> M3
    end

    subgraph Core["Cheminformatics & Data Tier"]
        CHEM["src/chemistry.py<br/>(RDKit: ECFP4, Exact Mass, QED, SVG, MCS, CID)"]
        SPEC["src/spectrum.py<br/>(MGF/JSON Parser, Dual Binning, Cosine/Mod-Cosine)"]
        DATA[("data/drugs_metabolites.json<br/>64 Curated Drugs & Isomers")]
        SAMPLES[("data/sample_queries/<br/>5 Built-In .mgf/.json Challenges")]
        CACHE[("data/model_cache/<br/>trained_pipeline_v1.pkl")]
    end

    Client <-->|"JSON / Multipart HTTP"| API
    API --> ORCH
    API --> SAMPLES
    M1 --> CHEM
    M1 --> SPEC
    M2 --> CHEM
    M3 --> CHEM
    M3 --> SPEC
    ORCH --> DATA
    ORCH --> CACHE
```

---

## 2. Data & Feature Pipeline

### 2.1 Dual-Domain MS/MS Encoding (`src/spectrum.py`)
Inspired by **MIST** (Goldman et al., *Nature Machine Intelligence*, 2023), raw tandem mass spectra are transformed into a 404-dimensional dense vector:
1. **Fragment `m/z` Bins (`250 dims`):** Covers `40–540 Da` at `2.0 Da` resolution with square-root intensity compression ($\sqrt{I}$) to prevent dominant base peaks from obscuring diagnostic low-intensity fragments, plus soft adjacent-bin smoothing (`0.25×`) for m/z jitter resilience.
2. **Neutral-Loss Bins (`150 dims`):** Computes $\Delta m = m_{\text{precursor}} - m_{\text{peak}}$ across `0–300 Da`, explicitly encoding chemically informative neutral losses such as `-H2O` (18.01 Da), `-NH3` (17.03 Da), `-CO` (27.99 Da), `-C2H2O` (42.01 Da), `-CO2` (43.99 Da), and `-HCOOH` (46.01 Da).
3. **Global Spectral Statistics (`4 dims`):** Normalized precursor `m/z`, normalized peak count, intensity-weighted spectral centroid, and normalized Shannon spectral entropy.

### 2.2 Molecular Graph & Fingerprint Representation (`src/chemistry.py`)
- **Morgan (ECFP4) Fingerprint:** `256-bit` vector (`radius=2`) used for ML training/inference; `1024-bit` vector used for rigorous evaluation Tanimoto reporting.
- **Physicochemical & Drug-Likeness Descriptors:** Exact monoisotopic mass, molecular formula, adduct-adjusted `precursor_mz`, `LogP`, `TPSA`, `HBD`, `HBA`, `RotatableBonds`, `QED`, and `Lipinski Ro5` violations.
- **Structural Distance (MCES Proxy):** Maximum Common Edge Subgraph distance computed via `rdFMCS.FindMCS`:
  $$\text{MCES\_dist}(G_1, G_2) = |E_1| + |E_2| - 2|E_{\text{MCS}}|$$

---

## 3. Three-Stage AI Pipeline Mechanics & Unknown-Discovery Masking

```mermaid
flowchart LR
    Q["Experimental MS/MS<br/>(Peaks + Precursor m/z)"] --> NORM["Normalize &<br/>Dual-Domain Encode"]
    NORM --> MLP1["Stage 1 Neural Encoder<br/>MLP (404 -> 256 -> 256 -> 256)"]
    MLP1 --> FP["Predicted ECFP4<br/>Fingerprint f_hat"]
    FP --> RET["Database Retrieval<br/>(Tanimoto + Gaussian Mass Prior)<br/>minus exclude_ids"]
    FP --> GEN["Stage 2 De Novo Generator<br/>(15 MedChem Rules + BRICS)<br/>known_smiles minus excluded"]
    RET --> POOL["Combined Candidate Pool<br/>(DATABASE + DE_NOVO)"]
    GEN --> POOL
    POOL --> SIM["Stage 3 Forward Simulator<br/>(RDKit CID + Neural Intensity MLP)"]
    SIM --> MATCH["Peak-Matched Cosine +<br/>Modified Cosine vs. Real Query"]
    Q -.->|"Ground-Truth Check"| MATCH
    MATCH --> RANK["Hybrid Reranker<br/>S = (1-a)*S_ret + a*S_sim"]
    RANK --> OUT["Validated Top-K Structures<br/>+ Mirror Plots + 2D SVGs"]
```

### Stage 1: Baseline Retrieval (`src/models/retrieval.py`)
- Trained with **9× data augmentation per molecule** (`576` samples total across `64` compounds: 1 clean + 8 stochastically perturbed spectra with m/z jitter, intensity noise, peak dropout, and chemical background peaks) to simulate multi-energy CID spectra across instruments.
- Scores candidates via:
  $$S_{\text{retrieval}} = 0.78 \cdot \text{Tanimoto}(\hat{f}, f_c) + 0.18 \cdot \exp\left(-\frac{\Delta m^2}{2 \cdot 2.5^2}\right) + 0.12 \cdot \mathbb{I}[\text{formula match}]$$

### Stage 2: Conditioned *De Novo* Generation (`src/models/generator.py`)
- Uses the top-6 Stage 1 scaffolds as chemical priors and explores novel chemical space via:
  1. **15 Medicinal-Chemistry & Phase-I Metabolic Transformations** (N/O-demethylation, N/O-methylation, aromatic hydroxylation/fluorination, de-chlorination, chloro-to-fluoro bioisostere, ester hydrolysis, acetylation, alcohol oxidation, dehydroxylation).
  2. **BRICS Retrosynthetic Fragment Recombination** across fragments decomposed from the top spectral analogs.
- Enforces strict RDKit sanitization (`100.0%` validity), deduplicates against `known_smiles - excluded_smiles` (so hidden targets in Leave-One-Out / `"Hide Selected Drug from DB"` mode are **not** silently suppressed as known DB entries), filters by precursor mass/formula window, and ranks novel structures by alignment with $\hat{f}$.

### Stage 3: Forward Spectrum Simulation & Hybrid Reranking (`src/models/simulator.py`)
- Combines **physics-based RDKit CID/BRICS bond-cleavage fragmentation** (functional-group-gated neutral losses + heteroatom-weighted acyclic single-bond cleavages + BRICS cleavages + secondary fragmentation) with a **trained neural forward intensity model** (`MLPRegressor: 264 -> 256 -> 256 -> 250 m/z bins`).
- Compares each candidate's simulated spectrum $P_{\text{sim}}$ against the experimental spectrum $P_{\text{exp}}$ using:
  $$S_{\text{sim}} = 0.65 \cdot \text{Cosine}(P_{\text{exp}}, P_{\text{sim}}) + 0.25 \cdot \text{ModCosine}(P_{\text{exp}}, P_{\text{sim}}) + 0.10 \cdot \text{MatchedPeakRatio}$$
- Computes final hybrid rank:
  $$S_{\text{final}} = (1 - \alpha) S_{\text{retrieval}} + \alpha S_{\text{sim}}$$

---

## 4. API Routes, Favicon Fix, Read/Write Cache Separation & Vercel Architecture

### 4.1 `/favicon.ico` & `/api/samples` Endpoints (`src/api/main.py`)
- **Favicon Resolution:** `frontend/favicon.ico` (multi-resolution `16×16`, `32×32`, `48×48` RGBA ICO depicting the SpecElucidate AI cyan hexagon + spectral bars) is linked via `<link rel="icon" type="image/x-icon" href="/favicon.ico" />` in `frontend/index.html` and served directly by `@app.get("/favicon.ico", include_in_schema=False)` returning `FileResponse(icon_path, media_type="image/x-icon")` with HTTP `200 OK`.
- **Safe Built-In Sample API:**
  - `GET /api/samples` returns `dataset_path`, `sample_queries_dir`, `model_cache_path`, and parsed summaries for all 5 files in `data/sample_queries/`.
  - `GET /api/samples/{sample_name}` enforces a strict directory allowlist (blocking `/`, `\`, and `..`), parses the `.mgf`/`.json` file via `parse_spectrum_input()`, and returns `"filename"`, `"raw_text"`, `"title"`, `"precursor_mz"`, `"adduct"`, `"formula"`, and `"peaks"`.

### 4.2 Read-vs-Write Cache Path Separation (`src/models/pipeline.py`)
On read-only serverless filesystems (such as Vercel Lambda):
1. `SpecElucidatePipeline.__init__()` preserves `self.artifact_dir = data_dir / "model_cache"` and safely ignores `OSError` if `mkdir` is disallowed on read-only mounts.
2. `initialize()` **always reads** `data/model_cache/trained_pipeline_v1.pkl` first (checking `/tmp/specelucidate_cache/trained_pipeline_v1.pkl` only as a secondary fallback).
3. If retraining is ever triggered on a read-only filesystem, writes to `self.artifact_dir` catching `OSError` fall back cleanly to `tempfile.gettempdir()/specelucidate_cache/trained_pipeline_v1.pkl` without interrupting in-memory operation.

### 4.3 Vercel Deployment Architecture (`api/index.py`, `vercel.json`, `.vercelignore`)
- **`api/index.py`:** Adds repository root to `sys.path` and exports `from src.api.main import app` as the `@vercel/python` ASGI handler.
- **`vercel.json`:** Routes `/favicon.ico`, `/static/(.*)`, `/api/(.*)`, and `/(.*)` cleanly to `/api/index` without hardcoding Pro-only `"maxDuration"` properties.
- **`.vercelignore`:** Excludes `.venv/`, `.pytest_cache/`, `__pycache__/`, `*.pyc`, `.git/`, `tests/`, `scripts/`, `docs/*.docx`, and `docs/EVALUATION_RESULTS.json` while keeping `src/`, `api/`, `data/`, `frontend/`, and `docs/*.md`.
- **Bundle Footprint Guidance:** The scientific stack (`rdkit` + `scipy` + `scikit-learn` + `numpy` + `data/`) totals ~`221 MB` on Windows and can approach or exceed legacy `250 MB` / `10s` Hobby Lambda limits on Linux wheels; **Vercel Fluid Compute** (`500 MB` bundle / `300s` timeout) with `PYTHON_VERSION=3.12` is the recommended serverless configuration.

### 4.4 Frontend UI Transparency & Sample Workflow (`frontend/`)
- **Provenance Banners (Tabs 1 & 4):** Display exact repository paths for `data/drugs_metabolites.json`, `data/model_cache/trained_pipeline_v1.pkl`, and `data/sample_queries/`.
- **One-Click Built-In Sample Loader (Tab 1):** Populates buttons from `GET /api/samples`; on click, loads the spectrum via `GET /api/samples/{filename}`, matches ground truth against `state.library` (by name in title/filename or exact formula + precursor `m/z` within `0.02 Da`), sets `state.currentCompound` (enabling `"Hide Selected Drug from DB"` and GT Tanimoto/MCES scoring), and runs elucidation automatically.
- **Interactive Dataset Inspector (Tab 4):** Searchable table of all 64 compounds in `data/drugs_metabolites.json` with one-click `"Load in Studio"` actions, paired with a 5-step visual pipeline walkthrough and controls reference.

---

## 5. Project Directory Structure

```text
MLfinal/
├── README.md                                          # Quickstart, evaluation summary & Vercel deployment guide
├── requirements.txt                                   # Runtime + test Python dependencies
├── requirements-dev.txt                               # Optional python-docx & pillow dev dependencies
├── pytest.ini                                         # Sets pythonpath = .
├── run_app.py                                         # Local Uvicorn launcher
├── vercel.json                                        # Vercel ASGI rewrite rules
├── .vercelignore                                      # Deployment bundle exclusions
├── api/
│   └── index.py                                       # Vercel Python ASGI entrypoint
├── docs/
│   ├── SRS.md                                         # IEEE 830 / ISO 29148 Software Requirements Specification
│   ├── RESEARCH_REPORT.md                             # Empirical results, 2%-8% analysis & 19 verified papers
│   ├── ARCHITECTURE.md                                # Technical, ML & Vercel architecture (this file)
│   ├── EVALUATION_RESULTS.json                        # Structured evaluation output
│   └── SpecElucidate_AI_SRS_and_Research_Report.docx  # Combined Word report deliverable
├── scripts/
│   ├── evaluate_research.py                           # Leak-free 8-fold CV, LOO, sample & benchmark evaluator
│   └── build_docx_report.py                           # Combined .docx generator
├── data/
│   ├── drugs_metabolites.json                         # 64 curated drugs, metabolites & isomers
│   ├── sample_queries/                                # 5 built-in .mgf & .json MS/MS challenge spectra
│   └── model_cache/trained_pipeline_v1.pkl            # Persisted trained ML pipeline artifact
├── src/
│   ├── __init__.py
│   ├── chemistry.py                                   # RDKit descriptors, FPs, SVGs, MCS/MCES, CID cleavage
│   ├── spectrum.py                                    # MGF/JSON parsing, normalization, dual binning, similarity
│   ├── dataset.py                                     # Dataset builder & sample MGF/JSON writer
│   ├── models/
│   │   ├── retrieval.py                               # Stage 1: Neural Spectrum-to-Fingerprint Retriever
│   │   ├── generator.py                               # Stage 2: Conditioned De Novo Structure Generator
│   │   ├── simulator.py                               # Stage 3: Forward MS/MS Simulator & Hybrid Reranker
│   │   └── pipeline.py                                # End-to-end orchestrator + exclude_ids + cache safety
│   └── api/
│       └── main.py                                    # FastAPI REST endpoints, /favicon.ico, /api/samples & UI
├── frontend/
│   ├── favicon.ico                                    # Multi-resolution ICO asset
│   ├── index.html                                     # 5-tab Scientific Web Studio UI
│   ├── styles.css                                     # Dark biotech theme styling
│   └── app.js                                         # Interactive SVG mirror plots, sample loader & inspector
└── tests/
    ├── test_pipeline.py                               # Core chemistry, pipeline & API verification suite (4 tests)
    ├── test_deployment_and_eval.py                    # Favicon, /api/samples, exclude_ids & Vercel tests (29 tests)
    └── test_parse_spectrum_regression.py              # Hardened JSON spectrum validation regression tests (10 tests)
```
