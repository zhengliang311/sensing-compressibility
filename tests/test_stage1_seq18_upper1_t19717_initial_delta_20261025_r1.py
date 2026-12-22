"""First new-target RAM contracts; no old runtime consumer or real process audit."""
import ast
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import observe_stage1_seq18_upper1_t19717_first_runtime_once_20261025_r1 as entry


class NewInitialTargetDelta(unittest.TestCase):
    def test_exact_new_receipt_and_cached_running_gate_without_session(self):
        receipt = json.loads(entry.RECEIPT.read_text(encoding="utf-8"))
        task = dict(id=entry.TASK, signature=entry.dispatch.SIGNATURE, cmd=receipt["command"], cwd=entry.dispatch.ROOT,
            cpu_cores=12, ram_mb=65536, max_auto_retry=0, status="queued")
        self.assertEqual(entry.candidate(receipt, task), "NOT_RUNNING_NO_SESSION")
        with patch.object(entry.dispatch.records, "exact_queue_records", return_value={entry.TASK: task}), \
                patch.object(entry.dispatch.access, "KeyObservationSession", side_effect=AssertionError("queued task must not open Session")):
            self.assertEqual(entry.observe()["remote_requests"], 0)
        self.assertEqual(entry.candidate(receipt, dict(task, status="done")), "TERMINAL_NO_INITIAL_SESSION")
        task.update(status="running", node="node002", exit_status_path="/tmp/exact-exit", exit_status_token="fixed-token", log_path="/tmp/exact-log")
        self.assertEqual(entry.candidate(receipt, task), "RUNNING_CANDIDATE")
        for bad in (dict(receipt, task_id="t18549"), dict(receipt, interval=[.9625, .96875]), dict(receipt, expected_count=124)):
            with self.assertRaises(RuntimeError):
                entry.candidate(bad, task)

    def test_saved_upper_metadata_only_and_terminal_not_runtime_pass(self):
        selected, logical = list(range(12)), list(range(24))
        receipt = dict(scientific_physical_cpus=selected, allocated_logical_cpus=logical, virtual_address_limit_bytes=68719476736)
        locks = [dict(fd=i + 3, path="/resource_lock_%d" % i, device=1, inode=100 + i, path_device=1, path_inode=100 + i) for i in range(13)]
        chain = dict(time_wrapper=dict(pid=11, ppid=9, pgid=7, sid=7, affinity=selected),
            python_solver=dict(pid=12, ppid=11, pgid=7, sid=7, affinity=selected),
            group_members=[dict(pid=11), dict(pid=12)], time_wrapper_lock_fds=locks, python_solver_lock_fds=deepcopy(locks))
        value = dict(state="SEQ18_UPPER1_SAVED_RUNTIME_SNAPSHOT_ONLY_NOT_SCIENTIFIC_ACCEPTANCE", receipt=receipt,
            latest_heartbeat=dict(receipt, compute_chain=chain))
        result = entry.saved_runtime_summary(value)
        self.assertEqual(result["state"], "PASS_SAVED_FIRST_RUNTIME_METADATA_ONLY")
        self.assertFalse(result["live_cpu_fd_chain_observed"])
        bad = deepcopy(value); bad["latest_heartbeat"]["compute_chain"]["python_solver_lock_fds"].pop()
        with self.assertRaises(RuntimeError):
            entry.saved_runtime_summary(bad)
        terminal = entry.saved_runtime_summary(dict(value, state="SEQ18_UPPER1_NEW_TERMINAL_CANDIDATE_NOT_CHILD_ACCEPTANCE"))
        self.assertEqual(terminal["state"], "TERMINAL_CANDIDATE_REQUIRES_SEPARATE_NEW_TERMINAL_SCOPE")
        self.assertFalse(terminal["scientific_acceptance"])

    def test_embedded_terminal_race_scope_and_python310_ast(self):
        manifest = json.loads(entry.MANIFEST.read_text(encoding="utf-8")); expected = entry.expected_metadata("node002", manifest)
        self.assertEqual(expected["child_index"], 2)
        self.assertEqual(expected["interval"], [.96875, .975])
        self.assertEqual(expected["preceding_comparison_task"], "t19682")
        root = PurePosixPath(entry.dispatch.ROOT)
        run = root / ".scheduleurm_runs/stage1_v10k" / entry.RUN
        bodies = {str(run / "receipt.json"): json.dumps(expected).encode(),
            str(run / "exit.json"): json.dumps(dict(expected, exit_code=0, status="complete")).encode(),
            "/tmp/exact-exit": b"0\t100\tfixed-token\n", "/tmp/exact-log": b"x" * 9000}
        opened = []
        class MemoryPath:
            def __init__(self, value): self.value = str(value)
            def __truediv__(self, value): return MemoryPath(PurePosixPath(self.value) / value)
            @property
            def name(self): return PurePosixPath(self.value).name
            def glob(self, pattern):
                self.pattern = pattern
                return []
            def open(self, mode):
                opened.append(self.value)
                if self.value not in bodies: raise FileNotFoundError(self.value)
                return io.BytesIO(bodies[self.value])
        modules = dict(pathlib=SimpleNamespace(Path=MemoryPath), os=SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008),
            socket=SimpleNamespace(gethostname=lambda: "node002"))
        output = io.StringIO(); argv = ["capture", "node002", "/tmp/exact-exit", "fixed-token", "/tmp/exact-log", json.dumps(expected)]
        with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), redirect_stdout(output):
            with self.assertRaises(SystemExit) as exit_value:
                exec(compile(entry.SOURCE, "new_upper_first_runtime", "exec"), {})
        self.assertEqual(exit_value.exception.code, 0)
        observed = json.loads(output.getvalue())
        self.assertTrue(observed["capture_complete"])
        self.assertEqual(observed["state"], "SEQ18_UPPER1_NEW_TERMINAL_CANDIDATE_NOT_CHILD_ACCEPTANCE")
        self.assertEqual(len(observed["tails"]["scheduler.log"]["tail"]), 2048)
        self.assertFalse(observed["live_cpu_fd_chain_observed"])
        self.assertTrue(all("/proc/" not in name and not name.endswith(".npz") for name in opened))
        for source in (entry.SOURCE, Path(entry.__file__).read_bytes(), Path(__file__).read_bytes()):
            ast.parse(source, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
