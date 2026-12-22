"""Two new first-runtime contracts, using RAM fixtures only."""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "scripts/revision/observe_stage1_seq18_lower1_t18549_first_runtime_once_20261022_r1.py"
spec = importlib.util.spec_from_file_location("new_seq18_first_runtime", PATH)
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class FirstRuntimeContracts(unittest.TestCase):
    def test_new_actual_identity_bound_and_mismatch_holds_before_session(self):
        receipt = json.loads(module.RECEIPT.read_text(encoding="utf-8"))
        task = dict(id=module.TASK, node=module.NODE, signature=module.SIGNATURE, cmd=receipt["command"],
            cpu_cores=12, ram_mb=65536, exit_status_path=module.EXIT, exit_status_token=module.TOKEN,
            log_path=module.LOG, cwd="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
        module.fixed_binding(receipt, task)
        task["exit_status_token"] = "another-task-token"
        with mock.patch.object(module.records, "exact_queue_records", return_value={module.TASK: task}), \
                mock.patch.object(module.access, "KeyObservationSession", side_effect=AssertionError("unexpected Session")):
            with self.assertRaisesRegex(RuntimeError, "task/node/command/exit/log"):
                module.observe()

    def test_saved_heartbeat_four_bounded_tails_no_live_reads_and_bad_token_stops(self):
        namespace = {}
        # Extract only fixed expected metadata for constructing a RAM heartbeat.
        prefix = module.SOURCE.split("def bounded", 1)[0]
        exec(compile(prefix, "<fixed-first-runtime-metadata>", "exec"), namespace)
        heartbeat = dict(namespace["expected"], compute_chain={"saved": "original-worker-snapshot"}, at="2026-10-22T03:00:00Z")
        opened = []; token = [module.TOKEN]
        def source_open(path, *args, **kwargs):
            name = path.as_posix(); opened.append(name)
            if name.endswith("/receipt.json") or name.endswith("/heartbeat_000001.json"):
                return io.BytesIO(json.dumps(heartbeat).encode())
            if name.endswith("/exit.json"): raise FileNotFoundError(name)
            if name == module.EXIT: return io.BytesIO(("0\t1\t" + token[0] + "\n").encode())
            if name.endswith("/solver.stdout.log") or name.endswith("/solver.stderr.log") or \
                    name == module.LOG or name.endswith("/" + module.PREFIX + ".time.txt"):
                return io.BytesIO(b"x" * 3000)
            raise AssertionError("out-of-scope read: " + name)
        def capture():
            output = io.StringIO()
            with mock.patch("socket.gethostname", return_value="node002"), \
                    mock.patch("os.getuid", return_value=1004, create=True), \
                    mock.patch("os.getgid", return_value=1008, create=True), \
                    mock.patch.object(Path, "open", new=source_open), \
                    mock.patch.object(Path, "glob", return_value=[Path("heartbeat_000001.json")]), \
                    contextlib.redirect_stdout(output):
                with self.assertRaises(SystemExit) as caught:
                    exec(compile(module.SOURCE, "<fixed-first-runtime>", "exec"), {})
            return caught.exception.code, json.loads(output.getvalue())
        code, value = capture()
        self.assertEqual(code, 0); self.assertTrue(value["capture_complete"])
        self.assertEqual(value["latest_heartbeat"]["compute_chain"], heartbeat["compute_chain"])
        self.assertFalse(value["live_cpu_fd_chain_observed"])
        self.assertEqual(len(value["tails"]), 4)
        self.assertTrue(all(len(item["tail"].encode()) == 2048 for item in value["tails"].values()))
        self.assertFalse(any("/proc" in name or name.endswith(".npz") for name in opened))
        opened.clear(); token[0] = "wrong"
        code, value = capture()
        self.assertEqual(code, 2); self.assertFalse(value["capture_complete"])
        self.assertIn("exit/token", value["error"])
        self.assertFalse(any(name.endswith("/solver.stdout.log") for name in opened))
        ast.parse(PATH.read_text(), feature_version=(3, 10)); ast.parse(module.SOURCE, feature_version=(3, 10))


if __name__ == "__main__": unittest.main()
