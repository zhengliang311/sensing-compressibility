"""Two new scope contracts only; no controller/transport/science import."""

import ast
import json
from pathlib import Path
import re
import unittest


OLD = Path("logs/stage1_v10k_remaining_seq11_readonly_scope_accepted_20261010_r1.json")
NEW = Path("logs/stage1_v10k_remaining_seq13_readonly_scope_preparation_20261010_r1.json")


class Seq13ScopeDelta(unittest.TestCase):
    def test_only_frozen_target_constants_change(self):
        old = json.loads(OLD.read_text(encoding="utf-8"))
        new = json.loads(NEW.read_text(encoding="utf-8"))
        self.assertEqual((new["sequence"], new["proposed_node"], new["frozen_prefix"], new["frozen_interval"]),
                         (13, "node004", "all4_w10_09000000_09125000_recert_r2", [0.9, 0.9125]))
        for key in ("consumer", "remote_source"):
            expected = old[key].replace("10250000_10312500", "09000000_09125000")
            expected = expected.replace("node001", "node004").replace("seq11", "seq13")
            expected = expected.replace("SEQ11", "SEQ13").replace("sequence11", "sequence13")
            expected = re.sub(r"\b11\b", "13", expected)
            self.assertEqual(new[key], expected)
            ast.parse(new[key])
        calls = [item for item in ast.walk(ast.parse(new["consumer"]))
                 if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute)]
        target_calls = [item for item in calls if item.func.attr in ("local_attempt_paths", "local_contract")]
        self.assertEqual([[ast.literal_eval(arg) for arg in item.args] for item in target_calls],
                         [[13], [13, "node004"]])

    def test_new_coordinate_matcher_covers_aliases_not_seq130(self):
        source = json.loads(NEW.read_text(encoding="utf-8"))["remote_source"]
        function = next(item for item in ast.parse(source).body
                        if isinstance(item, ast.FunctionDef) and item.name == "target")
        namespace = dict(re=re)
        exec(compile(ast.Module(body=[function], type_ignores=[]), "<new-seq13-matcher>", "exec"), namespace)
        target = namespace["target"]
        self.assertTrue(target("stage1_seq13_attempt.log"))
        self.assertTrue(target("all4_w10_09000000_09125000_recert_r1.err"))
        self.assertTrue(target("all4_w10_09000000_09125000_recert_r2.out"))
        self.assertFalse(target("stage1_seq130_attempt.log"))
        self.assertFalse(target("seq11_10250000_10312500_r2.log"))


if __name__ == "__main__":
    unittest.main()
