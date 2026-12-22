"""
FastAPI Backend for SpecElucidate AI (AI-Driven Drug Discovery Using Mass Spectrometry).

Exposes REST APIs for:
  - Elucidating unknown MS/MS spectra through the 3-stage pipeline
  - Uploading and parsing MGF / JSON / plain-text MS/MS files
  - Simulating forward MS/MS spectra for any user-entered SMILES
  - Browsing the curated drug & metabolite reference library
  - Running live MassSpecGym-aligned benchmark evaluations
  - Serving the interactive Web Studio frontend
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import parse_qsl, urlencode

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.chemistry import (
    canonicalize_smiles,
    get_molecule_properties,
    render_molecule_svg,
)
from src.models.pipeline import SpecElucidatePipeline
from src.spectrum import parse_spectrum_input

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
SAMPLE_DIR = DATA_DIR / "sample_queries"
FRONTEND_DIR = ROOT_DIR / "frontend"
DOCS_DIR = ROOT_DIR / "docs"

pipeline = SpecElucidatePipeline(data_dir=DATA_DIR)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    pipeline.initialize(force_retrain=False)
    yield


app = FastAPI(
    title="SpecElucidate AI — MS/MS Drug Discovery Studio",
    description=(
        "Three-stage AI molecular structure elucidation platform from Tandem Mass Spectrometry "
        "(Stage 1: Fingerprint Retrieval, Stage 2: Conditioned De Novo Generation, "
        "Stage 3: Forward Spectrum Simulation & Hybrid Reranking)."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

class VercelPathRestoreMiddleware:
    """
    Pure ASGI middleware that restores the original browser request path when
    Vercel rewrites incoming URLs to `/api/index?__vpath=/...`.
    Leaves local uvicorn and standard ASGI requests untouched.
    """

    def __init__(self, asgi_app):
        self.asgi_app = asgi_app

    async def __call__(self, scope, receive, send):
        if scope.get("type") in ("http", "websocket"):
            path = scope.get("path", "")
            raw_qs = scope.get("query_string", b"").decode("latin-1")
            pairs = parse_qsl(raw_qs, keep_blank_values=True)
            vpath = None
            filtered_pairs = []
            for k, v in pairs:
                if k == "__vpath" and vpath is None:
                    vpath = v
                else:
                    filtered_pairs.append((k, v))

            if vpath is not None:
                restored = vpath if vpath.startswith("/") else f"/{vpath}"
                while "//" in restored:
                    restored = restored.replace("//", "/")
                scope = dict(scope)
                scope["path"] = restored or "/"
                scope["raw_path"] = scope["path"].encode("utf-8")
                scope["query_string"] = urlencode(filtered_pairs, doseq=True).encode("latin-1")
            elif path in ("/api/index", "/api/index.py"):
                headers = {k.lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
                orig = (
                    headers.get(b"x-vercel-original-path")
                    or headers.get(b"x-forwarded-uri")
                    or headers.get(b"x-invoke-path")
                    or "/"
                )
                orig_path = orig.split("?", 1)[0]
                if orig_path in ("/api/index", "/api/index.py", ""):
                    orig_path = "/"
                scope = dict(scope)
                scope["path"] = orig_path
                scope["raw_path"] = orig_path.encode("utf-8")

        await self.asgi_app(scope, receive, send)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(VercelPathRestoreMiddleware)


class PeakItem(BaseModel):
    mz: float = Field(..., gt=0)
    intensity: float = Field(..., ge=0)
    annotation: str = ""


class ElucidateRequest(BaseModel):
    precursor_mz: float = Field(..., gt=20.0, lt=2000.0)
    adduct: str = "[M+H]+"
    formula: Optional[str] = None
    peaks: List[PeakItem] = Field(..., min_length=1)
    sim_weight: float = Field(0.55, ge=0.0, le=1.0)
    include_de_novo: bool = True
    mass_tolerance_da: float = Field(25.0, ge=0.5, le=200.0)
    top_k: int = Field(10, ge=1, le=25)
    hide_compound_id: Optional[str] = None
    ground_truth_smiles: Optional[str] = None


class SimulateRequest(BaseModel):
    smiles: str = Field(..., min_length=1)
    adduct: str = "[M+H]+"


class ParseTextRequest(BaseModel):
    raw_text: str
    filename: str = ""


def _ensure_ready() -> None:
    if not pipeline.retriever.is_trained:
        pipeline.initialize(force_retrain=False)


@app.get("/api/health")
def health() -> Dict:
    _ensure_ready()
    return {
        "status": "ok",
        "version": "1.0.0",
        "library_size": len(pipeline.records),
        "train_summary": pipeline.train_summary,
    }


@app.get("/api/library")
def list_library(search: str = "") -> Dict:
    _ensure_ready()
    q = search.strip().lower()
    items = []
    for rec in pipeline.records:
        if q and q not in rec["name"].lower() and q not in rec["drug_class"].lower() and q not in rec["formula"].lower():
            continue
        items.append(rec)
    return {"count": len(items), "items": items}


@app.get("/api/library/{compound_id}")
def get_compound(compound_id: str) -> Dict:
    _ensure_ready()
    for rec in pipeline.records:
        if rec["id"] == compound_id:
            out = dict(rec)
            out["svg"] = render_molecule_svg(rec["smiles"], width=300, height=200)
            return out
    raise HTTPException(status_code=404, detail=f"Compound {compound_id} not found.")


@app.post("/api/parse-spectrum")
async def parse_spectrum_file(file: UploadFile = File(...)) -> Dict:
    raw = (await file.read()).decode("utf-8", errors="ignore")
    try:
        return parse_spectrum_input(raw, filename=file.filename or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/parse-spectrum-text")
def parse_spectrum_text(req: ParseTextRequest) -> Dict:
    try:
        return parse_spectrum_input(req.raw_text, filename=req.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/elucidate")
def elucidate_spectrum(req: ElucidateRequest) -> Dict:
    _ensure_ready()
    peaks = [p.model_dump() for p in req.peaks]
    exclude_ids = {req.hide_compound_id} if req.hide_compound_id else None
    try:
        return pipeline.elucidate(
            peaks=peaks,
            precursor_mz=req.precursor_mz,
            adduct=req.adduct,
            formula=req.formula.strip() if req.formula else None,
            sim_weight=req.sim_weight,
            include_de_novo=req.include_de_novo,
            mass_tolerance_da=req.mass_tolerance_da,
            top_k=req.top_k,
            exclude_ids=exclude_ids,
            include_svg=True,
            ground_truth_smiles=req.ground_truth_smiles,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/simulate")
def simulate_molecule(req: SimulateRequest) -> Dict:
    _ensure_ready()
    can = canonicalize_smiles(req.smiles)
    if not can:
        raise HTTPException(status_code=400, detail="Invalid SMILES string.")
    props = get_molecule_properties(can, adduct=req.adduct)
    sim_peaks = pipeline.simulator.simulate_spectrum(can, adduct=req.adduct)
    svg = render_molecule_svg(can, width=320, height=210)
    return {
        "smiles": can,
        "properties": props,
        "svg": svg,
        "simulated_peaks": sim_peaks,
    }


@app.get("/api/benchmark")
def get_benchmark(
    sim_weight: float = Query(0.55, ge=0.0, le=1.0),
    recompute: bool = Query(False),
) -> Dict:
    _ensure_ready()
    return pipeline.run_benchmark(sim_weight=sim_weight, force_recompute=recompute)


@app.get("/api/docs/word")
def download_word_report():
    docx_path = DOCS_DIR / "SpecElucidate_AI_SRS_and_Research_Report.docx"
    if not docx_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Word report (.docx) is available in the local workspace and GitHub repo at docs/SpecElucidate_AI_SRS_and_Research_Report.docx.",
        )
    return FileResponse(
        docx_path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=docx_path.name,
    )


@app.get("/api/docs/{doc_name}")
def get_doc_markdown(doc_name: str) -> Dict:
    allowed = {
        "srs": DOCS_DIR / "SRS.md",
        "report": DOCS_DIR / "RESEARCH_REPORT.md",
        "architecture": DOCS_DIR / "ARCHITECTURE.md",
    }
    path = allowed.get(doc_name.lower())
    if path is None or not path.exists():
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"name": doc_name, "filename": path.name, "content": path.read_text(encoding="utf-8")}


def _allowed_sample_files() -> Dict[str, Path]:
    if not SAMPLE_DIR.exists():
        return {}
    allowed: Dict[str, Path] = {}
    for p in sorted(SAMPLE_DIR.iterdir(), key=lambda x: x.name.lower()):
        if p.is_file() and p.suffix.lower() in {".mgf", ".json"}:
            allowed[p.name] = p
    return allowed


@app.get("/api/samples")
def list_samples() -> Dict:
    items = []
    for name, path in _allowed_sample_files().items():
        try:
            raw_text = path.read_text(encoding="utf-8")
            parsed = parse_spectrum_input(raw_text, filename=name)
            items.append(
                {
                    "filename": name,
                    "title": parsed.get("title") or name,
                    "format": "MGF" if path.suffix.lower() == ".mgf" else "JSON",
                    "precursor_mz": parsed.get("precursor_mz"),
                    "adduct": parsed.get("adduct", "[M+H]+"),
                    "formula": parsed.get("formula"),
                    "peak_count": len(parsed.get("peaks", [])),
                }
            )
        except Exception:
            continue
    return {
        "dataset_path": "data/drugs_metabolites.json",
        "sample_queries_dir": "data/sample_queries",
        "model_cache_path": "data/model_cache/trained_pipeline_v1.pkl",
        "count": len(items),
        "items": items,
    }


@app.get("/api/samples/{sample_name}")
def get_sample(sample_name: str) -> Dict:
    if "/" in sample_name or "\\" in sample_name or ".." in sample_name:
        raise HTTPException(status_code=404, detail="Sample not found.")
    allowed = _allowed_sample_files()
    path = allowed.get(sample_name)
    if path is None or not path.exists():
        raise HTTPException(status_code=404, detail="Sample not found.")
    raw_text = path.read_text(encoding="utf-8")
    try:
        parsed = parse_spectrum_input(raw_text, filename=path.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    parsed["filename"] = path.name
    parsed["raw_text"] = raw_text
    return parsed


@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon():
    icon_path = FRONTEND_DIR / "favicon.ico"
    if not icon_path.exists():
        raise HTTPException(status_code=404, detail="Favicon not found.")
    return FileResponse(icon_path, media_type="image/x-icon")


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


def _serve_spa_page():
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        return HTMLResponse("<h1>SpecElucidate AI</h1><p>Frontend assets missing.</p>")
    return FileResponse(index_path)


# Primary Multi-Page Application Routes
@app.get("/", response_class=HTMLResponse)
def serve_landing_page():
    return _serve_spa_page()


@app.get("/dashboard", response_class=HTMLResponse)
def serve_dashboard_page():
    return _serve_spa_page()


@app.get("/simulator", response_class=HTMLResponse)
def serve_simulator_page():
    return _serve_spa_page()


@app.get("/benchmarks", response_class=HTMLResponse)
def serve_benchmarks_page():
    return _serve_spa_page()


@app.get("/workflow", response_class=HTMLResponse)
def serve_workflow_page():
    return _serve_spa_page()


@app.get("/documentation", response_class=HTMLResponse)
def serve_documentation_page():
    return _serve_spa_page()


# Clean HTTP Redirects for Alias & Legacy Paths
@app.get("/home", include_in_schema=False)
def redirect_home():
    return RedirectResponse(url="/", status_code=307)


@app.get("/studio", include_in_schema=False)
@app.get("/app", include_in_schema=False)
@app.get("/elucidate", include_in_schema=False)
def redirect_to_dashboard():
    return RedirectResponse(url="/dashboard", status_code=307)


@app.get("/benchmark", include_in_schema=False)
def redirect_to_benchmarks():
    return RedirectResponse(url="/benchmarks", status_code=307)


@app.get("/srs", include_in_schema=False)
@app.get("/report", include_in_schema=False)
@app.get("/docs-viewer", include_in_schema=False)
def redirect_to_documentation():
    return RedirectResponse(url="/documentation", status_code=307)
