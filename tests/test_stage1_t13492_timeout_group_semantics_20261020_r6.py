"""One FIRST RAM contract for the observed GNU-timeout SID/PGID distinction."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ObservedTimeoutGroupContract(unittest.TestCase):
    def test_observed_timeout_subgroup_keeps_scheduler_session_binding(self):
        source = (ROOT / "scripts/revision/observe_stage1_t13492_seq18_initial_once_20261020_r6.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        embedded = next(row.value.value for row in tree.body if isinstance(row, ast.Assign)
            and isinstance(row.targets[0], ast.Name) and row.targets[0].id == "SOURCE")
        original = "or supervisor['pgid']!=640673 or supervisor['affinity']!=logical"
        corrected = "or supervisor['sid']!=640673 or supervisor['affinity']!=logical"
        self.assertEqual(embedded.count(original), 1)
        proposal = embedded.replace(original, corrected)
        original_ast, corrected_ast = ast.parse(embedded), ast.parse(proposal)
        def group_predicate(module):
            return next(row for row in ast.walk(module) if isinstance(row, ast.Compare)
                and isinstance(row.left, ast.Subscript) and isinstance(row.left.value, ast.Name)
                and row.left.value.id == "supervisor" and len(row.comparators) == 1
                and isinstance(row.comparators[0], ast.Constant) and row.comparators[0].value == 640673)
        old, new = group_predicate(original_ast), group_predicate(corrected_ast)
        def rejected(predicate, **identity):
            return eval(compile(ast.Expression(predicate), "<one_RAM_group_semantics>", "eval"), {"supervisor": identity})
        # Actual retained first-heartbeat process-group and session facts only;
        # this tests the predicate, not an unobserved live supervisor or fd chain.
        self.assertTrue(rejected(old, pgid=640681, sid=640673))
        self.assertFalse(rejected(new, pgid=640681, sid=640673))
        self.assertTrue(rejected(new, pgid=640681, sid=999999))


if __name__ == "__main__":
    unittest.main()
