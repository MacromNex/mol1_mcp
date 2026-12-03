# MCP Scripts

Clean, self-contained scripts extracted from `examples/use_case_*.py` for
MCP tool wrapping (Step 6). Each wraps one `mol` CLI subcommand.

## Design

Every use case already only shells out to the `mol` CLI installed editable
from `repo/Mol-1` — there was no repo-internal Python import to simplify
away. Step 5's work was:
- Factor the repeated subprocess/`MOL_ROOT_DIR` pattern into `lib/mol_cli.py`.
- Add a `run_<name>()` function per script returning a structured dict
  (instead of only a CLI exit code), for Step 6 to wrap as an MCP tool.
- Externalize the one real cross-cutting config value (`MOL_ROOT_DIR`
  default, `mol` binary name) to `configs/default_config.json`.

## Scripts

| Script | Description | `mol` subcommand |
|--------|-------------|-------------------|
| `use_case_1_predict_complex.py` | Protein+ligand complex prediction | `mol pred` |
| `use_case_2_predict_nanobody_antigen_template.py` | Template-guided prediction with inline JSON templates | `mol pred` |
| `use_case_3_prep_msa_and_templates.py` | MSA + template preparation | `mol prep` |
| `use_case_4_msa_search_fasta.py` | Protein MSA search from FASTA | `mol msa` |
| `use_case_5_structure_to_json.py` | Convert PDB/CIF to Mol-1 input JSON | `mol json` |

## Usage

```bash
mamba activate ./env
export MOL_ROOT_DIR="$(pwd)/data"   # optional — defaults to ./data if unset

python scripts/use_case_5_structure_to_json.py --input examples/data/7pzb.pdb --out_dir output/uc5
```

Each script also exposes a `run_<name>()` function for programmatic/MCP use:

```python
from scripts.use_case_5_structure_to_json import run_structure_to_json

result = run_structure_to_json("examples/data/7pzb.pdb", "output/uc5")
print(result["output_json"])
```

## Shared Library

`scripts/lib/mol_cli.py`:
- `run_mol(args)` — runs `mol <args>` with `MOL_ROOT_DIR` set (falls back to
  `configs/default_config.json`'s `mol_root_dir` if not already exported).
- `load_jobs(input_file)` — loads a `mol pred`/`mol prep` input JSON (a list
  of job dicts, each with a `name`), used to derive output paths without
  guessing from the input filename.

## For MCP Wrapping (Step 6)

```python
from scripts.use_case_1_predict_complex import run_predict_complex

@mcp.tool()
def predict_complex(input_file: str, out_dir: str = "./output", use_template: bool = False):
    return run_predict_complex(input_file, out_dir, use_template)
```
