"""Only new seq13 constant dataflow; no old mechanism or scientific tests."""
import ast
import json
import sys
import types
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

SCOPE = "logs/stage1_v10k_seq13_job19376_small_observation_scope_preparation_20261010_r1.json"
INITIAL = "logs/stage1_v10k_seq13_job19376_initial_consumer_preparation_20261010_r1.json"
NORMAL = "logs/stage1_v10k_confirmed_19372_19376_normal_scope_preparation_20261010_r1.json"

def record(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

class NewSeq13ObserverDelta(unittest.TestCase):
    def test_only_confirmed_constants_change_in_source_and_initial(self):
        before = record("logs/stage1_v10k_seq11_job19372_small_observation_scope_preparation_20261010_r1.json")["remote_source"]
        for a, b in (("19372", "19376"), ("node001", "node004"),
                     ("seq11_10250000_10312500_r2_slurm_20261010T005910Z", "seq13_09000000_09125000_r2_slurm_20261010T041036Z"),
                     ("all4_w10_10250000_10312500_recert_r2", "all4_w10_09000000_09125000_recert_r2"),
                     ("sequence = 11", "sequence = 13")):
            before = before.replace(a, b)
        self.assertEqual(before, record(SCOPE)["remote_source"])
        before = record("logs/stage1_v10k_seq11_job19372_initial_consumer_preparation_20261010_r1.json")["consumer"]
        before = before.replace("19372", "19376").replace("seq11_job19376", "seq13_job19376")
        self.assertEqual(before, record(INITIAL)["consumer"])

    def test_joint_appends_only_new_fixed_normal_tuple(self):
        before = record("logs/stage1_v10k_remaining_19372_normal_scope_accepted_20261010_r1.json")["consumer"]
        old = "targets=(('logs/stage1_v10k_seq11_job19372_small_observation_scope_preparation_20261010_r1.json','19372','node001',11),)"
        new = "targets=(('logs/stage1_v10k_seq11_job19372_small_observation_scope_preparation_20261010_r1.json','19372','node001',11),\n         ('" + SCOPE + "','19376','node004',13))"
        self.assertEqual(before.replace(old, new), record(NORMAL)["consumer"])

    def test_new_initial_result_attributes_once_without_real_imports(self):
        calls = []
        observed = {"job_id": "19376", "node": "node004", "sequence": 13, "phase": "initial", "capture_complete": True}
        reply = types.SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr="")
        class FakeSession:
            selected_gateway = "FAKE"
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def login(self, command):
                calls.append(command)
                return reply
        class FakePath:
            def __init__(self, path):
                self.path = path
            def read_text(self, **kwargs):
                if self.path != SCOPE:
                    raise AssertionError(self.path)
                return json.dumps({"remote_source": "NEW_SCOPE_MEMORY_ONLY"})
        transport = types.SimpleNamespace(Session=FakeSession, python_command=lambda source, phase, **kwargs: (source, phase))
        tree = ast.parse(record(INITIAL)["consumer"])
        tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))
                     and not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                              and isinstance(n.value.func, ast.Attribute) and n.value.func.attr == "insert")]
        import datetime
        env = {"datetime": datetime, "json": json, "sys": sys, "Path": FakePath, "transport": transport}
        output = StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as exc:
            exec(compile(tree, "<new_initial_memory>", "exec"), env)
        self.assertEqual(exc.exception.code, 0)
        captured = json.loads(output.getvalue())
        self.assertEqual(calls, [("NEW_SCOPE_MEMORY_ONLY", "initial")])
        self.assertEqual(captured["remote_stdout"], reply.stdout)
        self.assertEqual(captured["remote_returncode"], 0)
        self.assertTrue(captured["capture_complete"])
        self.assertFalse(captured["scientific_execution"])

