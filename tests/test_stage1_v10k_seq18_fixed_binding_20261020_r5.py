"""Only new seq18 target/dependency contracts; no old solver or scientific inputs."""
import copy
import csv
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]


def configuration():
    return json.loads((LOCAL / "configs/stage1_v10k_seq18_scheduleurm_20261020_r5.json").read_text())


def worker():
    config = configuration()
    keys = ("allocated_logical_cpus", "scientific_physical_cores", "memory_gib", "minimum_live_available_memory_gib",
        "load_is_independent_veto", "walltime_seconds", "watchdog_seconds", "heartbeat_seconds", "tol", "residual_gate",
        "cpu_resource_policy", "max_parallel_jobs", "max_jobs_per_node")
    engine = SimpleNamespace(CPU_NODES=tuple(config["allowed_nodes"]))
    v3 = SimpleNamespace(DirectRunError=RuntimeError,
        EXPECTED_HASHES={Path(key): value for key, value in config["scientific_dependencies"].items()},
        PYTHON_BIN=Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"))
    fresh = SimpleNamespace(engine=engine, v3=v3, RESOURCE_POLICY=config["cpu_resource_policy"],
        SETTINGS={key: config[key] for key in keys}, validate_preparation_binding=lambda value: None,
        solver_environment=None, discover_solver=None, validate_compute_chain=None, terminate_science=None)
    spec = importlib.util.spec_from_file_location("new_seq18_binding_only",
        LOCAL / "scripts/revision/stage1_v10k_seq18_scheduleurm_20261020_r5.py")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"stage1_v10k_seq17_half2_freshcore_worker_20261016": fresh}):
        spec.loader.exec_module(module)
    return module


class FixedSibling18Binding(unittest.TestCase):
    def test_original_even18_row_and_real219_tree_not_a_first_child(self):
        config = configuration(); module = worker()
        with (LOCAL / "configs/stage1_v10k_parallel_batch_20260901.csv").open(encoding="utf-8-sig", newline="") as stream:
            original = next(row for row in csv.DictReader(stream) if row["sequence"] == "18")
        self.assertEqual(config["interval"], [float(original["lower"]), float(original["upper"])])
        self.assertEqual(config["prefix"], original["proposed_prefix"])
        self.assertEqual((config["child_index"], config["dependency_sequence"]), (2, 17))
        self.assertEqual(config["dependency_prefix"] + ":child_pass_and_boundary_review", original["depends_on"])
        self.assertNotIn("run_id", config)
        actual = dict(config, run_id=module.RUN_ID_PREFIX + "20261020T120000Z")
        self.assertEqual(module.validate_work_order(actual), actual["run_id"])
        self.assertEqual(config["preceding_replacement_acceptance"]["accepted_leaf_counts"], [105, 55, 59])

    def test_unknown_or_changed_boundary_and_failed_parent_acceptance_are_rejected(self):
        module = worker(); config = configuration()
        for group, key, value in (("real_boundary", "historical_right_min", None),
                                  ("real_boundary", "observed_lower_count", 105),
                                  ("preceding_replacement_acceptance", "failed_reference_or_462_mode_parent_accepted", True)):
            with self.subTest(key=key):
                changed = copy.deepcopy(config); changed[group][key] = value
                with self.assertRaises(RuntimeError):
                    module.validate_scientific_dependency(changed)

    def test_new_solver_target_preserves_numerics_and_does_not_impose243_modes(self):
        module = worker(); config = configuration(); root = module.ROOT
        command = module.solver_command(root, root / "original_solver.py", root / "staging" / module.PREFIX, tuple(range(12)))
        self.assertIn("--lower=0.96250000000000002", command)
        self.assertIn("--upper=0.97499999999999998", command)
        self.assertEqual(command[command.index("--tol") + 1], "1e-9")
        self.assertEqual(command[command.index("--max-relative-residual") + 1], "1e-7")
        self.assertEqual(command[command.index("--subset") + 1], "L1+L2+L3+L4")
        self.assertNotIn("243", command)
        self.assertEqual(tuple(config[key] for key in ("allocated_logical_cpus", "scientific_physical_cores", "memory_gib", "minimum_live_available_memory_gib")), (24, 12, 64, 96))


if __name__ == "__main__":
    unittest.main()
