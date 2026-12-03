# Examples

Five standalone scripts, each wrapping one `mol` CLI subcommand. Run from
the `mol1_mcp/` root with `./env` activated and `MOL_ROOT_DIR` exported
(see the root [README.md](../README.md)):

```bash
mamba activate ./env
export MOL_ROOT_DIR="$(pwd)/data"

python examples/use_case_1_predict_complex.py --use_template
python examples/use_case_2_predict_nanobody_antigen_template.py
python examples/use_case_3_prep_msa_and_templates.py
python examples/use_case_4_msa_search_fasta.py
python examples/use_case_5_structure_to_json.py
```

See [reports/step3_use_cases.md](../reports/step3_use_cases.md) for full
details on each script's inputs, outputs, and verified run.

## data/

Demo inputs copied from `repo/Mol-1/examples/`. `example_9fm7.json` and
`demo_ab.json` have their MSA/template path fields rewritten to point at
this `data/` directory (see the note at the end of
`reports/step3_use_cases.md`), so running the scripts from the `mol1_mcp/`
root does not depend on the original repo checkout layout.

Running `mol prep`/`mol pred` without precomputed paths writes an updated
copy of the input JSON (`<name>-update-msa.json`, `<name>-final-updated.json`)
*next to the input file* — i.e. into `examples/data/`. These are
regenerable side effects, not source data; delete them freely.
