"""Durable asynchronous job management for the Mol-1 MCP.

Every use case has a synchronous form (blocks until the script exits) and a
``submit_*`` form that returns a job id; this manager runs the job in a
background thread, persists its metadata so a server restart can reconcile
it, and exposes status / result / log / cancel.

Three differences from the structRFM manager this is adapted from:

* The Mol-1 scripts use underscore argparse options (``--input``,
  ``--out_dir``, ``--use_template``, ``--seeds``), not hyphenated ones, so
  argument keys are emitted verbatim as ``--<key>``. Hyphenating them would
  make every call fail with "unrecognized arguments".
* The Mol-1 scripts persist their structured result (``output_dir``,
  ``output_files``, ``metadata``) to ``$MOL1_RESULT_PATH`` via
  ``scripts/lib/mol_cli.py::emit_result``, which this manager points at
  ``<job_dir>/result.json``. A completed job that nonetheless wrote no
  result file is still reported as a success whose payload carries the
  captured log, rather than as an error: the scripts also print their
  output paths to stdout, so the log tail remains a usable fallback and
  ``get_job_result`` returns more lines than the structRFM original.
* Jobs run under this MCP's own ``env`` interpreter with
  ``PYTHONNOUSERSITE=1``. The ``mol`` binary itself is resolved by
  ``scripts/lib/mol_cli._resolve_mol_binary`` against ``<mcp_root>/env/bin``,
  so nothing here depends on ``env/bin`` being on ``PATH``.

All job state lives under ``<mcp_root>/jobs/<job_id>/``.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import threading
import time
import uuid
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from lib.path_utils import (
    resolve_allowed_directory,
    resolve_allowed_path,
    validate_job_id,
)

try:
    from loguru import logger
except ImportError:  # pragma: no cover - loguru is a declared dependency
    import logging

    logger = logging.getLogger(__name__)


class JobStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# Keys handled explicitly rather than forwarded as --flags.
_RESERVED = {"job_name"}

# Lines of captured stdout/stderr returned with a job result. The Mol-1
# scripts report their output paths on stdout (no result.json), so this is
# the only structured-ish channel a caller has.
_RESULT_LOG_TAIL = 40


class JobManager:
    """Run Mol-1 use-case scripts as subprocesses with durable metadata."""

    def __init__(
        self,
        jobs_dir: Path | None = None,
        *,
        max_concurrent_jobs: int | None = None,
    ):
        self.script_root = Path(__file__).resolve().parents[2]
        self.scripts_dir = self.script_root / "scripts"
        self.default_python = self.script_root / "env" / "bin" / "python"
        self.jobs_dir = resolve_allowed_directory(
            jobs_dir or self.script_root / "jobs", create=True
        )
        if max_concurrent_jobs is None:
            try:
                max_concurrent_jobs = int(os.getenv("MOL1_MAX_CONCURRENT_JOBS", "1"))
            except ValueError:
                max_concurrent_jobs = 1
        if max_concurrent_jobs < 1:
            raise ValueError("max_concurrent_jobs must be at least 1")
        self.max_concurrent_jobs = max_concurrent_jobs
        self._admission = threading.BoundedSemaphore(max_concurrent_jobs)
        self._running: dict[str, subprocess.Popen] = {}
        self._lock = threading.RLock()
        self._recover_interrupted_jobs()
        logger.info(f"Mol-1 job manager ready (jobs_dir={self.jobs_dir})")

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def _now() -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")

    def _job_dir(self, job_id: str) -> Path:
        validate_job_id(job_id)
        path = (self.jobs_dir / job_id).resolve()
        if path.parent != self.jobs_dir:
            raise ValueError("Job path escapes jobs root")
        return path

    def _save_metadata(self, job_id: str, metadata: dict[str, Any]) -> None:
        job_dir = self._job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        with self._lock:
            temporary = job_dir / f"metadata-{uuid.uuid4().hex}.tmp"
            temporary.write_text(json.dumps(metadata, indent=2))
            temporary.replace(job_dir / "metadata.json")

    def _load_metadata(self, job_id: str) -> dict[str, Any] | None:
        path = self._job_dir(job_id) / "metadata.json"
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            return None

    @staticmethod
    def _pid_matches_script(pid: int, script: str) -> bool:
        try:
            cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        except OSError:
            return False
        return script.encode() in cmdline

    @staticmethod
    def _terminate_pid(pid: int) -> None:
        """Terminate a child process from a previous manager process."""
        try:
            os.killpg(pid, signal.SIGTERM)
        except (OSError, ProcessLookupError):
            return
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except OSError:
                return
            time.sleep(0.05)
        try:
            os.killpg(pid, signal.SIGKILL)
        except (OSError, ProcessLookupError):
            pass

    def _recover_interrupted_jobs(self) -> None:
        """Fail interrupted jobs and terminate owned orphan process groups."""
        for job_dir in self.jobs_dir.glob("*/"):
            metadata = self._load_metadata(job_dir.name)
            if not metadata:
                continue
            if metadata.get("status") not in {JobStatus.PENDING.value, JobStatus.RUNNING.value}:
                continue
            pid = metadata.get("child_pid")
            alive = False
            owned = False
            if pid:
                try:
                    pid = int(pid)
                    os.kill(pid, 0)
                    alive = True
                    owned = self._pid_matches_script(
                        pid, str(metadata.get("script", ""))
                    )
                except (OSError, ValueError):
                    alive = False
            if alive and owned:
                self._terminate_pid(pid)
            metadata["status"] = JobStatus.FAILED.value
            metadata["error"] = "Interrupted by a server restart"
            if alive and owned:
                metadata["error"] += "; owned child process was terminated"
            elif alive:
                metadata["error"] += "; PID survived but did not match the job command"
            metadata["completed_at"] = self._now()
            self._save_metadata(job_dir.name, metadata)

    def _command_for(self, script: Path, args: dict[str, Any], python_exe: str | None) -> list[str]:
        python_path = Path(python_exe) if python_exe else self.default_python
        if not python_path.is_file():
            raise FileNotFoundError(f"Job interpreter not found: {python_path}")
        command = [str(python_path), str(script)]
        for key, value in args.items():
            if key in _RESERVED or value is None:
                continue
            # Mol-1 argparse options are underscore-separated; emit verbatim.
            option = "--" + key
            if isinstance(value, bool):
                if value:
                    command.append(option)
                continue
            command.extend([option, str(value)])
        return command

    # ------------------------------------------------------------- submission

    def submit_job(
        self,
        script_name: str,
        args: dict[str, Any],
        job_name: str | None = None,
        *,
        python_exe: str | None = None,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:8]
        job_dir = self._job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=False)

        script = Path(script_name)
        if not script.is_absolute():
            script = self.scripts_dir / script
        script = resolve_allowed_path(script, must_exist=True)

        metadata = {
            "job_id": job_id,
            "job_name": job_name or f"mol1_{script.stem}_{job_id}",
            "script": str(script),
            "args": args,
            "status": JobStatus.PENDING.value,
            "submitted_at": self._now(),
            "started_at": None,
            "completed_at": None,
            "error": None,
            "child_pid": None,
            "cancel_requested": False,
        }
        self._save_metadata(job_id, metadata)

        thread = threading.Thread(
            target=self._run_job,
            args=(job_id, script, args, job_dir, python_exe, timeout_seconds),
            daemon=True,
        )
        thread.start()
        return {
            "status": "submitted",
            "job_id": job_id,
            "message": f"Job submitted. Use get_job_status('{job_id}') to check progress.",
        }

    def run_sync(
        self,
        script_name: str,
        args: dict[str, Any],
        *,
        python_exe: str | None = None,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        """Submit and wait, returning the job result (used by the sync tools)."""
        submitted = self.submit_job(
            script_name, args, python_exe=python_exe, timeout_seconds=timeout_seconds
        )
        job_id = submitted["job_id"]
        deadline = None if timeout_seconds is None else time.time() + timeout_seconds + 30
        while True:
            metadata = self._load_metadata(job_id) or {}
            if metadata.get("status") not in {JobStatus.PENDING.value, JobStatus.RUNNING.value}:
                break
            if deadline is not None and time.time() > deadline:
                self.cancel_job(job_id)
                break
            time.sleep(1.0)
        return self.get_job_result(job_id)

    def _run_job(
        self,
        job_id: str,
        script: Path,
        args: dict[str, Any],
        job_dir: Path,
        python_exe: str | None,
        timeout_seconds: float | None,
    ) -> None:
        self._admission.acquire()
        metadata = self._load_metadata(job_id) or {}
        log_file = job_dir / "job.log"
        result_path = job_dir / "result.json"
        log_handle = None
        process: subprocess.Popen | None = None
        returncode: int | None = None
        timeout_error: str | None = None
        try:
            command = self._command_for(script, args, python_exe)
            env = dict(os.environ)
            env["PYTHONNOUSERSITE"] = "1"
            env["MOL1_RESULT_PATH"] = str(result_path)
            with self._lock:
                metadata = self._load_metadata(job_id) or metadata
                if metadata.get("cancel_requested"):
                    metadata.update({
                        "status": JobStatus.CANCELLED.value,
                        "error": "Cancelled before process start",
                        "returncode": -1,
                        "completed_at": self._now(),
                    })
                    self._save_metadata(job_id, metadata)
                    return
                log_handle = log_file.open("w")
                process = subprocess.Popen(
                    command, cwd=self.script_root, env=env,
                    stdout=log_handle, stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                self._running[job_id] = process
                metadata.update({
                    "status": JobStatus.RUNNING.value,
                    "started_at": self._now(),
                    "command": command,
                    "child_pid": process.pid,
                })
                self._save_metadata(job_id, metadata)
            try:
                returncode = process.wait(timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                timeout_error = f"Timed out after {timeout_seconds}s"
                self._terminate(process)
                returncode = -1
        except Exception as exc:  # noqa: BLE001 - surfaced to the caller as job state
            metadata = self._load_metadata(job_id) or metadata
            metadata["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            if log_handle is not None:
                log_handle.close()
            with self._lock:
                fresh = self._load_metadata(job_id) or metadata
                if fresh.get("status") == JobStatus.RUNNING.value:
                    fresh["completed_at"] = self._now()
                    fresh["returncode"] = returncode
                    if fresh.get("cancel_requested"):
                        fresh["status"] = JobStatus.CANCELLED.value
                    elif timeout_error:
                        fresh["status"] = JobStatus.FAILED.value
                        fresh["error"] = timeout_error
                    elif returncode == 0:
                        fresh["status"] = JobStatus.COMPLETED.value
                    else:
                        fresh["status"] = JobStatus.FAILED.value
                        fresh["error"] = (
                            fresh.get("error")
                            or f"Process exited with code {returncode}"
                        )
                elif fresh.get("status") == JobStatus.PENDING.value:
                    fresh["status"] = JobStatus.FAILED.value
                    fresh.setdefault("error", "Job failed before process start")
                    fresh["completed_at"] = self._now()
                self._running.pop(job_id, None)
                self._save_metadata(job_id, fresh)
            self._admission.release()

    @staticmethod
    def _terminate(process: subprocess.Popen) -> None:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        except (OSError, ProcessLookupError):
            process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(process.pid), signal.SIGKILL)
            except (OSError, ProcessLookupError):
                process.kill()

    # ------------------------------------------------------------- inspection

    def get_job_status(self, job_id: str) -> dict[str, Any]:
        metadata = self._load_metadata(job_id)
        if metadata is None:
            return {"status": "error", "error": f"Unknown job: {job_id}"}
        return {
            "status": "success",
            "job_id": job_id,
            "job_name": metadata.get("job_name"),
            "job_status": metadata.get("status"),
            "submitted_at": metadata.get("submitted_at"),
            "started_at": metadata.get("started_at"),
            "completed_at": metadata.get("completed_at"),
            "error": metadata.get("error"),
        }

    def get_job_result(self, job_id: str) -> dict[str, Any]:
        metadata = self._load_metadata(job_id)
        if metadata is None:
            return {"status": "error", "error": f"Unknown job: {job_id}"}
        job_status = metadata.get("status")
        if job_status in {JobStatus.PENDING.value, JobStatus.RUNNING.value}:
            return {"status": "pending", "job_id": job_id, "job_status": job_status,
                    "message": "Job is still running."}
        result_file = self._job_dir(job_id) / "result.json"
        payload: dict[str, Any] = {"status": "success" if job_status == JobStatus.COMPLETED.value
                                   else "error",
                                   "job_id": job_id, "job_status": job_status}
        # Echo back exactly the arguments the script was run with -- the
        # output locations the caller asked for, not any path recomputed here.
        payload["args"] = metadata.get("args")
        payload["returncode"] = metadata.get("returncode")
        if metadata.get("error"):
            payload["error"] = metadata["error"]
        if result_file.is_file():
            try:
                payload["result"] = json.loads(result_file.read_text())
            except json.JSONDecodeError:
                payload["status"] = "error"
                payload["error"] = "Result file is not valid JSON"
        elif job_status == JobStatus.COMPLETED.value:
            # Safety net: every use-case script calls emit_result(), so this
            # should not fire. A script that somehow skipped it still prints
            # its output paths, so report success and point at the log.
            payload["result"] = None
            payload["note"] = (
                "Job completed but wrote no result.json; see log_tail for the "
                "paths the script printed."
            )
        payload["log_tail"] = self.get_job_log(job_id, tail=_RESULT_LOG_TAIL).get("lines", [])
        return payload

    def get_job_log(self, job_id: str, tail: int = 50) -> dict[str, Any]:
        metadata = self._load_metadata(job_id)
        if metadata is None:
            return {"status": "error", "error": f"Unknown job: {job_id}"}
        log_file = self._job_dir(job_id) / "job.log"
        if not log_file.is_file():
            return {"status": "success", "job_id": job_id, "lines": []}
        tail = max(0, min(int(tail), 10_000))
        lines = log_file.read_text(errors="replace").splitlines()
        return {"status": "success", "job_id": job_id,
                "lines": lines[-tail:] if tail > 0 else lines,
                "total_lines": len(lines)}

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            metadata = self._load_metadata(job_id)
            if metadata is None:
                return {"status": "error", "error": f"Unknown job: {job_id}"}
            if metadata.get("status") not in {JobStatus.PENDING.value, JobStatus.RUNNING.value}:
                return {"status": "success", "job_id": job_id,
                        "message": f"Job already {metadata.get('status')}"}
            metadata["cancel_requested"] = True
            self._save_metadata(job_id, metadata)
            process = self._running.get(job_id)
        if process is not None:
            self._terminate(process)
        return {"status": "success", "job_id": job_id, "message": "Cancellation requested"}

    def list_jobs(self, status: str | None = None) -> dict[str, Any]:
        jobs = []
        for job_dir in sorted(self.jobs_dir.glob("*/")):
            metadata = self._load_metadata(job_dir.name)
            if not metadata:
                continue
            if status and metadata.get("status") != status:
                continue
            jobs.append({
                "job_id": metadata.get("job_id"),
                "job_name": metadata.get("job_name"),
                "job_status": metadata.get("status"),
                "submitted_at": metadata.get("submitted_at"),
                "completed_at": metadata.get("completed_at"),
            })
        jobs.sort(key=lambda item: item.get("submitted_at") or "", reverse=True)
        return {"status": "success", "count": len(jobs), "jobs": jobs}


job_manager = JobManager()
