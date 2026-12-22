"""Focused synthetic scheduler contracts: no transport or scientific imports."""

import ast
import base64
import copy
import json
from pathlib import Path
import shlex
import shutil
from types import SimpleNamespace
import unittest
import uuid

from scripts.revision import submit_stage1_v10k_parent_runtime_identity_20261007_via_gpu2 as controller


class FakeSession:
    def __init__(self):
        self.events = []
        self.failure = None
        self.install_state = "INSTALLED"
        self.submit_reply = "12345;cluster"
        self.observed = dict(existing=[], matching=[], accounting="", account_allocated_cpus=24,
                             node_queue="", node_state=["node004", "idle", "192"])
        self.capacity = dict(mem_available_kib=8*1024*1024, load_1m=0.25, logical_cpus=192)
        self.primitives = SimpleNamespace(Session=self.connect, python_command=self.python_command,
                                           install_file="synthetic exclusive INSTALL_FILE")

    def connect(self):
        self.events.append("connect")
        if self.failure == "connect":
            raise ConnectionError("synthetic connection failure")
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.events.append("close")

    @staticmethod
    def python_command(source, *args, **kwargs):
        return source, args

    def response(self, kind, value):
        self.events.append(kind)
        if self.failure == kind:
            raise TimeoutError("synthetic " + kind + " uncertainty")
        return SimpleNamespace(stdout=value if isinstance(value, str) else json.dumps(value),
                               require=lambda context: self.result(value))

    @staticmethod
    def result(value):
        return SimpleNamespace(stdout=value if isinstance(value, str) else json.dumps(value))

    def login(self, command):
        if isinstance(command, tuple):
            source, args = command
            if source == controller.RECONCILE:
                return self.response("reconcile-installed" if args[2] == "1" else "reconcile", self.observed)
            if source == self.primitives.install_file:
                return self.response("install", dict(state=self.install_state))
            if source == controller.EXCLUSIVE_RECORD:
                return self.response("remote-" + args[1], dict(state="SOFTWARE_RECORD_RETAINED"))
            raise AssertionError("unexpected remote source")
        if "--parsable" in shlex.split(command):
            return self.response("sbatch", self.submit_reply)
        if "--test-only" in command:
            return self.response("test-only", "")
        raise AssertionError("unexpected scheduler command")

    def node(self, node, command):
        self_node = controller.build_contract(self.request)["allocation"]["node"]
        assert node == self_node and command[0] == controller.CAPACITY
        return self.response("capacity", self.capacity)


class SoftwareSchedulerContracts(unittest.TestCase):
    def setUp(self):
        parent = controller.LOCAL_ROOT / "output"
        self.root = parent / ("runtime_identity_controller_test_" + uuid.uuid4().hex)
        self.root.mkdir()
        self.addCleanup(self.cleanup)
        allocation = dict(node="node004", partition="cpu", cpus=1, memory_mib=512,
            walltime="00:05:00", account_cpu_limit=48, minimum_live_memory_mib=1024, maximum_live_load=2.0)
        sources = {}
        for role, name in controller.NAMES.items():
            path = self.root / name
            body = ("#!/usr/bin/env bash\n" if role == "launcher" else "# synthetic software source\n").encode()
            path.write_bytes(body)
            sources[role] = dict(path=str(path), body_b64=base64.b64encode(body).decode())
        self.request = dict(scope="software_identity_only", software_review="INDEPENDENTLY_REVIEWED",
            request_id="synthetic_a", python_executable=controller.PYTHON, sources=sources,
            snapshot=controller.ROOT + "/code_snapshots/" + controller.FAMILY + "/synthetic_a",
            output=controller.ROOT + "/software_runs/" + controller.FAMILY + "/synthetic_a",
            allocation=allocation, allocation_basis=dict(kind="capacity_derived_software_only",
                record="synthetic capacity observation, not live admission", chosen_allocation=copy.deepcopy(allocation)))
        self.session = FakeSession()
        self.session.request = self.request

    def cleanup(self):
        target = self.root.resolve()
        assert target.parent == (controller.LOCAL_ROOT / "output").resolve()
        assert target.name.startswith("runtime_identity_controller_test_")
        shutil.rmtree(target)

    def execute(self, submit=False):
        return controller.execute(self.request, submit, primitives=self.session.primitives, local_root=self.root)

    def assert_no_submit(self):
        self.assertNotIn("sbatch", self.session.events)
        self.assertNotIn("remote-intent", self.session.events)

    def test_default_admission_is_software_only_and_read_only(self):
        result = self.execute()
        self.assertEqual(result["state"], "SOFTWARE_PREFLIGHT_OK")
        self.assertFalse((self.root / "logs").exists())
        self.assertEqual(self.session.events, ["connect", "reconcile", "capacity", "test-only", "close"])
        self.assert_no_submit()

    def test_submit_consumes_intent_before_connect_and_calls_once(self):
        original_connect = self.session.primitives.Session
        def connect_after_intent():
            self.assertTrue((self.root / "logs" / controller.FAMILY / "submit_intent.json").is_file())
            return original_connect()
        self.session.primitives.Session = connect_after_intent
        result = self.execute(True)
        self.assertEqual((result["state"], result["job_id"]), ("SOFTWARE_SUBMITTED", "12345"))
        self.assertEqual(self.session.events.count("connect"), 1)
        self.assertEqual(self.session.events.count("install"), 3)
        self.assertEqual(self.session.events.count("sbatch"), 1)
        self.assertEqual(self.session.events.count("test-only"), 2)
        receipt = json.loads((self.root / "logs" / controller.FAMILY / "submit_receipt.json").read_text())
        self.assertEqual(receipt, result)
        self.assertNotIn("reviewed", result)

    def test_unreviewed_software_request_has_no_connection(self):
        self.request["software_review"] = "PREPARATION_ONLY"
        with self.assertRaises(ValueError):
            self.execute(True)
        self.assertEqual(self.session.events, [])

    def test_scientific_scope_is_not_a_software_prerequisite(self):
        self.request["scope"] = "parent_scientific_comparison"
        with self.assertRaises(ValueError):
            self.execute()
        self.assertEqual(self.session.events, [])

    def test_runtime_is_fixed_not_borrowed(self):
        self.request["python_executable"] = "/usr/bin/python3"
        with self.assertRaises(ValueError):
            self.execute(True)
        self.assertEqual(self.session.events, [])

    def test_allocation_is_explicit_capacity_derived_not_defaulted(self):
        for failure in ("missing", "basis", "gpu"):
            with self.subTest(failure=failure):
                request = copy.deepcopy(self.request)
                if failure == "missing":
                    request["allocation"].pop("memory_mib")
                elif failure == "basis":
                    request["allocation_basis"]["chosen_allocation"]["cpus"] = 2
                else:
                    request["allocation"]["node"] = "node007"
                with self.assertRaises(ValueError):
                    controller.build_contract(request)

    def test_source_bytes_must_match_the_independent_request(self):
        Path(self.request["sources"]["worker"]["path"]).write_bytes(b"changed after synthetic review\n")
        with self.assertRaises(ValueError):
            self.execute(True)
        self.assertEqual(self.session.events, [])

    def test_target_paths_cannot_borrow_a_scientific_output(self):
        self.request["output"] = controller.ROOT + "/figures/revision/scientific.json"
        with self.assertRaises(ValueError):
            self.execute()
        self.assertEqual(self.session.events, [])

    def test_current_and_earlier_remote_family_evidence_holds_before_capacity(self):
        for key, evidence in (("existing", ["old intent/receipt/snapshot/output"]),
                              ("matching", [["old software job"]]), ("accounting", "old terminal software job")):
            with self.subTest(key=key):
                self.session.events.clear()
                self.session.observed[key] = evidence
                result = self.execute()
                self.assertEqual(result["state"], "SOFTWARE_ADMISSION_HELD")
                self.assertNotIn("capacity", self.session.events)
                self.assert_no_submit()
                self.session.observed[key] = [] if key != "accounting" else ""

    def test_local_family_intent_forbids_new_submit_without_reconnection(self):
        controller.save_local(self.root / "logs" / controller.FAMILY, "intent", dict(state="UNKNOWN"))
        with self.assertRaises(ValueError):
            self.execute(True)
        self.assertEqual(self.session.events, [])
        result = self.execute()
        self.assertEqual(result["state"], "SOFTWARE_ADMISSION_HELD")
        self.assertEqual(self.session.events, ["connect", "reconcile", "close"])

    def test_live_account_cpu_quota_holds_before_capacity(self):
        self.session.observed["account_allocated_cpus"] = 48
        self.assertEqual(self.execute()["state"], "SOFTWARE_ADMISSION_HELD")
        self.assertNotIn("capacity", self.session.events)
        self.assert_no_submit()

    def test_busy_node_holds_before_capacity(self):
        self.session.observed["node_queue"] = "synthetic-other-job"
        self.assertEqual(self.execute()["state"], "SOFTWARE_ADMISSION_HELD")
        self.assertNotIn("capacity", self.session.events)

    def test_measured_memory_or_load_cannot_be_replaced_by_old_idle_state(self):
        for key, value in (("mem_available_kib", 1023), ("load_1m", 20), ("logical_cpus", 0)):
            with self.subTest(key=key):
                original = self.session.capacity[key]
                self.session.capacity[key] = value
                self.assertEqual(self.execute()["state"], "SOFTWARE_ADMISSION_HELD")
                self.assertNotIn("test-only", self.session.events)
                self.session.capacity[key] = original

    def test_slurm_test_only_failure_has_no_submit(self):
        self.session.failure = "test-only"
        self.assertEqual(self.execute()["state"], "SOFTWARE_ADMISSION_HELD")
        self.assert_no_submit()

    def test_connection_uncertainty_consumes_local_intent_and_forbids_replay(self):
        self.session.failure = "connect"
        result = self.execute(True)
        self.assertEqual(result["state"], "UNKNOWN_SOFTWARE_DISPATCH")
        self.assertTrue(result["automatic_retry_forbidden"])
        with self.assertRaises(ValueError):
            self.execute(True)
        self.assertEqual(self.session.events, ["connect"])

    def test_install_reuse_or_partial_install_is_not_resumed(self):
        self.session.install_state = "REUSED"
        self.assertEqual(self.execute(True)["state"], "UNKNOWN_SOFTWARE_DISPATCH")
        self.assert_no_submit()
        with self.assertRaises(ValueError):
            self.execute(True)

    def test_remote_intent_uncertainty_never_reaches_sbatch(self):
        self.session.failure = "remote-intent"
        self.assertEqual(self.execute(True)["state"], "UNKNOWN_SOFTWARE_DISPATCH")
        self.assertNotIn("sbatch", self.session.events)
        self.assertEqual(self.session.events.count("connect"), 1)

    def test_unparseable_submission_response_is_unknown_and_not_retried(self):
        self.session.submit_reply = "submission response lost"
        self.assertEqual(self.execute(True)["state"], "UNKNOWN_SUBMITTED")
        self.assertEqual(self.session.events.count("sbatch"), 1)
        with self.assertRaises(ValueError):
            self.execute(True)

    def test_remote_receipt_uncertainty_retains_job_id_and_forbids_replay(self):
        self.session.failure = "remote-receipt"
        result = self.execute(True)
        self.assertEqual((result["state"], result["job_id"]), ("UNKNOWN_SUBMITTED", "12345"))
        self.assertEqual(self.session.events.count("connect"), 1)
        with self.assertRaises(ValueError):
            self.execute(True)

    def test_installed_source_visibility_failure_holds_without_submit(self):
        self.session.failure = "reconcile-installed"
        self.assertEqual(self.execute(True)["state"], "UNKNOWN_SOFTWARE_DISPATCH")
        self.assert_no_submit()

    def test_install_primitive_is_literal_only_not_scientific_module_import(self):
        source = controller.install_literal()
        self.assertIn("os.link(temp,target)", source)
        tree = ast.parse(Path(controller.__file__).read_text(encoding="utf-8"))
        imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
        self.assertFalse(any("numpy" in ast.unparse(node) or "parallel_runner" in ast.unparse(node) for node in imports))
        self.assertIn("2026-10-07", controller.RECONCILE)
        self.assertIn("software_runs", controller.RECONCILE)
        self.assertNotIn("scientific_result", controller.RECONCILE + controller.CAPACITY)


if __name__ == "__main__":
    unittest.main()
