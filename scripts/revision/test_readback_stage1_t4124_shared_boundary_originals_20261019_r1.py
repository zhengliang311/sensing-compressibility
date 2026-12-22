"""First two composition cases for the actual comparison's new collector."""
import json
from pathlib import Path
import unittest

import readback_stage1_t4124_shared_boundary_originals_once_20261019_r1 as collector


class ScalarCollectorCompositionCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.planned, cls.scope = collector.receipt_scope()

    def test_scope_consumes_the_real_sole_receipt_without_a_fabricated_id(self):
        receipt = json.loads(Path(str(collector.dispatch.BASE) + ".receipt.json").read_text())
        self.assertEqual(self.scope["task_id"], receipt["task_id"])
        self.assertEqual(self.scope["output"], receipt["output"])
        self.assertEqual(self.scope["output"], self.planned["output"])
        self.assertNotIn("\\", self.scope["output"])
        self.assertEqual(collector.FILES, ("result.json", "exit.json"))

    def test_nonterminal_has_no_launch_requirement_but_terminal_identity_must_match(self):
        task = dict(id=self.scope["task_id"], signature=collector.dispatch.original.SIGNATURE,
            cwd=collector.dispatch.original.worker.ROOT.as_posix(), cmd=self.planned["command"], status="queued")
        self.assertIsNone(collector.qualify_cached_task(task, self.planned, self.scope))
        task.update(status="done", node=self.planned["allowed_nodes"][0],
                    exit_status_path="/synthetic_exit_only", exit_status_token="synthetic_composition_token")
        self.assertIs(collector.qualify_cached_task(task, self.planned, self.scope), task)
        task["cmd"] = "different_comparison_command"
        with self.assertRaisesRegex(RuntimeError, "queue/archive identity"):
            collector.qualify_cached_task(task, self.planned, self.scope)


if __name__ == "__main__":
    unittest.main()
