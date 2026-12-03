#!/usr/bin/env python3
"""
Script: use_case_3_prep_msa_and_templates.py
Description: Search for whatever an input JSON lacks — protein MSAs
             (ColabFold) and HMMER/Kalign-based structural templates — via
             `mol prep`, for one or more jobs in a single input file.

Original Use Case: examples/use_case_3_prep_msa_and_templates.py
Dependencies Removed: none — the use case already only shells out to the
    installed `mol` CLI; the shared subprocess/MOL_ROOT_DIR plumbing moved to
    scripts/lib/mol_cli.py.

Usage:
    python scripts/use_case_3_prep_msa_and_templates.py --input <job.json> --out_dir <dir>

Example:
    python scripts/use_case_3_prep_msa_and_templates.py
"""
import argparse
import sys
from pathlib import Path
from typing import Any, Dict, Union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.mol_cli import MCP_ROOT, emit_result, find_files, run_mol

DEFAULT_INPUT = MCP_ROOT / "examples/data/example_without_msa.json"


def run_prep_msa_and_templates(
    input_file: Union[str, Path] = DEFAULT_INPUT,
    out_dir: Union[str, Path] = "./output/use_case_3",
) -> Dict[str, Any]:
    """Search MSAs/templates for an input JSON lacking them, via `mol prep`.

    `mol prep` writes per-chain MSA/template files under `out_dir`, and an
    updated copy of the input JSON with the new paths filled in *next to
    `input_file`* (not under `out_dir`): `<stem>-update-msa.json` and
    `<stem>-final-updated.json`.

    Returns:
        Dict with `output_dir`, `output_files` (the per-chain MSA/template
        files found under `out_dir`, plus whichever updated input JSONs were
        written next to `input_file`), `updated_input_json` (the final
        updated copy's path), and `metadata`.

    Raises:
        FileNotFoundError: If `input_file` does not exist.
        RuntimeError: If `mol prep` exits non-zero.
    """
    input_file = Path(input_file)
    if not input_file.exists():
        raise FileNotFoundError(f"Input JSON not found: {input_file}")

    args = ["prep", "-i", str(input_file), "-o", str(out_dir)]

    result = run_mol(args)
    if result.returncode != 0:
        raise RuntimeError(f"mol prep failed (exit code {result.returncode})")

    updated_input_json = input_file.with_name(f"{input_file.stem}-final-updated.json")
    updated_jsons = [
        str(path.resolve())
        for path in (
            input_file.with_name(f"{input_file.stem}-update-msa.json"),
            updated_input_json,
        )
        if path.exists()
    ]

    return {
        "output_dir": str(Path(out_dir).resolve()),
        "output_files": find_files(out_dir, "*") + updated_jsons,
        "out_dir": str(out_dir),
        "updated_input_json": str(updated_input_json),
        "metadata": {"input_file": str(input_file), "updated_input_jsons": updated_jsons},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", "-i", default=str(DEFAULT_INPUT), help="Input JSON lacking MSAs/templates.")
    parser.add_argument("--out_dir", "-o", default="./output/use_case_3", help="Output directory.")
    args = parser.parse_args()

    try:
        result = run_prep_msa_and_templates(args.input, args.out_dir)
    except (FileNotFoundError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1

    print(f"Per-chain MSA/template files written under: {result['out_dir']}/")
    print(f"Updated input JSON written to: {result['updated_input_json']}")
    emit_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
