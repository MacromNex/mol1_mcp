# Mol-1 MCP

Tooling around [Mol-1](repo/Mol-1), an all-atom biomolecular structure
prediction model (Molence Bio) covering proteins, DNA, RNA, ligands, ions
and chemical modifications, with template-guided prediction and MSA/template
preparation utilities.

## Quick Start

### Prerequisites
- Mamba (used below; conda works identically)
- Python 3.12 (repo supports 3.12–3.13; 3.12 was used here)
- An NVIDIA GPU with a CUDA 13 driver (tested on 2x A100-PCIE-40GB, driver
  580.173.02, CUDA 13.0). For an older CUDA 12 driver, install the `cuda12`
  extra instead of `cuda`.
- A CUDA 13 toolkit (`version.json` reports 13.x). `quick_setup.sh` prefers
  `/usr/local/cuda-13.0` when both CUDA 12 and 13 are installed, sets
  `CONDA_OVERRIDE_CUDA=13.0`, and fails fast with an explicit message if no
  CUDA 13 toolkit is available.

### Installation

The following commands were run, in order, from the `mol1_mcp/` directory:

```bash
# Step 0: Clone the pinned upstream source (required; repo/ is gitignored)
mkdir -p repo
git clone https://github.com/molence/Mol-1.git repo/Mol-1
git -C repo/Mol-1 checkout e6e64866ee89640a91cef7ee777a85f1d8be03bb

# Step 1: Create the conda environment
mamba create -p ./env python=3.12 -y

# Step 2: Activate the environment
mamba activate ./env

# Step 3: Install Mol-1 (editable) with the CUDA 13 extra, plus pytest/flake8
# Preinstall the version range used by the `cuda` extra to avoid an unnecessary
# torch 2.15 download followed by resolver backtracking.
./env/bin/pip install "torch>=2.11,<2.14"
pip install -e "./repo/Mol-1[cuda,dev]"

# Step 4: Force-reinstall fastmcp for a clean install (MCP server dependency)
./env/bin/pip install --force-reinstall --no-cache-dir fastmcp==4.2.6
./env/bin/pip install loguru==0.8.0

# Step 5: ninja is required to JIT-compile the fused LayerNorm CUDA extension
# on first use (`mol doctor` does not trigger this; the first `mol pred` does).
# Without it, inference fails with "RuntimeError: Ninja is required to load
# C++ extensions".
./env/bin/pip install ninja==1.13.2

# Step 6: Preprocessing binaries for template search (mol pred --use_template,
# mol prep). Keep the kalign3 pin: later Kalign releases align differently.
mamba install -p ./env -c conda-forge -c bioconda --override-channels \
  hmmer kalign3=3.3.5 -y
```

This installed **torch 2.13.0+cu130** and **triton 3.7.1** (the `cuda` extra's
range is `torch>=2.11,<2.14`; it resolved to the newest compatible build
rather than the exact `2.12.0` pin in `requirements.txt`, which is fine —
`mol doctor` confirms both A100s are covered by this build).

### Reference data and checkpoint

```bash
export MOL_ROOT_DIR="$(pwd)/data"
mkdir -p "$MOL_ROOT_DIR"
bash repo/Mol-1/scripts/database/download_mol_data.sh --inference_only   # ~0.3 GB
mkdir -p "$MOL_ROOT_DIR/checkpoint"
curl -o "$MOL_ROOT_DIR/checkpoint/mol-1-base.pt" \
  https://mol-1-release.oss-cn-shanghai.aliyuncs.com/checkpoint/mol-1-base.pt  # ~2.4 GB
python repo/Mol-1/scripts/check_mol_checkpoint.py --checkpoint "$MOL_ROOT_DIR/checkpoint/mol-1-base.pt"
```

`--inference_only` (the default) fetches `common.tar.gz` and
`search_database.tar.gz`. The `--full` mode additionally fetches precomputed
MSAs/templates for fine-tuning (9.8 GB / 46 GB extracted) and was **not**
fetched here — this MCP is scoped to inference and MSA/template preparation,
not fine-tuning.

### Running the MCP server

```bash
mamba activate ./env
export MOL_ROOT_DIR="$(pwd)/data"
python src/server.py   # added in a later step
```

### Verify

```bash
export MOL_ROOT_DIR="$(pwd)/data"
mol doctor
```

`mol doctor` is read-only and loads no model; it reported both GPUs covered
by the installed build, all five preprocessing binaries on `PATH`, and the
checkpoint/common data present. See [reports/step3_environment.md](reports/step3_environment.md)
for the full report.

## Verified Use Cases

All five scripts below were run end-to-end against the live environment
(GPU inference, ColabFold MSA search over the network, and local
HMMER/Kalign template search all exercised).

| Script | Description | Example Command |
|--------|-------------|-----------------|
| `examples/use_case_1_predict_complex.py` | Protein+ligand homodimer complex prediction (`mol pred`), with a precomputed MSA and template | `python examples/use_case_1_predict_complex.py --use_template` |
| `examples/use_case_2_predict_nanobody_antigen_template.py` | Template-guided nanobody–antigen prediction using inline JSON templates (`mol pred --use_template true`) | `python examples/use_case_2_predict_nanobody_antigen_template.py` |
| `examples/use_case_3_prep_msa_and_templates.py` | MSA + template preparation for an input lacking both (`mol prep`) | `python examples/use_case_3_prep_msa_and_templates.py` |
| `examples/use_case_4_msa_search_fasta.py` | Protein MSA search from a FASTA file (`mol msa`) | `python examples/use_case_4_msa_search_fasta.py` |
| `examples/use_case_5_structure_to_json.py` | Convert a PDB structure to Mol-1 input JSON (`mol json`) | `python examples/use_case_5_structure_to_json.py` |

RNA MSA search (`--use_rna_msa true`) was **not** exercised: it needs three
additional sequence databases (Rfam, RNAcentral, an NCBI `nt` RNA subset)
that are tens of gigabytes and not part of the `--inference_only` download.

See [reports/step3_use_cases.md](reports/step3_use_cases.md) for full
input/output/parameter details per use case.

## Installed Packages

Key packages installed in `./env` (Python 3.12.16):
- torch==2.13.0+cu130
- triton==3.7.1
- cuequivariance==0.10.0 / cuequivariance-torch==0.10.0 / cuequivariance-ops-cu13==0.10.0
- biotite==1.7.1, biopython==1.88, rdkit==2026.9.3, gemmi==0.7.5
- pandas==3.1.2, numpy==2.5.5, scipy==1.18.1, scikit-learn==1.9.1
- pydantic==2.14.4, ml_collections==1.1.0
- fastmcp==4.2.6, loguru==0.8.0
- ninja==1.13.2 (JIT-compiles the fused LayerNorm CUDA extension)
- pytest==9.2.0, flake8==7.5.0 (dev extra)
- hmmer==3.4, kalign3==3.3.5 (conda packages, for template search)

`molence` (the `mol` CLI) is installed editable from `repo/Mol-1`.

## Directory Structure

```
./
├── README.md               # This file
├── env/                    # Main conda environment (Python 3.12.16)
├── src/                    # MCP server source code (added in a later step)
├── examples/
│   ├── use_case_*.py        # Standalone use case scripts
│   └── data/                # Demo input data (see examples/README.md)
├── reports/
│   ├── step3_environment.md
│   └── step3_use_cases.md
└── repo/Mol-1/               # Original repository
```

## Troubleshooting

### Known Issues
- **`RuntimeError: Ninja is required to load C++ extensions`** on the first
  `mol pred`/`mol doctor`-triggered model load: `pip install ninja` into
  `./env`. `mol doctor` itself does not import the model, so it does not
  surface this until the first real inference.
- **3 failing unit tests** in `repo/Mol-1/tests/test_dataset_vectorization.py`
  (`TestMolGroupType::test_all_nan`, `test_basic`,
  `TestCalcWeightsSortedEntityId::test_with_nan`): a pre-existing
  version-sensitivity issue where `np.char.add` raises on NaN-containing
  object arrays under the newer pandas/numpy actually resolved here
  (pandas 3.1.2 / numpy 2.5.5) versus the `requirements.txt` pins (pandas
  2.3.1 / numpy 2.4.4). It affects only training-data vectorization helpers,
  not inference (`mol pred`/`mol json`/`mol msa`/`mol prep`), so it was left
  unpatched. All 190 other tests pass (11 skipped, mostly network/training
  tests).
- `mol pred --use_template true` fetches missing template mmCIF structures
  from PDBe on first use (cached under `$MOL_ROOT_DIR/mmcif/`) — needs
  network access the first time a given PDB template is used.

## Notes

- `MOL_ROOT_DIR` must be exported (set here to `./data` under the MCP root)
  before running any `mol` subcommand; it defaults to the home directory
  otherwise.
- For Tesla T4/sm75, export `LAYERNORM_TYPE=torch`; the image sets this
  portable fallback by default, and the local registration command printed by
  `quick_setup.sh` includes it. Use the reduced memory settings in the
  top-level README for 16 GB GPUs.
- Protein MSA search (`mol msa`, `mol prep`, and `mol pred` with
  `--use_msa true`, the default) calls the public ColabFold MMseqs2 service
  and needs outbound network access.
- The fused LayerNorm CUDA extension JIT-compiles on the very first model
  load per environment (~2.5 minutes here); it is cached afterward under
  `~/.cache/torch_extensions/`.
