#!/usr/bin/env python3
"""
Script: use_case_4_msa_search_fasta.py
Description: Search the ColabFold MMseqs2 service for every record in a
             FASTA file via `mol msa`; with 2+ records, also computes a
             paired MSA treating them as one complex.

Original Use Case: examples/use_case_4_msa_search_fasta.py
Dependencies Removed: none — the use case already only shells out to the
    installed `mol` CLI; the shared subprocess/MOL_ROOT_DIR plumbing moved to
    scripts/lib/mol_cli.py.

Usage:
    python scripts/use_case_4_msa_search_fasta.py --input <seqs.fasta> --out_dir <dir>

Example:
    python scripts/use_case_4_msa_search_fasta.py
"""
import argparse
import sys
from pathlib import Path
from typing import Any, Dict, Union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.mol_cli import MCP_ROOT, emit_result, find_files, run_mol
from lib.path_utils import resolve_allowed_directory, resolve_allowed_path

DEFAULT_INPUT = MCP_ROOT / "examples/data/prot.fasta"


def run_msa_search_fasta(
    input_file: Union[str, Path] = DEFAULT_INPUT,
    out_dir: Union[str, Path] = "./output/use_case_4",
) -> Dict[str, Any]:
    """Search protein MSAs for each FASTA record with `mol msa`.

    Returns:
        Dict with `output_dir`, `output_files` (the per-record MSAs and the
        index actually found on disk), `msa_index` (path to the written
        `msa_index.json`), and `metadata`.

    Raises:
        FileNotFoundError: If `input_file` does not exist.
        RuntimeError: If `mol msa` exits non-zero.
    """
    input_file = resolve_allowed_path(input_file, must_exist=True)
    out_dir = resolve_allowed_directory(out_dir, create=True)

    args = ["msa", "-i", str(input_file), "-o", str(out_dir)]

    result = run_mol(args)
    if result.returncode != 0:
        raise RuntimeError(f"mol msa failed (exit code {result.returncode})")

    return {
        "output_dir": str(out_dir),
        "output_files": find_files(out_dir, "*"),
        "out_dir": str(out_dir),
        "msa_index": str(Path(out_dir) / "msa_index.json"),
        "metadata": {"input_file": str(input_file)},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", "-i", default=str(DEFAULT_INPUT), help="FASTA file of protein sequences.")
    parser.add_argument("--out_dir", "-o", default="./output/use_case_4", help="Output directory.")
    args = parser.parse_args()

    try:
        result = run_msa_search_fasta(args.input, args.out_dir)
    except (FileNotFoundError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1

    print(f"Per-record MSAs and {result['msa_index']} written under: {result['out_dir']}/")
    emit_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
