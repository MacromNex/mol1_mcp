# Mol-1 MCP

**All-atom biomolecular complex structure prediction via Docker**

An MCP (Model Context Protocol) server wrapping [Mol-1](https://github.com/molence/Mol-1) (Molence Bio), an all-atom structure prediction model for proteins, DNA, RNA, ligands, ions and chemical modifications. The `mol-1-base` checkpoint and reference data are baked into the image:
- Complex structure prediction with `mol pred` (protein, DNA, RNA, ligand, ion, modifications)
- Template-guided prediction with inline JSON templates (e.g. nanobody–antigen)
- MSA and structural template preparation (`mol prep`, `mol msa`)
- PDB/CIF to Mol-1 input JSON conversion (`mol json`)
- Background job versions of every use case, plus job tracking

## Quick Start with Docker

### Approach 2: Build Docker Image Locally (recommended)
```bash
git clone https://github.com/MacromNex/mol1_mcp.git
cd mol1_mcp
docker build -t mol1_mcp:latest .
claude mcp add mol1 -- docker run -i --rm --user `id -u`:`id -g` --gpus '"device=0"' --ipc=host -e MOL1_ALLOWED_ROOTS=/app:`pwd` -v `pwd`:`pwd` mol1_mcp:latest
```

### Approach 1: Pull the Private Pre-built Image

The GHCR package may be private. Authenticate first and never put a token in
this repository:

```bash
echo "$GHCR_TOKEN" | docker login ghcr.io -u <github-user> --password-stdin
docker pull ghcr.io/macromnex/mol1_mcp:latest
claude mcp add mol1 -- docker run -i --rm --user `id -u`:`id -g` --gpus '"device=0"' --ipc=host -e MOL1_ALLOWED_ROOTS=/app:`pwd` -v `pwd`:`pwd` ghcr.io/macromnex/mol1_mcp:latest
```

**Note:** Run from your project directory; `` `pwd` `` is mounted so the server can read your inputs and write outputs.
Use absolute paths under that directory for input and output files.
The image (~18 GB) includes the `mol-1-base` checkpoint (2.4 GB), the CCD reference data and the PDB seqres template database (`MOL_ROOT_DIR=/app/data`). Protein MSA search calls the public ColabFold MMseqs2 service, so the container needs outbound network access for predictions with MSAs and for MSA preparation.

**Requirements:**
- Docker with GPU support (`nvidia-docker` or Docker with NVIDIA runtime); the model build targets CUDA 13
- Claude Code installed

**About the Docker Flags:**
- `-i` — Interactive mode for Claude Code
- `--rm` — Automatically remove container after exit
- `` --user `id -u`:`id -g` `` — Runs the container as your current user, so output files are owned by you (not root)
- `--gpus '"device=0"'` — Grants access to the selected GPU
- `--ipc=host` — Uses host IPC namespace for better performance
- `-v` — Mounts your project directory so the container can access your data
- `MOL1_ALLOWED_ROOTS=/app:<project>` — Allows validated input/output paths under the mounted project

---

## Verify Installation

After adding the MCP server, you can verify it's working:

```bash
# List registered MCP servers
claude mcp list

# You should see 'mol1' in the output
```

In Claude Code, you can now use all 15 Mol-1 tools:
- `predict_complex_structure` — Predict an all-atom structure for a biomolecular complex
- `predict_with_json_template` — Predict a complex using inline JSON templates instead of searched hits
- `prepare_msa_and_templates` — Fill in whatever MSAs and structural templates an input JSON lacks
- `search_msa_for_fasta` — Search protein MSAs for every record in a FASTA file
- `structure_to_json` — Convert a deposited PDB/CIF structure into a Mol-1 input job JSON
- `submit_complex_structure_prediction` — Submit an all-atom complex structure prediction as a background job
- `submit_json_template_prediction` — Submit a template-guided prediction (inline JSON templates) as a job
- `submit_msa_and_template_preparation` — Submit MSA + template preparation as a background job
- `submit_msa_search_for_fasta` — Submit a FASTA MSA search as a background job
- `submit_structure_to_json` — Submit a PDB/CIF to Mol-1 job JSON conversion as a background job
- `get_job_status` — Get the status of a submitted job
- `get_job_result` — Get the result of a finished job
- `get_job_log` — Get the tail of a job's log
- `cancel_job` — Request cancellation of a running job
- `list_jobs` — List submitted jobs, most recent first

---

## Next Steps

- **Detailed documentation**: See [detail.md](detail.md) for comprehensive guides on:
  - Local setup with conda (alternative to Docker)
  - Reference data and checkpoint download
  - Verified use cases and directory structure
  - Known installation issues

---

## Usage Examples

Once registered, you can use the Mol-1 tools directly in Claude Code. Here are some common workflows:

### Example 1: Protein–DNA Complex Prediction

```
I have a protein–DNA complex described in /path/to/complex.json. Use submit_complex_structure_prediction with out_dir /path/to/results/mol1/, track the job until it completes, and report the pLDDT, pTM and ipTM from the confidence JSON.
```

### Example 2: Nanobody–Antigen Prediction with a Template

```
Use predict_with_json_template on /path/to/nanobody_antigen.json, which has an inline template for the antigen chain, with out_dir /path/to/results/template/. Compare the confidence scores with a run without the template.
```

### Example 3: From a PDB Entry to a Prediction

```
Convert /path/to/7pzb.pdb to a Mol-1 input JSON with structure_to_json, then run prepare_msa_and_templates on the JSON and submit a structure prediction from the prepared input.
```

---

## Troubleshooting

**Docker not found?**
```bash
docker --version  # Install Docker if missing
```

**GPU not accessible?**
- Ensure NVIDIA Docker runtime is installed
- Check with `docker run --gpus '"device=0"' ubuntu nvidia-smi`

**Claude Code not found?**
```bash
# Install Claude Code
npm install -g @anthropic-ai/claude-code
```

**The first prediction takes ~3 minutes longer than later ones?**
- Mol-1 JIT-compiles its fused LayerNorm CUDA extension on first GPU use. The cache lives in `/tmp/torch_extensions` inside the container, so each new container (each Claude Code session, with `--rm`) compiles it once. Add `-v /some/cache/dir:/tmp/torch_extensions` to the `docker run` arguments to keep it between sessions.
- The image defaults to the portable PyTorch LayerNorm and validated 16 GB-GPU settings (`cycle=5`, `step=50`, `sample=1`). Override them only on a GPU with enough memory.
- Tesla T4 (`sm_75`) is supported through the PyTorch LayerNorm fallback. The
  local registration command printed by `quick_setup.sh` includes
  `LAYERNORM_TYPE=torch`; full 9fm7 defaults do not fit in 16 GB.

**`prepare_msa_and_templates` fails with a permission error?**
- The server copies the bundled default input under `out_dir` before running `mol prep`. For a custom read-only input, provide a writable copy under the mounted project directory.

**MSA search fails or hangs?**
- Protein MSA search uses the public ColabFold MMseqs2 server. Check that the container has outbound network access.

---

## License

Based on [Mol-1](https://github.com/molence/Mol-1) — Apache-2.0
