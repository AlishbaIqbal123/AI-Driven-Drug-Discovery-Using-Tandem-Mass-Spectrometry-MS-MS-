"""
MS/MS Tandem Mass Spectrum parsing, preprocessing, binning, and similarity metrics.

Supports MGF (Mascot Generic Format - used in MassSpecGym & GNPS), JSON,
and plain-text 'm/z intensity' peak tables.
"""

from __future__ import annotations

import json
import math
import re
from typing import Dict, List, Optional, Tuple

import numpy as np

MIN_MZ = 40.0
MAX_MZ = 540.0
N_MZ_BINS = 250       # 2.0 Da resolution across 40–540 Da
N_NL_BINS = 150       # Neutral-loss bins across 0–300 Da (2.0 Da resolution)
MAX_NL = 300.0


def _to_finite_float(val: object) -> Optional[float]:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    return num


def normalize_peaks(
    peaks: List[Dict],
    min_intensity: float = 0.005,
    max_peaks: int = 80,
) -> List[Dict]:
    """
    Normalize MS/MS peaks to relative base-peak intensity [0, 1],
    filter noise below min_intensity, merge near-duplicate m/z within 0.015 Da,
    and return peaks sorted by ascending m/z.
    """
    if not isinstance(peaks, (list, tuple)):
        return []
    cleaned: List[Dict] = []
    for p in peaks:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            mz = _to_finite_float(p[0])
            inten = _to_finite_float(p[1])
            ann = ""
        elif isinstance(p, dict):
            mz = _to_finite_float(p.get("mz"))
            inten = _to_finite_float(p.get("intensity"))
            ann = str(p.get("annotation", "") or "")
        else:
            continue
        if mz is None or inten is None or mz <= 0 or inten <= 0:
            continue
        cleaned.append({"mz": round(mz, 4), "intensity": inten, "annotation": ann})

    if not cleaned:
        return []

    max_i = max(p["intensity"] for p in cleaned)
    if max_i <= 0:
        return []

    # Sort descending by intensity to keep strongest peak when merging duplicates
    cleaned.sort(key=lambda x: x["intensity"], reverse=True)
    merged: List[Dict] = []
    for p in cleaned:
        rel_i = p["intensity"] / max_i
        if rel_i < min_intensity:
            continue
        duplicate = False
        for m in merged:
            if abs(m["mz"] - p["mz"]) <= 0.015:
                m["intensity"] = min(1.0, m["intensity"] + 0.25 * rel_i)
                if not m["annotation"] and p["annotation"]:
                    m["annotation"] = p["annotation"]
                duplicate = True
                break
        if not duplicate:
            merged.append(
                {
                    "mz": p["mz"],
                    "intensity": round(rel_i, 4),
                    "annotation": p["annotation"],
                }
            )
        if len(merged) >= max_peaks:
            break

    # Re-normalize after merging
    max_m = max(p["intensity"] for p in merged)
    for p in merged:
        p["intensity"] = round(p["intensity"] / max_m, 4)
    merged.sort(key=lambda x: x["mz"])
    return merged


def spectrum_to_feature_vector(
    peaks: List[Dict],
    precursor_mz: float,
    n_mz_bins: int = N_MZ_BINS,
    n_nl_bins: int = N_NL_BINS,
) -> np.ndarray:
    """
    MIST-inspired dual-domain spectral encoding:
      1. Binned fragment m/z intensities (sqrt-transformed for dynamic range balance)
      2. Binned neutral-loss intensities (precursor_mz - peak_mz)
      3. Global spectral descriptors (normalized precursor m/z, peak count, entropy, centroid)
    """
    mz_vec = np.zeros(n_mz_bins, dtype=np.float32)
    nl_vec = np.zeros(n_nl_bins, dtype=np.float32)

    norm_peaks = normalize_peaks(peaks)
    mz_width = (MAX_MZ - MIN_MZ) / n_mz_bins
    nl_width = MAX_NL / n_nl_bins

    intensities = []
    weighted_mz = 0.0
    total_int = 0.0

    for p in norm_peaks:
        mz = p["mz"]
        inten = math.sqrt(max(0.0, p["intensity"]))
        intensities.append(inten)
        weighted_mz += mz * inten
        total_int += inten

        if MIN_MZ <= mz < MAX_MZ:
            idx = int((mz - MIN_MZ) / mz_width)
            idx = min(n_mz_bins - 1, max(0, idx))
            mz_vec[idx] = max(mz_vec[idx], inten)
            # Soft Gaussian-like neighbor smoothing for tolerance robustness
            if idx > 0:
                mz_vec[idx - 1] = max(mz_vec[idx - 1], 0.25 * inten)
            if idx + 1 < n_mz_bins:
                mz_vec[idx + 1] = max(mz_vec[idx + 1], 0.25 * inten)

        nl = precursor_mz - mz
        if 0.0 <= nl < MAX_NL:
            nl_idx = int(nl / nl_width)
            nl_idx = min(n_nl_bins - 1, max(0, nl_idx))
            nl_vec[nl_idx] = max(nl_vec[nl_idx], inten)
            if nl_idx > 0:
                nl_vec[nl_idx - 1] = max(nl_vec[nl_idx - 1], 0.25 * inten)
            if nl_idx + 1 < n_nl_bins:
                nl_vec[nl_idx + 1] = max(nl_vec[nl_idx + 1], 0.25 * inten)

    # Normalize each block
    mz_norm = float(np.linalg.norm(mz_vec))
    if mz_norm > 1e-8:
        mz_vec /= mz_norm
    nl_norm = float(np.linalg.norm(nl_vec))
    if nl_norm > 1e-8:
        nl_vec /= nl_norm

    # Spectral summary features
    peak_count_feat = min(1.0, len(norm_peaks) / 40.0)
    prec_feat = min(1.5, precursor_mz / 500.0)
    centroid_feat = (weighted_mz / total_int / 500.0) if total_int > 1e-8 else 0.0
    if total_int > 1e-8 and len(intensities) > 1:
        probs = np.array(intensities, dtype=np.float64) / total_int
        entropy = float(-np.sum(probs * np.log(probs + 1e-12)) / math.log(len(intensities)))
    else:
        entropy = 0.0

    summary = np.array([prec_feat, peak_count_feat, centroid_feat, entropy], dtype=np.float32)
    return np.concatenate([mz_vec, nl_vec, summary])


def spectrum_to_mz_bins(peaks: List[Dict], n_bins: int = N_MZ_BINS) -> np.ndarray:
    """Convert peaks into a fixed-length [0, 1] binned m/z intensity vector for forward prediction."""
    vec = np.zeros(n_bins, dtype=np.float32)
    mz_width = (MAX_MZ - MIN_MZ) / n_bins
    for p in normalize_peaks(peaks):
        mz = p["mz"]
        if MIN_MZ <= mz < MAX_MZ:
            idx = min(n_bins - 1, max(0, int((mz - MIN_MZ) / mz_width)))
            vec[idx] = max(vec[idx], math.sqrt(p["intensity"]))
    return vec


def spectral_cosine_similarity(
    peaks_a: List[Dict],
    peaks_b: List[Dict],
    tolerance_da: float = 0.08,
    mz_power: float = 0.5,
    intensity_power: float = 0.5,
) -> Tuple[float, List[Dict]]:
    """
    Compute weighted greedy-matched MS/MS cosine similarity (standard in GNPS/Matchms)
    and return (score, matched_pairs).
    """
    pa = normalize_peaks(peaks_a)
    pb = normalize_peaks(peaks_b)
    if not pa or not pb:
        return 0.0, []

    wa = [((p["mz"] ** mz_power) * (p["intensity"] ** intensity_power)) for p in pa]
    wb = [((p["mz"] ** mz_power) * (p["intensity"] ** intensity_power)) for p in pb]

    norm_a = math.sqrt(sum(v * v for v in wa))
    norm_b = math.sqrt(sum(v * v for v in wb))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0, []

    # Candidate pairs within tolerance
    pairs: List[Tuple[float, int, int]] = []
    for i, p1 in enumerate(pa):
        for j, p2 in enumerate(pb):
            diff = abs(p1["mz"] - p2["mz"])
            if diff <= tolerance_da:
                pairs.append((wa[i] * wb[j], i, j))

    # Greedy bipartite matching sorted by contribution descending
    pairs.sort(key=lambda x: x[0], reverse=True)
    used_a = set()
    used_b = set()
    dot = 0.0
    matched: List[Dict] = []

    for prod, i, j in pairs:
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        dot += prod
        matched.append(
            {
                "exp_mz": pa[i]["mz"],
                "exp_intensity": pa[i]["intensity"],
                "sim_mz": pb[j]["mz"],
                "sim_intensity": pb[j]["intensity"],
                "delta_da": round(pa[i]["mz"] - pb[j]["mz"], 4),
                "annotation": pb[j].get("annotation") or pa[i].get("annotation", ""),
            }
        )

    score = max(0.0, min(1.0, dot / (norm_a * norm_b)))
    matched.sort(key=lambda x: x["exp_mz"])
    return round(score, 4), matched


def modified_cosine_similarity(
    peaks_a: List[Dict],
    prec_a: float,
    peaks_b: List[Dict],
    prec_b: float,
    tolerance_da: float = 0.08,
) -> float:
    """
    Compute GNPS-style Modified Cosine Similarity allowing neutral-loss / precursor-shift
    matches (Δm/z = prec_a - prec_b), useful for identifying structural analogs & metabolites.
    """
    pa = normalize_peaks(peaks_a)
    pb = normalize_peaks(peaks_b)
    if not pa or not pb:
        return 0.0

    shift = prec_a - prec_b
    wa = [math.sqrt(p["mz"] * p["intensity"]) for p in pa]
    wb = [math.sqrt(p["mz"] * p["intensity"]) for p in pb]
    norm_a = math.sqrt(sum(v * v for v in wa))
    norm_b = math.sqrt(sum(v * v for v in wb))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0

    pairs: List[Tuple[float, int, int]] = []
    for i, p1 in enumerate(pa):
        for j, p2 in enumerate(pb):
            if abs(p1["mz"] - p2["mz"]) <= tolerance_da or abs((p1["mz"] - p2["mz"]) - shift) <= tolerance_da:
                pairs.append((wa[i] * wb[j], i, j))

    pairs.sort(key=lambda x: x[0], reverse=True)
    used_a = set()
    used_b = set()
    dot = 0.0
    for prod, i, j in pairs:
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        dot += prod
    return round(max(0.0, min(1.0, dot / (norm_a * norm_b))), 4)


def perturb_spectrum(
    peaks: List[Dict],
    rng: np.random.Generator,
    mz_jitter_da: float = 0.012,
    intensity_noise: float = 0.18,
    dropout_prob: float = 0.08,
    noise_peaks: int = 2,
    precursor_mz: float = 300.0,
) -> List[Dict]:
    """
    Simulate realistic experimental instrument variation (collision energy fluctuations,
    m/z calibration jitter, peak dropout, and low-intensity chemical background noise).
    Used for both data augmentation during ML training and held-out benchmark evaluation.
    """
    out: List[Dict] = []
    for idx, p in enumerate(peaks):
        # Always keep the strongest diagnostic peak or precursor
        if idx > 0 and p["intensity"] < 0.75 and rng.random() < dropout_prob:
            continue
        mz = max(40.0, p["mz"] + float(rng.normal(0.0, mz_jitter_da)))
        factor = max(0.25, 1.0 + float(rng.normal(0.0, intensity_noise)))
        out.append(
            {
                "mz": round(mz, 4),
                "intensity": round(p["intensity"] * factor, 4),
                "annotation": p.get("annotation", ""),
            }
        )

    for _ in range(noise_peaks):
        noise_mz = float(rng.uniform(45.0, max(60.0, precursor_mz - 5.0)))
        noise_int = float(rng.uniform(0.02, 0.09))
        out.append({"mz": round(noise_mz, 4), "intensity": round(noise_int, 4), "annotation": "noise"})

    return normalize_peaks(out)


def parse_mgf_text(text: str) -> List[Dict]:
    """Parse one or more MS/MS spectra from Mascot Generic Format (.mgf) text."""
    spectra: List[Dict] = []
    current: Optional[Dict] = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        upper = line.upper()
        if upper == "BEGIN IONS":
            current = {
                "title": "Uploaded MGF Spectrum",
                "precursor_mz": None,
                "adduct": "[M+H]+",
                "formula": None,
                "peaks": [],
            }
            continue
        if upper == "END IONS":
            if current is not None and current["peaks"]:
                norm_peaks = normalize_peaks(current["peaks"])
                if norm_peaks:
                    if current["precursor_mz"] is None:
                        current["precursor_mz"] = max(p["mz"] for p in norm_peaks)
                    current["peaks"] = norm_peaks
                    spectra.append(current)
            current = None
            continue
        if current is None:
            continue

        if "=" in line:
            key, val = line.split("=", 1)
            key = key.strip().upper()
            val = val.strip()
            if key == "TITLE":
                current["title"] = val
            elif key in ("PEPMASS", "PRECURSOR_MZ"):
                try:
                    current["precursor_mz"] = float(val.split()[0])
                except ValueError:
                    pass
            elif key == "ADDUCT":
                current["adduct"] = val
            elif key == "FORMULA":
                current["formula"] = val
        else:
            parts = re.split(r"[\s,;]+", line)
            if len(parts) >= 2:
                try:
                    mz = float(parts[0])
                    inten = float(parts[1])
                    current["peaks"].append({"mz": mz, "intensity": inten})
                except ValueError:
                    pass

    return spectra


def parse_spectrum_input(raw_text: str, filename: str = "") -> Dict:
    """Auto-detect and parse MGF, JSON, or plain-text 'm/z intensity' spectrum input."""
    text = raw_text.strip()
    if not text:
        raise ValueError("Empty spectrum input.")

    # 1. JSON format
    if text.startswith("{") or text.startswith("[") or filename.lower().endswith(".json"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON spectrum input: {exc}") from exc

        if isinstance(data, list):
            raw_peaks = data
            peaks = normalize_peaks(raw_peaks)
            if not peaks:
                raise ValueError("JSON spectrum contains no valid positive (m/z, intensity) peaks.")
            return {
                "title": filename or "JSON Spectrum",
                "precursor_mz": max(p["mz"] for p in peaks),
                "adduct": "[M+H]+",
                "formula": None,
                "peaks": peaks,
            }

        if not isinstance(data, dict):
            raise ValueError("JSON spectrum must be a JSON object with 'peaks' or a list of peaks.")

        raw_peaks = data.get("peaks")
        if not isinstance(raw_peaks, list):
            raise ValueError("JSON spectrum 'peaks' field must be a list.")

        for p in raw_peaks:
            if isinstance(p, dict):
                if _to_finite_float(p.get("mz")) is None or _to_finite_float(p.get("intensity")) is None:
                    raise ValueError("Each peak object must have numeric finite 'mz' and 'intensity'.")
            elif isinstance(p, (list, tuple)) and len(p) >= 2:
                if _to_finite_float(p[0]) is None or _to_finite_float(p[1]) is None:
                    raise ValueError("Each peak pair must contain numeric finite [mz, intensity].")
            else:
                raise ValueError("Each entry in 'peaks' must be an object or [mz, intensity] pair.")

        peaks = normalize_peaks(raw_peaks)
        if not peaks:
            raise ValueError("JSON spectrum contains no valid positive (m/z, intensity) peaks.")

        raw_prec = data.get("precursor_mz")
        if raw_prec is not None:
            prec = _to_finite_float(raw_prec)
            if prec is None or prec <= 0:
                raise ValueError("JSON spectrum 'precursor_mz' must be a positive finite number.")
        else:
            prec = max(p["mz"] for p in peaks)

        title = data.get("title") or data.get("name") or filename or "JSON Spectrum"
        adduct = data.get("adduct") or "[M+H]+"
        formula = data.get("formula")
        return {
            "title": str(title),
            "precursor_mz": float(prec),
            "adduct": str(adduct),
            "formula": str(formula) if formula is not None else None,
            "peaks": peaks,
        }

    # 2. MGF format
    if "BEGIN IONS" in text.upper() or filename.lower().endswith(".mgf"):
        parsed = parse_mgf_text(text)
        if not parsed:
            raise ValueError("No valid BEGIN IONS ... END IONS block found in MGF file.")
        return parsed[0]

    # 3. Plain text / CSV peak list
    peaks = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.lower().startswith("mz"):
            continue
        parts = re.split(r"[\s,;\t]+", line)
        if len(parts) >= 2:
            try:
                peaks.append({"mz": float(parts[0]), "intensity": float(parts[1])})
            except ValueError:
                continue
    norm = normalize_peaks(peaks)
    if not norm:
        raise ValueError("Could not parse any valid positive (m/z, intensity) peaks from input.")
    return {
        "title": filename or "Custom Peak List",
        "precursor_mz": max(p["mz"] for p in norm),
        "adduct": "[M+H]+",
        "formula": None,
        "peaks": norm,
    }
