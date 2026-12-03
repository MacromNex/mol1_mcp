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
import sys
from pathlib import Path
from typing import Any, Dict, List, Union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.mol_cli import MCP_ROOT, emit_result, find_files, load_jobs, run_mol

DEFAULT_INPUT = MCP_ROOT / "examples/data/example_with_json_template/demo_ab.json"


def run_predict_template(
    input_file: Union[str, Path] = DEFAULT_INPUT,
    out_dir: Union[str, Path] = "./output/use_case_2",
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
    input_file = Path(input_file)
    if not input_file.exists():
        raise FileNotFoundError(f"Input JSON not found: {input_file}")

    args = [
        "pred",
        "-i", str(input_file),
        "-o", str(out_dir),
        "--use_template", "true",
        "--use_seeds_in_json", "true",
    ]

    result = run_mol(args)
    if result.returncode != 0:
        raise RuntimeError(f"mol pred failed (exit code {result.returncode})")

    jobs: List[Dict[str, Any]] = load_jobs(input_file)
    predictions_dirs = [
        str(Path(out_dir) / job["name"] / f"seed_{job['modelSeeds'][0]}" / "predictions")
        for job in jobs
    ]

    return {
        "output_dir": str(Path(out_dir).resolve()),
        "output_files": find_files(out_dir, "*.cif") + find_files(out_dir, "*.json"),
        "out_dir": str(out_dir),
        "predictions_dirs": predictions_dirs,
        "metadata": {"input_file": str(input_file), "jobs": [job["name"] for job in jobs]},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", "-i", default=str(DEFAULT_INPUT), help="Input JSON job file.")
    parser.add_argument("--out_dir", "-o", default="./output/use_case_2", help="Output directory.")
    args = parser.parse_args()

    try:
        result = run_predict_template(args.input, args.out_dir)
    except (FileNotFoundError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1

    print(f"Predictions written under: {', '.join(result['predictions_dirs'])}")
    emit_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
