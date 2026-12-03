#!/usr/bin/env python3
"""Use case 1: biomolecular complex structure prediction with `mol pred`.

Predicts the structure of a homodimer bound to two copies of a ligand
(PDB 9fm7), using a precomputed protein MSA and template that ship with
this MCP. Demonstrates the core `proteinChain` + `ligand` prediction path
that also covers DNA, RNA, ion and modification entities via the same
input JSON schema (see docs/infer_json_format.md in the Mol-1 repo).

Run from the mol1_mcp root:
    python examples/use_case_1_predict_complex.py
    python examples/use_case_1_predict_complex.py --out_dir ./output --use_template
"""
import argparse
import subprocess
import sys
from pathlib import Path

MCP_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = MCP_ROOT / "examples/data/examples_with_template/example_9fm7.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="Input JSON job file.")
    parser.add_argument("--out_dir", default="./output/use_case_1", help="Output directory.")
    parser.add_argument("--use_template", action="store_true", help="Use the bundled template.")
    parser.add_argument("--seeds", default="101", help="Comma-separated seeds.")
    args = parser.parse_args()

    if not Path(args.input).exists():
        print(f"Input JSON not found: {args.input}", file=sys.stderr)
        return 1

    cmd = [
        "mol", "pred",
        "-i", args.input,
        "-o", args.out_dir,
        "-s", args.seeds,
    ]
    if args.use_template:
        cmd += ["--use_template", "true"]

    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=MCP_ROOT)
    if result.returncode != 0:
        print("mol pred failed.", file=sys.stderr)
        return result.returncode

    print(f"Predictions written under {args.out_dir}/9fm7/seed_{args.seeds}/predictions/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
