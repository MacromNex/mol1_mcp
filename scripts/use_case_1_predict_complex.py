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
import sys
from pathlib import Path
from typing import Any, Dict, List, Union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.mol_cli import MCP_ROOT, emit_result, find_files, load_jobs, run_mol

DEFAULT_INPUT = MCP_ROOT / "examples/data/examples_with_template/example_9fm7.json"


def run_predict_complex(
    input_file: Union[str, Path] = DEFAULT_INPUT,
    out_dir: Union[str, Path] = "./output/use_case_1",
    use_template: bool = False,
    seeds: str = "101",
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
    input_file = Path(input_file)
    if not input_file.exists():
        raise FileNotFoundError(f"Input JSON not found: {input_file}")

    args = ["pred", "-i", str(input_file), "-o", str(out_dir), "-s", seeds]
    if use_template:
        args += ["--use_template", "true"]

    result = run_mol(args)
    if result.returncode != 0:
        raise RuntimeError(f"mol pred failed (exit code {result.returncode})")

    jobs: List[Dict[str, Any]] = load_jobs(input_file)
    predictions_dirs = [
        str(Path(out_dir) / job["name"] / f"seed_{seeds}" / "predictions") for job in jobs
    ]

    return {
        "output_dir": str(Path(out_dir).resolve()),
        "output_files": find_files(out_dir, "*.cif") + find_files(out_dir, "*.json"),
        "out_dir": str(out_dir),
        "predictions_dirs": predictions_dirs,
        "metadata": {"input_file": str(input_file), "seeds": seeds, "use_template": use_template},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", "-i", default=str(DEFAULT_INPUT), help="Input JSON job file.")
    parser.add_argument("--out_dir", "-o", default="./output/use_case_1", help="Output directory.")
    parser.add_argument("--use_template", action="store_true", help="Use the bundled template.")
    parser.add_argument("--seeds", "-s", default="101", help="Comma-separated seeds.")
    args = parser.parse_args()

    try:
        result = run_predict_complex(args.input, args.out_dir, args.use_template, args.seeds)
    except (FileNotFoundError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1

    print(f"Predictions written under: {', '.join(result['predictions_dirs'])}")
    emit_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
