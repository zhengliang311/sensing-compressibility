"""First contracts for the new fixed initial target and CPU-advance delta."""
import ast
import importlib.util
import json
from pathlib import Path
import types
import unittest
from unittest.mock import patch

FILE = Path(__file__).resolve().parents[1] / "scripts/revision/observe_stage1_t13492_seq18_initial_once_20261020_r6.py"
spec = importlib.util.spec_from_file_location("seq18_initial_new", FILE)
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)


class FirstNewInitialContracts(unittest.TestCase):
    def test_fixed_actual_receipt_queue_scope_and_pending_consumes_nothing(self):
        receipt = json.loads(c.RECEIPT.read_text(encoding="utf-8"))
        task = dict(id=c.TASK, signature=c.SIGNATURE, cmd=receipt["command"], cpu_cores=12, ram_mb=65536,
            status="running", node=c.NODE, process_group=c.GROUP, exit_status_path=c.EXIT,
            exit_status_token=c.TOKEN, log_path=c.LOG)
        self.assertEqual(c.fixed_running_task(receipt, [task]), task)
        self.assertIsNone(c.fixed_running_task(receipt, [dict(task, status="queued")]))
        with self.assertRaisesRegex(RuntimeError, "node/group/exit/log"):
            c.fixed_running_task(receipt, [dict(task, node="node003")])

    def test_new_cpu_advance_requires_same_process_and_positive_cpu_delta(self):
        tree = ast.parse(c.SOURCE)
        function = next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == "cpu_advance")
        original = dict(pid=300, ppid=200, pgid=c.GROUP, sid=c.GROUP, start_ticks=123,
            argv=["python", "-u", "fixed-solver"], affinity=list(range(12)), cpu_seconds=15.)
        latest = dict(original, cpu_seconds=17.)
        sleeps = []
        namespace = dict(time=types.SimpleNamespace(sleep=sleeps.append), process=lambda pid: latest)
        exec(compile(ast.Module(body=[function], type_ignores=[]), "<new_cpu_advance_contract>", "exec"), namespace)
        self.assertEqual(namespace["cpu_advance"](original), (17., 2.))
        self.assertEqual(sleeps, [2])
        latest["cpu_seconds"] = 15.
        with self.assertRaisesRegex(RuntimeError, "advance not observed"):
            namespace["cpu_advance"](original)
        latest.update(cpu_seconds=17., start_ticks=124)
        with self.assertRaisesRegex(RuntimeError, "identity changed"):
            namespace["cpu_advance"](original)

    def test_failed_result_retained_before_parse_and_no_second_request(self):
        saved = []
        class Session:
            selected_gateway = "GPU1"
            calls = 0
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, node, command, timeout):
                self.calls += 1
                self.assertion = node == c.NODE and timeout == 45 and self.calls == 1
                if not self.assertion: raise AssertionError("new initial scope must be one fixed request")
                return types.SimpleNamespace(returncode=2, stdout="retained-incomplete", stderr="")
        with patch.object(c, "fixed_running_task", return_value={"id": c.TASK}), patch.object(c.records, "queue_tasks", return_value=[]), \
                patch.object(c, "save", side_effect=lambda label, value: saved.append((label, value))), \
                patch.object(c.access, "KeyObservationSession", side_effect=lambda keys: Session()):
            with self.assertRaisesRegex(RuntimeError, "initial request incomplete"):
                c.run_once()
        self.assertEqual([label for label, value in saved], ["intent", "result"])
        self.assertEqual(saved[-1][1]["stdout"], "retained-incomplete")


if __name__ == "__main__":
    unittest.main()
