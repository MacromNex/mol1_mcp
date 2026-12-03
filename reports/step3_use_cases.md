# Step 3: Use Cases Report

## Scan Information
- **Scan Date**: 2026-12-01
- **Filter Applied**: biomolecular complex structure prediction with mol pred
  (protein, DNA, RNA, ligand, ion, modifications); template-guided
  prediction including nanobody-antigen with JSON templates; MSA and
  template preparation with mol msa/mol prep; convert PDB/CIF to Mol-1
  input JSON with mol json
- **Python Version**: 3.12.16
- **Environment Strategy**: single (`./env`)

All five use cases below map directly onto the `mol` CLI's five
subcommands (`mol pred`, `mol json`, `mol msa`, `mol prep`; `mol doctor` is
environment diagnostics, not a use case) and were run end-to-end against
the live GPU environment, not just inspected.

## Use Cases

### UC-001: Biomolecular complex structure prediction (protein + ligand)
- **Description**: Predicts an all-atom structure for a homodimer protein
  bound to two copies of a small-molecule ligand (PDB 9fm7), using a
  precomputed MSA and template so no network MSA search is needed.
- **Script Path**: `examples/use_case_1_predict_complex.py`
- **Complexity**: medium
- **Priority**: high
- **Environment**: `./env`
- **Source**: `repo/Mol-1/examples/examples_with_template/example_9fm7.json`,
  README.md "Quick-start"

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | JSON file | Job description: sequences, ligands, optional precomputed MSA/template paths | `--input`, `-i` |
| out_dir | dir | Output directory | `--out_dir`, `-o` |
| use_template | bool | Use the bundled template | `--use_template` |
| seeds | str | Comma-separated model seeds | `--seeds`, `-s` |

**Outputs:**
| Name | Type | Description |
|------|------|-------------|
| `<job>_sample_N.cif` | CIF | Predicted structure, ranked by `ranking_score` |
| `<job>_summary_confidence_sample_N.json` | JSON | Per-sample confidence (plddt, chain_plddt, etc.) |

**Example Usage:**
```bash
python examples/use_case_1_predict_complex.py --use_template
```
**Verified run**: `-c 2 -p 10 -e 1` (reduced cycles/steps/samples for a fast
smoke test) completed in 35.5s wall time (21.3s model forward) on one
A100-40GB, peak device memory 12,762 MiB, N_token 644. Output:
`output/uc1_smoke/9fm7/seed_101/predictions/{9fm7_sample_0.cif,
9fm7_summary_confidence_sample_0.json}`. Fetched 4 template structures from
PDBe on first use (cached under `$MOL_ROOT_DIR/mmcif/`).

**Example Data**: `examples/data/examples_with_template/example_9fm7.json`
(+ `examples/data/examples_with_template/9fm7/{pairing,non_pairing,hmmsearch}.a3m`)

---

### UC-002: Template-guided nanobody–antigen prediction (inline JSON templates)
- **Description**: Predicts a nanobody alone and a nanobody-antigen complex,
  each using a per-chain template supplied as inline JSON (mmCIF text +
  explicit query/template residue index pairs) rather than a searched
  `.a3m`/`.hhr` hit — no alignment step is run for these.
- **Script Path**: `examples/use_case_2_predict_nanobody_antigen_template.py`
- **Complexity**: medium
- **Priority**: high
- **Environment**: `./env`
- **Source**: `repo/Mol-1/examples/example_with_json_template/demo_ab.json`,
  `docs/infer_json_format.md` ("For `.json` examples")

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | JSON file | Two jobs: nanobody alone, nanobody+antigen, each with `templatesPath` pointing at inline JSON templates | `--input`, `-i` |
| out_dir | dir | Output directory | `--out_dir`, `-o` |

Internally runs with `--use_template true` (templates are only read when
this is set) and `--use_seeds_in_json true` (uses the JSON's `modelSeeds:
[101]`).

**Outputs:** same CIF + confidence-JSON structure as UC-001, one pair per
job (`nanobody`, `nanobody_antigen`).

**Example Usage:**
```bash
python examples/use_case_2_predict_nanobody_antigen_template.py
```
**Verified run**: `-c 2 -p 10 -e 1` completed both jobs in 31.4s total
(nanobody: 10.1s forward, N_token 122, 3,789 MiB peak; nanobody_antigen:
11.2s forward, N_token 406, 7,240 MiB peak). No precomputed MSA was
supplied, so `mol pred` searched the ColabFold MMseqs2 service for both
chains automatically (network access required).

**Example Data**: `examples/data/example_with_json_template/{demo_ab,a_seq,h_seq}.json`

---

### UC-003: MSA and template preparation for an input lacking them
- **Description**: Runs `mol prep`, which searches for whatever an input
  JSON lacks — here, protein MSAs (ColabFold) and HMMER/Kalign-based
  structural templates for three multi-chain jobs (one with a PTM
  modification + ligand, one with 2 ligand copies and a 3-count ligand, one
  6-chain antibody/G-protein complex).
- **Script Path**: `examples/use_case_3_prep_msa_and_templates.py`
- **Complexity**: medium
- **Priority**: high
- **Environment**: `./env`
- **Source**: `repo/Mol-1/examples/example_without_msa.json`,
  `docs/infer_json_format.md` ("Preparing MSAs and templates")

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | JSON file | Job(s) missing `pairedMsaPath`/`unpairedMsaPath`/`templatesPath` | `--input`, `-i` |
| out_dir | dir | Output directory for per-chain MSA/template files | `--out_dir`, `-o` |

**Outputs:**
| Name | Type | Description |
|------|------|-------------|
| `<out_dir>/<job>/msa/<entity>/<copy>/{pairing,non_pairing,hmmsearch}.a3m` | a3m | Per-chain MSA and template hits |
| `<input_stem>-update-msa.json`, `<input_stem>-final-updated.json` | JSON | Copies of the input with the new paths filled in, written **next to the input file**, not under `out_dir` |

**Example Usage:**
```bash
python examples/use_case_3_prep_msa_and_templates.py
```
**Verified run**: completed in ~79s for all three jobs' chains (6 distinct
sequences across the file); each chain's `hmmsearch` against the bundled
`pdb_seqres_20261001.fasta` took 1.5–26s. RNA MSA search
(`--use_rna_msa true`) was **not** exercised — it needs the Rfam/RNAcentral/
NCBI-nt-RNA databases (tens of gigabytes, not part of `--inference_only`).

**Example Data**: `examples/data/example_without_msa.json`

---

### UC-004: Protein MSA search from a FASTA file
- **Description**: Searches the ColabFold MMseqs2 service for every record
  in a FASTA file; with 2+ records, also computes a paired MSA treating
  them as one complex.
- **Script Path**: `examples/use_case_4_msa_search_fasta.py`
- **Complexity**: simple
- **Priority**: medium
- **Environment**: `./env`
- **Source**: `repo/Mol-1/examples/prot.fasta`, `docs/infer_json_format.md`

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | FASTA file | One or more protein sequences | `--input`, `-i` |
| out_dir | dir | Output directory | `--out_dir`, `-o` |

**Outputs:**
| Name | Type | Description |
|------|------|-------------|
| `<out_dir>/<record_id>/{non_pairing.a3m, pairing.a3m}` | a3m | MSA per record (`pairing.a3m` only when the file has multiple records) |
| `<out_dir>/msa_index.json` | JSON | Index of records → id, sequence, directory |

**Example Usage:**
```bash
python examples/use_case_4_msa_search_fasta.py
```
**Verified run**: completed in ~10s for the bundled 2-record FASTA; wrote
`output/use_case_4/{A_protein,B_protein}/` and `msa_index.json`.

**Example Data**: `examples/data/prot.fasta`

---

### UC-005: Convert a PDB/CIF structure to Mol-1 input JSON
- **Description**: Converts a deposited structure file into the job JSON
  schema `mol pred` consumes, so an existing PDB/CIF structure can become a
  prediction target without hand-writing sequences.
- **Script Path**: `examples/use_case_5_structure_to_json.py`
- **Complexity**: simple
- **Priority**: medium
- **Environment**: `./env`
- **Source**: `repo/Mol-1/examples/7pzb.pdb`, `docs/infer_json_format.md`

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | PDB/CIF file | Structure to convert | `--input`, `-i` |
| out_dir | dir | Output directory | `--out_dir`, `-o` |

**Outputs:**
| Name | Type | Description |
|------|------|-------------|
| `<out_dir>/<pdb_id>.json` | JSON | Generated Mol-1 input job JSON |

**Example Usage:**
```bash
python examples/use_case_5_structure_to_json.py
```
**Verified run**: completed in ~6s, fully offline (no network, no GPU, no
checkpoint needed) — the cheapest smoke test, run first. Output:
`output/use_case_5/7pzb.json` (2 protein chains extracted correctly).

**Example Data**: `examples/data/7pzb.pdb`

---

## Summary

| Metric | Count |
|--------|-------|
| Total Found | 5 |
| Scripts Created | 5 |
| High Priority | 3 |
| Medium Priority | 2 |
| Low Priority | 0 |
| Demo Data Copied | ✅ |
| End-to-end Verified | 5/5 |

## Demo Data Index

| Source | Destination | Description |
|--------|-------------|--------------|
| `repo/Mol-1/examples/examples_with_template/example_9fm7.json` | `examples/data/examples_with_template/example_9fm7.json` | Homodimer + ligand job; MSA/template paths rewritten to the copy below |
| `repo/Mol-1/examples/examples_with_template/9fm7/*.a3m` | `examples/data/examples_with_template/9fm7/*.a3m` | Precomputed pairing/non-pairing MSA and hmmsearch template hits for UC-001 |
| `repo/Mol-1/examples/example_with_json_template/demo_ab.json` | `examples/data/example_with_json_template/demo_ab.json` | Nanobody + nanobody-antigen jobs; `templatesPath` rewritten to the copies below |
| `repo/Mol-1/examples/example_with_json_template/{a_seq,h_seq}.json` | `examples/data/example_with_json_template/{a_seq,h_seq}.json` | Inline JSON templates (antigen chain A, nanobody chain H) for UC-002 |
| `repo/Mol-1/examples/example_without_msa.json` | `examples/data/example_without_msa.json` | 3 multi-chain jobs with no precomputed MSA/template, for UC-003 |
| `repo/Mol-1/examples/prot.fasta` | `examples/data/prot.fasta` | 2-record protein FASTA for UC-004 |
| `repo/Mol-1/examples/7pzb.pdb` | `examples/data/7pzb.pdb` | 2-chain protein structure for UC-005 |

Note: `example_9fm7.json` and `demo_ab.json` were copied with their
`pairedMsaPath`/`unpairedMsaPath`/`templatesPath` fields rewritten from
repo-root-relative paths (e.g. `./examples/examples_with_template/...`) to
this MCP's own `examples/data/...` layout, so the scripts work when run from
the `mol1_mcp/` root regardless of the original repo checkout.
