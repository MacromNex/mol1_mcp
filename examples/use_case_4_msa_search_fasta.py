#!/usr/bin/env python3
"""Use case 4: protein MSA search from a FASTA file with `mol msa`.

Searches the ColabFold MMseqs2 service for each record in a FASTA file.
Multiple records in one file are additionally paired as one complex.
Writes <out_dir>/<record name>/{pairing.a3m,non_pairing.a3m} and an
<out_dir>/msa_index.json index.

Run from the mol1_mcp root:
    python examples/use_case_4_msa_search_fasta.py
"""
import argparse
import subprocess
import sys
from pathlib import Path

MCP_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = MCP_ROOT / "examples/data/prot.fasta"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="FASTA file of protein sequences.")
    parser.add_argument("--out_dir", default="./output/use_case_4", help="Output directory.")
    args = parser.parse_args()

    if not Path(args.input).exists():
        print(f"Input FASTA not found: {args.input}", file=sys.stderr)
        return 1

    cmd = ["mol", "msa", "-i", args.input, "-o", args.out_dir]

    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=MCP_ROOT)
    if result.returncode != 0:
        print("mol msa failed.", file=sys.stderr)
        return result.returncode

    print(f"Per-record MSAs and {args.out_dir}/msa_index.json written under {args.out_dir}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
