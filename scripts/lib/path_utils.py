"""Path containment and job identifier validation for the Mol-1 MCP."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable

# Default containment root: the MCP installation directory this file lives in
# (<mcp_root>/scripts/lib/path_utils.py -> <mcp_root>). Portable across hosts;
# override with MOL1_ALLOWED_ROOTS (os.pathsep-separated) to widen it.
DEFAULT_ALLOWED_ROOT = Path(__file__).resolve().parents[2]
JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")


def allowed_roots(roots: Iterable[str | Path] | None = None) -> list[Path]:
    if roots is None:
        raw = os.environ.get("MOL1_ALLOWED_ROOTS")
        roots = raw.split(os.pathsep) if raw else [DEFAULT_ALLOWED_ROOT]
    resolved = [Path(root).expanduser().resolve() for root in roots]
    if not resolved:
        raise ValueError("At least one allowed root is required")
    return resolved


def validate_job_id(job_id: str) -> str:
    if not isinstance(job_id, str) or not JOB_ID_PATTERN.fullmatch(job_id):
        raise ValueError(f"Invalid job id: {job_id!r}")
    return job_id


def _is_relative_to(path: Path, root: Path) -> bool:
    """Path.is_relative_to() backport, kept for parity with the other MCPs in
    this project (some of them run under interpreters older than 3.9)."""
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def resolve_allowed_path(
    path,
    *,
    roots=None,
    must_exist: bool = True,
) -> Path:
    """Resolve a path and require its real location to be inside an allowed root."""
    candidate = Path(path).expanduser()
    if must_exist and not candidate.exists():
        raise FileNotFoundError(f"Path not found: {candidate}")
    resolved = candidate.resolve(strict=must_exist)
    if not any(resolved == root or _is_relative_to(resolved, root) for root in allowed_roots(roots)):
        raise ValueError(f"Path is outside allowed roots: {candidate}")
    return resolved


def resolve_allowed_directory(
    path,
    *,
    roots=None,
    create: bool = False,
) -> Path:
    """Resolve a directory, checking the symlink target before any mkdir."""
    candidate = Path(path).expanduser()
    preflight = candidate.resolve(strict=False)
    if not any(
        preflight == root or _is_relative_to(preflight, root)
        for root in allowed_roots(roots)
    ):
        raise ValueError(f"Path is outside allowed roots: {candidate}")
    if create:
        candidate.mkdir(parents=True, exist_ok=True)
    return resolve_allowed_path(candidate, roots=roots, must_exist=candidate.exists())
