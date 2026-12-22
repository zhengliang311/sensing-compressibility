"""Only new three-fold source/resource scope; no old tests or actual calls."""
import ast
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_epa_fixed_basis_held_once_20261017 as control
import run_stage1b_epa_fixed_basis_held_operational_20261017 as worker


class NewFixedHeldScopeTests(unittest.TestCase):
    def test_three_accepted_fit_views_have_one_cpu_four_gib_and_only_new_numpy_sources(self):
        self.assertEqual(tuple(worker.FOLDS), control.VIEWS)
        self.assertNotIn("full_training", control.VIEWS)
        self.assertEqual([item[1] for item in worker.FOLDS.values()], [81, 81, 74])
        wire, inventory = control.build_source_batch()
        self.assertEqual([item["path"] for item in inventory], list(control.NEW))
        self.assertEqual(len(json.loads(wire)), 2)
        self.assertLess(len(wire), 65536)
        imports = [alias.name for item in ast.walk(ast.parse(control.NODE_SOURCE, feature_version=(3, 10)))
                   if isinstance(item, ast.Import) for alias in item.names]
        self.assertEqual(set(imports), {"json", "os", "pathlib", "socket", "sys"})
        self.assertNotIn("np.load", control.NODE_SOURCE)
        ast.parse(control.INSTALL_SOURCE, feature_version=(3, 10))
        for view in control.VIEWS:
            task = control.prepare_task(view, list(control.NODES))
            self.assertEqual((task["cpu_cores"], task["ram_mib"], task["max_auto_retry"]), (1, 4096, 0))
            self.assertNotIn("--jobs", task["command"])
            self.assertNotIn("--result-dir", task["argv"])
            self.assertNotIn("--local-result-dir", task["argv"])
            self.assertNotIn("--require-node", task["argv"])
            self.assertEqual(task["allowed_nodes"], list(control.NODES))


if __name__ == "__main__":
    unittest.main()
