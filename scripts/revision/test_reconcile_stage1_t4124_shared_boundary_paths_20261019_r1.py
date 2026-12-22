"""First checks only for the new exact-path serialization/reconciliation scope."""
import posixpath
import unittest

import reconcile_stage1_t4124_shared_boundary_paths_once_20261019_r1 as consumer


class ExactPathDeltaCases(unittest.TestCase):
    def test_scope_keeps_original_sent_literals_and_correct_absolute_targets(self):
        scope = consumer.exact_scope()
        targets = {target["key"]: target for target in scope["targets"]}
        self.assertEqual(len(targets), 4)
        absolute = targets["intended_absolute_snapshot"]["path"]
        literal = targets["sent_literal_snapshot"]["path"]
        self.assertEqual(literal, absolute.replace("/", "\\"))
        self.assertEqual(targets["sent_literal_output"]["path"],
            targets["intended_absolute_output"]["path"].replace("/", "\\"))
        self.assertEqual(scope["members"], [dict(name=consumer.original.NAME, bytes=8103),
                                           dict(name="binding.json", bytes=2073)])

    def test_backslash_literal_remains_linux_relative_to_observed_login_cwd(self):
        absolute = consumer.original.worker.SNAPSHOT.as_posix()
        literal = absolute.replace("/", "\\")
        self.assertTrue(posixpath.isabs(absolute))
        self.assertFalse(posixpath.isabs(literal))
        self.assertEqual(posixpath.join("/observed_login_cwd", literal),
                         "/observed_login_cwd/" + literal)
        self.assertNotEqual(posixpath.join("/observed_login_cwd", literal), absolute)


if __name__ == "__main__":
    unittest.main()
