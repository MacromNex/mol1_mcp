#!/usr/bin/env bash
# Reproducible local setup for mol1_mcp.
set -euo pipefail

cuda_toolkit_version() {
  local home="$1"
  local version_file="$home/version.json"
  [ -f "$version_file" ] || return 1
  sed -n '/"cuda"[[:space:]]*:/,/}/ s/.*"version"[[:space:]]*:[[:space:]]*"\([0-9][0-9.]*\)".*/\1/p' \
    "$version_file" | head -n 1
}

driver_cuda_version() {
  command -v nvidia-smi >/dev/null 2>&1 || return 1
  nvidia-smi 2>/dev/null \
    | sed -n 's/.*CUDA Version:[[:space:]]*\([0-9][0-9.]*\).*/\1/p' \
    | head -n 1
}

select_cuda_toolkit() {
  local driver_version search_root candidate version
  driver_version="$(driver_cuda_version || true)"
  if [ -z "$driver_version" ]; then
    echo "ERROR: nvidia-smi is unavailable; this setup requires a CUDA 13 driver." >&2
    return 1
  fi
  if ! awk -v version="$driver_version" \
    'BEGIN { split(version, parts, "."); exit !(parts[1] >= 13) }'; then
    echo "ERROR: NVIDIA driver reports CUDA $driver_version; this setup requires CUDA 13." >&2
    return 1
  fi

  search_root="${QUICK_SETUP_CUDA_ROOT:-/usr/local}"
  for candidate in "${CUDA_HOME:-}" "$search_root/cuda-13.0" "$search_root/cuda"; do
    [ -n "$candidate" ] || continue
    [ -d "$candidate" ] || continue
    version="$(cuda_toolkit_version "$candidate" || true)"
    case "$version" in
      13.*)
        export CUDA_HOME="$candidate"
        export CONDA_OVERRIDE_CUDA="13.0"
        echo "Using CUDA toolkit $version at $CUDA_HOME"
        return 0
        ;;
    esac
  done

  echo "ERROR: CUDA 13 driver detected, but no CUDA 13 toolkit was found under $search_root." >&2
  echo "Install CUDA 13 or set CUDA_HOME to a CUDA 13 toolkit." >&2
  return 1
}

if [ "${QUICK_SETUP_SOURCE_ONLY:-0}" = "1" ]; then
  return 0 2>/dev/null || exit 0
fi

cd "$(dirname "$0")"
MOL1_COMMIT="e6e64866ee89640a91cef7ee777a85f1d8be03bb"
CHECKPOINT_SHA256="d5b83a86884aa6870565b1a249e8f13c232dfc6dfa311089ab0c7868212b6bd6"

select_cuda_toolkit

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
echo "  claude mcp add mol1 --env MOL_ROOT_DIR=$MOL_ROOT_DIR --env CUDA_HOME=$CUDA_HOME --env LAYERNORM_TYPE=torch -- $PWD/env/bin/python $PWD/src/server.py"
