# Step 3: Environment Setup Report

## Python Version Detection
- **Repo-required Python version**: >=3.12,<3.14 (`pyproject.toml`); biotite 1.7
  (structure parser) requires 3.12+.
- **Strategy**: Single environment (repo's floor is already >= 3.10).

## Main MCP Environment
- **Location**: `./env`
- **Python version**: 3.12.16 (CPython, conda-forge build)
- **Package manager**: mamba (conda fallback available, not needed)

## Legacy Build Environment
- Not needed — single-environment strategy applies.

## Hardware Detected
- 2x NVIDIA A100-PCIE-40GB (compute capability 8.0 / sm_80), 40960 MiB each
- Driver 580.173.02, CUDA 13.0
- Disk: 253 GB free on `/` (86% used), 2.9 TB free on `/mnt/data` at setup time

Installed with the `cuda` extra (CUDA 13), not `cuda12`, matching the driver.

## Dependencies Installed

### Main Environment (`./env`)
Installed via `pip install -e "./repo/Mol-1[cuda,dev]"`, plus a forced
`fastmcp` reinstall, `loguru`, and `ninja` (required for the fused LayerNorm
CUDA extension's JIT compile — missing by default, surfaced as a
`RuntimeError: Ninja is required to load C++ extensions` on the first model
load):

- torch==2.13.0+cu130 (resolved within the `cuda` extra's `>=2.11,<2.14`
  range; newest compatible build, not the exact `2.12.0` `requirements.txt`
  pin)
- triton==3.7.1
- cuequivariance==0.10.0, cuequivariance-torch==0.10.0,
  cuequivariance-ops-cu13==0.10.0, cuequivariance-ops-torch-cu13==0.10.0
- numpy==2.5.5, scipy==1.18.1, pandas==3.1.2, networkx==3.7
- ml_collections==1.1.0, pydantic==2.14.4, optree==0.20.0, protobuf==7.36.2
- biotite==1.7.1 (pinned by pyproject), biopython==1.88, rdkit==2026.9.3,
  gemmi==0.7.5, modelcif==1.8, pdbeccdutils==2.0.1, scikit-learn==1.9.1
- requests==2.34.2
- pytest==9.2.0, flake8==7.5.0 (dev extra)
- fastmcp==4.2.6, loguru==0.8.0 (MCP server dependencies)
- ninja==1.13.2 (manually added; not part of any pyproject extra)
- molence==1.0.0 (editable install of `repo/Mol-1`; provides the `mol` CLI)

### Conda packages (`./env`, via mamba)
- hmmer==3.4
- kalign3==3.3.5 (pinned per docs/installation.md — later Kalign releases
  align template hits differently)

## Activation Commands
```bash
mamba activate ./env   # or: conda activate ./env
export MOL_ROOT_DIR="$(pwd)/data"   # required by every `mol` subcommand
```

## Reference Data and Checkpoint

Downloaded (inference-only scope; `--full` training data was *not* fetched):

```bash
bash repo/Mol-1/scripts/database/download_mol_data.sh --inference_only
```
→ `data/common/` (components.cif + metadata, ~82 MB) and
`data/search_database/pdb_seqres_20261001.fasta` (~176 MB).

```bash
curl -o data/checkpoint/mol-1-base.pt \
  https://mol-1-release.oss-cn-shanghai.aliyuncs.com/checkpoint/mol-1-base.pt
```
→ 2,393,615,173 bytes. Verified with
`python repo/Mol-1/scripts/check_mol_checkpoint.py --checkpoint data/checkpoint/mol-1-base.pt`
→ `Strict checkpoint load succeeded: 4048 state entries`.

## Verification Status
- [x] Main environment (`./env`) functional
- [x] Core imports working (torch, mol, rdkit, biotite, etc.)
- [x] `mol doctor` reports a clean environment: both GPUs covered by the
      installed build, all 5 preprocessing binaries (`hmmsearch`,
      `hmmbuild`, `nhmmer`, `hmmalign`, `kalign`) on `PATH`, checkpoint and
      common data present
- [x] Unit test suite run: `pytest tests/ -q -m "not network"` →
      **190 passed, 11 skipped, 3 failed**, 30.5s
- [x] All 5 use-case scripts run end-to-end on GPU (see
      `reports/step3_use_cases.md`)
- [ ] Legacy environment — not applicable (single-env strategy)

### Test failures (documented, not fixed)
`tests/test_dataset_vectorization.py`:
- `TestMolGroupType::test_all_nan`
- `TestMolGroupType::test_basic`
- `TestCalcWeightsSortedEntityId::test_with_nan`

Cause: `np.char.add` raises `TypeError: unsupported operand type(s) for +:
'float' and 'str'` on NaN-containing object arrays with the installed
numpy 2.5.5 / pandas 3.1.2, versus the `requirements.txt`-pinned numpy
2.4.4 / pandas 2.3.1 these tests were presumably written against. These
functions vectorize training-dataset preprocessing only; `mol pred`,
`mol json`, `mol msa`, and `mol prep` (the use cases in scope) do not call
them, so this was left unpatched rather than touching repo code outside
this MCP's scope.

## Notes
- `mol doctor` loads no model and compiles nothing; it is safe to run
  before downloading the checkpoint/reference data.
- The fused LayerNorm CUDA extension JIT-compiles on the *first* real model
  load in a fresh environment (~2.5 minutes here, with `ninja` installed);
  it is cached per environment afterward under
  `~/.cache/torch_extensions/mol/`.
- `opt_core` (FlashPairformer TMK3, an optional kernel) is not installed;
  `mol doctor` reports it as unavailable, which is expected — it is only
  needed for `triangle_multiplicative=flashpairformer` and is not required
  for the default `auto` kernel resolution (which picks cuequivariance here).
