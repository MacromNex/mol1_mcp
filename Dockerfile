FROM condaforge/miniforge3:24.11.3-2

# build-essential: gcc/g++ for the fused LayerNorm CUDA extension, JIT-compiled
# on first GPU use (torch.utils.cpp_extension.load). git: clone Mol-1 below.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential git ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Mol-1's CUDA extension is JIT-compiled at first use with nvcc, not shipped
# as a wheel. cuda-nvcc/-cudart-dev/-cccl/-driver-dev give the compiler and
# headers (cuda_runtime.h, cooperative_groups.h, cuda.h) at the CUDA 13
# version matching the `cuda` extra's torch build. hmmer/kalign3 are the
# template-search preprocessing binaries (kalign3 pinned: later Kalign
# releases align hits differently).
RUN mamba create -y -p /app/env python=3.12 \
    && mamba install -y -p /app/env -c conda-forge \
        cuda-nvcc=13.0 cuda-cudart-dev=13.0 cuda-cccl=13.0 cuda-driver-dev=13.0 \
    && mamba install -y -p /app/env -c conda-forge -c bioconda --override-channels \
        hmmer kalign3=3.3.5 \
    && mamba clean -afy

# The upstream fast LayerNorm extension currently omits sm_75 (Tesla T4).
# Use the tested PyTorch implementation unless an operator overrides it.
ENV PATH=/app/env/bin:$PATH \
    CUDA_HOME=/app/env \
    LAYERNORM_TYPE=torch \
    MOL1_DEFAULT_CYCLE=2 \
    MOL1_DEFAULT_STEP=10 \
    MOL1_DEFAULT_SAMPLE=1 \
    MOL1_INFER_CHUNK_SIZE=64 \
    MOL1_MSA_CHUNK_SIZE=64 \
    MOL1_MSA_PAIR_TRANSITION_CHUNK_SIZE=64 \
    MOL1_TRUNK_PAIRMIXER_TRANSITION_CHUNK_SIZE=32 \
    MOL1_TRUNK_PAIRFORMER_TRANSITION_CHUNK_SIZE=32 \
    MOL1_CONFIDENCE_PAIR_TRANSITION_CHUNK_SIZE=32 \
    MOL1_SAMPLE_DIFFUSION_CHUNK_SIZE=1 \
    MOL1_DIFFUSION_CONDITIONING_ROW_CHUNK_SIZE=64 \
    PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
    MOL1_MAX_CONCURRENT_JOBS=1 \
    MOL1_ASYNC_TIMEOUT_SECONDS=3600

# Clone Mol-1 at the commit verified in the working local environment.
RUN for i in 1 2 3; do \
        git clone https://github.com/molence/Mol-1.git /app/repo/Mol-1 && break; \
        echo "clone attempt $i failed, retrying..." && sleep 5; \
    done \
    && git -C /app/repo/Mol-1 checkout e6e64866ee89640a91cef7ee777a85f1d8be03bb \
    && rm -rf /app/repo/Mol-1/.git

# cuda: CUDA 13 torch + cuequivariance operator wheels (matches the driver's
# CUDA 13 here; cuda12 extra for an older driver). fastmcp/loguru/ninja pinned
# to the versions verified against this molence install: fastmcp 4.x needs an
# `mcp<2` or its own pinned `mcp` pulled in automatically, never pip's default
# resolution with a stale fastmcp already present. ninja is required for the
# first-use JIT compile (RuntimeError: Ninja is required to load C++
# extensions, otherwise).
RUN /app/env/bin/pip install --no-cache-dir -e "/app/repo/Mol-1[cuda]" \
    && /app/env/bin/pip install --no-cache-dir \
        fastmcp==4.2.6 \
        loguru==0.8.0 \
        ninja==1.13.2

# Reference data + checkpoint, baked at the exact paths MOL_ROOT_DIR points
# the loaders at (configs/default_config.json -> <mcp_root>/data). Downloaded
# here, not copied, so the image builds from a clean checkout (data/ is gitignored).
ARG MOL_RELEASE=https://mol-1-release.oss-cn-shanghai.aliyuncs.com
RUN MOL_ROOT_DIR=/app/data bash /app/repo/Mol-1/scripts/database/download_mol_data.sh --inference_only \
    && mkdir -p /app/data/checkpoint \
    && for i in 1 2 3; do \
        curl -fL --retry 3 -C - -o /app/data/checkpoint/mol-1-base.pt \
            ${MOL_RELEASE}/checkpoint/mol-1-base.pt && break; sleep 10; \
    done \
    && echo "d5b83a86884aa6870565b1a249e8f13c232dfc6dfa311089ab0c7868212b6bd6  /app/data/checkpoint/mol-1-base.pt" | sha256sum -c - \
    && chmod -R a+rX /app/data

COPY --chmod=a+rX src/ /app/src/
COPY --chmod=a+rX scripts/ /app/scripts/
COPY --chmod=a+rX configs/ /app/configs/
COPY --chmod=a+rX examples/ /app/examples/

# Non-root --user support. jobs/output/tmp are written by the server and the
# use-case scripts; data/ needs its own write bit because mol pred
# --use_template lazily creates data/mmcif/ to cache fetched PDBe templates.
RUN mkdir -p /app/jobs /app/output /app/tmp \
    && chmod a+rwx /app/jobs /app/output /app/tmp /app/data

ENV HOME=/tmp \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib \
    NUMBA_CACHE_DIR=/tmp/numba_cache \
    TORCHINDUCTOR_CACHE_DIR=/tmp/torch_cache \
    TORCH_EXTENSIONS_DIR=/tmp/torch_extensions \
    MOL_ROOT_DIR=/app/data \
    PYTHONNOUSERSITE=1 \
    CPATH=/app/env/lib/python3.12/site-packages/nvidia/cu13/include:/app/env/targets/x86_64-linux/include

ENTRYPOINT []
CMD ["/app/env/bin/python", "src/server.py"]
