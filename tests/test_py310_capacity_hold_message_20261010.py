"""Only new capacity-message behavior; stdlib memory fakes, no remote imports."""

import ast
import json
from pathlib import Path
import shlex
from types import SimpleNamespace
import unittest


class CapacityMessageContracts(unittest.TestCase):
    def setUp(self):
        source = Path("scripts/revision/submit_stage1_v10k_parent_runtime_identity_20261007_via_gpu2.py")
        tree = ast.parse(source.read_text(encoding="utf-8"))
        functions = [item for item in tree.body if isinstance(item, ast.FunctionDef)
                     and item.name in ("require", "preflight")]
        namespace = dict(json=json, shlex=shlex, ROOT="/synthetic", PYTHON="/synthetic/python",
                         ENV={}, RECONCILE="reconcile", CAPACITY="capacity",
                         scheduler_args=lambda contract, mode: ["sbatch", mode])
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), namespace)
        self.preflight = namespace["preflight"]
        self.contract = dict(allocation=dict(node="node006", cpus=1, account_cpu_limit=48,
                             minimum_live_memory_mib=1024, maximum_live_load=1),
                             launcher="/synthetic/launcher", snapshot="/synthetic/snapshot",
                             output="/synthetic/output",
                             members=[dict(path="/synthetic/launcher", body_b64="IyBzeW50aGV0aWMK")])
        self.observed = dict(existing=[], matching=[], accounting="", account_allocated_cpus=24,
                             node_queue="", node_state=["node006", "idle", "192"])
        self.capacity = dict(mem_available_kib=2*1024*1024, load_1m=0.25, logical_cpus=192)
        self.events = []

        def result(value):
            reply = SimpleNamespace(stdout=json.dumps(value))
            reply.require = lambda label: reply
            return reply

        def login(command):
            if isinstance(command, tuple) and command[0] == "reconcile":
                self.events.append("reconcile")
                return result(self.observed)
            if isinstance(command, str) and "--test-only" in command:
                self.events.append("test-only")
                return result("")
            raise AssertionError("unexpected remote request")

        def node(name, command):
            self.assertEqual(name, "node006")
            self.assertEqual(command[0], "capacity")
            self.events.append("capacity")
            return result(self.capacity)

        self.session = SimpleNamespace(login=login, node=node)
        self.primitives = SimpleNamespace(python_command=lambda source, *args, **kwargs: (source, args))

    def assert_capacity_hold(self):
        with self.assertRaises(ValueError) as raised:
            self.preflight(self.session, self.contract, self.primitives, [], installed=False)
        message = str(raised.exception)
        self.assertIn("fresh measured software capacity held", message)
        self.assertIn(f"MemAvailable={self.capacity['mem_available_kib']}KiB (minimum=1048576KiB)", message)
        self.assertIn(f"load_1m={self.capacity['load_1m']} (maximum=1)", message)
        self.assertIn("logical_cpus=192 (minimum=1)", message)
        self.assertEqual(self.events, ["reconcile", "capacity"])

    def test_low_memory_retains_measurements_and_stops(self):
        self.capacity["mem_available_kib"] = 512*1024
        self.assert_capacity_hold()

    def test_high_load_retains_measurements_and_stops(self):
        self.capacity["load_1m"] = 1.25
        self.assert_capacity_hold()

    def test_eligible_capacity_returns_original_values(self):
        observed = self.preflight(self.session, self.contract, self.primitives, [], installed=False)
        self.assertEqual(observed, dict(reconciliation=self.observed, capacity=self.capacity))
        self.assertEqual(self.events, ["reconcile", "capacity", "test-only"])


if __name__ == "__main__":
    unittest.main()
