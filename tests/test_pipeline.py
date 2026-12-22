"""
Automated verification suite for SpecElucidate AI.

Tests:
  1. RDKit chemistry primitives (canonical SMILES, exact mass, fingerprints, MCES, SVG, CID fragments)
  2. MS/MS spectrum parsing (MGF, JSON, plain text), normalization, and cosine / modified cosine math
  3. Full 3-stage AI pipeline (Stage 1 retrieval, Stage 2 de novo validity, Stage 3 simulation reranking)
  4. Leave-one-out unknown discovery mode (hiding target compound from database)
  5. MassSpecGym-aligned benchmark metrics
  6. FastAPI REST API endpoints
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from src.api.main import app, pipeline
from src.chemistry import (
    canonicalize_smiles,
    compute_cid_fragments,
    get_molecule_properties,
    mces_distance_proxy,
    parse_smiles,
    render_molecule_svg,
    tanimoto_smiles,
)
from src.spectrum import (
    modified_cosine_similarity,
    parse_spectrum_input,
    spectral_cosine_similarity,
    spectrum_to_feature_vector,
)

ROOT = Path(__file__).resolve().parents[1]


def test_chemistry_primitives():
    smi = canonicalize_smiles("Cn1cnc2c1c(=O)n(C)c(=O)n2C")
    assert smi is not None
    props = get_molecule_properties(smi, adduct="[M+H]+")
    assert props["formula"] == "C8H10N4O2"
    assert abs(props["precursor_mz"] - 195.0877) < 0.01
    assert props["drug_like"] is True

    # Identical molecule metrics
    assert tanimoto_smiles(smi, smi) == 1.0
    assert mces_distance_proxy(smi, smi) == 0.0

    # Isomer comparison (Caffeine vs Theophylline)
    theo = canonicalize_smiles("Cn1c2[nH]cnc2c(=O)n(C)c1=O")
    assert 0.3 < tanimoto_smiles(smi, theo) < 1.0
    assert mces_distance_proxy(smi, theo) > 0.0

    # 2D SVG rendering & CID fragmentation
    svg = render_molecule_svg(smi)
    assert "<svg" in svg and "</svg>" in svg
    frags = compute_cid_fragments(smi)
    assert len(frags) >= 3
    assert all(40.0 <= f["mz"] <= props["precursor_mz"] + 1.5 for f in frags)


def test_spectrum_parsing_and_similarity():
    mgf_sample = """BEGIN IONS
TITLE=Caffeine Test
PEPMASS=195.0877
ADDUCT=[M+H]+
FORMULA=C8H10N4O2
138.0662 100.0
195.0877 85.0
110.0713 48.0
END IONS"""
    parsed = parse_spectrum_input(mgf_sample, filename="test.mgf")
    assert abs(parsed["precursor_mz"] - 195.0877) < 1e-4
    assert parsed["formula"] == "C8H10N4O2"
    assert len(parsed["peaks"]) == 3
    assert max(p["intensity"] for p in parsed["peaks"]) == 1.0

    feat = spectrum_to_feature_vector(parsed["peaks"], parsed["precursor_mz"])
    assert feat.shape == (404,)

    cos_self, matched = spectral_cosine_similarity(parsed["peaks"], parsed["peaks"])
    assert cos_self >= 0.99
    assert len(matched) == 3

    mod_cos = modified_cosine_similarity(
        parsed["peaks"], 195.0877, parsed["peaks"], 195.0877
    )
    assert mod_cos >= 0.99


def test_three_stage_pipeline_and_denovo_validity():
    pipeline.initialize(force_retrain=False)
    assert len(pipeline.records) >= 60

    caffeine = next(r for r in pipeline.records if r["name"] == "Caffeine")
    result = pipeline.elucidate(
        peaks=caffeine["peaks"],
        precursor_mz=caffeine["precursor_mz"],
        sim_weight=0.55,
        include_de_novo=True,
        top_k=10,
        ground_truth_smiles=caffeine["smiles"],
    )
    assert len(result["candidates"]) >= 5
    assert result["candidates"][0]["name"] == "Caffeine"
    assert result["candidates"][0]["gt_tanimoto"] == 1.0
    assert result["candidates"][0]["gt_mces"] == 0.0

    # Verify 100% RDKit chemical validity of any de novo generated candidates
    for cand in result["candidates"]:
        assert parse_smiles(cand["smiles"]) is not None
        assert len(cand["simulated_peaks"]) >= 2

    # Leave-one-out unknown discovery test (hide Caffeine from database)
    loo_res = pipeline.elucidate(
        peaks=caffeine["peaks"],
        precursor_mz=caffeine["precursor_mz"],
        sim_weight=0.55,
        include_de_novo=True,
        exclude_ids={caffeine["id"]},
        top_k=10,
    )
    assert all(c["id"] != caffeine["id"] for c in loo_res["candidates"])
    assert loo_res["summary"]["stage2_denovo_generated"] >= 1


def test_benchmark_and_api_endpoints():
    with TestClient(app) as client:
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        r_lib = client.get("/api/library")
        assert r_lib.status_code == 200
        assert r_lib.json()["count"] >= 60

        r_sim = client.post("/api/simulate", json={"smiles": "CC(=O)Oc1ccccc1C(=O)O", "adduct": "[M+H]+"})
        assert r_sim.status_code == 200
        sim_data = r_sim.json()
        assert sim_data["properties"]["formula"] == "C9H8O4"
        assert len(sim_data["simulated_peaks"]) >= 3

        r_bench = client.get("/api/benchmark?sim_weight=0.55")
        assert r_bench.status_code == 200
        b = r_bench.json()
        assert b["evaluated_spectra"] >= 60
        assert b["stage3_reranked"]["top1_accuracy"] >= b["stage1_baseline"]["top1_accuracy"]

        for doc_key in ("srs", "report", "architecture"):
            r_doc = client.get(f"/api/docs/{doc_key}")
            assert r_doc.status_code == 200
            assert len(r_doc.json()["content"]) > 500

        r_ui = client.get("/")
        assert r_ui.status_code == 200
        assert "SpecElucidate" in r_ui.text
