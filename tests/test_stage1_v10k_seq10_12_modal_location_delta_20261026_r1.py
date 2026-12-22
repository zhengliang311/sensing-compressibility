"""FIRST synthetic contracts for the new signed-location diagnostic only."""
import ast
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import prepare_submit_stage1_v10k_seq10_12_modal_location_once_20261026_r1 as entry
import stage1_v10k_seq10_12_modal_location_diagnostic_20261026_r1 as worker


class NewModalLocationDelta(unittest.TestCase):
    def test_signed_locations_neighbor_gaps_and_no_cause_or_release(self):
        import numpy as np
        row = dict(accepted_left=dict(interval=[1., 1.5]))
        pv, pe = np.array([1.05, 1.2, 1.4, 1.6]), np.array([1., 2., 3., 4.])
        lv, le = pv[:3].copy(), pe[:3] + np.array([2e-6, -3e-6, .5e-6])
        summaries = dict(left=dict(relative_residual_max=5e-8), parent=dict(relative_residual_max=5e-7))
        report = worker.diagnose(row, dict(left=(lv, le), parent=(pv, pe)), summaries, np=np)
        self.assertEqual(report["exceed_indices0"], [0, 1])
        self.assertEqual(report["exceed_count"], 2)
        self.assertGreater(report["exceed_signed_modal_differences"][0], 0)
        self.assertLess(report["exceed_signed_modal_differences"][1], 0)
        self.assertEqual([s["index0"] for s in report["largest_exceed_samples"]], [1, 0])
        self.assertEqual([s["index0"] for s in report["largest_exceed_neighbor_samples"]], [0, 1, 2])
        self.assertAlmostEqual(report["largest_exceed_samples"][0]["parent_previous_gap"], .15)
        self.assertAlmostEqual(report["interval_modal_energy_sum_difference"], -.5e-6)
        self.assertTrue(report["original_comparison_hold_unchanged"])
        for key in ("residual_arrays_read", "eigenvectors_available_or_read", "near_degeneracy_or_subspace_consistency_established", "right_dispatch_authorized"):
            self.assertFalse(report[key])
        empty = worker.diagnose(row, dict(left=(lv, pe[:3]), parent=(pv, pe)), summaries, np=np)
        self.assertEqual(empty["exceed_count"], 0)
        self.assertEqual(empty["largest_exceed_neighbor_samples"], [])
        self.assertTrue(empty["original_comparison_hold_unchanged"])

    def test_all246_locations_fit_small_bound_without_new_grouping(self):
        import numpy as np
        binding = entry.definition(); row = binding["cases"]["12"]
        lv = np.linspace(1.0251, 1.0311, 246); pv = np.r_[lv, 1.032]
        pe = np.linspace(.1, 2., 247); le = pe[:246] + np.linspace(1.1e-6, 2.1e-6, 246)
        report = worker.diagnose(row, dict(left=(lv, le), parent=(pv, pe)), dict(left={}, parent={}), np=np)
        complete = dict(schema=worker.NAME, sequence=12, scheduler_task_id="t123456", node="node003", uid=1004, gid=1008,
            launch_token="1" * 80, accepted_left=row["accepted_left"], original_comparison=row["original_comparison"], original_scalar_files=row["files"],
            diagnostic=report, resources=dict(cpu=1, affinity_cpu_count=192, mem_available_kib=100000000, virtual_limit_bytes=1073741824),
            runtime=dict(python="3.10.14", numpy="2.1.3"), state="NEW_MODAL_DIFFERENCE_LOCATION_DIAGNOSTIC_ONLY")
        self.assertEqual(report["exceed_count"], 246)
        self.assertEqual(len(report["exceed_signed_modal_differences"]), 246)
        self.assertLess(len(json.dumps(complete, sort_keys=True, allow_nan=False).encode()) + 1024, 16384)
        self.assertFalse(report["grouping_or_modal_rule_changed"])
        self.assertFalse(report["local_or_broad_bias_cause_inferred"])

    def test_actual_original_hold_binding_cpu_routes_and_only_two_npz_keys(self):
        import numpy as np
        binding = entry.definition()
        tasks = [entry.task(sequence, ["node002"]) for sequence in worker.TARGETS]
        self.assertEqual(len({t["signature"] for t in tasks}), 2)
        self.assertEqual(len({t["output"] for t in tasks}), 2)
        self.assertEqual([binding["cases"][str(n)]["original_comparison"]["task_id"] for n in worker.TARGETS], ["t19720", "t19721"])
        for item in tasks:
            self.assertEqual((item["cpu_cores"], item["ram_mib"], item["max_auto_retry"], item["result_sync"]), (1, 1024, 0, False))
            self.assertIn("--allow-cpu-training", item["argv"])
            self.assertIn("OMP_NUM_THREADS=1", item["command"])
        row = binding["cases"]["10"]; opened, scalar_keys = [], []
        def read(record):
            opened.append(record["path"])
            if record["path"].endswith(".json"):
                interval = row["accepted_left"]["interval"] if record["path"] == row["files"]["left_json"]["path"] else row["parent_interval"]
                return json.dumps(dict(binding["common_identity"], interval=interval, parseval_total_energy=15915.344416774478)).encode()
            return b"synthetic-scalar-container"
        def scalar_arrays(body, **keys):
            scalar_keys.append((keys["value_key"], keys["energy_key"]))
            return np.array([1.013]), np.array([1.])
        def same(record, expected, _):
            self.assertTrue(all(record.get(key) == value for key, value in expected.items()))
        original = SimpleNamespace(np=np, PARSEVAL_TOTAL=15915.344416774478, same=same, scalar=lambda r, k: r[k], close=lambda *_: None)
        tree = SimpleNamespace(scalar_arrays=scalar_arrays, check_arrays=lambda v, e, *_args, **_kwargs: (v, e))
        worker.read_sources(binding, row, original=original, tree=tree, read=read)
        self.assertEqual(opened, [row["files"][key]["path"] for key in ("left_json", "left_npz", "parent_json", "parent_npz")])
        self.assertEqual(scalar_keys, [("eigenvalues", "modal_energy")] * 2)
        for source in (Path(worker.__file__).read_bytes(), Path(entry.__file__).read_bytes(), Path(__file__).read_bytes(), entry.INSTALL, entry.NODE):
            ast.parse(source, feature_version=(3, 10))


if __name__ == "__main__": unittest.main()
