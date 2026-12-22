"""
Black-box acceptance & regression verification suite for SpecElucidate AI
(Milestones M1–M4: Favicon, UI/UX Transparency, Vercel Deployment, Pipeline
exclude_ids/Read-Only Cache, Research Evaluation JSON, and Combined .docx Report).
"""

from __future__ import annotations

import importlib.util
import json
import re
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from src.api.main import app, pipeline
from src.chemistry import canonicalize_smiles
from src.models.pipeline import SpecElucidatePipeline

ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"

EXPECTED_SAMPLES = [
    ("acetaminophen_unknown.json", "Acetaminophen"),
    ("caffeine_unknown.mgf", "Caffeine"),
    ("ibuprofen_unknown.mgf", "Ibuprofen"),
    ("propranolol_unknown.mgf", "Propranolol"),
    ("theophylline_isomer_challenge.mgf", "Theophylline"),
]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# 1. Favicon & Static Assets (R1, R2)
# ---------------------------------------------------------------------------


def test_favicon_served_with_valid_ico_header(client: TestClient):
    res = client.get("/favicon.ico")
    assert res.status_code == 200
    ctype = res.headers.get("content-type", "").lower()
    assert "image/x-icon" in ctype or "image/vnd.microsoft.icon" in ctype
    assert len(res.content) > 0
    assert res.content[:4] == b"\x00\x00\x01\x00"


def test_index_has_favicon_link_and_no_external_cdn_assets(client: TestClient):
    res = client.get("/")
    assert res.status_code == 200
    head_match = re.search(r"<head>(.*?)</head>", res.text, flags=re.IGNORECASE | re.DOTALL)
    assert head_match is not None
    head_html = head_match.group(1)
    assert re.search(r'<link[^>]+rel=["\'](?:shortcut )?icon["\'][^>]+href=["\']/favicon\.ico["\']', head_html, re.IGNORECASE)

    cdn_patterns = (
        "https://cdn",
        "http://cdn",
        "unpkg.com",
        "jsdelivr.net",
        "cdnjs.cloudflare.com",
        "fonts.googleapis.com",
    )
    for asset_name in ("index.html", "app.js", "styles.css"):
        content = (FRONTEND_DIR / asset_name).read_text(encoding="utf-8").lower()
        for pat in cdn_patterns:
            assert pat not in content, f"Unexpected external CDN reference '{pat}' in frontend/{asset_name}"


@pytest.mark.parametrize("static_path", ["/static/styles.css", "/static/app.js"])
def test_static_assets_served(client: TestClient, static_path: str):
    res = client.get(static_path)
    assert res.status_code == 200
    assert len(res.text.strip()) > 0


# ---------------------------------------------------------------------------
# 2. UI/UX Transparency & Sample Workflow (R2)
# ---------------------------------------------------------------------------


def test_samples_listing_endpoint(client: TestClient):
    res = client.get("/api/samples")
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 5
    assert data["dataset_path"] == "data/drugs_metabolites.json"
    assert data["model_cache_path"] == "data/model_cache/trained_pipeline_v1.pkl"
    assert data["sample_queries_dir"] == "data/sample_queries"
    filenames = {item["filename"] for item in data["items"]}
    assert filenames == {name for name, _ in EXPECTED_SAMPLES}


@pytest.mark.parametrize("filename,_expected_name", EXPECTED_SAMPLES)
def test_sample_file_endpoint_returns_parsed_payload(client: TestClient, filename: str, _expected_name: str):
    res = client.get(f"/api/samples/{filename}")
    assert res.status_code == 200
    data = res.json()
    assert data["filename"] == filename
    assert isinstance(data["raw_text"], str) and len(data["raw_text"]) > 20
    assert isinstance(data["peaks"], list) and len(data["peaks"]) >= 5
    assert isinstance(data["precursor_mz"], (int, float)) and data["precursor_mz"] > 50.0


@pytest.mark.parametrize(
    "probe",
    [
        "../drugs_metabolites.json",
        "..%2Fdrugs_metabolites.json",
        "..\\drugs_metabolites.json",
        "nonexistent.mgf",
        "nested/acetaminophen_unknown.json",
    ],
)
def test_sample_endpoint_rejects_traversal_and_unknown_files(client: TestClient, probe: str):
    res = client.get(f"/api/samples/{probe}")
    assert res.status_code in (400, 404)


def test_frontend_contains_provenance_samples_and_walkthrough():
    index_html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (FRONTEND_DIR / "app.js").read_text(encoding="utf-8")
    combined = index_html + "\n" + app_js

    for required_token in (
        "data/drugs_metabolites.json",
        "data/model_cache/trained_pipeline_v1.pkl",
        "data/sample_queries/",
        "/api/samples",
        "sampleQueriesList",
        "datasetInspectorBody",
        "Step-by-Step Pipeline Walkthrough",
    ):
        assert required_token in combined, f"Missing UI/UX transparency element: {required_token}"


# ---------------------------------------------------------------------------
# 3. Vercel Deployment Setup (R2)
# ---------------------------------------------------------------------------


def test_vercel_api_entrypoint_exposes_fastapi_routes():
    from api.index import app as vercel_app

    route_paths = {getattr(route, "path", None) for route in vercel_app.routes}
    for expected_path in ("/", "/favicon.ico", "/api/health", "/api/samples", "/api/elucidate", "/api/simulate", "/api/benchmark"):
        assert expected_path in route_paths


def test_vercel_json_rewrites_and_constraints():
    vercel_cfg = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    raw_text = (ROOT / "vercel.json").read_text(encoding="utf-8")
    assert "maxDuration" not in raw_text

    rewrites = vercel_cfg.get("rewrites", [])
    pairs = [(r.get("source"), r.get("destination")) for r in rewrites]
    expected_pairs = [
        ("/favicon.ico", "/api/index?__vpath=/favicon.ico"),
        ("/static/(.*)", "/api/index?__vpath=/static/$1"),
        ("/api/(.*)", "/api/index?__vpath=/api/$1"),
        ("/(.*)", "/api/index?__vpath=/$1"),
    ]
    for pair in expected_pairs:
        assert pair in pairs
    for src, dst in pairs:
        assert "{" not in (src or "") and "}" not in (src or "")
        assert "{" not in (dst or "") and "}" not in (dst or "")


def test_vercel_asgi_path_restoration_and_multipage_routes(client: TestClient):
    # Simulate Vercel rewritten requests hitting /api/index?__vpath=...
    assert client.get("/api/index").status_code == 200
    assert "SpecElucidate" in client.get("/api/index?__vpath=/").text
    assert client.get("/api/index?__vpath=/dashboard").status_code == 200
    assert client.get("/api/index?__vpath=/favicon.ico").status_code == 200
    assert client.get("/api/index?__vpath=/static/styles.css").status_code == 200
    r_health = client.get("/api/index?__vpath=/api/health")
    assert r_health.status_code == 200 and r_health.json()["status"] == "ok"
    r_lib = client.get("/api/index?__vpath=/api/library&search=Caffeine")
    assert r_lib.status_code == 200 and r_lib.json()["count"] >= 1

    # Direct multi-page routes
    for page_path in ("/", "/dashboard", "/simulator", "/benchmarks", "/workflow", "/documentation"):
        r = client.get(page_path)
        assert r.status_code == 200, f"Expected 200 on {page_path}"
        assert "Developed by Minahil Anjum and Alishba Iqbal" in r.text

    # Alias redirects (HTTP 307)
    for alias, target in (
        ("/home", "/"),
        ("/studio", "/dashboard"),
        ("/app", "/dashboard"),
        ("/elucidate", "/dashboard"),
        ("/benchmark", "/benchmarks"),
        ("/srs", "/documentation"),
        ("/report", "/documentation"),
    ):
        r = client.get(alias, follow_redirects=False)
        assert r.status_code == 307
        assert r.headers["location"] == target


def test_landing_page_continuous_nav_animations_and_footer():
    html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    css = (FRONTEND_DIR / "styles.css").read_text(encoding="utf-8")

    # Landing page core sections + footer attribution
    for token in (
        "hero-section",
        "Why SpecElucidate AI Exists",
        "How to Use SpecElucidate AI in 5 Clear Steps",
        "Interactive Elucidation &amp; Dataset Dashboard",
        "Developed by Minahil Anjum and Alishba Iqbal",
    ):
        assert token in html, f"Missing landing/dashboard/footer element: {token}"

    # Continuous infinite animations on navbar & hero
    for anim_token in (
        "navBorderFlow 6s linear infinite",
        "logoBreath 4s ease-in-out infinite",
        "activeShimmer 4.5s linear infinite",
        "statusRadar 2.2s ease-out infinite",
    ):
        assert anim_token in css, f"Missing continuous animation: {anim_token}"


def test_vercelignore_and_requirements_files():
    ignore_lines = {
        line.strip()
        for line in (ROOT / ".vercelignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for required_excl in (".venv/", "tests/", "scripts/", "docs/*.docx"):
        assert required_excl in ignore_lines

    req_txt = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for pkg in ("fastapi", "uvicorn", "pydantic", "numpy", "scipy", "scikit-learn", "rdkit", "pytest", "httpx"):
        assert pkg in req_txt

    req_dev = ROOT / "requirements-dev.txt"
    assert req_dev.exists()
    assert "python-docx" in req_dev.read_text(encoding="utf-8").lower()


# ---------------------------------------------------------------------------
# 4. Pipeline exclude_ids, Read-Only Cache & End-to-End Sample Elucidation (R3)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("filename,expected_name", EXPECTED_SAMPLES)
def test_end_to_end_sample_elucidation(client: TestClient, filename: str, expected_name: str):
    r_sample = client.get(f"/api/samples/{filename}")
    assert r_sample.status_code == 200
    sample = r_sample.json()

    r_eluc = client.post(
        "/api/elucidate",
        json={
            "precursor_mz": sample["precursor_mz"],
            "adduct": sample.get("adduct") or "[M+H]+",
            "formula": sample.get("formula"),
            "peaks": sample["peaks"],
            "sim_weight": 0.55,
            "include_de_novo": True,
            "mass_tolerance_da": 25.0,
            "top_k": 10,
        },
    )
    assert r_eluc.status_code == 200
    payload = r_eluc.json()
    assert len(payload["candidates"]) >= 1
    assert payload["candidates"][0]["name"] == expected_name


def test_exclude_ids_recovers_acetaminophen_de_novo():
    pipeline.initialize(force_retrain=False)
    acet = next(r for r in pipeline.records if r["name"] == "Acetaminophen")
    acet_can = canonicalize_smiles(acet["smiles"])

    res = pipeline.elucidate(
        peaks=acet["peaks"],
        precursor_mz=acet["precursor_mz"],
        adduct=acet.get("adduct", "[M+H]+"),
        formula=None,
        sim_weight=0.55,
        include_de_novo=True,
        mass_tolerance_da=25.0,
        top_k=10,
        exclude_ids={acet["id"]},
        include_svg=False,
        ground_truth_smiles=acet["smiles"],
    )
    candidates = res["candidates"]
    assert all(c["id"] != acet["id"] for c in candidates)
    top1 = candidates[0]
    assert top1["source"] == "DE_NOVO"
    assert canonicalize_smiles(top1["smiles"]) == acet_can
    assert top1["gt_tanimoto"] == 1.0


def test_read_only_filesystem_loads_cached_model_cleanly(monkeypatch: pytest.MonkeyPatch):
    ro_pipeline = SpecElucidatePipeline(data_dir=DATA_DIR)
    orig_mkdir = Path.mkdir
    orig_open = Path.open

    def fail_mkdir(self: Path, *args, **kwargs):
        raise OSError("Read-only file system")

    def fail_write_open(self: Path, mode: str = "r", *args, **kwargs):
        if any(flag in mode for flag in ("w", "a", "x", "+")):
            raise OSError("Read-only file system")
        return orig_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fail_mkdir)
    monkeypatch.setattr(Path, "open", fail_write_open)

    summary = ro_pipeline.initialize(force_retrain=False)
    assert summary["library_size"] == 64
    assert len(ro_pipeline.records) == 64
    assert ro_pipeline.retriever.is_trained
    assert ro_pipeline.simulator.is_trained
    assert orig_mkdir is not None


def test_dataset_and_pretrained_cache_intact():
    dataset_path = DATA_DIR / "drugs_metabolites.json"
    cache_path = DATA_DIR / "model_cache" / "trained_pipeline_v1.pkl"
    assert dataset_path.exists()
    assert cache_path.exists()

    records = json.loads(dataset_path.read_text(encoding="utf-8"))
    assert isinstance(records, list) and len(records) == 64


# ---------------------------------------------------------------------------
# 5. Evaluation Results & Combined .docx Verification (R3, R4)
# ---------------------------------------------------------------------------


def test_evaluation_results_json_structure_and_metrics():
    eval_path = DOCS_DIR / "EVALUATION_RESULTS.json"
    assert eval_path.exists()
    data = json.loads(eval_path.read_text(encoding="utf-8"))

    assert data["artifacts_integrity"]["dataset_records"] == 64
    assert data["artifacts_integrity"]["integrity_preserved"] is True

    samples_eval = data["sample_queries_evaluation"]
    assert samples_eval["count"] == 5
    assert samples_eval["in_library_top1_hits"] == 5

    loo = data["leave_one_out_64_pretrained"]
    assert loo["stage1_plus_2_plus_3_after_stage3"]["n"] == 64
    assert loo["stage1_plus_2_plus_3_after_stage3"]["top1_pct"] > 0

    cv = data["unseen_8fold_cv_leak_free"]
    before = cv["overall_before_stage3"]
    after = cv["overall_after_stage3"]
    assert before["n"] == 64 and after["n"] == 64
    assert after["top1_pct"] > before["top1_pct"]
    assert after["mean_top1_tanimoto"] > before["mean_top1_tanimoto"]
    assert after["chemical_validity_pct"] == 100.0

    lit_models = {row["model"]: row["top1_pct"] for row in data["literature_comparison"]}
    assert any("MSNovelist" in m and abs(v - 2.1) < 0.1 for m, v in lit_models.items())
    assert any("DiffMS" in m and abs(v - 2.3) < 0.1 for m, v in lit_models.items())
    assert any("One Small Step" in m and abs(v - 8.34) < 0.1 for m, v in lit_models.items())


def test_combined_docx_valid_ooxml_sections_and_metrics():
    docx_path = DOCS_DIR / "SpecElucidate_AI_SRS_and_Research_Report.docx"
    eval_data = json.loads((DOCS_DIR / "EVALUATION_RESULTS.json").read_text(encoding="utf-8"))
    assert docx_path.exists() and docx_path.stat().st_size > 20_000

    with zipfile.ZipFile(docx_path, "r") as zf:
        names = set(zf.namelist())
        for required_member in ("[Content_Types].xml", "word/document.xml", "word/styles.xml"):
            assert required_member in names

        doc_xml = zf.read("word/document.xml")
        styles_xml = zf.read("word/styles.xml")
        ET.fromstring(styles_xml)
        root = ET.fromstring(doc_xml)

    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs = [
        "".join(t.text or "" for t in p.findall(".//w:t", ns))
        for p in root.findall(".//w:p", ns)
    ]
    tables = root.findall(".//w:tbl", ns)
    assert len(paragraphs) > 100
    assert len(tables) >= 8

    full_text = "\n".join(paragraphs)

    # Zero raw markdown tokens in rendered report text
    assert "**" not in full_text
    assert "## " not in full_text

    # All 8 mandatory sections present
    for section_title in (
        "Executive Summary",
        "Software Requirements Specification",
        "/favicon.ico",
        "Dataset Location",
        "System Architecture",
        "Sample Test Workflow",
        "Empirical Test Results",
        "Honest Assessment",
    ):
        assert section_title in full_text, f"Missing required .docx section: {section_title}"

    # Metrics match docs/EVALUATION_RESULTS.json
    loo_pct = f"{eval_data['leave_one_out_64_pretrained']['stage1_plus_2_plus_3_after_stage3']['top1_pct']:.2f}%"
    before_pct = f"{eval_data['unseen_8fold_cv_leak_free']['overall_before_stage3']['top1_pct']:.2f}%"
    after_pct = f"{eval_data['unseen_8fold_cv_leak_free']['overall_after_stage3']['top1_pct']:.2f}%"
    assert loo_pct in full_text
    assert before_pct in full_text
    assert after_pct in full_text
    assert "64" in full_text

    # Also validate via python-docx if installed
    if importlib.util.find_spec("docx") is not None:
        import docx  # type: ignore

        loaded = docx.Document(str(docx_path))
        assert len(loaded.paragraphs) > 100
        assert len(loaded.tables) >= 8
