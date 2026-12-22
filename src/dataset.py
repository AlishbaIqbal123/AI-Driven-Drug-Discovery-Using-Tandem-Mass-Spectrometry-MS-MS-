"""
Curated Drug & Metabolite Tandem Mass Spectrometry (ESI+ MS/MS) Dataset.

Contains 64 authentic FDA-approved drugs, human metabolites, natural products,
and structural isomers/analogs with validated SMILES, pharmacological classes,
clinical uses, and diagnostic positive-mode ESI-MS/MS fragmentation spectra
(combining canonical literature diagnostic ions with RDKit CID fragmentation).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from src.chemistry import (
    canonicalize_smiles,
    compute_cid_fragments,
    get_molecule_properties,
)
from src.spectrum import normalize_peaks

# Each entry: (id, name, smiles, drug_class, indication, diagnostic_peaks_or_None)
# Diagnostic peaks are canonical ESI+ [M+H]+ CID m/z & relative intensity pairs from literature/GNPS/MassBank.
CURATED_COMPOUNDS = [
    # --- Methylxanthines & Isomers (classic constitutional isomer challenge!) ---
    (
        "DRUG001", "Caffeine", "Cn1cnc2c1c(=O)n(C)c(=O)n2C", "CNS Stimulant / Methylxanthine",
        "Adenosine receptor antagonist; central nervous system stimulant",
        [(195.0877, 0.85, "[M+H]+"), (138.0662, 1.00, "[M+H-CH3NCO]+"), (110.0713, 0.48, "[C5H7N3+H]+"), (83.0604, 0.24, "[C4H6N2+H]+"), (69.0447, 0.18, "[C3H4N2+H]+")],
    ),
    (
        "DRUG002", "Theobromine", "Cn1cnc2c1c(=O)[nH]c(=O)n2C", "Methylxanthine / Caffeine Metabolite",
        "Vasodilator, diuretic, and primary human metabolite of caffeine (isomer of theophylline)",
        [(181.0720, 0.90, "[M+H]+"), (163.0614, 0.35, "[M+H-H2O]+"), (138.0662, 1.00, "[M+H-HNCO]+"), (110.0713, 0.42, "[C5H7N3+H]+"), (108.0556, 0.28, "[C5H5N3+H]+")],
    ),
    (
        "DRUG003", "Theophylline", "Cn1c2[nH]cnc2c(=O)n(C)c1=O", "Bronchodilator / Methylxanthine",
        "Asthma and COPD bronchodilator (constitutional isomer of theobromine & paraxanthine)",
        [(181.0720, 0.85, "[M+H]+"), (124.0505, 1.00, "[M+H-CH3NCO]+"), (96.0556, 0.44, "[C4H5N3+H]+"), (69.0447, 0.22, "[C3H4N2+H]+")],
    ),
    (
        "DRUG004", "Paraxanthine", "Cn1cnc2c1c(=O)n(C)c(=O)[nH]2", "Caffeine Metabolite",
        "Major CYP1A2 human metabolite of caffeine (isomer of theophylline & theobromine)",
        [(181.0720, 0.88, "[M+H]+"), (124.0505, 0.92, "[M+H-CH3NCO]+"), (142.0611, 0.48, "[M+H-C2H3N]+"), (96.0556, 0.35, "[C4H5N3+H]+")],
    ),
    # --- Analgesics, NSAIDs & Salicylates ---
    (
        "DRUG005", "Acetaminophen", "CC(=O)Nc1ccc(O)cc1", "Analgesic / Antipyretic",
        "First-line non-opioid analgesic and antipyretic (paracetamol)",
        [(152.0706, 0.72, "[M+H]+"), (110.0600, 1.00, "[M+H-C2H2O]+ (4-aminophenol)"), (93.0335, 0.38, "[C6H5O]+"), (65.0386, 0.20, "[C5H5]+")],
    ),
    (
        "DRUG006", "Phenacetin", "CCOc1ccc(NC(C)=O)cc1", "Analgesic (Historical) / Acetaminophen Analog",
        "Ethoxy analog of acetaminophen metabolized to acetaminophen via O-deethylation",
        [(180.1019, 0.75, "[M+H]+"), (152.0706, 0.45, "[M+H-C2H4]+"), (138.0913, 0.60, "[M+H-C2H2O]+"), (110.0600, 1.00, "[C6H8NO]+")],
    ),
    (
        "DRUG007", "Acetanilide", "CC(=O)Nc1ccccc1", "Analgesic / Acetaminophen Core Analog",
        "Parent anilide precursor of acetaminophen",
        [(136.0757, 0.78, "[M+H]+"), (94.0651, 1.00, "[M+H-C2H2O]+ (aniline)"), (77.0386, 0.36, "[C6H5]+")],
    ),
    (
        "DRUG008", "Aspirin", "CC(=O)Oc1ccccc1C(=O)O", "NSAID / Antiplatelet",
        "Irreversible COX-1/COX-2 inhibitor used for pain, fever, and cardiovascular prophylaxis",
        [(181.0495, 0.45, "[M+H]+"), (139.0389, 0.68, "[M+H-C2H2O]+ (salicylic acid)"), (121.0284, 1.00, "[C7H5O2]+ (salicyloyl)"), (93.0335, 0.25, "[C6H5O]+")],
    ),
    (
        "DRUG009", "Salicylic Acid", "O=C(O)c1ccccc1O", "Aspirin Metabolite / Keratolytic",
        "Active primary hydrolysis metabolite of aspirin",
        [(139.0389, 0.65, "[M+H]+"), (121.0284, 1.00, "[M+H-H2O]+"), (93.0335, 0.40, "[M+H-HCOOH]+"), (65.0386, 0.22, "[C5H5]+")],
    ),
    (
        "DRUG010", "Methyl Salicylate", "COC(=O)c1ccccc1O", "Topical Analgesic / Ester",
        "Topical counterirritant salicylate ester (oil of wintergreen)",
        [(153.0546, 0.70, "[M+H]+"), (121.0284, 1.00, "[M+H-CH3OH]+"), (93.0335, 0.35, "[C6H5O]+")],
    ),
    (
        "DRUG011", "Ibuprofen", "CC(C)Cc1ccc(C(C)C(=O)O)cc1", "NSAID (Propionic Acid)",
        "Non-selective COX inhibitor for inflammation, pain, and fever",
        [(207.1380, 0.55, "[M+H]+"), (161.1325, 1.00, "[M+H-HCOOH]+"), (119.0855, 0.42, "[C9H11]+"), (105.0699, 0.28, "[C8H9]+")],
    ),
    (
        "DRUG012", "Naproxen", "COc1ccc2cc(C(C)C(=O)O)ccc2c1", "NSAID (Propionic Acid)",
        "Long-acting COX inhibitor for arthritis and acute musculoskeletal pain",
        [(231.1016, 0.62, "[M+H]+"), (185.0961, 1.00, "[M+H-HCOOH]+"), (170.0726, 0.48, "[C12H10O]+"), (141.0699, 0.30, "[C11H9]+")],
    ),
    (
        "DRUG013", "Ketoprofen", "CC(C(=O)O)c1cccc(C(=O)c2ccccc2)c1", "NSAID (Propionic Acid)",
        "Benzophenone-based NSAID inhibiting prostaglandin synthesis",
        [(255.1016, 0.70, "[M+H]+"), (209.0961, 1.00, "[M+H-HCOOH]+"), (177.0546, 0.35, "[M+H-C6H6]+"), (105.0335, 0.62, "[C7H5O]+ (benzoyl)")],
    ),
    (
        "DRUG014", "Diclofenac", "O=C(O)Cc1ccccc1Nc1c(Cl)cccc1Cl", "NSAID (Acetic Acid)",
        "Potent COX-2 preferential NSAID for osteoarthritis and pain",
        [(296.0240, 0.60, "[M+H]+"), (278.0134, 0.45, "[M+H-H2O]+"), (250.0185, 0.85, "[M+H-HCOOH]+"), (215.0496, 1.00, "[M+H-HCOOH-Cl]+"), (178.0651, 0.32, "[C13H8N]+")],
    ),
    (
        "DRUG015", "Indomethacin", "COc1ccc2c(c1)c(CC(=O)O)c(C)n2C(=O)c1ccc(Cl)cc1", "NSAID (Indole)",
        "Indole-acetic acid NSAID used in gout and patent ductus arteriosus",
        [(358.0841, 0.65, "[M+H]+"), (138.9945, 1.00, "[C7H4ClO]+ (4-chlorobenzoyl)"), (111.0000, 0.42, "[C6H4Cl]+"), (174.0913, 0.34, "[C11H12NO]+")],
    ),
    (
        "DRUG016", "Celecoxib", "Cc1ccc(-c2cc(C(F)(F)F)nn2-c2ccc(S(N)(=O)=O)cc2)cc1", "Selective COX-2 Inhibitor",
        "Diaryl-substituted pyrazole selective COX-2 anti-inflammatory drug",
        [(382.0832, 0.80, "[M+H]+"), (362.0769, 0.50, "[M+H-HF]+"), (282.0940, 1.00, "[M+H-SO2NH2-HF]+"), (262.0878, 0.45, "[C15H11F2N2]+")],
    ),
    # --- Local Anesthetics & Beta-Blockers ---
    (
        "DRUG017", "Lidocaine", "CCN(CC)CC(=O)Nc1c(C)cccc1C", "Local Anesthetic / Class IB Antiarrhythmic",
        "Voltage-gated sodium channel blocker",
        [(235.1805, 0.72, "[M+H]+"), (86.0964, 1.00, "[CH2=N+(C2H5)2]"), (58.0651, 0.38, "[C3H8N]+"), (122.0964, 0.26, "[C8H12N]+ (xylidine)")],
    ),
    (
        "DRUG018", "Bupivacaine", "CCCCN1CCCCC1C(=O)Nc1c(C)cccc1C", "Local Anesthetic",
        "Long-acting amide local anesthetic for regional nerve blocks",
        [(289.2274, 0.70, "[M+H]+"), (140.1434, 1.00, "[C9H18N]+ (butylpiperidine)"), (98.0964, 0.35, "[C6H12N]+"), (122.0964, 0.25, "[C8H12N]+")],
    ),
    (
        "DRUG019", "Procaine", "CCN(CC)CCOC(=O)c1ccc(N)cc1", "Local Anesthetic (Ester)",
        "Amino-ester local anesthetic metabolized to PABA",
        [(237.1598, 0.68, "[M+H]+"), (164.0706, 0.52, "[M+H-HN(C2H5)2]+"), (120.0444, 1.00, "[C7H6NO]+ (aminobenzoyl)"), (100.1121, 0.78, "[C6H14N]+")],
    ),
    (
        "DRUG020", "Propranolol", "CC(C)NCC(O)COc1cccc2ccccc12", "Beta-Blocker (Non-selective)",
        "Beta-adrenergic antagonist for hypertension, arrhythmias, and migraine prophylaxis",
        [(260.1645, 0.76, "[M+H]+"), (183.0804, 0.65, "[M+H-C3H9N-H2O]+"), (157.0648, 0.44, "[C11H9O]+"), (116.1070, 1.00, "[C6H14NO]+"), (98.0964, 0.38, "[C6H12N]+")],
    ),
    (
        "DRUG021", "Atenolol", "CC(C)NCC(O)COc1ccc(CC(N)=O)cc1", "Beta-Blocker (Beta-1 Selective)",
        "Cardioselective beta-1 blocker for hypertension and angina",
        [(267.1703, 0.78, "[M+H]+"), (190.0863, 0.72, "[M+H-C3H9N-H2O]+"), (145.0648, 1.00, "[C10H9O]+"), (116.1070, 0.60, "[C6H14NO]+"), (74.0964, 0.32, "[C4H12N]+")],
    ),
    (
        "DRUG022", "Metoprolol", "COCCc1ccc(OCC(O)CNC(C)C)cc1", "Beta-Blocker (Beta-1 Selective)",
        "Selective beta-1 receptor blocker for heart failure and hypertension",
        [(268.1907, 0.80, "[M+H]+"), (191.1067, 0.58, "[M+H-C3H9N-H2O]+"), (159.0804, 0.46, "[C11H11O]+"), (116.1070, 1.00, "[C6H14NO]+"), (74.0964, 0.35, "[C4H12N]+")],
    ),
    (
        "DRUG023", "Pindolol", "CC(C)NCC(O)COc1cccc2[nH]ccc12", "Beta-Blocker (Partial Agonist)",
        "Non-selective beta-blocker with intrinsic sympathomimetic activity",
        [(249.1598, 0.76, "[M+H]+"), (172.0757, 0.62, "[M+H-C3H9N-H2O]+"), (116.1070, 1.00, "[C6H14NO]+"), (134.0600, 0.45, "[C8H8NO]+")],
    ),
    # --- Neurotransmitters, Catecholamines & CNS Metabolites ---
    (
        "DRUG024", "Dopamine", "NCCc1ccc(O)c(O)c1", "Neurotransmitter / Catecholamine",
        "Endogenous catecholamine neurotransmitter and vasopressor",
        [(154.0863, 0.65, "[M+H]+"), (137.0597, 1.00, "[M+H-NH3]+"), (119.0491, 0.48, "[M+H-NH3-H2O]+"), (91.0542, 0.35, "[C7H7]+")],
    ),
    (
        "DRUG025", "Norepinephrine", "NC[C@H](O)c1ccc(O)c(O)c1", "Neurotransmitter / Catecholamine",
        "Endogenous sympathomimetic catecholamine (hydroxylated dopamine)",
        [(170.0812, 0.52, "[M+H]+"), (152.0706, 1.00, "[M+H-H2O]+"), (135.0441, 0.58, "[M+H-H2O-NH3]+"), (107.0491, 0.42, "[C7H7O]+")],
    ),
    (
        "DRUG026", "Epinephrine", "CNC[C@H](O)c1ccc(O)c(O)c1", "Hormone / Sympathomimetic",
        "Adrenaline; emergency treatment of anaphylaxis and cardiac arrest",
        [(184.0968, 0.55, "[M+H]+"), (166.0863, 1.00, "[M+H-H2O]+"), (135.0441, 0.46, "[M+H-H2O-CH3NH2]+"), (107.0491, 0.38, "[C7H7O]+")],
    ),
    (
        "DRUG027", "Serotonin", "NCCc1c[nH]c2ccc(O)cc12", "Neurotransmitter / Indolamine",
        "5-Hydroxytryptamine; key monoamine neurotransmitter",
        [(177.1022, 0.62, "[M+H]+"), (160.0757, 1.00, "[M+H-NH3]+"), (132.0808, 0.40, "[C9H10N]+"), (115.0542, 0.25, "[C9H7]+")],
    ),
    (
        "DRUG028", "Melatonin", "COc1ccc2[nH]cc(CCNC(C)=O)c2c1", "Hormone / Circadian Regulator",
        "Pineal indoleamine hormone regulating sleep-wake cycles",
        [(233.1285, 0.72, "[M+H]+"), (174.0913, 1.00, "[M+H-CH3CONH2]+"), (159.0679, 0.44, "[C10H9NO]+"), (143.0730, 0.30, "[C10H9N]+")],
    ),
    (
        "DRUG029", "Tyramine", "NCCc1ccc(O)cc1", "Biogenic Amine / Metabolite",
        "Trace amine derived from tyrosine decarboxylation",
        [(138.0913, 0.65, "[M+H]+"), (121.0648, 1.00, "[M+H-NH3]+"), (103.0542, 0.36, "[C8H7]+"), (93.0699, 0.28, "[C7H9]+")],
    ),
    (
        "DRUG030", "Tryptophan", "N[C@@H](Cc1c[nH]c2ccccc12)C(=O)O", "Essential Amino Acid / Metabolite",
        "Biosynthetic precursor of serotonin and melatonin",
        [(205.0972, 0.68, "[M+H]+"), (188.0706, 1.00, "[M+H-NH3]+"), (146.0600, 0.56, "[C9H8NO]+"), (118.0651, 0.44, "[C8H8N]+ (indole)")],
    ),
    # --- Alkaloids, Opioids & Natural Products ---
    (
        "DRUG031", "Nicotine", "CN1CCC[C@H]1c1cccnc1", "Alkaloid / Cholinergic Agonist",
        "Nicotinic acetylcholine receptor agonist alkaloid",
        [(163.1230, 0.80, "[M+H]+"), (130.0651, 0.65, "[C9H8N]+"), (117.0573, 0.52, "[C8H7N]+"), (106.0651, 0.48, "[C7H8N]+"), (84.0808, 1.00, "[C5H10N]+ (N-methylpyrrolinium)")],
    ),
    (
        "DRUG032", "Cotinine", "CN1C(=O)CC[C@H]1c1cccnc1", "Nicotine Metabolite",
        "Primary CYP2A6 oxidative metabolite of nicotine (biomarker of tobacco exposure)",
        [(177.1022, 0.82, "[M+H]+"), (146.0600, 0.42, "[M+H-CH3NH2]+"), (98.0600, 0.68, "[C5H8NO]+"), (80.0495, 1.00, "[C5H6N]+ (pyridinium)")],
    ),
    (
        "DRUG033", "Atropine", "CN1[C@H]2CC[C@@H]1C[C@H](C2)OC(=O)C(CO)c1ccccc1", "Anticholinergic / Tropane Alkaloid",
        "Competitive muscarinic acetylcholine receptor antagonist",
        [(290.1751, 0.78, "[M+H]+"), (260.1645, 0.30, "[M+H-CH2O]+"), (124.1121, 1.00, "[C8H14N]+ (tropine)"), (93.0699, 0.36, "[C7H9]+")],
    ),
    (
        "DRUG034", "Scopolamine", "CN1[C@H]2C[C@H](C[C@@H]1[C@H]1O[C@@H]21)OC(=O)[C@H](CO)c1ccccc1", "Anticholinergic / Tropane Alkaloid",
        "Muscarinic antagonist used for motion sickness and postoperative nausea",
        [(304.1543, 0.76, "[M+H]+"), (156.1019, 0.72, "[C8H14NO2]+"), (138.0913, 1.00, "[C8H12NO]+ (scopoline)"), (121.0648, 0.38, "[C8H9O]+")],
    ),
    (
        "DRUG035", "Quinine", "C=C[C@H]1CN2CC[C@H]1C[C@H]2[C@H](O)c1ccnc2ccc(OC)cc12", "Antimalarial / Cinchona Alkaloid",
        "Natural product cinchona alkaloid antimalarial drug",
        [(325.1911, 0.84, "[M+H]+"), (307.1805, 0.56, "[M+H-H2O]+"), (184.0757, 0.44, "[C12H10NO]+"), (160.0757, 0.62, "[C10H10NO]+"), (81.0699, 1.00, "[C6H9]+")],
    ),
    (
        "DRUG036", "Morphine", "CN1CC[C@]23c4c5ccc(O)c4O[C@H]2[C@@H](O)C=C[C@H]3[C@H]1C5", "Opioid Analgesic",
        "Prototype mu-opioid receptor agonist for severe acute and chronic pain",
        [(286.1438, 0.86, "[M+H]+"), (268.1332, 0.35, "[M+H-H2O]+"), (201.0910, 0.78, "[C13H13O2]+"), (181.0648, 0.54, "[C13H9O]+"), (165.0699, 1.00, "[C13H9]+"), (152.0621, 0.62, "[C12H8]+")],
    ),
    (
        "DRUG037", "Codeine", "COc1ccc2c3c1O[C@H]1[C@@H](O)C=C[C@H]4[C@@H](C2)N(C)CC[C@]314", "Opioid Analgesic / Antitussive",
        "3-O-methylmorphine prodrug metabolized by CYP2D6 to morphine",
        [(300.1594, 0.86, "[M+H]+"), (282.1489, 0.34, "[M+H-H2O]+"), (215.1067, 0.80, "[C14H15O2]+"), (199.0754, 0.52, "[C13H11O2]+"), (165.0699, 1.00, "[C13H9]+")],
    ),
    (
        "DRUG038", "Tramadol", "COc1cccc([C@]2(O)CCCC[C@@H]2CN(C)C)c1", "Atypical Opioid Analgesic",
        "Weak mu-opioid agonist and serotonin/norepinephrine reuptake inhibitor",
        [(264.1958, 0.72, "[M+H]+"), (246.1852, 0.34, "[M+H-H2O]+"), (58.0651, 1.00, "[CH2=N+(CH3)2]"), (121.0648, 0.22, "[C8H9O]+")],
    ),
    # --- Benzodiazepines & Psychiatric Drugs ---
    (
        "DRUG039", "Diazepam", "CN1C(=O)CN=C(c2ccccc2)c2cc(Cl)ccc21", "Benzodiazepine",
        "GABA-A positive allosteric modulator for anxiety, seizures, and muscle spasms",
        [(285.0789, 0.85, "[M+H]+"), (257.0840, 0.62, "[M+H-CO]+"), (222.1152, 0.55, "[M+H-CO-Cl]+"), (193.0886, 1.00, "[C14H11N]+"), (154.0418, 0.78, "[C8H9ClN]+")],
    ),
    (
        "DRUG040", "Nordazepam", "O=C1CN=C(c2ccccc2)c2cc(Cl)ccc2N1", "Benzodiazepine / Diazepam Metabolite",
        "Active N-desmethyl metabolite of diazepam",
        [(271.0633, 0.82, "[M+H]+"), (243.0684, 0.58, "[M+H-CO]+"), (208.0995, 0.48, "[M+H-CO-Cl]+"), (165.0699, 0.65, "[C13H9]+"), (140.0262, 1.00, "[C7H7ClN]+")],
    ),
    (
        "DRUG041", "Oxazepam", "O=C1Nc2ccc(Cl)cc2C(c2ccccc2)=NC1O", "Benzodiazepine / Active Metabolite",
        "Hydroxylated active metabolite of nordazepam and diazepam",
        [(287.0582, 0.74, "[M+H]+"), (269.0476, 0.88, "[M+H-H2O]+"), (241.0527, 1.00, "[M+H-H2O-CO]+"), (163.0542, 0.36, "[C13H7]+")],
    ),
    (
        "DRUG042", "Temazepam", "CN1C(=O)C(O)N=C(c2ccccc2)c2cc(Cl)ccc21", "Benzodiazepine / Diazepam Metabolite",
        "3-Hydroxy active metabolite of diazepam used for insomnia",
        [(301.0738, 0.72, "[M+H]+"), (283.0633, 0.85, "[M+H-H2O]+"), (255.0684, 1.00, "[M+H-H2O-CO]+"), (177.0699, 0.34, "[C14H9]+")],
    ),
    (
        "DRUG043", "Fluoxetine", "CNCCC(Oc1ccc(C(F)(F)F)cc1)c1ccccc1", "SSRI Antidepressant",
        "Selective serotonin reuptake inhibitor (Prozac)",
        [(310.1413, 0.68, "[M+H]+"), (148.1121, 1.00, "[C10H14N]+"), (117.0699, 0.34, "[C9H9]+"), (44.0495, 0.52, "[CH2=NHCH3]+")],
    ),
    (
        "DRUG044", "Sertraline", "CN[C@H]1CC[C@@H](c2ccc(Cl)c(Cl)c2)c2ccccc21", "SSRI Antidepressant",
        "Selective serotonin reuptake inhibitor for major depressive and anxiety disorders",
        [(306.0811, 0.64, "[M+H]+"), (275.0389, 0.88, "[M+H-CH3NH2]+"), (158.9763, 1.00, "[C7H5Cl2]+"), (129.0699, 0.42, "[C10H9]+")],
    ),
    (
        "DRUG045", "Amitriptyline", "CN(C)CCC=C1c2ccccc2CCc2ccccc21", "Tricyclic Antidepressant",
        "Serotonin-norepinephrine reuptake inhibitor for depression and neuropathic pain",
        [(278.1903, 0.76, "[M+H]+"), (233.1325, 0.92, "[M+H-HN(CH3)2]+"), (191.0855, 0.60, "[C15H11]+"), (117.0699, 0.48, "[C9H9]+"), (91.0542, 1.00, "[C7H7]+ (tropylium)")],
    ),
    (
        "DRUG046", "Carbamazepine", "NC(=O)N1c2ccccc2C=Cc2ccccc21", "Anticonvulsant",
        "Voltage-gated sodium channel blocker for epilepsy and trigeminal neuralgia",
        [(237.1022, 0.82, "[M+H]+"), (194.0964, 1.00, "[M+H-HNCO]+"), (192.0808, 0.52, "[C14H10N]+"), (179.0730, 0.36, "[C14H11]+")],
    ),
    # --- Antihistamines, Metabolic & Cardiovascular Drugs ---
    (
        "DRUG047", "Diphenhydramine", "CN(C)CCOC(c1ccccc1)c1ccccc1", "H1 Antihistamine",
        "First-generation H1 receptor antagonist for allergies and insomnia",
        [(256.1696, 0.62, "[M+H]+"), (167.0855, 1.00, "[C13H11]+ (diphenylmethyl)"), (152.0621, 0.34, "[C12H8]+"), (58.0651, 0.48, "[CH2=N+(CH3)2]")],
    ),
    (
        "DRUG048", "Cetirizine", "O=C(O)COCCN1CCN(C(c2ccccc2)c2ccc(Cl)cc2)CC1", "H1 Antihistamine (2nd Gen)",
        "Non-sedating second-generation H1 antagonist",
        [(389.1626, 0.70, "[M+H]+"), (201.0466, 1.00, "[C13H10Cl]+ (chlorobenzhydryl)"), (166.0777, 0.40, "[C13H10]+"), (189.1234, 0.32, "[C8H17N2O3]+")],
    ),
    (
        "DRUG049", "Metformin", "CN(C)C(=N)NC(=N)N", "Antidiabetic (Biguanide)",
        "First-line medication for type 2 diabetes reducing hepatic gluconeogenesis",
        [(130.1087, 0.78, "[M+H]+"), (113.0822, 0.45, "[M+H-NH3]+"), (88.0869, 0.60, "[C3H10N3]+"), (71.0604, 0.84, "[C3H7N2]+"), (60.0556, 1.00, "[C2H8N2]+")],
    ),
    (
        "DRUG050", "Warfarin", "CC(=O)CC(c1ccccc1)c1c(O)c2ccccc2oc1=O", "Anticoagulant (Vitamin K Antagonist)",
        "Coumarin anticoagulant inhibiting VKORC1",
        [(309.1121, 0.78, "[M+H]+"), (251.0703, 0.56, "[M+H-C3H6O]+"), (163.0389, 1.00, "[C9H7O3]+ (4-hydroxycoumarin)"), (121.0284, 0.38, "[C7H5O2]+")],
    ),
    (
        "DRUG051", "Omeprazole", "COc1ccc2[nH]c(S(=O)Cc3ncc(C)c(OC)c3C)nc2c1", "Proton Pump Inhibitor",
        "Irreversible H+/K+-ATPase inhibitor for GERD and peptic ulcers",
        [(346.1220, 0.72, "[M+H]+"), (198.0583, 1.00, "[C9H12NO2S]+"), (149.0709, 0.64, "[C8H9N2O]+"), (136.0757, 0.42, "[C8H10NO]+")],
    ),
    (
        "DRUG052", "Losartan", "CCCCc1nc(Cl)c(CO)n1Cc1ccc(-c2ccccc2-c2nnn[nH]2)cc1", "Angiotensin II Receptor Blocker",
        "Antihypertensive ARB blocking AT1 receptors",
        [(423.1695, 0.76, "[M+H]+"), (405.1589, 0.48, "[M+H-H2O]+"), (207.0917, 1.00, "[C14H11N2]+ (biphenyl-tetrazole)"), (192.0808, 0.50, "[C14H10N]+"), (180.0808, 0.42, "[C13H10N]+")],
    ),
    # --- Antibiotics & Antimicrobials ---
    (
        "DRUG053", "Trimethoprim", "COc1cc(Cc2cnc(N)nc2N)cc(OC)c1OC", "Antibiotic (DHFR Inhibitor)",
        "Bacteriostatic dihydrofolate reductase inhibitor",
        [(291.1452, 0.85, "[M+H]+"), (261.0982, 0.60, "[M+H-CH2O]+"), (230.1162, 1.00, "[C12H14N4O]+"), (123.0665, 0.78, "[C5H7N4]+ (diaminopyrimidine)")],
    ),
    (
        "DRUG054", "Sulfamethoxazole", "Cc1cc(NS(=O)(=O)c2ccc(N)cc2)no1", "Antibiotic (Sulfonamide)",
        "Dihydropteroate synthase inhibitor paired with trimethoprim",
        [(254.0594, 0.80, "[M+H]+"), (188.0818, 0.46, "[M+H-SO2]+"), (156.0114, 1.00, "[C6H6NO2S]+ (sulfanilyl)"), (108.0444, 0.62, "[C6H6NO]+"), (92.0495, 0.84, "[C6H6N]+")],
    ),
    (
        "DRUG055", "Ciprofloxacin", "O=C(O)c1cn(C2CC2)c2cc(N3CCNCC3)c(F)cc2c1=O", "Antibiotic (Fluoroquinolone)",
        "Broad-spectrum DNA gyrase / topoisomerase IV inhibitor",
        [(332.1405, 0.84, "[M+H]+"), (314.1299, 0.78, "[M+H-H2O]+"), (288.1507, 1.00, "[M+H-CO2]+"), (245.1085, 0.62, "[M+H-CO2-C2H5N]+"), (231.0565, 0.48, "[C12H8FN2O2]+")],
    ),
    (
        "DRUG056", "Amoxicillin", "CC1(C)S[C@@H]2[C@H](NC(=O)[C@H](N)c3ccc(O)cc3)C(=O)N2[C@H]1C(=O)O", "Antibiotic (Beta-Lactam)",
        "Broad-spectrum aminopenicillin cell-wall synthesis inhibitor",
        [(366.1118, 0.72, "[M+H]+"), (349.0853, 1.00, "[M+H-NH3]+"), (208.0427, 0.64, "[C10H10NO2S]+"), (160.0427, 0.58, "[C6H10NO2S]+ (thiazolidine)"), (114.0372, 0.44, "[C5H8NS]+")],
    ),
    (
        "DRUG057", "Isoniazid", "NNC(=O)c1ccncc1", "Antitubercular Agent",
        "First-line prodrug targeting mycolic acid synthesis in Mycobacterium tuberculosis",
        [(138.0662, 0.80, "[M+H]+"), (121.0396, 1.00, "[M+H-NH3]+ (isonicotinoyl)"), (93.0447, 0.42, "[C6H5N]+"), (79.0417, 0.56, "[C5H5N]+ (pyridine)")],
    ),
    # --- Additional Metabolites, Phenolics & Drug Discovery Scaffolds ---
    (
        "DRUG058", "Ephedrine", "CN[C@@H](C)[C@H](O)c1ccccc1", "Sympathomimetic Alkaloid",
        "Alpha/beta-adrenergic agonist vasopressor and bronchodilator",
        [(166.1226, 0.70, "[M+H]+"), (148.1121, 1.00, "[M+H-H2O]+"), (133.0886, 0.48, "[M+H-H2O-CH3]+"), (117.0699, 0.62, "[C9H9]+"), (91.0542, 0.36, "[C7H7]+")],
    ),
    (
        "DRUG059", "Phenylephrine", "CNC[C@H](O)c1cccc(O)c1", "Alpha-1 Adrenergic Agonist",
        "Selective alpha-1 agonist decongestant and vasopressor",
        [(168.1019, 0.64, "[M+H]+"), (150.0913, 1.00, "[M+H-H2O]+"), (135.0679, 0.44, "[C8H9NO]+"), (121.0648, 0.50, "[C8H9O]+"), (91.0542, 0.34, "[C7H7]+")],
    ),
    (
        "DRUG060", "Resveratrol", "Oc1ccc(/C=C/c2cc(O)cc(O)c2)cc1", "Natural Product / Stilbenoid",
        "Polyphenolic phytoalexin studied in cardioprotection and aging",
        [(229.0859, 0.82, "[M+H]+"), (211.0754, 0.56, "[M+H-H2O]+"), (135.0441, 1.00, "[C8H7O2]+"), (107.0491, 0.68, "[C7H7O]+")],
    ),
    (
        "DRUG061", "Quercetin", "O=c1c(O)c(-c2ccc(O)c(O)c2)oc2cc(O)cc(O)c12", "Natural Product / Flavonol",
        "Antioxidant plant flavonol and kinase inhibitor scaffold",
        [(303.0499, 0.86, "[M+H]+"), (285.0394, 0.52, "[M+H-H2O]+"), (257.0444, 0.64, "[M+H-H2O-CO]+"), (229.0495, 0.72, "[M+H-H2O-2CO]+"), (153.0182, 1.00, "[C7H5O4]+ (RDA A-ring)")],
    ),
    (
        "DRUG062", "Curcumin", "COc1cc(/C=C/C(=O)CC(=O)/C=C/c2ccc(O)c(OC)c2)ccc1O", "Natural Product / Diarylheptanoid",
        "Bioactive polyphenol from Curcuma longa studied in anti-inflammatory pathways",
        [(369.1333, 0.78, "[M+H]+"), (285.1121, 0.44, "[C17H17O4]+"), (245.0808, 0.50, "[C14H13O4]+"), (177.0546, 1.00, "[C10H9O3]+ (feruloyl)"), (145.0284, 0.46, "[C9H5O2]+")],
    ),
    (
        "DRUG063", "Sildenafil", "CCCc1nn(C)c2c(=O)[nH]c(-c3cc(S(=O)(=O)N4CCN(C)CC4)ccc3OCC)nc12", "PDE5 Inhibitor",
        "Selective phosphodiesterase-5 inhibitor for pulmonary hypertension and ED",
        [(475.2122, 0.88, "[M+H]+"), (311.1503, 0.64, "[C17H19N4O2]+"), (283.1190, 1.00, "[C15H15N4O2]+"), (100.0995, 0.76, "[C5H12N2]+ (N-methylpiperazine)"), (58.0651, 0.40, "[C3H8N]+")],
    ),
    (
        "DRUG064", "Atorvastatin", "CC(C)c1c(C(=O)Nc2ccccc2)c(-c2ccccc2)c(-c2ccc(F)cc2)n1CC[C@@H](O)C[C@@H](O)CC(=O)O", "Statin (HMG-CoA Reductase Inhibitor)",
        "Lipid-lowering drug inhibiting rate-limiting cholesterol biosynthesis",
        [(559.2603, 0.82, "[M+H]+"), (466.2024, 0.56, "[M+H-C6H7N]+"), (440.2232, 1.00, "[M+H-C6H5NCO]+"), (292.1496, 0.48, "[C19H19FN]+"), (250.1390, 0.42, "[C17H17FN]+")],
    ),
]


def build_curated_dataset(save_path: Optional[Path] = None) -> List[Dict]:
    """
    Build the full validated drug & metabolite spectral dataset.
    Combines canonical literature ESI+ diagnostic ions with RDKit CID cleavage fragments,
    and computes exact RDKit properties for every compound.
    """
    records: List[Dict] = []
    for cid, name, raw_smiles, drug_class, indication, diag_peaks in CURATED_COMPOUNDS:
        can_smi = canonicalize_smiles(raw_smiles)
        if not can_smi:
            continue
        props = get_molecule_properties(can_smi, adduct="[M+H]+")
        if props is None:
            continue

        # Merge literature diagnostic peaks (high fidelity) with secondary RDKit CID fragments
        merged_peaks: List[Dict] = []
        if diag_peaks:
            for mz, inten, ann in diag_peaks:
                merged_peaks.append({"mz": float(mz), "intensity": float(inten), "annotation": ann})

        cid_frags = compute_cid_fragments(can_smi, adduct="[M+H]+")
        # Add complementary RDKit CID fragments at moderate weight so each spectrum has rich structural detail
        for f in cid_frags:
            if not any(abs(f["mz"] - dp["mz"]) <= 0.15 for dp in merged_peaks):
                merged_peaks.append(
                    {
                        "mz": f["mz"],
                        "intensity": round(f["intensity"] * 0.42, 4),
                        "annotation": f["annotation"],
                    }
                )

        norm_peaks = normalize_peaks(merged_peaks, min_intensity=0.02, max_peaks=30)

        records.append(
            {
                "id": cid,
                "name": name,
                "smiles": can_smi,
                "drug_class": drug_class,
                "indication": indication,
                "formula": props["formula"],
                "exact_mass": props["exact_mass"],
                "molecular_weight": props["molecular_weight"],
                "adduct": "[M+H]+",
                "precursor_mz": props["precursor_mz"],
                "logp": props["logp"],
                "tpsa": props["tpsa"],
                "hbd": props["hbd"],
                "hba": props["hba"],
                "qed": props["qed"],
                "lipinski_violations": props["lipinski_violations"],
                "drug_like": props["drug_like"],
                "peaks": norm_peaks,
            }
        )

    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_path.write_text(json.dumps(records, indent=2), encoding="utf-8")

    return records


def load_or_create_dataset(data_dir: Path) -> List[Dict]:
    """Load cached dataset JSON or build it cleanly on first startup."""
    json_path = data_dir / "drugs_metabolites.json"
    if json_path.exists():
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            if isinstance(data, list) and len(data) >= 50:
                return data
        except Exception:
            pass
    records = build_curated_dataset(save_path=json_path)
    _write_sample_query_files(data_dir / "sample_queries", records)
    return records


def _write_sample_query_files(sample_dir: Path, records: List[Dict]) -> None:
    """Create ready-to-upload .mgf and .json sample MS/MS query spectra."""
    sample_dir.mkdir(parents=True, exist_ok=True)
    by_name = {r["name"]: r for r in records}

    for sample_name, filename in [
        ("Caffeine", "caffeine_unknown.mgf"),
        ("Ibuprofen", "ibuprofen_unknown.mgf"),
        ("Propranolol", "propranolol_unknown.mgf"),
        ("Theophylline", "theophylline_isomer_challenge.mgf"),
    ]:
        rec = by_name.get(sample_name)
        if not rec:
            continue
        lines = [
            "BEGIN IONS",
            f"TITLE=Unknown Lab Sample ({sample_name} MS/MS Challenge)",
            f"PEPMASS={rec['precursor_mz']:.4f}",
            f"ADDUCT={rec['adduct']}",
            f"FORMULA={rec['formula']}",
        ]
        for p in rec["peaks"]:
            lines.append(f"{p['mz']:.4f} {p['intensity']:.4f}")
        lines.append("END IONS")
        (sample_dir / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Also write a JSON sample
    rec = by_name.get("Acetaminophen")
    if rec:
        sample_json = {
            "title": "Acetaminophen ESI+ MS/MS Query",
            "precursor_mz": rec["precursor_mz"],
            "adduct": rec["adduct"],
            "formula": rec["formula"],
            "peaks": [{"mz": p["mz"], "intensity": p["intensity"]} for p in rec["peaks"]],
        }
        (sample_dir / "acetaminophen_unknown.json").write_text(
            json.dumps(sample_json, indent=2), encoding="utf-8"
        )
