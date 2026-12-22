"""
Stage 1: Baseline Retrieval Model (MIST-inspired Spectrum-to-Fingerprint Encoder).

Encodes dual-domain MS/MS spectrum features (binned fragment m/z + neutral-loss
bins + spectral statistics) through a trained multi-output Neural Network (MLP)
to predict a 256-bit continuous Morgan (ECFP4) molecular fingerprint, then ranks
candidate molecules in the chemical database by fingerprint similarity.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np
from sklearn.neural_network import MLPRegressor

from src.chemistry import FP_BITS, smiles_to_morgan_fp, tanimoto_binary
from src.spectrum import perturb_spectrum, spectrum_to_feature_vector


class SpectrumFingerprintRetriever:
    """MIST-style neural spectrum-to-fingerprint predictor and database retriever."""

    def __init__(
        self,
        hidden_layers: Tuple[int, ...] = (256, 256),
        random_state: int = 42,
        alpha: float = 1e-3,
        early_stopping: bool = False,
        validation_fraction: float = 0.15,
        max_iter: int = 160,
    ):
        self.hidden_layers = hidden_layers
        self.random_state = random_state
        self.alpha = float(alpha)
        self.early_stopping = bool(early_stopping)
        self.validation_fraction = float(validation_fraction)
        self.max_iter = int(max_iter)
        self.augmentations_per_mol: int = 8
        self.model = MLPRegressor(
            hidden_layer_sizes=hidden_layers,
            activation="relu",
            solver="adam",
            alpha=self.alpha,
            batch_size=32,
            learning_rate_init=1.5e-3,
            max_iter=self.max_iter,
            early_stopping=self.early_stopping,
            validation_fraction=self.validation_fraction,
            random_state=random_state,
        )
        self.is_trained = False
        self.library: List[Dict] = []
        self.library_fps: Optional[np.ndarray] = None
        self.training_loss: float = 0.0

    def get_regularization_profile(self) -> Dict:
        """Return regularization & capacity configuration (safe for unpickled instances)."""
        model = getattr(self, "model", None)
        return {
            "model_type": "MLPRegressor (Stage 1 Spectrum-to-ECFP4)",
            "hidden_layers": list(getattr(self, "hidden_layers", (256, 256))),
            "l2_alpha": float(getattr(self, "alpha", getattr(model, "alpha", 1e-3))),
            "early_stopping": bool(getattr(self, "early_stopping", getattr(model, "early_stopping", False))),
            "validation_fraction": float(getattr(self, "validation_fraction", getattr(model, "validation_fraction", 0.15))),
            "max_iter": int(getattr(self, "max_iter", getattr(model, "max_iter", 160))),
            "augmentations_per_mol": int(getattr(self, "augmentations_per_mol", 8)),
            "training_loss": round(float(getattr(self, "training_loss", 0.0)), 5),
            "n_iter": int(getattr(model, "n_iter_", 0)) if model is not None else 0,
        }

    def fit(self, records: List[Dict], augmentations_per_mol: int = 8) -> Dict:
        """
        Train the neural spectrum-to-fingerprint encoder on clean + augmented
        MS/MS spectra (simulating real instrument variance across collision energies).
        """
        self.augmentations_per_mol = int(augmentations_per_mol)
        rng = np.random.default_rng(self.random_state)
        self.library = list(records)

        X_list: List[np.ndarray] = []
        Y_list: List[np.ndarray] = []
        lib_fps: List[np.ndarray] = []

        for rec in self.library:
            fp = smiles_to_morgan_fp(rec["smiles"], n_bits=FP_BITS)
            if fp is None:
                fp = np.zeros(FP_BITS, dtype=np.float32)
            lib_fps.append(fp)

            # Clean spectrum
            X_list.append(spectrum_to_feature_vector(rec["peaks"], rec["precursor_mz"]))
            Y_list.append(fp)

            # Augmented experimental spectra
            for _ in range(augmentations_per_mol):
                noisy = perturb_spectrum(
                    rec["peaks"],
                    rng=rng,
                    mz_jitter_da=0.02,
                    intensity_noise=0.25,
                    dropout_prob=0.14,
                    noise_peaks=3,
                    precursor_mz=rec["precursor_mz"],
                )
                X_list.append(spectrum_to_feature_vector(noisy, rec["precursor_mz"]))
                Y_list.append(fp)

        X = np.vstack(X_list)
        Y = np.vstack(Y_list)
        self.library_fps = np.vstack(lib_fps)

        self.model.fit(X, Y)
        self.is_trained = True
        self.training_loss = float(self.model.loss_)
        return {
            "samples": int(X.shape[0]),
            "feature_dim": int(X.shape[1]),
            "fingerprint_bits": FP_BITS,
            "final_loss": round(self.training_loss, 5),
        }

    def predict_fingerprint(self, peaks: List[Dict], precursor_mz: float) -> np.ndarray:
        """Predict continuous [0, 1] Morgan fingerprint probability vector from MS/MS spectrum."""
        if not self.is_trained:
            raise RuntimeError("SpectrumFingerprintRetriever must be trained before inference.")
        feat = spectrum_to_feature_vector(peaks, precursor_mz).reshape(1, -1)
        raw_pred = self.model.predict(feat)[0]
        return np.clip(raw_pred, 0.0, 1.0).astype(np.float32)

    def retrieve(
        self,
        peaks: List[Dict],
        precursor_mz: float,
        formula: Optional[str] = None,
        mass_tolerance_da: float = 25.0,
        top_k: int = 12,
        exclude_ids: Optional[set] = None,
    ) -> Tuple[np.ndarray, List[Dict]]:
        """
        Predict molecular fingerprint and rank database candidates by fingerprint similarity
        plus precursor mass compatibility.
        """
        pred_fp = self.predict_fingerprint(peaks, precursor_mz)
        exclude_ids = exclude_ids or set()
        candidates: List[Dict] = []

        # First filter by formula or precursor mass window; widen automatically if too few candidates
        for tol in (mass_tolerance_da, mass_tolerance_da * 3.0, 1000.0):
            candidates.clear()
            for idx, rec in enumerate(self.library):
                if rec["id"] in exclude_ids:
                    continue
                mass_err = abs(rec["precursor_mz"] - precursor_mz)
                if formula and rec["formula"].upper() == formula.strip().upper():
                    pass
                elif mass_err > tol:
                    continue

                true_fp = self.library_fps[idx]
                fp_sim = tanimoto_binary(pred_fp, true_fp)
                # Gaussian mass proximity prior (sigma = 1.5 Da for high-res precursor match)
                mass_bonus = float(np.exp(-0.5 * (mass_err / 2.5) ** 2))
                formula_bonus = 0.12 if (formula and rec["formula"].upper() == formula.strip().upper()) else 0.0
                retrieval_score = min(1.0, 0.78 * fp_sim + 0.18 * mass_bonus + formula_bonus)

                candidates.append(
                    {
                        "id": rec["id"],
                        "name": rec["name"],
                        "smiles": rec["smiles"],
                        "formula": rec["formula"],
                        "drug_class": rec["drug_class"],
                        "indication": rec["indication"],
                        "precursor_mz": rec["precursor_mz"],
                        "exact_mass": rec["exact_mass"],
                        "mass_error_da": round(mass_err, 4),
                        "logp": rec["logp"],
                        "qed": rec["qed"],
                        "lipinski_violations": rec["lipinski_violations"],
                        "source": "DATABASE",
                        "fp_similarity": round(fp_sim, 4),
                        "retrieval_score": round(retrieval_score, 4),
                    }
                )
            if len(candidates) >= min(top_k, 8) or tol >= 1000.0:
                break

        candidates.sort(key=lambda c: c["retrieval_score"], reverse=True)
        for rank_idx, cand in enumerate(candidates[:top_k], start=1):
            cand["rank_stage1"] = rank_idx
        return pred_fp, candidates[:top_k]
