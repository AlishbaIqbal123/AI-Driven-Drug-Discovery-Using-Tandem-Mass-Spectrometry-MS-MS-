"""
Cheminformatics utilities powered by RDKit.

Handles SMILES canonicalization, exact mass & adduct m/z computation,
Morgan/ECFP4 fingerprints, Tanimoto similarity, MCES graph edit distance proxy,
drug-likeness descriptors, 2D SVG rendering, and physics-based bond-cleavage
fragmentation for forward MS/MS simulation.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Dict, List, Optional, Tuple

import numpy as np
from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import AllChem, BRICS, Descriptors, QED, rdFMCS, rdMolDescriptors
from rdkit.Chem.Draw import rdMolDraw2D

# Silence verbose RDKit sanitization warnings during de novo candidate exploration
RDLogger.DisableLog("rdApp.*")

PROTON_MASS = 1.007276466812
ADDUCT_SHIFTS: Dict[str, float] = {
    "[M+H]+": PROTON_MASS,
    "[M+Na]+": 22.989218,
    "[M+NH4]+": 18.033823,
    "[M-H]-": -PROTON_MASS,
    "[M+H-H2O]+": PROTON_MASS - 18.010565,
}

# Common CID neutral losses in positive-mode ESI-MS/MS (exact monoisotopic Da)
COMMON_NEUTRAL_LOSSES: List[Tuple[str, float, float]] = [
    ("-H2O", 18.010565, 0.55),
    ("-NH3", 17.026549, 0.45),
    ("-CO", 27.994915, 0.50),
    ("-C2H4", 28.031300, 0.35),
    ("-CH2O", 30.010565, 0.30),
    ("-CH3OH", 32.026215, 0.35),
    ("-CO2", 43.989829, 0.50),
    ("-C2H2O", 42.010565, 0.45),
    ("-HCOOH", 46.005479, 0.40),
    ("-CH3", 15.023475, 0.30),
    ("-HCl", 35.976678, 0.45),
]

FP_BITS = 256
FP_RADIUS = 2


def parse_smiles(smiles: str) -> Optional[Chem.Mol]:
    """Parse and sanitize a SMILES string into an RDKit Mol object."""
    if not smiles or not isinstance(smiles, str):
        return None
    try:
        mol = Chem.MolFromSmiles(smiles.strip())
        if mol is None:
            return None
        Chem.SanitizeMol(mol)
        return mol
    except Exception:
        return None


def canonicalize_smiles(smiles: str) -> Optional[str]:
    """Return canonical isomeric SMILES or None if invalid."""
    mol = parse_smiles(smiles)
    if mol is None:
        return None
    return Chem.MolToSmiles(mol, canonical=True)


@lru_cache(maxsize=2048)
def get_molecule_properties(smiles: str, adduct: str = "[M+H]+") -> Optional[Dict]:
    """Compute chemical identifiers, exact mass, adduct m/z, and drug-likeness metrics."""
    mol = parse_smiles(smiles)
    if mol is None:
        return None

    exact_mass = float(Descriptors.ExactMolWt(mol))
    mol_weight = float(Descriptors.MolWt(mol))
    formula = rdMolDescriptors.CalcMolFormula(mol)
    shift = ADDUCT_SHIFTS.get(adduct, PROTON_MASS)
    precursor_mz = exact_mass + shift

    hbd = int(rdMolDescriptors.CalcNumHBD(mol))
    hba = int(rdMolDescriptors.CalcNumHBA(mol))
    logp = float(Descriptors.MolLogP(mol))
    tpsa = float(rdMolDescriptors.CalcTPSA(mol))
    rot_bonds = int(rdMolDescriptors.CalcNumRotatableBonds(mol))
    rings = int(rdMolDescriptors.CalcNumRings(mol))
    heavy_atoms = int(mol.GetNumHeavyAtoms())
    try:
        qed_score = float(QED.qed(mol))
    except Exception:
        qed_score = 0.5

    lipinski_violations = sum(
        [
            mol_weight > 500.0,
            logp > 5.0,
            hbd > 5,
            hba > 10,
        ]
    )

    return {
        "canonical_smiles": Chem.MolToSmiles(mol, canonical=True),
        "formula": formula,
        "exact_mass": round(exact_mass, 5),
        "molecular_weight": round(mol_weight, 3),
        "adduct": adduct,
        "precursor_mz": round(precursor_mz, 4),
        "logp": round(logp, 2),
        "tpsa": round(tpsa, 2),
        "hbd": hbd,
        "hba": hba,
        "rotatable_bonds": rot_bonds,
        "rings": rings,
        "heavy_atoms": heavy_atoms,
        "qed": round(qed_score, 3),
        "lipinski_violations": lipinski_violations,
        "drug_like": lipinski_violations <= 1,
    }


@lru_cache(maxsize=4096)
def smiles_to_morgan_fp(smiles: str, n_bits: int = FP_BITS, radius: int = FP_RADIUS) -> Optional[np.ndarray]:
    """Compute binary Morgan (ECFP4-style) fingerprint as a float32 numpy vector."""
    mol = parse_smiles(smiles)
    if mol is None:
        return None
    fp = AllChem.GetMorganFingerprintAsBitVect(mol, radius=radius, nBits=n_bits)
    arr = np.zeros((n_bits,), dtype=np.float32)
    DataStructs.ConvertToNumpyArray(fp, arr)
    return arr


def tanimoto_binary(fp_a: np.ndarray, fp_b: np.ndarray) -> float:
    """Compute exact Tanimoto similarity between two binary/continuous non-negative vectors."""
    a = np.asarray(fp_a, dtype=np.float64)
    b = np.asarray(fp_b, dtype=np.float64)
    dot = float(np.dot(a, b))
    denom = float(np.dot(a, a) + np.dot(b, b) - dot)
    if denom <= 1e-12:
        return 0.0
    return max(0.0, min(1.0, dot / denom))


@lru_cache(maxsize=4096)
def _morgan_fp_bitvect_cached(canonical_smiles: str, n_bits: int = 1024):
    mol = Chem.MolFromSmiles(canonical_smiles)
    if mol is None:
        return None
    return AllChem.GetMorganFingerprintAsBitVect(mol, radius=2, nBits=n_bits)


@lru_cache(maxsize=8192)
def _tanimoto_pair_cached(smi_a: str, smi_b: str, n_bits: int = 1024) -> float:
    if smi_a == smi_b:
        return 1.0
    fp_a = _morgan_fp_bitvect_cached(smi_a, n_bits)
    fp_b = _morgan_fp_bitvect_cached(smi_b, n_bits)
    if fp_a is None or fp_b is None:
        return 0.0
    return float(DataStructs.TanimotoSimilarity(fp_a, fp_b))


def tanimoto_smiles(smiles_a: str, smiles_b: str, n_bits: int = 1024) -> float:
    """Compute standard 1024-bit Morgan (ECFP4) Tanimoto similarity between two SMILES."""
    can_a = canonicalize_smiles(smiles_a)
    can_b = canonicalize_smiles(smiles_b)
    if can_a is None or can_b is None:
        return 0.0
    if can_a == can_b:
        return 1.0
    a, b = (can_a, can_b) if can_a <= can_b else (can_b, can_a)
    return _tanimoto_pair_cached(a, b, n_bits)


@lru_cache(maxsize=4096)
def _mces_distance_cached(smi_a: str, smi_b: str, timeout: int = 1) -> float:
    if smi_a == smi_b:
        return 0.0
    mol_a = Chem.MolFromSmiles(smi_a)
    mol_b = Chem.MolFromSmiles(smi_b)
    if mol_a is None or mol_b is None:
        return 50.0
    e1 = mol_a.GetNumBonds()
    e2 = mol_b.GetNumBonds()
    try:
        mcs = rdFMCS.FindMCS(
            [mol_a, mol_b],
            timeout=timeout,
            ringMatchesRingOnly=True,
            completeRingsOnly=False,
            bondCompare=rdFMCS.BondCompare.CompareOrderExact,
        )
        e_mcs = int(mcs.numBonds) if mcs is not None else 0
    except Exception:
        e_mcs = 0
    return float(max(0, e1 + e2 - 2 * e_mcs))


def mces_distance_proxy(smiles_a: str, smiles_b: str, timeout: int = 1) -> float:
    """
    Compute Maximum Common Edge Subgraph (MCES) graph edit distance proxy
    aligned with MassSpecGym's structural distance metric:
        MCES_dist(G1, G2) = |E1| + |E2| - 2 * |E_MCS|
    Lower is better; 0.0 indicates identical molecular graph topology.
    """
    can_a = canonicalize_smiles(smiles_a)
    can_b = canonicalize_smiles(smiles_b)
    if can_a is None or can_b is None:
        return 50.0
    if can_a == can_b:
        return 0.0
    a, b = (can_a, can_b) if can_a <= can_b else (can_b, can_a)
    return _mces_distance_cached(a, b, timeout)


@lru_cache(maxsize=1024)
def render_molecule_svg(smiles: str, width: int = 280, height: int = 190) -> str:
    """Render a clean 2D molecular structure SVG suitable for dark or light UI cards."""
    mol = parse_smiles(smiles)
    if mol is None:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
            '<text x="50%" y="50%" text-anchor="middle" fill="#94a3b8" font-size="13">'
            "Invalid SMILES</text></svg>"
        )
    try:
        AllChem.Compute2DCoords(mol)
        drawer = rdMolDraw2D.MolDraw2DSVG(width, height)
        opts = drawer.drawOptions()
        opts.clearBackground = False
        opts.bondLineWidth = 1.8
        opts.padding = 0.12
        opts.addStereoAnnotation = True
        drawer.DrawMolecule(mol)
        drawer.FinishDrawing()
        svg = drawer.GetDrawingText()
        return svg
    except Exception:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
            '<text x="50%" y="50%" text-anchor="middle" fill="#94a3b8" font-size="13">'
            "Render unavailable</text></svg>"
        )


@lru_cache(maxsize=2048)
def _compute_cid_fragments_cached(
    canonical_smiles: str, adduct: str = "[M+H]+"
) -> Tuple[Tuple[float, float, str, str], ...]:
    mol = parse_smiles(canonical_smiles)
    if mol is None:
        return ()

    exact_mass = float(Descriptors.ExactMolWt(mol))
    shift = ADDUCT_SHIFTS.get(adduct, PROTON_MASS)
    precursor_mz = exact_mass + shift
    formula = rdMolDescriptors.CalcMolFormula(mol)

    peak_map: Dict[float, Dict] = {}

    def add_peak(mz: float, intensity: float, annotation: str, frag_smi: str = "") -> None:
        if mz < 40.0 or mz > precursor_mz + 1.5:
            return
        bucket = round(mz, 3)
        # Merge peaks within 0.02 Da
        for existing_mz in list(peak_map.keys()):
            if abs(existing_mz - bucket) <= 0.02:
                if intensity > peak_map[existing_mz]["intensity"]:
                    peak_map[existing_mz]["intensity"] = min(1.0, peak_map[existing_mz]["intensity"] + 0.35 * intensity)
                    peak_map[existing_mz]["annotation"] = annotation
                    if frag_smi:
                        peak_map[existing_mz]["frag_smiles"] = frag_smi
                return
        peak_map[bucket] = {
            "mz": round(mz, 4),
            "intensity": float(max(0.02, min(1.0, intensity))),
            "annotation": annotation,
            "frag_smiles": frag_smi,
        }

    # 1. Precursor ion
    add_peak(precursor_mz, 0.72, f"{adduct} ({formula})", Chem.MolToSmiles(mol))

    # 2. Functional-group gated neutral losses
    smarts_losses = [
        ("[OX2H]", "-H2O", 18.010565, 0.58),
        ("[NX3;H2,H1]", "-NH3", 17.026549, 0.52),
        ("[CX3]=O", "-CO", 27.994915, 0.55),
        ("C(=O)[OX2H1,OX2]", "-CO2", 43.989829, 0.60),
        ("C(=O)O", "-HCOOH", 46.005479, 0.44),
        ("C(=O)C", "-C2H2O", 42.010565, 0.50),
        ("[OX2][CH3]", "-CH3OH", 32.026215, 0.46),
        ("[OX2][CH3]", "-CH2O", 30.010565, 0.36),
        ("[NX3][CH3]", "-CH3", 15.023475, 0.42),
        ("[#6][#17]", "-HCl", 35.976678, 0.55),
        ("[CX4][CX4]", "-C2H4", 28.031300, 0.34),
    ]
    for smarts, label, loss_da, base_int in smarts_losses:
        patt = Chem.MolFromSmarts(smarts)
        if patt is not None and mol.HasSubstructMatch(patt):
            matches = len(mol.GetSubstructMatches(patt))
            add_peak(precursor_mz - loss_da, min(0.95, base_int + 0.08 * min(matches, 3)), f"{adduct}{label}")

    # 3. Single acyclic bond cleavages (C-N, C-O, C-S, C-C)
    cleavable_bonds: List[Tuple[int, float]] = []
    for bond in mol.GetBonds():
        if bond.IsInRing() or bond.GetBondType() != Chem.BondType.SINGLE:
            continue
        a1 = bond.GetBeginAtom()
        a2 = bond.GetEndAtom()
        nums = {a1.GetAtomicNum(), a2.GetAtomicNum()}
        # Heteroatom single bonds cleave most readily under CID
        if 7 in nums or 8 in nums or 16 in nums:
            weight = 0.88
        else:
            weight = 0.54
        cleavable_bonds.append((bond.GetIdx(), weight))

    primary_frags: List[Tuple[Chem.Mol, float]] = []
    for bond_idx, weight in cleavable_bonds[:24]:
        try:
            frag_mol = Chem.FragmentOnBonds(mol, [bond_idx], addDummies=False)
            frags = Chem.GetMolFrags(frag_mol, asMols=True, sanitizeFrags=False)
            for f in frags:
                try:
                    Chem.SanitizeMol(f)
                except Exception:
                    pass
                f_mass = float(Descriptors.ExactMolWt(f))
                if f_mass < 38.0 or f_mass >= exact_mass - 10.0:
                    continue
                # Stabilized cation / protonated ion mass
                has_hetero = any(at.GetAtomicNum() in (7, 8, 15, 16) for at in f.GetAtoms())
                ion_mz = f_mass + (PROTON_MASS if has_hetero else -1.007276)
                ion_intensity = weight * (1.0 if has_hetero else 0.72)
                f_smi = Chem.MolToSmiles(f)
                f_form = rdMolDescriptors.CalcMolFormula(f)
                add_peak(ion_mz, ion_intensity, f"CID frag [{f_form}]+", f_smi)
                if len(primary_frags) < 12 and f.GetNumHeavyAtoms() >= 5:
                    primary_frags.append((f, ion_intensity * 0.7))
        except Exception:
            continue

    # 4. BRICS fragmentation (captures amide, ester, ether, amine, ring-linker cleavages)
    try:
        brics_bonds = list(BRICS.FindBRICSBonds(mol))
        if brics_bonds:
            b_indices = []
            for (u, v), _ in brics_bonds[:12]:
                b = mol.GetBondBetweenAtoms(u, v)
                if b is not None:
                    b_indices.append(b.GetIdx())
            if b_indices:
                frag_mol = Chem.FragmentOnBonds(mol, b_indices, addDummies=False)
                for f in Chem.GetMolFrags(frag_mol, asMols=True, sanitizeFrags=False):
                    try:
                        Chem.SanitizeMol(f)
                    except Exception:
                        pass
                    f_mass = float(Descriptors.ExactMolWt(f))
                    if 42.0 <= f_mass < exact_mass - 12.0:
                        f_form = rdMolDescriptors.CalcMolFormula(f)
                        add_peak(f_mass + PROTON_MASS, 0.76, f"BRICS [{f_form}+H]+", Chem.MolToSmiles(f))
    except Exception:
        pass

    # 5. Secondary fragmentation (bond cleavage on top primary fragments)
    for pf, p_weight in primary_frags[:6]:
        for bond in pf.GetBonds():
            if bond.IsInRing() or bond.GetBondType() != Chem.BondType.SINGLE:
                continue
            try:
                sub = Chem.FragmentOnBonds(pf, [bond.GetIdx()], addDummies=False)
                for sf in Chem.GetMolFrags(sub, asMols=True, sanitizeFrags=False):
                    try:
                        Chem.SanitizeMol(sf)
                    except Exception:
                        pass
                    s_mass = float(Descriptors.ExactMolWt(sf))
                    if 42.0 <= s_mass < exact_mass - 25.0:
                        s_form = rdMolDescriptors.CalcMolFormula(sf)
                        add_peak(s_mass + PROTON_MASS, p_weight * 0.65, f"2nd CID [{s_form}]+", Chem.MolToSmiles(sf))
            except Exception:
                continue

    peaks = sorted(peak_map.values(), key=lambda x: x["mz"])
    if peaks:
        max_i = max(p["intensity"] for p in peaks)
        if max_i > 0:
            for p in peaks:
                p["intensity"] = round(p["intensity"] / max_i, 4)
    return tuple(
        (p["mz"], p["intensity"], p["annotation"], p["frag_smiles"])
        for p in peaks
    )


def compute_cid_fragments(smiles: str, adduct: str = "[M+H]+") -> List[Dict]:
    """
    Physics-informed in silico CID fragmentation using RDKit bond cleavages:
      1. Precursor ion [M+H]+ (or specified adduct)
      2. Chemically valid neutral losses gated by presence of matching functional groups
      3. Single acyclic bond cleavages + BRICS retrosynthetic bond cleavages
      4. Secondary cleavages of major sub-fragments
    Returns a sorted list of fresh fragment dictionaries: {mz, intensity, annotation, frag_smiles}.
    """
    can = canonicalize_smiles(smiles)
    if can is None:
        return []
    cached = _compute_cid_fragments_cached(can, adduct)
    return [
        {
            "mz": mz,
            "intensity": intensity,
            "annotation": annotation,
            "frag_smiles": frag_smiles,
        }
        for mz, intensity, annotation, frag_smiles in cached
    ]
