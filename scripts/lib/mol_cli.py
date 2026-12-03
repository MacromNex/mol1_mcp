"""Shared helpers for the mol1_mcp use-case scripts.

Extracted from the subprocess-call pattern repeated across
examples/use_case_*.py. No repo import is needed: every use case drives the
`mol` CLI (installed editable from repo/Mol-1 into ./env) as a subprocess.
"""
import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

LIB_DIR = Path(__file__).resolve().parent
MCP_ROOT = LIB_DIR.parent.parent
CONFIG_PATH = MCP_ROOT / "configs" / "default_config.json"

with open(CONFIG_PATH) as f:
    _CONFIG = json.load(f)


def _resolve_mol_binary(name: str) -> str:
    """Resolve the `mol` CLI.

    A bare name (the config default) is looked up in this MCP's own conda env
    first, so the scripts work without activating it; an explicit path in
    configs/default_config.json is honoured as given, and PATH is the fallback.
    """
    if "/" in name:
        return name
    env_bin = MCP_ROOT / "env" / "bin" / name
    return str(env_bin) if env_bin.exists() else name


MOL_BIN = _resolve_mol_binary(_CONFIG["mol_binary"])


def run_mol(args: Sequence[str], cwd: Path = MCP_ROOT) -> subprocess.CompletedProcess:
    """Run `mol <args>`, setting MOL_ROOT_DIR unless already exported."""
    env = os.environ.copy()
    env.setdefault("MOL_ROOT_DIR", str(MCP_ROOT / _CONFIG["mol_root_dir"]))
    cmd = [MOL_BIN, *args]
    print("Running:", " ".join(cmd))
    return subprocess.run(cmd, cwd=cwd, env=env)


def load_jobs(input_file: Path) -> List[Dict[str, Any]]:
    """Load a mol pred/prep input JSON: a list of job dicts, each with a `name`."""
    return json.loads(Path(input_file).read_text())


def find_files(root, pattern: str) -> List[str]:
    """Recursively glob `root` for `pattern`, returning sorted absolute paths.

    Directories are skipped, so a `"*"` pattern yields only real files. The
    paths are resolved because the scripts are normally run with cwd set to
    the MCP root while `out_dir` is relative, and an MCP caller elsewhere on
    the filesystem cannot use a relative path.
    """
    return sorted(str(p) for p in Path(root).resolve().rglob(pattern) if p.is_file())


def emit_result(result: Dict[str, Any], result_json: Optional[str] = None) -> None:
    """Print the result as JSON and, if asked, persist it for the job manager.

    The MCP job manager sets $MOL1_RESULT_PATH to <job_dir>/result.json and
    reads the file back in get_job_result(). With neither `result_json` nor
    that variable set, this is just a print, so the scripts stay usable
    standalone.
    """
    text = json.dumps(result, indent=2)
    print(text)
    target = result_json or os.environ.get("MOL1_RESULT_PATH")
    if target:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        Path(target).write_text(text)
