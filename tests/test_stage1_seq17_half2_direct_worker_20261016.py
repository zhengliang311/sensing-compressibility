"""Focused new half2 integration/placement contracts; no cluster or science."""

import ast
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/revision/stage1_v10k_seq17_half2_direct_worker_20261016.py"


def pure_namespace():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    names = {"validate_scientific_prerequisites", "explicit_pinned_cpus",
             "select_idle_pairs", "solver_command"}
    functions = ast.Module(body=[item for item in tree.body
        if isinstance(item, ast.FunctionDef) and item.name in names], type_ignores=[])
    context = dict(v3=SimpleNamespace(DirectRunError=RuntimeError, PYTHON_BIN=Path("/python")),
                   INTERVAL=[0.95625, 0.9625])
    exec(compile(functions, str(SOURCE), "exec"), context)
    return context


class Half2Contracts(unittest.TestCase):
    def setUp(self):
        self.functions = pure_namespace()

    def test_unbound_eligibility_is_not_a_core_lease_but_narrow_masks_are(self):
        classify = self.functions["explicit_pinned_cpus"]
        allowed = set(range(32))
        self.assertEqual(classify(allowed, [allowed]), set())
        self.assertEqual(classify(allowed, [allowed, {2, 18}]), {2, 18})
        self.assertEqual(classify(allowed, [{cpu} for cpu in allowed]), allowed)

    def test_twelve_actual_pairs_exclude_busy_and_explicitly_pinned_cores(self):
        choose = self.functions["select_idle_pairs"]
        pairs = [(cpu, cpu + 96) for cpu in range(15)]
        busy = {cpu: .01 for pair in pairs for cpu in pair}
        busy[1] = .8
        logical = choose(pairs + [(99,)], {0, 96}, busy)
        self.assertEqual(len(logical), 24)
        self.assertFalse(set(logical).intersection({0, 96, 1, 97}))
        self.assertTrue(all((cpu in logical) == (cpu + 96 in logical) for cpu in range(15)))
        with self.assertRaisesRegex(RuntimeError, "fewer than12"):
            choose(pairs, {0, 96, 2, 98, 3, 99}, busy)

    def test_only_real_accepted_first_half_and_midpoint_supply_lower_boundary(self):
        manifest = dict(
            preceding_child_acceptance=json.loads((ROOT / "logs/stage1_t0264_scientific_child_acceptance_20261016_r1.json").read_text()),
            midpoint_acceptance=json.loads((ROOT / "logs/stage1_seq17_half1_midpoint_scientific_acceptance_20261016_r1.json").read_text()))
        validate = self.functions["validate_scientific_prerequisites"]
        validate(manifest)
        self.assertIs(manifest["midpoint_acceptance"]["half2_dispatch_authorized"], False)
        # The old upper-parent count is diagnostic, never a half2 expected count.
        diagnostic = copy.deepcopy(manifest)
        diagnostic["midpoint_acceptance"]["comparison"]["diagnostic_upper_count"] = 357
        validate(diagnostic)
        for branch, key, replacement in (
                ("preceding_child_acceptance", "task_id", "t4112"),
                ("midpoint_acceptance", "state", "SCHEDULER_EXIT0_ONLY")):
            changed = copy.deepcopy(manifest)
            changed[branch][key] = replacement
            with self.assertRaises(RuntimeError):
                validate(changed)

    def test_new_half2_solver_interval_and_unchanged_scientific_tolerances(self):
        command = self.functions["solver_command"](Path("/science"), Path("/solver.py"),
            Path("/science/staging/all4_w10_09562500_09625000_recert_r2"), tuple(range(12)))
        self.assertIn("--lower=0.95625000000000004", command)
        self.assertIn("--upper=0.96250000000000002", command)
        self.assertEqual(command[command.index("--tol") + 1], "1e-9")
        self.assertEqual(command[command.index("--max-relative-residual") + 1], "1e-7")
        self.assertNotIn("--force", command)

    def test_original_validation_and_publication_are_called_without_global_target_mutation(self):
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
        science = next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == "run_science")
        calls = [item for item in ast.walk(science) if isinstance(item, ast.Call)]
        self.assertTrue(any(isinstance(item.func, ast.Attribute)
            and item.func.attr == "validate_staged_result"
            and isinstance(item.args[-1], ast.Starred) and item.args[-1].value.id == "INTERVAL" for item in calls))
        self.assertTrue(any(isinstance(item.func, ast.Attribute)
            and item.func.attr == "publish_with_signal_barrier" for item in calls))
        for item in ast.walk(tree):
            if isinstance(item, (ast.Assign, ast.AnnAssign)):
                targets = item.targets if isinstance(item, ast.Assign) else [item.target]
                self.assertFalse(any(isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id in {"engine", "v3"} for target in targets))


if __name__ == "__main__":
    unittest.main()
