"""One new normal-only RAM contract; no initial snapshots or remote access."""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "scripts/revision/observe_stage1_seq18_lower1_t18549_normal_once_20261022_r1.py"
spec = importlib.util.spec_from_file_location("seq18_new_normal_scope", PATH)
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class NormalScopeDelta(unittest.TestCase):
    def test_only_latest_identity_progress_returned_and_early_scope_never_opens_session(self):
        namespace = {}
        exec(compile(module.SOURCE.split("def bounded", 1)[0], "<fixed-normal-metadata>", "exec"), namespace)
        data = dict(namespace["expected"], state="RUNNING", at="2026-10-22T03:09:00Z", elapsed_seconds=2400,
            compute_chain={"saved": "not-analyzed-or-returned"}, admission={"private": "not-returned"},
            allocated_logical_cpus=[1, 2], scientific_physical_cpus=[1], virtual_address_limit_bytes=123,
            resource_lock_protocol="not-returned")
        opened = []
        def source_open(path, *args, **kwargs):
            name = path.as_posix(); opened.append(name)
            if name.endswith("/receipt.json") or name.endswith("/heartbeat_000008.json"):
                return io.BytesIO(json.dumps(data).encode())
            if name.endswith("/exit.json") or name == module.EXIT: raise FileNotFoundError(name)
            if name.endswith("/solver.stdout.log") or name.endswith("/solver.stderr.log") or name == module.LOG or name.endswith(".time.txt"):
                return io.BytesIO(b"x" * 3000)
            raise AssertionError("out-of-scope path: " + name)
        output = io.StringIO()
        with mock.patch("socket.gethostname", return_value="node002"), \
                mock.patch("os.getuid", return_value=1004, create=True), \
                mock.patch("os.getgid", return_value=1008, create=True), \
                mock.patch.object(Path, "open", new=source_open), \
                mock.patch.object(Path, "glob", return_value=[Path("heartbeat_000008.json")]), \
                contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as caught:
                exec(compile(module.SOURCE, "<normal-new-delta>", "exec"), {})
        self.assertEqual(caught.exception.code, 0)
        value = json.loads(output.getvalue())
        self.assertEqual(value["latest_heartbeat"]["at"], data["at"])
        self.assertEqual(value["heartbeat_count"], 1)
        self.assertFalse(value["resource_chain_observed_or_returned"])
        for item in (value["receipt"], value["latest_heartbeat"]):
            self.assertTrue(set(item).isdisjoint({"compute_chain", "admission", "allocated_logical_cpus",
                "scientific_physical_cpus", "virtual_address_limit_bytes", "resource_lock_protocol"}))
        self.assertEqual(len(value["tails"]), 4)
        self.assertTrue(all(len(item["tail"]) == 2048 for item in value["tails"].values()))
        self.assertFalse(any("/proc" in name or name.endswith(".npz") for name in opened))
        with mock.patch.object(module.time, "time", return_value=module.NOT_BEFORE_EPOCH - 1), \
                mock.patch.object(module.access, "KeyObservationSession", side_effect=AssertionError("early Session")), \
                mock.patch.object(module, "save", side_effect=AssertionError("early intent")):
            with self.assertRaisesRegex(RuntimeError, "normal interval"):
                module.observe()
        ast.parse(PATH.read_text(), feature_version=(3, 10)); ast.parse(module.SOURCE, feature_version=(3, 10))


if __name__ == "__main__": unittest.main()
