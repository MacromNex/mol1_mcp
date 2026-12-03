# Step 5: Scripts Extraction Report

## Extraction Information
- **Extraction Date**: 2026-12-01
- **Total Scripts**: 5
- **Fully Independent of `repo/`**: 0/5 — all five call the `mol` CLI
  (installed editable from `repo/Mol-1` into `./env`), which is the correct
  minimal-dependency design here: the alternative (importing Mol-1 Python
  internals in-process) would pull in torch, the model, and a 2.4 GB
  checkpoint into the wrapper itself. Shelling out to the installed console
  script is already the simplification.
- **Inlined Functions**: 0 — no repo function was simple enough to inline;
  `run_mol()` and `load_jobs()` in `scripts/lib/mol_cli.py` are new, not
  extracted from the repo.
- **Config Files Created**: 1 (`configs/default_config.json`, shared)

## Scripts Overview

| Script | Description | Independent of `repo/` | Config |
|--------|-------------|--------------------------|--------|
| `use_case_1_predict_complex.py` | Protein+ligand complex prediction | ❌ No (needs `mol` CLI + checkpoint) | `configs/default_config.json` (shared) |
| `use_case_2_predict_nanobody_antigen_template.py` | Template-guided prediction, inline JSON templates | ❌ No (needs `mol` CLI + checkpoint) | `configs/default_config.json` (shared) |
| `use_case_3_prep_msa_and_templates.py` | MSA + template preparation | ❌ No (needs `mol` CLI) | `configs/default_config.json` (shared) |
| `use_case_4_msa_search_fasta.py` | Protein MSA search from FASTA | ❌ No (needs `mol` CLI) | `configs/default_config.json` (shared) |
| `use_case_5_structure_to_json.py` | Convert PDB/CIF to Mol-1 input JSON | ❌ No (needs `mol` CLI) | `configs/default_config.json` (shared) |

All five are unchanged in *what* they run (`mol pred`/`mol prep`/`mol
msa`/`mol json`, same arguments as `examples/use_case_*.py`); the extraction
work was structural: a shared helper module, a `run_<name>()` function per
script returning a dict, and a config file.

---

## Script Details

### use_case_1_predict_complex.py
- **Path**: `scripts/use_case_1_predict_complex.py`
- **Source**: `examples/use_case_1_predict_complex.py`
- **Main Function**: `run_predict_complex(input_file, out_dir, use_template, seeds)`
- **Dependencies**: `argparse`, `pathlib`, `scripts/lib/mol_cli.py` (stdlib
  `subprocess`/`os`/`json` underneath). No third-party imports.
- **Repo Dependency**: `mol` CLI (subprocess only, not imported in-process)
- **Tested**: ✅ Job-name/output-path logic verified with a mocked
  `run_mol()` against both bundled input JSONs; the underlying `mol pred`
  invocation is unchanged from the already end-to-end-verified
  `examples/use_case_1_predict_complex.py` (see `reports/step3_use_cases.md`
  UC-001). A full live re-run was not repeated here — at GPU default
  settings (`cycle=20, step=200, sample=5`) it is far more expensive than
  the reduced smoke-test settings (`-c 2 -p 10 -e 1`, 35.5s) used for the
  original verification, and nothing in the actual `mol pred` invocation
  changed.
- **Outputs**: `predictions_dirs` — one `<out_dir>/<job name>/seed_<seed>/predictions/` per job in the input JSON, read from each job's `name` field (not guessed from the filename).

### use_case_2_predict_nanobody_antigen_template.py
- **Path**: `scripts/use_case_2_predict_nanobody_antigen_template.py`
- **Source**: `examples/use_case_2_predict_nanobody_antigen_template.py`
- **Main Function**: `run_predict_template(input_file, out_dir)`
- **Dependencies**: same as above.
- **Tested**: ✅ Same mocked verification; output paths matched
  `output/use_case_2/{nanobody,nanobody_antigen}/seed_101/predictions`,
  consistent with UC-002's verified run.

### use_case_3_prep_msa_and_templates.py
- **Path**: `scripts/use_case_3_prep_msa_and_templates.py`
- **Source**: `examples/use_case_3_prep_msa_and_templates.py`
- **Main Function**: `run_prep_msa_and_templates(input_file, out_dir)`
- **Tested**: ✅ Same mocked verification; `updated_input_json` resolved to
  `examples/data/example_without_msa-final-updated.json`, matching UC-003's
  documented output location (next to the input file, not under `out_dir`).

### use_case_4_msa_search_fasta.py
- **Path**: `scripts/use_case_4_msa_search_fasta.py`
- **Source**: `examples/use_case_4_msa_search_fasta.py`
- **Main Function**: `run_msa_search_fasta(input_file, out_dir)`
- **Tested**: ✅ Ran live end-to-end: `mol msa` searched the ColabFold
  service for both FASTA records and wrote `msa_index.json` under the
  output dir in ~7s.

### use_case_5_structure_to_json.py
- **Path**: `scripts/use_case_5_structure_to_json.py`
- **Source**: `examples/use_case_5_structure_to_json.py`
- **Main Function**: `run_structure_to_json(input_file, out_dir)`
- **Tested**: ✅ Ran live end-to-end twice: once with `MOL_ROOT_DIR`
  exported, once with it unset (to verify `lib/mol_cli.run_mol()`'s fallback
  to `configs/default_config.json`'s `mol_root_dir`, a behavior the original
  `examples/` script did not have — it required the caller to export
  `MOL_ROOT_DIR`). Both produced `7pzb.json` correctly.

---

## Shared Library

**Path**: `scripts/lib/`

| Module | Functions | Description |
|--------|-----------|--------------|
| `mol_cli.py` | `run_mol`, `load_jobs` | Runs the `mol` CLI as a subprocess with `MOL_ROOT_DIR` defaulted; loads a job-list input JSON so scripts can report real output paths instead of guessing from the input filename. |

## Verification Summary

- `mol json` (UC-5) and `mol msa` (UC-4): ran live, offline+local and
  network respectively, through the new `run_mol()` plumbing, including
  the `MOL_ROOT_DIR` default-fallback path.
- `mol pred` (UC-1, UC-2) and `mol prep` (UC-3): command construction and
  output-path derivation verified with a mocked `run_mol()`; the live `mol`
  invocation itself is unchanged from the already-verified
  `examples/use_case_*.py` runs documented in `reports/step3_use_cases.md`.
  A full live re-run at default (non-reduced) GPU settings was intentionally
  not repeated, per the decompose-before-long-runs principle — it would
  only re-validate an unchanged subprocess call at a cost of several
  minutes per job.
