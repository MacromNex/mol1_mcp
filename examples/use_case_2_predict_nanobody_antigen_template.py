#!/usr/bin/env python3
"""Use case 2: template-guided prediction with inline JSON templates.

Predicts a nanobody-antigen complex using per-chain templates supplied as
inline JSON (mmCIF text + query/template index pairs), instead of a
searched .a3m/.hhr hit. No alignment is run for these templates; see
docs/infer_json_format.md ("For .json examples") in the Mol-1 repo.

Run from the mol1_mcp root:
    python examples/use_case_2_predict_nanobody_antigen_template.py
"""
import argparse
import subprocess
import sys
from pathlib import Path

MCP_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = MCP_ROOT / "examples/data/example_with_json_template/demo_ab.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="Input JSON job file.")
    parser.add_argument("--out_dir", default="./output/use_case_2", help="Output directory.")
    args = parser.parse_args()

    if not Path(args.input).exists():
        print(f"Input JSON not found: {args.input}", file=sys.stderr)
        return 1

    cmd = [
        "mol", "pred",
        "-i", args.input,
        "-o", args.out_dir,
        "--use_template", "true",
        "--use_seeds_in_json", "true",
    ]

    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=MCP_ROOT)
    if result.returncode != 0:
        print("mol pred failed.", file=sys.stderr)
        return result.returncode

    print(f"Predictions written under {args.out_dir}/<nanobody|nanobody_antigen>/seed_101/predictions/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
