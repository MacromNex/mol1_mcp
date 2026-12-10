#!/usr/bin/env python3
"""
Script: use_case_1_predict_complex.py
Description: Predict an all-atom structure for a biomolecular complex with
             `mol pred` (e.g. a homodimer protein bound to a ligand).

Original Use Case: examples/use_case_1_predict_complex.py
Dependencies Removed: none — the use case already only shells out to the
    installed `mol` CLI; the shared subprocess/MOL_ROOT_DIR plumbing moved to
    scripts/lib/mol_cli.py.

Usage:
    python scripts/use_case_1_predict_complex.py --input <job.json> --out_dir <dir> [--use_template] [--seeds 101]

Example:
    python scripts/use_case_1_predict_complex.py --use_template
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

DEFAULT_INPUT = MCP_ROOT / "examples/data/examples_with_template/example_9fm7.json"
DEFAULT_CYCLE = int(os.getenv("MOL1_DEFAULT_CYCLE", "5"))
DEFAULT_STEP = int(os.getenv("MOL1_DEFAULT_STEP", "50"))
DEFAULT_SAMPLE = int(os.getenv("MOL1_DEFAULT_SAMPLE", "1"))


def run_predict_complex(
    input_file: Union[str, Path] = DEFAULT_INPUT,
    out_dir: Union[str, Path] = "./output/use_case_1",
    use_template: bool = False,
    seeds: str = "101",
    cycle: int = DEFAULT_CYCLE,
    step: int = DEFAULT_STEP,
    sample: int = DEFAULT_SAMPLE,
) -> Dict[str, Any]:
    """Predict a biomolecular complex structure with `mol pred`.

    Args:
        input_file: Job description JSON (sequences, ligands, optional
            precomputed MSA/template paths).
        out_dir: Output directory.
        use_template: Use the template referenced in the input JSON.
        seeds: Comma-separated model seeds.

    Returns:
        Dict with `output_dir`, `output_files` (the predicted CIFs and
        confidence JSONs actually found on disk), `predictions_dirs` (one
        per job in the input JSON), and `metadata`.

    Raises:
        FileNotFoundError: If `input_file` does not exist.
        RuntimeError: If `mol pred` exits non-zero.
    """
    input_file = resolve_allowed_path(input_file, must_exist=True)
    out_dir = resolve_allowed_directory(out_dir, create=True)

    args = [
        "pred", "-i", str(input_file), "-o", str(out_dir), "-s", seeds,
        "-c", str(cycle), "-p", str(step), "-e", str(sample),
    ] + inference_memory_args()
    if use_template:
        args += ["--use_template", "true"]

    result = run_mol(args)
    if result.returncode != 0:
        raise RuntimeError(f"mol pred failed (exit code {result.returncode})")

    jobs: List[Dict[str, Any]] = load_jobs(input_file)
    predictions_dirs = [
        str(out_dir / job["name"] / f"seed_{seeds}" / "predictions") for job in jobs
    ]

    return {
        "output_dir": str(out_dir),
        "output_files": find_files(out_dir, "*.cif") + find_files(out_dir, "*.json"),
        "out_dir": str(out_dir),
        "predictions_dirs": predictions_dirs,
        "metadata": {
            "input_file": str(input_file), "seeds": seeds,
            "use_template": use_template, "cycle": cycle,
            "step": step, "sample": sample,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", "-i", default=str(DEFAULT_INPUT), help="Input JSON job file.")
    parser.add_argument("--out_dir", "-o", default="./output/use_case_1", help="Output directory.")
    parser.add_argument("--use_template", action="store_true", help="Use the bundled template.")
    parser.add_argument("--seeds", "-s", default="101", help="Comma-separated seeds.")
    parser.add_argument("--cycle", "-c", type=int, default=DEFAULT_CYCLE, help="Pairformer cycles.")
    parser.add_argument("--step", "-p", type=int, default=DEFAULT_STEP, help="Diffusion steps.")
    parser.add_argument("--sample", "-e", type=int, default=DEFAULT_SAMPLE, help="Number of samples.")
    args = parser.parse_args()

    try:
        result = run_predict_complex(
            args.input, args.out_dir, args.use_template, args.seeds,
            args.cycle, args.step, args.sample,
        )
    except (FileNotFoundError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1

    print(f"Predictions written under: {', '.join(result['predictions_dirs'])}")
    emit_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
