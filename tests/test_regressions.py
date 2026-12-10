from __future__ import annotations

import ast
import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEST_ROOT = Path(
    tempfile.mkdtemp(prefix="mol1-mcp-tests-", dir=os.environ.get("MOL1_TEST_TMP", "/tmp"))
)
os.environ["MOL1_ALLOWED_ROOTS"] = f"{ROOT}:{TEST_ROOT}"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from jobs.manager import JobManager  # noqa: E402


def wait_terminal(metadata_path: Path, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        metadata = json.loads(metadata_path.read_text())
        if metadata.get("status") not in {"pending", "running"}:
            return metadata
        time.sleep(0.02)
    return json.loads(metadata_path.read_text())


class JobLifecycleRegressionTests(unittest.TestCase):
    def test_immediate_cancel_prevents_child_completion(self) -> None:
        work = TEST_ROOT / "cancel"
        work.mkdir()
        script = work / "cancel_fixture.py"
        marker = work / "marker.txt"
        script.write_text(
            "import argparse,time\n"
            "from pathlib import Path\n"
            "p=argparse.ArgumentParser(); p.add_argument('--marker'); a=p.parse_args()\n"
            "m=Path(a.marker); m.write_text('started\\n')\n"
            "time.sleep(0.6)\n"
            "m.write_text('started\\nfinished\\n')\n"
        )
        manager = JobManager(jobs_dir=work / "jobs")
        original_command_for = manager._command_for

        def delayed_command(*args, **kwargs):
            time.sleep(0.2)
            return original_command_for(*args, **kwargs)

        manager._command_for = delayed_command
        submitted = manager.submit_job(
            str(script), {"marker": str(marker)}, python_exe=sys.executable
        )
        time.sleep(0.05)
        cancel = manager.cancel_job(submitted["job_id"])
        metadata = wait_terminal(work / "jobs" / submitted["job_id"] / "metadata.json")
        self.assertEqual("success", cancel["status"])
        self.assertEqual("cancelled", metadata["status"])
        self.assertNotIn("finished", marker.read_text() if marker.exists() else "")

    def test_restart_marks_or_terminates_owned_live_child(self) -> None:
        work = TEST_ROOT / "restart"
        work.mkdir()
        script = work / "restart_fixture.py"
        script.write_text("import time\ntime.sleep(30)\n")
        child = subprocess.Popen(
            [sys.executable, str(script)],
            start_new_session=True,
        )
        try:
            job_id = "restartfixture"
            job_dir = work / "jobs" / job_id
            job_dir.mkdir(parents=True)
            metadata = {
                "job_id": job_id,
                "job_name": "restart fixture",
                "script": str(script),
                "args": {},
                "status": "running",
                "submitted_at": "2026-01-01T00:00:00+00:00",
                "started_at": "2026-01-01T00:00:01+00:00",
                "completed_at": None,
                "error": None,
                "child_pid": child.pid,
                "cancel_requested": False,
            }
            (job_dir / "metadata.json").write_text(json.dumps(metadata))
            manager = JobManager(jobs_dir=work / "jobs")
            recovered = manager.get_job_status(job_id)
            self.assertNotEqual("running", recovered["job_status"])
            time.sleep(0.5)
            self.assertIsNotNone(child.poll())
        finally:
            if child.poll() is None:
                try:
                    os.killpg(os.getpgid(child.pid), signal.SIGTERM)
                except ProcessLookupError:
                    pass
                child.wait(timeout=5)

    def test_timeout_keeps_specific_timeout_error(self) -> None:
        work = TEST_ROOT / "timeout"
        work.mkdir()
        script = work / "sleep_fixture.py"
        script.write_text("import time\ntime.sleep(2)\n")
        manager = JobManager(jobs_dir=work / "jobs")
        result = manager.run_sync(
            str(script), {}, python_exe=sys.executable, timeout_seconds=0.2
        )
        self.assertEqual("failed", result["job_status"])
        self.assertIn("Timed out after", result.get("error", ""))

    def test_jobs_respect_max_concurrency(self) -> None:
        work = TEST_ROOT / "admission"
        work.mkdir()
        script = work / "admission_fixture.py"
        events = work / "events.jsonl"
        script.write_text(
            "import json,time\n"
            "from pathlib import Path\n"
            "p=Path(r'" + str(events) + "')\n"
            "with p.open('a') as f: f.write(json.dumps({'event':'start','t':time.monotonic()})+'\\n')\n"
            "time.sleep(0.4)\n"
            "with p.open('a') as f: f.write(json.dumps({'event':'end','t':time.monotonic()})+'\\n')\n"
        )
        manager = JobManager(jobs_dir=work / "jobs", max_concurrent_jobs=1)
        first = manager.submit_job(str(script), {}, python_exe=sys.executable)
        second = manager.submit_job(str(script), {}, python_exe=sys.executable)
        wait_terminal(work / "jobs" / first["job_id"] / "metadata.json")
        wait_terminal(work / "jobs" / second["job_id"] / "metadata.json")
        rows = [json.loads(line) for line in events.read_text().splitlines()]
        intervals = []
        current_start = None
        for row in rows:
            if row["event"] == "start":
                current_start = row["t"]
            elif row["event"] == "end" and current_start is not None:
                intervals.append((current_start, row["t"]))
                current_start = None
        intervals.sort()
        self.assertEqual(2, len(intervals))
        self.assertLessEqual(intervals[0][1], intervals[1][0] + 0.05)


class PathContainmentRegressionTests(unittest.TestCase):
    def test_structure_to_json_rejects_output_outside_allowed_root(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "uc5_regression",
            ROOT / "scripts" / "use_case_5_structure_to_json.py",
        )
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        allowed = TEST_ROOT / "contained"
        allowed.mkdir()
        input_file = allowed / "input.pdb"
        input_file.write_text("HEADER TEST\n")
        old_roots = os.environ.get("MOL1_ALLOWED_ROOTS")
        os.environ["MOL1_ALLOWED_ROOTS"] = str(allowed)
        called = {"value": False}

        def fake_run_mol(*_args, **_kwargs):
            called["value"] = True
            return subprocess.CompletedProcess([], 0)

        module.run_mol = fake_run_mol
        try:
            with self.assertRaises(ValueError):
                module.run_structure_to_json(input_file, allowed / ".." / "escape")
            self.assertFalse(called["value"])
        finally:
            if old_roots is None:
                os.environ.pop("MOL1_ALLOWED_ROOTS", None)
            else:
                os.environ["MOL1_ALLOWED_ROOTS"] = old_roots

    def test_prediction_applies_low_memory_flags(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "uc1_low_memory",
            ROOT / "scripts" / "use_case_1_predict_complex.py",
        )
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        input_file = TEST_ROOT / "low-memory.json"
        input_file.write_text(json.dumps([{"name": "low", "sequences": []}]))
        captured = {}

        def fake_run_mol(args):
            captured["args"] = list(args)
            return subprocess.CompletedProcess(args, 0)

        module.run_mol = fake_run_mol
        module.run_predict_complex(input_file, TEST_ROOT / "low-memory-out")
        args = captured["args"]
        self.assertIn("--trimul_kernel", args)
        self.assertIn("torch", args)
        self.assertIn("--model.msa_module.msa_chunk_size", args)
        self.assertIn("--infer_setting.msa_pair_transition_chunk_size", args)
        self.assertIn("--diffusion_cache_mode", args)

    def test_default_prep_input_is_copied_under_writable_output(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "uc3_regression",
            ROOT / "scripts" / "use_case_3_prep_msa_and_templates.py",
        )
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        out_dir = TEST_ROOT / "prep-copy"
        source = TEST_ROOT / "default-prep.json"
        source.write_text("[]\n")
        copied = module.prepare_writable_input(source, out_dir, use_copy=True)
        self.assertTrue(copied.is_file())
        self.assertEqual(out_dir.resolve(), copied.parent.resolve())


class ContractAndPackagingRegressionTests(unittest.TestCase):
    def test_all_tools_have_typed_output_annotations(self) -> None:
        tree = ast.parse((ROOT / "src" / "server.py").read_text())
        annotations = []
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            if any(
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "tool"
                for decorator in node.decorator_list
            ):
                annotations.append(ast.unparse(node.returns) if node.returns else "")
        self.assertEqual(15, len(annotations))
        self.assertTrue(all(annotation != "dict" for annotation in annotations))

    def test_server_uses_tool_errors_for_business_failures(self) -> None:
        source = (ROOT / "src" / "server.py").read_text()
        self.assertIn("ToolError", source)

    def test_dockerfile_enables_t4_fallback_and_low_memory_defaults(self) -> None:
        source = (ROOT / "Dockerfile").read_text()
        self.assertIn("LAYERNORM_TYPE=torch", source)
        self.assertIn("MOL1_DEFAULT_CYCLE=2", source)
        self.assertIn("MOL1_DEFAULT_STEP=10", source)
        self.assertIn("MOL1_DEFAULT_SAMPLE=1", source)

    def test_quick_setup_is_clean_checkout_complete(self) -> None:
        source = (ROOT / "quick_setup.sh").read_text()
        self.assertIn("git clone", source)
        self.assertIn("download_mol_data.sh", source)
        self.assertIn("check_mol_checkpoint.py", source)
        self.assertNotIn("nmcp install", source)

    def test_readme_documents_authenticated_ghcr_and_local_build(self) -> None:
        source = (ROOT / "README.md").read_text()
        self.assertIn("docker login ghcr.io", source)
        self.assertIn("Approach 2", source)


if __name__ == "__main__":
    unittest.main()
