"""MCP server for Mol-1.

Exposes the five verified use cases of Mol-1, an all-atom biomolecular
complex structure predictor, each in a synchronous form (blocks until the
script exits) and a ``submit_*`` form that returns a job id, plus the usual
job management tools.

Every tool shells out to the matching ``scripts/use_case_*.py``, which in
turn drives the ``mol`` CLI from this MCP's own conda env. The binary is
resolved in ``scripts/lib/mol_cli._resolve_mol_binary`` against
``<mcp_root>/env/bin``, so neither the scripts nor this server need
``env/bin`` on ``PATH``; the scripts also set ``MOL_ROOT_DIR`` to
``<mcp_root>/data`` (``configs/default_config.json``) unless it is already
exported.

Tool parameter names and defaults mirror each script's argparse options.
``input_file`` is left unset by default so the script's own bundled-example
default applies; the default is named in each docstring.

No script exposes a device flag: ``mol pred`` selects its GPU from the
server process's environment (``CUDA_VISIBLE_DEVICES``), so the device is
whatever the registered MCP env block carries, and no tool reports one.

Use cases 3 and 4 query the hosted ColabFold MMseqs2 service and REQUIRE
outbound network access; their runtime is dominated by that remote queue,
so prefer their ``submit_*`` forms for anything beyond a single short chain.

Upstream: https://github.com/Mol-1
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal, Optional

from fastmcp import FastMCP

SCRIPT_DIR = Path(__file__).resolve().parent
MCP_ROOT = SCRIPT_DIR.parent
SCRIPTS_DIR = MCP_ROOT / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(SCRIPTS_DIR))

from jobs.manager import job_manager  # noqa: E402

try:
    from loguru import logger
except ImportError:  # pragma: no cover
    import logging

    logger = logging.getLogger(__name__)

logger.info(f"Mol-1 MCP server starting (scripts={SCRIPTS_DIR})")

mcp = FastMCP("Mol-1")

# No Mol-1 use-case script takes an enum-valued option: every argparse
# option is a path, a store_true flag, or a free-form comma-separated seed
# list. JobState is therefore the only Literal alias needed here.
JobState = Literal["pending", "running", "completed", "failed", "cancelled"]

# Measured on this host: use case 1 on the bundled 9fm7 template example
# (mol-1-base, 576.79M params, N_token 644, N_atom 4372) takes 163.5s
# end-to-end on one A100; use case 5 (CPU, structure -> JSON) takes ~6s.
# 900s is ~5.5x the measured GPU baseline, leaving headroom for larger
# complexes and for the ColabFold queue in use cases 3/4 while staying
# inside the boundary that separates sync from submit.
SYNC_TIMEOUT = 900.0


# ==============================================================================
# Job management
# ==============================================================================

@mcp.tool()
def get_job_status(job_id: str) -> dict:
    """Get the status of a submitted job.

    Args:
        job_id: Job ID returned by a submit_* tool.
    """
    return job_manager.get_job_status(job_id)


@mcp.tool()
def get_job_result(job_id: str) -> dict:
    """Get the result of a finished job.

    On success `result` holds the script's structured output: `output_dir`,
    `output_files` (the paths it actually produced) and `metadata`. The
    payload also carries the arguments the script was run with, its exit
    code and the tail of the captured log.

    Args:
        job_id: Job ID of a completed job.
    """
    return job_manager.get_job_result(job_id)


@mcp.tool()
def get_job_log(job_id: str, tail: int = 50) -> dict:
    """Get the tail of a job's log.

    Args:
        job_id: Job ID to inspect.
        tail: Number of trailing lines to return (0 for the whole log).
    """
    return job_manager.get_job_log(job_id, tail=tail)


@mcp.tool()
def cancel_job(job_id: str) -> dict:
    """Request cancellation of a running job.

    Args:
        job_id: Job ID to cancel.
    """
    return job_manager.cancel_job(job_id)


@mcp.tool()
def list_jobs(status: Optional[JobState] = None) -> dict:
    """List submitted jobs, most recent first.

    Args:
        status: Optional filter: pending, running, completed, failed, cancelled.
    """
    return job_manager.list_jobs(status=status)


# ==============================================================================
# Synchronous tools
# ==============================================================================

@mcp.tool()
def predict_complex_structure(
    input_file: Optional[str] = None,
    out_dir: str = "./output/use_case_1",
    use_template: bool = False,
    seeds: str = "101",
) -> dict:
    """Predict an all-atom structure for a biomolecular complex.

    Runs `mol pred` on a job JSON describing the sequences, ligands and any
    precomputed MSA/template paths. GPU; the bundled 9fm7 example (644
    tokens, 4372 atoms) takes ~165s and writes one CIF plus one confidence
    JSON per sample under
    `<out_dir>/<job name>/seed_<seeds>/predictions/`.

    Args:
        input_file: Job description JSON (sequences, ligands, optional
            precomputed MSA/template paths). Defaults to the bundled
            examples/data/examples_with_template/example_9fm7.json.
        out_dir: Output directory. Relative paths resolve against the MCP
            root.
        use_template: Use the template referenced in the input JSON
            (`--use_template true`). Leave off for a template-free run.
        seeds: Comma-separated model seeds.
    """
    return job_manager.run_sync(
        "use_case_1_predict_complex.py",
        {"input": input_file, "out_dir": out_dir,
         "use_template": use_template, "seeds": seeds},
        timeout_seconds=SYNC_TIMEOUT,
    )


@mcp.tool()
def predict_with_json_template(
    input_file: Optional[str] = None,
    out_dir: str = "./output/use_case_2",
) -> dict:
    """Predict a complex using inline JSON templates instead of searched hits.

    Runs `mol pred --use_template true --use_seeds_in_json true`: each job
    in the input JSON carries its own mmCIF template text with query/template
    residue index pairs, and its own `modelSeeds`. Intended for cases such as
    a nanobody-antigen pair where the template is supplied, not searched.
    GPU; runtime is comparable to predict_complex_structure.

    Args:
        input_file: Job JSON whose jobs carry inline `templates` and
            `modelSeeds` fields. Defaults to the bundled
            examples/data/example_with_json_template/demo_ab.json.
        out_dir: Output directory. Relative paths resolve against the MCP
            root.
    """
    return job_manager.run_sync(
        "use_case_2_predict_nanobody_antigen_template.py",
        {"input": input_file, "out_dir": out_dir},
        timeout_seconds=SYNC_TIMEOUT,
    )


@mcp.tool()
def prepare_msa_and_templates(
    input_file: Optional[str] = None,
    out_dir: str = "./output/use_case_3",
) -> dict:
    """Fill in whatever MSAs and structural templates an input JSON lacks.

    Runs `mol prep`: protein MSAs come from the hosted ColabFold MMseqs2
    service and templates from an HMMER/Kalign search. REQUIRES OUTBOUND
    NETWORK ACCESS and its runtime is dominated by the remote queue, which
    can exceed this server's 900s synchronous ceiling - prefer
    submit_msa_and_template_preparation for anything beyond a single short
    chain.

    Per-chain MSA/template files are written under `out_dir`; the updated
    copies of the input JSON (`<stem>-update-msa.json` and
    `<stem>-final-updated.json`) are written next to `input_file`, not under
    `out_dir`.

    Args:
        input_file: Job JSON lacking MSAs/templates. Defaults to the bundled
            examples/data/example_without_msa.json.
        out_dir: Output directory. Relative paths resolve against the MCP
            root.
    """
    return job_manager.run_sync(
        "use_case_3_prep_msa_and_templates.py",
        {"input": input_file, "out_dir": out_dir},
        timeout_seconds=SYNC_TIMEOUT,
    )


@mcp.tool()
def search_msa_for_fasta(
    input_file: Optional[str] = None,
    out_dir: str = "./output/use_case_4",
) -> dict:
    """Search protein MSAs for every record in a FASTA file.

    Runs `mol msa` against the hosted ColabFold MMseqs2 service; with two or
    more records it also computes a paired MSA treating them as one complex.
    Writes the per-record MSAs and an `msa_index.json` under `out_dir`.
    REQUIRES OUTBOUND NETWORK ACCESS and its runtime is dominated by the
    remote queue, which can exceed this server's 900s synchronous ceiling -
    prefer submit_msa_search_for_fasta for more than a single short chain.

    Args:
        input_file: FASTA file of protein sequences. Defaults to the bundled
            examples/data/prot.fasta.
        out_dir: Output directory. Relative paths resolve against the MCP
            root.
    """
    return job_manager.run_sync(
        "use_case_4_msa_search_fasta.py",
        {"input": input_file, "out_dir": out_dir},
        timeout_seconds=SYNC_TIMEOUT,
    )


@mcp.tool()
def structure_to_json(
    input_file: Optional[str] = None,
    out_dir: str = "./output/use_case_5",
) -> dict:
    """Convert a deposited PDB/CIF structure into a Mol-1 input job JSON.

    Runs `mol json`, turning an existing structure into a prediction target
    without hand-writing sequences. Fully offline: no network, no GPU, no
    checkpoint; ~6s for a single structure. Writes `<stem>.json` under
    `out_dir`.

    Args:
        input_file: PDB or mmCIF structure file. Defaults to the bundled
            examples/data/7pzb.pdb.
        out_dir: Output directory. Relative paths resolve against the MCP
            root.
    """
    return job_manager.run_sync(
        "use_case_5_structure_to_json.py",
        {"input": input_file, "out_dir": out_dir},
        timeout_seconds=SYNC_TIMEOUT,
    )


# ==============================================================================
# Asynchronous tools
# ==============================================================================

@mcp.tool()
def submit_complex_structure_prediction(
    input_file: Optional[str] = None,
    out_dir: str = "./output/use_case_1",
    use_template: bool = False,
    seeds: str = "101",
    job_name: Optional[str] = None,
) -> dict:
    """Submit an all-atom complex structure prediction as a background job.

    Args:
        input_file: Job description JSON. Defaults to the bundled
            examples/data/examples_with_template/example_9fm7.json.
        out_dir: Output directory. Relative paths resolve against the MCP
            root.
        use_template: Use the template referenced in the input JSON.
        seeds: Comma-separated model seeds.
        job_name: Optional label for the job.
    """
    return job_manager.submit_job(
        "use_case_1_predict_complex.py",
        {"input": input_file, "out_dir": out_dir,
         "use_template": use_template, "seeds": seeds},
        job_name,
    )


@mcp.tool()
def submit_json_template_prediction(
    input_file: Optional[str] = None,
    out_dir: str = "./output/use_case_2",
    job_name: Optional[str] = None,
) -> dict:
    """Submit a template-guided prediction (inline JSON templates) as a job.

    Args:
        input_file: Job JSON whose jobs carry inline `templates` and
            `modelSeeds` fields. Defaults to the bundled
            examples/data/example_with_json_template/demo_ab.json.
        out_dir: Output directory. Relative paths resolve against the MCP
            root.
        job_name: Optional label for the job.
    """
    return job_manager.submit_job(
        "use_case_2_predict_nanobody_antigen_template.py",
        {"input": input_file, "out_dir": out_dir},
        job_name,
    )


@mcp.tool()
def submit_msa_and_template_preparation(
    input_file: Optional[str] = None,
    out_dir: str = "./output/use_case_3",
    job_name: Optional[str] = None,
) -> dict:
    """Submit MSA + template preparation as a background job.

    The preferred form for this use case: it REQUIRES OUTBOUND NETWORK
    ACCESS and the ColabFold MMseqs2 queue can run past the synchronous
    ceiling. The updated input JSONs are written next to `input_file`.

    Args:
        input_file: Job JSON lacking MSAs/templates. Defaults to the bundled
            examples/data/example_without_msa.json.
        out_dir: Output directory. Relative paths resolve against the MCP
            root.
        job_name: Optional label for the job.
    """
    return job_manager.submit_job(
        "use_case_3_prep_msa_and_templates.py",
        {"input": input_file, "out_dir": out_dir},
        job_name,
    )


@mcp.tool()
def submit_msa_search_for_fasta(
    input_file: Optional[str] = None,
    out_dir: str = "./output/use_case_4",
    job_name: Optional[str] = None,
) -> dict:
    """Submit a FASTA MSA search as a background job.

    The preferred form for this use case: it REQUIRES OUTBOUND NETWORK
    ACCESS and the ColabFold MMseqs2 queue can run past the synchronous
    ceiling.

    Args:
        input_file: FASTA file of protein sequences. Defaults to the bundled
            examples/data/prot.fasta.
        out_dir: Output directory. Relative paths resolve against the MCP
            root.
        job_name: Optional label for the job.
    """
    return job_manager.submit_job(
        "use_case_4_msa_search_fasta.py",
        {"input": input_file, "out_dir": out_dir},
        job_name,
    )


@mcp.tool()
def submit_structure_to_json(
    input_file: Optional[str] = None,
    out_dir: str = "./output/use_case_5",
    job_name: Optional[str] = None,
) -> dict:
    """Submit a PDB/CIF to Mol-1 job JSON conversion as a background job.

    Args:
        input_file: PDB or mmCIF structure file. Defaults to the bundled
            examples/data/7pzb.pdb.
        out_dir: Output directory. Relative paths resolve against the MCP
            root.
        job_name: Optional label for the job.
    """
    return job_manager.submit_job(
        "use_case_5_structure_to_json.py",
        {"input": input_file, "out_dir": out_dir},
        job_name,
    )


if __name__ == "__main__":
    mcp.run()
