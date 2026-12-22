"""
Stage 2: Conditioned De Novo Molecular Structure Generator (MSNovelist / MADGEN / DiffMS inspired).

Addresses the database coverage gap where unknown molecules or drug metabolites
are absent from reference spectral libraries. Conditioned on:
  - Stage 1 predicted Morgan (ECFP4) fingerprint
  - Target precursor m/z (and optional molecular formula)
  - Top retrieved spectral scaffolds

Generates novel, chemically valid, sanitized RDKit molecular graphs via:
  1. Medicinal-chemistry metabolic/bioisosteric graph transformations
     (O-demethylation, N-demethylation, hydroxylation, methylation, acetylation,
      fluorine/chlorine bioisosteric swaps, carbonyl/hydroxyl conversions)
  2. BRICS fragment recombination across top-scoring scaffold analogs
Filters out exact database duplicates, enforces mass/formula constraints,
and scores generated structures by alignment with the predicted fingerprint.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Set

import numpy as np
from rdkit import Chem
from rdkit.Chem import AllChem, BRICS

from src.chemistry import (
    FP_BITS,
    canonicalize_smiles,
    get_molecule_properties,
    parse_smiles,
    smiles_to_morgan_fp,
    tanimoto_binary,
)

# Authentic medicinal-chemistry & Phase-I drug-metabolism SMARTS reaction rules
# (directly reflects drug discovery & metabolite elucidation use cases!)
MEDCHEM_REACTIONS = [
    ("N-Demethylation", "[N:1][CH3]>>[N:1]"),
    ("O-Demethylation", "[O:1][CH3]>>[O:1]"),
    ("N-Methylation", "[NH1,NH2:1]>>[N:1]C"),
    ("O-Methylation", "[OX2H1:1]>>[O:1]C"),
    ("Aromatic Hydroxylation", "[cH:1]>>[c:1]O"),
    ("Aromatic Fluorination", "[cH:1]>>[c:1]F"),
    ("Aromatic Methylation", "[cH:1]>>[c:1]C"),
    ("De-chlorination", "[c:1]Cl>>[cH:1]"),
    ("Chloro-to-Fluoro Bioisostere", "[c:1]Cl>>[c:1]F"),
    ("Ester Hydrolysis", "[C:1](=O)O[C]>>[C:1](=O)O"),
    ("O-Acetylation", "[OX2H1:1]>>[O:1]C(=O)C"),
    ("N-Acetylation", "[NX3;H2,H1:1]>>[N:1]C(=O)C"),
    ("Carboxylic Methyl Ester", "[C:1](=O)[OH]>>[C:1](=O)OC"),
    ("Alcohol Oxidation", "[CH1:1][OH]>>[C:1]=O"),
    ("Dehydroxylation", "[c:1][OH]>>[cH:1]"),
]


class DeNovoStructureGenerator:
    """Fingerprint- and precursor-conditioned de novo molecular graph generator."""

    def __init__(self) -> None:
        self._reactions = []
        for label, smarts in MEDCHEM_REACTIONS:
            try:
                rxn = AllChem.ReactionFromSmarts(smarts)
                if rxn is not None:
                    self._reactions.append((label, rxn))
            except Exception:
                continue

    def generate(
        self,
        pred_fp: np.ndarray,
        precursor_mz: float,
        seed_candidates: List[Dict],
        known_smiles: Set[str],
        formula: Optional[str] = None,
        max_candidates: int = 8,
        mass_window_da: float = 32.0,
    ) -> List[Dict]:
        """
        Generate novel, chemically valid molecular structures conditioned on the
        Stage 1 predicted fingerprint and precursor mass.
        """
        generated_map: Dict[str, Dict] = {}
        seeds = seed_candidates[:6]

        # 1. Medicinal chemistry & metabolic graph edits on top spectral scaffolds
        for seed in seeds:
            mol = parse_smiles(seed["smiles"])
            if mol is None:
                continue
            for rxn_label, rxn in self._reactions:
                try:
                    product_sets = rxn.RunReactants((mol,))
                except Exception:
                    continue
                for prod_tuple in product_sets[:4]:
                    prod = prod_tuple[0]
                    try:
                        Chem.SanitizeMol(prod)
                        can = Chem.MolToSmiles(prod, canonical=True)
                    except Exception:
                        continue
                    if not can or can in known_smiles or can in generated_map:
                        continue
                    self._consider_candidate(
                        can,
                        origin=f"De Novo ({rxn_label} of {seed['name']})",
                        pred_fp=pred_fp,
                        precursor_mz=precursor_mz,
                        formula=formula,
                        mass_window_da=mass_window_da,
                        generated_map=generated_map,
                    )

        # 2. BRICS retrosynthetic fragment recombination across top 4 scaffolds
        brics_frags: Set[str] = set()
        for seed in seeds[:4]:
            mol = parse_smiles(seed["smiles"])
            if mol is None:
                continue
            try:
                frags = BRICS.BRICSDecompose(mol, minFragmentSize=2)
                for f in frags:
                    brics_frags.add(f)
            except Exception:
                continue

        if len(brics_frags) >= 2:
            frag_mols = [m for m in (Chem.MolFromSmiles(f) for f in list(brics_frags)[:10]) if m is not None]
            try:
                builder = BRICS.BRICSBuild(frag_mols, maxDepth=1)
                count = 0
                for prod in builder:
                    count += 1
                    if count > 45:
                        break
                    try:
                        Chem.SanitizeMol(prod)
                        can = Chem.MolToSmiles(prod, canonical=True)
                    except Exception:
                        continue
                    if not can or can in known_smiles or can in generated_map:
                        continue
                    self._consider_candidate(
                        can,
                        origin="De Novo (BRICS Fragment Recombination)",
                        pred_fp=pred_fp,
                        precursor_mz=precursor_mz,
                        formula=formula,
                        mass_window_da=mass_window_da,
                        generated_map=generated_map,
                    )
            except Exception:
                pass

        results = list(generated_map.values())
        results.sort(key=lambda c: c["retrieval_score"], reverse=True)
        for idx, item in enumerate(results[:max_candidates], start=1):
            item["id"] = f"DENOVO-{idx:02d}"
            item["rank_stage1"] = len(seed_candidates) + idx
        return results[:max_candidates]

    def _consider_candidate(
        self,
        can_smiles: str,
        origin: str,
        pred_fp: np.ndarray,
        precursor_mz: float,
        formula: Optional[str],
        mass_window_da: float,
        generated_map: Dict[str, Dict],
    ) -> None:
        props = get_molecule_properties(can_smiles, adduct="[M+H]+")
        if props is None:
            return
        if props["heavy_atoms"] < 5 or props["heavy_atoms"] > 45:
            return

        mass_err = abs(props["precursor_mz"] - precursor_mz)
        formula_match = bool(formula and props["formula"].upper() == formula.strip().upper())
        if not formula_match and mass_err > mass_window_da:
            return

        fp = smiles_to_morgan_fp(can_smiles, n_bits=FP_BITS)
        if fp is None:
            return
        fp_sim = tanimoto_binary(pred_fp, fp)
        mass_bonus = float(np.exp(-0.5 * (mass_err / 2.5) ** 2))
        formula_bonus = 0.12 if formula_match else 0.0
        score = min(1.0, 0.78 * fp_sim + 0.18 * mass_bonus + formula_bonus)

        generated_map[can_smiles] = {
            "id": "DENOVO",
            "name": f"Novel Candidate ({props['formula']})",
            "smiles": can_smiles,
            "formula": props["formula"],
            "drug_class": origin,
            "indication": "AI-generated de novo candidate structure (not present in reference database)",
            "precursor_mz": props["precursor_mz"],
            "exact_mass": props["exact_mass"],
            "mass_error_da": round(mass_err, 4),
            "logp": props["logp"],
            "qed": props["qed"],
            "lipinski_violations": props["lipinski_violations"],
            "source": "DE_NOVO",
            "fp_similarity": round(fp_sim, 4),
            "retrieval_score": round(score, 4),
        }
