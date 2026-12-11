from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "quick_setup.sh"
TEST_ROOT = Path(
    os.environ.get("MOL1_TEST_TMP", "/data1024/macromnex/tmp/mol1_mcp/pytest")
)
TEST_ROOT.mkdir(parents=True, exist_ok=True)


class QuickSetupCudaPreflightTests(unittest.TestCase):
    def run_preflight(
        self,
        driver_cuda: str,
        toolkits: dict[str, str],
        cuda_home: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory(prefix="cuda-preflight-", dir=TEST_ROOT) as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            nvidia_smi = bin_dir / "nvidia-smi"
            nvidia_smi.write_text(
                "#!/bin/sh\n"
                f"printf '%s\\n' '| NVIDIA-SMI 580.0 Driver Version: 580.0 "
                f"CUDA Version: {driver_cuda} |'\n"
            )
            nvidia_smi.chmod(0o755)

            cuda_root = root / "usr" / "local"
            cuda_root.mkdir(parents=True)
            for name, version in toolkits.items():
                toolkit = cuda_root / name
                toolkit.mkdir()
                (toolkit / "version.json").write_text(
                    json.dumps({"cuda": {"version": version}}) + "\n"
                )

            env = os.environ.copy()
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
            env["QUICK_SETUP_CUDA_ROOT"] = str(cuda_root)
            env["QUICK_SETUP_SOURCE_ONLY"] = "1"
            env.pop("CUDA_HOME", None)
            env.pop("CONDA_OVERRIDE_CUDA", None)
            if cuda_home is not None:
                env["CUDA_HOME"] = str(cuda_root / cuda_home)

            command = (
                'source "$1"\n'
                "select_cuda_toolkit\n"
                'printf "CUDA_HOME=%s\\n" "${CUDA_HOME:-}"\n'
                'printf "CONDA_OVERRIDE_CUDA=%s\\n" "${CONDA_OVERRIDE_CUDA:-}"\n'
            )
            return subprocess.run(
                ["bash", "-c", command, "bash", str(SCRIPT)],
                env=env,
                text=True,
                capture_output=True,
                timeout=20,
            )

    def test_prefers_installed_cuda_13_toolkit(self) -> None:
        result = self.run_preflight(
            "13.0",
            {"cuda": "12.8.20250303", "cuda-13.0": "13.0.97"},
            cuda_home="cuda",
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("CUDA_HOME=" + str(TEST_ROOT), result.stdout)
        self.assertIn("cuda-13.0", result.stdout)
        self.assertIn("CONDA_OVERRIDE_CUDA=13.0", result.stdout)

    def test_rejects_non_cuda_13_driver(self) -> None:
        result = self.run_preflight(
            "12.8",
            {"cuda": "12.8.20250303", "cuda-13.0": "13.0.97"},
        )
        self.assertNotEqual(0, result.returncode)
        self.assertIn("requires CUDA 13", result.stderr)

    def test_rejects_missing_cuda_13_toolkit(self) -> None:
        result = self.run_preflight("13.0", {"cuda": "12.8.20250303"})
        self.assertNotEqual(0, result.returncode)
        self.assertIn("no CUDA 13 toolkit", result.stderr)

    def test_keeps_explicit_cuda_13_home(self) -> None:
        result = self.run_preflight(
            "13.0",
            {"custom-cuda": "13.2.1"},
            cuda_home="custom-cuda",
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("CUDA_HOME=" + str(TEST_ROOT), result.stdout)
        self.assertIn("custom-cuda", result.stdout)
        self.assertIn("CONDA_OVERRIDE_CUDA=13.0", result.stdout)

    def test_registration_example_includes_t4_fallback(self) -> None:
        script = SCRIPT.read_text()
        self.assertIn("LAYERNORM_TYPE=torch", script)
        self.assertIn("--env CUDA_HOME=$CUDA_HOME", script)


if __name__ == "__main__":
    unittest.main()
