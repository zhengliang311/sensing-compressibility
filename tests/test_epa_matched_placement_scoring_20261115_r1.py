"""First focused tests: new EPA retained-row binding and daily-loss protocol."""
import copy
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from scripts.revision import stage2_epa_matched_placement_scoring_20261115_r1 as worker
from scripts.revision import stage2_train_only_sample_lmmse_validation as kernel
from scripts.revision import stage2_epa_guideline_scoring_20261109_r1 as scoring


def fixture(case="L1__full_training"):
    item = worker.CASES[case]; n, k = item["N"], item["K"]
    binding = SimpleNamespace(physical_ids=np.array(["%011d" % i for i in range(n)]),
        complete_ranking=np.arange(n, dtype=np.int64), sentinel_rows=np.arange(k, n, dtype=np.int64),
        training_center_transformed=np.zeros(n), training_scale_transformed=np.ones(n), inverse_transform="identity")
    names = worker.ORDER_NAMES if case.startswith("L1") else tuple(x for x in worker.ORDER_NAMES if x != "physical_only_QR")
    orders = {name: list(range(k)) for name in names}
    orders["physical_degree"] = list(reversed(range(k)))
    physical = dict(state=item["physical_state"])
    complete = dict(schema=worker.PLACEMENT_NAME, state="TRAINING_PLACEMENT_IDS_CREATED_ONLY",
        scheduler_task_id=item["placement_task"], node=item["placement_node"], case=case, uid=1004, gid=1008,
        N=n, candidate_count=k, sentinel_count=n-k, budgets=item["budgets"], order_count=len(names),
        random_replicates=99, five_arm_family_complete=case.startswith("L1"), physical_only_QR=physical)
    record = dict(schema=worker.PLACEMENT_NAME, case=case, budgets=item["budgets"],
        physical_node_ids=binding.physical_ids.tolist(), candidate_rows=list(range(k)),
        fixed_sentinel_rows=list(range(k, n)), orders=orders, physical_only_QR=physical,
        primary_order_recomputed=False, validation_or_future_read=False)
    return binding, complete, record


class NewMatchedPlacementContracts(unittest.TestCase):
    def test_frozen_definition_and_actual_producer_binding(self):
        definition = json.loads((REPO/"configs"/(worker.NAME+".json")).read_text(encoding="utf-8"))
        self.assertEqual(definition, worker.definition())
        for case in worker.CASES:
            binding, complete, record = fixture(case)
            self.assertEqual(worker.bind_orders(case, complete, record, binding), record["orders"])
            bad = copy.deepcopy(record); bad["orders"]["physical_degree"][0] = int(binding.sentinel_rows[0])
            with self.assertRaisesRegex(ValueError, "candidate permutation"):
                worker.bind_orders(case, complete, bad, binding)
            bad = copy.deepcopy(complete); bad["scheduler_task_id"] = "t30954"
            with self.assertRaisesRegex(ValueError, "identity"):
                worker.bind_orders(case, bad, record, binding)
        sources = worker.source_inputs("L1__full_training")
        self.assertIn("placement_orders", sources)
        self.assertEqual(sources["placement_orders"]["max_bytes"], 512*1024)
        self.assertFalse(any("2023" in row["path"] or "2024" in row["path"] for row in sources.values()))

    def test_complete_ledger_direct_alias_and_unavailable(self):
        total = 0
        for case in worker.CASES:
            _, _, record = fixture(case)
            ledger = worker.build_ledger(case, record["orders"])
            total += len(ledger)
            self.assertEqual(len(ledger), 1133)
            by_key = {row["coordinate_key"]: row for row in ledger}
            self.assertEqual(len(by_key), len(ledger))
            for row in ledger:
                if row["status"] == "exact_set_alias":
                    owner = by_key[row["owner_key"]]
                    self.assertIn(owner["status"], ("computed", "primary_reuse"))
                    self.assertEqual(sorted(row["selected_rows"]), sorted(owner["selected_rows"]))
                    if row["budget"] == worker.CASES[case]["K"]:
                        self.assertEqual(owner["order_name"], worker.PRIMARY)
            self.assertEqual(sum(row["status"] == "unavailable" for row in ledger), 0 if case.startswith("L1") else 11)
            split = [row["coordinate_key"] for shard in worker.SHARDS for row in ledger
                if row["order_name"] in worker.orders_in_shard(shard)]
            self.assertEqual(sorted(split), sorted(by_key))
        self.assertEqual(total, 2266)

    def test_explicit_selected_rows_use_genuine_kernel_without_primary_mutation(self):
        covariance = np.array([[2., .2, .3, .1], [.2, 2., .5, .1], [.3, .5, 2., .4], [.1, .1, .4, 2.]])
        mean = np.array([.1, -.2, .3, .4])
        fit = kernel.ShrinkageCovarianceFit(mean, covariance, .2, 2., 1., .2, .1)
        binding = SimpleNamespace(physical_ids=np.array(["a", "b", "c", "d"]),
            complete_ranking=np.arange(4), sentinel_rows=np.array([3]), fit=fit,
            training_center_transformed=np.array([1., 2., 3., 4.]),
            training_scale_transformed=np.array([1., 2., 3., 4.]), inverse_transform="identity")
        selected = [2, 0]
        values = np.array([[1., 8., 2., 9.], [3., 8., 5., 9.], [7., 8., 6., 9.]])
        mask = np.ones((3, 4), dtype=bool); mask[1, 2] = False; mask[2, selected] = False
        output, diagnostics = worker.predict_selected(binding, selected, values, mask, kernel)
        expected = []
        for t in range(3):
            available = np.array([i for i in selected if mask[t, i]], dtype=int)
            z = mean.copy()
            if len(available):
                z += (values[t, available] - mean[available]) @ np.linalg.solve(
                    covariance[np.ix_(available, available)], covariance[available])
            expected.append(z * binding.training_scale_transformed + binding.training_center_transformed)
        np.testing.assert_allclose(output, expected, rtol=1e-13, atol=1e-13)
        changed = values.copy(); changed[:, [1, 3]] = 1e99; changed[1, 2] = np.nan
        alternate, _ = worker.predict_selected(binding, selected, changed, mask, kernel)
        np.testing.assert_array_equal(output, alternate)
        np.testing.assert_array_equal(binding.complete_ranking, np.arange(4))
        self.assertFalse(diagnostics["original_primary_binding_mutated"])
        with self.assertRaisesRegex(ValueError, "retained input"):
            worker.predict_selected(binding, [2, 3], values, mask, kernel)

    def test_daily_raw_valid_same_information_and_zero_count_days(self):
        truth = np.full((8760, 4), -2., dtype=np.float64)
        prediction = np.ones_like(truth); mask = np.ones(truth.shape, dtype=bool)
        mask[:24] = False; truth[~mask] = np.nan
        timestamps = worker.START_US + np.arange(8760, dtype=np.int64) * 3600*1000000
        arrays, point = worker.daily_statistics(truth, prediction, mask, np.zeros(4), [0], [3], timestamps, scoring)
        self.assertEqual(point["all_network"]["model_sse"], 8736 * 3 * 9)
        self.assertEqual(point["all_network"]["matched_reference_sse"], 8736 * 3 * 4)
        self.assertEqual(point["all_network"]["valid_count"], 8736 * 4)
        self.assertEqual(point["fixed_sentinel"]["model_sse"], 8736 * 9)
        for array in arrays.values():
            np.testing.assert_array_equal(array[0], [0, 0])
        other, _ = worker.daily_statistics(truth, prediction, mask, np.zeros(4), [1], [3], timestamps, scoring)
        np.testing.assert_array_equal(arrays["valid_count"], other["valid_count"])
        with self.assertRaisesRegex(ValueError, "calendar"):
            worker.daily_statistics(truth, prediction, mask, np.zeros(4), [0], [3], timestamps+1, scoring)

    def test_actual_shard_serialization_protocol_and_predict_before_truth(self):
        binding, complete, record = fixture()
        n = len(binding.physical_ids)
        loaded = SimpleNamespace(binding=binding, model_input_z=np.ones((8760, n)),
            raw_mask=np.ones((8760, n), dtype=bool),
            timestamps_us=worker.START_US+np.arange(8760, dtype=np.int64)*3600*1000000)
        trace, storage = [], {}
        class Sink:
            def __init__(self, name, binary): self.name, self.stream = name, io.BytesIO() if binary else io.StringIO()
            def __enter__(self): return self.stream
            def __exit__(self, *args): storage[self.name] = self.stream.getvalue()
        def new_open(path, mode="r", **kwargs):
            name = path.name
            if name in storage: raise FileExistsError(name)
            if mode not in ("x", "xb"): raise AssertionError("nonexclusive output")
            return Sink(name, mode == "xb")
        def predict(*args):
            trace.append("prediction")
            return np.zeros((8760, n)), dict(status="synthetic")
        def truth_loader():
            self.assertEqual(trace[-1], "prediction"); trace.append("truth")
            return np.ones((8760, n))
        with patch.object(Path, "mkdir"), patch.object(Path, "open", new=new_open), \
                patch.object(worker, "predict_selected", side_effect=predict):
            report = worker.run_shard("L1__full_training", "deterministic", task="tfixture", node="node003",
                output=Path("synthetic_output"), loaded=loaded, complete=complete, record=record,
                kernel=kernel, scoring=scoring, truth_loader=truth_loader)
        self.assertEqual(report["status_counts"]["computed"], 10)
        self.assertEqual(trace[:2], ["prediction", "truth"])
        self.assertEqual(trace.count("prediction"), 10)
        self.assertEqual(trace.count("truth"), 1)
        ledger = json.loads(storage["ledger.json"])
        columns = json.loads(storage["columns.json"])
        totals = json.loads(storage["point_totals.json"])
        self.assertEqual(len(columns), 20); self.assertEqual(len(totals), 20)
        self.assertEqual(len(ledger), 44)
        for name in ("model_sse", "matched_reference_sse", "valid_count"):
            values = np.load(io.BytesIO(storage[name+".npy"]), allow_pickle=False)
            self.assertEqual(values.shape, (365, 20))
            for col, total in enumerate(totals): self.assertEqual(values[:, col].sum(), total[name])
        self.assertLess(len(storage["complete.json"].encode()), 32768)
        self.assertFalse(report["scientific_acceptance"])


if __name__ == "__main__":
    unittest.main()
