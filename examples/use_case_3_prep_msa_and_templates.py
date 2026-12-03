#!/usr/bin/env python3
"""Use case 3: MSA and template preparation with `mol prep`.

Searches for whatever an input JSON lacks: protein MSAs (ColabFold MMseqs2
service) and structural templates (HMMER against the bundled
search_database), writing an updated copy of the JSON with the new paths
filled in. RNA MSA search is not exercised here: the RNA databases are
tens of gigabytes and not part of the inference_only reference data.

Run from the mol1_mcp root:
    python examples/use_case_3_prep_msa_and_templates.py
"""
import argparse
import subprocess
import sys
from pathlib import Path

MCP_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = MCP_ROOT / "examples/data/example_without_msa.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="Input JSON lacking MSAs/templates.")
    parser.add_argument("--out_dir", default="./output/use_case_3", help="Output directory.")
    args = parser.parse_args()

    if not Path(args.input).exists():
        print(f"Input JSON not found: {args.input}", file=sys.stderr)
        return 1

    cmd = ["mol", "prep", "-i", args.input, "-o", args.out_dir]

    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=MCP_ROOT)
    if result.returncode != 0:
        print("mol prep failed.", file=sys.stderr)
        return result.returncode

    print(
        f"Per-chain MSA/template files written under {args.out_dir}/; "
        f"an updated copy of the input JSON with the new paths filled in is "
        f"written next to {args.input} (as <name>-final-updated.json)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
