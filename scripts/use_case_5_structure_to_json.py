#!/usr/bin/env python3
"""
Script: use_case_5_structure_to_json.py
Description: Convert a deposited PDB/CIF structure into the Mol-1 input
             job JSON schema via `mol json`, so an existing structure can
             become a prediction target without hand-writing sequences.

Original Use Case: examples/use_case_5_structure_to_json.py
Dependencies Removed: none — the use case already only shells out to the
    installed `mol` CLI; the shared subprocess/MOL_ROOT_DIR plumbing moved to
    scripts/lib/mol_cli.py. Fully offline: no network, no GPU, no checkpoint.

Usage:
    python scripts/use_case_5_structure_to_json.py --input <structure.pdb> --out_dir <dir>

Example:
    python scripts/use_case_5_structure_to_json.py
"""
import argparse
import sys
from pathlib import Path
from typing import Any, Dict, Union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.mol_cli import MCP_ROOT, emit_result, find_files, run_mol
from lib.path_utils import resolve_allowed_directory, resolve_allowed_path

DEFAULT_INPUT = MCP_ROOT / "examples/data/7pzb.pdb"


def run_structure_to_json(
    input_file: Union[str, Path] = DEFAULT_INPUT,
    out_dir: Union[str, Path] = "./output/use_case_5",
) -> Dict[str, Any]:
    """Convert a PDB/CIF structure to a Mol-1 input job JSON with `mol json`.

    Returns:
        Dict with `output_dir`, `output_files` (the generated job JSON(s)
        found on disk), `output_json` (the generated job JSON's path), and
        `metadata`.

    Raises:
        FileNotFoundError: If `input_file` does not exist.
        RuntimeError: If `mol json` exits non-zero.
    """
    input_file = resolve_allowed_path(input_file, must_exist=True)
    out_dir = resolve_allowed_directory(out_dir, create=True)

    args = ["json", "-i", str(input_file), "-o", str(out_dir)]

    result = run_mol(args)
    if result.returncode != 0:
        raise RuntimeError(f"mol json failed (exit code {result.returncode})")

    output_json = out_dir / f"{input_file.stem}.json"

    return {
        "output_dir": str(out_dir),
        "output_files": find_files(out_dir, "*.json"),
        "out_dir": str(out_dir),
        "output_json": str(output_json),
        "metadata": {"input_file": str(input_file)},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", "-i", default=str(DEFAULT_INPUT), help="PDB or mmCIF structure file.")
    parser.add_argument("--out_dir", "-o", default="./output/use_case_5", help="Output directory.")
    args = parser.parse_args()

    try:
        result = run_structure_to_json(args.input, args.out_dir)
    except (FileNotFoundError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1

    print(f"Generated input JSON written to: {result['output_json']}")
    emit_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
