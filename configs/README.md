# Configs

`default_config.json` holds the two values shared across every
`scripts/use_case_*.py`: the `mol` binary name and the default
`MOL_ROOT_DIR` (relative to the MCP root), used by `scripts/lib/mol_cli.py`
when the caller hasn't exported `MOL_ROOT_DIR` already.

Per-use-case parameters (input file, output dir, seeds, template flag, ...)
are plain CLI/function arguments, not config — they vary per call, not per
deployment.
