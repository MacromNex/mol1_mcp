#!/usr/bin/env bash
# Reproducible local setup for mol1_mcp.
set -euo pipefail

cd "$(dirname "$0")"
MOL1_COMMIT="e6e64866ee89640a91cef7ee777a85f1d8be03bb"
CHECKPOINT_SHA256="d5b83a86884aa6870565b1a249e8f13c232dfc6dfa311089ab0c7868212b6bd6"

if command -v mamba >/dev/null 2>&1; then
  PKG=mamba
elif command -v conda >/dev/null 2>&1; then
  PKG=conda
else
  echo "ERROR: mamba or conda is required for the Python 3.12/CUDA toolchain." >&2
  echo "Install Miniforge, then rerun this script." >&2
  exit 1
fi

if [ ! -d repo/Mol-1/.git ]; then
  mkdir -p repo
  git clone https://github.com/molence/Mol-1.git repo/Mol-1
fi
git -C repo/Mol-1 fetch --depth 1 origin "$MOL1_COMMIT"
git -C repo/Mol-1 checkout "$MOL1_COMMIT"

if [ ! -x env/bin/python ]; then
  "$PKG" create -y -p ./env python=3.12
fi

"$PKG" install -y -p ./env -c conda-forge \
  cuda-nvcc=13.0 cuda-cudart-dev=13.0 cuda-cccl=13.0 cuda-driver-dev=13.0
"$PKG" install -y -p ./env -c conda-forge -c bioconda --override-channels \
  hmmer kalign3=3.3.5

./env/bin/pip install "torch>=2.11,<2.14"
./env/bin/pip install -e "./repo/Mol-1[cuda,dev]"
./env/bin/pip install fastmcp==4.2.6 loguru==0.8.0 ninja==1.13.2

export MOL_ROOT_DIR="$PWD/data"
mkdir -p "$MOL_ROOT_DIR/checkpoint"
bash repo/Mol-1/scripts/database/download_mol_data.sh --inference_only
curl -fL --retry 3 -C - \
  -o "$MOL_ROOT_DIR/checkpoint/mol-1-base.pt" \
  https://mol-1-release.oss-cn-shanghai.aliyuncs.com/checkpoint/mol-1-base.pt
echo "$CHECKPOINT_SHA256  $MOL_ROOT_DIR/checkpoint/mol-1-base.pt" | sha256sum -c -
./env/bin/python repo/Mol-1/scripts/check_mol_checkpoint.py \
  --checkpoint "$MOL_ROOT_DIR/checkpoint/mol-1-base.pt"

echo "Local environment is ready."
echo "Register it with, for example:"
echo "  claude mcp add mol1 --env MOL_ROOT_DIR=$MOL_ROOT_DIR -- $PWD/env/bin/python $PWD/src/server.py"
