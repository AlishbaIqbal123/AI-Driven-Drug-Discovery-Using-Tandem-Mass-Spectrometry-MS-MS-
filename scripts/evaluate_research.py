"""
Comprehensive Research Evaluation Script for SpecElucidate AI.

Evaluates the existing trained pipeline (data/model_cache/trained_pipeline_v1.pkl)
WITHOUT modifying or overwriting data/model_cache/ or data/drugs_metabolites.json:
  1. Verifies dataset & cached model integrity (SHA-256 + record count == 64).
  2. Evaluates all 5 sample query files (data/sample_queries/) both in-library and hidden-from-DB.
  3. Runs the 64-compound noisy in-library benchmark (run_benchmark(sim_weight=0.55)).
  4. Runs full 64-compound Leave-One-Out (LOO) hidden-from-DB evaluation on trained_pipeline_v1.pkl
     (with exclude_ids properly masking both Stage 1 DB retrieval and Stage 2 known_smiles).
  5. Runs strict leak-free 8-fold cross-validation on unseen molecules (56 train / 8 unseen test
     per fold, fresh in-memory Stage 1 & Stage 3 models trained per fold, zero data leakage),
     comparing Stage 1+2 (before Stage 3) vs. Stage 1+2+3 (after Stage 3, sim_weight=0.55).
  6. Records MassSpecGym literature baselines and optional pytest verification results.

Outputs structured results to docs/EVALUATION_RESULTS.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.chemistry import (
    canonicalize_smiles,
    mces_distance_proxy,
    parse_smiles,
    tanimoto_smiles,
)
from src.models.generator import DeNovoStructureGenerator
from src.models.pipeline import SpecElucidatePipeline
from src.models.retrieval import SpectrumFingerprintRetriever
from src.models.simulator import ForwardSpectrumSimulator
from src.spectrum import normalize_peaks, parse_spectrum_input


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _match_record(
    records: List[Dict],
    title: str,
    filename: str,
    formula: Optional[str],
    precursor_mz: float,
) -> Optional[Dict]:
    haystack = f"{title} {filename}".lower()
    for rec in sorted(records, key=lambda r: len(r["name"]), reverse=True):
        if rec["name"].lower() in haystack and abs(rec["precursor_mz"] - precursor_mz) <= 0.5:
            return rec
    if formula:
        f_up = formula.strip().upper()
        for rec in records:
            if rec["formula"].upper() == f_up and abs(rec["precursor_mz"] - precursor_mz) <= 0.02:
                return rec
    return None


def _evaluate_in_memory_fold(
    train_records: List[Dict],
    test_records: List[Dict],
    sim_weight: float = 0.55,
    mass_tolerance_da: float = 25.0,
) -> Tuple[List[Dict], List[Dict]]:
    """Train fresh in-memory Stage 1 & Stage 3 models on train_records only and evaluate test_records."""
    retriever = SpectrumFingerprintRetriever()
    retriever.fit(train_records, augmentations_per_mol=8)

    simulator = ForwardSpectrumSimulator()
    simulator.fit(train_records)

    generator = DeNovoStructureGenerator()
    known_train_smiles = {r["smiles"] for r in train_records}

    before_rows: List[Dict] = []
    after_rows: List[Dict] = []

    for rec in test_records:
        norm_peaks = normalize_peaks(rec["peaks"])
        pred_fp, s1_cands = retriever.retrieve(
            peaks=norm_peaks,
            precursor_mz=rec["precursor_mz"],
            formula=None,
            mass_tolerance_da=mass_tolerance_da,
            top_k=10,
            exclude_ids=None,
        )
        de_novo = generator.generate(
            pred_fp=pred_fp,
            precursor_mz=rec["precursor_mz"],
            seed_candidates=s1_cands,
            known_smiles=known_train_smiles,
            formula=None,
            max_candidates=6,
            mass_window_da=max(20.0, mass_tolerance_da),
        )
        pool = list(s1_cands) + list(de_novo)

        # Stage 1+2 (before Stage 3 forward simulation reranking: sim_weight=0.0)
        # Note: still verify chemical validity via parse_smiles; rank solely by retrieval_score
        pool_before = sorted(pool, key=lambda c: c["retrieval_score"], reverse=True)[:10]
        # Stage 1+2+3 (after Stage 3 forward simulation reranking: sim_weight=0.55)
        pool_after = simulator.rerank_candidates(
            query_peaks=norm_peaks,
            query_precursor_mz=rec["precursor_mz"],
            candidates=pool,
            sim_weight=sim_weight,
        )[:10]

        true_smi = canonicalize_smiles(rec["smiles"]) or rec["smiles"]
        max_train_tan = max(tanimoto_smiles(true_smi, tr["smiles"]) for tr in train_records)

        for target_list, cands in ((before_rows, pool_before), (after_rows, pool_after)):
            smiles_list = [canonicalize_smiles(c["smiles"]) or c["smiles"] for c in cands]
            top1_smi = smiles_list[0] if smiles_list else ""
            top1_exact = bool(smiles_list and top1_smi == true_smi)
            top5_exact = bool(true_smi in smiles_list[:5])
            top10_exact = bool(true_smi in smiles_list[:10])
            top1_tan = tanimoto_smiles(true_smi, top1_smi) if top1_smi else 0.0
            top1_mces = mces_distance_proxy(true_smi, top1_smi) if top1_smi else 50.0

            denovo_only = [c for c in cands if c.get("source") == "DE_NOVO"]
            valid_denovo = sum(1 for c in denovo_only if parse_smiles(c["smiles"]) is not None)
            best_dn_tan = (
                max(tanimoto_smiles(true_smi, c["smiles"]) for c in denovo_only)
                if denovo_only
                else 0.0
            )
            best_dn_mces = (
                min(mces_distance_proxy(true_smi, c["smiles"]) for c in denovo_only)
                if denovo_only
                else 50.0
            )

            target_list.append(
                {
                    "id": rec["id"],
                    "name": rec["name"],
                    "formula": rec["formula"],
                    "drug_class": rec["drug_class"],
                    "max_train_tanimoto": round(max_train_tan, 4),
                    "is_analog_supported": bool(max_train_tan >= 0.45),
                    "top1_exact": top1_exact,
                    "top5_exact": top5_exact,
                    "top10_exact": top10_exact,
                    "top1_name": cands[0]["name"] if cands else None,
                    "top1_source": cands[0].get("source") if cands else None,
                    "top1_origin": cands[0].get("drug_class") if cands else None,
                    "top1_tanimoto": round(top1_tan, 4),
                    "top1_mces": round(top1_mces, 2),
                    "denovo_count": len(denovo_only),
                    "denovo_valid_count": valid_denovo,
                    "best_denovo_tanimoto": round(best_dn_tan, 4),
                    "best_denovo_mces": round(best_dn_mces, 2),
                }
            )

    return before_rows, after_rows


def _summarize_rows(rows: List[Dict]) -> Dict:
    n = len(rows)
    if n == 0:
        return {}
    top1_hits = sum(1 for r in rows if r["top1_exact"])
    top5_hits = sum(1 for r in rows if r["top5_exact"])
    top10_hits = sum(1 for r in rows if r["top10_exact"])
    total_dn = sum(r["denovo_count"] for r in rows)
    valid_dn = sum(r["denovo_valid_count"] for r in rows)
    return {
        "n": n,
        "top1_hits": top1_hits,
        "top1_pct": round(100.0 * top1_hits / n, 2),
        "top5_hits": top5_hits,
        "top5_pct": round(100.0 * top5_hits / n, 2),
        "top10_hits": top10_hits,
        "top10_pct": round(100.0 * top10_hits / n, 2),
        "mean_top1_tanimoto": round(float(np.mean([r["top1_tanimoto"] for r in rows])), 4),
        "mean_top1_mces": round(float(np.mean([r["top1_mces"] for r in rows])), 2),
        "mean_best_denovo_tanimoto": round(
            float(np.mean([r["best_denovo_tanimoto"] for r in rows])), 4
        ),
        "mean_best_denovo_mces": round(
            float(np.mean([r["best_denovo_mces"] for r in rows])), 2
        ),
        "total_denovo_candidates": total_dn,
        "valid_denovo_candidates": valid_dn,
        "chemical_validity_pct": round(100.0 * valid_dn / total_dn, 2) if total_dn else 100.0,
    }


def evaluate_sample_queries(pipeline: SpecElucidatePipeline) -> Dict:
    sample_dir = ROOT_DIR / "data" / "sample_queries"
    files = sorted(
        [p for p in sample_dir.iterdir() if p.is_file() and p.suffix.lower() in {".mgf", ".json"}],
        key=lambda x: x.name.lower(),
    )
    results: List[Dict] = []

    for path in files:
        raw_text = path.read_text(encoding="utf-8")
        parsed = parse_spectrum_input(raw_text, filename=path.name)
        matched = _match_record(
            pipeline.records,
            title=parsed.get("title", ""),
            filename=path.name,
            formula=parsed.get("formula"),
            precursor_mz=float(parsed["precursor_mz"]),
        )
        gt_smiles = matched["smiles"] if matched else None

        # 1. In-library evaluation
        in_lib = pipeline.elucidate(
            peaks=parsed["peaks"],
            precursor_mz=float(parsed["precursor_mz"]),
            adduct=parsed.get("adduct", "[M+H]+"),
            formula=parsed.get("formula"),
            sim_weight=0.55,
            include_de_novo=True,
            mass_tolerance_da=25.0,
            top_k=10,
            exclude_ids=None,
            include_svg=False,
            ground_truth_smiles=gt_smiles,
        )
        in_top1 = in_lib["candidates"][0] if in_lib["candidates"] else {}

        # 2. Hidden-from-DB evaluation
        hidden_top1 = {}
        hidden_exact_top1 = False
        hidden_exact_top10 = False
        hidden_denovo_count = 0
        hidden_s1_top1_name = None
        if matched:
            hidden = pipeline.elucidate(
                peaks=parsed["peaks"],
                precursor_mz=float(parsed["precursor_mz"]),
                adduct=parsed.get("adduct", "[M+H]+"),
                formula=None,
                sim_weight=0.55,
                include_de_novo=True,
                mass_tolerance_da=25.0,
                top_k=10,
                exclude_ids={matched["id"]},
                include_svg=False,
                ground_truth_smiles=gt_smiles,
            )
            hidden_cands = hidden["candidates"]
            hidden_top1 = hidden_cands[0] if hidden_cands else {}
            hidden_s1_top1_name = hidden["summary"]["stage1_top1_name"]
            hidden_denovo_count = hidden["summary"]["stage2_denovo_generated"]
            true_can = canonicalize_smiles(gt_smiles)
            hidden_smiles = [canonicalize_smiles(c["smiles"]) for c in hidden_cands]
            hidden_exact_top1 = bool(hidden_smiles and hidden_smiles[0] == true_can)
            hidden_exact_top10 = bool(true_can in hidden_smiles[:10])

        results.append(
            {
                "filename": path.name,
                "format": "JSON" if path.suffix.lower() == ".json" else "MGF",
                "title": parsed.get("title"),
                "precursor_mz": parsed.get("precursor_mz"),
                "formula": parsed.get("formula"),
                "peak_count": len(parsed.get("peaks", [])),
                "matched_compound_id": matched["id"] if matched else None,
                "matched_compound_name": matched["name"] if matched else None,
                "in_library": {
                    "top1_name": in_top1.get("name"),
                    "top1_source": in_top1.get("source"),
                    "top1_confidence": in_top1.get("final_score"),
                    "top1_tanimoto": in_top1.get("gt_tanimoto"),
                    "top1_mces": in_top1.get("gt_mces"),
                    "exact_match_top1": bool(
                        matched and canonicalize_smiles(in_top1.get("smiles", "")) == matched["smiles"]
                    ),
                    "total_ms": in_lib["timings_ms"]["total"],
                },
                "hidden_from_db": {
                    "stage1_top1_name": hidden_s1_top1_name,
                    "top1_name": hidden_top1.get("name"),
                    "top1_source": hidden_top1.get("source"),
                    "top1_origin": hidden_top1.get("drug_class"),
                    "top1_confidence": hidden_top1.get("final_score"),
                    "top1_tanimoto": hidden_top1.get("gt_tanimoto"),
                    "top1_mces": hidden_top1.get("gt_mces"),
                    "exact_match_top1": hidden_exact_top1,
                    "exact_match_top10": hidden_exact_top10,
                    "denovo_generated": hidden_denovo_count,
                },
            }
        )

    return {
        "count": len(results),
        "in_library_top1_hits": sum(1 for r in results if r["in_library"]["exact_match_top1"]),
        "hidden_top1_hits": sum(1 for r in results if r["hidden_from_db"]["exact_match_top1"]),
        "hidden_top10_hits": sum(1 for r in results if r["hidden_from_db"]["exact_match_top10"]),
        "items": results,
    }


def evaluate_full_loo_pretrained(pipeline: SpecElucidatePipeline) -> Dict:
    """Evaluate all 64 compounds in Leave-One-Out (hidden-from-DB) mode on trained_pipeline_v1.pkl."""
    before_rows: List[Dict] = []
    after_rows: List[Dict] = []

    for rec in pipeline.records:
        true_smi = canonicalize_smiles(rec["smiles"]) or rec["smiles"]
        norm_peaks = normalize_peaks(rec["peaks"])

        # Stage 1 retrieval excluding target ID
        pred_fp, s1_cands = pipeline.retriever.retrieve(
            peaks=norm_peaks,
            precursor_mz=rec["precursor_mz"],
            formula=None,
            mass_tolerance_da=25.0,
            top_k=10,
            exclude_ids={rec["id"]},
        )
        # Stage 2 de novo excluding target SMILES from known_smiles
        de_novo = pipeline.generator.generate(
            pred_fp=pred_fp,
            precursor_mz=rec["precursor_mz"],
            seed_candidates=s1_cands,
            known_smiles=pipeline.known_smiles - {rec["smiles"]},
            formula=None,
            max_candidates=6,
            mass_window_da=25.0,
        )
        pool = list(s1_cands) + list(de_novo)
        pool_before = sorted(pool, key=lambda c: c["retrieval_score"], reverse=True)[:10]
        pool_after = pipeline.simulator.rerank_candidates(
            query_peaks=norm_peaks,
            query_precursor_mz=rec["precursor_mz"],
            candidates=pool,
            sim_weight=0.55,
        )[:10]

        for target_list, cands in ((before_rows, pool_before), (after_rows, pool_after)):
            smiles_list = [canonicalize_smiles(c["smiles"]) or c["smiles"] for c in cands]
            top1_smi = smiles_list[0] if smiles_list else ""
            denovo_only = [c for c in cands if c.get("source") == "DE_NOVO"]
            valid_dn = sum(1 for c in denovo_only if parse_smiles(c["smiles"]) is not None)
            target_list.append(
                {
                    "id": rec["id"],
                    "name": rec["name"],
                    "formula": rec["formula"],
                    "drug_class": rec["drug_class"],
                    "top1_exact": bool(smiles_list and top1_smi == true_smi),
                    "top5_exact": bool(true_smi in smiles_list[:5]),
                    "top10_exact": bool(true_smi in smiles_list[:10]),
                    "top1_name": cands[0]["name"] if cands else None,
                    "top1_source": cands[0].get("source") if cands else None,
                    "top1_origin": cands[0].get("drug_class") if cands else None,
                    "top1_tanimoto": round(tanimoto_smiles(true_smi, top1_smi), 4) if top1_smi else 0.0,
                    "top1_mces": round(mces_distance_proxy(true_smi, top1_smi), 2) if top1_smi else 50.0,
                    "denovo_count": len(denovo_only),
                    "denovo_valid_count": valid_dn,
                    "best_denovo_tanimoto": round(
                        max(tanimoto_smiles(true_smi, c["smiles"]) for c in denovo_only), 4
                    )
                    if denovo_only
                    else 0.0,
                    "best_denovo_mces": round(
                        min(mces_distance_proxy(true_smi, c["smiles"]) for c in denovo_only), 2
                    )
                    if denovo_only
                    else 50.0,
                }
            )

    recovered_after = [
        {"id": r["id"], "name": r["name"], "formula": r["formula"], "origin": r["top1_origin"]}
        for r in after_rows
        if r["top1_exact"]
    ]
    recovered_before = [
        {"id": r["id"], "name": r["name"], "formula": r["formula"], "origin": r["top1_origin"]}
        for r in before_rows
        if r["top1_exact"]
    ]

    return {
        "note": "Evaluated on pre-trained trained_pipeline_v1.pkl with exclude_ids masking target compound from Stage 1 retrieval and Stage 2 known_smiles deduplication.",
        "stage1_plus_2_before_stage3": _summarize_rows(before_rows),
        "stage1_plus_2_plus_3_after_stage3": _summarize_rows(after_rows),
        "recovered_top1_before_stage3": recovered_before,
        "recovered_top1_after_stage3": recovered_after,
        "per_compound_after_stage3": after_rows,
    }


def evaluate_8fold_unseen_cv(records: List[Dict], sim_weight: float = 0.55) -> Dict:
    """
    Strict leak-free 8-fold cross-validation on unseen molecules.
    Uses interleaved folds (i % 8 == fold_idx) -> 56 train / 8 unseen test per fold.
    Test molecules are completely absent from Stage 1 training, Stage 3 training,
    and retrieval database.
    """
    n_folds = 8
    all_before: List[Dict] = []
    all_after: List[Dict] = []
    fold_summaries: List[Dict] = []

    for fold_idx in range(n_folds):
        test_recs = [r for i, r in enumerate(records) if i % n_folds == fold_idx]
        train_recs = [r for i, r in enumerate(records) if i % n_folds != fold_idx]

        before_rows, after_rows = _evaluate_in_memory_fold(
            train_records=train_recs,
            test_records=test_recs,
            sim_weight=sim_weight,
            mass_tolerance_da=25.0,
        )
        all_before.extend(before_rows)
        all_after.extend(after_rows)

        s_before = _summarize_rows(before_rows)
        s_after = _summarize_rows(after_rows)
        fold_summaries.append(
            {
                "fold": fold_idx + 1,
                "train_size": len(train_recs),
                "test_size": len(test_recs),
                "test_compounds": [r["name"] for r in test_recs],
                "before_stage3": s_before,
                "after_stage3": s_after,
            }
        )

    summary_before = _summarize_rows(all_before)
    summary_after = _summarize_rows(all_after)

    analog_before = [r for r in all_before if r["is_analog_supported"]]
    analog_after = [r for r in all_after if r["is_analog_supported"]]
    isolated_before = [r for r in all_before if not r["is_analog_supported"]]
    isolated_after = [r for r in all_after if not r["is_analog_supported"]]

    recovered_top1_before = [
        {"id": r["id"], "name": r["name"], "origin": r["top1_origin"], "max_train_tanimoto": r["max_train_tanimoto"]}
        for r in all_before
        if r["top1_exact"]
    ]
    recovered_top1_after = [
        {"id": r["id"], "name": r["name"], "origin": r["top1_origin"], "max_train_tanimoto": r["max_train_tanimoto"]}
        for r in all_after
        if r["top1_exact"]
    ]
    recovered_top10_after = [
        {"id": r["id"], "name": r["name"], "top1_exact": r["top1_exact"], "max_train_tanimoto": r["max_train_tanimoto"]}
        for r in all_after
        if r["top10_exact"]
    ]

    return {
        "protocol": "Strict leak-free 8-fold CV (interleaved i % 8, 56 train / 8 unseen test per fold; zero leakage across Stage 1, Stage 3, and DB)",
        "sim_weight": sim_weight,
        "overall_before_stage3": summary_before,
        "overall_after_stage3": summary_after,
        "stage3_net_gain": {
            "top1_delta_pp": round(summary_after["top1_pct"] - summary_before["top1_pct"], 2),
            "top1_relative_pct": round(
                100.0 * (summary_after["top1_hits"] - summary_before["top1_hits"]) / max(1, summary_before["top1_hits"]),
                2,
            ),
            "top10_delta_pp": round(summary_after["top10_pct"] - summary_before["top10_pct"], 2),
            "tanimoto_delta": round(
                summary_after["mean_top1_tanimoto"] - summary_before["mean_top1_tanimoto"], 4
            ),
            "mces_delta": round(
                summary_after["mean_top1_mces"] - summary_before["mean_top1_mces"], 2
            ),
        },
        "subgroup_breakdown": {
            "analog_supported_threshold_tanimoto": 0.45,
            "analog_supported": {
                "before_stage3": _summarize_rows(analog_before),
                "after_stage3": _summarize_rows(analog_after),
            },
            "scaffold_isolated": {
                "before_stage3": _summarize_rows(isolated_before),
                "after_stage3": _summarize_rows(isolated_after),
            },
        },
        "recovered_top1_before_stage3": recovered_top1_before,
        "recovered_top1_after_stage3": recovered_top1_after,
        "recovered_top10_after_stage3": recovered_top10_after,
        "folds": fold_summaries,
        "per_compound_after_stage3": all_after,
    }


def run_pytest_summary() -> Dict:
    cmd = [sys.executable, "-m", "pytest", "-v"]
    proc = subprocess.run(cmd, cwd=str(ROOT_DIR), capture_output=True, text=True)
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    passed = sum(1 for ln in lines if " PASSED" in ln)
    failed = sum(1 for ln in lines if " FAILED" in ln)
    by_file: Dict[str, int] = {}
    for ln in lines:
        if " PASSED" in ln and "::" in ln:
            test_file = ln.split("::", 1)[0].strip()
            by_file[test_file] = by_file.get(test_file, 0) + 1
    summary_line = lines[-1] if lines else ""
    return {
        "command": ".\\.venv\\Scripts\\python.exe -m pytest -v",
        "exit_code": proc.returncode,
        "passed": passed,
        "failed": failed,
        "by_file": by_file,
        "summary_line": summary_line,
    }


def run_all_evaluations(include_pytest: bool = True) -> Dict:
    t0 = time.perf_counter()
    dataset_path = ROOT_DIR / "data" / "drugs_metabolites.json"
    cache_path = ROOT_DIR / "data" / "model_cache" / "trained_pipeline_v1.pkl"

    dataset_sha_before = _sha256(dataset_path)
    cache_sha_before = _sha256(cache_path)

    pipeline = SpecElucidatePipeline(data_dir=ROOT_DIR / "data")
    pipeline.initialize(force_retrain=False)
    assert len(pipeline.records) == 64, f"Expected 64 records, found {len(pipeline.records)}"

    unique_formulas = len({r["formula"] for r in pipeline.records})
    unique_classes = len({r["drug_class"] for r in pipeline.records})

    pytest_info = (
        run_pytest_summary()
        if (include_pytest and "PYTEST_CURRENT_TEST" not in os.environ)
        else {"skipped": True, "reason": "Called inside active pytest session or --no-pytest"}
    )

    sample_eval = evaluate_sample_queries(pipeline)
    noisy_benchmark = pipeline.run_in_library_benchmark(sim_weight=0.55, seed=2026)
    held_out_benchmark = pipeline.run_benchmark(sim_weight=0.55, seed=2026)
    loo_eval = evaluate_full_loo_pretrained(pipeline)
    cv_eval = evaluate_8fold_unseen_cv(pipeline.records, sim_weight=0.55)

    dataset_sha_after = _sha256(dataset_path)
    cache_sha_after = _sha256(cache_path)
    assert dataset_sha_before == dataset_sha_after, "Dataset file was unexpectedly modified!"
    assert cache_sha_before == cache_sha_after, "Model cache .pkl was unexpectedly modified!"

    # Strip verbose per_compound from benchmark copy to keep JSON focused (keep full traces in LOO & CV)
    noisy_summary = {k: v for k, v in noisy_benchmark.items() if k != "per_compound"}
    noisy_summary["per_compound_count"] = len(noisy_benchmark.get("per_compound", []))
    noisy_summary["caveat"] = (
        "Memorized in-library upper bound; see unseen_8fold_cv_leak_free and "
        "train_vs_held_out_comparison for honest generalization."
    )

    held_out_summary = {
        k: v
        for k, v in held_out_benchmark.items()
        if k not in ("per_compound", "train_vs_held_out_comparison", "regularization_and_generalization_checks")
    }
    held_out_summary["per_compound_count"] = len(held_out_benchmark.get("per_compound", []))

    results = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "artifacts_integrity": {
            "dataset_path": "data/drugs_metabolites.json",
            "dataset_bytes": dataset_path.stat().st_size,
            "dataset_sha256": dataset_sha_after,
            "dataset_records": len(pipeline.records),
            "unique_formulas": unique_formulas,
            "unique_drug_classes": unique_classes,
            "model_cache_path": "data/model_cache/trained_pipeline_v1.pkl",
            "model_cache_bytes": cache_path.stat().st_size,
            "model_cache_sha256": cache_sha_after,
            "integrity_preserved": True,
            "train_summary": pipeline.train_summary,
        },
        "pytest_verification": pytest_info,
        "sample_queries_evaluation": sample_eval,
        "in_library_noisy_benchmark": noisy_summary,
        "held_out_benchmark_summary": held_out_summary,
        "train_vs_held_out_comparison": held_out_benchmark["train_vs_held_out_comparison"],
        "regularization_and_generalization_checks": held_out_benchmark["regularization_and_generalization_checks"],
        "leave_one_out_64_pretrained": loo_eval,
        "unseen_8fold_cv_leak_free": cv_eval,
        "literature_comparison": [
            {"model": "MSNovelist (Stravs et al., Nature Methods 2022)", "setting": "Unseen De Novo", "top1_pct": 2.10, "top10_pct": None, "notes": "Fingerprint + formula conditioned RNN"},
            {"model": "DiffMS (Bohde et al., ICML 2025)", "setting": "MassSpecGym Unseen De Novo", "top1_pct": 2.30, "top10_pct": 4.25, "notes": "Formula-constrained discrete graph diffusion"},
            {"model": "One Small Step w/ FPs (Neo et al., 2025)", "setting": "MassSpecGym Unseen De Novo", "top1_pct": 8.34, "top10_pct": 15.44, "notes": "MIST FP encoder + MolForge decoder"},
            {"model": "SpecElucidate Stage 1+2 (Before Stage 3)", "setting": "Strict 8-Fold Unseen CV (64 drugs)", "top1_pct": cv_eval["overall_before_stage3"]["top1_pct"], "top10_pct": cv_eval["overall_before_stage3"]["top10_pct"], "notes": "Retrieval + MedChem/BRICS de novo without forward simulation reranking"},
            {"model": "SpecElucidate Stage 1+2+3 (After Stage 3)", "setting": "Strict 8-Fold Unseen CV (64 drugs)", "top1_pct": cv_eval["overall_after_stage3"]["top1_pct"], "top10_pct": cv_eval["overall_after_stage3"]["top10_pct"], "notes": "Forward CID+Neural simulation reranking (sim_weight=0.55)"},
            {"model": "SpecElucidate LOO (Pre-trained 64-Drug DB)", "setting": "Hidden-from-DB LOO (exclude_ids)", "top1_pct": loo_eval["stage1_plus_2_plus_3_after_stage3"]["top1_pct"], "top10_pct": loo_eval["stage1_plus_2_plus_3_after_stage3"]["top10_pct"], "notes": "Target excluded from DB & known_smiles"},
            {"model": "SpecElucidate In-Library Noisy Retrieval", "setting": "64 Perturbed Spectra (In-DB)", "top1_pct": noisy_summary["stage3_reranked"]["top1_accuracy"], "top10_pct": noisy_summary["stage3_reranked"]["top10_accuracy"], "notes": "Reference compound present in DB"},
        ],
    }
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SpecElucidate AI empirical research evaluation.")
    parser.add_argument("--no-pytest", action="store_true", help="Skip spawning pytest subprocess.")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT_DIR / "docs" / "EVALUATION_RESULTS.json",
        help="Path to write structured JSON results.",
    )
    args = parser.parse_args()

    results = run_all_evaluations(include_pytest=not args.no_pytest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved evaluation results to {args.output} in {results['elapsed_seconds']}s")
    print(
        f"Sample queries: {results['sample_queries_evaluation']['in_library_top1_hits']}/5 in-library Top-1, "
        f"{results['sample_queries_evaluation']['hidden_top1_hits']}/5 hidden Top-1"
    )
    print(
        f"64-compound LOO (after Stage 3): "
        f"Top-1={results['leave_one_out_64_pretrained']['stage1_plus_2_plus_3_after_stage3']['top1_pct']}% "
        f"({results['leave_one_out_64_pretrained']['stage1_plus_2_plus_3_after_stage3']['top1_hits']}/64)"
    )
    cv_b = results["unseen_8fold_cv_leak_free"]["overall_before_stage3"]
    cv_a = results["unseen_8fold_cv_leak_free"]["overall_after_stage3"]
    print(
        f"Strict 8-fold unseen CV: Before Stage 3 Top-1={cv_b['top1_pct']}% ({cv_b['top1_hits']}/64) -> "
        f"After Stage 3 Top-1={cv_a['top1_pct']}% ({cv_a['top1_hits']}/64), "
        f"Top-10={cv_a['top10_pct']}%, Tanimoto={cv_a['mean_top1_tanimoto']}, MCES={cv_a['mean_top1_mces']}"
    )


if __name__ == "__main__":
    main()
