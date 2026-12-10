#!/usr/bin/env python3
"""
Script: use_case_2_predict_nanobody_antigen_template.py
Description: Template-guided prediction with inline JSON templates (mmCIF
             text + query/template residue index pairs), rather than a
             searched .a3m/.hhr hit, via `mol pred`.

Original Use Case: examples/use_case_2_predict_nanobody_antigen_template.py
Dependencies Removed: none — the use case already only shells out to the
    installed `mol` CLI; the shared subprocess/MOL_ROOT_DIR plumbing moved to
    scripts/lib/mol_cli.py.

Usage:
    python scripts/use_case_2_predict_nanobody_antigen_template.py --input <job.json> --out_dir <dir>

Example:
    python scripts/use_case_2_predict_nanobody_antigen_template.py
"""
import argparse
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.mol_cli import (
    MCP_ROOT,
    emit_result,
    find_files,
    inference_memory_args,
    load_jobs,
    run_mol,
)
from lib.path_utils import resolve_allowed_directory, resolve_allowed_path

DEFAULT_INPUT = MCP_ROOT / "examples/data/example_with_json_template/demo_ab.json"
DEFAULT_CYCLE = int(os.getenv("MOL1_DEFAULT_CYCLE", "5"))
DEFAULT_STEP = int(os.getenv("MOL1_DEFAULT_STEP", "50"))
DEFAULT_SAMPLE = int(os.getenv("MOL1_DEFAULT_SAMPLE", "1"))


def run_predict_template(
    input_file: Union[str, Path] = DEFAULT_INPUT,
    out_dir: Union[str, Path] = "./output/use_case_2",
    cycle: int = DEFAULT_CYCLE,
    step: int = DEFAULT_STEP,
    sample: int = DEFAULT_SAMPLE,
) -> Dict[str, Any]:
    """Predict structures using per-job inline JSON templates with `mol pred`.

    Each job's seeds are read from its own `modelSeeds` field
    (`--use_seeds_in_json true`); templates are only read with
    `--use_template true`, which this always passes.

    Returns:
        Dict with `output_dir`, `output_files` (the predicted CIFs and
        confidence JSONs actually found on disk), `predictions_dirs` (one
        per job), and `metadata`.

    Raises:
        FileNotFoundError: If `input_file` does not exist.
        RuntimeError: If `mol pred` exits non-zero.
    """
    input_file = resolve_allowed_path(input_file, must_exist=True)
    out_dir = resolve_allowed_directory(out_dir, create=True)

    args = [
        "pred",
        "-i", str(input_file),
        "-o", str(out_dir),
        "-c", str(cycle),
        "-p", str(step),
        "-e", str(sample),
        "--use_template", "true",
        "--use_seeds_in_json", "true",
    ] + inference_memory_args()

    result = run_mol(args)
    if result.returncode != 0:
        raise RuntimeError(f"mol pred failed (exit code {result.returncode})")

    jobs: List[Dict[str, Any]] = load_jobs(input_file)
    predictions_dirs = [
        str(out_dir / job["name"] / f"seed_{job['modelSeeds'][0]}" / "predictions")
        for job in jobs
    ]

    return {
        "output_dir": str(out_dir),
        "output_files": find_files(out_dir, "*.cif") + find_files(out_dir, "*.json"),
        "out_dir": str(out_dir),
        "predictions_dirs": predictions_dirs,
        "metadata": {
            "input_file": str(input_file),
            "jobs": [job["name"] for job in jobs],
            "cycle": cycle, "step": step, "sample": sample,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", "-i", default=str(DEFAULT_INPUT), help="Input JSON job file.")
    parser.add_argument("--out_dir", "-o", default="./output/use_case_2", help="Output directory.")
    parser.add_argument("--cycle", "-c", type=int, default=DEFAULT_CYCLE, help="Pairformer cycles.")
    parser.add_argument("--step", "-p", type=int, default=DEFAULT_STEP, help="Diffusion steps.")
    parser.add_argument("--sample", "-e", type=int, default=DEFAULT_SAMPLE, help="Number of samples.")
    args = parser.parse_args()

    try:
        result = run_predict_template(
            args.input, args.out_dir, args.cycle, args.step, args.sample
        )
    except (FileNotFoundError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1

    print(f"Predictions written under: {', '.join(result['predictions_dirs'])}")
    emit_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
