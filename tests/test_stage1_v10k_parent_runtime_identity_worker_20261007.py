"""Synthetic contracts only: never import real NumPy or invoke a remote route."""

import builtins
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import stage1_v10k_parent_runtime_identity_worker_20261007 as worker


WORKER_PATH = Path(worker.__file__).resolve()


class RuntimeIdentityContracts(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        # Local Windows tempfile mode 0o700 excludes this sandbox's test token.
        mkdir = os.mkdir
        with patch.object(os, "mkdir", side_effect=lambda path, mode=0o777: mkdir(path, 0o777)):
            self.temp = self.stack.enter_context(tempfile.TemporaryDirectory(
                prefix="software_identity_test_", dir=WORKER_PATH.parents[2] / "output"))
        self.root = Path(self.temp)
        self.run_dir = self.root / "new-software-only"
        self.stack.enter_context(patch.object(worker, "__file__",
            str(self.root / "synthetic-source/scripts/revision/worker.py")))
        self.stack.enter_context(patch.dict(os.environ, {
            "SLURM_JOB_ID": "synthetic-123", "SLURMD_NODENAME": "node004",
        }, clear=True))
        self.host = self.stack.enter_context(patch.object(worker.socket, "gethostname", return_value="node004.cluster"))
        self.uid = self.stack.enter_context(patch.object(worker.os, "getuid", return_value=1004, create=True))
        self.gid = self.stack.enter_context(patch.object(worker.os, "getgid", return_value=1008, create=True))
        self.runtime = SimpleNamespace(executable=worker.EXPECTED_PYTHON,
                                       version="3.10.99 (synthetic contract runtime)")
        self.stack.enter_context(patch.object(worker, "sys", self.runtime))
        self.numpy = self.stack.enter_context(patch.object(worker, "_load_numpy",
            return_value=SimpleNamespace(__version__="9.99.synthetic")))
        original_import = builtins.__import__
        def deny_numpy(name, *args, **kwargs):
            if name == "numpy" or name.startswith("numpy."):
                raise AssertionError("real NumPy import is forbidden in these contracts")
            return original_import(name, *args, **kwargs)
        self.stack.enter_context(patch.object(builtins, "__import__", side_effect=deny_numpy))

    def assert_held(self, error=ValueError):
        with self.assertRaises(error):
            worker.run(self.run_dir)
        self.numpy.assert_not_called()
        self.assertFalse(self.run_dir.exists())

    def test_exact_mocked_identity_has_only_one_small_exclusive_report(self):
        sibling = self.root / "preserved.txt"
        sibling.write_text("unchanged", encoding="utf-8")
        report = worker.run(self.run_dir)
        self.numpy.assert_called_once_with()
        self.assertEqual(report["python_executable"], worker.EXPECTED_PYTHON)
        self.assertEqual(report["sys_version"], self.runtime.version)
        self.assertEqual(report["numpy_version"], "9.99.synthetic")
        self.assertEqual(report["state"], "SOFTWARE_IDENTITY_OBSERVED_NOT_REVIEWED")
        self.assertEqual(report["scope"], "software_identity_only")
        self.assertEqual((report["compute_node"], report["uid"], report["gid"]),
                         ("node004", 1004, 1008))
        self.assertEqual(report["slurm_job_id"], "synthetic-123")
        self.assertFalse({"reviewed", "scientific_acceptance", "production_accepted"}.intersection(report))
        output = self.run_dir / worker.REPORT_NAME
        self.assertEqual(list(self.run_dir.iterdir()), [output])
        self.assertLess(output.stat().st_size, 4096)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8")), report)
        self.assertEqual(sibling.read_text(encoding="utf-8"), "unchanged")

    def test_missing_slurm_job_is_held_before_numpy_or_output(self):
        os.environ.pop("SLURM_JOB_ID")
        self.assert_held(worker.hpc_compute_guard.SlurmComputeContextError)

    def test_login_node_is_held_before_numpy_or_output(self):
        os.environ["SLURMD_NODENAME"] = "login01"
        self.host.return_value = "login01"
        self.assert_held(worker.hpc_compute_guard.SlurmComputeContextError)

    def test_gpu_node_is_held_before_numpy_or_output(self):
        os.environ["SLURMD_NODENAME"] = "node007"
        self.host.return_value = "node007"
        self.assert_held()

    def test_actual_hostname_must_match_slurm_node(self):
        self.host.return_value = "login01"
        self.assert_held()

    def test_slurm_multi_node_set_is_not_a_single_identity(self):
        os.environ.pop("SLURMD_NODENAME")
        os.environ["SLURM_NODELIST"] = "node[003-004]"
        self.assert_held()

    def test_wrong_uid_is_held_before_numpy_or_output(self):
        self.uid.return_value = 0
        self.assert_held()

    def test_wrong_gid_is_held_before_numpy_or_output(self):
        self.gid.return_value = 0
        self.assert_held()

    def test_other_python_is_not_borrowed(self):
        self.runtime.executable = "/usr/bin/python3"
        self.assert_held()

    def test_relative_output_is_held_before_numpy_or_output(self):
        self.run_dir = Path("relative-software-run")
        self.assert_held()

    def test_source_output_is_held_before_numpy_or_output(self):
        self.run_dir = Path(worker.__file__).resolve().parents[2] / "identity-not-written"
        self.assert_held()

    def test_runtime_output_is_held_before_numpy_or_output(self):
        self.run_dir = Path(worker.EXPECTED_PYTHON).parent.parent.resolve() / "identity-not-written"
        self.assert_held()

    def test_existing_run_directory_is_held_and_preserved(self):
        self.run_dir.mkdir()
        output = self.run_dir / worker.REPORT_NAME
        output.write_text("existing observation", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            worker.run(self.run_dir)
        self.numpy.assert_not_called()
        self.assertEqual(output.read_text(encoding="utf-8"), "existing observation")

    def test_missing_output_parent_is_held_before_numpy_or_output(self):
        self.run_dir = self.root / "missing-parent" / "new-software-only"
        self.assert_held()

    def test_numpy_load_failure_does_not_create_output_or_retry(self):
        self.numpy.side_effect = ImportError("synthetic missing NumPy")
        with self.assertRaises(ImportError):
            worker.run(self.run_dir)
        self.numpy.assert_called_once_with()
        self.assertFalse(self.run_dir.exists())

    def test_new_directory_creation_remains_exclusive(self):
        with patch.object(worker.Path, "mkdir", side_effect=FileExistsError("synthetic collision")):
            with self.assertRaises(FileExistsError):
                worker.run(self.run_dir)
        self.numpy.assert_called_once_with()
        self.assertFalse(self.run_dir.exists())

    def test_report_creation_uses_exclusive_mode_without_retry(self):
        with patch.object(worker.Path, "open", side_effect=OSError("synthetic write failure")) as opening:
            with self.assertRaises(OSError):
                worker.run(self.run_dir)
        opening.assert_called_once_with("x", encoding="utf-8")
        self.numpy.assert_called_once_with()
        self.assertTrue(self.run_dir.is_dir())
        self.assertEqual(list(self.run_dir.iterdir()), [])

    def test_cli_requires_explicit_output_and_returns_same_small_identity(self):
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            self.assertEqual(worker.main(["--run-dir", str(self.run_dir)]), 0)
        self.assertEqual(json.loads(capture.getvalue()),
                         json.loads((self.run_dir / worker.REPORT_NAME).read_text(encoding="utf-8")))

    def test_launcher_is_fixed_and_does_not_allocate_or_submit(self):
        source = (WORKER_PATH.parent /
                  "launch_stage1_v10k_parent_runtime_identity_20261007.sh").read_text(encoding="utf-8")
        self.assertIn("[[ $# -eq 3 ]]", source)
        self.assertIn(worker.EXPECTED_PYTHON, source)
        self.assertIn('[[ "$PYTHON" == "$EXPECTED_PYTHON" ]]', source)
        self.assertIn('cd -- "$SNAPSHOT"', source)
        self.assertIn('exec "$PYTHON" -B -s -u -m scripts.revision.stage1_v10k_parent_runtime_identity_worker_20261007', source)
        self.assertIn('--run-dir "$RUN_DIR"', source)
        self.assertIn('SLURM_JOB_ID:?Slurm allocation is required', source)
        self.assertFalse(any(word in source for word in
            ("#SBATCH", "sbatch", "srun", "sudo", "conda activate", "npz", "fallback")))


if __name__ == "__main__":
    unittest.main()
