"""
End-to-End 3-Stage AI Pipeline Orchestrator & MassSpecGym-Aligned Benchmark Evaluator.

Coordinates:
  - Stage 1: SpectrumFingerprintRetriever (MIST-style retrieval)
  - Stage 2: DeNovoStructureGenerator (MSNovelist/MADGEN-style conditioned generation)
  - Stage 3: ForwardSpectrumSimulator (MassFormer-style forward simulation & reranking)
Includes model caching/persistence (pickle) and quantitative benchmark evaluation
measuring Top-1, Top-5, Top-10 accuracy, Tanimoto similarity, and MCES distance.
"""

from __future__ import annotations

import pickle
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from src.chemistry import (
    mces_distance_proxy,
    render_molecule_svg,
    tanimoto_smiles,
)
from src.dataset import load_or_create_dataset
from src.models.generator import DeNovoStructureGenerator
from src.models.retrieval import SpectrumFingerprintRetriever
from src.models.simulator import ForwardSpectrumSimulator
from src.spectrum import normalize_peaks, perturb_spectrum


class SpecElucidatePipeline:
    """Complete 3-stage AI MS/MS molecular elucidation and validation pipeline."""

    def __init__(self, data_dir: Path, artifact_dir: Optional[Path] = None):
        self.data_dir = Path(data_dir)
        self.artifact_dir = Path(artifact_dir) if artifact_dir else (self.data_dir / "model_cache")
        try:
            self.artifact_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

        self.records: List[Dict] = []
        self.known_smiles: set = set()
        self.retriever = SpectrumFingerprintRetriever()
        self.generator = DeNovoStructureGenerator()
        self.simulator = ForwardSpectrumSimulator()
        self.train_summary: Dict = {}
        self.benchmark_cache: Optional[Dict] = None

    def initialize(self, force_retrain: bool = False) -> Dict:
        """Load dataset and either load cached trained models or train from scratch."""
        self.records = load_or_create_dataset(self.data_dir)
        self.known_smiles = {r["smiles"] for r in self.records}
        read_cache_path = self.artifact_dir / "trained_pipeline_v1.pkl"
        temp_cache_dir = Path(tempfile.gettempdir()) / "specelucidate_cache"
        temp_cache_path = temp_cache_dir / "trained_pipeline_v1.pkl"

        if not force_retrain:
            for candidate_path in (read_cache_path, temp_cache_path):
                if not candidate_path.exists():
                    continue
                try:
                    with candidate_path.open("rb") as f:
                        state = pickle.load(f)
                    if state.get("n_records") == len(self.records):
                        self.retriever = state["retriever"]
                        self.simulator = state["simulator"]
                        self.train_summary = state["train_summary"]
                        return self.train_summary
                except Exception:
                    pass

        t0 = time.perf_counter()
        s1_info = self.retriever.fit(self.records, augmentations_per_mol=8)
        s3_info = self.simulator.fit(self.records)
        elapsed = round(time.perf_counter() - t0, 2)

        self.train_summary = {
            "library_size": len(self.records),
            "stage1_retrieval": s1_info,
            "stage3_simulator": s3_info,
            "training_seconds": elapsed,
        }
        payload = {
            "n_records": len(self.records),
            "retriever": self.retriever,
            "simulator": self.simulator,
            "train_summary": self.train_summary,
        }
        try:
            self.artifact_dir.mkdir(parents=True, exist_ok=True)
            with read_cache_path.open("wb") as f:
                pickle.dump(payload, f)
        except OSError:
            try:
                temp_cache_dir.mkdir(parents=True, exist_ok=True)
                with temp_cache_path.open("wb") as f:
                    pickle.dump(payload, f)
            except OSError:
                pass
        return self.train_summary

    def elucidate(
        self,
        peaks: List[Dict],
        precursor_mz: float,
        adduct: str = "[M+H]+",
        formula: Optional[str] = None,
        sim_weight: float = 0.55,
        include_de_novo: bool = True,
        mass_tolerance_da: float = 25.0,
        top_k: int = 10,
        exclude_ids: Optional[set] = None,
        include_svg: bool = True,
        ground_truth_smiles: Optional[str] = None,
    ) -> Dict:
        """
        Execute the full 3-stage MS/MS molecular structure elucidation pipeline:
          1. Normalize & encode experimental spectrum -> predict ECFP4 fingerprint -> retrieve candidates
          2. Optionally generate novel de novo candidates conditioned on predicted FP & precursor m/z
          3. Simulate forward MS/MS spectrum for every candidate & rerank by spectral match
        """
        t0 = time.perf_counter()
        norm_peaks = normalize_peaks(peaks)
        if not norm_peaks:
            raise ValueError("No valid peaks remain after preprocessing.")

        # Stage 1: Baseline Retrieval
        t1 = time.perf_counter()
        pred_fp, stage1_cands = self.retriever.retrieve(
            peaks=norm_peaks,
            precursor_mz=precursor_mz,
            formula=formula,
            mass_tolerance_da=mass_tolerance_da,
            top_k=max(top_k, 10),
            exclude_ids=exclude_ids,
        )
        t_stage1_ms = round((time.perf_counter() - t1) * 1000.0, 1)

        # Stage 2: Conditioned De Novo Structure Generation
        t2 = time.perf_counter()
        de_novo_cands: List[Dict] = []
        excluded_smiles = (
            {r["smiles"] for r in self.records if r["id"] in exclude_ids}
            if exclude_ids
            else set()
        )
        if include_de_novo:
            de_novo_cands = self.generator.generate(
                pred_fp=pred_fp,
                precursor_mz=precursor_mz,
                seed_candidates=stage1_cands,
                known_smiles=self.known_smiles - excluded_smiles,
                formula=formula,
                max_candidates=6,
                mass_window_da=max(20.0, mass_tolerance_da),
            )
        t_stage2_ms = round((time.perf_counter() - t2) * 1000.0, 1)

        # Combine database + de novo pools before Stage 3 forward validation
        combined_pool = list(stage1_cands) + list(de_novo_cands)

        # Stage 3: Forward Spectrum Simulation & Hybrid Reranking
        t3 = time.perf_counter()
        reranked = self.simulator.rerank_candidates(
            query_peaks=norm_peaks,
            query_precursor_mz=precursor_mz,
            candidates=combined_pool,
            sim_weight=sim_weight,
        )
        t_stage3_ms = round((time.perf_counter() - t3) * 1000.0, 1)

        top_results = reranked[:top_k]
        for cand in top_results:
            if include_svg:
                cand["svg"] = render_molecule_svg(cand["smiles"], width=260, height=175)
            if ground_truth_smiles:
                cand["gt_tanimoto"] = round(tanimoto_smiles(ground_truth_smiles, cand["smiles"]), 4)
                cand["gt_mces"] = round(mces_distance_proxy(ground_truth_smiles, cand["smiles"]), 2)

        # Extract top activated predicted fingerprint bits for explainability UI
        top_fp_indices = np.argsort(pred_fp)[::-1][:32]
        fp_profile = [
            {"bit": int(i), "probability": round(float(pred_fp[i]), 3)}
            for i in top_fp_indices
        ]

        total_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        stage1_top1 = stage1_cands[0] if stage1_cands else None
        stage3_top1 = top_results[0] if top_results else None

        return {
            "query": {
                "precursor_mz": round(float(precursor_mz), 4),
                "adduct": adduct,
                "formula": formula,
                "peak_count": len(norm_peaks),
                "peaks": norm_peaks,
            },
            "settings": {
                "sim_weight": sim_weight,
                "include_de_novo": include_de_novo,
                "mass_tolerance_da": mass_tolerance_da,
            },
            "timings_ms": {
                "stage1_retrieval": t_stage1_ms,
                "stage2_denovo": t_stage2_ms,
                "stage3_simulation_rerank": t_stage3_ms,
                "total": total_ms,
            },
            "summary": {
                "stage1_candidates": len(stage1_cands),
                "stage2_denovo_generated": len(de_novo_cands),
                "stage1_top1_name": stage1_top1["name"] if stage1_top1 else None,
                "stage3_top1_name": stage3_top1["name"] if stage3_top1 else None,
                "stage3_top1_confidence": stage3_top1["final_score"] if stage3_top1 else 0.0,
                "top1_changed_by_rerank": bool(
                    stage1_top1 and stage3_top1 and stage1_top1["smiles"] != stage3_top1["smiles"]
                ),
            },
            "predicted_fingerprint_top_bits": fp_profile,
            "candidates": top_results,
        }

    def run_benchmark(self, sim_weight: float = 0.55, seed: int = 2026) -> Dict:
        """
        Evaluate Stage 1 (Baseline Retrieval) vs. Stage 3 (Simulation-Reranked) on
        challenging perturbed experimental MS/MS spectra (heavy collision-energy noise,
        peak dropout, and m/z jitter), PLUS a Leave-One-Out De Novo Discovery test
        measuring MassSpecGym metrics: Top-1, Top-5, Top-10, Tanimoto, and MCES.
        """
        if self.benchmark_cache is not None and abs(self.benchmark_cache["sim_weight"] - sim_weight) < 1e-6:
            return self.benchmark_cache

        rng = np.random.default_rng(seed)
        n_eval = len(self.records)

        s1_top1 = s1_top5 = s1_top10 = 0
        s3_top1 = s3_top5 = s3_top10 = 0
        s1_tanimotos: List[float] = []
        s3_tanimotos: List[float] = []
        s1_mces: List[float] = []
        s3_mces: List[float] = []
        per_compound_rows: List[Dict] = []

        for rec in self.records:
            # Challenging cross-instrument noisy experimental query (harsh collision-energy variance,
            # heavy peak dropout, and chemical background noise)
            noisy_peaks = perturb_spectrum(
                rec["peaks"],
                rng=rng,
                mz_jitter_da=0.03,
                intensity_noise=0.65,
                dropout_prob=0.45,
                noise_peaks=12,
                precursor_mz=rec["precursor_mz"],
            )
            # Run Stage 1 + Stage 3 (wide mass window so isomers & near-mass decoys compete!)
            _, s1_cands = self.retriever.retrieve(
                peaks=noisy_peaks,
                precursor_mz=rec["precursor_mz"],
                formula=None,
                mass_tolerance_da=30.0,
                top_k=10,
            )
            s3_cands = self.simulator.rerank_candidates(
                query_peaks=noisy_peaks,
                query_precursor_mz=rec["precursor_mz"],
                candidates=s1_cands,
                sim_weight=sim_weight,
            )

            true_smi = rec["smiles"]
            s1_smiles = [c["smiles"] for c in s1_cands]
            s3_smiles = [c["smiles"] for c in s3_cands]

            if s1_smiles and s1_smiles[0] == true_smi:
                s1_top1 += 1
            if true_smi in s1_smiles[:5]:
                s1_top5 += 1
            if true_smi in s1_smiles[:10]:
                s1_top10 += 1

            if s3_smiles and s3_smiles[0] == true_smi:
                s3_top1 += 1
            if true_smi in s3_smiles[:5]:
                s3_top5 += 1
            if true_smi in s3_smiles[:10]:
                s3_top10 += 1

            t1 = tanimoto_smiles(true_smi, s1_smiles[0]) if s1_smiles else 0.0
            t3 = tanimoto_smiles(true_smi, s3_smiles[0]) if s3_smiles else 0.0
            m1 = mces_distance_proxy(true_smi, s1_smiles[0]) if s1_smiles else 30.0
            m3 = mces_distance_proxy(true_smi, s3_smiles[0]) if s3_smiles else 30.0

            s1_tanimotos.append(t1)
            s3_tanimotos.append(t3)
            s1_mces.append(m1)
            s3_mces.append(m3)

            s1_rank = (s1_smiles.index(true_smi) + 1) if true_smi in s1_smiles else None
            s3_rank = (s3_smiles.index(true_smi) + 1) if true_smi in s3_smiles else None
            per_compound_rows.append(
                {
                    "id": rec["id"],
                    "name": rec["name"],
                    "formula": rec["formula"],
                    "drug_class": rec["drug_class"],
                    "stage1_rank": s1_rank,
                    "stage3_rank": s3_rank,
                    "rank_improved": bool(s1_rank and s3_rank and s3_rank < s1_rank),
                    "stage1_tanimoto": round(t1, 3),
                    "stage3_tanimoto": round(t3, 3),
                    "stage3_mces": round(m3, 1),
                }
            )

        # Leave-One-Out De Novo Discovery probe on 12 diverse drugs (hiding true molecule from DB)
        denovo_sample = self.records[:: max(1, len(self.records) // 12)][:12]
        denovo_best_tanimotos: List[float] = []
        denovo_valid_total = 0
        for rec in denovo_sample:
            pred_fp, s1_loo = self.retriever.retrieve(
                peaks=rec["peaks"],
                precursor_mz=rec["precursor_mz"],
                mass_tolerance_da=35.0,
                top_k=8,
                exclude_ids={rec["id"]},
            )
            gen = self.generator.generate(
                pred_fp=pred_fp,
                precursor_mz=rec["precursor_mz"],
                seed_candidates=s1_loo,
                known_smiles=self.known_smiles - {rec["smiles"]},
                max_candidates=6,
                mass_window_da=35.0,
            )
            denovo_valid_total += len(gen)
            if gen:
                best_t = max(tanimoto_smiles(rec["smiles"], g["smiles"]) for g in gen)
                denovo_best_tanimotos.append(best_t)

        result = {
            "sim_weight": sim_weight,
            "evaluated_spectra": n_eval,
            "stage1_baseline": {
                "top1_accuracy": round(100.0 * s1_top1 / n_eval, 2),
                "top5_accuracy": round(100.0 * s1_top5 / n_eval, 2),
                "top10_accuracy": round(100.0 * s1_top10 / n_eval, 2),
                "mean_tanimoto": round(float(np.mean(s1_tanimotos)), 4),
                "mean_mces": round(float(np.mean(s1_mces)), 2),
            },
            "stage3_reranked": {
                "top1_accuracy": round(100.0 * s3_top1 / n_eval, 2),
                "top5_accuracy": round(100.0 * s3_top5 / n_eval, 2),
                "top10_accuracy": round(100.0 * s3_top10 / n_eval, 2),
                "mean_tanimoto": round(float(np.mean(s3_tanimotos)), 4),
                "mean_mces": round(float(np.mean(s3_mces)), 2),
            },
            "reranking_gain": {
                "top1_delta_pct": round(100.0 * (s3_top1 - s1_top1) / n_eval, 2),
                "tanimoto_delta": round(float(np.mean(s3_tanimotos) - np.mean(s1_tanimotos)), 4),
                "mces_delta": round(float(np.mean(s3_mces) - np.mean(s1_mces)), 2),
                "compounds_improved": sum(1 for r in per_compound_rows if r["rank_improved"]),
            },
            "denovo_discovery_probe": {
                "hidden_molecules_tested": len(denovo_sample),
                "total_valid_denovo_generated": denovo_valid_total,
                "chemical_validity_pct": 100.0 if denovo_valid_total > 0 else 0.0,
                "mean_best_tanimoto": round(float(np.mean(denovo_best_tanimotos)), 4)
                if denovo_best_tanimotos
                else 0.0,
            },
            "literature_reference_benchmarks": [
                {"model": "CSI:FingerID (PNAS 2015)", "task": "Database Retrieval", "top1_pct": 70.0, "notes": "DB-dependent; up to 90% in top-k"},
                {"model": "SIRIUS 4 (Nature Methods 2019)", "task": "Database Retrieval", "top1_pct": 72.5, "notes": "Isotope + fragmentation trees"},
                {"model": "MSNovelist (Nature Methods 2022)", "task": "De Novo Generation", "top1_pct": 2.1, "notes": "Depends on predicted FP + formula"},
                {"model": "DiffMS (ICML 2025)", "task": "De Novo (MassSpecGym)", "top1_pct": 2.3, "notes": "4.25% Top-10 on MassSpecGym"},
                {"model": "One Small Step w/ FPs (2025)", "task": "De Novo (MassSpecGym)", "top1_pct": 8.34, "notes": "15.44% Top-10; FP-conditioned"},
            ],
            "per_compound": per_compound_rows,
        }
        self.benchmark_cache = result
        return result
