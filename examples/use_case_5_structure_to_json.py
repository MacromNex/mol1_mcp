#!/usr/bin/env python3
"""Use case 5: convert a PDB/CIF structure to Mol-1 input JSON with `mol json`.

Converts a deposited structure into the job JSON format `mol pred` expects,
so an existing structure can be used as a prediction target or starting
point without hand-writing sequences.

Run from the mol1_mcp root:
    python examples/use_case_5_structure_to_json.py
"""
import argparse
import subprocess
import sys
from pathlib import Path

MCP_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = MCP_ROOT / "examples/data/7pzb.pdb"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="PDB or mmCIF structure file.")
    parser.add_argument("--out_dir", default="./output/use_case_5", help="Output directory.")
    args = parser.parse_args()

    if not Path(args.input).exists():
        print(f"Input structure not found: {args.input}", file=sys.stderr)
        return 1

    cmd = ["mol", "json", "-i", args.input, "-o", args.out_dir]

    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=MCP_ROOT)
    if result.returncode != 0:
        print("mol json failed.", file=sys.stderr)
        return result.returncode

    print(f"Generated input JSON written under {args.out_dir}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
