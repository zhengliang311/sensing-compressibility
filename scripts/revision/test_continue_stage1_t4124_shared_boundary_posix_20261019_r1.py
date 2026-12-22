"""First cases for the new observed-path continuation, not the old math suites."""
import json
import unittest

import continue_stage1_t4124_shared_boundary_posix_once_20261019_r1 as continuation


class CorrectedContinuationDeltaCases(unittest.TestCase):
    def test_new_real_capture_binds_absence_and_preserved_literal_members(self):
        facts = continuation.observed_reconciliation()
        self.assertEqual(facts["login_cwd"], "/home/zhengliang01")
        self.assertFalse(facts["paths"]["intended_absolute_snapshot"]["metadata"]["exists"])
        self.assertFalse(facts["paths"]["intended_absolute_output"]["metadata"]["exists"])
        self.assertTrue(facts["paths"]["sent_literal_snapshot"]["metadata"]["exists"])
        self.assertNotEqual(continuation.BASE, continuation.original.BASE)

    def test_new_remote_arguments_are_posix_and_original_task_identity_is_unchanged(self):
        members = continuation.original_members()
        snapshot, output, wire = continuation.installation_arguments(members)
        self.assertTrue(snapshot.startswith("/home/"))
        self.assertTrue(output.startswith("/home/"))
        self.assertNotIn("\\", snapshot + output)
        self.assertEqual([item[0] for item in json.loads(wire)], [continuation.original.NAME, "binding.json"])
        _, sizes, inputs, visible_output = continuation.visibility_arguments("node001", members)
        paths = [item[0] for item in json.loads(sizes)] + json.loads(inputs) + [visible_output]
        self.assertTrue(all(path.startswith("/home/") and "\\" not in path for path in paths))
        task = continuation.original.prepared_task(["node001", "node006"])
        self.assertEqual(task["output"], continuation.OUTPUT)
        self.assertEqual(task["argv"][task["argv"].index("--signature") + 1], continuation.original.SIGNATURE)
        for name, value in (("--cpu", "1"), ("--ram-mb", "1024"), ("--max-auto-retry", "0")):
            self.assertEqual(task["argv"][task["argv"].index(name) + 1], value)

    def test_attempt_predicate_catches_same_signature_or_same_original_worker(self):
        self.assertTrue(continuation.is_comparison_attempt(dict(signature=continuation.original.SIGNATURE, cmd="")))
        self.assertTrue(continuation.is_comparison_attempt(dict(signature="other", cmd=continuation.original.NAME)))
        self.assertFalse(continuation.is_comparison_attempt(dict(signature="unrelated", cmd="another_task.py")))


if __name__ == "__main__":
    unittest.main()
