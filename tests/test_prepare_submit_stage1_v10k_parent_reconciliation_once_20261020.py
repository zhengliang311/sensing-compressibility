"""First new parent-controller cases; no Session, queue or real science."""
import ast
import base64
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import prepare_submit_stage1_v10k_parent_reconciliation_once_20261020 as controller


class FixedParentController(unittest.TestCase):
    def test_only_three_members_and_two_small_cpu_tasks(self):
        wire, inventory = controller.source_batch()
        members = json.loads(wire)
        expected = [controller.NEW, controller.worker.COMPARATOR, "configs/sequence2_4.json"]
        self.assertEqual([row["name"] for row in inventory], expected)
        for member, recorded in zip(members, inventory):
            self.assertEqual(len(base64.b64decode(member["payload_b64"])), recorded["bytes"])
        for source in (controller.INSTALL, controller.VISIBILITY):
            ast.parse(source, feature_version=(3, 10))
        for sequence in (2, 4):
            task = controller.task(sequence, controller.NODES)
            argv, command = task["argv"], shlex.split(task["command"])
            for flag, value in (("--cpu", "1"), ("--ram-mb", "1024"), ("--max-auto-retry", "0"),
                                ("--vram", "0"), ("--env-spec", "none")):
                self.assertEqual(argv[argv.index(flag)+1], value)
            self.assertEqual(command[:3], ["timeout", "300s", "env"])
            for assignment in ("OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1"):
                self.assertIn(assignment, command)
            self.assertEqual(command[-4:], ["--sequence", str(sequence), "--binding", controller.worker.BINDING])
            self.assertIn("--protect-from-auto-eviction", argv)
            self.assertEqual([argv[i+1] for i, value in enumerate(argv) if value == "--allowed-node"], list(controller.NODES))
            self.assertFalse(task["result_sync"])

    def test_failed_first_visibility_retains_result_then_stops_all_nodes(self):
        saved, requested = [], []
        inventory = [dict(name="new-only", bytes=1)]
        class Session:
            selected_gateway = "GPU2"
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def node(self, node, command, timeout):
                requested.append(node)
                return SimpleNamespace(returncode=1, stdout="retained partial", stderr="missing dependency")
        install = dict(state="FIXED_PARENT_THREE_MEMBERS_INSTALLED_ONLY", members=inventory, first_copy_bytes_compared=True)
        with patch.object(controller, "require_new_family"), patch.object(controller, "source_batch", return_value=(b"[]", inventory)), \
             patch.object(controller, "save", side_effect=lambda label, value: saved.append((label, value))), \
             patch.object(controller, "KeyObservationSession", return_value=Session()), \
             patch.object(controller, "install_once", return_value=install):
            with self.assertRaisesRegex(RuntimeError, "no later remote or CLI"):
                controller.prepare()
        self.assertEqual(requested, ["node001"])
        self.assertEqual([label for label, _ in saved], ["preparation_intent", "prepared_node001"])
        self.assertEqual(saved[-1][1]["stdout"], "retained partial")

    def test_unconfirmed_first_submit_keeps_intent_and_result_no_second_cli(self):
        saved, calls = [], []
        tasks = [controller.task(sequence, ("node002", "node004")) for sequence in (2, 4)]
        prepared = dict(state="TWO_FIXED_PARENT_COMPARISONS_PREPARED_NOT_SUBMITTED", tasks=tasks)
        def run(argv, **kwargs):
            self.assertEqual(saved[-1][0], "submission_seq2_intent")
            self.assertEqual(kwargs["env"]["SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS"], "0")
            self.assertTrue(all(name not in kwargs["env"] for name in controller.PASSWORD_ENVIRONMENTS))
            calls.append(argv)
            return SimpleNamespace(returncode=1, stdout="unconfirmed queue", stderr="actual failure")
        with patch.object(controller, "load", return_value=prepared), patch.object(controller, "require_new_family"), \
             patch.object(controller, "save", side_effect=lambda label, value: saved.append((label, value))), \
             patch.object(controller.subprocess, "run", side_effect=run):
            with self.assertRaisesRegex(RuntimeError, "no later CLI or replay"):
                controller.submit()
        self.assertEqual(calls, [tasks[0]["argv"]])
        self.assertEqual([label for label, _ in saved], ["submission_seq2_intent", "submission_seq2_result"])
        self.assertEqual(saved[-1][1]["stdout"], "unconfirmed queue")


if __name__ == "__main__":
    unittest.main()
